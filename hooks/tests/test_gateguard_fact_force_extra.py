"""Tests for the GATEGUARD_BASH_EXTRA_DESTRUCTIVE operator knob in
hooks/gateguard_fact_force.py Bash gating.

Sibling of test_gateguard_fact_force.py, split out to keep both files under
the 800-line limit. Shares fixtures from that module.
"""

import json
import subprocess
import sys

from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from test_gateguard_fact_force import GateGuardTestCase, HOOK


class TestExtraDestructive(GateGuardTestCase):
    # Set per-test before calling run_hook(); None means "leave unset",
    # matching the GATEGUARD_EXEMPT_GLOBS scrub precedent in the base _env().
    _extra_destructive = None

    def _env(self) -> dict:
        env = super()._env()
        if self._extra_destructive is None:
            env.pop("GATEGUARD_BASH_EXTRA_DESTRUCTIVE", None)
        else:
            env["GATEGUARD_BASH_EXTRA_DESTRUCTIVE"] = self._extra_destructive
        return env

    @staticmethod
    def bash(command, session="b"):
        return {"tool_name": "Bash", "tool_input": {"command": command}, "session_id": session}

    # --- unset: no effect on existing allow/deny behavior ---

    def test_unset_extra_destructive_allow_regression(self):
        self._extra_destructive = None
        self.assertAllowed(self.run_hook(self.bash("ls -la", session="xd1")))

    def test_unset_extra_destructive_deny_regression(self):
        self._extra_destructive = None
        r = self.run_hook(self.bash("rm -rf /tmp/x", session="xd2"))
        self.assertDenied(r, contains=["Destructive command detected", "rollback"])

    # --- empty string: no effect on existing allow/deny behavior ---

    def test_empty_extra_destructive_allow_regression(self):
        self._extra_destructive = ""
        self.assertAllowed(self.run_hook(self.bash("ls -la", session="xd3")))

    def test_empty_extra_destructive_deny_regression(self):
        self._extra_destructive = ""
        r = self.run_hook(self.bash("rm -rf /tmp/x", session="xd4"))
        self.assertDenied(r, contains=["Destructive command detected", "rollback"])

    # --- valid operator pattern: denies the matched command ---

    def test_operator_pattern_denies_terraform_destroy(self):
        self._extra_destructive = r"terraform\s+destroy"
        r = self.run_hook(self.bash("terraform destroy", session="xd5"))
        self.assertDenied(r)

    def test_operator_pattern_denies_nested_bash_c_payload(self):
        self._extra_destructive = r"terraform\s+destroy"
        r = self.run_hook(self.bash('bash -c "terraform destroy"', session="xd6"))
        self.assertDenied(r)

    def test_operator_pattern_benign_command_allows(self):
        self._extra_destructive = r"terraform\s+destroy"
        r = self.run_hook(self.bash("ls -la", session="xd7"))
        self.assertAllowed(r)

    def test_operator_pattern_near_miss_terraform_plan_allows(self):
        # Shares the "terraform " prefix with the destructive pattern but is
        # not a destroy; must not over-match on substring/prefix alone.
        self._extra_destructive = r"terraform\s+destroy"
        r = self.run_hook(self.bash("terraform plan", session="xd8"))
        self.assertAllowed(r)

    def test_operator_pattern_ignores_case(self):
        self._extra_destructive = r"terraform\s+destroy"
        r = self.run_hook(self.bash("TERRAFORM DESTROY", session="xd12"))
        self.assertDenied(r)

    # --- invalid pattern: an error that blocks the call, never a silent allow ---

    _INVALID_PATTERN_TEXT = "GATEGUARD_BASH_EXTRA_DESTRUCTIVE is not a valid pattern"

    def run_dispatcher(self, payload: dict):
        env = self._env()
        env.pop("BUVIS_DISABLED_HOOKS", None)
        return subprocess.run(
            [sys.executable, str(HOOK.parent / "dispatch.py")],
            input=json.dumps(payload),
            capture_output=True,
            text=True,
            timeout=10,
            env=env,
        )

    def test_invalid_operator_pattern_blocks_the_bash_call_and_names_the_variable(self):
        # The operator asked for a guard on `kubectl delete`. A typo must not
        # turn that guard off with no visible sign.
        self._extra_destructive = r"kubectl\s+delete("
        for command in ("kubectl delete ns x", "rm -rf /tmp/x", 'bash -c "echo hi"'):
            with self.subTest(command=command):
                r = self.run_dispatcher(self.bash(command, session="xd9"))
                self.assertEqual(r.returncode, 2, r.stderr)
                self.assertIn("`gateguard_fact_force` failed", r.stderr)
                self.assertIn(self._INVALID_PATTERN_TEXT, r.stderr)

    def test_invalid_operator_pattern_blocks_a_command_that_a_built_in_rule_gates_first(self):
        # A built-in rule matches this command before the operator pattern is
        # read. The second call is the retry that passes the fact request.
        self._extra_destructive = r"kubectl\s+delete("
        command = "git checkout -- . ; kubectl delete ns prod"
        for attempt in ("first call", "retry"):
            with self.subTest(attempt=attempt):
                r = self.run_dispatcher(self.bash(command, session="xd13"))
                self.assertEqual(r.returncode, 2, r.stderr)
                self.assertIn(self._INVALID_PATTERN_TEXT, r.stderr)

    def test_each_kind_of_invalid_operator_pattern_blocks_and_names_the_variable(self):
        # The last two values do not raise `re.error`: the repeat count is too
        # large for the engine, and the nesting is too deep for the parser.
        values = ("[", "*", "a{2,1}", "x{4294967296}", "(?:" * 5000 + "a" + ")" * 5000)
        for value in values:
            with self.subTest(value=value[:20]):
                self._extra_destructive = value
                r = self.run_dispatcher(self.bash("echo hi", session="xd14"))
                self.assertEqual(r.returncode, 2, r.stderr[-400:])
                self.assertIn(self._INVALID_PATTERN_TEXT, r.stderr)
                # Short enough to read: no chained traceback of the `re` module.
                self.assertLess(len(r.stderr), 4000)

    def test_invalid_operator_pattern_is_an_error_of_the_check_and_not_a_verdict(self):
        # The check alone: exit code 0 is a verdict, so it must not be 0.
        self._extra_destructive = "("
        r = self.run_hook(self.bash("echo hi", session="xd10"))
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual(r.stdout, "")
        self.assertIn(self._INVALID_PATTERN_TEXT, r.stderr)

    def test_invalid_operator_pattern_does_not_fail_the_check_for_an_edit(self):
        # The pattern is for Bash commands only.
        self._extra_destructive = "("
        edit = {"old_string": "a", "new_string": "b"}
        inputs = {
            "Edit": {"file_path": "/proj/mod.py", **edit},
            "Write": {"file_path": "/proj/mod.py", "content": "b"},
            "MultiEdit": {"file_path": "/proj/mod.py", "edits": [edit]},
        }
        for tool, tool_input in inputs.items():
            with self.subTest(tool=tool):
                payload = {"tool_name": tool, "tool_input": tool_input, "session_id": "xd11"}
                r = self.run_dispatcher(payload)
                self.assertEqual(r.returncode, 0, r.stderr)
                self.assertNotIn(self._INVALID_PATTERN_TEXT, r.stderr)
