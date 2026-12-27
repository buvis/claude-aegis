"""Checks that the run time of `scan_commands` grows linearly with the text."""

import sys
import unittest
from collections.abc import Callable
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # hooks/

import shell_parse
from test_scan_growth import SHRINK, assert_linear, cpu_seconds

SIZE = 300 * 1024

_REPEATED = (
    "git ",
    "find ",
    "eval ",
    "& ",
    ";",
    ">",
    "'a' ",
    "$(a) ",
    "# x\n",
    "\\\\",
    "${a} ",
)


def _fill(unit: str, size: int = SIZE) -> str:
    """`unit` repeated to at least `size` characters."""
    return unit * -(-size // len(unit))


def _shapes(size: int) -> dict[str, str]:
    return {
        "one quoted argument": f"echo '{_fill('a ', size)}'",
        "one word": _fill("a", size),
        "one here-document body": f"cat <<E\n{_fill('a b' + chr(10), size)}E\n",
        "open quote": "'" + _fill("a ", size),
        **{f"repeated {unit!r}": _fill(unit, size) for unit in _REPEATED},
    }


def _cost(read: Callable[[str], object]) -> Callable[[str], float]:
    """The time that `read` takes for each character, with an empty cache."""

    def cost(text: str) -> float:
        shell_parse.scan_commands.cache_clear()
        return cpu_seconds(lambda: read(text)) / len(text)

    return cost


class TestScanIsLinear(unittest.TestCase):
    def test_cost_of_each_shape_is_linear_up_to_300_kb(self):
        full = _shapes(SIZE)
        for name, small in _shapes(SIZE // SHRINK).items():
            with self.subTest(name):
                assert_linear(self, _cost(shell_parse.scan_commands), small, full[name])

    def test_cost_of_cut_git_calls_is_linear_up_to_300_kb(self):
        cost = _cost(
            lambda text: shell_parse.git_calls(shell_parse.scan_commands(text))
        )
        for unit in ("git $(a) ", "git -C $(a)", "git -C $(", "git `", "git $(a)'b'", "(git `)"):
            with self.subTest(unit):
                small, full = (
                    "a=(1); " + _fill(unit, n) for n in (SIZE // SHRINK, SIZE)
                )
                assert_linear(self, cost, small, full)

    def test_cost_of_a_long_delimiter_and_many_lines_in_a_substitution_is_linear(self):
        # About 3 MB: one half is the delimiter (twice), one half is the lines.
        texts = []
        for count in (750_000 // SHRINK, 750_000):
            delimiter, lines = "d" * count, "x\n" * count
            text = f"a $(b <<{delimiter}\n{lines}{delimiter}\n)"
            commands = shell_parse.scan_commands(text)
            # The text is read exactly; assertTrue keeps the 3 MB out of a failure.
            self.assertEqual([(c.words[0], c.operator) for c in commands], [("a", ""), ("b", "$(")])
            self.assertFalse(any(c.coarse for c in commands))
            self.assertTrue(commands[1].redirects == (shell_parse.Redirect("<<", lines),))
            texts.append(text)
        assert_linear(self, _cost(shell_parse.scan_commands), *texts)

    def test_reads_deep_arithmetic_nesting_without_recursion_error(self):
        shell_parse.scan_commands.cache_clear()
        # The text has openers only, so it holds no command.
        self.assertEqual(shell_parse.scan_commands(_fill("$((")), ())


if __name__ == "__main__":
    unittest.main()
