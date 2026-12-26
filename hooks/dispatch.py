#!/usr/bin/env python3
"""Single PreToolUse dispatcher: routes one payload to every matching check.

Each routed check exposes ``run(payload) -> (exit_code, stdout, stderr)``. The
dispatcher runs them in order, merges their output and reports the strictest
decision. A check that fails, and checks that do not finish in time, block the
call.
"""

from __future__ import annotations

import importlib
import json
import os
import select
import signal
import subprocess
import sys
import time
import traceback
from typing import Any

from _common import read_input
from lib.hook_flags import BUVIS_DISABLED_HOOKS, disabled_hooks

# The host stops the hook at 5 s (hooks.json). Without `onFailure` it then runs
# the call with no verdict, so the dispatcher blocks the call before that limit.
DEADLINE_SECONDS = 4.0

ROUTES: dict[str, list[str]] = {
    "Bash": [
        "validate_commit_msg",
        "block_working_document_redirects",
        "prefer_tools",
        "block_poll_loops",
        "block_force_push",
        "gateguard_fact_force",
    ],
    "Edit|Write|MultiEdit": [
        "protect_config",
        "block_suppression_markers",
        "block_invisible_unicode",
        "gateguard_fact_force",
    ],
    "Monitor": [
        "block_working_document_redirects",
        "block_poll_loops",
        "block_force_push",
        "gateguard_fact_force",
    ],
}


def _matcher_for_tool(tool_name: str) -> str | None:
    """Return the ROUTES matcher that covers `tool_name`, or None."""
    for matcher in ROUTES:
        if tool_name in matcher.split("|"):
            return matcher
    return None


def _run_subprocess_fallback(
    module: Any, payload: dict[str, Any]
) -> tuple[int, str, str]:
    """Run a check module as a script, feeding it the payload on stdin."""
    proc = subprocess.run(
        [sys.executable, module.__file__],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
    )
    return proc.returncode, proc.stdout, proc.stderr


def _failed(name: str, detail: str) -> tuple[int, str, str]:
    """Block the call for a check that failed, unless that check is switched off.

    A guard that cannot run must not pass a call: an allow here would turn a
    broken check off with no visible sign.
    """
    log = f"dispatch: {name} failed\n{detail}"
    if name in disabled_hooks():
        return (
            0,
            "",
            f"[HookDisabled] {name} is disabled via {BUVIS_DISABLED_HOOKS}\n{log}",
        )
    return (
        2,
        "",
        f"Stop and tell the person: the aegis check `{name}` failed, so this call "
        f"is blocked. To switch the failed check off, set {BUVIS_DISABLED_HOOKS}={name} "
        f"and start the session again.\n{log}",
    )


def _run_check(name: str, payload: dict[str, Any]) -> tuple[int, str, str]:
    """Run one check; a check that fails blocks the call (see `_failed`)."""
    try:
        module = importlib.import_module(name)
        run = getattr(module, "run", None)
        if run is None:
            code, out, err = _run_subprocess_fallback(module, payload)
        else:
            code, out, err = run(payload)
    except SystemExit as exc:
        # A check that exits gives its verdict that way. Its siblings still
        # run: the exit of one check must not drop the block of another.
        code, out, err = (0 if exc.code is None else exc.code), "", ""
    except Exception:
        return _failed(name, traceback.format_exc())
    if code not in (0, 2):
        return _failed(name, f"exit code {code}\n{err}")
    return code, out, err


def _envelope_of(stdout: str) -> dict[str, Any] | None:
    """Return the hookSpecificOutput inner keys of `stdout`, or None."""
    try:
        parsed = json.loads(stdout)
    except json.JSONDecodeError:
        return None
    if not isinstance(parsed, dict):
        return None
    inner = parsed.get("hookSpecificOutput")
    return inner if isinstance(inner, dict) else None


def _merge_inner(
    merged: dict[str, Any], incoming: dict[str, Any], name: str
) -> list[str]:
    """Merge one envelope into `merged`, returning warnings about dropped keys."""
    warnings: list[str] = []
    for key, value in incoming.items():
        if key == "permissionDecision":
            if value == "deny" or key not in merged:
                merged[key] = value
        elif key in merged and merged[key] == value:
            continue
        elif key in merged:
            warnings.append(
                f"dispatch: {name} dropped hookSpecificOutput key {key!r};"
                " kept the earlier value\n"
            )
        else:
            merged[key] = value
    return warnings


