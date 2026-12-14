"""Tests for the `_AUTOPILOT_LOOP` exemption across prefer_tools.py and
gateguard_fact_force.py.

Subprocess-based, mirroring test_prefer_tools.py / test_gateguard_fact_force.py
style. Each fixture row's hook is run twice per env condition; gateguard rows
get a fresh temp GATEGUARD_STATE_DIR and a unique session_id per run so
repeated runs in this test process never collide on gateguard's fact-tracking
state.
"""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]

# (hook_script, tool, command_or_path, denies_in_loop, matched_binary)
# `matched_binary` is the pinned first-meaningful-token prefer_tools.py denies
# on this row (None for gateguard rows), used to pin the expected env-absent
# stderr text against a fixed literal rather than a second run of the same code.
LOOP_FIXTURES = [
    ("hooks/prefer_tools.py", "Bash", "grep -r foo src/", False, "grep"),
    ("hooks/prefer_tools.py", "Bash", "find . -name '*.py'", False, "find"),
    ("hooks/prefer_tools.py", "Bash", "cat README.md", False, "cat"),
    ("hooks/prefer_tools.py", "Bash", "head -n 5 notes.log", False, "head"),
    ("hooks/prefer_tools.py", "Bash", "tail -n 5 notes.log", False, "tail"),
    ("hooks/prefer_tools.py", "Bash", "grep foo f | head", False, "grep"),
    ("hooks/prefer_tools.py", "Bash", "ls && cat f", False, "cat"),
    ("hooks/prefer_tools.py", "Bash", "x=$(cat f)", False, "cat"),
    ("hooks/prefer_tools.py", "Bash", "xargs grep foo", False, "grep"),
    ("hooks/prefer_tools.py", "Bash", "LC_ALL=C grep foo file", False, "grep"),
    ("hooks/prefer_tools.py", "Bash", "sudo cat /etc/hosts", False, "cat"),
    ("hooks/gateguard_fact_force.py", "Bash", "rm -rf build", True, None),
    ("hooks/gateguard_fact_force.py", "Bash", "git reset --hard HEAD~1", True, None),
    ("hooks/gateguard_fact_force.py", "Write", "/proj/new_mod.py", True, None),
]

# Pinned copy of prefer_tools.py's DENY targets and reason format, independent
# of the module under test, so a regression to the interactive deny text or
# exit code is caught rather than compared against itself (see
# _assert_loop_absent_verdict).
_PREFER_TOOLS_DENY_TARGETS = {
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


def _expected_prefer_tools_stderr(first: str) -> str:
    target = _PREFER_TOOLS_DENY_TARGETS[first]
    return (
        f"{target}\n"
        f"Blocked bash `{first}`. "
        f"This applies inside pipes, chains, and subshells too "
        f"(e.g. `{first} ... | other`). Policy: aegis/rules/tools.md.\n"
    )

# Env vars gateguard's session-key resolution consults; scrubbed so a run's
# identity comes only from the payload's session_id, never the outer shell.
_SESSION_ENV = ("CLAUDE_SESSION_ID", "CLAUDE_TRANSCRIPT_PATH", "CLAUDE_PROJECT_DIR")


def _payload(tool: str, target: str, session_id: str) -> dict:
    tool_input = {"command": target} if tool == "Bash" else {"file_path": target}
    return {"tool_name": tool, "tool_input": tool_input, "session_id": session_id}


def _run(
    hook_script: str,
    tool: str,
    target: str,
    session_id: str,
    loop_present: bool,
    state_dir: str | None,
) -> subprocess.CompletedProcess[str]:
    hook_path = REPO_ROOT / hook_script
    env = {k: v for k, v in os.environ.items() if k not in _SESSION_ENV}
    if loop_present:
        env["_AUTOPILOT_LOOP"] = "1"
    else:
        env.pop("_AUTOPILOT_LOOP", None)
    if state_dir is not None:
        env["GATEGUARD_STATE_DIR"] = state_dir
        env.pop("GATEGUARD_EXEMPT_GLOBS", None)
    return subprocess.run(
        [sys.executable, str(hook_path)],
        input=json.dumps(_payload(tool, target, session_id)),
        capture_output=True,
        text=True,
        timeout=5,
        env=env,
    )


class TestLoopFixtureVerdicts(unittest.TestCase):
    def _temp_state_dir(self, is_gateguard: bool) -> str | None:
        if not is_gateguard:
            return None
        # Not `enterContext`: it needs Python 3.11, and the floor is 3.10.
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        return tmp.name

    def _assert_loop_present_verdict(
        self,
        hook_script: str,
        tool: str,
        target: str,
        i: int,
        denies_in_loop: bool,
        matched_binary: str | None,
    ) -> None:
        is_gateguard = "gateguard" in hook_script
        r_loop = _run(
            hook_script, tool, target, f"loop-{i}", True, self._temp_state_dir(is_gateguard)
        )
        self.assertEqual(r_loop.returncode, 0)
        loop_hso = json.loads(r_loop.stdout)["hookSpecificOutput"]
        self.assertEqual(loop_hso["hookEventName"], "PreToolUse")
        if denies_in_loop:
            self.assertEqual(loop_hso["permissionDecision"], "deny")
        else:
            assert matched_binary is not None
            self.assertEqual(loop_hso["permissionDecision"], "allow")
            # The exact advisory, from the pinned copy: any other wording
            # (the interactive denial text, for one) fails here.
            self.assertEqual(
                loop_hso["additionalContext"],
                f"Loop mode: allowed bash `{matched_binary}` (would be blocked "
                f"interactively). {_PREFER_TOOLS_DENY_TARGETS[matched_binary]}",
            )

    def _assert_loop_absent_verdict(
        self,
        hook_script: str,
        tool: str,
        target: str,
        i: int,
        denies_in_loop: bool,
        matched_binary: str | None,
    ) -> None:
        is_gateguard = "gateguard" in hook_script
        r = _run(
            hook_script,
            tool,
            target,
            f"absent-{i}",
            False,
            self._temp_state_dir(is_gateguard),
        )

        if denies_in_loop:
            # gateguard's behavior is unchanged by this PRD; pin the shape
            # this test already relies on, not a second identical run.
            self.assertEqual(r.returncode, 0)
            hso = json.loads(r.stdout)["hookSpecificOutput"]
            self.assertEqual(hso["hookEventName"], "PreToolUse")
            self.assertEqual(hso["permissionDecision"], "deny")
        else:
            assert matched_binary is not None
            self.assertEqual(r.returncode, 2)
            self.assertEqual(r.stdout, "")
            self.assertEqual(r.stderr, _expected_prefer_tools_stderr(matched_binary))

    def test_loop_fixtures_verdicts(self) -> None:
        for i, (hook_script, tool, target, denies_in_loop, matched_binary) in enumerate(
            LOOP_FIXTURES
        ):
            with self.subTest(row=i, hook=hook_script, target=target):
                self._assert_loop_present_verdict(
                    hook_script, tool, target, i, denies_in_loop, matched_binary
                )
                self._assert_loop_absent_verdict(
                    hook_script, tool, target, i, denies_in_loop, matched_binary
                )


if __name__ == "__main__":
    unittest.main()
