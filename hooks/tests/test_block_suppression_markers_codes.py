"""Verdict tests: hooks/block_suppression_markers.py compares the codes of a marker.

A marker that covers more than before is new; one that covers less is not.
Marker strings are assembled with ``marker()``, see test_block_suppression_markers.
"""

import tempfile
import unittest
from pathlib import Path

from test_block_suppression_markers import (
    ALLOWED,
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
    TS_IGNORE,
    TYPE_IGNORE,
    VerdictCase,
    edit,
    in_code,
    java,
    marker,
    run_hook,
    verdict,
    write_payload,
)
from test_scan_growth import (
    SHRINK,
    STALL_SECONDS,
    assert_linear,
    children_cpu_seconds,
)

NOQA_FORMS = ((NOQA, " noqa: "), (FILE_NOQA, " ruff: noqa: "))


def nosec(rest: str) -> str:
    return marker(" nosec" + rest)


class TestCodesOfAMarker(VerdictCase):
    """The old and the new marker are compared by the codes that they name."""

    def assert_three_steps(self, label: str, one: str, two: str, blanket: str) -> None:
        self.assert_denied(label, one, blanket)
        self.assert_denied(label, two, blanket)
        self.assert_denied(label, one, two)
        self.assert_passes(two, one)
        self.assert_passes(blanket, one)

    def test_python_markers_may_narrow_but_not_widen(self) -> None:
        rows = [
            (NOQA, " noqa: E501", " noqa: E501, F401", " noqa"),
            (FILE_NOQA, " ruff: noqa: E501", " ruff: noqa: E501, F401", " ruff: noqa"),
            (TYPE_IGNORE, " type: ignore[a]", " type: ignore[a, b]", " type: ignore"),
            (PYRIGHT, " pyright: ignore[a]", " pyright: ignore[b, a]", " pyright: ignore"),
            (RUFF, " ruff: ignore[E501]", " ruff: ignore[E501, D1]", " ruff: ignore[all]"),
            (PYLINT, " pylint: disable=a", " pylint: disable=a,b", " pylint: disable=all"),
            (
                MYPY,
                " mypy: disable-error-code=a",
                ' mypy: disable-error-code="a, b"',
                " mypy: ignore-errors",
            ),
        ]
        for label, one, two, blanket in rows:
            self.assert_three_steps(label, marker(one), marker(two), marker(blanket))

    def test_script_and_go_markers_may_narrow_but_not_widen(self) -> None:
        rows = [
            (
                ESLINT_LINE,
                " eslint-disable-line no-alert",
                " eslint-disable-line no-alert, no-eval",
                " eslint-disable-line",
            ),
            (
                BIOME_LINE,
                " biome-ignore lint/a: r",
                " biome-ignore lint/a lint/b: r",
                " biome-ignore: r",
            ),
            (GO, "nolint:errcheck", "nolint:errcheck,gosec", "nolint"),
            (CLANG_TIDY, " NOLINT(a-b)", " NOLINT(a-b, c-d)", " NOLINT"),
        ]
        for label, one, two, blanket in rows:
            forms = (marker(rest, "//") for rest in (one, two, blanket))
            self.assert_three_steps(label, *forms)

    def test_attributes_and_annotations_may_narrow_but_not_widen(self) -> None:
        for label, name in ((RUST_ALLOW, "allow"), (RUST_EXPECT, "expect")):
            forms = (
                marker(f"[{name}({codes})]")
                for codes in ("dead_code", "dead_code, unused", "warnings")
            )
            self.assert_three_steps(label, *forms)
        self.assert_three_steps(JAVA, java('("a")'), java('({"a", "b"})'), java('("all")'))
        self.assert_three_steps(
            KOTLIN,
            marker('Suppress("A")', "@"),
            marker('Suppress("A", "B")', "@"),
            marker('Suppress("all")', "@"),
        )

    def test_another_code_of_the_same_width_is_new(self) -> None:
        self.assert_denied(NOQA, marker(" noqa: E501"), marker(" noqa: E50"))
        self.assert_denied(NOQA, marker(" noqa: E501"), marker(" noqa: F401"))
        self.assert_denied(
            TYPE_IGNORE, marker(" type: ignore[arg-type]"), marker(" type: ignore[arg]")
        )

    def test_added_lower_case_noqa_code_is_denied(self) -> None:
        self.assert_denied(NOQA, marker(" noqa: E501"), marker(" noqa: E501, f401"))

    def test_unreadable_list_that_widens_is_denied(self) -> None:
        long_list = '("a,b", "' + "long-code-" * 12 + '"'
        self.assert_denied(JAVA, java(long_list + ")"), java(long_list + ', "c")'))
        self.assert_denied(
            KOTLIN, marker('Suppress("a,b")', "@"), marker('Suppress("all")', "@")
        )

    def test_nosec_is_denied_when_it_loses_or_gains_an_id(self) -> None:
        rows = [
            (" B602 - trusted input", " - trusted input"),
            (" B602", " B602, B101"),
            (" B602 check_input() validates", " check_input() validates"),
            (" B602 - validated by check_input", " - validated by check_input"),
            ("[B602]", ""),
            (" [B602]", ""),
            (" (B602)", ""),
            ("[B602]", "[B602, B607]"),
            (" B602", " B602 and B607"),
            (" B602", " B602/B607"),
            (" - B602", ""),
            (" assert_used", ""),
            (" assert_used", " assert_used, B602"),
            (" assert_used", " assert_used, try_except_pass"),
            (" check_input() validates", " check_args() validates"),
            (" B602, assert_used", " assert_used"),
        ]
        for old, new in rows:
            self.assert_denied(NOSEC, nosec(old), nosec(new))

    def test_nosec_passes_when_its_ids_stay_or_shrink(self) -> None:
        rows = [
            ("[B602, B607]", "[B602]"),
            (" B602", "[B602]"),
            (" assert_used", " assert_used - reason"),
            ("", " assert_used"),
            ("", " B602"),
            (" - trusted input", " - validated input"),
            (" B602 - trusted input", " B602 - check_input() validates"),
            (" B602 - trusted input", " B602 - validated input"),
        ]
        for old, new in rows:
            self.assert_passes(nosec(old), nosec(new))

    def test_mypy_switched_off_errors_do_not_count(self) -> None:
        off = " mypy: ignore-errors=False"
        on = " mypy: ignore-errors=True"
        misc = " mypy: disable-error-code=misc"
        self.assert_denied(MYPY, marker(off), marker(on))
        for setting in (
            "ignore-errors=True",
            "ignore-errors = True",
            "ignore-errors",
            "disable-error-code=b",
        ):
            self.assert_denied(MYPY, marker(misc), marker(f"{misc}, {setting}"))
        self.assert_passes("", marker(off))
        self.assert_passes(marker(misc), marker(misc + ", ignore-errors=False"))

    def test_eslint_list_is_read_over_lines_and_through_quotes(self) -> None:
        start = " eslint-disable\n   no-alert,\n   no-eval"
        old = marker(start + " */", "/*")
        self.assert_denied(ESLINT_BLOCK, old, marker(" eslint-disable */", "/*"))
        self.assert_denied(ESLINT_BLOCK, old, marker(start + ", no-undef */", "/*"))
        self.assert_passes(old, marker(" eslint-disable\n   no-eval */", "/*"))
        self.assert_denied(
            ESLINT_LINE,
            marker(" eslint-disable-line 'a'", "//"),
            marker(" eslint-disable-line", "//"),
        )
        reason = " eslint-disable-line no-alert -- "
        self.assert_passes(
            marker(reason + "old, reason", "//"), marker(reason + "new, words", "//")
        )

    def test_biome_rule_to_its_whole_group_is_denied(self) -> None:
        self.assert_denied(
            BIOME_LINE,
            marker(" biome-ignore lint/a/b(x): r", "//"),
            marker(" biome-ignore lint: r", "//"),
        )

    def test_java_annotation_that_widens_in_any_layout_is_denied(self) -> None:
        old = java('(value = "a")')
        for new in ('("all")', '\n("all")', ' /* c */ ("all")'):
            self.assert_denied(JAVA, old, java(new))
        self.assert_denied(JAVA, java('("a,b")'), java('({"a", "b"})'))
        self.assert_passes(java('(value = {"a", "b"})'), java('("a")'))

    def test_bracket_list_on_the_next_line_does_not_belong_to_the_marker(self) -> None:
        self.assert_denied(
            TYPE_IGNORE, marker(" type: ignore[a]"), marker(" type: ignore\n[a]")
        )

    def test_rust_list_that_gains_a_code_is_denied(self) -> None:
        self.assert_denied(RUST_ALLOW, marker("[allow (a)]"), marker("[allow (a, b)]"))
        nested = "[allow(a, /* x /* y */ z */ b"
        self.assert_denied(RUST_ALLOW, marker(nested + ")]"), marker(nested + ", c)]"))

    def test_overlong_list_is_denied(self) -> None:
        long_list = marker(" noqa: " + "E501, " * 400 + "F401")
        self.assert_denied(NOQA, marker(" noqa"), long_list)
        code = marker(" noqa: E501")
        self.assert_denied(NOQA, code, code + "," + " " * 2000 + "F401")

    def test_jsdoc_ts_ignore_is_denied(self) -> None:
        self.assert_denied(TS_IGNORE, "", marker(" @ts-ignore */", "/**"))

    def test_end_of_a_range_passes(self) -> None:
        self.assert_passes("", marker(" biome-ignore-end lint/a: r", "//"))
        self.assert_passes("", marker(" NOLINTEND(a-b)", "//"))

    def test_unchanged_marker_passes_when_the_next_line_changes(self) -> None:
        forms = [
            marker(" NOLINT(build/c++11)", "//"),
            marker('[expect(dead_code, reason = "x",)]'),
            marker("[allow(\n    dead_code, // why\n    unused,\n)]"),
        ]
        for form in forms:
            with self.subTest(form=form):
                got = verdict(edit(f"{form}\nfn f() {{}}\n", f"{form}\nfn g() {{}}\n"))
                self.assertEqual(got, ALLOWED)

    def test_unchanged_unreadable_marker_passes_when_the_code_behind_it_changes(
        self,
    ) -> None:
        kotlin = marker('Suppress(names = ["A"', "@")
        rows = [
            (KOTLIN, kotlin + "])", kotlin + ', "B"])'),
            (JAVA, java('({"a", // c\n"b"})'), java('({"a", // c\n"b", "c"})')),
            (JAVA, java("(Names.RAW + X)"), java("(Names.RAW + X + Y)")),
            (
                RUST_ALLOW,
                marker('[allow(a, reason = "x \\" y")]'),
                marker('[allow(a, b, reason = "x \\" y")]'),
            ),
            (TYPE_IGNORE, marker(" type: ignore[a"), marker(" type: ignore[a, b")),
            (NOQA, marker(" noqa: E501" + " " * 2000), marker(" noqa" + " " * 2000)),
        ]
        for label, form, wider in rows:
            with self.subTest(form=form):
                old = f"{form}\nint x;\n"
                self.assertEqual(verdict(edit(old, f"{form}\nint y;\n")), ALLOWED)
                got = verdict(edit(old, f"{wider}\nint x;\n"))
                self.assertEqual(got, (2, [(label, 1)]))

    def test_unchanged_unreadable_marker_passes_but_a_second_one_is_denied(self) -> None:
        form = java('("a,b")') + "\nint y;\n"
        self.assertEqual(verdict(edit("int x;\n" + form, "int z;\n" + form)), ALLOWED)
        got = verdict(edit("int x;\n" + form, "int x;\n" + java('("c,d")') + "\n" + form))
        self.assertEqual(got, (2, [(JAVA, 1)]))

    def test_move_to_another_line_passes_unless_the_marker_widens(self) -> None:
        old = "a = 1  " + marker(" noqa: E501") + "\nb = 2\n"
        moved = "a = 1\nb = 2  " + marker(" noqa: E501") + "\n"
        wider = "a = 1\nb = 2  " + marker(" noqa: E501, F401") + "\n"
        self.assertEqual(verdict(edit(old, moved)), ALLOWED)
        self.assertEqual(verdict(edit(old, wider)), (2, [(NOQA, 1)]))

    def test_one_of_two_markers_that_widens_is_denied_with_count_one(self) -> None:
        first, second = in_code(marker(" noqa: E501")), in_code(marker(" noqa: F401"))
        for wide in (" noqa", " noqa: E501, F401"):
            for new in (in_code(marker(wide)) + second, first + in_code(marker(wide))):
                with self.subTest(new=new):
                    got = verdict(edit(first + second, new))
                    self.assertEqual(got, (2, [(NOQA, 1)]))

    def test_null_old_string_counts_as_empty_text(self) -> None:
        for new, expected in (("x = 1", 0), ("x = 1  " + marker(" noqa: E501"), 2)):
            with self.subTest(new=new):
                payload = edit("", new)
                payload["tool_input"]["old_string"] = None
                r = run_hook(payload)
                self.assertEqual(r.returncode, expected, r.stderr)
                self.assertNotIn("Traceback", r.stderr)

    def test_multiedit_compares_each_edit_on_its_own(self) -> None:
        def change(old: str, new: str) -> dict:
            return {"old_string": in_code(old), "new_string": in_code(new)}

        one, two = marker(" noqa: E501"), marker(" noqa: E501, F401")
        rows = [
            ([change(two, one), change(two, one)], ALLOWED),
            ([change(two, one), change(one, two)], (2, [(NOQA, 1)])),
            ([change(marker(" noqa"), ""), change("", one)], (2, [(NOQA, 1)])),
        ]
        for edits, expected in rows:
            with self.subTest(edits=edits):
                tool_input = {"file_path": "app.py", "edits": edits}
                got = verdict({"tool_name": "MultiEdit", "tool_input": tool_input})
                self.assertEqual(got, expected)

    def test_write_compares_the_codes_with_the_file_on_disk(self) -> None:
        one, two = in_code(marker(" noqa: E501")), in_code(marker(" noqa: E501, F401"))
        rows = [(one, two, (2, [(NOQA, 1)])), (two, one, ALLOWED)]
        for old, new, expected in rows:
            with self.subTest(old=old), tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / "module.py"
                path.write_text(old, encoding="utf-8")
                self.assertEqual(verdict(write_payload(str(path), new)), expected)

    def test_cost_of_ten_thousand_markers_on_one_line_is_linear(self) -> None:
        def cost(line: str) -> float:
            payload = edit(line if has_old else "", line + form)
            before = children_cpu_seconds()
            r = run_hook(payload, timeout=STALL_SECONDS)
            seconds = children_cpu_seconds() - before
            self.assertEqual(r.returncode, 2, r.stderr)
            self.assertIn("BLOCKED", r.stderr)
            return seconds / len(line)

        forms = [
            marker(" noqa "),
            nosec(" assert_used "),
            marker(" eslint-disable-line a, ", "//"),
            java("( "),
        ]
        for form in forms:
            small, full = (form * n for n in (10_000 // SHRINK, 10_000))
            for has_old in (False, True):
                with self.subTest(form=form, has_old=has_old):
                    assert_linear(self, cost, small, full)


class TestRuffSpaceBeforeBracket(VerdictCase):
    """ruff reads the bracket list after a space or a tab."""

    def test_space_or_tab_before_the_bracket_is_denied(self) -> None:
        for word in ("ignore", "disable", "file-ignore"):
            for gap in (" ", "\t"):
                for code in ("F401", "E501"):
                    form = marker(f" ruff: {word}{gap}[{code}]")
                    self.assert_denied(RUFF, "", form)
                    self.assert_reads(form, RUFF, {code})

    def test_every_code_in_a_spaced_list_is_read(self) -> None:
        form = marker(" ruff: ignore [F401, E501, B008]")
        self.assert_reads(form, RUFF, {"F401", "E501", "B008"})

    def test_spaced_list_that_gains_a_code_is_denied(self) -> None:
        for word in ("ignore", "disable", "file-ignore"):
            old = marker(f" ruff: {word}[F401]")
            self.assert_denied(RUFF, old, marker(f" ruff: {word} [F401, E501]"))

    def test_adding_a_space_or_dropping_a_code_passes(self) -> None:
        for word in ("ignore", "disable", "file-ignore"):
            spaced = marker(f" ruff: {word} [F401]")
            self.assert_passes(marker(f" ruff: {word}[F401]"), spaced)
            self.assert_passes(marker(f" ruff: {word} [F401, E501]"), spaced)

    def test_prose_between_the_word_and_a_bracket_stays_allowed(self) -> None:
        for rest in (" ruff: disable the rule", " ruff: disable the [F401] rule"):
            self.assert_passes("", marker(rest))


class TestAdjacentNoqaCodes(VerdictCase):
    """Codes written with nothing between them are separate codes."""

    def test_adjacent_codes_are_read_separately(self) -> None:
        for label, head in NOQA_FORMS:
            self.assert_reads(marker(head + "E501F401"), label, {"E501", "F401"})
            self.assert_reads(
                marker(head + "PLR0913UP007B008"),
                label,
                {"PLR0913", "UP007", "B008"},
            )

    def test_adjacent_code_added_to_a_list_is_denied(self) -> None:
        for label, head in NOQA_FORMS:
            for old, new in (
                ("E501", "E501F401"),
                ("F401", "E501F401"),
                ("E501, F401", "E501F401B008"),
                ("E501, F401", "E501F40"),
            ):
                self.assert_denied(label, marker(head + old), marker(head + new))

    def test_joining_or_dropping_listed_codes_passes(self) -> None:
        for _, head in NOQA_FORMS:
            for old, new in (
                ("E501, F401", "E501F401"),
                ("PLR0913, UP007", "UP007PLR0913"),
                ("E501F401", "E501, F401"),
                ("E501F401", "F401"),
            ):
                self.assert_passes(marker(head + old), marker(head + new))

    def test_write_compares_adjacent_codes_with_the_file_on_disk(self) -> None:
        new = in_code(marker(" noqa: E501F401"))
        rows = [(" noqa: E501, F401", ALLOWED), (" noqa: E501", (2, [(NOQA, 1)]))]
        for on_disk, expected in rows:
            with self.subTest(on_disk=on_disk), tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / "module.py"
                path.write_text(in_code(marker(on_disk)), encoding="utf-8")
                self.assertEqual(verdict(write_payload(str(path), new)), expected)


if __name__ == "__main__":
    unittest.main()
