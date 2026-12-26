"""Tests for hooks/shell_parse.py."""

import itertools
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # hooks/
import shell_parse


class TestConstants(unittest.TestCase):
    def test_separators_are_the_five_operators_longest_first(self) -> None:
        self.assertEqual(shell_parse.SEPARATORS, ("&&", "||", ";", "|", "&"))

    def test_wrappers_set(self) -> None:
        self.assertEqual(
            shell_parse.WRAPPERS,
            frozenset(
                {"xargs", "time", "sudo", "command", "env", "nohup", "stdbuf", "doas"}
            ),
        )

    def test_bare_positional_wrappers_holds_timeout_only(self) -> None:
        self.assertEqual(shell_parse.BARE_POSITIONAL_WRAPPERS, frozenset({"timeout"}))


class TestRemovedReaders(unittest.TestCase):
    def test_module_no_longer_exposes_the_readers_without_a_caller(self) -> None:
        for name in (
            "quoted_spans",
            "split_segments",
            "peel_command",
            "first_binary",
            "OPERAND_WRAPPERS",
        ):
            with self.subTest(name=name):
                self.assertFalse(hasattr(shell_parse, name))


class TestStripQuoted(unittest.TestCase):
    def test_removes_every_quoted_span(self) -> None:
        self.assertEqual(shell_parse.strip_quoted('echo "ab" \'cd\''), "echo  ")

    def test_leaves_an_unquoted_command_unchanged(self) -> None:
        self.assertEqual(shell_parse.strip_quoted("echo a;b"), "echo a;b")

    def test_removes_several_spans_of_mixed_quotes_keeping_the_text_between(
        self,
    ) -> None:
        self.assertEqual(
            shell_parse.strip_quoted('echo "a;b" && grep \'x|y\' f'),
            "echo  && grep  f",
        )

    def test_dangling_quote_is_not_removed(self) -> None:
        self.assertEqual(shell_parse.strip_quoted('echo "a;b'), 'echo "a;b')
        self.assertEqual(shell_parse.strip_quoted('echo "a" "b;c'), 'echo  "b;c')
        self.assertEqual(shell_parse.strip_quoted("echo 'a;b"), "echo 'a;b")

    def test_backslash_before_a_quote_is_not_an_escape(self) -> None:
        self.assertEqual(shell_parse.strip_quoted('echo \\" a "b c"'), 'echo \\b c"')

    def test_removes_only_the_quoted_text_of_each_command(self) -> None:
        cases = (
            ('echo "a;b" && grep \'x|y\' f', "echo  && grep  f"),
            ("grep 'needle' file", "grep  file"),
            ("ls -l", "ls -l"),
        )
        for command, stripped in cases:
            with self.subTest(command=command):
                self.assertEqual(shell_parse.strip_quoted(command), stripped)


class TestTokenize(unittest.TestCase):
    def test_returns_none_on_unterminated_single_quote(self) -> None:
        self.assertIsNone(shell_parse.tokenize("echo 'unterminated"))

    def test_returns_none_on_unterminated_double_quote(self) -> None:
        self.assertIsNone(shell_parse.tokenize('grep "pat file'))

    def test_returns_token_list_for_a_well_formed_command(self) -> None:
        self.assertEqual(
            shell_parse.tokenize('grep -e "a b" file'), ["grep", "-e", "a b", "file"]
        )
        self.assertEqual(shell_parse.tokenize("ls -l"), ["ls", "-l"])

    def test_only_quoting_errors_are_swallowed(self) -> None:
        # A non-string command is a programming error, not a quoting error:
        # it must surface instead of being reported as "unparseable".
        tokenize = shell_parse.tokenize
        with self.assertRaises((AttributeError, TypeError)):
            tokenize(object())

    def test_comments_keyword_is_keyword_only(self) -> None:
        with self.assertRaises(TypeError):
            shell_parse.tokenize("echo hi # note", True)

    def test_comments_flag_reaches_the_tokenizer(self) -> None:
        self.assertEqual(
            shell_parse.tokenize("echo hi # note", comments=True), ["echo", "hi"]
        )
        default = shell_parse.tokenize("echo hi # note")
        self.assertIsNotNone(default)
        self.assertIn("#", "".join(default))


