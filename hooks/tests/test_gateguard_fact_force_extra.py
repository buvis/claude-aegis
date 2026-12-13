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

    # --- invalid regex: fails open, never crashes ---

    def test_invalid_regex_benign_command_allows(self):
        self._extra_destructive = "("
        r = self.run_hook(self.bash("echo hi", session="xd9"))
        self.assertEqual(r.returncode, 0, "hook must always exit 0")
        self.assertAllowed(r)

    def test_invalid_regex_existing_destructive_still_denies(self):
        # The invalid operator pattern fails open for itself only; it must
        # not disable the hook's own built-in destructive detection.
        self._extra_destructive = "("
        r = self.run_hook(self.bash("rm -rf /tmp/x", session="xd10"))
        self.assertEqual(r.returncode, 0, "hook must always exit 0")
        self.assertDenied(r, contains=["Destructive command detected", "rollback"])

    def test_invalid_regex_logs_single_warning_line(self):
        self._extra_destructive = "("
        r = self.run_hook(self.bash("echo hi", session="xd11"))
        self.assertEqual(r.returncode, 0, "hook must always exit 0")
        warning_lines = [
            line
            for line in r.stderr.splitlines()
            if line.startswith("[gateguard] invalid GATEGUARD_BASH_EXTRA_DESTRUCTIVE:")
        ]
        self.assertEqual(
            len(warning_lines),
            1,
            f"expected exactly one warning line, got: {r.stderr!r}",
        )

    def test_invalid_regex_deeply_nested_bash_dash_c_single_warning(self):
        # Same invalid-regex warning check, but behind 8 layers of nested
        # bash -c "bash -c ...". The warning must still fire exactly once
        # per hook invocation, not once per recursion level. Mirrors
        # test_deeply_nested_bash_dash_c_does_not_crash's construction.
        self._extra_destructive = "("
        command = "echo hi"
        for _ in range(8):
            escaped = command.replace("\\", "\\\\").replace('"', '\\"')
            command = f'bash -c "{escaped}"'
        r = subprocess.run(
            [sys.executable, str(HOOK)],
            input=json.dumps(self.bash(command, session="xd12")),
            capture_output=True,
            text=True,
            timeout=5,
            env=self._env(),
        )
        self.assertEqual(r.returncode, 0, f"hook crashed (non-zero exit): stderr={r.stderr!r}")
        warning_lines = [
            line
            for line in r.stderr.splitlines()
            if line.startswith("[gateguard] invalid GATEGUARD_BASH_EXTRA_DESTRUCTIVE:")
        ]
        self.assertEqual(
            len(warning_lines),
            1,
            f"expected exactly one warning line despite 8 levels of recursion, got: {r.stderr!r}",
        )
