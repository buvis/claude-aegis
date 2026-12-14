"""PreToolUse Bash hook: deny when a dedicated tool would be cleaner.

Hard deny (exit 2) when any segment of a Bash command invokes one of
`grep|find|cat|head|tail` - either as a standalone command or inside a
pipe/chain/subshell. `cat|head|tail` have a dedicated Read tool (`offset`/
`limit`). The native Grep/Glob tools are unavailable in this build (an upstream
native-build bug), so `grep`/`find` route to `rg` for a targeted search or the
`Explore` agent for broad fan-out, not to Grep/Glob.

Exception: `head`/`tail` right after a `|` with no file operand (only count
flags, e.g. `cmd | tail -20`) reads the pipe, not a file, so it is allowed.

`rg` is allowed (faster than grep, respects .gitignore).
`jq` is allowed; the right replacement for `cat file | jq '...'` is
`jq '...' file`, not Read.

Policy: see this plugin's rules/tools.md.
"""

# Keeps the `X | None` annotations below out of the runtime: the stock macOS
# `python3` is 3.9, where they raise TypeError at import. The tested floor
# stays 3.10 (see `_common.py`); a hook must only not crash on 3.9.
from __future__ import annotations

import json
import os
import re
import sys
from typing import NoReturn

from _common import allow, read_input
from lib.hook_flags import emit, is_disabled
from shell_parse import (
    BARE_POSITIONAL_WRAPPERS,
    OPERAND_WRAPPERS,
    WRAPPERS,
    first_binary,
    split_segments,
)

_AUTOPILOT_LOOP_ENV = "_AUTOPILOT_LOOP"
_HOOK_ID = "prefer_tools"

DENY = {
    "grep": (
        "Use `rg` for a targeted search, or the `Explore` agent for a broad "
        "fan-out across many files. The native Grep tool is unavailable in this build."
    ),
    "find": (
        "Use `rg --files` (add `-g <glob>` to filter) to locate files, or the "
        "`Explore` agent for a broad search. The native Glob tool is unavailable "
        "in this build."
    ),
    "cat": "Use the Read tool, or pass the filename straight to the next tool (e.g. `jq '...' file`).",
    "head": (
        "On a file, use the Read tool with offset/limit. On command output "
        "(`cmd | head`), run the command bare (the Bash tool already truncates "
        "long output), or redirect to a file and Read that."
    ),
    "tail": (
        "On a file, use the Read tool with offset/limit. On command output "
        "(`cmd | tail`), run the command bare (the Bash tool already truncates "
        "long output), or redirect to a file and Read that."
    ),
}

DENY_GREP_PIPE = (
    "Use `rg <pattern> <path>` to search a file, or `cmd | rg <pattern>` to "
    "search a command's output."
)

# head/tail flags that never name a file. `-f`/`-F`/`--follow` are absent on
# purpose: follow mode stays denied even after a pipe.
_HEAD_TAIL_FLAG_RE = re.compile(
    r"^(-[nc](\+?\d+)?|--lines(=\+?\d+)?|--bytes(=\+?\d+)?|-\d+|-[qvz]+|--quiet|--silent|--verbose|--zero-terminated)$"
)
# Flags whose count may come as the next token (`-n 20`).
_SEPARATE_COUNT_FLAGS = {"-n", "-c", "--lines", "--bytes"}
# A count token, bare or quoted, with an optional leading `+` (`20`, `"20"`,
# `+2`): `+N` trims from the start instead of the end, but is still just a count.
_COUNT_RE = re.compile(r"^(['\"]?)\+?\d+\1$")

# Tokenize on whitespace, but keep a quoted span (which may contain spaces,
# e.g. `FOO="a b"` or `-u "a b"`) fused into its surrounding token.
TOKEN_RE = re.compile(r"(?:[^\s'\"]+|'[^']*'|\"[^\"]*\")+")

# An output redirect (`>`, `2>`, `1>&2`, `2>/dev/null`, ...): targets the
# command's own stdout/stderr, never a file operand it reads. A `<` glued into
# the token is an input redirect (`2>/dev/null<FILE`), so it does not match.
_REDIRECT_RE = re.compile(r"^\d*>{1,2}[^<]*$")


