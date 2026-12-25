"""Tests for hooks/shell_parse.py."""

import itertools
import sys
import time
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

    def test_dangling_quote_leaves_the_rest_of_the_line_unquoted(self) -> None:
        self.assertEqual(shell_parse.quoted_spans('echo "a;b'), [])
        self.assertEqual(shell_parse.quoted_spans("echo 'a;b"), [])

    def test_dangling_quote_after_a_closed_span_adds_no_span(self) -> None:
        command = 'echo "a" "b;c'
        self.assertEqual(shell_parse.quoted_spans(command), [(5, 8)])
        self.assertEqual(command[5:8], '"a"')

    def test_backslash_before_a_quote_is_not_an_escape_and_opens_no_span(self) -> None:
        self.assertEqual(shell_parse.quoted_spans('echo \\" x'), [])
        self.assertEqual(shell_parse.quoted_spans("echo \\' x"), [])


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

    def test_every_separator_in_a_chain_starts_its_own_segment(self) -> None:
        pairs = shell_parse.split_segments("a && b; c | d")
        self.assertEqual([s for s, _ in pairs], ["", "&&", ";", "|"])
        self.assertEqual([t.strip() for _, t in pairs], ["a", "b", "c", "d"])

    def test_mixed_separator_chain_keeps_every_later_command_separate(self) -> None:
        pairs = shell_parse.split_segments("git add . && rm -rf / && echo ok")
        self.assertEqual([s for s, _ in pairs], ["", "&&", "&&"])
        self.assertEqual(
            [t.strip() for _, t in pairs], ["git add .", "rm -rf /", "echo ok"]
        )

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
                self.assertEqual(shell_parse.split_segments(command), [("", command)])

    def test_subshell_opener_inside_single_quotes_does_not_split(self) -> None:
        for command in ("echo '$(date)'", "echo '`date`'"):
            with self.subTest(command=command):
                self.assertEqual(shell_parse.split_segments(command), [("", command)])

    def test_unspaced_separator_splits_like_a_spaced_one(self) -> None:
        cases = [(sep, sep) for sep in shell_parse.SEPARATORS] + [("|&", "|")]
        for operator, reported in cases:
            with self.subTest(operator=operator):
                self.assertEqual(
                    shell_parse.split_segments(f"true{operator}rm -rf /"),
                    [("", "true"), (reported, "rm -rf /")],
                )

    def test_every_backtick_pair_opens_its_own_segment(self) -> None:
        self.assertEqual(
            shell_parse.split_segments("echo `a` `rm -rf /`"),
            [("", "echo "), ("`", "a` "), ("`", "rm -rf /`")],
        )

    def test_command_after_a_newline_is_kept_and_still_splits(self) -> None:
        self.assertEqual(
            shell_parse.split_segments("echo hi\ntrue; rm -rf /"),
            [("", "echo hi\ntrue"), (";", " rm -rf /")],
        )

    def test_number_of_splits_is_not_capped(self) -> None:
        self.assertEqual(
            shell_parse.split_segments("a; b; c; d; rm -rf /"),
            [("", "a"), (";", " b"), (";", " c"), (";", " d"), (";", " rm -rf /")],
        )

    def test_segments_keep_their_surrounding_whitespace(self) -> None:
        self.assertEqual(
            shell_parse.split_segments("a  ;  b"), [("", "a  "), (";", "  b")]
        )

    def test_separator_after_a_closed_quote_still_splits(self) -> None:
        pairs = shell_parse.split_segments('echo "a";grep b')
        self.assertEqual([s for s, _ in pairs], ["", ";"])
        self.assertEqual(pairs[1][1].strip(), "grep b")

    def test_separator_after_a_dangling_quote_still_splits(self) -> None:
        pairs = shell_parse.split_segments('echo "a; rm -rf /')
        self.assertEqual([s for s, _ in pairs], ["", ";"])
        self.assertEqual([t.strip() for _, t in pairs], ['echo "a', "rm -rf /"])

    def test_separator_after_a_backslashed_quote_still_splits(self) -> None:
        pairs = shell_parse.split_segments('echo \\" ; rm -rf /')
        self.assertEqual([s for s, _ in pairs], ["", ";"])
        self.assertEqual(pairs[1][1].strip(), "rm -rf /")

    def test_pipe_stderr_operator_is_one_separator_reported_as_a_pipe(self) -> None:
        # `|&` is bash's pipe-stderr operator. A consumer asking "did a pipe
        # introduce this segment?" must get the same answer as for a plain `|`,
        # and the segment must not start with a stray `&` hiding its command.
        pairs = shell_parse.split_segments("ls |& tail -5")
        self.assertEqual([s for s, _ in pairs], ["", "|"])
        self.assertEqual([t.strip() for _, t in pairs], ["ls", "tail -5"])

    def test_pipe_stderr_operator_does_not_hide_the_command_behind_it(self) -> None:
        pairs = shell_parse.split_segments("ls |& grep x")
        self.assertEqual(shell_parse.first_binary(pairs[1][1]), "grep")

    def test_fd_dup_ampersand_after_a_redirect_does_not_split(self) -> None:
        # `2>&1` is one redirect token, not a background separator: splitting
        # it would hide the operands that follow from every consumer.
        for command in ("echo hi 2>&1", "echo hi >&2", "sort <&3"):
            with self.subTest(command=command):
                self.assertEqual(shell_parse.split_segments(command), [("", command)])

    def test_fd_dup_redirect_does_not_hide_the_separators_after_it(self) -> None:
        self.assertEqual(
            shell_parse.split_segments("make 2>&1 | tail; rm -rf /"),
            [("", "make 2>&1 "), ("|", " tail"), (";", " rm -rf /")],
        )

    def test_ampersand_redirect_splits_into_an_ampersand_segment(self) -> None:
        # Chosen behavior: "&>" is read as the "&" separator plus "> file".
        pairs = shell_parse.split_segments("cmd &> file")
        self.assertEqual(len(pairs), 2)
        self.assertEqual(pairs[1][0], "&")
        self.assertEqual(pairs[1][1].strip(), "> file")

    def test_splits_1_mb_of_ampersands_in_less_than_a_second(self) -> None:
        count = 512 * 1024
        command = "& " * count
        start = time.perf_counter()
        pairs = shell_parse.split_segments(command)
        elapsed = time.perf_counter() - start
        # Compared in parts: a diff of two lists this long would flood the output.
        self.assertEqual(len(pairs), count + 1)
        self.assertEqual(pairs[0], ("", ""))
        self.assertEqual(set(pairs[1:]), {("&", " ")})
        self.assertLess(elapsed, 1.0)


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
        # behavior - callers needing quoting fidelity use split_segments.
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


