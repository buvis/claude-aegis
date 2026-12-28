#!/usr/bin/env python3
"""PreToolUse hook: block Edit/Write/MultiEdit that newly adds lint or
type-checker suppression markers. Policy is to fix the root cause.

Policy: aegis/rules/coding-style.md (Warnings section).
Exit 0 = allow, Exit 2 = block."""

from __future__ import annotations

import posixpath
import re
import sys
from collections import Counter

from _common import (
    THROWAWAY_DIR_SEGMENTS,
    WORKING_DOC_EXTENSIONS,
    allow,
    capture_main,
    read_input,
)
from lib.hook_flags import emit, is_disabled

_HOOK_ID = "block_suppression_markers"

# This mypy setting switches a suppression off, so it is not a marker.
_MYPY_OFF = r"ignore-errors[ \t]*=[ \t]*[Ff]alse"

# (pattern, label, style). The style tells how the codes behind the marker are read.
# Letter case is ignored only for noqa: the other tools accept one case only.
SUPPRESSION_PATTERNS = [
    (r"#!?\[allow(?=\s*\()", "Rust #[allow(...)] / #![allow(...)]", "rust"),
    (r"#!?\[expect(?=\s*\()", "Rust #[expect(...)] / #![expect(...)]", "rust"),
    (r"#\s*type:\s*ignore", "Python # type: ignore", "square"),
    (r"#\s*pyright:\s*ignore", "Python # pyright: ignore", "square"),
    (
        # The first option decides. Options can hold quoted commas, so a marker
        # behind another option is not looked for. This is accepted by design.
        rf"#\s*mypy:\s*(?!{_MYPY_OFF})(?:ignore|disable)",
        "Python # mypy: ignore / disable",
        "assign",
    ),
    (r"#\s*(?i:noqa)", "Python # noqa", "noqa"),
    (r"#\s*(?i:(?:ruff|flake8):\s*noqa)", "Python # ruff/flake8: noqa (file-level)", "noqa"),
    (
        r"#\s*ruff:\s*(?:file-ignore|ignore|disable)(?=[ \t]*\[)",
        "Python # ruff: ignore / disable",
        "square",
    ),
    (r"#\s*pylint:\s*disable(?:-next|-line)?", "Python # pylint: disable", "assign"),
    (r"#\s*nosec", "Python # nosec (bandit)", "nosec"),
    (r"//\s*eslint-disable(?:-next-line|-line)?", "JS/TS // eslint-disable", "eslint"),
    (
        r"/\*\s*eslint-disable(?:-next-line|-line)?",
        "JS/TS /* eslint-disable */",
        "eslint-block",
    ),
    (r"//\s*biome-ignore(?!-end)(?:-all|-start)?", "JS/TS // biome-ignore", "biome"),
    (r"/\*\s*biome-ignore(?!-end)(?:-all|-start)?", "JS/TS /* biome-ignore */", "biome"),
    (r"(?://|/\*+)\s*@ts-ignore|^[ \t]*(?:\*[ \t]*)?@ts-ignore", "TS // @ts-ignore", "none"),
    (r"//\s*@ts-nocheck", "TS // @ts-nocheck", "none"),
    (
        r"(?://|/\*+)\s*@ts-expect-error|^[ \t]*(?:\*[ \t]*)?@ts-expect-error",
        "TS // @ts-expect-error",
        "none",
    ),
    (r"@SuppressWarnings", "Java @SuppressWarnings", "paren"),
    (r"@(?:file:)?Suppress\b", "Kotlin @Suppress", "paren"),
    (r"//\s*nolint", "Go //nolint", "assign"),
    (r"(?://|/\*)\s*NOLINT(?!END)(?:NEXTLINE|BEGIN)?", "C/C++ // NOLINT", "nolint"),
]

# The codes of a marker are read from this many characters behind it, no more.
LIST_LIMIT = 2000

# Besides "all", these items make a marker cover all codes.
_BLANKET_WORDS = {"rust": {"warnings"}, "nolint": {"*"}}

# Bracket styles: the gap that may stand before the opener, and the opener.
_OPENERS = {
    "square": (r"[ \t]*", "["),
    "rust": (r"\s*", "("),
    "paren": (r"\s*", "("),
    "nolint": ("", "("),
}

# The list grammar: for each state, the tokens that may follow, in the order to
# try them, and the state that each one leads to.
_STEPS = {
    "start": {"prefix": "value", "{": "open", "item": "item", "close": ""},
    "value": {"{": "open", "item": "item", "close": ""},
    "item": {",": "comma", "close": ""},
    "comma": {"reason": "reason", "item": "item", "close": ""},
    "open": {"item": "inner", "}": "shut"},
    "inner": {",": "open", "}": "shut"},
    "shut": {",": "tail", "close": ""},
    "tail": {"reason": "reason"},
    "reason": {",": "last", "close": ""},
    "last": {"close": ""},
}

