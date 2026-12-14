"""Tests for hooks/shell_parse.py."""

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

    def test_operand_wrappers_maps_nice_to_its_value_flag(self) -> None:
        self.assertEqual(shell_parse.OPERAND_WRAPPERS, {"nice": frozenset({"-n"})})

    def test_bare_positional_wrappers_holds_timeout_only(self) -> None:
        self.assertEqual(shell_parse.BARE_POSITIONAL_WRAPPERS, frozenset({"timeout"}))

    def test_a_wrapper_is_never_both_operand_and_bare_positional(self) -> None:
        overlap = set(shell_parse.OPERAND_WRAPPERS) & set(
            shell_parse.BARE_POSITIONAL_WRAPPERS
        )
        self.assertEqual(overlap, set())


class TestQuotedSpans(unittest.TestCase):
    def test_empty_list_when_command_has_no_quotes(self) -> None:
        self.assertEqual(shell_parse.quoted_spans("echo a;b"), [])
        self.assertEqual(shell_parse.quoted_spans(""), [])

    def test_returns_offsets_of_several_spans_in_order(self) -> None:
        command = 'echo "ab" \'cd\''
        self.assertEqual(shell_parse.quoted_spans(command), [(5, 9), (10, 14)])

    def test_end_offset_is_exclusive_so_slice_includes_both_quotes(self) -> None:
        command = 'echo "ab" \'cd\''
        spans = shell_parse.quoted_spans(command)
        self.assertEqual(command[spans[0][0] : spans[0][1]], '"ab"')
        self.assertEqual(command[spans[1][0] : spans[1][1]], "'cd'")

    def test_single_span_offsets_differ_from_the_two_span_case(self) -> None:
        command = "grep 'needle' file"
        self.assertEqual(shell_parse.quoted_spans(command), [(5, 13)])
        self.assertEqual(command[5:13], "'needle'")


class TestStripQuoted(unittest.TestCase):
    def test_removes_every_quoted_span(self) -> None:
        self.assertEqual(shell_parse.strip_quoted('echo "ab" \'cd\''), "echo  ")

    def test_leaves_an_unquoted_command_unchanged(self) -> None:
        self.assertEqual(shell_parse.strip_quoted("echo a;b"), "echo a;b")

    def test_agrees_with_quoted_spans_on_the_same_input(self) -> None:
        commands = ('echo "a;b" && grep \'x|y\' f', "grep 'needle' file", "ls -l")
        for command in commands:
            with self.subTest(command=command):
                kept = []
                cursor = 0
                for start, end in shell_parse.quoted_spans(command):
                    kept.append(command[cursor:start])
                    cursor = end
                kept.append(command[cursor:])
                self.assertEqual(shell_parse.strip_quoted(command), "".join(kept))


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


class TestSplitSegments(unittest.TestCase):
    def test_single_pair_with_empty_string_separator_when_no_separator(self) -> None:
        self.assertEqual(
            shell_parse.split_segments("grep pat file"), [("", "grep pat file")]
        )

    def test_first_separator_is_empty_string_not_none(self) -> None:
        first = shell_parse.split_segments("ls -l")[0][0]
        self.assertEqual(first, "")
        self.assertIsNotNone(first)

    def test_every_separator_starts_a_new_segment_and_is_its_separator(self) -> None:
        for sep in shell_parse.SEPARATORS:
            with self.subTest(separator=sep):
                pairs = shell_parse.split_segments(f"echo a {sep} grep b")
                self.assertEqual([s for s, _ in pairs], ["", sep])
                self.assertEqual([t.strip() for _, t in pairs], ["echo a", "grep b"])

    def test_dollar_paren_opens_a_segment_and_is_its_separator(self) -> None:
        pairs = shell_parse.split_segments("echo $(date -u)")
        self.assertEqual([s for s, _ in pairs], ["", "$("])
        self.assertEqual(pairs[0][1].strip(), "echo")
        self.assertEqual(pairs[1][1].strip().rstrip(")"), "date -u")

    def test_backtick_opens_a_segment_and_is_its_separator(self) -> None:
        pairs = shell_parse.split_segments("echo `whoami -x`")
        self.assertEqual([s for s, _ in pairs], ["", "`"])
        self.assertEqual(pairs[0][1].strip(), "echo")
        self.assertEqual(pairs[1][1].strip().rstrip("`"), "whoami -x")

    def test_separator_inside_a_quoted_span_does_not_split(self) -> None:
        for command in ('echo "a;b"', "echo 'a;b'", 'echo "a&&b"', "echo 'a|b'"):
            with self.subTest(command=command):
                self.assertEqual(len(shell_parse.split_segments(command)), 1)

    def test_separator_after_a_closed_quote_still_splits(self) -> None:
        pairs = shell_parse.split_segments('echo "a";grep b')
        self.assertEqual([s for s, _ in pairs], ["", ";"])
        self.assertEqual(pairs[1][1].strip(), "grep b")

    def test_ampersand_redirect_splits_into_an_ampersand_segment(self) -> None:
        # Chosen behavior: "&>" is read as the "&" separator plus "> file".
        pairs = shell_parse.split_segments("cmd &> file")
        self.assertEqual(len(pairs), 2)
        self.assertEqual(pairs[1][0], "&")
        self.assertEqual(pairs[1][1].strip(), "> file")