def _aggregate(results: list[tuple[int, str, str]], names: list[str]) -> int:
    """Write the merged output of every check and return the exit code."""
    exit_code = 0
    plain: list[str] = []
    merged: dict[str, Any] = {}
    errors: list[str] = []
    deny_reasons: list[str] = []
    for name, (code, out, err) in zip(names, results):
        if code == 2:
            exit_code = 2
        if err:
            errors.append(err)
        inner = _envelope_of(out)
        if inner is None:
            plain.append(out)
        else:
            if inner.get("permissionDecision") == "deny":
                deny_reasons.append(inner.get("permissionDecisionReason", ""))
            errors.extend(_merge_inner(merged, inner, name))
    if exit_code == 2:
        # With a JSON denial on stdout the host shows only that one, and the
        # agent retries a call that stays blocked. So all reasons go to stderr.
        errors.extend(f"\n{reason}\n" for reason in deny_reasons if reason)
    print("".join(plain), end="")
    if merged and exit_code != 2:
        print(json.dumps({"hookSpecificOutput": merged}))
    print("".join(errors), end="", file=sys.stderr)
    return exit_code


def main(progress_fd: int | None = None) -> int:
    """Run the routed checks for the payload on stdin and write their verdict.

    `progress_fd` gets the name of each check before the check runs.
    """
    payload = read_input()
    matcher = _matcher_for_tool(payload.get("tool_name", ""))
    if matcher is None:
        return 0
    names = ROUTES[matcher]
    results = []
    for name in names:
        if progress_fd is not None:
            os.write(progress_fd, f"{name}\n".encode())
        results.append(_run_check(name, payload))
    return _aggregate(results, names)


def _block(reason: str) -> int:
    try:
        os.write(2, reason.encode())
    except OSError:
        pass  # Nobody reads stderr: the exit code alone blocks the call.
    return 2


def run_with_deadline() -> int:
    """Run `main` in a child process; block the call when it is late or fails.

    A timer in the process that runs the checks is not enough: on Python 3.9
    and 3.10 some regular expressions hold a signal back until they return,
    and that can be long after the host's limit.
    """
    if not hasattr(os, "fork"):
        # Windows: only the host's limit applies (`onFailure` in hooks.json).
        return main()
    # The exit code of the child is the verdict. With SIGCHLD ignored, which a
    # host can pass on, the system takes that code away.
    signal.signal(signal.SIGCHLD, signal.SIG_DFL)
    read_fd, write_fd = os.pipe()
    try:
        pid = os.fork()
    except OSError:
        return main()  # No process to spare: the checks run here, with no deadline.
    if pid == 0:
        code = 1
        try:
            os.close(read_fd)
            # When the host stops the parent, nobody watches this process. The
            # system then ends it soon after the deadline, also inside a
            # regular expression.
            signal.signal(signal.SIGALRM, signal.SIG_DFL)
            signal.setitimer(signal.ITIMER_REAL, DEADLINE_SECONDS + 1)
            verdict = main(write_fd)
            sys.stdout.flush()
            sys.stderr.flush()
            code = verdict
        except BaseException:
            traceback.print_exc()
        finally:
            os._exit(code)
    os.close(write_fd)
    deadline = time.monotonic() + DEADLINE_SECONDS
    current = "the payload read"
    while True:
        ready, _, _ = select.select(
            [read_fd], [], [], max(0.0, deadline - time.monotonic())
        )
        if not ready:
            os.kill(pid, signal.SIGKILL)
            os.waitpid(pid, 0)
            return _block(
                "Try again once. If this block repeats, make the command or the "
                "content smaller. aegis did not finish its checks in "
                f"{DEADLINE_SECONDS:g} s (it stopped in `{current}`), so this call "
                "is blocked.\n",
            )
        names = os.read(read_fd, 4096).decode().split()
        if not names:
            break  # The child closed the pipe: it is done.
        current = names[-1]
    code = os.waitstatus_to_exitcode(os.waitpid(pid, 0)[1])
    if code in (0, 2):
        return code
    return _block(
        f"Stop and tell the person: the aegis dispatcher failed (exit code {code}), "
        "so this call is blocked.\n",
    )


def run_hook() -> int:
    """Return the exit code of the hook: an error of the dispatcher itself is a block."""
    try:
        return run_with_deadline()
    except Exception:
        return _block(
            "Stop and tell the person: the aegis dispatcher failed, so this call "
            f"is blocked.\n{traceback.format_exc()}",
        )


if __name__ == "__main__":
    sys.exit(run_hook())
