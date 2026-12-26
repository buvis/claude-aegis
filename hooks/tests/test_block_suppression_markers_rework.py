"""Verdict tests for three gaps: mypy options, ruff space, adjacent noqa codes.

Marker strings are assembled with ``marker()``, see test_block_suppression_markers.
"""

import re
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # hooks/
import block_suppression_markers
from test_block_suppression_markers import (
    FILE_NOQA,
    MYPY,
    NOQA,
    RUFF,
    edit,
    marker,
)

ALLOWED = (0, [])
NOQA_FORMS = ((NOQA, " noqa: "), (FILE_NOQA, " ruff: noqa: "))


def in_code(form: str) -> str:
    return f"a = 1  {form}\nb = 2\n"


def mypy(options: str) -> str:
    return marker(" mypy: " + options)


def verdict(payload: dict) -> tuple[int, list[tuple[str, int]]]:
    """The exit code, and each (label, count) that the block message lists."""
    code, _, err = block_suppression_markers.run(payload)
    if code == 2 and "BLOCKED" not in err:
        raise AssertionError(f"denied without a block message: {err!r}")
    found = re.findall(r"^  \+ (.+) \(x(\d+), in [^)]+\)$", err, re.MULTILINE)
    return code, [(label, int(count)) for label, count in found]


class VerdictCase(unittest.TestCase):
    def assert_denied(self, label: str, old: str, new: str) -> None:
        with self.subTest(old=old, new=new):
            got = verdict(edit(in_code(old), in_code(new)))
            self.assertEqual(got, (2, [(label, 1)]))

    def assert_passes(self, old: str, new: str) -> None:
        with self.subTest(old=old, new=new):
            self.assertEqual(verdict(edit(in_code(old), in_code(new))), ALLOWED)

    def assert_reads(self, form: str, label: str, codes: set[str]) -> None:
        with self.subTest(form=form):
            got = block_suppression_markers.find_markers(in_code(form))
            self.assertEqual(got, [(label, frozenset(codes))])


class TestMypyOptionAfterOtherOptions(VerdictCase):
    """ignore-errors=False first does not hide a later suppressing option."""

    def test_later_disable_error_code_is_a_new_marker(self) -> None:
        for options in (
            "ignore-errors=False, strict-equality, disable-error-code=misc",
            "ignore-errors=false, warn-unused-ignores, strict-equality, "
            "disable-error-code=misc",
        ):
            self.assert_denied(MYPY, "", mypy(options))
            self.assert_reads(mypy(options), MYPY, {"misc"})

    def test_later_disable_error_code_names_only_its_own_codes(self) -> None:
        for code, other in (("misc", "attr-defined"), ("attr-defined", "misc")):
            new = mypy(
                f"ignore-errors=False, strict-equality, disable-error-code={code}"
            )
            self.assert_passes(mypy(f"disable-error-code={code}"), new)
            self.assert_denied(MYPY, mypy(f"disable-error-code={other}"), new)

    def test_later_ignore_errors_covers_all_codes(self) -> None:
        for off, on in (("False", "True"), ("false", "true")):
            new = mypy(f"ignore-errors={off}, warn-unused-ignores, ignore-errors={on}")
            self.assert_denied(MYPY, "", new)
            self.assert_denied(MYPY, mypy("disable-error-code=misc"), new)
            self.assert_passes(mypy("ignore-errors"), new)

    def test_appending_a_suppressing_option_to_a_harmless_comment_is_denied(
        self,
    ) -> None:
        old = "ignore-errors=False, warn-unused-ignores"
        self.assert_denied(MYPY, mypy(old), mypy(old + ", disable-error-code=misc"))

    def test_each_added_comment_is_counted(self) -> None:
        line = in_code(
            mypy("ignore-errors=False, strict-equality, disable-error-code=misc")
        )
        got = block_suppression_markers.added_markers("", line + line)
        self.assertEqual(got, [(MYPY, 2)])

    def test_options_that_only_contain_a_marker_word_stay_allowed(self) -> None:
        for options in (
            "ignore-errors=False, warn-unused-ignores",
            "ignore-errors=false, strict-equality, warn-unused-ignores",
        ):
            self.assert_passes("", mypy(options))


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

    def test_empty_text_has_no_markers(self) -> None:
        self.assertEqual(block_suppression_markers.find_markers(""), [])
        self.assertEqual(block_suppression_markers.added_markers("", ""), [])

    def test_write_compares_adjacent_codes_with_the_file_on_disk(self) -> None:
        new = in_code(marker(" noqa: E501F401"))
        rows = [(" noqa: E501, F401", ALLOWED), (" noqa: E501", (2, [(NOQA, 1)]))]
        for on_disk, expected in rows:
            with self.subTest(on_disk=on_disk), tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / "module.py"
                path.write_text(in_code(marker(on_disk)), encoding="utf-8")
                tool_input = {"file_path": str(path), "content": new}
                got = verdict({"tool_name": "Write", "tool_input": tool_input})
                self.assertEqual(got, expected)


if __name__ == "__main__":
    unittest.main()
