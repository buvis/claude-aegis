"""Tests for the detection helpers in hooks/block_invisible_unicode.py.

Invisible code points are built with ``chr()`` so this source file never
contains a literal invisible character.
"""

import importlib
import json
import subprocess
import sys
import unittest
from pathlib import Path

from test_scan_growth import SHRINK, assert_linear, cpu_seconds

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
    (0x00AD, 0x00AD),
    (0x034F, 0x034F),
    (0x061C, 0x061C),
    (0x17B4, 0x17B5),
    (0x200E, 0x200F),
    (0x2065, 0x2065),
    (0x206A, 0x206F),
    (0xFFA0, 0xFFA0),
    (0xFFF9, 0xFFFB),
    (0x1D173, 0x1D17A),
]

ZWJ = chr(0x200D)
VS16 = chr(0xFE0F)
FAMILY = "\U0001F468" + ZWJ + "\U0001F469" + ZWJ + "\U0001F467"
HEART_VS16 = chr(0x2764) + VS16


EXPECTED_POINTS = {cp for start, end in EXPECTED_RANGES for cp in range(start, end + 1)}

CYRILLIC = "\u041f\u0440\u0438\u0432\u0435\u0442, \u043c\u0438\u0440"
ARABIC = "\u0645\u0631\u062d\u0628\u0627 \u0628\u0627\u0644\u0639\u0627\u0644\u0645"
CJK = "\u4f60\u597d\u4e16\u754c \u3053\u3093\u306b\u3061\u306f \uc548\ub155"


class TestConstants(unittest.TestCase):
    def test_blocked_ranges_hold_exactly_the_expected_entries(self) -> None:
        self.assertEqual(list(biu.BLOCKED_RANGES), EXPECTED_RANGES)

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
    def test_blocks_every_code_point_of_every_range(self) -> None:
        for cp in sorted(EXPECTED_POINTS):
            with self.subTest(cp=hex(cp)):
                self.assertIsNotNone(biu.BLOCKED_RE.match(chr(cp)))

    def test_blocks_no_code_point_outside_the_ranges(self) -> None:
        match = biu.BLOCKED_RE.match
        blocked = {cp for cp in range(0x110000) if match(chr(cp))}
        self.assertEqual(blocked, EXPECTED_POINTS)

    def test_allows_code_points_just_outside_every_range(self) -> None:
        for start, end in EXPECTED_RANGES:
            for cp in (start - 1, end + 1):
                if any(s <= cp <= e for s, e in EXPECTED_RANGES):
                    continue  # adjacent ranges (0x115F/0x1160, 0x2060/0x2061)
                with self.subTest(cp=hex(cp)):
                    self.assertIsNone(biu.BLOCKED_RE.match(chr(cp)))

    def test_allows_zwj_and_variation_selectors(self) -> None:
        for cp in (0x200D, 0xFE00, 0xFE0F, 0xE0100, 0xE01EF):
            with self.subTest(cp=hex(cp)):
                self.assertIsNone(biu.BLOCKED_RE.match(chr(cp)))

    def test_allows_plain_ascii_and_letters(self) -> None:
        for cp in (ord("a"), ord("Z"), ord(" "), ord("\n"), 0x00E9):
            with self.subTest(cp=hex(cp)):
                self.assertIsNone(biu.BLOCKED_RE.match(chr(cp)))


class TestFindViolationsBlocksEveryRange(unittest.TestCase):
    def test_reports_every_blocked_code_point_alone_and_inside_text(self) -> None:
        for cp in sorted(EXPECTED_POINTS):
            with self.subTest(cp=hex(cp)):
                self.assertEqual(
                    biu.find_violations(chr(cp), False), [biu.Violation(cp, 0)]
                )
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
        for cp in (0x2029, 0x202F, 0x2070, 0x200A, 0xFEFE, 0xFF00,
                   0x180D, 0x115E, 0x1161, 0x3163, 0x3165, 0xDFFFF, 0xE0080):
            with self.subTest(cp=hex(cp)):
                self.assertEqual(biu.find_violations("a" + chr(cp), False), [])


