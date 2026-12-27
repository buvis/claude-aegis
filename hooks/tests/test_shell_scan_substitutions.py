import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # hooks/

import shell_parse
import shell_scan
from test_shell_scan import _command, _is_parsed, _ScanTestCase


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

    def test_substitution_at_the_start_of_the_command_word_is_read(self):
        self.assert_scans(
            [
                (
                    "$(b 1) c",
                    _command("$(b 1)", "c"),
                    _command("b", "1", operator="$(", parent=0),
                ),
                (
                    "`b 1` c",
                    _command("`b 1`", "c"),
                    _command("b", "1", operator="`", parent=0),
                ),
                (
                    '"$(b 1)" c',
                    _command("$(b 1)", "c", quoted=(True, False)),
                    _command("b", "1", operator="$(", parent=0, in_quotes=True),
                ),
                (
                    "x; $(b)/d | `c`",
                    _command("x"),
                    _command("$(b)/d", operator=";"),
                    _command("b", operator="$(", parent=1),
                    _command("`c`", operator="|", previous=1),
                    _command("c", operator="`", parent=3),
                ),
                (
                    "if $(b); then c; fi",
                    _command("$(b)", keywords=("if",)),
                    _command("b", operator="$(", parent=0),
                    _command("c", operator=";", keywords=("then",)),
                    _command(operator=";", keywords=("fi",)),
                ),
            ]
        )

    def test_substitution_inside_a_double_bracket_test_is_read(self):
        self.assert_scans(
            [
                (
                    "[[ -n $(b 1) ]]",
                    _command("[[", "-n", "$(b 1)", "]]"),
                    _command("b", "1", operator="$(", parent=0),
                ),
                (
                    "[[ -n `b 1` ]]",
                    _command("[[", "-n", "`b 1`", "]]"),
                    _command("b", "1", operator="`", parent=0),
                ),
                (
                    'x; [[ "$(b)" = y && `c; d` ]] && e',
                    _command("x"),
                    _command(
                        "[[", "$(b)", "=", "y", "&&", "`c; d`", "]]",
                        operator=";",
                        quoted=(False, True, False, False, False, False, False),
                    ),
                    _command("b", operator="$(", parent=1, in_quotes=True),
                    _command("c", operator="`", parent=1),
                    _command("d", operator=";", parent=1),
                    _command("e", operator="&&"),
                ),
            ]
        )

    def test_comment_inside_a_substitution_hides_its_closer(self):
        self.assert_scans(
            [
                (
                    "a $(b # )\nc) d",
                    _command("a", "$(b # )\nc)", "d"),
                    _command("b", operator="$(", parent=0),
                    _command("c", operator="\n", parent=0),
                ),
                (
                    "a <(b # don't )\nc) d",
                    _command("a", "<(b # don't )\nc)", "d"),
                    _command("b", operator="<(", parent=0),
                    _command("c", operator="\n", parent=0),
                ),
                # A hash inside a word starts no comment, so ) still closes.
                (
                    "a $(b#c) d",
                    _command("a", "$(b#c)", "d"),
                    _command("b#c", operator="$(", parent=0),
                ),
                # The closing backtick is found before the body is read.
                (
                    "a `b # c` d",
                    _command("a", "`b # c`", "d"),
                    _command("b", operator="`", parent=0),
                ),
            ]
        )
        self.assert_parsed(["a $(b # )", "a <(b # )"], False)

    def test_subshell_inside_a_substitution_keeps_the_parent(self):
        self.assert_scans(
            [
                (
                    "a $( (b; c) )",
                    _command("a", "$( (b; c) )"),
                    _command("b", operator="(", parent=0),
                    _command("c", operator=";", parent=0),
                ),
                (
                    "a `(b; c)`",
                    _command("a", "`(b; c)`"),
                    _command("b", operator="(", parent=0),
                    _command("c", operator=";", parent=0),
                ),
                (
                    "x; a <( (b; c $(d)) | e ); f",
                    _command("x"),
                    _command("a", "<( (b; c $(d)) | e )", operator=";"),
                    _command("b", operator="(", parent=1),
                    _command("c", "$(d)", operator=";", parent=1),
                    _command("d", operator="$(", parent=3),
                    _command("e", operator="|", parent=1, previous=3),
                    _command("f", operator=";"),
                ),
            ]
        )

    def test_newline_after_the_opener_does_not_replace_the_operator(self):
        for opener, closer in (("$(", ")"), ("`", "`"), ("<(", ")"), (">(", ")")):
            for gap in ("\n", " \n\n ", "# x\n"):
                word = f"{opener}{gap}b\nc{closer}"
                with self.subTest(word=word):
                    self.assertEqual(
                        shell_parse.scan_commands(f"a {word} d"),
                        (
                            _command("a", word, "d"),
                            _command("b", operator=opener, parent=0),
                            _command("c", operator="\n", parent=0),
                        ),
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
                    _command(
                        "b", "c d",
                        operator="`", parent=0, quoted=(False, True), in_quotes=True,
                    ),
                ),
            ]
        )

    def test_substitution_inside_a_backtick_body_is_read(self):
        self.assert_scans(
            [
                (
                    "a `b $(c 1)`",
                    _command("a", "`b $(c 1)`"),
                    _command("b", "$(c 1)", operator="`", parent=0),
                    _command("c", "1", operator="$(", parent=1),
                ),
                (
                    'a "`b $(c 1)`" d',
                    _command("a", "`b $(c 1)`", "d", quoted=(False, True, False)),
                    _command("b", "$(c 1)", operator="`", parent=0, in_quotes=True),
                    _command("c", "1", operator="$(", parent=1, in_quotes=True),
                ),
                # An escaped dollar opens a substitution once the body is unescaped.
                (
                    r"x; a `b; \$(c) <(d)`",
                    _command("x"),
                    _command("a", r"`b; \$(c) <(d)`", operator=";"),
                    _command("b", operator="`", parent=1),
                    _command("$(c)", "<(d)", operator=";", parent=1),
                    _command("c", operator="$(", parent=3),
                    _command("d", operator="<(", parent=3),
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
                    _command("b", "<(c `d`)", operator="$(", parent=0, in_quotes=True),
                    _command("c", "`d`", operator="<(", parent=1, in_quotes=True),
                    _command("d", operator="`", parent=2, in_quotes=True),
                ),
            ]
        )

    def test_process_substitution_glued_to_a_word_stays_in_that_word(self):
        self.assert_scans(
            [
                (
                    "a x<(b)y",
                    _command("a", "x<(b)y"),
                    _command("b", operator="<(", parent=0),
                ),
                (
                    "a x>(b)y",
                    _command("a", "x>(b)y"),
                    _command("b", operator=">(", parent=0),
                ),
                (
                    "a 'x'<(b 1)>(c)y z",
                    _command("a", "x<(b 1)>(c)y", "z", quoted=(False, True, False)),
                    _command("b", "1", operator="<(", parent=0),
                    _command("c", operator=">(", parent=0),
                ),
            ]
        )

    def test_only_double_quotes_let_a_substitution_run(self):
        self.assert_scans(
            [
                (
                    'a "x $(b "c d") `e` y"',
                    _command("a", 'x $(b "c d") `e` y', quoted=(False, True)),
                    _command(
                        "b", "c d",
                        operator="$(", parent=0, quoted=(False, True), in_quotes=True,
                    ),
                    _command("e", operator="`", parent=0, in_quotes=True),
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

    def test_in_quotes_follows_the_double_quotes_around_the_substitution(self):
        # Each `q` command stands in double quotes, each `p` command does not.
        for text in (
            'p "$(q)" $(p)',
            'p "x"$(p)"$(q)"',
            'p "$(q; q | q)"; p',
            'p "$(q $(q `q`))"',
            "p $(p \"$(q)\" '$(x)')",
            'p "$(( $(q) ))" $(( $(p) ))',
            'p "$(q)"; (( $(p) )); p "$(q)"',
            'p "$(q <<E\n$(q)\nE\n)"',
            'p "$(q)" <<E\n$(p)\nE',
        ):
            with self.subTest(command=text):
                commands = shell_parse.scan_commands(text)
                named = [c for c in commands if c.words[0] in ("p", "q")]
                self.assertEqual(
                    [c.in_quotes for c in named], [c.words[0] == "q" for c in named]
                )
                self.assertEqual([c.words[0] for c in named], re.findall("[pq]", text))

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

    def test_hash_inside_a_braced_parameter_is_not_a_comment(self):
        self.assert_scans(
            [
                (
                    "a ${#b} ${c#d} e; f",
                    _command("a", "${#b}", "${c#d}", "e"),
                    _command("f", operator=";"),
                ),
                (
                    'a "${#b}" "${c#d}" e; f',
                    _command("a", "${#b}", "${c#d}", "e", quoted=(False, True, True, False)),
                    _command("f", operator=";"),
                ),
                ("${#b} ${c##*/}x ${d:- #e} g", _command("${#b}", "${c##*/}x", "${d:- #e}", "g")),
            ]
        )

    def test_unsupported_braced_parameter_is_not_parsed(self):
        self.assert_parsed(
            [
                "a ${b:-'c'}", 'a ${b:-"c"}', "a ${b:-`c`}", "a ${b:-$(c)}",
                "a ${b:-<(c)}", "a ${b:->(c)}", 'a "${b:-$(c)}"', "a ${b:-${c:-$(d)}}",
                "a ${ b}", "a ${\tb}", "a ${\nb}", "a ${|b}", 'a "${ b}"',
                "a ${\\\n b;}", "a ${\\\n|b;}", 'a "${\\\n b;}"', 'a "${\\\n|b;}"',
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
        for text, in_quotes in (("a $\\\n(b 1)", False), ('a "$\\\n\\\n(b 1)"', True)):
            with self.subTest(command=text):
                holder, inner = shell_parse.scan_commands(text)
                self.assertEqual((holder.words[0], len(holder.words)), ("a", 2))
                self.assertEqual(
                    inner,
                    _command("b", "1", operator="$(", parent=0, in_quotes=in_quotes),
                )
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
        self.assertEqual(shell_scan._MAX_DEPTH, 64)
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
