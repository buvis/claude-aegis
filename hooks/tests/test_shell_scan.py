import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # hooks/

import shell_parse


def _command(
    *words,
    operator="",
    keywords=(),
    quoted=None,
    parent=None,
    previous=None,
    in_quotes=False,
):
    """The exact Command the scanner must return, at the top level by default."""
    return shell_parse.Command(
        operator=operator,
        keywords=keywords,
        words=words,
        quoted=(False,) * len(words) if quoted is None else quoted,
        redirects=(),
        parent=parent,
        previous=previous,
        coarse=False,
        in_quotes=in_quotes,
    )


def _names(tokens) -> list[str]:
    return re.findall(r"\w+", " ".join(tokens))


def _is_subsequence(names, text_names) -> bool:
    remaining = iter(text_names)
    return all(name in remaining for name in names)


def _is_parsed(command: str) -> bool:
    """False when the scanner marked its reading as coarse. Every caller passes
    text with a word in it, so an empty result is a failure, not a pass. A
    coarse reading is coarse in every command, and it must still hold every
    name of the text, in order. A Command does not say where a redirect stood
    between the words, so words and targets are each checked in text order."""
    commands = shell_parse.scan_commands(command)
    if not commands:
        raise AssertionError(f"no command returned for {command!r}")
    if not any(c.coarse for c in commands):
        return True
    if not all(c.coarse for c in commands):
        raise AssertionError(f"only a part of {command!r} is coarse: {commands!r}")
    text_names = _names([command])
    start = 0
    for c in commands:
        words = _names(c.keywords + c.words)
        targets = _names(redirect.target for redirect in c.redirects)
        end = start + len(words) + len(targets)
        piece = text_names[start:end]
        if sorted(words + targets) != sorted(piece) or not (
            _is_subsequence(words, piece) and _is_subsequence(targets, piece)
        ):
            raise AssertionError(
                f"coarse reading of {command!r} lost text: {commands!r}"
            )
        start = end
    if start != len(text_names):
        raise AssertionError(f"coarse reading of {command!r} lost text: {commands!r}")
    return False


class _ScanTestCase(unittest.TestCase):
    def assert_scans(self, cases):
        """cases: (command text, expected Command, ...) tuples."""
        for text, *expected in cases:
            with self.subTest(command=text):
                self.assertEqual(shell_parse.scan_commands(text), tuple(expected))

    def assert_parsed(self, commands, parsed):
        for text in commands:
            with self.subTest(command=text):
                self.assertIs(_is_parsed(text), parsed)