class TestSplitTokenSegments(unittest.TestCase):
    def test_every_separator_token_splits_the_token_list(self) -> None:
        for sep in shell_parse.SEPARATORS:
            with self.subTest(separator=sep):
                tokens = ["echo", "a", sep, "grep", "b"]
                self.assertEqual(
                    shell_parse.split_token_segments(tokens),
                    [["echo", "a"], ["grep", "b"]],
                )

    def test_token_list_without_a_separator_is_one_segment(self) -> None:
        self.assertEqual(
            shell_parse.split_token_segments(["grep", "pat", "file"]),
            [["grep", "pat", "file"]],
        )

    def test_separator_inside_a_token_does_not_split(self) -> None:
        self.assertEqual(
            shell_parse.split_token_segments(["echo", "a&&b;c"]), [["echo", "a&&b;c"]]
        )

    def test_empty_token_list_yields_no_tokens(self) -> None:
        result = shell_parse.split_token_segments([])
        self.assertEqual([seg for seg in result if seg], [])

    def test_consecutive_separators_keep_the_commands_apart(self) -> None:
        result = shell_parse.split_token_segments(
            ["echo", "a", "&&", "||", "grep", "b"]
        )
        self.assertEqual([seg for seg in result if seg], [["echo", "a"], ["grep", "b"]])


class TestFirstBinary(unittest.TestCase):
    def test_basenames_an_absolute_path(self) -> None:
        self.assertEqual(shell_parse.first_binary("/bin/cat file"), "cat")
        self.assertEqual(shell_parse.first_binary("/usr/local/bin/awk prog"), "awk")

    def test_basename_is_the_whole_last_path_component(self) -> None:
        self.assertEqual(shell_parse.first_binary("/bin/cattle file"), "cattle")

    def test_plain_command_word_is_returned_as_is(self) -> None:
        self.assertEqual(shell_parse.first_binary("grep pat"), "grep")
        self.assertEqual(shell_parse.first_binary("find ."), "find")

    def test_timeout_skips_its_unflagged_duration_operand(self) -> None:
        self.assertEqual(shell_parse.first_binary("timeout 5 grep pat"), "grep")

    def test_name_that_merely_starts_with_timeout_is_not_a_wrapper(self) -> None:
        self.assertEqual(shell_parse.first_binary("timeouts 5 grep pat"), "timeouts")

    def test_nice_skips_the_value_token_of_its_n_flag(self) -> None:
        self.assertEqual(shell_parse.first_binary("nice -n 10 find ."), "find")

    def test_nice_old_style_and_bare_forms_skip_no_positional(self) -> None:
        self.assertEqual(shell_parse.first_binary("nice -5 find ."), "find")
        self.assertEqual(shell_parse.first_binary("nice find ."), "find")

    def test_name_that_merely_starts_with_nice_is_not_a_wrapper(self) -> None:
        self.assertEqual(shell_parse.first_binary("nicer -n 10 find ."), "nicer")

    def test_peels_env_var_assignments(self) -> None:
        self.assertEqual(shell_parse.first_binary("LC_ALL=C grep x"), "grep")
        self.assertEqual(shell_parse.first_binary("LC_ALL=C LANG=C awk prog"), "awk")

    def test_an_argument_containing_equals_is_not_an_assignment(self) -> None:
        self.assertEqual(shell_parse.first_binary("grep a=b file"), "grep")

    def test_peels_plain_wrappers(self) -> None:
        for segment, expected in (("sudo find .", "find"), ("xargs grep pat", "grep")):
            with self.subTest(segment=segment):
                self.assertEqual(shell_parse.first_binary(segment), expected)

    def test_name_that_merely_starts_with_a_wrapper_is_not_a_wrapper(self) -> None:
        self.assertEqual(shell_parse.first_binary("sudoku find ."), "sudoku")

    def test_peels_a_subshell_opener(self) -> None:
        self.assertEqual(shell_parse.first_binary("$(/bin/cat file)"), "cat")

    def test_empty_string_when_no_command_word_is_left(self) -> None:
        for segment in ("", "   ", "FOO=bar", "sudo", "timeout 5"):
            with self.subTest(segment=segment):
                self.assertEqual(shell_parse.first_binary(segment), "")


if __name__ == "__main__":
    unittest.main()