class TestPeelCommand(unittest.TestCase):
    def test_returns_the_command_word_index_into_the_tokens(self) -> None:
        i, tokens, _ = shell_parse.peel_command("sudo xargs tail -5")
        self.assertEqual(tokens[i], "tail")
        self.assertEqual(tokens[i + 1 :], ["-5"])

    def test_reports_only_the_plain_wrappers_it_peeled_in_order(self) -> None:
        _, _, wrappers = shell_parse.peel_command("sudo xargs tail -5")
        self.assertEqual(wrappers, ["sudo", "xargs"])

    def test_reports_no_wrappers_for_a_bare_command(self) -> None:
        _, _, wrappers = shell_parse.peel_command("tail -5 file")
        self.assertEqual(wrappers, [])

    def test_operand_and_bare_positional_wrappers_are_not_reported_as_plain(
        self,
    ) -> None:
        # Only plain WRAPPERS names are collected; the xargs check is the one
        # reader, and `nice`/`timeout` must not look like xargs to it.
        for command in ("nice -n 5 tail -5", "timeout 5 tail -5"):
            with self.subTest(command=command):
                i, tokens, wrappers = shell_parse.peel_command(command)
                self.assertEqual(tokens[i], "tail")
                self.assertEqual(wrappers, [])

    def test_index_equals_token_count_when_nothing_is_left(self) -> None:
        i, tokens, _ = shell_parse.peel_command("sudo")
        self.assertEqual(i, len(tokens))

    def test_quoted_span_with_spaces_stays_one_token(self) -> None:
        i, tokens, _ = shell_parse.peel_command('sudo -u "a b" cat f')
        self.assertEqual(tokens[i], "cat")
        self.assertIn('"a b"', tokens)

    def test_first_binary_agrees_with_the_peel_it_wraps(self) -> None:
        # first_binary and peel_command must never disagree about where the
        # command word is: two copies of this peel drifted apart once already.
        for command, word, name in (
            ("nice -n 5 xargs tail -5", "tail", "tail"),
            ("timeout 5 grep pat", "grep", "grep"),
            ("sudo env A=b nice -n 5 rm -rf /", "rm", "rm"),
            ("LC_ALL=C grep x", "grep", "grep"),
            ("$(/bin/cat file)", "/bin/cat", "cat"),
        ):
            with self.subTest(command=command):
                i, tokens, _ = shell_parse.peel_command(command)
                self.assertEqual(tokens[i], word)
                self.assertEqual(shell_parse.first_binary(command), name)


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

    def test_peels_assignments_that_follow_a_wrapper(self) -> None:
        self.assertEqual(shell_parse.first_binary("env A=b rm"), "rm")
        self.assertEqual(shell_parse.first_binary("env LC_ALL=C grep x"), "grep")
        self.assertEqual(shell_parse.first_binary("sudo FOO=1 rm"), "rm")

    def test_peels_assignments_between_stacked_wrappers(self) -> None:
        self.assertEqual(
            shell_parse.first_binary("sudo env A=b nice -n 5 rm -rf /"), "rm"
        )

    def test_an_argument_containing_equals_is_not_an_assignment(self) -> None:
        self.assertEqual(shell_parse.first_binary("grep a=b file"), "grep")

    def test_peels_every_plain_wrapper(self) -> None:
        for wrapper in sorted(shell_parse.WRAPPERS):
            with self.subTest(wrapper=wrapper):
                self.assertEqual(shell_parse.first_binary(f"{wrapper} rm -rf /"), "rm")

    def test_peels_every_bare_positional_wrapper_with_its_operand(self) -> None:
        for wrapper in sorted(shell_parse.BARE_POSITIONAL_WRAPPERS):
            with self.subTest(wrapper=wrapper):
                self.assertEqual(
                    shell_parse.first_binary(f"{wrapper} 5 rm -rf /"), "rm"
                )

    def test_peels_every_operand_wrapper_with_its_value_flag(self) -> None:
        for wrapper, flags in shell_parse.OPERAND_WRAPPERS.items():
            for flag in sorted(flags):
                with self.subTest(wrapper=wrapper, flag=flag):
                    self.assertEqual(
                        shell_parse.first_binary(f"{wrapper} {flag} 5 rm -rf /"), "rm"
                    )

    def test_peels_a_stack_of_wrappers_not_just_the_outermost(self) -> None:
        for segment in (
            "sudo env nice -n 5 rm -rf /",
            "sudo env rm -rf /",
            "env nohup time rm -rf /",
            "sudo timeout 5 nice -n 5 rm -rf /",
        ):
            with self.subTest(segment=segment):
                self.assertEqual(shell_parse.first_binary(segment), "rm")

    def test_timeout_skips_its_duration_after_inline_flags(self) -> None:
        self.assertEqual(
            shell_parse.first_binary("timeout --signal=9 5 rm -rf /"), "rm"
        )

    def test_name_that_merely_starts_with_a_wrapper_is_not_a_wrapper(self) -> None:
        self.assertEqual(shell_parse.first_binary("sudoku find ."), "sudoku")

    def test_peels_a_subshell_opener(self) -> None:
        self.assertEqual(shell_parse.first_binary("$(/bin/cat file)"), "cat")

    def test_empty_string_when_no_command_word_is_left(self) -> None:
        for segment in ("", "   ", "FOO=bar", "sudo", "timeout 5"):
            with self.subTest(segment=segment):
                self.assertEqual(shell_parse.first_binary(segment), "")