class TestScanWords(_ScanTestCase):
    def test_text_without_a_command_gives_no_commands(self):
        self.assert_scans([("",), (" \t ",), ("\n\n",), ("# only a comment",)])

    def test_only_space_and_tab_separate_words(self):
        self.assert_scans(
            [
                ("ls", _command("ls")),
                ("  git \t push  origin ", _command("git", "push", "origin")),
                ("a\r b", _command("a\r", "b")),
            ],
        )

    def test_hash_inside_a_word_is_not_a_comment(self):
        self.assert_scans(
            [
                (
                    "git push origin feature#1 -f",
                    _command("git", "push", "origin", "feature#1", "-f"),
                ),
                ('a ""#b c', _command("a", "#b", "c", quoted=(False, True, False))),
                ("a \\#b c", _command("a", "#b", "c", quoted=(False, True, False))),
            ],
        )

    def test_comment_ends_before_the_newline(self):
        self.assert_scans(
            [
                ("a # don't\nb", _command("a"), _command("b", operator="\n")),
                ("a #b; c", _command("a")),
                ('a;# "x\nb', _command("a"), _command("b", operator=";")),
                # A backslash in a comment does not continue the line.
                ("a # c \\\nb", _command("a"), _command("b", operator="\n")),
            ],
        )

    def test_backslash_makes_the_next_character_literal(self):
        self.assert_scans(
            [
                (
                    "find . -exec rm \\; -print",
                    _command(
                        "find",
                        ".",
                        "-exec",
                        "rm",
                        ";",
                        "-print",
                        quoted=(False, False, False, False, True, False),
                    ),
                ),
                ("a\\ b c", _command("a b", "c", quoted=(True, False))),
                (
                    "a \\\\; b",
                    _command("a", "\\", quoted=(False, True)),
                    _command("b", operator=";"),
                ),
            ],
        )

    def test_lone_backslash_at_the_end_stays(self):
        (command,) = shell_parse.scan_commands("a b\\")
        # Whether the lone backslash marks its word as quoted is not specified.
        self.assertIn(command.quoted, ((False, False), (False, True)))
        self.assertEqual(command, _command("a", "b\\", quoted=command.quoted))

    def test_line_continuation_is_removed_and_does_not_quote(self):
        self.assert_scans(
            [
                ("git push \\\n  -f", _command("git", "push", "-f")),
                ("git pu\\\nsh", _command("git", "push")),
                ('a "b\\\nc"', _command("a", "bc", quoted=(False, True))),
            ],
        )

    def test_empty_quotes_make_an_empty_word(self):
        self.assert_scans(
            [
                ('a "" b', _command("a", "", "b", quoted=(False, True, False))),
                ("a b ''", _command("a", "b", "", quoted=(False, False, True))),
            ],
        )

    def test_quotes_hide_separators_blanks_and_comments(self):
        self.assert_scans(
            [
                (
                    "a 'b; c' \"d && e\" f",
                    _command(
                        "a", "b; c", "d && e", "f", quoted=(False, True, True, False)
                    ),
                ),
                (
                    "a '# b\n(c' d",
                    _command("a", "# b\n(c", "d", quoted=(False, True, False)),
                ),
                ("x'y'\"z\"w v", _command("xyzw", "v", quoted=(True, False))),
            ],
        )

    def test_backslash_rules_differ_between_single_and_double_quotes(self):
        self.assert_scans(
            [
                (r"a 'b\$\x'", _command("a", r"b\$\x", quoted=(False, True))),
                (r'a "\$\`\"\\"', _command("a", '$`"\\', quoted=(False, True))),
                (r'a "\x\;"', _command("a", r"\x\;", quoted=(False, True))),
            ],
        )

    def test_variable_name_stays_as_written(self):
        self.assert_scans(
            [
                (
                    '$cmd "$arg" x$y',
                    _command("$cmd", "$arg", "x$y", quoted=(False, True, False)),
                )
            ],
        )

    def test_ansi_c_quote_decodes_escapes(self):
        cases = [
            (r"a\nb", "a\nb"),
            (r"\t\r\\\'\"", "\t\r\\'\""),
            (r"\a\b\e\f\v", "\a\b\x1b\f\v"),
            # One and two hex digits; the third digit is text.
            (r"\x9.\x414", "\t.A4"),
            (r"\u41.\u00e95", "A.\u00e95"),
            (r"\U41.\U0001F6005", "A.\U0001f6005"),
            (r"\7.\1018", "\a.A8"),
            # At most three octal digits; the fourth digit is text.
            (r"\1011", "A1"),
        ]
        for body, decoded in cases:
            with self.subTest(body=body):
                self.assertEqual(
                    shell_parse.scan_commands(f"echo $'{body}' z"),
                    (_command("echo", decoded, "z", quoted=(False, True, False)),),
                )

    def test_ansi_c_quote_keeps_unknown_escapes_as_written(self):
        for body in (r"\q", r"\xg", r"\U00110000"):
            with self.subTest(body=body):
                self.assertEqual(
                    shell_parse.scan_commands(f"echo $'{body}'"),
                    (_command("echo", body, quoted=(False, True)),),
                )

    def test_double_dollar_does_not_start_an_ansi_c_quote(self):
        self.assert_scans(
            [
                (
                    "echo $$'a\\' ; b #'",
                    _command("echo", "$$a\\", quoted=(False, True)),
                    _command("b", operator=";"),
                ),
            ],
        )

    def test_ansi_c_quote_ends_at_a_decoded_nul(self):
        self.assert_scans(
            [("$'a\\0x' $'b\\x00y'z", _command("a", "bz", quoted=(True, True)))],
        )

    def test_ansi_c_quote_has_no_meaning_inside_double_quotes(self):
        self.assert_scans(
            [("echo \"$'a\\nb'\"", _command("echo", "$'a\\nb'", quoted=(False, True)))],
        )

    def test_open_or_unsupported_quote_is_not_parsed(self):
        self.assert_parsed(["a 'b", 'a "b', "a $'b", "a $'b\\'", 'a $"b"'], False)
        self.assert_parsed(["a 'b'", 'a "b"', "a $'b'", "a $'b\\''", 'a "$b"'], True)

    def test_double_bracket_test_is_one_command(self):
        self.assert_scans(
            [
                (
                    "[[ a < b && c ]]",
                    _command("[[", "a", "<", "b", "&&", "c", "]]"),
                ),
                ("[[ x>y||z ]]", _command("[[", "x", ">", "y", "||", "z", "]]")),
                ("[[ a &&\nb ]]", _command("[[", "a", "&&", "b", "]]")),
                (
                    "[[ a ']]' && b ]]",
                    _command(
                        "[[",
                        "a",
                        "]]",
                        "&&",
                        "b",
                        "]]",
                        quoted=(False, False, True, False, False, False),
                    ),
                ),
                (
                    "[[ a && b ]] && c",
                    _command("[[", "a", "&&", "b", "]]"),
                    _command("c", operator="&&"),
                ),
                (
                    "if [[ a && b ]]; then c; fi",
                    _command("[[", "a", "&&", "b", "]]", keywords=("if",)),
                    _command("c", operator=";", keywords=("then",)),
                    _command(operator=";", keywords=("fi",)),
                ),
            ],
        )

    def test_brackets_that_are_not_the_test_keyword_do_not_hide_separators(self):
        self.assert_scans(
            [
                ("[ a ] && b", _command("[", "a", "]"), _command("b", operator="&&")),
                (
                    "'[[' a && b ]]",
                    _command("[[", "a", quoted=(True, False)),
                    _command("b", "]]", operator="&&"),
                ),
                ("x [[ a && b", _command("x", "[[", "a"), _command("b", operator="&&")),
            ],
        )

    def test_unfinished_or_unsupported_double_bracket_is_not_parsed(self):
        self.assert_parsed(
            ["[[ a", "[[ a ']]'", "[[ a; b ]]", "[[ a | b ]]", "[[ a & b ]]"],
            False,
        )
        self.assert_parsed(
            ["[[ a ]]", "[[ a || b ]]", "[[ a ]]; b", "[[ ( a ) ]]"], True
        )

    def test_arithmetic_command_is_one_word(self):
        self.assert_scans(
            [
                ("(( i < 3 ))", _command("(( i < 3 ))")),
                ("((x=(1+2)*3))", _command("((x=(1+2)*3))")),
                (
                    "(( i && j )) && a",
                    _command("(( i && j ))"),
                    _command("a", operator="&&"),
                ),
                (
                    "if (( i > 3 )); then a; fi",
                    _command("(( i > 3 ))", keywords=("if",)),
                    _command("a", operator=";", keywords=("then",)),
                    _command(operator=";", keywords=("fi",)),
                ),
            ],
        )

    def test_arithmetic_without_its_double_close_is_not_parsed(self):
        self.assert_parsed(["(( i < 3 )", "(( i ) )", "(( i"], False)
        self.assert_parsed(["(( i < 3 ))", "(( (i) ))"], True)


