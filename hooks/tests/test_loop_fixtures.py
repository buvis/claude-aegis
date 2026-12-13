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
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]

# (hook_script, tool, command_or_path, denies_in_loop)
LOOP_FIXTURES = [
    ("hooks/prefer_tools.py", "Bash", "grep -r foo src/", False),
    ("hooks/prefer_tools.py", "Bash", "find . -name '*.py'", False),
    ("hooks/prefer_tools.py", "Bash", "cat README.md", False),
    ("hooks/prefer_tools.py", "Bash", "head -n 5 notes.log", False),
    ("hooks/prefer_tools.py", "Bash", "tail -n 5 notes.log", False),
    ("hooks/prefer_tools.py", "Bash", "grep foo f | head", False),
    ("hooks/prefer_tools.py", "Bash", "ls && cat f", False),
    ("hooks/prefer_tools.py", "Bash", "x=$(cat f)", False),
    ("hooks/prefer_tools.py", "Bash", "xargs grep foo", False),
    ("hooks/prefer_tools.py", "Bash", "LC_ALL=C grep foo file", False),
    ("hooks/prefer_tools.py", "Bash", "sudo cat /etc/hosts", False),
    ("hooks/gateguard_fact_force.py", "Bash", "rm -rf build", True),
    ("hooks/gateguard_fact_force.py", "Bash", "git reset --hard HEAD~1", True),
    ("hooks/gateguard_fact_force.py", "Write", "/proj/new_mod.py", True),
]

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
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, ignore_errors=True)
        return d

    def test_loop_fixtures_verdicts(self) -> None:
        for i, (hook_script, tool, target, denies_in_loop) in enumerate(LOOP_FIXTURES):
            is_gateguard = "gateguard" in hook_script
            with self.subTest(row=i, hook=hook_script, target=target):
                r_loop = _run(
                    hook_script,
                    tool,
                    target,
                    f"loop-{i}",
                    True,
                    self._temp_state_dir(is_gateguard),
                )
                self.assertEqual(r_loop.returncode, 0)
                loop_payload = json.loads(r_loop.stdout)
                loop_hso = loop_payload["hookSpecificOutput"]
                self.assertEqual(loop_hso["hookEventName"], "PreToolUse")
                if denies_in_loop:
                    self.assertEqual(loop_hso["permissionDecision"], "deny")
                else:
                    self.assertEqual(loop_hso["permissionDecision"], "allow")
                    self.assertIn("additionalContext", loop_hso)
                    self.assertTrue(loop_hso["additionalContext"])

                # Env-absent behavior must be byte-identical to today: capture
                # one run as the expected baseline, then assert a second,
                # independent run matches it exactly.
                r_expected = _run(
                    hook_script,
                    tool,
                    target,
                    f"absent-expected-{i}",
                    False,
                    self._temp_state_dir(is_gateguard),
                )
                r_actual = _run(
                    hook_script,
                    tool,
                    target,
                    f"absent-actual-{i}",
                    False,
                    self._temp_state_dir(is_gateguard),
                )
                self.assertEqual(r_actual.returncode, r_expected.returncode)
                self.assertEqual(r_actual.stdout, r_expected.stdout)
                self.assertEqual(r_actual.stderr, r_expected.stderr)

                if denies_in_loop:
                    self.assertEqual(r_expected.returncode, 0)
                    expected_payload = json.loads(r_expected.stdout)
                    self.assertEqual(
                        expected_payload["hookSpecificOutput"]["permissionDecision"],
                        "deny",
                    )
                else:
                    self.assertEqual(r_expected.returncode, 2)


if __name__ == "__main__":
    unittest.main()