_CODE_CHAR = r"[A-Za-z0-9_.:*/+-]"


def _list_tokens(style: str) -> dict[str, re.Pattern[str]]:
    r"""The tokens of a bracket list. A token that the window cuts off matches up to \Z."""
    blank = r"[ \t]" if style == "square" else r"\s"
    space = rf"{blank}+"
    bare = rf"{_CODE_CHAR}+"
    if style in ("rust", "paren"):  # in code, a comment is not part of a name
        bare = rf"(?:(?!/[/*]){_CODE_CHAR})+"
    if style == "rust":
        space += r"|//[^\n]*|/\Z"
        # The comment must take its newline: a match that stops earlier could
        # read a quoted text inside the comment as the reason.
        blank = r"(?:\s|//[^\n]*(?:\n|\Z)|/\Z)"
    tokens = {
        "space": space,
        "reason": rf'reason{blank}*={blank}*(?:"[^"\\]*(?:"|\Z)|\Z)',
        "item": rf"\"{_CODE_CHAR}+\"|'{_CODE_CHAR}+'|[\"']{_CODE_CHAR}*\Z|{bare}",
        "{": r"\{",
        "}": r"\}",
        ",": ",",
        "close": r"\]" if style == "square" else r"\)",
    }
    if style == "paren":
        tokens["prefix"] = r"(?:value|names)\s*="
    return {name: re.compile(pattern) for name, pattern in tokens.items()}


_TOKENS = {style: _list_tokens(style) for style in _OPENERS}


def _read_brackets(style: str, window: str) -> list[str] | str:
    """The items of a bracket list. For a list that is not read, its text up to
    the first closer, so that a change of the code behind it does not count."""
    unread = re.split(r"[\]\n]" if style == "square" else r"\)", window, maxsplit=1)[0]
    gap, opener = _OPENERS[style]
    pos = re.match(gap, window).end()
    if pos == LIST_LIMIT:
        return unread
    if style == "paren" and window.startswith(("/*", "//"), pos):
        return unread
    if not window.startswith(opener, pos):
        return []
    pos += 1
    tokens = _TOKENS[style]
    state = "start"
    items = []
    while pos < len(window):
        if space := tokens["space"].match(window, pos):
            pos = space.end()
            continue
        for name, after in _STEPS[state].items():
            if name in tokens and (token := tokens[name].match(window, pos)):
                break
        else:
            return unread
        if name == "close":
            return items
        if name == "item":
            items.append(token.group().strip("\"'"))
        pos = token.end()
        state = after
    return unread


def _read_line(style: str, window: str) -> list[str] | str:
    """The items on the line behind the marker, or its text if it is over-long."""
    end = re.search(r"\*/|--" if style == "eslint-block" else r"\n", window)
    if not end and len(window) == LIST_LIMIT:
        return window
    line = window[: end.start()] if end else window
    if style == "noqa":
        run = re.match(
            r"[ \t]*:[ \t]*([A-Za-z]+[0-9]+(?:[ \t,]*[A-Za-z]+[0-9]+)*)", line
        )
        return re.findall(r"[A-Za-z]+[0-9]+", run[1]) if run else []
    if style == "nosec":
        line = re.split(r"#|--", line)[0]
        ids = re.findall(r"(?<![A-Za-z0-9_])B[0-9]+(?![A-Za-z0-9_])", line)
        # A test name looks like a word of the reason, so all names are one code.
        names = " ".join(sorted(set(re.findall(r"[A-Za-z0-9]*_[A-Za-z0-9_]*", line))))
        return ids or ([names] if names else [])
    if style == "biome":
        return line.split(":")[0].split()
    if style == "assign":
        sign = re.match(r"(?:-error-code)?[ \t]*[:=]", line)
        if not sign:
            return []
        line = re.split(r"#|//|--", line[sign.end() :])[0]
    else:
        line = re.split(r"--|\*/", line)[0]
    items = [item.strip(" \t\r\n\"'") for item in line.split(",")]
    return [item for item in items if item and not re.fullmatch(_MYPY_OFF, item)]


def _read_codes(style: str, window: str) -> frozenset[str] | str:
    if style == "none":
        return frozenset()
    if style in _OPENERS:
        items = _read_brackets(style, window)
    else:
        items = _read_line(style, window)
    if isinstance(items, str):
        return items
    blanket = {"all"} | _BLANKET_WORDS.get(style, set())
    return frozenset() if blanket & set(items) else frozenset(items)