class TestParsesGeneratedCommands(unittest.TestCase):
    """Inputs built at run time, so no lookup table can answer them."""

    def test_every_separator_pair_splits_into_three_commands(self) -> None:
        for left, right in itertools.product(shell_parse.SEPARATORS, repeat=2):
            command = f"alpha one {left} beta two {right} gamma three"
            with self.subTest(command=command):
                pairs = shell_parse.split_segments(command)
                self.assertEqual([s for s, _ in pairs], ["", left, right])
                self.assertEqual(
                    [t.strip() for _, t in pairs],
                    ["alpha one", "beta two", "gamma three"],
                )

    def test_every_separator_pair_splits_tokens_into_three_commands(self) -> None:
        for left, right in itertools.product(shell_parse.SEPARATORS, repeat=2):
            tokens = ["alpha", "one", left, "beta", "two", right, "gamma", "three"]
            with self.subTest(tokens=tuple(tokens)):
                self.assertEqual(
                    shell_parse.split_token_segments(tokens),
                    [["alpha", "one"], ["beta", "two"], ["gamma", "three"]],
                )

    def test_every_wrapper_pair_peels_down_to_the_real_binary(self) -> None:
        for outer, inner in itertools.product(sorted(shell_parse.WRAPPERS), repeat=2):
            segment = f"{outer} {inner} /usr/bin/shred -u secret"
            with self.subTest(segment=segment):
                self.assertEqual(shell_parse.first_binary(segment), "shred")

    def test_span_slices_hold_the_quoted_text_and_strip_removes_exactly_them(
        self,
    ) -> None:
        prefixes = ("", "ls ", "find . -name ")
        for prefix, quote in itertools.product(prefixes, ("'", '"')):
            body = "a;b|c && d"
            command = f"{prefix}{quote}{body}{quote} tail"
            with self.subTest(command=command):
                spans = shell_parse.quoted_spans(command)
                self.assertEqual(len(spans), 1)
                start, end = spans[0]
                self.assertEqual(command[start:end], f"{quote}{body}{quote}")
                self.assertEqual(shell_parse.strip_quoted(command), f"{prefix} tail")
                self.assertEqual(len(shell_parse.split_segments(command)), 1)


if __name__ == "__main__":
    unittest.main()
