"""Pins line 1 of every hook deny message in scope to its recovery step.

Subprocess-based, one test per fixture row (PRD 00001). Each row runs its
hook as a subprocess and asserts both the verdict and that line 1 of the
deny text is the recovery step, not the policy preamble.
"""

import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
import uuid
from pathlib import Path

HOOKS_DIR = Path(__file__).resolve().parents[1]

# Mirrors test_gateguard_fact_force.py's GateGuardTestCase._env() scrub list.
_SESSION_ENV = ("CLAUDE_SESSION_ID", "CLAUDE_TRANSCRIPT_PATH", "CLAUDE_PROJECT_DIR")


def _load_prefer_tools_deny() -> dict:
    """Import prefer_tools.py's DENY dict without a sys.path mutation.

    Rows 1-5's expected line 1 is read live from the hook's own DENY dict
    rather than hardcoded, so this fixture stays correct even if a sibling
    PRD rewords a DENY entry before this one lands.
    """
    hooks_dir_str = str(HOOKS_DIR)
    inserted = hooks_dir_str not in sys.path
    if inserted:
        sys.path.insert(0, hooks_dir_str)
    try:
        spec = importlib.util.spec_from_file_location("prefer_tools", HOOKS_DIR / "prefer_tools.py")
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module.DENY
    finally:
        if inserted:
            sys.path.remove(hooks_dir_str)


DENY = _load_prefer_tools_deny()

_GATEGUARD_LINE1 = "[Fact-Forcing Gate] Present the facts below, then retry the same operation."

# (id, hook_script_relpath, tool_name, tool_input, expect_exit, expect_line1)
FIXTURES = [
    (1, "prefer_tools.py", "Bash", {"command": "grep -r foo src"}, 2, DENY["grep"]),
    (2, "prefer_tools.py", "Bash", {"command": "find . -name '*.py'"}, 2, DENY["find"]),
    (3, "prefer_tools.py", "Bash", {"command": "cat README.md"}, 2, DENY["cat"]),
    (4, "prefer_tools.py", "Bash", {"command": "head -n 5 notes.log"}, 2, DENY["head"]),
    (5, "prefer_tools.py", "Bash", {"command": "tail -n 5 notes.log"}, 2, DENY["tail"]),
    (
        6,
        "block_poll_loops.py",
        "Bash",
        {"command": "while kill -0 1234; do sleep 5; done"},
        2,
        "Use the TaskOutput tool instead: TaskOutput(task_id, block=true, timeout=600000), then Read the task's output file.",
    ),
    (
        7,
        "block_poll_loops.py",
        "Monitor",
        {"command": "until [ -s /tmp/x/tasks/job.output ]; do sleep 3; done"},
        2,
        "Use the TaskOutput tool instead: TaskOutput(task_id, block=true, timeout=600000), then Read the task's output file.",
    ),
    (
        8,
        "block_working_document_redirects.py",
        "Bash",
        {"command": "echo x > docs/dev/tmp/notes.md"},
        2,
        "Use the Write tool for development artifacts instead.",
    ),
    (
        9,
        "block_working_document_redirects.py",
        "Bash",
        {"command": "echo x | tee docs/dev/tmp/log.md"},
        2,
        "Use the Write tool for development artifacts instead.",
    ),
    (
        10,
        "block_force_push.py",
        "Bash",
        {"command": "git push --force origin master"},
        2,
        "If this force push is genuinely needed, ask the user to run it themselves with the `!` prefix (e.g. `! git push --force-with-lease origin master`), which bypasses this hook.",
    ),
    (
        11,
        "block_force_push.py",
        "Bash",
        {"command": "git push origin +master"},
        2,
        "If this force push is genuinely needed, ask the user to run it themselves with the `!` prefix (e.g. `! git push --force-with-lease origin master`), which bypasses this hook.",
    ),
    (12, "gateguard_fact_force.py", "Bash", {"command": "rm -rf build"}, 0, _GATEGUARD_LINE1),
    (13, "gateguard_fact_force.py", "Edit", {"file_path": "/proj/mod.py"}, 0, _GATEGUARD_LINE1),
    (14, "gateguard_fact_force.py", "Write", {"file_path": "/proj/new_mod.py"}, 0, _GATEGUARD_LINE1),
]


class TestDenyLineOneIsRecoveryStep(unittest.TestCase):
    def _env(self, state_dir: str | None) -> dict:
        env = {
            k: v
            for k, v in os.environ.items()
            if k != "_AUTOPILOT_LOOP" and k not in _SESSION_ENV and not k.startswith("GATEGUARD_")
        }
        if state_dir is not None:
            env["GATEGUARD_STATE_DIR"] = state_dir
        return env

    def test_deny_line_one_is_recovery_step(self) -> None:
        for row_id, hook_relpath, tool_name, tool_input, expect_exit, expect_line1 in FIXTURES:
            with self.subTest(id=row_id):
                hook_path = HOOKS_DIR / hook_relpath
                is_gateguard = hook_relpath == "gateguard_fact_force.py"
                state_dir_ctx = tempfile.TemporaryDirectory() if is_gateguard else None
                try:
                    payload = {"tool_name": tool_name, "tool_input": tool_input}
                    if is_gateguard:
                        payload["session_id"] = uuid.uuid4().hex
                    state_dir = state_dir_ctx.name if state_dir_ctx is not None else None
                    result = subprocess.run(
                        [sys.executable, str(hook_path)],
                        input=json.dumps(payload),
                        capture_output=True,
                        text=True,
                        timeout=5,
                        env=self._env(state_dir),
                    )
                    self.assertEqual(result.returncode, expect_exit, msg=result.stderr or result.stdout)
                    if is_gateguard:
                        self.assertTrue(result.stdout.strip(), f"row {row_id}: expected a deny envelope")
                        envelope = json.loads(result.stdout)
                        hso = envelope["hookSpecificOutput"]
                        self.assertEqual(hso["permissionDecision"], "deny")
                        reason = hso["permissionDecisionReason"]
                        self.assertEqual(reason.splitlines()[0], expect_line1)
                    else:
                        self.assertEqual(result.stderr.splitlines()[0], expect_line1)
                finally:
                    if state_dir_ctx is not None:
                        state_dir_ctx.cleanup()


if __name__ == "__main__":
    unittest.main()
