#!/usr/bin/env python3
"""PreToolUse hook: block Edit/Write/MultiEdit that newly adds lint or
type-checker suppression markers. Policy is to fix the root cause.

Policy: aegis/rules/coding-style.md (Warnings section).
Exit 0 = allow, Exit 2 = block."""

import re
import sys

from _common import WORKING_DOC_EXTENSIONS, allow, capture_main, read_input
from lib.hook_flags import emit, is_disabled

_HOOK_ID = "block_suppression_markers"

# This mypy setting switches a suppression off, so it is not a marker.
_MYPY_OFF = r"ignore-errors[ \t]*=[ \t]*[Ff]alse"

# Letter case is ignored only for noqa: the other tools accept one case only.
SUPPRESSION_PATTERNS = [
    (r"#!?\[allow(?=\s*\()", "Rust #[allow(...)] / #![allow(...)]"),
    (r"#!?\[expect(?=\s*\()", "Rust #[expect(...)] / #![expect(...)]"),
    (r"#\s*type:\s*ignore", "Python # type: ignore"),
    (r"#\s*pyright:\s*ignore", "Python # pyright: ignore"),
    (
        rf"#\s*mypy:\s*(?:{_MYPY_OFF}[ \t]*,[ \t]*)*(?!{_MYPY_OFF})"
        r"(?:ignore-errors|disable-error-code|ignore|disable)",
        "Python # mypy: ignore / disable",
    ),
    (r"#\s*(?i:noqa)", "Python # noqa"),
    (r"#\s*(?i:(?:ruff|flake8):\s*noqa)", "Python # ruff/flake8: noqa (file-level)"),
    (r"#\s*ruff:\s*(?:file-ignore|ignore|disable)(?=\[)", "Python # ruff: ignore / disable"),
    (r"#\s*pylint:\s*disable(?:-next|-line)?", "Python # pylint: disable"),
    (r"#\s*nosec", "Python # nosec (bandit)"),
    (r"//\s*eslint-disable(?:-next-line|-line)?", "JS/TS // eslint-disable"),
    (r"/\*\s*eslint-disable(?:-next-line|-line)?", "JS/TS /* eslint-disable */"),
    (r"//\s*biome-ignore(?!-end)(?:-all|-start)?", "JS/TS // biome-ignore"),
    (r"/\*\s*biome-ignore(?!-end)(?:-all|-start)?", "JS/TS /* biome-ignore */"),
    (r"(?://|/\*+)\s*@ts-ignore|^[ \t]*(?:\*[ \t]*)?@ts-ignore", "TS // @ts-ignore"),
    (r"//\s*@ts-nocheck", "TS // @ts-nocheck"),
    (
        r"(?://|/\*+)\s*@ts-expect-error|^[ \t]*(?:\*[ \t]*)?@ts-expect-error",
        "TS // @ts-expect-error",
    ),
    (r"@SuppressWarnings", "Java @SuppressWarnings"),
    (r"@(?:file:)?Suppress\b", "Kotlin @Suppress"),
    (r"//\s*nolint", "Go //nolint"),
    (r"(?://|/\*)\s*NOLINT(?!END)(?:NEXTLINE|BEGIN)?", "C/C++ // NOLINT"),
]


def count_markers(text: str) -> dict[str, int]:
    if not text:
        return {}
    out = {}
    for pattern, label in SUPPRESSION_PATTERNS:
        n = len(re.findall(pattern, text, re.MULTILINE))
        if n:
            out[label] = n
    return out


def diff_added(old_text: str, new_text: str) -> list[tuple[str, int]]:
    old = count_markers(old_text)
    new = count_markers(new_text)
    added = []
    for label, n in new.items():
        delta = n - old.get(label, 0)
        if delta > 0:
            added.append((label, delta))
    return added


def main() -> None:
    if is_disabled(_HOOK_ID):
        allow()
    payload = read_input()
    tool = payload.get("tool_name", "")
    inp = payload.get("tool_input", {})
    target = inp.get("file_path", "") if isinstance(inp, dict) else ""
    ctx = {"tool": tool, "target": target}

    if isinstance(target, str) and target and target.lower().endswith(WORKING_DOC_EXTENSIONS):
        emit("allow", "", hook_id=_HOOK_ID, ctx=ctx)

    additions: list[tuple[str, int, str]] = []

    if tool == "Edit":
        for label, n in diff_added(inp.get("old_string", ""), inp.get("new_string", "")):
            additions.append((label, n, "Edit"))
    elif tool == "MultiEdit":
        for i, edit in enumerate(inp.get("edits", [])):
            for label, n in diff_added(edit.get("old_string", ""), edit.get("new_string", "")):
                additions.append((label, n, f"MultiEdit edit #{i + 1}"))
    elif tool == "Write":
        new_text = inp.get("content", "")
        path = inp.get("file_path", "")
        old_text = ""
        # A file that is not UTF-8 or not readable must not stop the check.
        # With no old text, each marker in the new text counts as added.
        try:
            with open(path, encoding="utf-8", errors="replace") as f:
                old_text = f.read()
        except (OSError, ValueError):
            pass
        for label, n in diff_added(old_text, new_text):
            additions.append((label, n, "Write"))
    else:
        emit("allow", "", hook_id=_HOOK_ID, ctx=ctx)

    if not additions:
        emit("allow", "", hook_id=_HOOK_ID, ctx=ctx)

    lines = ["BLOCKED: change adds lint/type-checker suppression markers.", ""]
    lines += [f"  + {label} (x{n}, in {where})" for label, n, where in additions]
    lines += [
        "",
        "Policy: fix the root cause, don't silence warnings.",
        "See aegis/rules/coding-style.md (Warnings section).",
    ]
    emit("block", "\n".join(lines), hook_id=_HOOK_ID, ctx=ctx)


def run(payload: dict) -> tuple[int, str, str]:
    return capture_main(main, payload)


if __name__ == "__main__":
    _code, _out, _err = run(read_input())
    if _out:
        sys.stdout.write(_out)
    if _err:
        sys.stderr.write(_err)
    sys.exit(_code)
