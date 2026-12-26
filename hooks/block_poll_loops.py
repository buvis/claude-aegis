"""PreToolUse hook (Bash + Monitor): block hand-rolled task-completion poll loops.

Waiting for a background task by polling it in a shell loop is the wrong
technique:

- It is fragile: a slow stream that pauses looks "stable", so the loop
  declares completion early and a truncated result gets read.
- The shell control flow cannot be statically analyzed, so it forces a
  permission prompt that stalls an unattended autopilot run.

The `TaskOutput` tool already does this correctly: it blocks until the
task completes or the deadline and returns status.

What counts as the antipattern (all must hold):

- a `while`/`until` loop, and
- a `sleep`, and
- EITHER a process-liveness loop (`kill -0` / `pgrep` / `ps -p` - the loop
  waits for a process to die), OR a file poll (`wc`/`stat`/`du`, a `*.output` /
  `tasks/` path) that carries a completion exit (a `break`, an `until` loop, or
  a conditional `while` header such as `while [ ! -s out ]`).

For command names and loop keywords only those that bash runs count, not
quoted text or arguments of `echo`.

The completion-exit requirement is what keeps the scope tight: a `while true;
do du -sh /var; sleep 60; done` style metric/monitor loop never breaks on the
polled value, so it is a legitimate Monitor pattern, not a task wait, and is
left alone. Process-liveness loops are inherently completion waits, so they
need no separate exit signal.

Policy: aegis/rules/tools.md.
"""

import re
import sys
from collections.abc import Iterator, Sequence

from _common import allow, block, capture_main, read_input
from shell_parse import Command, invocations, read_commands

LOOP_WORDS = ("while", "until")
TASK_OUTPUT_RE = re.compile(r"\.output\b|/tasks/")
# A completion exit signals the loop waits for a condition rather than running
# forever: an explicit `break`, an `until` loop, or a `while` whose header is a
# real (changing) condition such as `while [ ! -s out ]`. An always-true header
# (`while true`, `while :`, `while [ 1 ]`, `while (( 1 ))`, `while [ true ]`,
# `while sleep N`) is an infinite metric/monitor loop, not a task wait, and is
# excluded via the negative lookahead below.
INFINITE_HEADER = r"true\b|:|\[\s*1\s*\]|\[\s*true\s*\]|\[\[\s*1\s*\]\]|\(\(\s*1\s*\)\)|sleep\b"
EXIT_RE = re.compile(rf"\bbreak\b|\buntil\b|\bwhile\s+(?!{INFINITE_HEADER})")

MSG = """\
Use the TaskOutput tool instead: TaskOutput(task_id, block=true, timeout=600000), then Read the task's output file.
BLOCKED: hand-rolled task-completion poll loop detected.

Polling a background task in a shell loop (`while`/`until` + `sleep`, with a
`wc`/`stat` size check or `*.output` / `tasks/` path plus a completion `break`,
or a `kill -0` / `pgrep` process-liveness check) is fragile - a slow stream
looks "stable" and you read a truncated result - and its shell control flow
forces a permission prompt that stalls unattended runs.

TaskOutput blocks until the task completes or the deadline (600000 ms = 10 min,
the max per call) and returns status.
Policy: aegis/rules/tools.md."""


def _loop_headers(command: Command) -> Iterator[str]:
    """Each `while` or `until` of `command`, with the words after it."""
    words = command.words
    for keyword in LOOP_WORDS:
        if keyword in command.keywords:
            yield " ".join((keyword, *words))
    # Here the reader can leave a loop keyword among the words. The header of
    # the first one holds the later ones too.
    if command.coarse or words[:1] in (("time",), ("function",)):
        for i, word in enumerate(words):
            if word in LOOP_WORDS and not command.quoted[i]:
                yield " ".join(words[i:])
                break


def _checks_process(commands: Sequence[Command]) -> bool:
    return any(
        call.name == "pgrep"
        or (call.name == "kill" and "-0" in call.args)
        or (call.name == "ps" and any(a.startswith(("-p", "--pid")) for a in call.args))
        for call in invocations(commands, "pgrep", "kill", "ps")
    )


def _checks_file(commands: Sequence[Command]) -> bool:
    return any(
        call.name != "wc" or any(arg.startswith("-") for arg in call.args)
        for call in invocations(commands, "wc", "stat", "du")
    ) or any(
        TASK_OUTPUT_RE.search(text)
        for command in commands
        for text in (*command.words, *(r.target for r in command.redirects))
    )


def main() -> None:
    data = read_input()
    cmd = (data.get("tool_input") or {}).get("command") or ""
    if not cmd:
        allow()
    commands = read_commands(cmd).commands
    headers = [header for command in commands for header in _loop_headers(command)]
    if not (headers and invocations(commands, "sleep")):
        allow()
    can_end = invocations(commands, "break") or any(map(EXIT_RE.search, headers))
    if _checks_process(commands) or (can_end and _checks_file(commands)):
        block(MSG)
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
