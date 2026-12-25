"""Tests for the readers in hooks/shell_parse.py that take scanned words."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # hooks/
import shell_parse


class TestPeelWords(unittest.TestCase):
    def assert_peels(self, rows: list[tuple[list[str], int, str, list[str]]]) -> None:
        """Each row is (words, index, command word, wrappers)."""
        for words, index, word, wrappers in rows:
            with self.subTest(words=words):
                self.assertEqual(shell_parse.peel_words(words), (index, wrappers))
                self.assertEqual(words[index], word)

    def test_finds_the_command_word_behind_plain_wrappers_and_assignments(self) -> None:
        self.assert_peels(
            [
                (["tail", "-5", "file"], 0, "tail", []),
                (["sudo", "xargs", "tail", "-5"], 2, "tail", ["sudo", "xargs"]),
                (["LC_ALL=C", "grep", "x"], 1, "grep", []),
                # The words of `$(/bin/cat file)`: the word keeps its path.
                (["/bin/cat", "file"], 0, "/bin/cat", []),
            ]
        )

    def test_operand_and_bare_positional_wrappers_are_not_reported_as_plain(
        self,
    ) -> None:
        self.assert_peels(
            [
                (["nice", "-n", "5", "tail", "-5"], 3, "tail", []),
                (["timeout", "5", "tail", "-5"], 2, "tail", []),
                (["timeout", "5", "grep", "pat"], 2, "grep", []),
                (["nice", "-n", "5", "xargs", "tail", "-5"], 4, "tail", ["xargs"]),
                (
                    ["sudo", "env", "A=b", "nice", "-n", "5", "rm", "-rf", "/"],
                    6,
                    "rm",
                    ["sudo", "env"],
                ),
            ]
        )

    def test_index_equals_word_count_when_no_command_word_is_left(self) -> None:
        for words, wrappers in (
            ([], []),
            (["sudo"], ["sudo"]),
            (["/usr/bin/sudo", "env"], ["sudo", "env"]),
            (["FOO=bar"], []),
            (["timeout", "5"], []),
        ):
            with self.subTest(words=words):
                self.assertEqual(shell_parse.peel_words(words), (len(words), wrappers))

    def test_path_qualified_wrapper_is_peeled_and_reported_by_basename(self) -> None:
        self.assert_peels(
            [
                (["/usr/bin/sudo", "tail", "-5"], 1, "tail", ["sudo"]),
                (["sudo", "/usr/bin/xargs", "rm"], 2, "rm", ["sudo", "xargs"]),
                (["./env", "A=b", "/bin/rm", "x"], 2, "/bin/rm", ["env"]),
                (["/usr/bin/nice", "-n", "5", "tail"], 3, "tail", []),
                (["/opt/bin/timeout", "5", "grep", "x"], 2, "grep", []),
            ]
        )

    def test_word_that_only_resembles_a_wrapper_is_the_command_word(self) -> None:
        self.assert_peels(
            [
                (["sudoku", "tail"], 0, "sudoku", []),
                (["/usr/bin/sudoku", "tail"], 0, "/usr/bin/sudoku", []),
                (["/opt/sudo/run", "tail"], 0, "/opt/sudo/run", []),
                (["/usr/bin/nicer", "-n", "5", "tail"], 0, "/usr/bin/nicer", []),
                (["timeouts", "5", "tail"], 0, "timeouts", []),
                # A wrapper name after the command word is an argument.
                (["grep", "/usr/bin/sudo", "A=b"], 0, "grep", []),
            ]
        )

    def test_assignment_of_a_wrapper_path_is_not_a_wrapper(self) -> None:
        self.assert_peels(
            [
                (["A=/usr/bin/sudo", "tail"], 1, "tail", []),
                (["env", "A=/usr/bin/xargs", "rm"], 2, "rm", ["env"]),
                # Not a variable name, so not an assignment.
                (["1A=b", "tail"], 0, "1A=b", []),
            ]
        )

    def test_word_after_a_wrapper_flag_is_not_skipped_for_its_quote(self) -> None:
        self.assert_peels(
            [
                (["sudo", "-u", '"a b"', "cat", "f"], 2, '"a b"', ["sudo"]),
                (["sudo", "-u", "a b", "cat", "f"], 2, "a b", ["sudo"]),
                (["xargs", "-I", "'{}'", "rm"], 2, "'{}'", ["xargs"]),
                (["/usr/bin/sudo", "-u", '"a', "cat"], 2, '"a', ["sudo"]),
            ]
        )

    def test_quote_characters_are_part_of_the_word(self) -> None:
        self.assert_peels(
            [
                (['"sudo"', "tail"], 0, '"sudo"', []),
                (["sudo", "'env'", "tail"], 1, "'env'", ["sudo"]),
            ]
        )

    def test_every_plain_wrapper_is_peeled_and_reported(self) -> None:
        self.assertTrue(shell_parse.WRAPPERS)
        self.assert_peels(
            [([w, "rm"], 1, "rm", [w]) for w in sorted(shell_parse.WRAPPERS)]
        )

    def test_nice_skips_a_value_only_after_its_n_flag(self) -> None:
        self.assert_peels(
            [
                (["nice", "rm", "-rf", "/"], 1, "rm", []),
                (["nice", "-5", "rm", "-rf"], 2, "rm", []),
            ]
        )

    def test_timeout_skips_its_flags_and_one_duration_then_peels_on(self) -> None:
        self.assert_peels(
            [
                (["timeout", "--foreground", "5", "rm"], 3, "rm", []),
                (["timeout", "5", "sudo", "rm"], 3, "rm", ["sudo"]),
            ]
        )

    def test_every_leading_flag_of_a_wrapper_is_skipped(self) -> None:
        self.assert_peels([(["sudo", "-E", "-n", "rm"], 3, "rm", ["sudo"])])

    def test_lowercase_and_digit_assignments_are_all_skipped(self) -> None:
        self.assert_peels([(["foo=1", "A1=x", "rm"], 2, "rm", [])])

    def test_index_stays_within_the_words_when_an_operand_is_missing(self) -> None:
        for words, expected in (
            (["timeout"], (1, [])),
            (["nice", "-n"], (2, [])),
        ):
            with self.subTest(words=words):
                self.assertEqual(shell_parse.peel_words(words), expected)

    def test_repeated_wrapper_is_reported_each_time(self) -> None:
        self.assert_peels([(["sudo", "sudo", "rm"], 2, "rm", ["sudo", "sudo"])])

    def test_reads_a_tuple_and_leaves_a_list_as_it_was(self) -> None:
        self.assertEqual(
            shell_parse.peel_words(("sudo", "env", "A=b", "rm")), (3, ["sudo", "env"])
        )
        words = ["/usr/bin/sudo", "A=b", "rm", "-rf"]
        shell_parse.peel_words(words)
        self.assertEqual(words, ["/usr/bin/sudo", "A=b", "rm", "-rf"])


if __name__ == "__main__":
    unittest.main()
