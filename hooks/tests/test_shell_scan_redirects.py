import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # hooks/

import shell_parse
from test_shell_scan import _command, _is_parsed, _ScanTestCase
from test_shell_scan_substitutions import _nest


def _redirected(*words, to, **fields):
    """_command with redirects; to holds (operator, target) pairs."""
    redirects = tuple(shell_parse.Redirect(operator, target) for operator, target in to)
    return _command(*words, **fields)._replace(redirects=redirects)


class TestScanRedirects(_ScanTestCase):
    def test_every_operator_is_read_whole_glued_and_spaced(self):
        for operator in ("&>>", "<<<", "&>", ">>", ">|", "<>", ">&", "<&", ">", "<"):
            self.assert_scans(
                [
                    (f"a b{operator}f c", _redirected("a", "b", "c", to=[(operator, "f")])),
                    (
                        f"a {operator} g; d\ne",
                        _redirected("a", to=[(operator, "g")]),
                        _command("d", operator=";"),
                        _command("e", operator="\n"),
                    ),
                ]
            )

    def test_redirects_keep_their_order_and_leave_the_words_alone(self):
        self.assert_scans(
            [
                ("a >out", _redirected("a", to=[(">", "out")])),
                (
                    'a "b" >"c d" e <f 2>>g',
                    _redirected(
                        "a", "b", "e",
                        to=[(">", "c d"), ("<", "f"), (">>", "g")], quoted=(False, True, False),
                    ),
                ),
                # A blank keeps & a separator, and quotes keep > a character.
                ("a & >f", _command("a"), _redirected(operator="&", to=[(">", "f")])),
                ("a '>f' \\>g", _command("a", ">f", ">g", quoted=(False, True, True))),
            ]
        )

    def test_only_unquoted_digits_that_touch_the_operator_are_dropped(self):
        self.assert_scans(
            [
                ("a 2>&1 b", _redirected("a", "b", to=[(">&", "1")])),
                ("a 10>f 3<&-", _redirected("a", to=[(">", "f"), ("<&", "-")])),
                ("2>f a", _redirected("a", to=[(">", "f")])),
                ("a 3<<E\nb\nE", _redirected("a", to=[("<<", "b\n")])),
                ("a 2 >f", _redirected("a", "2", to=[(">", "f")])),
                ("a x2>f", _redirected("a", "x2", to=[(">", "f")])),
                ("a 2x>f", _redirected("a", "2x", to=[(">", "f")])),
                ("a $2>f", _redirected("a", "$2", to=[(">", "f")])),
                ("a '2'>f", _redirected("a", "2", to=[(">", "f")], quoted=(False, True))),
                ("a \\2>f", _redirected("a", "2", to=[(">", "f")], quoted=(False, True))),
            ]
        )

    def test_digits_that_touch_an_ampersand_operator_stay_an_argument(self):
        for operator in ("&>", "&>>"):
            self.assert_scans(
                [
                    (f"rm 2{operator}f", _redirected("rm", "2", to=[(operator, "f")])),
                    (f"rm 10{operator} f b", _redirected("rm", "10", "b", to=[(operator, "f")])),
                ]
            )

    def test_digit_target_that_touches_the_next_operator_stays(self):
        self.assert_scans(
            [
                ("a >&2>f", _redirected("a", to=[(">&", "2"), (">", "f")])),
                ("a <&3>>f b", _redirected("a", "b", to=[("<&", "3"), (">>", "f")])),
                ("a 2>&1<f", _redirected("a", to=[(">&", "1"), ("<", "f")])),
            ]
        )

    def test_target_is_the_next_word_without_quotes(self):
        self.assert_scans(
            [
                ('a > "a b"', _redirected("a", to=[(">", "a b")])),
                ("a >'x;'y\\ z b", _redirected("a", "b", to=[(">", "x;y z")])),
                ('a > "" b', _redirected("a", "b", to=[(">", "")])),
                ("a >$c/d", _redirected("a", to=[(">", "$c/d")])),
            ]
        )

    def test_missing_target_is_empty(self):
        self.assert_scans(
            [
                ("a >", _redirected("a", to=[(">", "")])),
                ("a >; b", _redirected("a", to=[(">", "")]), _command("b", operator=";")),
                ("a <\nb", _redirected("a", to=[("<", "")]), _command("b", operator="\n")),
                (
                    "a 2>> | b",
                    _redirected("a", to=[(">>", "")]),
                    _command("b", operator="|", previous=0),
                ),
            ]
        )

    def test_substitution_in_a_target_belongs_to_the_redirected_command(self):
        self.assert_scans(
            [
                (
                    "x; >$(b 1) a",
                    _command("x"),
                    _redirected("a", operator=";", to=[(">", "$(b 1)")]),
                    _command("b", "1", operator="$(", parent=1),
                ),
                (
                    "a < <(b) > >(c)",
                    _redirected("a", to=[("<", "<(b)"), (">", ">(c)")]),
                    _command("b", operator="<(", parent=0),
                    _command("c", operator=">(", parent=0),
                ),
                (
                    'a <<<"`b`" c\nE',
                    _redirected("a", "c", to=[("<<<", "`b`")]),
                    _command("b", operator="`", parent=0, in_quotes=True),
                    _command("E", operator="\n"),
                ),
            ]
        )

    def test_redirect_can_start_a_command_and_ends_its_keywords(self):
        self.assert_scans(
            [
                (">f", _redirected(to=[(">", "f")])),
                (
                    "a | >f; b",
                    _command("a"),
                    _redirected(operator="|", previous=0, to=[(">", "f")]),
                    _command("b", operator=";"),
                ),
                (">f if a", _redirected("if", "a", to=[(">", "f")])),
                (
                    "if ! <f a; then b; fi",
                    _redirected("a", keywords=("if", "!"), to=[("<", "f")]),
                    _command("b", operator=";", keywords=("then",)),
                    _command(operator=";", keywords=("fi",)),
                ),
            ]
        )

    def test_test_and_case_after_a_redirect_are_ordinary_words(self):
        self.assert_scans(
            [
                (
                    ">f [[ a && rm b ]]",
                    _redirected("[[", "a", to=[(">", "f")]),
                    _command("rm", "b", "]]", operator="&&"),
                ),
                (
                    ">f case x\nrm b",
                    _redirected("case", "x", to=[(">", "f")]),
                    _command("rm", "b", operator="\n"),
                ),
                (
                    ">f case x in a | rm b",
                    _redirected("case", "x", "in", "a", to=[(">", "f")]),
                    _command("rm", "b", operator="|", previous=0),
                ),
            ]
        )

    def test_redirect_after_a_compound_command_has_its_own_command(self):
        self.assert_scans(
            [
                (
                    "(a; b) >f 2>&1 | c",
                    _command("a", operator="("),
                    _command("b", operator=";"),
                    _redirected(operator=")", to=[(">", "f"), (">&", "1")]),
                    _command("c", operator="|", previous=2),
                ),
                (
                    "(>f a) 2>g",
                    _redirected("a", operator="(", to=[(">", "f")]),
                    _redirected(operator=")", to=[(">", "g")]),
                ),
                (
                    "while a; do b; done <<E\n$(c)\nE",
                    _command("a", keywords=("while",)),
                    _command("b", operator=";", keywords=("do",)),
                    _redirected(operator=";", keywords=("done",), to=[("<<", "$(c)\n")]),
                    _command("c", operator="$(", parent=2),
                ),
                ("[[ a > b ]] >f", _redirected("[[", "a", ">", "b", "]]", to=[(">", "f")])),
                ("((1>2)) >f", _redirected("((1>2))", to=[(">", "f")])),
            ]
        )

    def test_parenthesis_after_a_redirect_is_not_parsed(self):
        self.assert_parsed(
            [">f (a)", "a >f (b)", "a > (b)", "if >f (a)", ">f ((1))", "a >f ((1))", "a ((1))"],
            False,
        )
        self.assert_parsed(["(a) >f", "a >f >(b)", "if (a) >f", "((1)) >f", "a >f '((1))'"], True)

    def test_here_document_ends_at_the_exact_delimiter_line(self):
        self.assert_scans(
            [
                (
                    "a <<E\nb; c\n\nE\nd",
                    _redirected("a", to=[("<<", "b; c\n\n")]),
                    _command("d", operator="\n"),
                ),
                (
                    "a << EOF\nEO\nEOFF\n EOF\n\tEOF\nEOF \nx EOF\nEOF",
                    _redirected("a", to=[("<<", "EO\nEOFF\n EOF\n\tEOF\nEOF \nx EOF\n")]),
                ),
                ("a <<E\nE\nb", _redirected("a", to=[("<<", "")]), _command("b", operator="\n")),
                # The operator is << here, so the dash is part of the delimiter.
                ("a << -E\n\tb\nE\n-E", _redirected("a", to=[("<<", "\tb\nE\n")])),
            ]
        )

    def test_only_a_newline_ends_a_body_line(self):
        for character in ("\r", "\v", "\f", "\x1c", "\x85", "\u2028"):
            body = f"x{character}E\n: '\n"
            self.assert_scans(
                [
                    (
                        f"a <<{delimiter}\n{body}E\nrm x #'",
                        _redirected("a", to=[("<<", body)]),
                        _command("rm", "x", operator="\n"),
                    )
                    for delimiter in ("'E'", "E")
                ]
            )
        # A carriage return before the newline is part of the line.
        self.assert_scans([("a <<E\nE\r\nb\nE", _redirected("a", to=[("<<", "E\r\nb\n")]))])

    def test_missing_end_line_takes_the_rest_as_written(self):
        self.assert_scans(
            [
                ("a <<E\nb\nc", _redirected("a", to=[("<<", "b\nc")])),
                ("a <<'E'\nb\n", _redirected("a", to=[("<<", "b\n")])),
                ("a <<E\n", _redirected("a", to=[("<<", "")])),
                ("a <<E; b", _redirected("a", to=[("<<", "")]), _command("b", operator=";")),
            ]
        )

    def test_rest_of_the_operator_line_is_read_before_the_body(self):
        self.assert_scans(
            [
                (
                    "a <<E >f b 2>&1; c # don't\nd\nE\ne",
                    _redirected("a", "b", to=[("<<", "d\n"), (">", "f"), (">&", "1")]),
                    _command("c", operator=";"),
                    _command("e", operator="\n"),
                ),
                # The newline does not replace the separator before the body.
                (
                    "a <<E |\nd\nE\nb",
                    _redirected("a", to=[("<<", "d\n")]),
                    _command("b", operator="|", previous=0),
                ),
                # A quoted, continued or arithmetic newline starts no body.
                (
                    'a <<E "x\ny" \\\nb\nd\nE',
                    _redirected("a", "x\ny", "b", to=[("<<", "d\n")], quoted=(False, True, False)),
                ),
                (
                    "a <<E $((1+\n2)); ((3\n+4))\nd\nE",
                    _redirected("a", "$((1+\n2))", to=[("<<", "d\n")]),
                    _command("((3\n+4))", operator=";"),
                ),
            ]
        )

    def test_dash_operator_strips_leading_tabs_only(self):
        body = "\tb\n\t\tc\td\n \te\n\n\t\tE\nf"
        self.assert_scans(
            [
                (
                    f"a <<-{delimiter}\n{body}",
                    _redirected("a", to=[("<<-", "b\nc\td\n \te\n\n")]),
                    _command("f", operator="\n"),
                )
                for delimiter in ("E", " E", "'E'")
            ]
        )

    def test_several_here_documents_on_one_line_are_read_in_order(self):
        self.assert_scans(
            [
                (
                    "a <<A <<-B\n1\nB\nA\n\t2\nA\n\tB\nc",
                    _redirected("a", to=[("<<", "1\nB\n"), ("<<-", "2\nA\n")]),
                    _command("c", operator="\n"),
                ),
                # A nested command points to the owner, not to the last command.
                (
                    "x; a <<A | b <<'B' && c\n$(d 1)\nA\n$(e)\nB\nf",
                    _command("x"),
                    _redirected("a", operator=";", to=[("<<", "$(d 1)\n")]),
                    _redirected("b", operator="|", previous=1, to=[("<<", "$(e)\n")]),
                    _command("c", operator="&&"),
                    _command("d", "1", operator="$(", parent=1),
                    _command("f", operator="\n"),
                ),
            ]
        )

    def test_quoted_delimiter_makes_the_body_literal(self):
        body = "$(rm x) `b` $((1 ${ c don't \"\\\n"
        for delimiter in ("'EOF'", '"EOF"', "\\EOF", "E'O'F", "EOF''"):
            with self.subTest(delimiter=delimiter):
                self.assertEqual(
                    shell_parse.scan_commands(f"a <<{delimiter}\n{body}EOF\nd"),
                    (_redirected("a", to=[("<<", body)]), _command("d", operator="\n")),
                )
        self.assert_scans([("a <<'E F'\nE\nE F", _redirected("a", to=[("<<", "E\n")]))])

    def test_unquoted_delimiter_lets_substitutions_in_the_body_run(self):
        mixed = "$(rm x) ${c;d} $((1<<2 + $(e)))\n`f; g`\n"
        multiline = "$(b ')'\nc)\n"
        nested = "$(b <<F\nc\nF\n)\n"
        self.assert_scans(
            [
                (
                    f"a <<EOF\n{mixed}EOF\nh",
                    _redirected("a", to=[("<<", mixed)]),
                    _command("rm", "x", operator="$(", parent=0),
                    _command("e", operator="$(", parent=0),
                    _command("f", operator="`", parent=0),
                    _command("g", operator=";", parent=0),
                    _command("h", operator="\n"),
                ),
                (
                    f"a <<E\n{multiline}E",
                    _redirected("a", to=[("<<", multiline)]),
                    _command("b", ")", operator="$(", parent=0, quoted=(False, True)),
                    _command("c", operator="\n", parent=0),
                ),
                (
                    f"a <<E\n{nested}E",
                    _redirected("a", to=[("<<", nested)]),
                    _redirected("b", operator="$(", parent=0, to=[("<<", "c\n")]),
                ),
            ]
        )

    def test_line_continuation_in_a_delimiter_does_not_quote_it(self):
        self.assert_scans(
            [
                (
                    f"a {operator}{delimiter}\n$(rm x)\nEF",
                    _redirected("a", to=[(operator, "$(rm x)\n")]),
                    _command("rm", "x", operator="$(", parent=0),
                )
                for operator in ("<<", "<<-")
                for delimiter in ("E\\\nF", "\\\nEF", "EF\\\n")
            ]
        )

    def test_quotes_comments_and_redirects_are_plain_text_in_a_body(self):
        body = "don't '$(b)' # \"$(c) <(d) >(e) >f; g <<h\n"
        escaped = "\\$(b) \\`c\\` \\${ d \\\\$(e)\n"
        self.assert_scans(
            [
                (
                    "a <<E\nit's\nE\nb",
                    _redirected("a", to=[("<<", "it's\n")]),
                    _command("b", operator="\n"),
                ),
                (
                    f"a <<E\n{body}E",
                    _redirected("a", to=[("<<", body)]),
                    _command("b", operator="$(", parent=0),
                    _command("c", operator="$(", parent=0),
                ),
                (
                    f"a <<E\n{escaped}E",
                    _redirected("a", to=[("<<", escaped)]),
                    _command("e", operator="$(", parent=0),
                ),
            ]
        )

    def test_backtick_in_a_body_keeps_the_backslash_before_a_double_quote(self):
        quotes = '`b \\"c d\\"`\n'
        dollar = "`b \\$(c)`\n"
        self.assert_scans(
            [
                (
                    f"a <<E\n{quotes}E",
                    _redirected("a", to=[("<<", quotes)]),
                    _command("b", '"c', 'd"', operator="`", parent=0, quoted=(False, True, True)),
                ),
                (
                    f"a <<E\n{dollar}E",
                    _redirected("a", to=[("<<", dollar)]),
                    _command("b", "$(c)", operator="`", parent=0),
                    _command("c", operator="$(", parent=1),
                ),
            ]
        )

    def test_unbalanced_substitution_in_an_unquoted_body_is_not_parsed(self):
        for text in ("$(b", "`b", "$((1)", "${b", "${ b}"):
            self.assert_parsed([f"a <<E\n{text}\nE"], False)
            self.assert_parsed([f"a <<'E'\n{text}\nE", f"a <<E\n\\{text}\nE"], True)

    def test_odd_trailing_backslashes_join_lines_in_an_unquoted_body(self):
        # Whether the target keeps the continuation is not specified.
        cases = [
            # (body as written, body joined, nested commands)
            ("b\\\nE\nc\n", "bE\nc\n", ()),
            ("b\\\\\\\nE\nc\n", "b\\\\E\nc\n", ()),
            ("$\\\n(b 1)\n", "$(b 1)\n", (_command("b", "1", operator="$(", parent=0),)),
        ]
        for written, joined, nested in cases:
            with self.subTest(body=written):
                owner, *rest = shell_parse.scan_commands(f"a <<E\n{written}E\nd")
                self.assertIn(
                    owner,
                    [_redirected("a", to=[("<<", target)]) for target in (written, joined)],
                )
                self.assertEqual(rest, [*nested, _command("d", operator="\n")])
        self.assert_scans(
            [
                # An even number joins nothing, and a joined line can be the end line.
                (
                    "a <<E\nb\\\\\nE\nd",
                    _redirected("a", to=[("<<", "b\\\\\n")]),
                    _command("d", operator="\n"),
                ),
                (
                    "a <<EF\nb\nE\\\nF\nd",
                    _redirected("a", to=[("<<", "b\n")]),
                    _command("d", operator="\n"),
                ),
            ]
        )

    def test_joined_line_can_end_a_dash_body(self):
        self.assert_scans(
            [
                (
                    f"a <<-EF\n{written}\nrm x",
                    _redirected("a", to=[("<<-", "b\n")]),
                    _command("rm", "x", operator="\n"),
                )
                for written in ("b\nE\\\nF", "\tb\n\t\tE\\\nF")
            ]
        )
        # A quoted delimiter joins nothing.
        self.assert_scans(
            [("a <<-'EF'\nb\nE\\\nF\nrm x", _redirected("a", to=[("<<-", "b\nE\\\nF\nrm x")]))]
        )

    def test_missing_or_empty_delimiter_is_not_parsed(self):
        for operator in ("<<", "<<-"):
            for rest in ("", "\nb\n", "; b", " | b", "''\nb\n\n", '""\nb\n\n'):
                self.assert_parsed([f"a {operator}{rest}"], False)
            self.assert_parsed([f"a {operator}E", f"a {operator}' '\nb\n \n"], True)

    def test_body_inside_a_substitution_hides_its_closer(self):
        for opener, closer in (("$(", ")"), ("<(", ")"), (">(", ")"), ("`", "`")):
            word = f"{opener}b <<E; c\ndon't )\nE\n{closer}"
            with self.subTest(word=word):
                self.assertEqual(
                    shell_parse.scan_commands(f"a {word} d"),
                    (
                        _command("a", word, "d"),
                        _redirected("b", operator=opener, parent=0, to=[("<<", "don't )\n")]),
                        _command("c", operator=";", parent=0),
                    ),
                )

    def test_newline_inside_a_substitution_starts_no_outer_body(self):
        self.assert_scans(
            [
                (
                    "a <<E $(b\nc) `d\ne`\nf\nE\ng",
                    _redirected("a", "$(b\nc)", "`d\ne`", to=[("<<", "f\n")]),
                    _command("b", operator="$(", parent=0),
                    _command("c", operator="\n", parent=0),
                    _command("d", operator="`", parent=0),
                    _command("e", operator="\n", parent=0),
                    _command("g", operator="\n"),
                )
            ]
        )

    def test_newline_inside_a_test_or_a_case_starts_the_body(self):
        tail = (_command("c", operator=")"), _command(operator=";;", keywords=("esac",)))
        owner = _redirected("a", to=[("<<", "d) ]]\n")])
        self.assert_scans(
            [
                (
                    "a <<E; [[ b &&\nd) ]]\nE\nc ]]",
                    owner,
                    _command("[[", "b", "&&", "c", "]]", operator=";"),
                ),
                (
                    "a <<E; case x in\nd) ]]\nE\nb) c;; esac",
                    owner,
                    _command("case", "x", "in", operator=";"),
                    *tail,
                ),
                (
                    "a <<E; case x\nd) ]]\nE\nin b) c;; esac",
                    owner,
                    _command("case", "x", "in", operator=";"),
                    *tail,
                ),
                (
                    "case x in b) a <<E;;\nd) ]]\nE\ny) c;; esac",
                    _command("case", "x", "in"),
                    owner._replace(operator=")"),
                    *tail,
                ),
            ]
        )

    def test_delimiter_followed_by_a_parenthesis_in_a_substitution_is_not_parsed(self):
        self.assert_parsed(
            [
                "a $(b <<E\nc\nE)", "a $(b <<E\nc\nE)\nE\n)", "a <(b <<'E'\nE) x\nE\n)",
                "a >(b <<-E\n\tE)\nE\n)", "a `b <<E\nE)\nE\n`",
            ],
            False,
        )
        self.assert_parsed(
            ["a $(b <<E\nxE)\nE\n)", "a $(b <<E\n E)\nE\n)", "a $(b <<E\nEE)\nE\n)"], True
        )
        # A subshell inside a substitution is still in that substitution level.
        for opener, closer in (("$(", ")"), ("<(", ")"), (">(", ")"), ("`", "`")):
            for operator in ("<<", "<<-"):
                start = f"a {opener} (b {operator}E\n"
                self.assert_parsed([f"{start}E)\nrm x\nE\n) {closer}"], False)
                self.assert_parsed([f"{start}xE)\nrm x\nE\n) {closer}"], True)
        # The top level and a subshell in it are not a substitution level.
        self.assert_scans(
            [
                ("a <<E\nE)\nE", _redirected("a", to=[("<<", "E)\n")])),
                ("(a <<E\nE)\nE\n)", _redirected("a", operator="(", to=[("<<", "E)\n")])),
            ]
        )

    def test_here_document_pending_at_the_end_of_its_level_is_not_parsed(self):
        for opener, closer in (("$(", ")"), ("<(", ")"), (">(", ")"), ("`", "`")):
            self.assert_parsed(
                [f"a {opener}b <<E{closer}", f"a {opener}b <<E{closer}\nc\nE"], False
            )
            self.assert_parsed([f"a {opener}b <<E\nE\n{closer}", f"a {opener}b <E{closer}"], True)

    def test_operator_touching_a_word_with_an_open_bracket_is_not_parsed(self):
        self.assert_parsed(["a[1<<2]=3", "a[1<<-2]=3\nrm x"], False)
        self.assert_parsed(["a[1 <<2]=3\nrm x\n2]=3", "x=1 a[1 <<-2]=3\nrm x"], False)
        for operator in ("<<", "<<-"):
            end = f"{operator}E\nE"
            self.assert_parsed([f"a b[{end}", f"a b[c]{end}", f"[{end}"], False)
            self.assert_parsed(
                [f"a b[ {end}", f"a b{end}", f"a ]{end}", f"a '['{end}", f"a \\[{end}"], True
            )
        self.assert_parsed(["((a[1<<2]))", "((a[1<<-2]))"], True)

    def test_here_document_body_counts_toward_the_depth_limit(self):
        for levels, parsed in ((62, True), (63, False), (5000, False)):
            with self.subTest(innermost=levels):
                # The body and the $( ) in it add one entry each.
                self.assertIs(_is_parsed("x " + _nest(levels, "<<E\n$(b)\nE\n")), parsed)
        for levels, parsed in ((63, True), (64, False), (5000, False)):
            with self.subTest(outermost=levels):
                self.assertIs(_is_parsed(f"x <<E\n{_nest(levels, '1')}\nE"), parsed)

    def test_word_that_ends_in_an_open_subscript_is_not_parsed(self):
        def coarse(*words, to=(), **fields):
            return _redirected(*words, to=to, **fields)._replace(coarse=True)

        here = [("<<", "2]=3")]
        after_newline = (coarse(operator="\n", to=here), coarse("rm", "x", operator="\n"))
        after_semicolon = coarse("rm", "x", operator=";")
        self.assert_scans(
            [
                (
                    "a[1\n<<2]=3\nb x",
                    coarse("a[1"),
                    coarse(operator="\n", to=here),
                    coarse("b", "x", operator="\n"),
                ),
                (
                    "a[1;<<2]=3\nrm x",
                    coarse("a[1"),
                    coarse(operator=";", to=here),
                    coarse("rm", "x", operator="\n"),
                ),
                ("a[1 #]=3; echo z", coarse("a[1", "#]=3"), coarse("echo", "z", operator=";")),
                (
                    "a[1 | b <<2]=3",
                    coarse("a[1"),
                    coarse("b", operator="|", previous=0, to=here),
                ),
                ("a[1 + 2]=3; b", coarse("a[1", "+", "2]=3"), coarse("b", operator=";")),
                ("x=1 a[1 ]=3", coarse("x=1", "a[1", "]=3")),
                ("x=1 y=2 a[1 ]=3", coarse("x=1", "y=2", "a[1", "]=3")),
                (">f a[1 ]=3; b", coarse("a[1", "]=3", to=[(">", "f")]), coarse("b", operator=";")),
                # A quoted part does not close the subscript.
                ('a["1"\n<<2]=3\nrm x', coarse("a[", "1"), *after_newline),
                ("a['k' #]=3; rm x", coarse("a[", "k", "#]=3"), after_semicolon),
                # The "]" closes only the inner bracket.
                ("a[b[1]\n<<2]=3\nrm x", coarse("a[b[1]"), *after_newline),
                ("a[b[1] #]=3; rm x", coarse("a[b[1]", "#]=3"), after_semicolon),
            ]
        )

    def test_open_subscript_after_time_or_a_keyword_is_not_parsed(self):
        def coarse(*words, to=(), **fields):
            return _redirected(*words, to=to, **fields)._replace(coarse=True)

        for prefix in ("time", "time -p", "time !"):
            self.assert_scans(
                [
                    (
                        f"{prefix} a[1 <<2]=3\nb x",
                        coarse(*prefix.split(), "a[1", to=[("<<", "2]=3")]),
                        coarse("b", "x", operator="\n"),
                    ),
                    (
                        f"{prefix} a[1 #]=3; rm y",
                        coarse(*prefix.split(), "a[1", "#]=3"),
                        coarse("rm", "y", operator=";"),
                    ),
                ]
            )
        self.assert_parsed(["b; a[1 ]=3", "if a[1 ]=3; then b; fi"], False)

    def test_closed_quoted_or_argument_bracket_is_parsed(self):
        self.assert_scans(
            [
                ("a[1]=3 b", _command("a[1]=3", "b")),
                ('a["1 2"]=3 b', _command("a[1 2]=3", "b", quoted=(True, False))),
                ("a[b[1]]=3 c", _command("a[b[1]]=3", "c")),
                ("x=1 a[1]=3 b", _command("x=1", "a[1]=3", "b")),
                ("time a[1]=3 b", _command("time", "a[1]=3", "b")),
                ("echo a[1 b", _command("echo", "a[1", "b")),
                ("time a b[1 c", _command("time", "a", "b[1", "c")),
                ("echo a[1 <<E\nx\nE", _redirected("echo", "a[1", to=[("<<", "x\n")])),
                ("[ a ]", _command("[", "a", "]")),
                ("a\\[1 b", _command("a[1", "b", quoted=(True, False))),
                ("time a b", _command("time", "a", "b")),
            ]
        )


if __name__ == "__main__":
    unittest.main()
