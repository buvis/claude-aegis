"""Tests for the invisible code points added to block_invisible_unicode.py.

Invisible code points are built with ``chr()`` so this source file never
contains a literal invisible character.
"""

import unittest

from test_block_invisible_unicode import (
    BOM,
    EXPECTED_RANGES,
    ZWSP,
    biu,
    edit,
    multi_edit,
    run_hook,
    with_path,
    write,
)

NEW_ENDPOINTS = (
    0x00AD,
    0x034F,
    0x061C,
    0x17B4, 0x17B5,
    0x200E, 0x200F,
    0x2065,
    0x206A, 0x206F,
    0xFFA0,
    0xFFF9, 0xFFFB,
    0x1D173, 0x1D17A,
)
STILL_ALLOWED = (0x200D, 0xFE0F, 0x2070)


def payloads_with(char: str) -> tuple[dict, ...]:
    """Return one payload per tool, each with ``char`` on line 2 of its text."""
    text = "a\nb" + char + "c"
    return write(text), edit(text), multi_edit("clean", text)


class TestMoreInvisibleCharacters(unittest.TestCase):
    def test_denies_first_and_last_code_point_of_each_new_range(self) -> None:
        for cp in NEW_ENDPOINTS:
            for payload in payloads_with(chr(cp)):
                with self.subTest(cp=hex(cp), tool=payload["tool_name"]):
                    code, out, err = biu.run(payload)
                    self.assertEqual(code, 2)
                    self.assertEqual(out, "")
                    lines = [ln for ln in err.split("\n") if ln.startswith("  U+")]
                    self.assertEqual(len(lines), 1, err)
                    self.assertTrue(lines[0].startswith(f"  U+{cp:04X} "), err)
                    self.assertTrue(lines[0].endswith(" at line 2"), err)

    def test_allows_joiner_variation_selector_and_superscript_zero(self) -> None:
        for cp in STILL_ALLOWED:
            for payload in payloads_with(chr(cp)):
                with self.subTest(cp=hex(cp), tool=payload["tool_name"]):
                    self.assertEqual(biu.run(payload), (0, "", ""))

    def test_reports_every_new_code_point_in_a_text_that_holds_several(self) -> None:
        r = run_hook(write(chr(0x00AD) + "\n" + chr(0x200D) + "\n" + chr(0x200F)))
        self.assertEqual(r.returncode, 2, r.stderr)
        self.assertIn("  U+00AD SOFT HYPHEN at line 1", r.stderr.split("\n"))
        self.assertIn("  U+200F RIGHT-TO-LEFT MARK at line 3", r.stderr.split("\n"))
        self.assertNotIn("U+200D", r.stderr)


class TestHookScansTheWholeText(unittest.TestCase):
    def test_denies_every_blocked_code_point_end_to_end(self) -> None:
        for start, end in EXPECTED_RANGES:
            for cp in range(start, end + 1):
                with self.subTest(cp=hex(cp)):
                    code, _out, err = biu.run(write("a" + chr(cp)))
                    self.assertEqual(code, 2)
                    self.assertIn(f"  U+{cp:04X} ", err)

    def test_denies_invisible_char_after_a_million_clean_characters(self) -> None:
        text = "a" * 1_000_000 + ZWSP
        for payload in (write(text), edit(text), multi_edit(text)):
            with self.subTest(tool=payload["tool_name"]):
                self.assertEqual(biu.run(payload)[0], 2)


class TestHookIgnoresTheFileExtension(unittest.TestCase):
    def test_denies_every_tool_for_common_and_unknown_extensions(self) -> None:
        text = "x" + ZWSP
        for ext in ("json", "yml", "js", "sh", "toml", "qqzz"):
            for payload in (write(text), edit(text), multi_edit("clean", text)):
                with self.subTest(ext=ext, tool=payload["tool_name"]):
                    code, _out, _err = biu.run(with_path(payload, "/x/a." + ext))
                    self.assertEqual(code, 2)


class TestEditFieldsGiveNoExemption(unittest.TestCase):
    def test_denies_dirty_new_string_when_old_string_is_dirty_too(self) -> None:
        dirty = {"old_string": "a" + ZWSP, "new_string": "b" + ZWSP}
        for tool, tool_input in (("Edit", dirty), ("MultiEdit", {"edits": [dirty]})):
            with self.subTest(tool=tool):
                payload = {"tool_name": tool, "tool_input": {"file_path": "/x", **tool_input}}
                self.assertEqual(biu.run(payload)[0], 2)

    def test_denies_dirty_new_string_when_replace_all_is_true(self) -> None:
        dirty = {"old_string": "a", "new_string": "b" + ZWSP, "replace_all": True}
        for tool, tool_input in (("Edit", dirty), ("MultiEdit", {"edits": [dirty]})):
            with self.subTest(tool=tool):
                payload = {"tool_name": tool, "tool_input": {"file_path": "/x", **tool_input}}
                self.assertEqual(biu.run(payload)[0], 2)


class TestMultiEditScansEveryEdit(unittest.TestCase):
    def test_denies_dirty_edit_after_an_edit_with_non_string_new_string(self) -> None:
        for value in (5, None):
            with self.subTest(value=value):
                self.assertEqual(biu.run(multi_edit(value, "b" + ZWSP))[0], 2)

    def test_denies_leading_bom_in_the_first_edit(self) -> None:
        self.assertEqual(biu.run(multi_edit(BOM + "x", "clean"))[0], 2)

    def test_denies_dirty_edit_after_five_hundred_clean_edits(self) -> None:
        self.assertEqual(biu.run(multi_edit(*["clean"] * 500, "b" + ZWSP))[0], 2)


if __name__ == "__main__":
    unittest.main()