class TestScanSeparators(_ScanTestCase):
    def test_separator_becomes_the_operator_of_the_next_command(self):
        self.assert_scans(
            [
                ("a;b", _command("a"), _command("b", operator=";")),
                (
                    "a&&b||c",
                    _command("a"),
                    _command("b", operator="&&"),
                    _command("c", operator="||"),
                ),
                ("a x & b y", _command("a", "x"), _command("b", "y", operator="&")),
                ("ls -l\npwd", _command("ls", "-l"), _command("pwd", operator="\n")),
                ("a;", _command("a")),
            ],
        )

    def test_pipe_points_to_the_command_before_it(self):
        self.assert_scans(
            [
                ("a|b", _command("a"), _command("b", operator="|", previous=0)),
                ("a|&b", _command("a"), _command("b", operator="|", previous=0)),
                (
                    "a; b | c | d; e",
                    _command("a"),
                    _command("b", operator=";"),
                    _command("c", operator="|", previous=1),
                    _command("d", operator="|", previous=2),
                    _command("e", operator=";"),
                ),
            ],
        )

    def test_newline_never_replaces_another_separator(self):
        self.assert_scans(
            [
                ("a |\nb", _command("a"), _command("b", operator="|", previous=0)),
                ("a &&\n\nb", _command("a"), _command("b", operator="&&")),
                ("a\n\nb", _command("a"), _command("b", operator="\n")),
                ("a\n(b)", _command("a"), _command("b", operator="(")),
            ],
        )

    def test_subshell_commands_are_split(self):
        self.assert_scans(
            [
                ("(a; b)", _command("a", operator="("), _command("b", operator=";")),
                ("( (a) )", _command("a", operator="(")),
                ("( ( (a) ) )", _command("a", operator="(")),
                (
                    "(a) && b",
                    _command("a", operator="("),
                    _command("b", operator="&&"),
                ),
                (
                    "x | (a; b) | c",
                    _command("x"),
                    _command("a", operator="("),
                    _command("b", operator=";"),
                    _command("c", operator="|", previous=2),
                ),
                (
                    "if (a); then b; fi",
                    _command(keywords=("if",)),
                    _command("a", operator="("),
                    _command("b", operator=";", keywords=("then",)),
                    _command(operator=";", keywords=("fi",)),
                ),
            ],
        )

    def test_misplaced_parenthesis_is_not_parsed(self):
        self.assert_parsed(["a )", "(a))", "a (b)", "a(b)", "f() { a; }"], False)
        # An unclosed group is still read.
        self.assert_parsed(["(a)", "(a", "{ a", "a '(b)'"], True)

    def test_brace_group_sets_the_operator_of_its_command(self):
        self.assert_scans(
            [
                (
                    "{ a; }",
                    _command("a", operator="{", keywords=("{",)),
                    _command(operator=";", keywords=("}",)),
                ),
                (
                    "x && { a y; b; }",
                    _command("x"),
                    _command("a", "y", operator="{", keywords=("{",)),
                    _command("b", operator=";"),
                    _command(operator=";", keywords=("}",)),
                ),
            ],
        )

    def test_leading_keywords_are_not_words(self):
        self.assert_scans(
            [
                ("! a b", _command("a", "b", keywords=("!",))),
                (
                    "if a; then b; fi",
                    _command("a", keywords=("if",)),
                    _command("b", operator=";", keywords=("then",)),
                    _command(operator=";", keywords=("fi",)),
                ),
                (
                    "if a; then b; elif c; then d; else e; fi",
                    _command("a", keywords=("if",)),
                    _command("b", operator=";", keywords=("then",)),
                    _command("c", operator=";", keywords=("elif",)),
                    _command("d", operator=";", keywords=("then",)),
                    _command("e", operator=";", keywords=("else",)),
                    _command(operator=";", keywords=("fi",)),
                ),
                (
                    "while ! a; do b; done",
                    _command("a", keywords=("while", "!")),
                    _command("b", operator=";", keywords=("do",)),
                    _command(operator=";", keywords=("done",)),
                ),
                (
                    "until a\ndo b\ndone",
                    _command("a", keywords=("until",)),
                    _command("b", operator="\n", keywords=("do",)),
                    _command(operator="\n", keywords=("done",)),
                ),
            ],
        )

    def test_keyword_text_elsewhere_is_an_ordinary_word(self):
        self.assert_scans(
            [
                ("echo if then }", _command("echo", "if", "then", "}")),
                ("iffy a", _command("iffy", "a")),
                ("{a b", _command("{a", "b")),
                ("'if' a", _command("if", "a", quoted=(True, False))),
                ("\\! a", _command("!", "a", quoted=(True, False))),
                (
                    "for i in a b; do c; done",
                    _command("for", "i", "in", "a", "b"),
                    _command("c", operator=";", keywords=("do",)),
                    _command(operator=";", keywords=("done",)),
                ),
            ],
        )

    def test_case_patterns_give_no_commands(self):
        self.assert_scans(
            [
                (
                    "case $x in a|b) c;; *) d;; esac",
                    _command("case", "$x", "in"),
                    _command("c", operator=")"),
                    _command("d", operator=")"),
                    _command(operator=";;", keywords=("esac",)),
                ),
                (
                    "case y\nin # don't\n (a)\n b 1; c | d\n ;;\nesac\ne",
                    _command("case", "y", "in"),
                    _command("b", "1", operator=")"),
                    _command("c", operator=";"),
                    _command("d", operator="|", previous=2),
                    _command(operator=";;", keywords=("esac",)),
                    _command("e", operator="\n"),
                ),
                (
                    "case $x in 'esac') a; esac; b",
                    _command("case", "$x", "in"),
                    _command("a", operator=")"),
                    _command(operator=";", keywords=("esac",)),
                    _command("b", operator=";"),
                ),
                (
                    "if x; then case y in a|b) c;; esac; fi",
                    _command("x", keywords=("if",)),
                    _command("case", "y", "in", operator=";", keywords=("then",)),
                    _command("c", operator=")"),
                    _command(operator=";;", keywords=("esac",)),
                    _command(operator=";", keywords=("fi",)),
                ),
            ],
        )

    def test_nested_case_returns_to_the_outer_patterns(self):
        self.assert_scans(
            [
                (
                    "case x in a) case y in b|c) d;; esac;; e|f) g;; esac",
                    _command("case", "x", "in"),
                    _command("case", "y", "in", operator=")"),
                    _command("d", operator=")"),
                    _command(operator=";;", keywords=("esac",)),
                    _command("g", operator=")"),
                    _command(operator=";;", keywords=("esac",)),
                ),
            ],
        )

    def test_quoted_case_is_an_ordinary_command(self):
        self.assert_scans(
            [
                (
                    "'case' $x in a|b",
                    _command(
                        "case", "$x", "in", "a", quoted=(True, False, False, False)
                    ),
                    _command("b", operator="|", previous=0),
                ),
                (
                    "echo case x in a|b",
                    _command("echo", "case", "x", "in", "a"),
                    _command("b", operator="|", previous=0),
                ),
            ],
        )

    def test_open_case_and_unsupported_syntax_are_not_parsed(self):
        self.assert_parsed(
            [
                "case x in a) b;;",
                "case x in a) b;& c) d;; esac",
                "case x in a) b;;& c) d;; esac",
                "coproc a",
                "function f",
            ],
            False,
        )
        self.assert_parsed(
            ["case x in a) b;; esac", "'coproc' a", "echo coproc", "echo function f"],
            True,
        )

    def test_first_command_after_blank_and_comment_lines_has_no_operator(self):
        self.assert_scans(
            [
                ("# c\necho a", _command("echo", "a")),
                ("\na", _command("a")),
                ("\n\n# c\n\na; b", _command("a"), _command("b", operator=";")),
                ("\nx=1 a", _command("x=1", "a")),
                ("\na\n\nb", _command("a"), _command("b", operator="\n")),
                (
                    "\n# c\na | b",
                    _command("a"),
                    _command("b", operator="|", previous=0),
                ),
            ],
        )

    def test_leading_newline_does_not_hide_the_operator_of_a_group(self):
        self.assert_scans(
            [
                ("\n(a)", _command("a", operator="(")),
                (
                    "# c\n{ a; }",
                    _command("a", operator="{", keywords=("{",)),
                    _command(operator=";", keywords=("}",)),
                ),
                (
                    "echo $(\na)",
                    _command("echo", "$(\na)"),
                    _command("a", operator="$(", parent=0),
                ),
            ],
        )

    def test_parenthesis_that_touches_a_keyword_is_not_parsed(self):
        self.assert_parsed(
            [
                "!(a)",
                "if(a); then b; fi",
                "while(a); do b; done",
                "if a; then(b); fi",
                "if((1)); then b; fi",
                "{(a); }",
                "if\\\n(a); then b; fi",
                "for x in 1; do(b); done",
                "if a; then b; else(c); fi",
                "if a; then b; elif(c); then d; fi",
                "until(a); do b; done",
            ],
            False,
        )
        self.assert_parsed(
            [
                "! (a)",
                "if (a); then b; fi",
                "while (a); do b; done",
                "if a; then (b); fi",
                "if ((1)); then b; fi",
                "{ (a); }",
                "if \\\n(a); then b; fi",
                "if a; then\n(b); fi",
                "for x in 1; do (b); done",
                "if a; then b; else (c); fi",
                "if a; then b; elif (c); then d; fi",
                "until (a); do b; done",
                # The parenthesis touches an operator, not a word.
                "a;(b)",
                "a&&(b)",
            ],
            True,
        )

    def test_loop_without_a_list_and_with_do_on_its_line_is_not_parsed(self):
        self.assert_parsed(
            [
                'for x do rm -rf "$x"; done',
                "select x do rm y; done",
                "if for x do a; done; then b; fi",
                "a | for y do b; done",
                "time for x do a; done",
                "time -p for x do a; done",
                "time ! for x do a; done",
                "time -- for x do a; done",
                "for item do rm -rf y; done",
                "for _a1 do rm -rf y; done",
                "select item do rm -rf y; done",
            ],
            False,
        )

    def test_other_loops_and_quoted_loop_words_are_parsed(self):
        done = _command(operator=";", keywords=("done",))
        self.assert_scans(
            [
                (
                    "for x in do a; do b; done",
                    _command("for", "x", "in", "do", "a"),
                    _command("b", operator=";", keywords=("do",)),
                    done,
                ),
                (
                    "for x; do a; done",
                    _command("for", "x"),
                    _command("a", operator=";", keywords=("do",)),
                    done,
                ),
                (
                    "for x\ndo a\ndone",
                    _command("for", "x"),
                    _command("a", operator="\n", keywords=("do",)),
                    _command(operator="\n", keywords=("done",)),
                ),
                ("echo for x do b", _command("echo", "for", "x", "do", "b")),
                (
                    "'for' x do b",
                    _command("for", "x", "do", "b", quoted=(True, False, False, False)),
                ),
                (
                    "for x 'do' b",
                    _command("for", "x", "do", "b", quoted=(False, False, True, False)),
                ),
            ],
        )


if __name__ == "__main__":
    unittest.main()