class TestFindViolationsAllows(unittest.TestCase):
    def test_allows_empty_string(self) -> None:
        self.assertEqual(biu.find_violations("", bom_exempt=False), [])
        self.assertEqual(biu.find_violations("", bom_exempt=True), [])

    def test_allows_plain_ascii(self) -> None:
        self.assertEqual(biu.find_violations("def f():\n    return 1\n", False), [])

    def test_allows_cyrillic_arabic_and_cjk_text(self) -> None:
        for name, text in (("cyrillic", CYRILLIC), ("arabic", ARABIC), ("cjk", CJK)):
            with self.subTest(script=name):
                self.assertEqual(biu.find_violations(text, bom_exempt=False), [])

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

    def test_reports_bom_mid_string_whether_exempt_or_not(self) -> None:
        for exempt in (True, False):
            with self.subTest(bom_exempt=exempt):
                got = biu.find_violations("ab" + chr(0xFEFF) + "cd", bom_exempt=exempt)
                self.assertEqual(got, [biu.Violation(0xFEFF, 2)])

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

    def test_exempt_leading_bom_does_not_hide_later_violations(self) -> None:
        text = BOM + "ab" + ZWSP
        self.assertEqual(
            biu.find_violations(text, bom_exempt=True), [biu.Violation(0x200B, 3)]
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


TEN_MB = 10 * 1024 * 1024
SIZES = (TEN_MB // SHRINK, TEN_MB)
ASCII_LINE = "The quick brown fox jumps over the lazy dog.\n"
NON_ASCII_LINE = "caf\u00e9 " + CYRILLIC + " " + ARABIC + " " + CJK + "\n"


def fill(line: str, size: int) -> str:
    """Return exactly ``size`` characters of repeated ``line``."""
    return (line * (size // len(line) + 1))[:size]


class TestFindViolationsScanTime(unittest.TestCase):
    def assert_linear_scan(self, texts: list[str], blocked: list[int]) -> None:
        def cost(text: str) -> float:
            self.assertIn(len(text), SIZES)
            found: list = []
            seconds = cpu_seconds(lambda: found.extend(biu.find_violations(text, False)))
            offsets = (0, len(text) // 2, len(text) - 1)
            self.assertEqual(found, list(map(biu.Violation, blocked, offsets)))
            return seconds / len(text)

        assert_linear(self, cost, texts[0], texts[1])

    def test_cost_of_ten_megabytes_of_clean_text_is_linear(self) -> None:
        for name, line in (("ascii", ASCII_LINE), ("non-ascii", NON_ASCII_LINE)):
            with self.subTest(text=name):
                self.assert_linear_scan([fill(line, n) for n in SIZES], [])

    def test_cost_to_find_start_middle_and_end_of_ten_megabytes_is_linear(self) -> None:
        for name, line in (("ascii", ASCII_LINE), ("non-ascii", NON_ASCII_LINE)):
            with self.subTest(text=name):
                texts = [
                    ZWSP + fill(line, n // 2 - 1) + chr(0x202E) + fill(line, n // 2 - 2) + TAG_A
                    for n in SIZES
                ]
                self.assert_linear_scan(texts, [0x200B, 0x202E, 0xE0041])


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

    def test_counts_lines_far_beyond_ten(self) -> None:
        self.assertEqual(biu._line_number("\n" * 250 + "x", 250), 251)


HOOK = Path(__file__).resolve().parents[1] / "block_invisible_unicode.py"
HEADER = "BLOCKED: content contains invisible/format Unicode code points."
STEP = "Remove the invisible characters and retry."
POLICY = "Policy: aegis/rules/coding-style.md (Invisible Unicode section)."
TAG_A = chr(0xE0041)
ZWSP = chr(0x200B)
BOM = chr(0xFEFF)


def run_hook(payload: dict | str | None) -> subprocess.CompletedProcess[str]:
    if payload is None:
        stdin = ""
    elif isinstance(payload, str):
        stdin = payload
    else:
        stdin = json.dumps(payload)
    return subprocess.run(
        [sys.executable, str(HOOK)],
        input=stdin,
        capture_output=True,
        text=True,
        timeout=5,
    )


def write(content: str) -> dict:
    return {"tool_name": "Write", "tool_input": {"file_path": "/tmp/x.txt", "content": content}}


def edit(new: str) -> dict:
    return {
        "tool_name": "Edit",
        "tool_input": {"file_path": "/tmp/x.txt", "old_string": "a", "new_string": new},
    }


def multi_edit(*new_strings: str) -> dict:
    return {
        "tool_name": "MultiEdit",
        "tool_input": {
            "file_path": "/tmp/x.txt",
            "edits": [{"old_string": "a", "new_string": n} for n in new_strings],
        },
    }


def with_path(payload: dict, path: str) -> dict:
    """Return a copy of ``payload`` that targets ``path``."""
    return {**payload, "tool_input": {**payload["tool_input"], "file_path": path}}


class TestMainEveryFileType(unittest.TestCase):
    def test_blocks_every_tool_whatever_the_file_name(self) -> None:
        payloads = (write("x" + TAG_A), edit("x" + TAG_A), multi_edit("clean", "x" + TAG_A))
        for path in ("/x/a.py", "/x/README.md", "/x/Makefile"):
            for payload in payloads:
                with self.subTest(path=path, tool=payload["tool_name"]):
                    r = run_hook(with_path(payload, path))
                    self.assertEqual(r.returncode, 2, r.stderr)
                    self.assertIn("U+E0041", r.stderr)


class TestFormatReport(unittest.TestCase):
    def test_builds_exact_message_for_one_violation(self) -> None:
        text = "a\nb" + ZWSP
        got = biu._format_report(text, [biu.Violation(0x200B, 3)])
        self.assertEqual(
            got,
            "\n".join([STEP, HEADER, "", "  U+200B ZERO WIDTH SPACE at line 2", "", POLICY]),
        )

    def test_lists_every_violation_in_order_with_own_line_number(self) -> None:
        text = ZWSP + "\n" + chr(0x2060) + "\n\n" + chr(0x3164)
        vs = biu.find_violations(text, bom_exempt=False)
        got = biu._format_report(text, vs)
        self.assertEqual(
            got,
            "\n".join(
                [
                    STEP,
                    HEADER,
                    "",
                    "  U+200B ZERO WIDTH SPACE at line 1",
                    "  U+2060 WORD JOINER at line 2",
                    "  U+3164 HANGUL FILLER at line 4",
                    "",
                    POLICY,
                ]
            ),
        )

    def test_prints_five_digit_code_point_without_padding_zero(self) -> None:
        got = biu._format_report("x" + TAG_A, [biu.Violation(0xE0041, 1)])
        self.assertIn("  U+E0041 TAG LATIN CAPITAL LETTER A at line 1", got.split("\n"))
        self.assertNotIn("U+0E0041", got)

    def test_pads_short_code_point_to_four_uppercase_hex_digits(self) -> None:
        got = biu._format_report(chr(0x180E), [biu.Violation(0x180E, 0)])
        self.assertIn("  U+180E MONGOLIAN VOWEL SEPARATOR at line 1", got.split("\n"))

    def test_names_unassigned_code_point_as_unnamed(self) -> None:
        got = biu._format_report(chr(0xE0000), [biu.Violation(0xE0000, 0)])
        self.assertIn("  U+E0000 <unnamed> at line 1", got.split("\n"))

    def test_violation_line_starts_with_exactly_two_spaces(self) -> None:
        got = biu._format_report(ZWSP, [biu.Violation(0x200B, 0)])
        line = got.split("\n")[3]
        self.assertTrue(line.startswith("  U+"))


class TestScanField(unittest.TestCase):
    def test_returns_empty_for_non_string_inputs(self) -> None:
        for value in (None, 5, 1.5, True, ["a"], {"a": ZWSP}, b"x"):
            with self.subTest(value=repr(value)):
                self.assertEqual(biu._scan_field(value, bom_exempt=False), [])

    def test_reports_violations_in_string_input(self) -> None:
        self.assertEqual(
            biu._scan_field("ab" + ZWSP, bom_exempt=False), [biu.Violation(0x200B, 2)]
        )

    def test_returns_empty_for_clean_and_empty_strings(self) -> None:
        self.assertEqual(biu._scan_field("hello", bom_exempt=False), [])
        self.assertEqual(biu._scan_field("", bom_exempt=True), [])

    def test_passes_bom_exempt_flag_through(self) -> None:
        text = BOM + "x"
        self.assertEqual(biu._scan_field(text, bom_exempt=True), [])
        self.assertEqual(
            biu._scan_field(text, bom_exempt=False), [biu.Violation(0xFEFF, 0)]
        )


class TestMainWrite(unittest.TestCase):
    def test_blocks_tag_char_and_reports_code_point_and_line(self) -> None:
        r = run_hook(write("line one\nline " + TAG_A + "two\n"))
        self.assertEqual(r.returncode, 2)
        self.assertIn("U+E0041", r.stderr)
        self.assertIn("TAG LATIN CAPITAL LETTER A", r.stderr)
        self.assertIn("at line 2", r.stderr)

    def test_reports_other_code_point_and_line_for_zero_width_space(self) -> None:
        r = run_hook(write("a\nb\nc" + ZWSP))
        self.assertEqual(r.returncode, 2)
        self.assertIn("  U+200B ZERO WIDTH SPACE at line 3", r.stderr)
        self.assertNotIn("U+E0041", r.stderr)

    def test_stderr_carries_the_full_report(self) -> None:
        r = run_hook(write(ZWSP))
        self.assertEqual(
            r.stderr.rstrip("\n"),
            "\n".join([STEP, HEADER, "", "  U+200B ZERO WIDTH SPACE at line 1", "", POLICY]),
        )

    def test_allows_leading_bom_in_new_file_content(self) -> None:
        self.assertEqual(run_hook(write(BOM + "hello\n")).returncode, 0)

    def test_blocks_tag_char_after_an_allowed_leading_bom(self) -> None:
        r = run_hook(write(BOM + "x" + TAG_A))
        self.assertEqual(r.returncode, 2)
        self.assertIn("U+E0041", r.stderr)

    def test_reports_line_number_far_beyond_ten(self) -> None:
        r = run_hook(write("\n" * 250 + ZWSP))
        self.assertEqual(r.returncode, 2)
        self.assertIn("at line 251", r.stderr)

    def test_blocks_bom_in_the_middle_of_content(self) -> None:
        r = run_hook(write("ab" + BOM + "cd"))
        self.assertEqual(r.returncode, 2)
        self.assertIn("U+FEFF", r.stderr)

    def test_allows_clean_content(self) -> None:
        r = run_hook(write("def f():\n    return 1\n"))
        self.assertEqual(r.returncode, 0)
        self.assertEqual(r.stderr, "")

    def test_allows_emoji_with_joiner_and_variation_selector(self) -> None:
        self.assertEqual(run_hook(write(FAMILY + HEART_VS16)).returncode, 0)

    def test_scans_content_not_other_fields(self) -> None:
        payload = write("clean")
        payload["tool_input"]["file_path"] = "/tmp/" + ZWSP + "x.txt"
        self.assertEqual(run_hook(payload).returncode, 0)


class TestMainEdit(unittest.TestCase):
    def test_blocks_invisible_char_in_new_string(self) -> None:
        r = run_hook(edit("x" + TAG_A))
        self.assertEqual(r.returncode, 2)
        self.assertIn("U+E0041", r.stderr)
        self.assertIn("at line 1", r.stderr)

    def test_line_number_is_relative_to_new_string(self) -> None:
        r = run_hook(edit("one\ntwo\nthree" + ZWSP))
        self.assertEqual(r.returncode, 2)
        self.assertIn("U+200B ZERO WIDTH SPACE at line 3", r.stderr)

    def test_blocks_leading_bom_because_edit_is_not_bom_exempt(self) -> None:
        r = run_hook(edit(BOM + "x"))
        self.assertEqual(r.returncode, 2)
        self.assertIn("U+FEFF", r.stderr)

    def test_allows_clean_new_string(self) -> None:
        r = run_hook(edit("x = 2"))
        self.assertEqual(r.returncode, 0)

    def test_ignores_invisible_char_in_old_string(self) -> None:
        payload = edit("x = 2")
        payload["tool_input"]["old_string"] = "x" + ZWSP
        self.assertEqual(run_hook(payload).returncode, 0)


class TestMainMultiEdit(unittest.TestCase):
    def test_blocks_when_only_last_edit_is_dirty(self) -> None:
        r = run_hook(multi_edit("clean", "also clean", "bad" + TAG_A))
        self.assertEqual(r.returncode, 2)
        self.assertIn("U+E0041", r.stderr)

    def test_blocks_when_only_the_twenty_first_edit_is_dirty(self) -> None:
        r = run_hook(multi_edit(*["clean"] * 20, "bad" + TAG_A))
        self.assertEqual(r.returncode, 2)
        self.assertIn("U+E0041", r.stderr)

    def test_blocks_when_only_first_edit_is_dirty(self) -> None:
        r = run_hook(multi_edit(ZWSP + "bad", "clean"))
        self.assertEqual(r.returncode, 2)
        self.assertIn("U+200B", r.stderr)

    def test_allows_when_every_edit_is_clean(self) -> None:
        r = run_hook(multi_edit("one", "two", "three"))
        self.assertEqual(r.returncode, 0)

    def test_blocks_leading_bom_in_any_edit(self) -> None:
        r = run_hook(multi_edit("clean", BOM + "x"))
        self.assertEqual(r.returncode, 2)

    def test_reports_only_the_first_offending_field(self) -> None:
        r = run_hook(multi_edit("clean", "a\nb" + ZWSP, "c" + TAG_A))
        self.assertEqual(r.returncode, 2)
        self.assertIn("U+200B ZERO WIDTH SPACE at line 2", r.stderr)
        self.assertNotIn("U+E0041", r.stderr)

    def test_line_numbers_restart_in_each_edit_field(self) -> None:
        r = run_hook(multi_edit("a\nb\nc\nd", "x" + ZWSP))
        self.assertEqual(r.returncode, 2)
        self.assertIn("U+200B ZERO WIDTH SPACE at line 1", r.stderr)

    def test_allows_empty_edits_list(self) -> None:
        payload = {"tool_name": "MultiEdit", "tool_input": {"file_path": "/x", "edits": []}}
        self.assertEqual(run_hook(payload).returncode, 0)


class TestMainOtherTools(unittest.TestCase):
    def test_allows_unrelated_tool_even_with_invisible_content(self) -> None:
        payload = {
            "tool_name": "Read",
            "tool_input": {"content": ZWSP, "new_string": ZWSP, "file_path": "/x"},
        }
        r = run_hook(payload)
        self.assertEqual(r.returncode, 0)
        self.assertEqual(r.stderr, "")

    def test_allows_bash_tool_with_invisible_command(self) -> None:
        payload = {"tool_name": "Bash", "tool_input": {"command": "echo " + TAG_A}}
        self.assertEqual(run_hook(payload).returncode, 0)

    def test_write_ignores_new_string_field(self) -> None:
        payload = {
            "tool_name": "Write",
            "tool_input": {"file_path": "/x", "content": "ok", "new_string": ZWSP},
        }
        self.assertEqual(run_hook(payload).returncode, 0)

    def test_edit_ignores_content_field(self) -> None:
        payload = {
            "tool_name": "Edit",
            "tool_input": {"file_path": "/x", "new_string": "ok", "content": ZWSP},
        }
        self.assertEqual(run_hook(payload).returncode, 0)


def assert_fails_open(test: unittest.TestCase, payload: dict | str | None) -> None:
    r = run_hook(payload)
    test.assertEqual(r.returncode, 0, r.stderr)
    test.assertNotIn("Traceback (most recent call last)", r.stderr)


class TestFailOpenToolInput(unittest.TestCase):
    def test_string_tool_input_allows(self) -> None:
        assert_fails_open(self, {"tool_name": "Write", "tool_input": "oops"})

    def test_list_tool_input_allows(self) -> None:
        assert_fails_open(self, {"tool_name": "Write", "tool_input": [ZWSP]})

    def test_int_tool_input_allows(self) -> None:
        assert_fails_open(self, {"tool_name": "Edit", "tool_input": 7})

    def test_null_tool_input_allows(self) -> None:
        assert_fails_open(self, {"tool_name": "Edit", "tool_input": None})

    def test_missing_tool_input_allows(self) -> None:
        assert_fails_open(self, {"tool_name": "Write"})

    def test_missing_tool_name_allows_even_with_invisible_content(self) -> None:
        assert_fails_open(self, {"tool_input": {"file_path": "/x", "content": ZWSP}})

    def test_int_tool_name_allows(self) -> None:
        assert_fails_open(self, {"tool_name": 3, "tool_input": {"content": ZWSP}})

    def test_list_tool_name_allows(self) -> None:
        assert_fails_open(self, {"tool_name": ["Write"], "tool_input": {"content": ZWSP}})


class TestFailOpenMultiEditEdits(unittest.TestCase):
    def test_edits_dict_allows(self) -> None:
        payload = {"tool_name": "MultiEdit", "tool_input": {"edits": {"new_string": ZWSP}}}
        assert_fails_open(self, payload)

    def test_edits_string_allows(self) -> None:
        assert_fails_open(self, {"tool_name": "MultiEdit", "tool_input": {"edits": "oops"}})

    def test_edits_int_allows(self) -> None:
        assert_fails_open(self, {"tool_name": "MultiEdit", "tool_input": {"edits": 4}})

    def test_edits_null_allows(self) -> None:
        assert_fails_open(self, {"tool_name": "MultiEdit", "tool_input": {"edits": None}})

    def test_non_dict_entry_is_skipped_and_dict_entry_still_blocks(self) -> None:
        edits = ["oops", 7, {"old_string": "a", "new_string": "b" + ZWSP}]
        payload = {"tool_name": "MultiEdit", "tool_input": {"edits": edits}}
        r = run_hook(payload)
        self.assertEqual(r.returncode, 2, r.stderr)
        self.assertNotIn("Traceback (most recent call last)", r.stderr)
        self.assertIn("U+200B", r.stderr)

    def test_int_new_string_inside_edit_entry_allows(self) -> None:
        edits = [{"old_string": "a", "new_string": 5}]
        assert_fails_open(self, {"tool_name": "MultiEdit", "tool_input": {"edits": edits}})

    def test_null_new_string_inside_edit_entry_allows(self) -> None:
        edits = [{"old_string": "a", "new_string": None}]
        assert_fails_open(self, {"tool_name": "MultiEdit", "tool_input": {"edits": edits}})


class TestFailOpenFieldValues(unittest.TestCase):
    def test_non_string_content_and_new_string_allow(self) -> None:
        for tool, field in (("Write", "content"), ("Edit", "new_string")):
            for value in (5, [ZWSP], {"a": ZWSP}, None):
                with self.subTest(tool=tool, value=ascii(value)):
                    payload = {"tool_name": tool, "tool_input": {field: value}}
                    assert_fails_open(self, payload)


class TestFailOpenEnvelope(unittest.TestCase):
    def test_empty_stdin_allows_without_traceback(self) -> None:
        assert_fails_open(self, None)

    def test_invalid_or_non_object_json_allows_without_traceback(self) -> None:
        for stdin in ("{not json", "[1, 2]", '"Write"', "42"):
            with self.subTest(stdin=stdin):
                assert_fails_open(self, stdin)


def tag_text(count: int) -> str:
    """Return ``count`` distinct blocked code points, one per line."""
    return "".join(chr(0xE0001 + i) + "\n" for i in range(count))


def violation_lines(report: str) -> list[str]:
    return [line for line in report.split("\n") if line.startswith("  U+")]


class TestReportCapFormatter(unittest.TestCase):
    def test_fifty_violations_show_ten_lines_and_forty_more_tail(self) -> None:
        text = tag_text(50)
        report = biu._format_report(text, biu.find_violations(text, bom_exempt=False))
        lines = report.split("\n")
        self.assertEqual(len(violation_lines(report)), 10)
        self.assertIn("  ... and 40 more", lines)
        self.assertEqual(lines.count("  ... and 40 more"), 1)

    def test_capped_report_shows_first_ten_violations_in_order(self) -> None:
        text = tag_text(50)
        report = biu._format_report(text, biu.find_violations(text, bom_exempt=False))
        shown = violation_lines(report)
        for i in range(10):
            with self.subTest(index=i):
                self.assertTrue(shown[i].startswith(f"  U+{0xE0001 + i:04X} "))
                self.assertTrue(shown[i].endswith(f" at line {i + 1}"))
        self.assertNotIn(f"U+{0xE000B:04X}", report)

    def test_exactly_ten_violations_have_no_tail(self) -> None:
        text = tag_text(10)
        report = biu._format_report(text, biu.find_violations(text, bom_exempt=False))
        self.assertEqual(len(violation_lines(report)), 10)
        self.assertNotIn("... and", report)

    def test_eleven_violations_show_singular_tail_wording_as_one_more(self) -> None:
        text = tag_text(11)
        report = biu._format_report(text, biu.find_violations(text, bom_exempt=False))
        self.assertEqual(len(violation_lines(report)), 10)
        self.assertIn("  ... and 1 more", report.split("\n"))

    def test_capped_report_starts_with_step_once_and_ends_with_policy(self) -> None:
        text = tag_text(50)
        report = biu._format_report(text, biu.find_violations(text, bom_exempt=False))
        lines = report.split("\n")
        self.assertEqual((lines[0], lines[1], lines[-1]), (STEP, HEADER, POLICY))
        self.assertEqual(lines.count(STEP), 1)


class TestReportCapHook(unittest.TestCase):
    def test_hook_blocks_fifty_violations_with_capped_report(self) -> None:
        r = run_hook(write(tag_text(50)))
        self.assertEqual(r.returncode, 2, r.stderr)
        self.assertNotIn("Traceback (most recent call last)", r.stderr)
        lines = r.stderr.rstrip("\n").split("\n")
        self.assertEqual(len(violation_lines(r.stderr)), 10)
        self.assertIn("  ... and 40 more", lines)
        self.assertEqual((lines[0], lines[1], lines[-1]), (STEP, HEADER, POLICY))
        self.assertEqual(lines.count(STEP), 1)

    def test_hook_shows_first_ten_violations_by_line_number(self) -> None:
        r = run_hook(write(tag_text(50)))
        shown = violation_lines(r.stderr)
        self.assertTrue(shown[0].startswith("  U+E0001 "))
        self.assertTrue(shown[0].endswith(" at line 1"))
        self.assertTrue(shown[9].startswith("  U+E000A "))
        self.assertTrue(shown[9].endswith(" at line 10"))
        self.assertNotIn(f"U+{0xE000B:04X}", r.stderr)

    def test_hook_exactly_ten_violations_has_no_tail(self) -> None:
        r = run_hook(write(tag_text(10)))
        self.assertEqual(r.returncode, 2, r.stderr)
        self.assertEqual(len(violation_lines(r.stderr)), 10)
        self.assertNotIn("... and", r.stderr)


def subprocess_result(payload: dict) -> tuple[int, str, str]:
    r = run_hook(payload)
    return r.returncode, r.stdout, r.stderr


ALLOW_PAYLOADS = [
    write("def f():\n    return 1\n"),
    edit("x = 2"),
    write("joined" + chr(0x200D) + "emoji\n"),
]
BLOCK_PAYLOADS = [
    write("a\nb" + ZWSP),
    edit("x" + TAG_A),
    multi_edit("clean", "bad" + TAG_A),
]
EDGE_PAYLOADS = [
    {},
    {"tool_name": "Write"},
    {"tool_name": "Write", "tool_input": "oops"},
    {"tool_name": "MultiEdit", "tool_input": {"edits": "oops"}},
]


class TestRunParity(unittest.TestCase):
    """run(payload) must match the subprocess path byte for byte."""

    def assert_parity(self, payloads: list[dict]) -> set[int]:
        codes = set()
        for payload in payloads:
            with self.subTest(payload=payload):
                expected = subprocess_result(payload)
                actual = biu.run(payload)
                self.assertEqual(actual, expected)
                codes.add(expected[0])
        return codes

    def test_run_matches_subprocess_for_allowed_payloads(self) -> None:
        codes = self.assert_parity(ALLOW_PAYLOADS)
        self.assertEqual(codes, {0})

    def test_run_matches_subprocess_for_blocked_payloads(self) -> None:
        codes = self.assert_parity(BLOCK_PAYLOADS)
        self.assertEqual(codes, {2})

    def test_run_matches_subprocess_for_malformed_and_empty_payloads(self) -> None:
        codes = self.assert_parity(EDGE_PAYLOADS)
        self.assertEqual(codes, {0})

    def test_run_denies_zero_width_space_with_report_on_stderr(self) -> None:
        code, out, err = biu.run(write("a\nb" + ZWSP))
        self.assertEqual(code, 2)
        self.assertEqual(out, "")
        self.assertIn("  U+200B ZERO WIDTH SPACE at line 2", err)

    def test_run_allows_zwj_joiner_with_empty_stdout_and_stderr(self) -> None:
        code, out, err = biu.run(write("joined" + chr(0x200D) + "emoji\n"))
        self.assertEqual(code, 0)
        self.assertEqual(out, "")
        self.assertEqual(err, "")

    def test_run_allows_missing_tool_input_without_traceback(self) -> None:
        code, _out, err = biu.run({"tool_name": "Write"})
        self.assertEqual(code, 0)
        self.assertNotIn("Traceback (most recent call last)", err)


if __name__ == "__main__":
    unittest.main()