def find_markers(text: str) -> list[tuple[str, frozenset[str] | str]]:
    """Each marker of the text as (label, codes).

    An empty set means all codes. A str is the text of a list that is not read,
    because of its form or because it is longer than LIST_LIMIT. Such a list
    covers only a list with the same text."""
    if not text:
        return []
    return [
        (label, _read_codes(style, text[m.end() : m.end() + LIST_LIMIT]))
        for pattern, label, style in SUPPRESSION_PATTERNS
        for m in re.finditer(pattern, text, re.MULTILINE)
    ]


def _without_equals(
    markers: list[frozenset[str] | str], others: list[frozenset[str] | str]
) -> list[frozenset[str] | str]:
    """The markers that have no equal partner in others."""
    partners = Counter(others)
    left = []
    for codes in markers:
        if partners[codes] > 0:
            partners[codes] -= 1
        else:
            left.append(codes)
    return left


def _width(codes: frozenset[str]) -> float:
    return len(codes) or float("inf")


def _count_uncovered(old: list[frozenset[str] | str], new: list[frozenset[str] | str]) -> int:
    """The number of new markers of one label that no old marker covers."""
    old_left, new_left = _without_equals(old, new), _without_equals(new, old)
    covers = sorted((c for c in old_left if not isinstance(c, str)), key=_width)
    readable = sorted(
        (c for c in new_left if not isinstance(c, str)), key=_width, reverse=True
    )
    count = len(new_left) - len(readable)
    for codes in readable:
        for i, cover in enumerate(covers):
            if not cover or (codes and codes <= cover):
                del covers[i]
                break
        else:
            count += 1
    return count


def added_markers(old_text: str, new_text: str) -> list[tuple[str, int]]:
    """(label, count) of the new markers that no old marker covers, in pattern order."""
    old, new = find_markers(old_text), find_markers(new_text)
    added = []
    for label in dict.fromkeys(label for label, _ in new):
        n = _count_uncovered(
            [codes for name, codes in old if name == label],
            [codes for name, codes in new if name == label],
        )
        if n:
            added.append((label, n))
    return added


def _is_exempt_path(path: str) -> bool:
    """True for a document, and for a throwaway file after `..` is resolved."""
    place = "/" + posixpath.normpath(path.replace("\\", "/"))
    return path.lower().endswith(WORKING_DOC_EXTENSIONS) or any(
        segment in place for segment in THROWAWAY_DIR_SEGMENTS
    )


def _build_report(additions: list[tuple[str, int, str]]) -> str:
    lines = [
        "Fix the cause of the warning and remove the marker, then retry.",
        "BLOCKED: change adds lint/type-checker suppression markers.",
        "",
    ]
    lines += [f"  + {label} (x{n}, in {where})" for label, n, where in additions]
    lines += [
        "",
        "Policy: fix the root cause, don't silence warnings.",
        "See aegis/rules/coding-style.md (Warnings section).",
    ]
    return "\n".join(lines)


def main() -> None:
    if is_disabled(_HOOK_ID):
        allow()
    payload = read_input()
    tool = payload.get("tool_name", "")
    inp = payload.get("tool_input", {})
    target = inp.get("file_path", "") if isinstance(inp, dict) else ""
    ctx = {"tool": tool, "target": target}

    if isinstance(target, str) and target and _is_exempt_path(target):
        emit("allow", "", hook_id=_HOOK_ID, ctx=ctx)

    additions: list[tuple[str, int, str]] = []

    if tool == "Edit":
        for label, n in added_markers(inp.get("old_string", ""), inp.get("new_string", "")):
            additions.append((label, n, "Edit"))
    elif tool == "MultiEdit":
        for i, edit in enumerate(inp.get("edits", [])):
            for label, n in added_markers(
                edit.get("old_string", ""), edit.get("new_string", "")
            ):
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
        for label, n in added_markers(old_text, new_text):
            additions.append((label, n, "Write"))
    else:
        emit("allow", "", hook_id=_HOOK_ID, ctx=ctx)

    if not additions:
        emit("allow", "", hook_id=_HOOK_ID, ctx=ctx)

    emit("block", _build_report(additions), hook_id=_HOOK_ID, ctx=ctx)


def run(payload: dict) -> tuple[int, str, str]:
    return capture_main(main, payload)


if __name__ == "__main__":
    _code, _out, _err = run(read_input())
    if _out:
        sys.stdout.write(_out)
    if _err:
        sys.stderr.write(_err)
    sys.exit(_code)
