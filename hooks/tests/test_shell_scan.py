import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # hooks/

import shell_parse


def _command(*words, operator="", keywords=(), quoted=None, parent=None, previous=None):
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
    )


def _is_parsed(command: str) -> bool:
    """False when the scanner gave the text up: it raised _Unparsed, or it
    marked its reading as coarse. Every caller passes text with a word in it,
    so an empty result is a failure, not a pass. A coarse reading must still
    hold every name of the text, in order."""
    try:
        commands = shell_parse.scan_commands(command)
    except shell_parse._Unparsed:
        return False
    if not commands:
        raise AssertionError(f"no command returned for {command!r}")
    if not any(c.coarse for c in commands):
        return True
    kept = " ".join(token for c in commands for token in c.keywords + c.words)
    if re.findall(r"\w+", kept) != re.findall(r"\w+", command):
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
            ]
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
            ]
        )

    def test_comment_ends_before_the_newline(self):
        self.assert_scans(
            [
                ("a # don't\nb", _command("a"), _command("b", operator="\n")),
                ("a #b; c", _command("a")),
                ("a;# \"x\nb", _command("a"), _command("b", operator=";")),
                # A backslash in a comment does not continue the line.
                ("a # c \\\nb", _command("a"), _command("b", operator="\n")),
            ]
        )

    def test_backslash_makes_the_next_character_literal(self):
        self.assert_scans(
            [
                (
                    "find . -exec rm \\; -print",
                    _command(
                        "find", ".", "-exec", "rm", ";", "-print",
                        quoted=(False, False, False, False, True, False),
                    ),
                ),
                ("a\\ b c", _command("a b", "c", quoted=(True, False))),
                (
                    "a \\\\; b",
                    _command("a", "\\", quoted=(False, True)),
                    _command("b", operator=";"),
                ),
            ]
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
            ]
        )

    def test_empty_quotes_make_an_empty_word(self):
        self.assert_scans(
            [
                ('a "" b', _command("a", "", "b", quoted=(False, True, False))),
                ("a b ''", _command("a", "b", "", quoted=(False, False, True))),
            ]
        )

    def test_quotes_hide_separators_blanks_and_comments(self):
        self.assert_scans(
            [
                (
                    "a 'b; c' \"d && e\" f",
                    _command("a", "b; c", "d && e", "f", quoted=(False, True, True, False)),
                ),
                ("a '# b\n(c' d", _command("a", "# b\n(c", "d", quoted=(False, True, False))),
                ("x'y'\"z\"w v", _command("xyzw", "v", quoted=(True, False))),
            ]
        )

    def test_backslash_rules_differ_between_single_and_double_quotes(self):
        self.assert_scans(
            [
                (r"a 'b\$\x'", _command("a", r"b\$\x", quoted=(False, True))),
                (r'a "\$\`\"\\"', _command("a", '$`"\\', quoted=(False, True))),
                (r'a "\x\;"', _command("a", r"\x\;", quoted=(False, True))),
            ]
        )

    def test_variable_name_stays_as_written(self):
        self.assert_scans(
            [('$cmd "$arg" x$y', _command("$cmd", "$arg", "x$y", quoted=(False, True, False)))]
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
                )
            ]
        )

    def test_ansi_c_quote_ends_at_a_decoded_nul(self):
        self.assert_scans(
            [("$'a\\0x' $'b\\x00y'z", _command("a", "bz", quoted=(True, True)))]
        )

    def test_ansi_c_quote_has_no_meaning_inside_double_quotes(self):
        self.assert_scans(
            [("echo \"$'a\\nb'\"", _command("echo", "$'a\\nb'", quoted=(False, True)))]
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
                        "[[", "a", "]]", "&&", "b", "]]",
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
            ]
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
            ]
        )

    def test_unfinished_or_unsupported_double_bracket_is_not_parsed(self):
        self.assert_parsed(
            ["[[ a", "[[ a ']]'", "[[ a; b ]]", "[[ a | b ]]", "[[ a & b ]]", "[[ ( a ) ]]"],
            False,
        )
        self.assert_parsed(["[[ a ]]", "[[ a || b ]]", "[[ a ]]; b"], True)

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
            ]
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
            ]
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
            ]
        )

    def test_newline_never_replaces_another_separator(self):
        self.assert_scans(
            [
                ("a |\nb", _command("a"), _command("b", operator="|", previous=0)),
                ("a &&\n\nb", _command("a"), _command("b", operator="&&")),
                ("a\n\nb", _command("a"), _command("b", operator="\n")),
                ("a\n(b)", _command("a"), _command("b", operator="(")),
            ]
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
            ]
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
            ]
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
            ]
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
            ]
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
            ]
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
                )
            ]
        )

    def test_quoted_case_is_an_ordinary_command(self):
        self.assert_scans(
            [
                (
                    "'case' $x in a|b",
                    _command("case", "$x", "in", "a", quoted=(True, False, False, False)),
                    _command("b", operator="|", previous=0),
                ),
                (
                    "echo case x in a|b",
                    _command("echo", "case", "x", "in", "a"),
                    _command("b", operator="|", previous=0),
                ),
            ]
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


def _nest(levels, core):
    """core inside the given number of nested $( )."""
    return "$(a " * levels + core + ")" * levels


class TestScanSubstitutions(_ScanTestCase):
    def test_dollar_paren_commands_point_to_the_command_that_holds_them(self):
        self.assert_scans(
            [
                (
                    "a$(b)c d",
                    _command("a$(b)c", "d"),
                    _command("b", operator="$(", parent=0),
                ),
                (
                    "x; echo $(b 1; c\nd) $(e) f && g",
                    _command("x"),
                    _command("echo", "$(b 1; c\nd)", "$(e)", "f", operator=";"),
                    _command("b", "1", operator="$(", parent=1),
                    _command("c", operator=";", parent=1),
                    _command("d", operator="\n", parent=1),
                    _command("e", operator="$(", parent=1),
                    _command("g", operator="&&"),
                ),
                ("a $() b", _command("a", "$()", "b")),
            ]
        )

    def test_pipe_points_to_the_command_before_it_at_the_same_level(self):
        self.assert_scans(
            [
                (
                    "a $(b $(c 1) | d) | e",
                    _command("a", "$(b $(c 1) | d)"),
                    _command("b", "$(c 1)", operator="$(", parent=0),
                    _command("c", "1", operator="$(", parent=1),
                    _command("d", operator="|", parent=0, previous=1),
                    _command("e", operator="|", previous=0),
                ),
            ]
        )

    def test_backtick_body_is_unescaped_before_it_is_scanned(self):
        self.assert_scans(
            [
                (
                    "a `b 1; c` d",
                    _command("a", "`b 1; c`", "d"),
                    _command("b", "1", operator="`", parent=0),
                    _command("c", operator=";", parent=0),
                ),
                (
                    r"a `b \`c\``",
                    _command("a", r"`b \`c\``"),
                    _command("b", "`c`", operator="`", parent=0),
                    _command("c", operator="`", parent=1),
                ),
                (
                    r"a `b \$c \\ d \;e`",
                    _command("a", r"`b \$c \\ d \;e`"),
                    _command(
                        "b", "$c", " d", ";e",
                        operator="`", parent=0, quoted=(False, False, True, True),
                    ),
                ),
                # A backslash before " goes away only inside double quotes.
                (
                    r'a `b \"c`',
                    _command("a", r'`b \"c`'),
                    _command("b", '"c', operator="`", parent=0, quoted=(False, True)),
                ),
                (
                    r'a "`b \"c d\"`"',
                    _command("a", r'`b \"c d\"`', quoted=(False, True)),
                    _command("b", "c d", operator="`", parent=0, quoted=(False, True)),
                ),
            ]
        )

    def test_process_substitution_commands_have_their_own_opener(self):
        self.assert_scans(
            [
                (
                    "diff <(a 1) >(b | c) d",
                    _command("diff", "<(a 1)", ">(b | c)", "d"),
                    _command("a", "1", operator="<(", parent=0),
                    _command("b", operator=">(", parent=0),
                    _command("c", operator="|", parent=0, previous=2),
                ),
                (
                    'a "$(b <(c `d`))"',
                    _command("a", "$(b <(c `d`))", quoted=(False, True)),
                    _command("b", "<(c `d`)", operator="$(", parent=0),
                    _command("c", "`d`", operator="<(", parent=1),
                    _command("d", operator="`", parent=2),
                ),
            ]
        )

    def test_only_double_quotes_let_a_substitution_run(self):
        self.assert_scans(
            [
                (
                    'a "x $(b "c d") `e` y"',
                    _command("a", 'x $(b "c d") `e` y', quoted=(False, True)),
                    _command("b", "c d", operator="$(", parent=0, quoted=(False, True)),
                    _command("e", operator="`", parent=0),
                ),
                (
                    "a '$(b)' '`c`' '<(d)' '${ e'",
                    _command(
                        "a", "$(b)", "`c`", "<(d)", "${ e",
                        quoted=(False, True, True, True, True),
                    ),
                ),
                (r'a "\$(b) \`c\`"', _command("a", "$(b) `c`", quoted=(False, True))),
                ('a "<(b) >(c)"', _command("a", "<(b) >(c)", quoted=(False, True))),
                # Quotes inside a substitution do not quote the holding word.
                (
                    "a $(b ')') 'z'$(c)",
                    _command("a", "$(b ')')", "z$(c)", quoted=(False, False, True)),
                    _command("b", ")", operator="$(", parent=0, quoted=(False, True)),
                    _command("c", operator="$(", parent=0),
                ),
            ]
        )

    def test_arithmetic_is_one_word_and_its_shift_is_not_a_here_document(self):
        self.assert_scans(
            [
                (
                    "a $((1<<2)) x$(( (3+4)*5 ))\nb",
                    _command("a", "$((1<<2))", "x$(( (3+4)*5 ))"),
                    _command("b", operator="\n"),
                ),
                ('a "$((1<<2))" b', _command("a", "$((1<<2))", "b", quoted=(False, True, False))),
                ("((1<<2))\nb", _command("((1<<2))"), _command("b", operator="\n")),
            ]
        )

    def test_substitution_inside_arithmetic_is_read_also_in_both_quotes(self):
        self.assert_scans(
            [
                (
                    "a $((1 + $(b 2) + `c` + ${d} + $((3)))) e",
                    _command("a", "$((1 + $(b 2) + `c` + ${d} + $((3))))", "e"),
                    _command("b", "2", operator="$(", parent=0),
                    _command("c", operator="`", parent=0),
                ),
                (
                    "x; ((\"$(b)\" + '$(c 1)' + '`d`' + \")\" + ')'))",
                    _command("x"),
                    _command("((\"$(b)\" + '$(c 1)' + '`d`' + \")\" + ')'))", operator=";"),
                    _command("b", operator="$(", parent=1),
                    _command("c", "1", operator="$(", parent=1),
                    _command("d", operator="`", parent=1),
                ),
            ]
        )

    def test_braced_parameter_stays_as_written(self):
        self.assert_scans(
            [
                (
                    "a ${b} x${c:-d e;f|g}y ${h:-${i}/j k} l",
                    _command("a", "${b}", "x${c:-d e;f|g}y", "${h:-${i}/j k}", "l"),
                ),
                (
                    r'a "${b:-\}}" "${c}"; d',
                    _command("a", r"${b:-\}}", "${c}", quoted=(False, True, True)),
                    _command("d", operator=";"),
                ),
            ]
        )

    def test_unsupported_braced_parameter_is_not_parsed(self):
        self.assert_parsed(
            [
                "a ${b:-'c'}", 'a ${b:-"c"}', "a ${b:-`c`}", "a ${b:-$(c)}",
                "a ${b:-<(c)}", "a ${b:->(c)}", 'a "${b:-$(c)}"', "a ${b:-${c:-$(d)}}",
                "a ${ b}", "a ${\tb}", "a ${\nb}", "a ${|b}", 'a "${ b}"',
                "a ${b", "a ${b:-${c}", r"a ${b\}",
            ],
            False,
        )
        self.assert_parsed(
            ["a ${b:-c}", "a ${b:- c}", "a ${b:-|c}", "a ${b:-<c}", r"a ${b:-\'}", "a ${b:-${c}}"],
            True,
        )

    def test_old_arithmetic_is_not_parsed(self):
        self.assert_parsed(["a $[1]", 'a "$[1]"', "a b$[1]", "a $(b $[1])"], False)
        self.assert_parsed(["a '$[1]'", r"a \$[1]", "a $b[1]", "a [1]"], True)

    def test_line_continuation_after_dollar_does_not_hide_an_opener(self):
        # Whether the holding word keeps the continuation is not specified.
        for text in ("a $\\\n(b 1)", 'a "$\\\n\\\n(b 1)"'):
            with self.subTest(command=text):
                holder, inner = shell_parse.scan_commands(text)
                self.assertEqual((holder.words[0], len(holder.words)), ("a", 2))
                self.assertEqual(inner, _command("b", "1", operator="$(", parent=0))
        for text in ("a $\\\n{b:-c;d}", "a $\\\n\\\n((1<<2))", 'a "$\\\n{b:-c}"'):
            with self.subTest(command=text):
                (holder,) = shell_parse.scan_commands(text)
                self.assertEqual((holder.words[0], len(holder.words)), ("a", 2))
        self.assert_parsed(["a $\\\n{ b}", 'a "$\\\n{ b}"'], False)

    def test_case_pattern_does_not_close_a_substitution(self):
        self.assert_scans(
            [
                (
                    "a $(case x in $(b)) c;; esac) d",
                    _command("a", "$(case x in $(b)) c;; esac)", "d"),
                    _command("case", "x", "in", operator="$(", parent=0),
                    _command("b", operator="$(", parent=0),
                    _command("c", operator=")", parent=0),
                    _command(operator=";;", keywords=("esac",), parent=0),
                ),
                (
                    "case $(a) in `b`) c;; esac",
                    _command("case", "$(a)", "in"),
                    _command("a", operator="$(", parent=0),
                    _command("b", operator="`"),
                    _command("c", operator=")"),
                    _command(operator=";;", keywords=("esac",)),
                ),
            ]
        )
        self.assert_parsed(["a $(case x in b) c;; )", "a `case x in b) c;;`"], False)

    def test_unbalanced_substitution_is_not_parsed(self):
        self.assert_parsed(
            [
                "a $(b", "a `b", "a <(b", "a >(b", 'a "$(b)', 'a "$(b"', 'a "`b"',
                "a $(b 'c)", "a $(b))", "a $( (b)", "a `b '`' c`", r"a `b\`",
                "a $((1)", "a $((1) )", "a $((1", 'a "$((1)"', "(( ) + 1 ))",
            ],
            False,
        )
        self.assert_parsed(
            ["a $(b)", "a `b`", "a <(b)", "a >(b)", 'a "$(b)"', 'a "`b`"', "a $( (b) )", "a $((1))"],
            True,
        )

    def test_depth_limit_counts_every_recursive_entry(self):
        self.assertEqual(shell_parse._MAX_DEPTH, 64)
        # (text around the core, number of entries it adds)
        entries = [
            ("$(a {})", 1), ("<(a {})", 1), (">(a {})", 1), ("`a {}`", 1),
            ('"$(({}))"', 1), ('"$((1+$(({}))))"', 2), ('"$(("{}"))"', 2),
        ]
        for wrapper, cost in entries:
            for levels, parsed in ((64 - cost, True), (65 - cost, False)):
                innermost = _nest(levels, wrapper.replace("{}", "1"))
                outermost = wrapper.replace("{}", _nest(levels, "1"))
                with self.subTest(entry=wrapper, levels=levels):
                    self.assertIs(_is_parsed("x " + innermost), parsed)
                    self.assertIs(_is_parsed("x " + outermost), parsed)

    def test_depth_limit_holds_for_one_entry_nested_in_itself(self):
        for opener, closer in (("$(a ", ")"), ("<(a ", ")"), (">(a ", ")"), ("$((1+", "))")):
            for levels, parsed in ((64, True), (65, False), (5000, False)):
                with self.subTest(opener=opener, levels=levels):
                    # Double quotes make the outermost $(( an entry too.
                    quote = '"' if opener == "$((1+" else ""
                    text = f"x {quote}{opener * levels}1{closer * levels}{quote}"
                    self.assertIs(_is_parsed(text), parsed)

    def test_deep_input_never_raises_a_recursion_error(self):
        self.assert_parsed(["x " + "$(a " * 5000, "x " + '"$((' * 5000], False)
        # The specification does not say if these are parsed, only that they end.
        for text in ("( " * 5000 + "a" + " )" * 5000, "x " + "${a:-" * 5000 + "}" * 5000):
            with self.subTest(command=text[:20]):
                self.assertIn(_is_parsed(text), (True, False))


if __name__ == "__main__":
    unittest.main()
