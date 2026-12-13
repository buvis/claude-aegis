"""PostToolUse hook: nag the user to run /sweep-fix after a conventional fix commit.

Stdlib only. Reads a single JSON object from stdin (a PostToolUse payload for
a Bash tool call) and, when the command was a `git commit` whose resulting
commit summary line is a conventional "fix" commit, prints one JSON envelope
suggesting /sweep-fix. Non-fatal on any malformed or non-matching input.
"""

import json
import re
import sys
from typing import Optional

COMMIT_LINE_RE = re.compile(r"^\[(.+?)\s+([0-9a-f]{7,40})\]\s*(.*)$")
FIX_SUBJECT_RE = re.compile(r"^fix(\([^)]+\))?!?:\s")


def is_fix_commit(cmd: Optional[str], output: Optional[str]) -> Optional[str]:
    """Return the short sha if cmd/output represent a conventional fix commit.

    cmd must be a `git commit` invocation (output alone is never trusted).
    output is checked by its last git commit summary line
    (`[<branch info> <sha>] <subject>`), which must have a subject that is
    a conventional "fix" commit.
    """
    if not cmd or not output:
        return None
    tokens = cmd.split()
    if len(tokens) < 2 or tokens[0] != "git" or tokens[1] != "commit":
        return None
    match = None
    for line in output.splitlines():
        candidate = COMMIT_LINE_RE.match(line)
        if candidate:
            match = candidate
    if match is None:
        return None
    sha = match.group(2)
    subject = match.group(3)
    if not FIX_SUBJECT_RE.match(subject):
        return None
    return sha


def main() -> None:
    if sys.stdin.isatty():
        return
    raw = sys.stdin.read()
    if not raw.strip():
        return
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return
    if not isinstance(data, dict):
        return

    cmd = data.get("tool_input", {}).get("command")
    output = data.get("tool_response", {}).get("stdout")
    sha = is_fix_commit(cmd, output)
    if sha is None:
        return

    envelope = {
        "hookSpecificOutput": {
            "hookEventName": "PostToolUse",
            "additionalContext": (
                f"Commit {sha} looks like a fix. Consider running /sweep-fix."
            ),
        }
    }
    print(json.dumps(envelope))


if __name__ == "__main__":
    main()
