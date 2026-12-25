"""Checks how `scan_commands` reads line continuations (backslash-newline)."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # hooks/

import shell_parse
from test_shell_scan import _command, _ScanTestCase
from test_shell_scan_coarse import _coarse
from test_shell_scan_redirects import _redirected

# "@" in a text below stands for each of these: one and two continuations.
_CONTINUATIONS = ("\\\n", "\\\n\\\n")

# The records of "x=(1)", which makes the text after it coarse.
_ARRAY = (_coarse("x="), _coarse("1", operator="("))


class _ContinuationTestCase(_ScanTestCase):
    def assert_scans_continued(self, cases):
        """assert_scans with every "@" of a text replaced by continuations."""
        for continuation in _CONTINUATIONS:
            self.assert_scans(
                [(text.replace("@", continuation), *expected) for text, *expected in cases]
            )


class TestContinuationAfterDollar(_ContinuationTestCase):
    def test_ansi_c_quote_starts_after_a_continuation(self):
        self.assert_scans_continued(
            [
                ("$@'b' x", _command("b", "x", quoted=(True, False))),
                ("a c$@'d\\ne'", _command("a", "cd\ne", quoted=(False, True))),
                (
                    "echo $@'\\''; rm -rf y #'",
                    _command("echo", "'", quoted=(False, True)),
                    _command("rm", "-rf", "y", operator=";"),
                ),
            ]
        )

    def test_double_dollar_and_continuation_do_not_start_an_ansi_c_quote(self):
        self.assert_scans_continued(
            [
                (
                    "echo $$@'a\\'; b x",
                    _command("echo", "$$a\\", quoted=(False, True)),
                    _command("b", "x", operator=";"),
                )
            ]
        )

    def test_locale_quote_after_a_continuation_is_coarse(self):
        self.assert_scans_continued(
            [
                ('$@"b"', _coarse("$", "b")),
                ('a $@"c d"; e', _coarse("a", "$", "c", "d"), _coarse("e", operator=";")),
            ]
        )

    def test_dollar_and_continuation_stay_text_inside_double_quotes(self):
        self.assert_scans_continued(
            [
                ("\"$@'b'\"", _command("$'b'", quoted=(True,))),
                ("a \"$@'c\\nd'\" e", _command("a", "$'c\\nd'", "e", quoted=(False, True, False))),
            ]
        )

    def test_ansi_c_quote_in_arithmetic_is_coarse_after_a_continuation(self):
        self.assert_scans_continued(
            [
                ("((a $@'b'))", _coarse("a", "$", "b", operator="(")),
                (
                    "((a $@'b')); rm y",
                    _coarse("a", "$", "b", operator="("),
                    _coarse("rm", "y", operator=";"),
                ),
            ]
        )
        self.assert_parsed(["((a 'b'))", "((a $b))"], True)


class TestContinuationInsideAnOperator(_ContinuationTestCase):
    def assert_split_is_coarse(self, cases):
        """The split text gives the coarse records; the joined text is parsed."""
        self.assert_scans_continued(cases)
        self.assert_parsed([text.replace("@", "") for text, *_ in cases], True)

    def test_split_separator_is_coarse(self):
        self.assert_split_is_coarse(
            [
                ("a &@& b x", _coarse("a"), _coarse("b", "x", operator="&&")),
                ("a |@| b x", _coarse("a"), _coarse("b", "x", operator="||")),
                ("a |@& b x", _coarse("a"), _coarse("b", "x", operator="|", previous=0)),
                (
                    "case x in a) b;@; esac",
                    _coarse("case", "x", "in", "a"),
                    _coarse("b", operator=")"),
                    _coarse(operator=";", keywords=("esac",)),
                ),
                # The commands before the split operator are coarse too.
                (
                    "c; a $(d &@& b)",
                    _coarse("c"),
                    _coarse("a", operator=";"),
                    _coarse("d", operator="$("),
                    _coarse("b", operator="&&"),
                ),
            ]
        )

    def test_split_here_document_operator_is_coarse(self):
        rest = (
            _coarse("body", operator="\n"),
            _coarse("E", operator="\n"),
            _coarse("rm", "-rf", "y", operator="\n"),
        )
        lines = "body\nE\nrm -rf y"
        self.assert_split_is_coarse(
            [
                (f"cat <@<E\n{lines}", _coarse("cat", to=[("<<", "E")]), *rest),
                (f"cat <<@-E\n{lines}", _coarse("cat", to=[("<<-", "E")]), *rest),
                (f"cat <@<-E\n{lines}", _coarse("cat", to=[("<<-", "E")]), *rest),
                (f"cat <@<@-E\n{lines}", _coarse("cat", to=[("<<-", "E")]), *rest),
            ]
        )

    def test_split_here_string_operator_is_coarse(self):
        expected = (_coarse("a", to=[("<<<", "E")]), _coarse("b", "x", operator="\n"))
        self.assert_split_is_coarse(
            [(f"a {operator}E\nb x", *expected) for operator in ("<@<<", "<<@<", "<@<@<")]
        )

    def test_split_file_redirect_is_coarse(self):
        cases = []
        for split in (">@>", ">@|", "<@>", ">@&", "<@&", "&@>", "&@>>", "&>@>", "&@>@>"):
            operator = split.replace("@", "")
            cases.append((f"a {split}f b", _coarse("a", "b", to=[(operator, "f")])))
            cases.append(
                (
                    f"a {split} g; rm y",
                    _coarse("a", to=[(operator, "g")]),
                    _coarse("rm", "y", operator=";"),
                )
            )
        self.assert_split_is_coarse(cases)

    def test_split_process_substitution_is_coarse(self):
        self.assert_split_is_coarse(
            [
                ("a <@(b x)", _coarse("a", to=[("<", "")]), _coarse("b", "x", operator="(")),
                (
                    "a >@(b) c",
                    _coarse("a", to=[(">", "")]),
                    _coarse("b", operator="("),
                    _coarse("c", operator=")"),
                ),
            ]
        )
        self.assert_scans_continued(
            [
                (
                    "a ${x:-<@(b)}",
                    _coarse("a", "${x:-", to=[("<", "")]),
                    _coarse("b", operator="("),
                    _coarse(operator=")", keywords=("}",)),
                ),
                (
                    "a ${x:->@(b)}",
                    _coarse("a", "${x:-", to=[(">", "")]),
                    _coarse("b", operator="("),
                    _coarse(operator=")", keywords=("}",)),
                ),
            ]
        )

    def test_split_arithmetic_parentheses_are_coarse(self):
        self.assert_split_is_coarse(
            [
                ("(@(1 + 2))", _coarse("1", "+", "2", operator="(")),
                (
                    "(@(x<<E))\nrm -rf y\nE",
                    _coarse("x", operator="(", to=[("<<", "E")]),
                    _coarse("rm", "-rf", "y", operator=")"),
                    _coarse("E", operator="\n"),
                ),
                ("a $(@(1))", _coarse("a"), _coarse("1", operator="(")),
                ('a "$(@(2))"', _coarse("a"), _coarse("2", operator="(")),
            ]
        )

    def test_continuation_next_to_a_complete_operator_stays_parsed(self):
        self.assert_scans_continued(
            [
                ("a &&@b", _command("a"), _command("b", operator="&&")),
                ("a ||@b", _command("a"), _command("b", operator="||")),
                ("a@&& b", _command("a"), _command("b", operator="&&")),
                ("a |@b", _command("a"), _command("b", operator="|", previous=0)),
                ("a ;@b", _command("a"), _command("b", operator=";")),
                ("a &@ b", _command("a"), _command("b", operator="&")),
                ("a >@f", _redirected("a", to=[(">", "f")])),
                ("a >>@f", _redirected("a", to=[(">>", "f")])),
                (
                    "a <<@E\nx\nE\nb",
                    _redirected("a", to=[("<<", "x\n")]),
                    _command("b", operator="\n"),
                ),
                ("(@a)", _command("a", operator="(")),
                # The digit is the file descriptor, not a word.
                ("a 2@>f", _redirected("a", to=[(">", "f")])),
            ]
        )

    def test_continuation_between_quoted_operator_characters_stays_parsed(self):
        self.assert_scans(
            [
                ("a '&\\\n&' b", _command("a", "&\\\n&", "b", quoted=(False, True, False))),
                ('a "<\\\n<" b', _command("a", "<<", "b", quoted=(False, True, False))),
            ]
        )


class TestContinuationInTheCoarseReading(_ScanTestCase):
    def test_an_even_run_of_backslashes_does_not_join_the_lines(self):
        for count in (2, 4):
            self.assert_scans(
                [
                    (
                        "x=(1); echo a" + "\\" * count + "\nrm -rf y",
                        *_ARRAY,
                        _coarse("echo", "a", operator=";"),
                        _coarse("rm", "-rf", "y", operator="\n"),
                    )
                ]
            )

    def test_an_odd_run_of_backslashes_joins_the_lines(self):
        self.assert_scans(
            [
                (
                    "x=(1); git push \\\n --force",
                    *_ARRAY,
                    _coarse("git", "push", "--force", operator=";"),
                ),
                ("x=(1); echo a\\\nb c", *_ARRAY, _coarse("echo", "ab", "c", operator=";")),
            ]
        )
        for count in (3, 5):
            # The backslashes that are left become blanks.
            text = "x=(1); echo a" + "\\" * count + "\nb c"
            self.assert_scans([(text, *_ARRAY, _coarse("echo", "a", "b", "c", operator=";"))])

    def test_a_line_that_may_end_in_a_comment_does_not_join(self):
        rm = _coarse("rm", "-rf", "y", operator="\n")
        self.assert_scans(
            [
                (
                    "x=(1) # note \\\nrm -rf y",
                    *_ARRAY,
                    _coarse("#", "note", operator=")"),
                    rm,
                ),
                (
                    "x=(1); a # b c \\\nrm -rf y",
                    *_ARRAY,
                    _coarse("a", "#", "b", "c", operator=";"),
                    rm,
                ),
                # The coarse reading does not track quotes.
                (
                    'x=(1); a " # b" \\\nrm -rf y',
                    *_ARRAY,
                    _coarse("a", "#", "b", operator=";"),
                    rm,
                ),
                # The "#" is the first character of its line.
                ("x=(1)\n# c \\\nrm -rf y", *_ARRAY, _coarse("#", "c", operator=")"), rm),
                # The "#" is the first character of the whole text.
                (
                    "# c \\\nrm -rf y; x=(1)",
                    _coarse("#", "c"),
                    rm,
                    _coarse("x=", operator=";"),
                    _coarse("1", operator="("),
                ),
                # No blank after the "#".
                ("x=(1) #note \\\nrm -rf y", *_ARRAY, _coarse("#note", operator=")"), rm),
            ]
        )

    def test_a_hash_after_a_blank_or_an_operator_character_begins_a_comment(self):
        for before in (" ", "\t", ";", "&", "|", "(", ")", "<", ">", "`"):
            for comment in ("# note", "#note"):
                text = f"x=(1); a{before}{comment} \\\nrm -rf y"
                with self.subTest(command=text):
                    commands = shell_parse.scan_commands(text)
                    self.assertEqual(commands[:2], _ARRAY)
                    self.assertEqual(commands[2].words[0], "a")
                    held = commands[-2].words + tuple(r.target for r in commands[-2].redirects)
                    self.assertIn(comment.split()[-1], held)
                    self.assertEqual(commands[-1], _coarse("rm", "-rf", "y", operator="\n"))

    def test_a_hash_inside_a_word_begins_no_comment(self):
        self.assert_scans(
            [
                ("x=(1); a#b \\\nc", *_ARRAY, _coarse("a#b", "c", operator=";")),
                ("x=(1); $# ${#b} \\\nc", *_ARRAY, _coarse("$#", "${#b}", "c", operator=";")),
            ]
        )

    def test_a_comment_does_not_stop_the_joins_of_other_lines(self):
        self.assert_scans(
            [
                (
                    "x=(1); a \\\n b\nc # d \\\ne \\\n f\n# g \\\nh",
                    *_ARRAY,
                    _coarse("a", "b", operator=";"),
                    _coarse("c", "#", "d", operator="\n"),
                    _coarse("e", "f", operator="\n"),
                    _coarse("#", "g", operator="\n"),
                    _coarse("h", operator="\n"),
                )
            ]
        )


if __name__ == "__main__":
    unittest.main()
