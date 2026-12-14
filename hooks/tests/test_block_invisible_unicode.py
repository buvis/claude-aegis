"""Tests for the detection helpers in hooks/block_invisible_unicode.py.

Invisible code points are built with ``chr()`` so this source file never
contains a literal invisible character.
"""

import importlib
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

biu = importlib.import_module("block_invisible_unicode")

EXPECTED_RANGES = [
    (0xE0000, 0xE007F),
    (0x202A, 0x202E),
    (0x2066, 0x2069),
    (0x200B, 0x200B),
    (0x200C, 0x200C),
    (0x2060, 0x2060),
    (0xFEFF, 0xFEFF),
    (0x180E, 0x180E),
    (0x115F, 0x115F),
    (0x1160, 0x1160),
    (0x3164, 0x3164),
    (0x2061, 0x2064),
]

ZWJ = chr(0x200D)
VS16 = chr(0xFE0F)
FAMILY = "\U0001F468" + ZWJ + "\U0001F469" + ZWJ + "\U0001F467"
HEART_VS16 = chr(0x2764) + VS16


def sample_points(start: int, end: int) -> list[int]:
    return sorted({start, (start + end) // 2, end})


class TestConstants(unittest.TestCase):
    def test_blocked_ranges_hold_exactly_the_twelve_entries(self) -> None:
        self.assertEqual(len(biu.BLOCKED_RANGES), 12)
        self.assertEqual(sorted(biu.BLOCKED_RANGES), sorted(EXPECTED_RANGES))

    def test_bom_codepoint_is_feff(self) -> None:
        self.assertEqual(biu.BOM_CODEPOINT, 0xFEFF)

    def test_max_reported_violations_is_ten(self) -> None:
        self.assertEqual(biu.MAX_REPORTED_VIOLATIONS, 10)

    def test_violation_has_codepoint_then_offset_fields(self) -> None:
        self.assertEqual(biu.Violation._fields, ("codepoint", "offset"))
        v = biu.Violation(0x200B, 3)
        self.assertEqual(v.codepoint, 0x200B)
        self.assertEqual(v.offset, 3)


class TestIsBlocked(unittest.TestCase):
    def test_blocks_start_middle_and_end_of_every_range(self) -> None:
        for start, end in EXPECTED_RANGES:
            for cp in sample_points(start, end):
                with self.subTest(cp=hex(cp)):
                    self.assertTrue(biu._is_blocked(cp))

    def test_allows_code_points_just_outside_every_range(self) -> None:
        for start, end in EXPECTED_RANGES:
            for cp in (start - 1, end + 1):
                if any(s <= cp <= e for s, e in EXPECTED_RANGES):
                    continue  # adjacent ranges (0x115F/0x1160, 0x2060/0x2061)
                with self.subTest(cp=hex(cp)):
                    self.assertFalse(biu._is_blocked(cp))

    def test_allows_zwj_and_variation_selectors(self) -> None:
        for cp in (0x200D, 0xFE00, 0xFE0F, 0xE0100, 0xE01EF):
            with self.subTest(cp=hex(cp)):
                self.assertFalse(biu._is_blocked(cp))

    def test_allows_plain_ascii_and_letters(self) -> None:
        for cp in (ord("a"), ord("Z"), ord(" "), ord("\n"), 0x00E9):
            with self.subTest(cp=hex(cp)):
                self.assertFalse(biu._is_blocked(cp))


class TestFindViolationsBlocksEveryRange(unittest.TestCase):
    def test_reports_each_blocked_range_bound_and_middle(self) -> None:
        for start, end in EXPECTED_RANGES:
            for cp in sample_points(start, end):
                with self.subTest(cp=hex(cp)):
                    got = biu.find_violations("ab" + chr(cp) + "cd", bom_exempt=False)
                    self.assertEqual(got, [biu.Violation(cp, 2)])

    def test_reports_each_range_even_when_bom_exempt(self) -> None:
        for start, _end in EXPECTED_RANGES:
            if start == biu.BOM_CODEPOINT:
                continue
            with self.subTest(cp=hex(start)):
                got = biu.find_violations(chr(start) + "x", bom_exempt=True)
                self.assertEqual(got, [biu.Violation(start, 0)])

    def test_allows_neighbours_outside_each_range(self) -> None:
        for cp in (0x2029, 0x202F, 0x2065, 0x206A, 0x200A, 0xFEFE, 0xFF00,
                   0x180D, 0x115E, 0x1161, 0x3163, 0x3165, 0xDFFFF, 0xE0080):
            with self.subTest(cp=hex(cp)):
                self.assertEqual(biu.find_violations("a" + chr(cp), False), [])


class TestFindViolationsAllows(unittest.TestCase):
    def test_allows_empty_string(self) -> None:
        self.assertEqual(biu.find_violations("", bom_exempt=False), [])
        self.assertEqual(biu.find_violations("", bom_exempt=True), [])

    def test_allows_plain_ascii(self) -> None:
        self.assertEqual(biu.find_violations("def f():\n    return 1\n", False), [])

    def test_allows_zwj_family_emoji(self) -> None:
        self.assertEqual(biu.find_violations(FAMILY, bom_exempt=False), [])

    def test_allows_vs16_emoji(self) -> None:
        self.assertEqual(biu.find_violations(HEART_VS16, bom_exempt=False), [])

    def test_allows_emoji_variation_selector_supplement(self) -> None:
        text = "x" + chr(0xE0100) + chr(0xE01EF) + chr(0xFE00)
        self.assertEqual(biu.find_violations(text, bom_exempt=False), [])

    def test_allows_bom_at_offset_zero_when_exempt(self) -> None:
        text = chr(0xFEFF) + "hello"
        self.assertEqual(biu.find_violations(text, bom_exempt=True), [])


class TestFindViolationsBom(unittest.TestCase):
    def test_reports_bom_at_offset_zero_when_not_exempt(self) -> None:
        text = chr(0xFEFF) + "hello"
        self.assertEqual(
            biu.find_violations(text, bom_exempt=False), [biu.Violation(0xFEFF, 0)]
        )

    def test_reports_bom_mid_string_even_when_exempt(self) -> None:
        text = "ab" + chr(0xFEFF) + "cd"
        self.assertEqual(
            biu.find_violations(text, bom_exempt=True), [biu.Violation(0xFEFF, 2)]
        )

    def test_reports_bom_mid_string_when_not_exempt(self) -> None:
        text = "ab" + chr(0xFEFF) + "cd"
        self.assertEqual(
            biu.find_violations(text, bom_exempt=False), [biu.Violation(0xFEFF, 2)]
        )

    def test_exempts_only_the_leading_bom_not_a_second_one(self) -> None:
        text = chr(0xFEFF) + chr(0xFEFF) + "x"
        self.assertEqual(
            biu.find_violations(text, bom_exempt=True), [biu.Violation(0xFEFF, 1)]
        )

    def test_exemption_does_not_cover_other_code_points_at_offset_zero(self) -> None:
        text = chr(0x200B) + "x"
        self.assertEqual(
            biu.find_violations(text, bom_exempt=True), [biu.Violation(0x200B, 0)]
        )


class TestFindViolationsOrderAndOffsets(unittest.TestCase):
    def test_returns_multiple_violations_left_to_right(self) -> None:
        text = "a" + chr(0x200B) + "b" + chr(0x202E) + chr(0xE0041) + "c"
        self.assertEqual(
            biu.find_violations(text, bom_exempt=False),
            [
                biu.Violation(0x200B, 1),
                biu.Violation(0x202E, 3),
                biu.Violation(0xE0041, 4),
            ],
        )

    def test_reports_each_repeat_of_the_same_code_point(self) -> None:
        text = chr(0x2060) * 3
        self.assertEqual(
            biu.find_violations(text, bom_exempt=False),
            [biu.Violation(0x2060, i) for i in range(3)],
        )

    def test_offset_counts_characters_not_utf8_bytes(self) -> None:
        text = "é\U0001F600" + chr(0x3164)
        self.assertEqual(
            biu.find_violations(text, bom_exempt=False), [biu.Violation(0x3164, 2)]
        )

    def test_flags_blocked_point_next_to_allowed_emoji_joiner(self) -> None:
        text = FAMILY + chr(0x200C)
        self.assertEqual(
            biu.find_violations(text, bom_exempt=False),
            [biu.Violation(0x200C, len(FAMILY))],
        )

    def test_returns_fresh_list_per_call(self) -> None:
        a = biu.find_violations("x" + chr(0x200B), False)
        b = biu.find_violations("y", False)
        self.assertEqual(a, [biu.Violation(0x200B, 1)])
        self.assertEqual(b, [])


class TestLineNumber(unittest.TestCase):
    def test_offset_zero_is_line_one(self) -> None:
        self.assertEqual(biu._line_number("abc", 0), 1)

    def test_empty_text_offset_zero_is_line_one(self) -> None:
        self.assertEqual(biu._line_number("", 0), 1)

    def test_counts_newlines_before_offset(self) -> None:
        text = "a\nb\nc"
        self.assertEqual(biu._line_number(text, 2), 2)
        self.assertEqual(biu._line_number(text, 4), 3)

    def test_newline_itself_belongs_to_the_line_it_ends(self) -> None:
        text = "a\nb"
        self.assertEqual(biu._line_number(text, 1), 1)
        self.assertEqual(biu._line_number(text, 2), 2)

    def test_blank_lines_are_counted(self) -> None:
        self.assertEqual(biu._line_number("\n\n\nx", 3), 4)

    def test_ignores_newlines_after_offset(self) -> None:
        self.assertEqual(biu._line_number("ab\ncd\nef", 1), 1)


if __name__ == "__main__":
    unittest.main()
