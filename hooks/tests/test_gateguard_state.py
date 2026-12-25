"""Tests for the state directory of hooks/gateguard_fact_force.py: how
GATEGUARD_STATE_DIR resolves, and which directory a hook run prunes.
"""

import json
import os
import pwd
import subprocess
import sys
import tempfile
import time
import unittest

from pathlib import Path
from unittest import mock

HOOKS_DIR = Path(__file__).resolve().parent.parent
HOOK = HOOKS_DIR / "gateguard_fact_force.py"

sys.path.insert(0, str(HOOKS_DIR))

import gateguard_fact_force


def scrubbed_env(home, state_dir=None) -> dict:
    """The current environment without any GATEGUARD_* name, plus the test's values."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("GATEGUARD_")}
    env["HOME"] = str(home)
    if state_dir is not None:
        env["GATEGUARD_STATE_DIR"] = str(state_dir)
    return env


class TestResolveStateDir(unittest.TestCase):
    HOMES = ("/homes/alice", "/homes/bob")

    def resolve(self, state_dir=None, home="/homes/alice") -> Path:
        with mock.patch.dict(os.environ, scrubbed_env(home, state_dir), clear=True):
            return gateguard_fact_force.resolve_state_dir()

    def assertResolves(self, state_dir, expected, home="/homes/alice"):
        with self.subTest(state_dir=state_dir, home=home):
            result = self.resolve(state_dir, home)
            self.assertIsInstance(result, Path)
            self.assertEqual(result, Path(expected))

    # --- unset, empty, blank: the default below the home directory ---

    def test_unset_empty_or_blank_value_resolves_to_the_default_below_home(self):
        for home in self.HOMES:
            for value in (None, "", " ", " \t\n "):
                self.assertResolves(value, f"{home}/.claude/cache/gateguard", home)

    # --- a value: used as given, after strip and home expansion ---

    def test_leading_tilde_expands_to_home(self):
        for home in self.HOMES:
            self.assertResolves("~/x", f"{home}/x", home)
            self.assertResolves("  ~/y/z\n", f"{home}/y/z", home)

    def test_bare_tilde_expands_to_home(self):
        for home in self.HOMES:
            self.assertResolves("~", home, home)

    def test_tilde_with_a_real_user_name_expands_to_the_home_of_that_user(self):
        # HOME is /homes/alice here, so only the user database gives this result.
        me = pwd.getpwuid(os.getuid())
        self.assertResolves(f"~{me.pw_name}/x", f"{me.pw_dir}/x")

    def test_tilde_that_names_no_home_stays_as_text(self):
        for value in ("~no-such-user-gateguard/x", "sub/~/x", "/abs/~/x"):
            self.assertResolves(value, value)

    def test_unknown_user_value_is_kept_without_the_outer_whitespace(self):
        self.assertResolves(" ~no-such-user-gateguard/x\n", "~no-such-user-gateguard/x")

    def test_variable_reference_stays_as_text(self):
        # HOME is set, so an implementation that expands variables changes these.
        for value in ("/a/$HOME/x", "/a/${HOME}/x", "$HOME/x"):
            self.assertResolves(value, value)

    def test_parent_reference_is_not_collapsed(self):
        # If "link" is a symlink, "/a/link/../x" and "/a/x" are different places.
        self.assertResolves("/a/link/../x", "/a/link/../x")

    def test_relative_value_stays_relative(self):
        # "." is a real value: only an empty one counts as unset.
        for value in ("state", "a/b", "../up", "."):
            self.assertResolves(value, value)

    def test_absolute_value_is_kept_without_the_outer_whitespace(self):
        self.assertResolves("/var/gg-one", "/var/gg-one")
        self.assertResolves(" /var/gg two/x\t", "/var/gg two/x")

    # --- a hook run prunes the resolved directory and no other ---

    def run_hook_with_old_state_files(self, state_dir):
        """Run the hook script with an old state file in its working directory
        and one in the default directory. Return which of the two remain."""
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp) / "home"
            work = Path(tmp) / "work"
            in_default = home / ".claude" / "cache" / "gateguard" / "state-foo.json"
            in_work = work / "state-foo.json"
            old = time.time() - 7200
            for path in (in_default, in_work):
                path.parent.mkdir(parents=True)
                path.write_text(json.dumps({"checked": [], "last_active": 1}))
                os.utime(path, (old, old))
            r = subprocess.run(
                [sys.executable, str(HOOK)],
                input=json.dumps({"session_id": "s1", "tool_name": "Read", "tool_input": {}}),
                capture_output=True,
                text=True,
                timeout=10,
                cwd=work,
                env=scrubbed_env(home, state_dir),
            )
            self.assertEqual(r.returncode, 0, r.stderr)
            return {"work": in_work.exists(), "default": in_default.exists()}

    def test_run_with_empty_value_leaves_old_state_file_in_working_directory(self):
        # The pruned file in the default directory proves that the prune ran.
        for value in ("", "  "):
            with self.subTest(value=value):
                remain = self.run_hook_with_old_state_files(value)
                self.assertEqual(remain, {"work": True, "default": False})

    def test_run_with_explicit_working_directory_prunes_it_and_not_the_default(self):
        remain = self.run_hook_with_old_state_files(".")
        self.assertEqual(remain, {"work": False, "default": True})

    def test_run_with_tilde_value_prunes_the_directory_below_home(self):
        remain = self.run_hook_with_old_state_files("~/.claude/cache/gateguard")
        self.assertEqual(remain, {"work": True, "default": False})


if __name__ == "__main__":
    unittest.main()
