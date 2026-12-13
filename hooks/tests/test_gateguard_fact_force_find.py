"""Tests for the find-delete branch of hooks/gateguard_fact_force.py Bash gating.

Sibling of test_gateguard_fact_force.py, split out to keep both files under
the 800-line limit. Shares fixtures from that module.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from test_gateguard_fact_force import GateGuardTestCase


class TestFindDelete(GateGuardTestCase):
    @staticmethod
    def bash(command, session="b"):
        return {"tool_name": "Bash", "tool_input": {"command": command}, "session_id": session}

    def test_find_delete_denies(self):
        r = self.run_hook(self.bash("find . -delete", session="fd1"))
        self.assertDenied(r, contains=["Destructive command detected", "rollback"])

    def test_find_with_name_and_delete_denies(self):
        r = self.run_hook(self.bash("find /tmp/x -name '*.log' -delete", session="fd2"))
        self.assertDenied(r, contains=["Destructive command detected", "rollback"])

    def test_find_without_delete_allows(self):
        self.assertAllowed(self.run_hook(self.bash("find . -name '*.tmp'", session="fd3")))

    def test_quoted_find_delete_text_allows(self):
        # The destructive-looking text is inside a quoted grep pattern, not a
        # command being run.
        self.assertAllowed(self.run_hook(self.bash("grep 'find . -delete'", session="fd4")))

    def test_cross_segment_delete_flag_allows(self):
        # "-delete" here is part of a different command's flag name
        # (rm -delete-log), in a segment separate from the find invocation.
        # It must not be mistaken for a -delete flag on `find`.
        self.assertAllowed(self.run_hook(self.bash("find . ; rm -delete-log", session="fd5")))

    def test_mixed_destructive_family_spot_check(self):
        # Regression spot-check: existing deny/allow families keep working
        # alongside the new find-delete fragment.
        deny_cmds = ['eval "rm -rf /"', "eval 'git reset --hard'", "find . -delete"]
        for i, cmd in enumerate(deny_cmds):
            with self.subTest(cmd=cmd):
                r = self.run_hook(self.bash(cmd, session=f"fdm{i}"))
                self.assertDenied(r, contains=["rollback"])

        allow_cmds = ['eval "echo hi"', "find . -name '*.tmp'"]
        for i, cmd in enumerate(allow_cmds):
            with self.subTest(cmd=cmd):
                r = self.run_hook(self.bash(cmd, session=f"fdma{i}"))
                self.assertAllowed(r)
