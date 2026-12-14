#!/usr/bin/env python3
"""PreToolUse hook: block Edit/Write/MultiEdit payloads that contain
invisible Unicode code points (bidi controls, zero-width characters,
tag characters, BOM outside position 0).

Exit 0 = allow, Exit 2 = block."""

from collections import namedtuple
from typing import Any

from _common import allow, block, read_input

BLOCKED_RANGES = [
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

Violation = namedtuple("Violation", "codepoint offset")


def _is_blocked(codepoint: int) -> bool:
    return any(start <= codepoint <= end for start, end in BLOCKED_RANGES)


def _line_number(text: str, offset: int) -> int:
    return 1 + text.count("\n", 0, offset)


def find_violations(text: str, bom_exempt: bool) -> list[Violation]:
    violations = []
    for offset, ch in enumerate(text):
        cp = ord(ch)
        if not _is_blocked(cp):
            continue
        if bom_exempt and cp == BOM_CODEPOINT and offset == 0:
            continue
        violations.append(Violation(cp, offset))
    return violations


def main() -> None:
    payload: dict[str, Any] = read_input()
    inp = payload.get("tool_input", {})
    if not isinstance(inp, dict):
        allow()
    texts = []
    if payload.get("tool_name") == "Write":
        content = inp.get("content", "")
        if isinstance(content, str):
            texts.append((content, True))
    else:
        for key in ("new_string", "content"):
            value = inp.get(key)
            if isinstance(value, str):
                texts.append((value, False))
        for edit in inp.get("edits", []) or []:
            if isinstance(edit, dict) and isinstance(edit.get("new_string"), str):
                texts.append((edit["new_string"], False))

    violations: list[Violation] = []
    for text, bom_exempt in texts:
        violations.extend(find_violations(text, bom_exempt))
    if not violations:
        allow()

    lines = ["BLOCKED: change contains invisible Unicode code points.", ""]
    for v in violations[:MAX_REPORTED_VIOLATIONS]:
        lines.append(f"  + U+{v.codepoint:04X} at offset {v.offset}")
    if len(violations) > MAX_REPORTED_VIOLATIONS:
        lines.append(f"  ... and {len(violations) - MAX_REPORTED_VIOLATIONS} more")
    lines += ["", "Policy: remove invisible characters; fix the root cause."]
    block("\n".join(lines))


if __name__ == "__main__":
    main()
