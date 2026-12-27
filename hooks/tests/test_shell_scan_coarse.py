import itertools
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # hooks/

import shell_parse
from test_shell_scan import _command, _is_parsed, _ScanTestCase
from test_shell_scan_substitutions import _nest

_BODY_KEYWORDS = ("then", "do", "else", "elif", "fi", "done")
_OTHER_KEYWORDS = ("if", "while", "until", "!", "{")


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

    def test_array_assignments_and_extended_patterns(self):
        array = (_coarse("x="), _coarse("1", operator="("))
        push = _coarse("git", "push", "--force", operator=";", to=[(">&", "1")])
        self.assert_scans(
            [
                (
                    "x=(a b); rm y",
                    _coarse("x="),
                    _coarse("a", "b", operator="("),
                    _coarse("rm", "y", operator=";"),
                ),
                ("x=(1); git push 2>&1 --force", *array, push),
                ("x=(1); git push 2>&1 \\\n--force", *array, push),
                ("ls @(a)", _coarse("ls", "@"), _coarse("a", operator="(")),
            ]
        )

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

    def test_continuations_are_deleted_only_after_an_odd_number_of_backslashes(self):
        self.assert_scans(
            [
                # An even run escapes itself, so the newline separates.
                ('a "b\\\\\nc', _coarse("a", "b"), _coarse("c", operator="\n")),
                # The backslashes that are left become blanks; the newline is gone.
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

    def test_first_command_after_a_leading_newline_has_no_operator(self):
        self.assert_scans(
            [
                ('\na "b', _coarse("a", "b")),
                ('\n\nc "; d', _coarse("c"), _coarse("d", operator=";")),
                ('\n(a "', _coarse("a", operator="(")),
                ('\n{ a "', _coarse("a", operator="{", keywords=("{",))),
            ]
        )

    def test_command_in_a_brace_substitution_has_the_substitution_operator(self):
        close = _coarse(operator=";", keywords=("}",))
        for blank in (" ", "\t"):
            self.assert_scans(
                [
                    (f"echo ${{{blank}a; }}", _coarse("echo"), _coarse("a", operator="$("), close),
                    (
                        f"c ${{{blank}rm x; }} ${{{blank}b; }}",
                        _coarse("c"),
                        _coarse("rm", "x", operator="$("),
                        close,
                        _coarse("b", operator="$("),
                        close,
                    ),
                ]
            )

    def test_do_right_after_a_loop_name_starts_the_body_as_a_new_command(self):
        done = _coarse(operator=";", keywords=("done",))
        body = _coarse("a", operator=";", keywords=("do",))
        self.assert_scans(
            [
                (
                    "for x do rm -rf y; done",
                    _coarse("for", "x"),
                    _coarse("rm", "-rf", "y", operator=";", keywords=("do",)),
                    done,
                ),
                (
                    "select z do b; done",
                    _coarse("select", "z"),
                    _coarse("b", operator=";", keywords=("do",)),
                    done,
                ),
                ("time for x do a; done", _coarse("time", "for", "x"), body, done),
                ("time -p for x do a; done", _coarse("time", "-p", "for", "x"), body, done),
                (
                    "if for x do a; done; then b; fi",
                    _coarse("for", "x", keywords=("if",)),
                    body,
                    done,
                    _coarse("b", operator=";", keywords=("then",)),
                    _coarse(operator=";", keywords=("fi",)),
                ),
                (
                    "for x do ! { a; }; done",
                    _coarse("for", "x"),
                    _coarse("a", operator="{", keywords=("do", "!", "{")),
                    _coarse(operator=";", keywords=("}",)),
                    done,
                ),
                ("for x do", _coarse("for", "x"), _coarse(operator=";", keywords=("do",))),
                # Near misses: no loop name stands right before this do.
                ('for x in do a "', _coarse("for", "x", "in", "do", "a")),
                ('echo for x do a "', _coarse("echo", "for", "x", "do", "a")),
                ('for do a "', _coarse("for", "do", "a")),
                ('for x y do a "', _coarse("for", "x", "y", "do", "a")),
            ]
        )

    def test_do_starts_the_body_after_a_loop_name_of_any_length(self):
        for loop in ("for", "select"):
            for name in ("item", "_a1"):
                self.assert_scans(
                    [
                        (
                            f"{loop} {name} do rm -rf y; done",
                            _coarse(loop, name),
                            _coarse("rm", "-rf", "y", operator=";", keywords=("do",)),
                            _coarse(operator=";", keywords=("done",)),
                        )
                    ]
                )

    def test_do_starts_the_body_of_a_loop_after_time_with_a_bang_or_dashes(self):
        for option in ("!", "--"):
            self.assert_scans(
                [
                    (
                        f"time {option} for x do a; done",
                        _coarse("time", option, "for", "x"),
                        _coarse("a", operator=";", keywords=("do",)),
                        _coarse(operator=";", keywords=("done",)),
                    )
                ]
            )

    def test_a_body_keyword_right_after_a_closed_test_starts_a_new_command(self):
        for keyword in _BODY_KEYWORDS:
            body = _coarse("rm", "y", operator=";", keywords=(keyword,))
            self.assert_scans(
                [
                    (f'[[ -n 1 ]] {keyword} rm y "', _coarse("[[", "-n", "1", "]]"), body),
                    (f'echo ]] {keyword} rm y "', _coarse("echo", "]]"), body),
                    (
                        f'a | b ]] {keyword} rm y "',
                        _coarse("a"),
                        _coarse("b", "]]", operator="|", previous=0),
                        body,
                    ),
                ]
            )

    def test_every_closed_test_of_a_coarse_text_can_start_a_body(self):
        self.assert_scans(
            [
                (
                    'if [[ a ]] then b; elif [[ c ]] then [[ d ]] else e; fi "',
                    _coarse("[[", "a", "]]", keywords=("if",)),
                    _coarse("b", operator=";", keywords=("then",)),
                    _coarse("[[", "c", "]]", operator=";", keywords=("elif",)),
                    _coarse("[[", "d", "]]", operator=";", keywords=("then",)),
                    _coarse("e", operator=";", keywords=("else",)),
                    _coarse(operator=";", keywords=("fi",)),
                ),
                (
                    'while [[ a && b ]] do c; done "',
                    _coarse("[[", "a", keywords=("while",)),
                    _coarse("b", "]]", operator="&&"),
                    _coarse("c", operator=";", keywords=("do",)),
                    _coarse(operator=";", keywords=("done",)),
                ),
            ]
        )

    def test_a_body_keyword_away_from_a_closed_test_stays_a_word(self):
        for keyword in _BODY_KEYWORDS:
            self.assert_scans(
                [
                    (f'a ]] b {keyword} c "', _coarse("a", "]]", "b", keyword, "c")),
                    (f'a ]]b {keyword} c "', _coarse("a", "]]b", keyword, "c")),
                    (f'a b]] {keyword} c "', _coarse("a", "b]]", keyword, "c")),
                    (f'a ] {keyword} c "', _coarse("a", "]", keyword, "c")),
                    (f'a ]] {keyword}x c "', _coarse("a", "]]", f"{keyword}x", "c")),
                    # The closed test belongs to the command before.
                    (
                        f'a ]]; b {keyword} c "',
                        _coarse("a", "]]"),
                        _coarse("b", keyword, "c", operator=";"),
                    ),
                ]
            )
        self.assert_scans([('a ]] while c "', _coarse("a", "]]", "while", "c"))])

    def test_a_second_keyword_after_the_body_keyword_is_a_keyword_too(self):
        for second, operator in (("!", ";"), ("if", ";"), ("{", "{")):
            self.assert_scans(
                [
                    (
                        f'a ]] then {second} b y "',
                        _coarse("a", "]]"),
                        _coarse("b", "y", operator=operator, keywords=("then", second)),
                    )
                ]
            )

    def test_a_keyword_that_starts_no_body_stays_a_word_after_a_closed_test(self):
        for keyword in _OTHER_KEYWORDS:
            self.assert_scans([(f'a ]] {keyword} c "', _coarse("a", "]]", keyword, "c"))])

    def test_a_cut_git_call_is_repeated_behind_the_substitution(self):
        cut = _coarse("git", "-C", operator=";")
        array = (_coarse("x="), _coarse("1", operator="("))
        inner = _coarse("a", operator="$(")
        self.assert_scans(
            [
                (
                    'x=(1); git -C "$(a)" push 2>f; b',
                    *array,
                    cut,
                    inner,
                    _coarse("git", "-C", "$()", "push", operator=")", to=[(">", "f")]),
                    _coarse("b", operator=";"),
                ),
                # Nothing stands behind the substitution, so nothing is repeated.
                ('x=(1); git -C "$(a)"/b; b', *array, cut, inner, _coarse("b", operator=";")),
                # Only the words of a git call without a subcommand are repeated.
                (
                    "x=(1); c -C $(a) push",
                    *array,
                    _coarse("c", "-C", operator=";"),
                    inner,
                    _coarse("push", operator=")"),
                ),
            ]
        )

    def test_a_cut_git_call_of_more_than_10_words_is_not_repeated(self):
        for count, words in ((9, ("git", *["-p"] * 9, "$()", "a")), (10, ("a",))):
            with self.subTest(count=count):
                text = "x=(1); git " + "-p " * count + "$(b) a"
                self.assertEqual(shell_parse.scan_commands(text)[-1].words, words)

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


class TestBodyAfterATestInExactText(_ScanTestCase):
    """The exact counterpart: `((...))` and `[[ ... ]]` end before the keyword."""

    TESTS = (
        ("(( 1 ))", _command("(( 1 ))")),
        ("(( (1 + 1) > 1 && 2 ))", _command("(( (1 + 1) > 1 && 2 ))")),
        ("[[ -n 1 ]]", _command("[[", "-n", "1", "]]")),
        ("[[ -n 1 && -n 2 ]]", _command("[[", "-n", "1", "&&", "-n", "2", "]]")),
        ("[[ -z 1 || -n 2 ]]", _command("[[", "-z", "1", "||", "-n", "2", "]]")),
        ("time [[ -n 1 ]]", _command("time", "[[", "-n", "1", "]]")),
        (
            "time [[ -n 1 && -n 2 ]]",
            _command("time", "[[", "-n", "1", "&&", "-n", "2", "]]"),
        ),
        *(
            (
                f'[[ -n "a{character}b" ]]',
                _command("[[", "-n", f"a{character}b", "]]", quoted=(False, False, True, False)),
            )
            for character in ";>("
        ),
    )

    def test_then_and_do_start_the_body(self):
        for test, head in self.TESTS:
            for opener, keyword, end in (
                ("if", "then", "fi"),
                ("while", "do", "done"),
                ("until", "do", "done"),
            ):
                self.assert_scans(
                    [
                        (
                            f"{opener} {test} {keyword} abc y; {end}",
                            head._replace(keywords=(opener,)),
                            _command("abc", "y", operator=";", keywords=(keyword,)),
                            _command(operator=";", keywords=(end,)),
                        )
                    ]
                )

    def test_elif_and_else_forms_show_each_body(self):
        for test, head in self.TESTS:
            self.assert_scans(
                [
                    (
                        f"if {test} then b; elif {test} then abc y; fi",
                        head._replace(keywords=("if",)),
                        _command("b", operator=";", keywords=("then",)),
                        head._replace(operator=";", keywords=("elif",)),
                        _command("abc", "y", operator=";", keywords=("then",)),
                        _command(operator=";", keywords=("fi",)),
                    ),
                    (
                        f"if {test} then {test} else abc y; fi",
                        head._replace(keywords=("if",)),
                        head._replace(operator=";", keywords=("then",)),
                        _command("abc", "y", operator=";", keywords=("else",)),
                        _command(operator=";", keywords=("fi",)),
                    ),
                ]
            )

    def test_each_body_keyword_ends_the_test(self):
        for test, head in self.TESTS:
            for keyword in _BODY_KEYWORDS:
                self.assert_scans(
                    [
                        (
                            f"a; {test} {keyword}",
                            _command("a"),
                            head._replace(operator=";"),
                            _command(operator=";", keywords=(keyword,)),
                        )
                    ]
                )

    def test_a_body_keyword_elsewhere_stays_a_word(self):
        for keyword in _BODY_KEYWORDS:
            self.assert_scans(
                [
                    (f"echo ]] {keyword}", _command("echo", "]]", keyword)),
                    (f"echo ]] {keyword} a", _command("echo", "]]", keyword, "a")),
                    (f"[[ -n {keyword} ]]", _command("[[", "-n", keyword, "]]")),
                    (
                        f"[[ -n ']]' {keyword} ]]",
                        _command(
                            "[[", "-n", "]]", keyword, "]]",
                            quoted=(False, False, True, False, False),
                        ),
                    ),
                    (
                        f"'((1))' {keyword} a",
                        _command("((1))", keyword, "a", quoted=(True, False, False)),
                    ),
                    (f"(( 1 )) x {keyword} a", _command("(( 1 ))", "x", keyword, "a")),
                    (f"(( 1 )) {keyword}x a", _command("(( 1 ))", f"{keyword}x", "a")),
                    (
                        f"(( 1 )) '{keyword}' a",
                        _command("(( 1 ))", keyword, "a", quoted=(False, True, False)),
                    ),
                    (
                        f"[[ a ]] '{keyword}'",
                        _command("[[", "a", "]]", keyword, quoted=(False, False, False, True)),
                    ),
                ]
            )
        self.assert_parsed(["echo ]] then", "echo ]] do a"], True)

    def test_a_substitution_in_the_test_does_not_hold_the_body(self):
        inner = _command("a", "x", operator="$(", parent=0)
        body = _command("b", "y", operator=";", keywords=("then",))
        end = _command(operator=";", keywords=("fi",))
        for test, words in (
            ("[[ -z $(a x) ]]", ("[[", "-z", "$(a x)", "]]")),
            ("(( $(a x)1 ))", ("(( $(a x)1 ))",)),
        ):
            head = _command(*words, keywords=("if",))
            self.assert_scans([(f"if {test} then b y; fi", head, inner, body, end)])

    def test_a_second_keyword_after_the_body_keyword_is_a_keyword_too(self):
        for test, head in self.TESTS:
            for second, operator, ends in (
                ("!", ";", ("fi",)),
                ("if", ";", ("fi", "fi")),
                ("{", "{", ("}", "fi")),
            ):
                self.assert_scans(
                    [
                        (
                            f"if {test} then {second} b y; {'; '.join(ends)}",
                            head._replace(keywords=("if",)),
                            _command("b", "y", operator=operator, keywords=("then", second)),
                            *(_command(operator=";", keywords=(end,)) for end in ends),
                        )
                    ]
                )

    def test_double_brackets_that_open_no_test_do_not_end_before_a_body_keyword(self):
        for keyword in _BODY_KEYWORDS:
            quoted = (True, False, False, False, False)
            self.assert_scans(
                [
                    (f"a [[ 1 ]] {keyword} b", _command("a", "[[", "1", "]]", keyword, "b")),
                    (
                        f"'[[' a ]] {keyword} b",
                        _command("[[", "a", "]]", keyword, "b", quoted=quoted),
                    ),
                ]
            )

    def test_the_body_inside_a_substitution_keeps_the_holder_as_parent(self):
        for test, words in (("[[ -n 1 ]]", ("[[", "-n", "1", "]]")), ("(( 1 ))", ("(( 1 ))",))):
            for opener, closer in (("$(", ")"), ("`", "`")):
                word = f"{opener}if {test} then b y; fi{closer}"
                self.assert_scans(
                    [
                        (
                            f"x; : {word}",
                            _command("x"),
                            _command(":", word, operator=";"),
                            _command(*words, operator=opener, keywords=("if",), parent=1),
                            _command("b", "y", operator=";", keywords=("then",), parent=1),
                            _command(operator=";", keywords=("fi",), parent=1),
                        )
                    ]
                )

    def test_the_body_after_a_piped_test_has_no_previous_command(self):
        for test, head in self.TESTS:
            self.assert_scans(
                [
                    (
                        f"a x | if {test} then b y; fi",
                        _command("a", "x"),
                        head._replace(operator="|", keywords=("if",), previous=0),
                        _command("b", "y", operator=";", keywords=("then",)),
                        _command(operator=";", keywords=("fi",)),
                    )
                ]
            )

    def test_a_keyword_that_starts_no_body_stays_a_word_after_a_test(self):
        for keyword in _OTHER_KEYWORDS:
            self.assert_scans(
                [
                    (f"(( 1 )) {keyword} b", _command("(( 1 ))", keyword, "b")),
                    (f"[[ 1 ]] {keyword} b", _command("[[", "1", "]]", keyword, "b")),
                ]
            )

    def test_a_body_keyword_after_the_redirect_of_a_test_stays_a_word(self):
        to = (shell_parse.Redirect(">", "f"),)
        for keyword in _BODY_KEYWORDS:
            for test, words in (("[[ 1 ]]", ("[[", "1", "]]")), ("(( 1 ))", ("(( 1 ))",))):
                command = _command(*words, keyword, "b")._replace(redirects=to)
                self.assert_scans([(f"{test} >f {keyword} b", command)])


if __name__ == "__main__":
    unittest.main()
