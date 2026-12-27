"""PreToolUse Bash hook: deny when a dedicated tool would be cleaner.

Hard deny (exit 2) when any segment of a Bash command invokes one of
`grep|find|cat|head|tail` - either as a standalone command or inside a
pipe/chain/subshell. `cat|head|tail` have a dedicated Read tool (`offset`/
`limit`). The native Grep/Glob tools are unavailable in this build (an upstream
native-build bug), so `grep`/`find` route to `rg` for a targeted search or the
`Explore` agent for broad fan-out, not to Grep/Glob.

Exception: `head`/`tail` right after a `|` with no file operand (only count
flags, e.g. `cmd | tail -20`) reads the pipe, not a file, so it is allowed.

A reader in a substitution inside double quotes is allowed too: it passes text
to another command (`gh pr create --body "$(...)"`), and no tool does that.

`rg` is allowed (faster than grep, respects .gitignore).
`jq` is allowed; the right replacement for `cat file | jq '...'` is
`jq '...' file`, not Read.

Policy: see this plugin's rules/tools.md.
"""

# Keeps the `X | None` annotations below out of the runtime: the stock macOS
# `python3` is 3.9, where they raise TypeError at import. The tested floor
# stays 3.10 (see `_common.py`); a hook must only not crash on 3.9.
from __future__ import annotations

import re
import sys
from collections.abc import Sequence
from os.path import basename

from _common import allow, capture_main, read_input
from lib.hook_flags import emit, is_disabled
from shell_parse import peel_words, scan_commands
from shell_records import Redirect

_HOOK_ID = "prefer_tools"

CAT_WRITE_ADVICE = "Use the Write tool to create the file."
CAT_APPEND_ADVICE = "To append, use Edit and keep the present content."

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


def _is_stream_consumer(rest: Sequence[str]) -> bool:
    """True when head/tail gets only count flags, so it reads stdin, not a file."""
    i = 0
    while i < len(rest):
        tok = rest[i]
        if tok == "--":
            # End of flags: anything after it is a file operand.
            return i == len(rest) - 1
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


def _cat_advice(redirects: Sequence[Redirect]) -> str:
    """The first line(s) of a `cat` denial: Write if it writes a file, else Read."""
    writing = set()
    for r in redirects:
        to_file = not r.target.startswith("/dev/")
        if (
            r.operator in ("<<", "<<-")
            or (r.operator in (">", ">>", ">|", "&>", "&>>") and to_file)
            # `>&2`, `>&1-` and `>&-` move or close a descriptor, not a file.
            or (r.operator == ">&" and not re.fullmatch(r"\d+-?|-", r.target) and to_file)
        ):
            writing.add(r.operator)
    if not writing:
        return DENY["cat"]
    if writing & {">>", "&>>"}:
        return f"{CAT_WRITE_ADVICE}\n{CAT_APPEND_ADVICE}"
    return CAT_WRITE_ADVICE


def main() -> None:
    if is_disabled(_HOOK_ID):
        allow()
    data = read_input()
    cmd = ((data.get("tool_input") or {}).get("command") or "").strip()
    ctx = {"tool": "Bash", "target": cmd}
    if not cmd:
        emit("allow", "", hook_id=_HOOK_ID, ctx=ctx)
    commands = scan_commands(cmd)
    for i, command in enumerate(commands):
        index, wrappers = peel_words(command.words)
        if index == len(command.words) or command.in_quotes:
            continue
        first = basename(command.words[index])
        target = DENY.get(first)
        if target:
            # The coarse reading cuts a substitution operand (`tail $(..)`) off
            # into the next command.
            operand_cut_off = (
                command.coarse
                and i + 1 < len(commands)
                and commands[i + 1].operator in ("$(", "`")
            )
            # A pipe-fed head/tail with no file operand has no tool replacement.
            # `xargs` turns the piped names into file operands, and an input
            # redirect replaces the pipe: deny both.
            if (
                not operand_cut_off
                and first in ("head", "tail")
                and command.operator == "|"
                and "xargs" not in wrappers
                and not any("<" in r.operator for r in command.redirects)
                and _is_stream_consumer(command.words[index + 1 :])
            ):
                continue
            if first == "grep" and command.operator == "|":
                target = DENY_GREP_PIPE
            if first == "cat":
                target = _cat_advice(command.redirects)
            reason = (
                f"{target}\n"
                f"Blocked bash `{first}`. "
                f"This applies inside pipes, chains, and subshells too "
                f"(e.g. `{first} ... | other`). Policy: aegis/rules/tools.md."
            )
            emit("block", reason, hook_id=_HOOK_ID, ctx=ctx)
    emit("allow", "", hook_id=_HOOK_ID, ctx=ctx)


def run(payload: dict) -> tuple[int, str, str]:
    return capture_main(main, payload)


if __name__ == "__main__":
    _code, _out, _err = run(read_input())
    if _out:
        sys.stdout.write(_out)
    if _err:
        sys.stderr.write(_err)
    sys.exit(_code)