def _peel(segment: str) -> tuple[int, list[str], list[str]]:
    """Tokenize a segment and return (index of the command word, tokens, wrappers).

    Peels env-var assignments and wrappers (all three shared kinds). A quoted
    span (`FOO="a b"`, `-u "a b"`) stays one token, even when it contains
    spaces. `wrappers` lists the plain `WRAPPERS` peeled, in order (e.g.
    `["sudo", "xargs"]` for `sudo xargs tail -5`).
    """
    tokens = TOKEN_RE.findall(segment.strip())
    wrappers: list[str] = []
    i = 0
    while i < len(tokens):
        word = tokens[i]
        if re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", word):
            i += 1
        elif word in WRAPPERS:
            wrappers.append(word)
            i += 1
            while i < len(tokens) and tokens[i].startswith("-"):
                i += 1
                if i < len(tokens) and tokens[i][:1] in ("'", '"'):
                    i += 1
        elif word in OPERAND_WRAPPERS:
            value_flags = OPERAND_WRAPPERS[word]
            i += 1
            while i < len(tokens) and tokens[i].startswith("-"):
                flag = tokens[i]
                i += 1
                if flag in value_flags and i < len(tokens):
                    i += 1
        elif word in BARE_POSITIONAL_WRAPPERS:
            i += 1
            while i < len(tokens) and tokens[i].startswith("-"):
                i += 1
            if i < len(tokens):
                i += 1
        else:
            break
    return i, tokens, wrappers


def _tokens_after_first(segment: str) -> list[str]:
    """Return the raw tokens after the command word.

    A trailing `)` closes an enclosing `$(...)` and is not part of the segment.
    """
    i, tokens, _ = _peel(segment.rstrip().rstrip(")"))
    return tokens[i + 1 :]


def _wrapped_by_xargs(segment: str) -> bool:
    """True when `xargs` is among the wrappers peeled to reach the command word.

    `xargs` turns piped-in names into file operands, so a head/tail it feeds
    is never reading the pipe directly - the stream-consumer exception must
    not apply (e.g. `ls | xargs tail -5`, `ls | sudo xargs tail -5`).
    """
    _, _, wrappers = _peel(segment)
    return "xargs" in wrappers


def _is_stream_consumer(rest: list[str]) -> bool:
    """True when head/tail gets only count flags, so it reads stdin, not a file."""
    i = 0
    while i < len(rest):
        tok = rest[i]
        if tok == "--":
            # End of flags: anything after it is a file operand.
            return i == len(rest) - 1
        if _REDIRECT_RE.match(tok):
            # The rest targets head/tail's own stdout/stderr, not a file to
            # read, e.g. `tail -5 2>/dev/null` or `tail -5 > out.txt`. Skip
            # just this token (and, for the bare `>`/`>>` form, the separate
            # target token after it) and keep scanning what follows.
            i += 1
            if re.match(r"^\d*>{1,2}$", tok) and i < len(rest):
                if "<" in rest[i]:
                    # `> out<FILE`: the target carries an input redirect.
                    return False
                i += 1
            continue
        if not _HEAD_TAIL_FLAG_RE.match(tok):
            return False
        if (
            tok in _SEPARATE_COUNT_FLAGS
            and i + 1 < len(rest)
            and _COUNT_RE.match(rest[i + 1])
        ):
            i += 1
        i += 1
    return True


def _loop_advisory(first: str) -> str:
    target = DENY[first]
    return f"Loop mode: allowed bash `{first}` (would be blocked interactively). {target}"


def allow_with_advisory(advisory: str) -> NoReturn:
    print(
        json.dumps(
            {
                "hookSpecificOutput": {
                    "hookEventName": "PreToolUse",
                    "permissionDecision": "allow",
                    "additionalContext": advisory,
                }
            }
        )
    )
    sys.exit(0)


def main() -> None:
    if is_disabled(_HOOK_ID):
        allow()
    data = read_input()
    cmd = ((data.get("tool_input") or {}).get("command") or "").strip()
    ctx = {"tool": "Bash", "target": cmd}
    if not cmd:
        emit("allow", "", hook_id=_HOOK_ID, ctx=ctx)
    loop_mode = _AUTOPILOT_LOOP_ENV in os.environ
    segments = split_segments(cmd)
    for i, (separator, segment) in enumerate(segments):
        first = first_binary(segment)
        target = DENY.get(first)
        if target:
            next_sep = segments[i + 1][0] if i + 1 < len(segments) else ""
            # A pipe-fed head/tail with no file operand has no tool replacement.
            # A following `$(`/backtick segment may supply an operand: deny.
            if (
                separator == "|"
                and first in ("head", "tail")
                and not _wrapped_by_xargs(segment)
                and next_sep not in ("$(", "`")
                and _is_stream_consumer(_tokens_after_first(segment))
            ):
                continue
            if loop_mode:
                allow_with_advisory(_loop_advisory(first))
            if first == "grep" and separator == "|":
                target = DENY_GREP_PIPE
            reason = (
                f"{target}\n"
                f"Blocked bash `{first}`. "
                f"This applies inside pipes, chains, and subshells too "
                f"(e.g. `{first} ... | other`). Policy: aegis/rules/tools.md."
            )
            emit("block", reason, hook_id=_HOOK_ID, ctx=ctx)
    emit("allow", "", hook_id=_HOOK_ID, ctx=ctx)


if __name__ == "__main__":
    main()
