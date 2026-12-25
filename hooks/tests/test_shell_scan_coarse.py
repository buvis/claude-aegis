import itertools
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # hooks/

import shell_parse
from test_shell_scan import _command, _is_parsed, _ScanTestCase
from test_shell_scan_substitutions import _nest


def _coarse(*words, to=(), **fields):
    """_command marked as coarse; to holds (operator, target) pairs."""
    redirects = tuple(shell_parse.Redirect(operator, target) for operator, target in to)
    return _command(*words, **fields)._replace(redirects=redirects, coarse=True)


class TestNotParsed(_ScanTestCase):
    def test_open_or_unsupported_quote(self):
        self.assert_scans(
            [
                ('echo "a; rm -rf x', _coarse("echo", "a"), _coarse("rm", "-rf", "x", operator=";")),
                ('echo "x > out', _coarse("echo", "x", to=[(">", "out")])),
                ("a 'b && c", _coarse("a", "b"), _coarse("c", operator="&&")),
                ("a $'b\\'", _coarse("a", "$", "b")),
                ('a $"b" c', _coarse("a", "$", "b", "c")),
                # The commands before the malformed part are coarse too.
                (
                    'a; b | c "d',
                    _coarse("a"),
                    _coarse("b", operator=";"),
                    _coarse("c", "d", operator="|", previous=1),
                ),
            ]
        )
        self.assert_parsed(['echo "a; rm -rf x"', "a 'b && c'", "a $'b\\''", 'a "$b" c'], True)

    def test_open_substitution(self):
        self.assert_scans(
            [
                ("a $(b c", _coarse("a"), _coarse("b", "c", operator="$(")),
                ('a "$(b" c', _coarse("a"), _coarse("b", "c", operator="$(")),
                ("a `b; c", _coarse("a"), _coarse("b", operator="`"), _coarse("c", operator=";")),
                ("a <(b", _coarse("a", to=[("<", "")]), _coarse("b", operator="(")),
                ("a >(b", _coarse("a", to=[(">", "")]), _coarse("b", operator="(")),
                ("a ${b c", _coarse("a", "${b", "c")),
            ]
        )
        self.assert_parsed(["a $(b c)", "a `b; c`", "a <(b)", "a >(b)", "a ${b} c"], True)

    def test_unsupported_dollar_forms(self):
        self.assert_scans(
            [
                ("a $[1] b", _coarse("a", "$[1]", "b")),
                ("a ${ b}", _coarse("a", "${", "b}")),
                ("a ${\tb}", _coarse("a", "${", "b}")),
                ("a ${\nb}", _coarse("a", "${"), _coarse("b}", operator="\n")),
                ("a ${|b}", _coarse("a", "${"), _coarse("b}", operator="|", previous=0)),
                ("a ${b:-'c'}", _coarse("a", "${b:-", "c", "}")),
                ('a ${b:-"c"}', _coarse("a", "${b:-", "c", "}")),
                (
                    "a ${b:-$(c)}",
                    _coarse("a", "${b:-"),
                    _coarse("c", operator="$("),
                    _coarse(operator=")", keywords=("}",)),
                ),
                (
                    "a ${b:-`c`}",
                    _coarse("a", "${b:-"),
                    _coarse("c", operator="`"),
                    _coarse(operator="`", keywords=("}",)),
                ),
                (
                    "a ${b:-<(c)}",
                    _coarse("a", "${b:-", to=[("<", "")]),
                    _coarse("c", operator="("),
                    _coarse(operator=")", keywords=("}",)),
                ),
            ]
        )
        self.assert_parsed(["a $b[1]", "a ${b}", "a ${b:- c}", "a ${b:-|c}"], True)

    def test_misplaced_parenthesis_and_open_arithmetic(self):
        self.assert_scans(
            [
                ("a )", _coarse("a")),
                ("(a)) b", _coarse("a", operator="("), _coarse("b", operator=")")),
                ("a (b)", _coarse("a"), _coarse("b", operator="(")),
                (
                    "f() { a; }",
                    _coarse("f"),
                    _coarse("a", operator="{", keywords=("{",)),
                    _coarse(operator=";", keywords=("}",)),
                ),
                ("(( i < 3 )", _coarse("i", operator="(", to=[("<", "3")])),
                ("(( i ) )", _coarse("i", operator="(")),
                ("(( i", _coarse("i", operator="(")),
                ("a $((1)", _coarse("a"), _coarse("1", operator="(")),
            ]
        )
        self.assert_parsed(["(a)", "a '(b)'", "(( i < 3 ))", "(( i ))", "a $((1))"], True)

    def test_unsupported_compound_commands(self):
        case = _coarse("case", "x", "in", "a")
        for terminator in (";&", ";;&"):
            self.assert_scans(
                [
                    (
                        f"case x in a) b{terminator} c) d;; esac",
                        case,
                        _coarse("b", operator=")"),
                        _coarse("c", operator="&"),
                        _coarse("d", operator=")"),
                        _coarse(operator=";", keywords=("esac",)),
                    )
                ]
            )
        self.assert_scans(
            [
                ("case x in a) b;;", case, _coarse("b", operator=")")),
                ("coproc a; b", _coarse("coproc", "a"), _coarse("b", operator=";")),
                ("function f\nb", _coarse("function", "f"), _coarse("b", operator="\n")),
                ("[[ a && b", _coarse("[[", "a"), _coarse("b", operator="&&")),
                ("[[ a | b ]]", _coarse("[[", "a"), _coarse("b", "]]", operator="|", previous=0)),
            ]
        )
        self.assert_parsed(
            ["case x in a) b;; esac", "echo coproc a; b", "echo function f\nb", "[[ a && b ]]"],
            True,
        )

    def test_malformed_here_document(self):
        self.assert_scans(
            [
                ("a <<", _coarse("a", to=[("<<", "")])),
                ("a <<-; b", _coarse("a", to=[("<<-", "")]), _coarse("b", operator=";")),
                ("a <<\nb", _coarse("a", to=[("<<", "")]), _coarse("b", operator="\n")),
                # The delimiter plus ")" inside a substitution.
                (
                    "a $(b <<E\nc\nE) d",
                    _coarse("a"),
                    _coarse("b", operator="$(", to=[("<<", "E")]),
                    _coarse("c", operator="\n"),
                    _coarse("E", operator="\n"),
                    _coarse("d", operator=")"),
                ),
                # The here-document is pending when its substitution closes.
                (
                    "a $(b <<E)\nc\nE",
                    _coarse("a"),
                    _coarse("b", operator="$(", to=[("<<", "E")]),
                    _coarse("c", operator=")"),
                    _coarse("E", operator="\n"),
                ),
                # The operator stands in an open array subscript.
                ("a[1<<2]=3", _coarse("a[1", to=[("<<", "2]=3")])),
                (
                    "a[1 <<-2]=3\nrm x",
                    _coarse("a[1", to=[("<<-", "2]=3")]),
                    _coarse("rm", "x", operator="\n"),
                ),
            ]
        )
        self.assert_parsed(
            ["a <<E\nb\nE", "a $(b <<E\nc\nE\n) d", "a[1]=3 b <<2\nc\n2", "((a[1<<2]))"], True
        )

    def test_depth_65_is_coarse_and_depth_64_is_not(self):
        for core in ("b", "rm x"):
            with self.subTest(core=core):
                self.assertIs(_is_parsed("x " + _nest(64, core)), True)
                *outer, last = shell_parse.scan_commands("x " + _nest(65, core))
                self.assertEqual(outer, [_coarse("x")] + [_coarse("a", operator="$(")] * 64)
                self.assertEqual(last, _coarse("a", *core.split(), operator="$("))

    def test_redirect_operators_do_not_split_a_command(self):
        operators = ("&>>", "&>", ">&", "<&", ">|", "<>", ">>", "<<-", "<<<", "<<", ">", "<")
        for operator in operators:
            for text in (f"b{operator}f c", f"b {operator} f c", f"b c {operator}f"):
                self.assert_scans(
                    [
                        (
                            f'a "{text}; d',
                            _coarse("a", "b", "c", to=[(operator, "f")]),
                            _coarse("d", operator=";"),
                        )
                    ]
                )
        self.assert_scans(
            [
                ('a "<in b >out', _coarse("a", "b", to=[("<", "in"), (">", "out")])),
                ('a "b >', _coarse("a", "b", to=[(">", "")])),
                ('a "& >f b', _coarse("a"), _coarse("b", operator="&", to=[(">", "f")])),
            ]
        )

    def test_only_digits_that_touch_the_redirect_operator_are_dropped(self):
        self.assert_scans(
            [
                ('a "b 2>&1 c', _coarse("a", "b", "c", to=[(">&", "1")])),
                ('a "b 12>>f', _coarse("a", "b", to=[(">>", "f")])),
                ('a "1 2>f 3', _coarse("a", "1", "3", to=[(">", "f")])),
                ('a "b 2 >f', _coarse("a", "b", "2", to=[(">", "f")])),
                ('a "b2>f', _coarse("a", "b2", to=[(">", "f")])),
            ]
        )

    def test_digits_before_an_ampersand_redirect_stay_an_argument(self):
        self.assert_scans(
            [
                ('rm "2&>f', _coarse("rm", "2", to=[("&>", "f")])),
                ('rm "2&>>f', _coarse("rm", "2", to=[("&>>", "f")])),
                ('rm "12&>f 3', _coarse("rm", "12", "3", to=[("&>", "f")])),
            ]
        )

    def test_a_digit_target_survives_when_another_redirect_touches_it(self):
        self.assert_scans(
            [
                ('a ">&2>f', _coarse("a", to=[(">&", "2"), (">", "f")])),
                ('a ">2>>f b', _coarse("a", "b", to=[(">", "2"), (">>", "f")])),
                ('a "1>&2 2>f', _coarse("a", to=[(">&", "2"), (">", "f")])),
            ]
        )

    def test_only_space_and_tab_separate_coarse_words(self):
        for character in "\r\f\v\u00a0":
            self.assert_scans(
                [
                    (f'a "b{character}c\td', _coarse("a", f"b{character}c", "d")),
                    (f'a "{character}b{character}', _coarse("a", f"{character}b{character}")),
                    (f'a ">f{character}g', _coarse("a", to=[(">", f"f{character}g")])),
                    (f'a "; {character}', _coarse("a"), _coarse(character, operator=";")),
                    (f'if{character} a "', _coarse(f"if{character}", "a")),
                ]
            )

    def test_continuations_are_deleted_and_quoting_characters_become_blanks(self):
        self.assert_scans(
            [
                ('a "b\\\nc d', _coarse("a", "bc", "d")),
                ('a "|\\\n| b', _coarse("a"), _coarse("b", operator="||")),
                ("r'm' \"x\\y", _coarse("r", "m", "x", "y")),
                ('a "b # c\td', _coarse("a", "b", "#", "c", "d")),
            ]
        )

    def test_continuations_are_deleted_whatever_the_number_of_backslashes(self):
        self.assert_scans(
            [
                # The backslashes that are left become blanks; the newline is gone.
                ('a "b\\\\\nc', _coarse("a", "b", "c")),
                ('a "b\\\\\\\nc', _coarse("a", "b", "c")),
                # Single quotes do not protect the pair.
                ("a 'b\\\nc", _coarse("a", "bc")),
            ]
        )

    def test_a_keyword_after_a_redirect_stays_a_word(self):
        for keyword in "if then elif else fi do done while until esac ! { }".split():
            self.assert_scans(
                [
                    (f'>f {keyword} a "', _coarse(keyword, "a", to=[(">", "f")])),
                    (
                        f'x "; if >f {keyword} a',
                        _coarse("x"),
                        _coarse(keyword, "a", operator=";", keywords=("if",), to=[(">", "f")]),
                    ),
                ]
            )

    def test_only_leading_keywords_move_out_of_the_words(self):
        for keyword in "if then elif else fi do done while until esac ! { }".split():
            operator = "{" if keyword == "{" else ";"
            self.assert_scans(
                [
                    (
                        f'x "; {keyword} a {keyword} b',
                        _coarse("x"),
                        _coarse("a", keyword, "b", operator=operator, keywords=(keyword,)),
                    ),
                    (f'x{keyword} a "', _coarse(f"x{keyword}", "a")),
                    (f'{keyword}x a "', _coarse(f"{keyword}x", "a")),
                ]
            )
        self.assert_scans(
            [
                ('while ! a "b', _coarse("a", "b", keywords=("while", "!"))),
                (
                    'for a in b "; do c',
                    _coarse("for", "a", "in", "b"),
                    _coarse("c", operator=";", keywords=("do",)),
                ),
            ]
        )

    def test_operator_and_previous_come_from_the_separator_before_the_command(self):
        self.assert_scans(
            [
                (
                    'a "; b | c | d & e || f',
                    _coarse("a"),
                    _coarse("b", operator=";"),
                    _coarse("c", operator="|", previous=1),
                    _coarse("d", operator="|", previous=2),
                    _coarse("e", operator="&"),
                    _coarse("f", operator="||"),
                ),
                ('a "\n\nb', _coarse("a"), _coarse("b", operator="\n")),
                ('a ";\n\nb', _coarse("a"), _coarse("b", operator=";")),
                ('a "|\nb', _coarse("a"), _coarse("b", operator="|", previous=0)),
                # The index counts returned commands, not pieces.
                (
                    'a "; ; b | c',
                    _coarse("a"),
                    _coarse("b", operator=";"),
                    _coarse("c", operator="|", previous=1),
                ),
                # The operator is "{", so the command does not point to the pipe.
                ('a "| { b', _coarse("a"), _coarse("b", operator="{", keywords=("{",))),
            ]
        )

    def test_pipe_with_stderr_is_a_pipe(self):
        self.assert_scans(
            [
                ('a "|& b', _coarse("a"), _coarse("b", operator="|", previous=0)),
                (
                    'a "; b|&c |& d',
                    _coarse("a"),
                    _coarse("b", operator=";"),
                    _coarse("c", operator="|", previous=1),
                    _coarse("d", operator="|", previous=2),
                ),
            ]
        )

    def test_brace_among_other_keywords_sets_the_operator(self):
        for keywords in (("!", "{"), ("{", "!"), ("if", "!", "{")):
            self.assert_scans(
                [
                    (
                        f'a "| {" ".join(keywords)} b',
                        _coarse("a"),
                        _coarse("b", operator="{", keywords=keywords),
                    )
                ]
            )

    def test_a_later_separator_replaces_a_newline(self):
        self.assert_scans(
            [
                ('a "\n| b', _coarse("a"), _coarse("b", operator="|", previous=0)),
                ('a "\n|\nb', _coarse("a"), _coarse("b", operator="|", previous=0)),
                ('a "\n; b', _coarse("a"), _coarse("b", operator=";")),
                ('a "\n\n&& b', _coarse("a"), _coarse("b", operator="&&")),
            ]
        )

    def test_a_piece_is_returned_only_when_it_holds_something(self):
        self.assert_scans([('"',), ("'; ;",), ("$(",), ("`",), ("\"\n|\t&& (",)])
        self.assert_scans(
            [
                ('fi "', _coarse(keywords=("fi",))),
                ('"; >f', _coarse(operator=";", to=[(">", "f")])),
            ]
        )

    def test_no_input_raises_and_a_reading_is_coarse_as_a_whole(self):
        fragments = (
            "a", "2", " ", "\n", "\\", "'", '"', "$", "`", "(", ")", "$((", "{", "}", "${", "[",
            "[[ ", "]]", "<", ">", "&", "|", ";", "#", "case x in ", "esac", "<<E\n", "\0", "\r",
        )
        coarse_readings = 0
        for parts in itertools.product(fragments, repeat=3):
            text = "".join(parts)
            commands = shell_parse.scan_commands(text)
            if not any(command.coarse for command in commands):
                continue
            coarse_readings += 1
            for index, command in enumerate(commands):
                message = f"{text!r} gave {commands!r}"
                self.assertIs(command.coarse, True, message)
                self.assertIsNone(command.parent, message)
                self.assertEqual(command.quoted, (False,) * len(command.words), message)
                piped = command.operator == "|" and index > 0
                self.assertEqual(command.previous, index - 1 if piped else None, message)
                self.assertFalse(set("'\"\\<>") & set("".join(command.words)), message)
        self.assertGreater(coarse_readings, 0)


if __name__ == "__main__":
    unittest.main()
