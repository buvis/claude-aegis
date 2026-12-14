#!/usr/bin/env python3
"""Single PreToolUse dispatcher: routes one payload to every matching check.

Each routed check exposes ``run(payload) -> (exit_code, stdout, stderr)``. The
dispatcher runs them in order, isolates crashes, merges their output and
reports the strictest decision.
"""

from __future__ import annotations

import importlib
import json
import subprocess
import sys
import traceback
from typing import Any

from _common import read_input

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
    "Monitor": ["block_poll_loops"],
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


def _run_check(name: str, payload: dict[str, Any]) -> tuple[int, str, str]:
    """Run one check, turning any failure of its own into an allow."""
    try:
        module = importlib.import_module(name)
    except Exception:
        return 0, "", f"dispatch: {name} failed\n{traceback.format_exc()}"
    run = getattr(module, "run", None)
    if run is None:
        return _run_subprocess_fallback(module, payload)
    try:
        return run(payload)
    except Exception:
        return 0, "", f"dispatch: {name} failed\n{traceback.format_exc()}"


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
        # On exit 2 the host reads stderr and drops stdout, so a denial that a
        # check made through JSON would lose its reason behind the other block.
        errors.extend(f"\n{reason}\n" for reason in deny_reasons if reason)
    print("".join(plain), end="")
    if merged:
        print(json.dumps({"hookSpecificOutput": merged}))
    print("".join(errors), end="", file=sys.stderr)
    return exit_code


def main() -> int:
    payload = read_input()
    matcher = _matcher_for_tool(payload.get("tool_name", ""))
    if matcher is None:
        return 0
    names = ROUTES[matcher]
    return _aggregate([_run_check(name, payload) for name in names], names)


if __name__ == "__main__":
    sys.exit(main())
