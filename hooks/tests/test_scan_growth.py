"""The judge of the timed tests, and its own tests.

A limit in seconds also judges the machine: the Intel runners of GitHub are
about eight times slower than the machine that such a limit was measured on. So
the timed tests run each shape at two sizes on the same machine and compare the
cost of one character.
"""

import gc
import resource
import time
import unittest
from collections.abc import Callable

# The small text of a shape is this many times shorter than the full one.
SHRINK = 4
# Linear work costs the same for each character at both sizes. Quadratic work
# costs SHRINK times as much at the full size. The limit is between the two.
MAX_SLOWDOWN = 2.0
# Other work on the machine only adds time, so the lowest cost of some runs is
# the true one.
ATTEMPTS = 5
# Stops a process that hangs. It is no limit on the speed of a scan.
STALL_SECONDS = 60


def cpu_seconds(work: Callable[[], object]) -> float:
    """Return the CPU time of one call of `work`.

    The garbage collector is off: it also walks the objects of every other test
    in the process, and it runs more often for a longer text.
    """
    gc.disable()
    try:
        start = time.process_time()
        work()
        return time.process_time() - start
    finally:
        gc.enable()


def children_cpu_seconds() -> float:
    """Return the CPU time of all ended child processes and of their children."""
    usage = resource.getrusage(resource.RUSAGE_CHILDREN)
    return usage.ru_utime + usage.ru_stime


def assert_linear(
    test: unittest.TestCase,
    cost: Callable[[str], float],
    small: str,
    full: str,
) -> None:
    """Fail `test` when a character of `full` costs far more than one of `small`.

    `cost` runs the work on a text and returns the time for each character that
    the work reads.
    """
    low_small = low_full = float("inf")
    for _ in range(ATTEMPTS):
        low_small = min(low_small, cost(small), cost(small))
        low_full = min(low_full, cost(full))
        if low_full <= MAX_SLOWDOWN * low_small:
            return
    test.fail(
        f"not linear: a character costs {low_full / low_small:.2f} times as much in "
        f"{len(full)} characters as in {len(small)}, limit {MAX_SLOWDOWN}",
    )


class TestAssertLinear(unittest.TestCase):
    SMALL = "a" * 200
    FULL = SMALL * SHRINK

    def judge(self, cost: Callable[[str], float]) -> None:
        assert_linear(self, cost, self.SMALL, self.FULL)

    def test_accepts_the_same_cost_on_a_fast_and_on_a_slow_machine(self) -> None:
        for cost in (1e-9, 1.0):
            with self.subTest(cost=cost):
                self.judge(lambda text: cost)

    def test_rejects_a_cost_that_grows_with_the_text(self) -> None:
        for cost in (1e-9, 1.0):
            with (
                self.subTest(cost=cost),
                self.assertRaisesRegex(
                    AssertionError,
                    "not linear: a character costs 4.00 times",
                ),
            ):
                self.judge(lambda text: cost * len(text))

    def test_rejects_measured_quadratic_work(self) -> None:
        def cost(text: str) -> float:
            pairs = cpu_seconds(lambda: sum(1 for _ in text for _ in text))
            return pairs / len(text)

        with self.assertRaisesRegex(AssertionError, "not linear"):
            self.judge(cost)

    def test_one_slow_run_does_not_fail_linear_work(self) -> None:
        costs = iter([1.0, 1.0, 9.0, 1.0, 1.0, 1.0])
        self.judge(lambda text: next(costs))


if __name__ == "__main__":
    unittest.main()
