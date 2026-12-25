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
                    _command("b", operator="`", parent=0),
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
        self.assert_parsed(["a[1<<2]=3", "a b[<<E\nE", "a b[c]<<E\nE", "[<<E\nE"], False)
        self.assert_parsed(
            ["a b[ <<E\nE", "a b<<E\nE", "a ]<<E\nE", "a '['<<E\nE", "a \\[<<E\nE", "((a[1<<2]))"],
            True,
        )

    def test_here_document_body_counts_toward_the_depth_limit(self):
        for levels, parsed in ((62, True), (63, False), (5000, False)):
            with self.subTest(innermost=levels):
                # The body and the $( ) in it add one entry each.
                self.assertIs(_is_parsed("x " + _nest(levels, "<<E\n$(b)\nE\n")), parsed)
        for levels, parsed in ((63, True), (64, False), (5000, False)):
            with self.subTest(outermost=levels):
                self.assertIs(_is_parsed(f"x <<E\n{_nest(levels, '1')}\nE"), parsed)


if __name__ == "__main__":
    unittest.main()
