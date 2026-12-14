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

import unicodedata
from typing import NamedTuple

from _common import allow, block, read_input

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
]

BOM_CODEPOINT = 0xFEFF

MAX_REPORTED_VIOLATIONS = 10


class Violation(NamedTuple):
    codepoint: int
    offset: int


def _is_blocked(codepoint: int) -> bool:
    return any(start <= codepoint <= end for start, end in BLOCKED_RANGES)


def _line_number(text: str, offset: int) -> int:
    return 1 + text.count("\n", 0, offset)


def find_violations(text: str, bom_exempt: bool) -> list[Violation]:
    violations: list[Violation] = []
    for offset, ch in enumerate(text):
        cp = ord(ch)
        if not _is_blocked(cp):
            continue
        if bom_exempt and cp == BOM_CODEPOINT and offset == 0:
            continue
        violations.append(Violation(cp, offset))
    return violations


def _format_report(text: str, violations: list[Violation]) -> str:
    lines = ["BLOCKED: content contains invisible/format Unicode code points.", ""]
    shown = violations[:MAX_REPORTED_VIOLATIONS]
    for v in shown:
        name = unicodedata.name(chr(v.codepoint), "<unnamed>")
        line_no = _line_number(text, v.offset)
        lines.append(f"  U+{v.codepoint:04X} {name} at line {line_no}")
    remaining = len(violations) - len(shown)
    if remaining > 0:
        lines.append(f"  ... and {remaining} more")
    lines += ["", "Remove the invisible characters and retry."]
    return "\n".join(lines)


def _scan_field(text: object, bom_exempt: bool) -> list[Violation]:
    if not isinstance(text, str):
        return []
    return find_violations(text, bom_exempt)


def main() -> None:
    payload = read_input()
    tool = payload.get("tool_name", "")
    inp = payload.get("tool_input", {})
    if not isinstance(inp, dict):
        allow()

    all_violations: list[tuple[list[Violation], str]] = []  # (violations, source_text)

    if tool == "Write":
        content = inp.get("content", "")
        vs = _scan_field(content, bom_exempt=True)
        if vs:
            all_violations.append((vs, content if isinstance(content, str) else ""))
    elif tool == "Edit":
        new_string = inp.get("new_string", "")
        vs = _scan_field(new_string, bom_exempt=False)
        if vs:
            all_violations.append((vs, new_string if isinstance(new_string, str) else ""))
    elif tool == "MultiEdit":
        edits = inp.get("edits", [])
        if isinstance(edits, list):
            for edit in edits:
                if not isinstance(edit, dict):
                    continue
                new_string = edit.get("new_string", "")
                vs = _scan_field(new_string, bom_exempt=False)
                if vs:
                    all_violations.append((vs, new_string if isinstance(new_string, str) else ""))
    else:
        allow()

    if not all_violations:
        allow()

    # Report against the first offending field only (matches the existing
    # block_suppression_markers.py convention of a single consolidated
    # report; MultiEdit with violations in multiple edits reports the first
    # and still blocks the whole call).
    violations, text = all_violations[0]
    block(_format_report(text, violations))


if __name__ == "__main__":
    main()
