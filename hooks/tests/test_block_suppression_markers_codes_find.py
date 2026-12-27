"""Return values of find_markers and added_markers in block_suppression_markers.

Marker strings are assembled with ``marker()``, see test_block_suppression_markers.
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # hooks/
import block_suppression_markers
from test_block_suppression_markers import (
    BIOME_BLOCK,
    BIOME_LINE,
    CLANG_TIDY,
    ESLINT_BLOCK,
    ESLINT_LINE,
    FILE_NOQA,
    GO,
    JAVA,
    KOTLIN,
    MYPY,
    NOQA,
    NOSEC,
    PYLINT,
    PYRIGHT,
    RUFF,
    RUST_ALLOW,
    RUST_EXPECT,
    TS_EXPECT_ERROR,
    TS_IGNORE,
    TS_NOCHECK,
    TYPE_IGNORE,
    java,
    marker,
)

LIST_LIMIT = 2000
TAIL = "\nx = 1\n"
LONG = "long-code-" * 12  # one code of 120 characters


class TestFindMarkers(unittest.TestCase):
    """Each marker comes with the set of its codes; an empty set means all codes."""

    def assert_codes(self, rows: list[tuple[str, str, set[str]]]) -> None:
        for label, form, codes in rows:
            with self.subTest(form=form):
                got = block_suppression_markers.find_markers("a\n" + form + TAIL)
                self.assertEqual(got, [(label, frozenset(codes))])

    def assert_unreadable(self, rows: list[tuple[str, str, str, str]]) -> None:
        """The result is the text behind the marker word, without its closer and
        all that follows it: the last item of a row."""
        for label, start, text, behind in rows:
            with self.subTest(form=start + text + behind):
                got = block_suppression_markers.find_markers(
                    "a\n" + start + text + behind + TAIL
                )
                self.assertEqual(got, [(label, text)])

    def test_text_without_a_marker_gives_an_empty_list(self) -> None:
        for text in ("", None, "x = 1\n", marker(" type: int")):
            with self.subTest(text=text):
                self.assertEqual(block_suppression_markers.find_markers(text), [])

    def test_every_marker_of_the_text_is_found(self) -> None:
        text = "\n".join(
            [
                marker(" noqa: E501"),
                marker(" @ts-ignore", "//"),
                marker(" noqa"),
                marker(" noqa: E501"),
            ]
        )
        expected = [
            (NOQA, frozenset({"E501"})),
            (NOQA, frozenset()),
            (NOQA, frozenset({"E501"})),
            (TS_IGNORE, frozenset()),
        ]
        self.assertCountEqual(block_suppression_markers.find_markers(text), expected)

    def test_reads_square_bracket_lists(self) -> None:
        self.assert_codes(
            [
                (TYPE_IGNORE, marker(" type: ignore"), set()),
                (TYPE_IGNORE, marker(" type: ignore[]"), set()),
                (TYPE_IGNORE, marker(" type: ignore why [a]"), set()),
                (TYPE_IGNORE, marker(" type: ignore[arg-type]"), {"arg-type"}),
                (TYPE_IGNORE, marker(" type: ignore [ a , \"b\", 'c', ]"), {"a", "b", "c"}),
                (TYPE_IGNORE, marker(" type: ignore[a] why, b"), {"a"}),
                (TYPE_IGNORE, marker(" type: ignore[a, all]"), set()),
                (TYPE_IGNORE, marker(" type: ignore[all-of-it]"), {"all-of-it"}),
                (PYRIGHT, marker(" pyright: ignore[reportAny]"), {"reportAny"}),
                (RUFF, marker(" ruff: file-ignore[E501, F401]"), {"E501", "F401"}),
            ]
        )

    def test_reads_rust_and_clang_tidy_lists(self) -> None:
        self.assert_codes(
            [
                (RUST_ALLOW, marker("[allow(a, clippy::all)]"), {"a", "clippy::all"}),
                (RUST_ALLOW, marker("![allow (\n  a, // why, not\n  b,\n)]"), {"a", "b"}),
                (RUST_ALLOW, marker("[allow(\n a, // see (x)\n b\n)]"), {"a", "b"}),
                (RUST_ALLOW, marker("[allow(a, warnings)]"), set()),
                (RUST_EXPECT, marker('[expect(a, reason = "b, c",)]'), {"a"}),
                (CLANG_TIDY, marker(" NOLINT(build/c++11)", "//"), {"build/c++11"}),
                (CLANG_TIDY, marker(" NOLINTNEXTLINE(a-b,\n c-*)", "//"), {"a-b", "c-*"}),
                (CLANG_TIDY, marker(" NOLINT(*)", "//"), set()),
                (CLANG_TIDY, marker(" NOLINT (a-b)", "//"), set()),
                (CLANG_TIDY, marker(" NOLINT: a-b", "//"), set()),
            ]
        )

    def test_rust_comment_beside_the_reason_sign_counts_as_whitespace(self) -> None:
        self.assert_codes(
            [
                (RUST_ALLOW, marker('[allow(a, b, reason = // why\n "x")]'), {"a", "b"}),
                (RUST_ALLOW, marker('[allow(a, reason // why\n = "x")]'), {"a"}),
                (RUST_ALLOW, marker('[allow(a, reason = // "y", b\n "x")]'), {"a"}),
            ]
        )

    def test_reads_java_and_kotlin_lists(self) -> None:
        self.assert_codes(
            [
                (JAVA, java(""), set()),
                (JAVA, java("({})"), set()),
                (JAVA, java('("unchecked")'), {"unchecked"}),
                (JAVA, java('\n(value = {\n"a",\n"b",\n})'), {"a", "b"}),
                (JAVA, java('({"a", "all"})'), set()),
                (JAVA, java('({"warnings", "*"})'), {"warnings", "*"}),
                (KOTLIN, marker('Suppress("A", "B")', "@"), {"A", "B"}),
                (KOTLIN, marker('file:Suppress(names = {"A"})', "@"), {"A"}),
            ]
        )

    def test_other_list_shapes_are_unreadable(self) -> None:
        square = marker(" type: ignore")
        rust = marker("[allow")
        self.assert_unreadable(
            [
                (TYPE_IGNORE, square, "[a,", "\nb]"),
                (TYPE_IGNORE, square, "[a b", "]"),
                (TYPE_IGNORE, square, "[a[b", "]]"),
                (TYPE_IGNORE, square, "[a,,b", "]"),
                (TYPE_IGNORE, square, "[a", ""),
                (RUST_ALLOW, rust, "(a, /* c */ b", ")]"),
                (RUST_ALLOW, rust, '(a, reason = "x \\" y"', ")]"),
                (CLANG_TIDY, marker(" NOLINT", "//"), "(a b", ")"),
                (JAVA, java(""), '("a,b"', ")"),
                (JAVA, java(""), '("a b"', ")"),
                (JAVA, java(""), '("a\\n"', ")"),
                (JAVA, java(""), '("a" + B', ")"),
                (JAVA, java(""), ' /* c */ ("a"', ")"),
                (JAVA, java(""), ' // c\n("a"', ")"),
                (JAVA, java(""), '({"a", // c\n"b"}', ")"),
                (TYPE_IGNORE, square, f"[a b, {LONG}, c", "]"),
                (PYRIGHT, marker(" pyright: ignore"), f"[a b, {LONG}, c", "]"),
                (RUFF, marker(" ruff: ignore"), f"[a b, {LONG}, c", "]"),
                (RUST_ALLOW, rust, f"(a b, {LONG}, c", ")]"),
                (RUST_EXPECT, marker("[expect"), f"(a b, {LONG}, c", ")]"),
                (CLANG_TIDY, marker(" NOLINT", "//"), f"(a b, {LONG}, c", ")"),
                (JAVA, java(""), f'("a,b", "{LONG}", "c"', ")"),
                (KOTLIN, marker("Suppress", "@"), f'("a,b", "{LONG}", "c"', ")"),
                # Accepted loss: a closer inside the list ends the text early.
                (JAVA, java(""), '({"a", // (c', ')\n"b"})'),
            ]
        )

    def test_reads_noqa_codes_up_to_the_reason(self) -> None:
        self.assert_codes(
            [
                (NOQA, marker(" noqa"), set()),
                (NOQA, marker(" noqa: why"), set()),
                (NOQA, marker(" noqa E501"), set()),
                (NOQA, marker(" noqa:E501 F401"), {"E501", "F401"}),
                (NOQA, marker(" noqa: E501, f401"), {"E501", "f401"}),
                (NOQA, marker(" NoQA : E501,F401  why not"), {"E501", "F401"}),
                (FILE_NOQA, marker(" flake8: noqa: PLR2004"), {"PLR2004"}),
            ]
        )

    def test_reads_nosec_ids_or_else_one_code_of_all_names(self) -> None:
        rows = [
            ("", set()),
            (" trusted input", set()),
            (" -- B602", set()),
            (" xB602 B602x", set()),
            (" (B602), B101 and check_input", {"B602", "B101"}),
            (" assert_used " + marker(" B602"), {"assert_used"}),
            (" B602_a", {"B602_a"}),
            (
                " try_except_pass, assert_used, assert_used",
                {"assert_used try_except_pass"},
            ),
        ]
        self.assert_codes([(NOSEC, marker(" nosec" + rest), codes) for rest, codes in rows])

    def test_reads_assigned_lists(self) -> None:
        self.assert_codes(
            [
                (PYLINT, marker(" pylint: disable"), set()),
                (PYLINT, marker(" pylint: disable=a, all"), set()),
                (PYLINT, marker(" pylint: disable=all-a, b  " + marker(" c")), {"all-a", "b"}),
                (PYLINT, marker(" pylint: disable-next = a -- b"), {"a"}),
                (MYPY, marker(' mypy: disable-error-code="a, b"'), {"a", "b"}),
                (MYPY, marker(" mypy: disable-error-code=a, ignore-errors=False"), {"a"}),
                (MYPY, marker(" mypy: disable-error-code"), set()),
                (MYPY, marker(" mypy: ignore"), set()),
                (MYPY, marker(" mypy: ignore-errors=True, disable-error-code=a"), set()),
                (GO, marker("nolint", "//"), set()),
                (GO, marker("nolint:all", "//"), set()),
                (GO, marker("nolint // a:b", "//"), set()),
                (GO, marker("nolint:errcheck,gosec // why, not", "//"), {"errcheck", "gosec"}),
            ]
        )

    def test_reads_script_markers(self) -> None:
        self.assert_codes(
            [
                (ESLINT_LINE, marker(" eslint-disable-line", "//"), set()),
                (ESLINT_LINE, marker(" eslint-disable-line -- a, b", "//"), set()),
                (ESLINT_LINE, marker(" eslint-disable 'a', \"b/c\" -- d", "//"), {"a", "b/c"}),
                (
                    ESLINT_LINE,
                    marker(" eslint-disable-line no-eval, @ts/no-x2", "//"),
                    {"no-eval", "@ts/no-x2"},
                ),
                (ESLINT_BLOCK, marker(" eslint-disable */ f(a, b)", "/*"), set()),
                (ESLINT_BLOCK, marker(" eslint-disable\n a,\n b */ c", "/*"), {"a", "b"}),
                (ESLINT_BLOCK, marker(" eslint-disable\n a\n -- b, c */", "/*"), {"a"}),
                (BIOME_LINE, marker(" biome-ignore: a b", "//"), set()),
                (
                    BIOME_LINE,
                    marker(" biome-ignore lint/a/b(x) lint/c: d e", "//"),
                    {"lint/a/b(x)", "lint/c"},
                ),
                (BIOME_BLOCK, marker(" biome-ignore-all lint/a: b */", "/*"), {"lint/a"}),
                (TS_IGNORE, marker(" @ts-ignore: a, b", "//"), set()),
                (TS_EXPECT_ERROR, marker(" @ts-expect-error: a, b", "//"), set()),
                (TS_EXPECT_ERROR, marker(" @ts-expect-error why not", "//"), set()),
                (TS_NOCHECK, marker(" @ts-nocheck: a, b", "//"), set()),
                (TS_NOCHECK, marker(" @ts-nocheck why not", "//"), set()),
            ]
        )

    def test_list_that_ends_inside_the_limit_is_read_in_full(self) -> None:
        item = "a" * (LIST_LIMIT - 2)
        codes = ": E501"
        rows = [
            (TYPE_IGNORE, marker(" type: ignore") + f"[{item}]" + TAIL, {item}),
            (NOQA, marker(" noqa") + codes.ljust(LIST_LIMIT - 1) + TAIL, {"E501"}),
            (NOQA, marker(" noqa") + codes.ljust(LIST_LIMIT - 1), {"E501"}),
            (JAVA, java(" " * (LIST_LIMIT - 1)), set()),
        ]
        for label, text, expected in rows:
            with self.subTest(label=label, length=len(text)):
                got = block_suppression_markers.find_markers(text)
                self.assertEqual(got, [(label, frozenset(expected))])

    def test_list_that_does_not_end_inside_the_limit_gives_its_text(self) -> None:
        item = "a" * (LIST_LIMIT - 1)
        rows = [
            (TYPE_IGNORE, marker(" type: ignore") + f"[{item}]" + TAIL),
            (NOQA, marker(" noqa") + ": E501".ljust(LIST_LIMIT) + TAIL),
            (JAVA, java(" " * LIST_LIMIT + '("a")')),
            (ESLINT_BLOCK, marker(" eslint-disable" + " a,\n" * 500 + " b */", "/*")),
            (PYLINT, marker(" pylint: disable=a," + " " * LIST_LIMIT + "b") + TAIL),
            (RUST_ALLOW, marker("[allow(a," + " " * LIST_LIMIT + "b)]") + TAIL),
            (CLANG_TIDY, marker(" NOLINT(a," + " " * LIST_LIMIT + "b)", "//") + TAIL),
            (NOSEC, marker(" nosec B602," + " " * LIST_LIMIT + "B101") + TAIL),
            (MYPY, marker(" mypy: disable-error-code=a," + " " * LIST_LIMIT + "b") + TAIL),
            (GO, marker("nolint:a," + " " * LIST_LIMIT + "b", "//") + TAIL),
            (BIOME_LINE, marker(" biome-ignore a" + " " * LIST_LIMIT + "b: r", "//") + TAIL),
        ]
        for label, text in rows:
            with self.subTest(label=label):
                ((found, codes),) = block_suppression_markers.find_markers(text)
                self.assertEqual((found, type(codes)), (label, str))
                self.assertEqual(len(codes), LIST_LIMIT)
                self.assertIn(codes, text)


class TestAddedMarkers(unittest.TestCase):
    """Each new marker needs its own old marker that covers it."""

    def added(self, old: list[str], new: list[str]) -> list[tuple[str, int]]:
        return block_suppression_markers.added_markers("\n".join(old), "\n".join(new))

    def assert_added(self, rows: list[tuple[str, str, int]]) -> None:
        """Rows of (old, new, count); each word is the code list of one marker."""
        for old, new, count in rows:
            with self.subTest(old=old, new=new):
                texts = [
                    [marker(f" type: ignore[{codes}]") for codes in side.split()]
                    for side in (old, new)
                ]
                expected = [(TYPE_IGNORE, count)] if count else []
                self.assertEqual(self.added(*texts), expected)

    def test_reports_only_added_labels_in_pattern_order(self) -> None:
        clang, noqa, ignore = marker(" NOLINT", "//"), marker(" noqa: E501"), marker(" type: ignore")
        forms = [clang, noqa, ignore, noqa]
        rows = [
            ([], forms, [(TYPE_IGNORE, 1), (NOQA, 2), (CLANG_TIDY, 1)]),
            ([noqa], forms, [(TYPE_IGNORE, 1), (NOQA, 1), (CLANG_TIDY, 1)]),
            ([noqa, clang, noqa], forms, [(TYPE_IGNORE, 1)]),
            (forms, forms, []),
            (forms, [], []),
            ([], [], []),
        ]
        for old, new, expected in rows:
            with self.subTest(old=old, new=new):
                self.assertEqual(self.added(old, new), expected)

    def test_marker_of_another_label_covers_nothing(self) -> None:
        self.assertEqual(
            self.added([marker(" noqa")], [marker(" type: ignore[a]")]), [(TYPE_IGNORE, 1)]
        )

    def test_one_old_marker_covers_one_new_marker(self) -> None:
        self.assert_added([("a", "a a", 1), ("all", "a b", 1), ("all all", "a b", 0)])

    def test_equal_sets_cancel_before_any_other_pair(self) -> None:
        self.assert_added([("a,b a", "a b,a", 0), ("all a", "a all", 0), ("a", "b a", 1)])

    def test_widest_new_marker_chooses_first(self) -> None:
        self.assert_added([("a,b,c a,d,e", "a b,c", 0)])

    def test_new_marker_takes_the_narrowest_old_marker_that_covers_it(self) -> None:
        # An old marker for all codes is the widest one, not the narrowest.
        self.assert_added([("a,b,c a,b", "a c", 0), ("all a,b", "a c", 0)])
        # The width is the number of codes, not the length of their names.
        self.assert_added([("b,longcode b,c,d", "b c", 0)])

    def test_equal_widths_pair_in_text_order(self) -> None:
        self.assert_added(
            [("a,b a,c", "a c", 0), ("a,c a,b", "a c", 1), ("a,c a,b", "c a", 0)]
        )

    def test_unreadable_markers_cover_nothing_and_are_not_covered(self) -> None:
        unreadable = java('("a,b")')
        rows = [
            (unreadable, unreadable, []),
            (unreadable, java('("a")'), [(JAVA, 1)]),
            (unreadable, java('("c,d")'), [(JAVA, 1)]),
            (java('("all")'), unreadable, [(JAVA, 1)]),
            (java(f'("a,b", "{LONG}")'), java(f'("a,b", "{LONG}", "c")'), [(JAVA, 1)]),
        ]
        for old, new, expected in rows:
            with self.subTest(old=old, new=new):
                self.assertEqual(self.added([old], [new]), expected)

    def test_overlong_marker_equals_only_itself(self) -> None:
        form = marker(" noqa: E501" + " " * LIST_LIMIT)
        self.assertEqual(self.added([form], [form]), [])
        self.assertEqual(self.added([form], [form, form]), [(NOQA, 1)])
        self.assertEqual(self.added([form], [marker(" noqa: E501")]), [(NOQA, 1)])


if __name__ == "__main__":
    unittest.main()
