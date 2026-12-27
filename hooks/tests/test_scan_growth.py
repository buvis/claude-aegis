"""The judge of the timed tests, and its own tests.

A limit in seconds also judges the machine: the Intel runners of GitHub are
about eight times slower than the machine that such a limit was measured on. So
the timed tests run each shape at two sizes on the same machine and compare the
cost of one character.
"""

import gc
import math
import resource
import time
import unittest
import warnings
from collections.abc import Callable

# The small text of a shape is this many times shorter than the full one.
SHRINK = 4
# Other work on the machine only adds time, so the lowest cost of some runs is
# the true one. A measurement that is too high is repeated before it counts.
ATTEMPTS = 5
# A growth above this share of the limit gives a warning, which pytest also
# prints for a green run: the next machine may be over the limit.
CLOSE = 0.75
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
    the work reads. For linear work that time is the same at both sizes. For
    quadratic work it grows as much as the text. The limit is the middle of the
    two factors, so texts that are further apart give more room on both sides.
    """
    limit = math.sqrt(len(full) / len(small))
    low_small = low_full = float("inf")
    for _ in range(ATTEMPTS):
        low_small = min(low_small, cost(small), cost(small))
        low_full = min(low_full, cost(full))
        if low_full <= CLOSE * limit * low_small:
            return
    growth = (
        f"a character costs {low_full / low_small:.2f} times as much in {len(full)} "
        f"characters as in {len(small)}, limit {limit:.2f}, text {full[:24]!r}"
    )
    if low_full > limit * low_small:
        test.fail(f"not linear: {growth}")
    warnings.warn(f"close to the limit: {growth}", stacklevel=2)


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

    def test_limit_is_the_middle_factor_and_a_close_growth_gives_a_warning(
        self,
    ) -> None:
        for step, limit in ((4, 2.0), (64, 8.0)):

            def judge(growth: float) -> None:
                costs = {len(self.SMALL): 1.0, len(self.SMALL) * step: growth}
                full = self.SMALL * step
                assert_linear(self, lambda text: costs[len(text)], self.SMALL, full)

            with self.subTest(step=step):
                with warnings.catch_warnings():
                    warnings.simplefilter("error")
                    judge(0.7 * limit)
                with self.assertWarnsRegex(UserWarning, "close to the limit"):
                    judge(0.9 * limit)
                with self.assertRaisesRegex(AssertionError, "not linear"):
                    judge(1.1 * limit)


if __name__ == "__main__":
    unittest.main()
