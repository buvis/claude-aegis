"""Tests for the eval branch of hooks/gateguard_fact_force.py Bash gating.

Sibling of test_gateguard_fact_force.py, split out to keep both files under
the 800-line limit. Shares fixtures from that module.
"""

import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from test_gateguard_fact_force import GateGuardTestCase, HOOK


class TestEvalDestructive(GateGuardTestCase):
    @staticmethod
    def bash(command, session="b"):
        return {"tool_name": "Bash", "tool_input": {"command": command}, "session_id": session}

    def test_eval_destructive_payload_denies(self):
        # The destructive command is INSIDE the eval quoted argument.
        r_rm = self.run_hook(self.bash('eval "rm -rf /"', session="ev1"))
        self.assertDenied(r_rm, contains=["rollback"])
        r_reset = self.run_hook(self.bash("eval 'git reset --hard'", session="ev2"))
        self.assertDenied(r_reset, contains=["rollback"])

    def test_eval_checkout_force_payload_denies(self):
        r = self.run_hook(self.bash("eval 'git checkout -f'", session="ev3"))
        self.assertDenied(r, contains=["rollback"])

    def test_eval_benign_payload_allows(self):
        self.assertAllowed(self.run_hook(self.bash('eval "echo hi"', session="ev4")))
        # Near miss in the same eval shape: a checkout that discards nothing.
        self.assertAllowed(self.run_hook(self.bash('eval "git checkout feature"', session="ev5")))

    def test_deeply_nested_eval_does_not_crash(self):
        # 8 layers of eval "..." around a destructive command. Each layer
        # double-escapes the previous one, so depth must stay small (see
        # test_deeply_nested_bash_dash_c_does_not_crash). Asserts both that the
        # hook survives the recursion AND that it still denies at the bottom -
        # a hook that simply stopped recursing into eval would also "not
        # crash" while leaving the payload ungated.
        command = "rm -rf /"
        for _ in range(8):
            escaped = command.replace("\\", "\\\\").replace('"', '\\"')
            command = f'eval "{escaped}"'
        r = subprocess.run(
            [sys.executable, str(HOOK)],
            input=json.dumps(self.bash(command, session="ev6")),
            capture_output=True,
            text=True,
            timeout=5,
            env=self._env(),
        )
        self.assertEqual(r.returncode, 0, f"hook crashed (non-zero exit): stderr={r.stderr!r}")
        self.assertEqual(r.stderr, "", f"traceback on stderr: {r.stderr!r}")
        self.assertDenied(r, contains=["rollback"])

    def _run_timed(self, command, session):
        return subprocess.run(
            [sys.executable, str(HOOK)],
            input=json.dumps(self.bash(command, session=session)),
            capture_output=True,
            text=True,
            timeout=5,
            env=self._env(),
        )

    def test_eval_chain_is_scanned_once_per_word_not_per_path(self):
        # 24 `eval` words: a scan that re-enters every suffix from every
        # earlier `eval` takes 2^24 passes and outlives the hook timeout.
        r = self._run_timed("eval " * 24 + "echo hi", "ev8")
        self.assertEqual(r.stderr, "")
        self.assertAllowed(r)
        # Quoted, so the flat scan of the command text cannot see it: only the
        # scan of the unpacked payloads can deny this.
        r = self._run_timed("eval " * 24 + "'rm -rf build'", "ev9")
        self.assertDenied(r, contains=["rollback"])

    def test_eval_chain_past_the_payload_bound_is_gated(self):
        # Too deep to analyze: the gate asks for facts, with exit 0 and no
        # traceback, and does not parse without bound. 65 `eval` words hold
        # 65 distinct payloads, one more than the bound.
        for words in (65, 100, 3000):
            with self.subTest(words=words):
                r = self._run_timed("eval " * words + "echo hi", f"ev10-{words}")
                self.assertEqual(r.returncode, 0)
                self.assertEqual(r.stderr, "")
                self.assertDenied(r, contains=["rollback"])

    def test_payload_bound_counts_distinct_payloads_only(self):
        # 64 `eval` words hold 64 distinct payloads: at the bound, not past it.
        self.assertAllowed(self._run_timed("eval " * 64 + "echo hi", "ev11"))
        # The same payload 80 times is one payload.
        self.assertAllowed(self._run_timed(" ; ".join(["sh -c 'echo x'"] * 80), "ev12"))

    def test_repeated_payloads_do_not_hide_a_later_destructive_one(self):
        # 70 copies of a benign payload, then a destructive one, in one body.
        body = "sh -c A ; " * 70 + "sh -c 'rm -rf /'"
        r = self._run_timed("sh -c " + json.dumps(body), "ev13")
        self.assertDenied(r, contains=["rollback"])

    def test_eval_multi_arg_search_pattern_denies(self):
        # Real `eval` concatenates its arguments with a plain space and
        # re-parses the result as a brand-new command line - the quoting
        # around "rm -rf" is already gone by the time eval receives its
        # arguments (the shell's first pass removed it), so eval's own
        # re-parse never sees it as one quoted word either; "rm -rf" lands
        # in the re-parsed command text exactly like it would if the user
        # had typed `grep rm -rf x` directly (no quotes), which this hook
        # already denies (see TestDestructiveBash). This replaces the old
        # test_eval_quoted_search_pattern_allows, which asserted the
        # opposite on the mistaken assumption that eval preserves each
        # argument's original quoting on re-execution - it does not, and
        # that assumption was the root cause of the eval space-join bypass
        # this task closes.
        r = self.run_hook(self.bash('eval grep "rm -rf" x', session="ev7"))
        self.assertDenied(r)
