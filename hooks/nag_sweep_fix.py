"""PostToolUse hook: nag the user to run /sweep-fix after a conventional fix commit.

Stdlib only. Reads a single JSON object from stdin (a PostToolUse payload for
a Bash tool call) and, when the command was a `git commit` whose resulting
commit summary line is a conventional "fix" commit, prints one JSON envelope
suggesting /sweep-fix. Non-fatal on any malformed or non-matching input.
"""

import json
import re
import sys
from pathlib import Path
from typing import Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))

from _common import read_input
from shell_parse import git_calls, read_commands

COMMIT_LINE_RE = re.compile(r"^\[[^\]\n]*? ([0-9a-f]{4,40})\] (.+)$")
FIX_SUBJECT_RE = re.compile(r"^fix(\([a-zA-Z0-9_./-]+\))?!?: ")


def is_fix_commit(cmd: Optional[str], output: Optional[str]) -> Optional[str]:
    """Return the short sha if cmd/output represent a conventional fix commit.

    cmd must be a `git commit` invocation (output alone is never trusted).
    output is checked by its last git commit summary line
    (`[<branch info> <sha>] <subject>`), which must have a subject that is
    a conventional "fix" commit.
    """
    if not any(
        call.subcommand == "commit"
        for call in git_calls(read_commands(cmd or "").commands)
    ):
        return None
    match = None
    for line in (output or "").splitlines():
        candidate = COMMIT_LINE_RE.match(line)
        if candidate:
            match = candidate
    if match is None:
        return None
    sha, subject = match.group(1), match.group(2)
    if not FIX_SUBJECT_RE.match(subject):
        return None
    return sha


def main() -> None:
    try:
        data = read_input()
        cmd = data.get("tool_input", {}).get("command")
        output = data.get("tool_response", {}).get("stdout")
        sha = is_fix_commit(cmd, output)
        if sha is not None:
            envelope = {
                "hookSpecificOutput": {
                    "hookEventName": "PostToolUse",
                    "additionalContext": (
                        f"Commit {sha} looks like a fix. Consider running /sweep-fix {sha}."
                    ),
                }
            }
            print(json.dumps(envelope))
    except Exception:
        pass
    sys.exit(0)


if __name__ == "__main__":
    main()