class TestSplitTokenSegments(unittest.TestCase):
    def test_every_separator_token_splits_the_token_list(self) -> None:
        for sep in shell_parse.SEPARATORS:
            with self.subTest(separator=sep):
                tokens = ["echo", "a", sep, "grep", "b", sep, "wc", "-l"]
                self.assertEqual(
                    shell_parse.split_token_segments(tokens),
                    [["echo", "a"], ["grep", "b"], ["wc", "-l"]],
                )

    def test_three_commands_yield_three_segments(self) -> None:
        self.assertEqual(
            shell_parse.split_token_segments(["a", "&&", "b", "&&", "c"]),
            [["a"], ["b"], ["c"]],
        )
        self.assertEqual(
            shell_parse.split_token_segments(
                ["git", "add", ".", ";", "rm", "-rf", "/", "|", "tee", "log"]
            ),
            [["git", "add", "."], ["rm", "-rf", "/"], ["tee", "log"]],
        )

    def test_trailing_separator_leaves_no_extra_command(self) -> None:
        result = shell_parse.split_token_segments(["echo", "a", "&&"])
        self.assertEqual([seg for seg in result if seg], [["echo", "a"]])

    def test_token_list_without_a_separator_is_one_segment(self) -> None:
        self.assertEqual(
            shell_parse.split_token_segments(["grep", "pat", "file"]),
            [["grep", "pat", "file"]],
        )

    def test_separator_inside_a_token_does_not_split(self) -> None:
        self.assertEqual(
            shell_parse.split_token_segments(["echo", "a&&b;c"]), [["echo", "a&&b;c"]]
        )

    def test_a_quoted_separator_that_is_its_own_token_splits_by_design(self) -> None:
        # shlex.split('echo ";" x') gives ["echo", ";", "x"]: the quoting is
        # gone, so this level cannot tell it from a real separator. Chosen
        # behavior.
        self.assertEqual(
            shell_parse.split_token_segments(["echo", ";", "x"]), [["echo"], ["x"]]
        )

    def test_empty_token_list_yields_no_tokens(self) -> None:
        result = shell_parse.split_token_segments([])
        self.assertEqual([seg for seg in result if seg], [])

    def test_consecutive_separators_keep_the_commands_apart(self) -> None:
        result = shell_parse.split_token_segments(
            ["echo", "a", "&&", "||", "grep", "b"]
        )
        self.assertEqual([seg for seg in result if seg], [["echo", "a"], ["grep", "b"]])

    def test_consecutive_separators_do_not_merge_the_commands_after_them(self) -> None:
        result = shell_parse.split_token_segments(
            ["echo", "a", "&&", "&&", "rm", "-rf", "/", ";", "echo", "ok"]
        )
        self.assertEqual(
            [seg for seg in result if seg],
            [["echo", "a"], ["rm", "-rf", "/"], ["echo", "ok"]],
        )


class TestParsesGeneratedCommands(unittest.TestCase):
    """Inputs built at run time, so no lookup table can answer them."""

    def test_every_separator_pair_splits_tokens_into_three_commands(self) -> None:
        for left, right in itertools.product(shell_parse.SEPARATORS, repeat=2):
            tokens = ["alpha", "one", left, "beta", "two", right, "gamma", "three"]
            with self.subTest(tokens=tuple(tokens)):
                self.assertEqual(
                    shell_parse.split_token_segments(tokens),
                    [["alpha", "one"], ["beta", "two"], ["gamma", "three"]],
                )

    def test_strip_removes_exactly_the_quoted_text(self) -> None:
        prefixes = ("", "ls ", "find . -name ")
        for prefix, quote in itertools.product(prefixes, ("'", '"')):
            body = "a;b|c && d"
            command = f"{prefix}{quote}{body}{quote} tail"
            with self.subTest(command=command):
                self.assertEqual(shell_parse.strip_quoted(command), f"{prefix} tail")


if __name__ == "__main__":
    unittest.main()
