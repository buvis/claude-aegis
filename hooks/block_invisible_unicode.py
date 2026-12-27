#!/usr/bin/env python3
"""PreToolUse hook: block Edit/Write/MultiEdit that writes invisible or
format Unicode code points capable of smuggling instructions or content
past human review (ASCII smuggling, bidi/homograph attacks, zero-width
hidden text).

Excluded in v1: U+200D (ZWJ) and variation selectors U+FE00-U+FE0F /
U+E0100-U+E01EF. Both are legitimate inside emoji sequences and blocking
them would false-positive on ordinary docs. Revisit only if a real
smuggling case using them appears.

Exit 0 = allow, Exit 2 = block."""

import re
import sys
import unicodedata
from typing import NamedTuple

from _common import allow, block, capture_main, read_input

BLOCKED_RANGES: list[tuple[int, int]] = [
    (0xE0000, 0xE007F),  # tag characters
    (0x202A, 0x202E),    # bidi embedding/override controls
    (0x2066, 0x2069),    # bidi isolate controls
    (0x200B, 0x200B),    # zero-width space
    (0x200C, 0x200C),    # zero-width non-joiner
    (0x2060, 0x2060),    # word joiner
    (0xFEFF, 0xFEFF),    # byte order mark / zero-width no-break space
    (0x180E, 0x180E),    # Mongolian vowel separator
    (0x115F, 0x115F),    # Hangul filler
    (0x1160, 0x1160),    # Hangul middle dot filler
    (0x3164, 0x3164),    # Hangul filler
    (0x2061, 0x2064),    # invisible math operators
    (0x00AD, 0x00AD),    # soft hyphen
    (0x034F, 0x034F),    # combining grapheme joiner
    (0x061C, 0x061C),    # Arabic letter mark
    (0x17B4, 0x17B5),    # Khmer inherent vowels
    (0x200E, 0x200F),    # left-to-right / right-to-left marks
    (0x2065, 0x2065),    # unassigned, default-ignorable
    (0x206A, 0x206F),    # deprecated format controls
    (0xFFA0, 0xFFA0),    # halfwidth Hangul filler
    (0xFFF9, 0xFFFB),    # interlinear annotation controls
    (0x1D173, 0x1D17A),  # musical symbol format controls
]

BLOCKED_RE = re.compile(
    "[" + "".join(f"\\U{start:08x}-\\U{end:08x}" for start, end in BLOCKED_RANGES) + "]"
)

BOM_CODEPOINT = 0xFEFF

MAX_REPORTED_VIOLATIONS = 10


class Violation(NamedTuple):
    codepoint: int
    offset: int


def _line_number(text: str, offset: int) -> int:
    return 1 + text.count("\n", 0, offset)


def find_violations(text: str, bom_exempt: bool) -> list[Violation]:
    violations: list[Violation] = []
    for match in BLOCKED_RE.finditer(text):
        cp = ord(match.group())
        offset = match.start()
        if bom_exempt and cp == BOM_CODEPOINT and offset == 0:
            continue
        violations.append(Violation(cp, offset))
    return violations


def _format_report(text: str, violations: list[Violation]) -> str:
    lines = [
        "Remove the invisible characters and retry.",
        "BLOCKED: content contains invisible/format Unicode code points.",
        "",
    ]
    shown = violations[:MAX_REPORTED_VIOLATIONS]
    for v in shown:
        name = unicodedata.name(chr(v.codepoint), "<unnamed>")
        line_no = _line_number(text, v.offset)
        lines.append(f"  U+{v.codepoint:04X} {name} at line {line_no}")
    remaining = len(violations) - len(shown)
    if remaining > 0:
        lines.append(f"  ... and {remaining} more")
    lines += ["", "Policy: aegis/rules/coding-style.md (Invisible Unicode section)."]
    return "\n".join(lines)


def _scan_field(text: object, bom_exempt: bool) -> list[Violation]:
    if not isinstance(text, str):
        return []
    return find_violations(text, bom_exempt)


def _fields_to_scan(tool: str, inp: dict) -> list[tuple[str, bool]]:
    if tool == "Write":
        return [(inp.get("content", ""), True)]
    if tool == "Edit":
        return [(inp.get("new_string", ""), False)]
    if tool == "MultiEdit":
        edits = inp.get("edits", [])
        if not isinstance(edits, list):
            return []
        return [
            (edit.get("new_string", ""), False)
            for edit in edits
            if isinstance(edit, dict)
        ]
    return []


def main() -> None:
    payload = read_input()
    tool = payload.get("tool_name", "")
    inp = payload.get("tool_input", {})
    if not isinstance(inp, dict):
        allow()

    fields = _fields_to_scan(tool, inp)
    if not fields:
        allow()

    # Report against the first offending field only (matches the existing
    # block_suppression_markers.py convention of a single consolidated
    # report; MultiEdit with violations in multiple edits reports the first
    # and still blocks the whole call).
    for text, bom_exempt in fields:
        vs = _scan_field(text, bom_exempt)
        if vs:
            block(_format_report(text if isinstance(text, str) else "", vs))

    allow()


def run(payload: dict) -> tuple[int, str, str]:
    return capture_main(main, payload)


if __name__ == "__main__":
    _code, _out, _err = run(read_input())
    if _out:
        sys.stdout.write(_out)
    if _err:
        sys.stderr.write(_err)
    sys.exit(_code)
