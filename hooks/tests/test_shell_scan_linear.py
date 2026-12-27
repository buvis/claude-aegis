"""Checks that the run time of `scan_commands` grows linearly with the text."""

import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # hooks/

import shell_parse

SIZE = 300 * 1024
# Loose: Python 3.10 with coverage takes 1.1 s. The limit of a whole call is in
# test_scan_time.py.
LIMIT_SECONDS = 5.0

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


def _fill(unit: str) -> str:
    """`unit` repeated to at least SIZE characters."""
    return unit * -(-SIZE // len(unit))


class TestScanIsLinear(unittest.TestCase):
    def test_reads_300_kb_of_each_shape_within_the_limit(self):
        shapes = {
            "one quoted argument": f"echo '{_fill('a ')}'",
            "one word": _fill("a"),
            "one here-document body": f"cat <<E\n{_fill('a b' + chr(10))}E\n",
            "open quote": "'" + _fill("a "),
            **{f"repeated {unit!r}": _fill(unit) for unit in _REPEATED},
        }
        for name, text in shapes.items():
            with self.subTest(name):
                shell_parse.scan_commands.cache_clear()
                start = time.perf_counter()
                shell_parse.scan_commands(text)
                self.assertLess(time.perf_counter() - start, LIMIT_SECONDS)

    def test_reads_300_kb_of_cut_git_calls_within_the_limit(self):
        for unit in ("git $(a) ", "git -C $(a)", "git -C $(", "git `", "git $(a)'b'", "(git `)"):
            with self.subTest(unit):
                text = "a=(1); " + _fill(unit)
                shell_parse.scan_commands.cache_clear()
                start = time.perf_counter()
                shell_parse.git_calls(shell_parse.scan_commands(text))
                self.assertLess(time.perf_counter() - start, LIMIT_SECONDS)

    def test_reads_a_long_delimiter_and_many_lines_in_a_substitution_within_the_limit(self):
        # About 3 MB: one half is the delimiter (twice), one half is the lines.
        delimiter = "d" * 750_000
        lines = "x\n" * 750_000
        shell_parse.scan_commands.cache_clear()
        start = time.perf_counter()
        commands = shell_parse.scan_commands(f"a $(b <<{delimiter}\n{lines}{delimiter}\n)")
        self.assertLess(time.perf_counter() - start, LIMIT_SECONDS)
        # The text is read exactly; assertTrue keeps the 3 MB out of a failure.
        self.assertEqual([(c.words[0], c.operator) for c in commands], [("a", ""), ("b", "$(")])
        self.assertFalse(any(c.coarse for c in commands))
        self.assertTrue(commands[1].redirects == (shell_parse.Redirect("<<", lines),))

    def test_reads_deep_arithmetic_nesting_without_recursion_error(self):
        shell_parse.scan_commands.cache_clear()
        # The text has openers only, so it holds no command.
        self.assertEqual(shell_parse.scan_commands(_fill("$((")), ())


if __name__ == "__main__":
    unittest.main()
