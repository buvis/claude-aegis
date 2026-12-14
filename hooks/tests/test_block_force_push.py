"""Tests for hooks/block_force_push.py."""

import json
import subprocess
import sys
import unittest
from pathlib import Path

HOOK = Path(__file__).resolve().parents[1] / "block_force_push.py"
sys.path.insert(0, str(HOOK.parent))

import block_force_push


def run_hook(cmd: str) -> subprocess.CompletedProcess[str]:
    payload = json.dumps({"tool_input": {"command": cmd}})
    return subprocess.run(
        [sys.executable, str(HOOK)],
        input=payload,
        capture_output=True,
        text=True,
        timeout=5,
    )


class TestBlocks(unittest.TestCase):
    def test_blocks_long_force(self) -> None:
        r = run_hook("git push --force")
        self.assertEqual(r.returncode, 2)
        self.assertIn("BLOCKED", r.stderr)
        self.assertIn("force push", r.stderr)

    def test_blocks_short_force(self) -> None:
        r = run_hook("git push -f origin master")
        self.assertEqual(r.returncode, 2)

    def test_blocks_force_with_lease(self) -> None:
        r = run_hook("git push --force-with-lease")
        self.assertEqual(r.returncode, 2)

    def test_blocks_force_with_lease_value(self) -> None:
        r = run_hook("git push --force-with-lease=origin/master")
        self.assertEqual(r.returncode, 2)

    def test_blocks_bundled_short_flags(self) -> None:
        r = run_hook("git push -fu origin master")
        self.assertEqual(r.returncode, 2)

    def test_blocks_plus_refspec(self) -> None:
        r = run_hook("git push origin +master")
        self.assertEqual(r.returncode, 2)

    def test_blocks_plus_refspec_with_colon(self) -> None:
        r = run_hook("git push origin +HEAD:master")
        self.assertEqual(r.returncode, 2)

    def test_blocks_with_git_level_option(self) -> None:
        r = run_hook("git -c foo=bar push --force")
        self.assertEqual(r.returncode, 2)

    def test_blocks_bare_repo_form(self) -> None:
        r = run_hook("git --git-dir=/x --work-tree=/y push --force")
        self.assertEqual(r.returncode, 2)

    def test_blocks_when_chained(self) -> None:
        r = run_hook("git add -A && git push --force")
        self.assertEqual(r.returncode, 2)

    def test_blocks_git_invoked_by_path(self) -> None:
        # An absolute/relative path to git must not slip past the token check.
        r = run_hook("/usr/bin/git push --force origin master")
        self.assertEqual(r.returncode, 2)

    def test_block_message_points_to_bang_prefix(self) -> None:
        r = run_hook("git push --force")
        self.assertIn("!", r.stderr)


class TestAllows(unittest.TestCase):
    def test_allows_plain_push(self) -> None:
        r = run_hook("git push origin master")
        self.assertEqual(r.returncode, 0)

    def test_allows_bare_push(self) -> None:
        r = run_hook("git push")
        self.assertEqual(r.returncode, 0)

    def test_allows_set_upstream(self) -> None:
        # -u must not be mistaken for a force flag.
        r = run_hook("git push -u origin master")
        self.assertEqual(r.returncode, 0)

    def test_allows_force_inside_commit_message(self) -> None:
        # The force flag lives inside a quoted message, not as a bare token.
        r = run_hook('git commit -m "feat: guard git push --force"')
        self.assertEqual(r.returncode, 0)

    def test_allows_force_fetch(self) -> None:
        # Force applies to fetch, not push - no remote history is rewritten.
        r = run_hook("git fetch --force")
        self.assertEqual(r.returncode, 0)

    def test_allows_force_in_separate_segment(self) -> None:
        r = run_hook("git push origin master && echo --force")
        self.assertEqual(r.returncode, 0)

    def test_allows_unrelated_command(self) -> None:
        r = run_hook("ls -la")
        self.assertEqual(r.returncode, 0)

    def test_allows_trailing_comment_mentioning_force(self) -> None:
        # A shell comment is stripped; the real command is a plain push.
        r = run_hook("git push origin master # use --force only if rejected")
        self.assertEqual(r.returncode, 0)

    def test_allows_empty_stdin(self) -> None:
        r = subprocess.run(
            [sys.executable, str(HOOK)],
            input="",
            capture_output=True,
            text=True,
            timeout=5,
        )
        self.assertEqual(r.returncode, 0)

    def test_allows_missing_command_field(self) -> None:
        r = subprocess.run(
            [sys.executable, str(HOOK)],
            input=json.dumps({"tool_input": {}}),
            capture_output=True,
            text=True,
            timeout=5,
        )
        self.assertEqual(r.returncode, 0)


def subprocess_result(payload: dict) -> tuple[int, str, str]:
    r = subprocess.run(
        [sys.executable, str(HOOK)],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        timeout=5,
    )
    return r.returncode, r.stdout, r.stderr


def tool_payload(cmd: str) -> dict:
    return {"tool_name": "Bash", "tool_input": {"command": cmd}}


ALLOW_COMMANDS = [
    "git push origin master",
    "git fetch --force",
]
BLOCK_COMMANDS = [
    "git push --force",
    "git push --force-with-lease=origin/master",
]
EDGE_PAYLOADS = [
    {},
    {"tool_input": {}},
    {"tool_input": {"command": ""}},
]


class TestRunParity(unittest.TestCase):
    """run(payload) must match the subprocess path byte for byte."""

    def assert_parity(self, payloads: list[dict]) -> set[int]:
        codes = set()
        for payload in payloads:
            with self.subTest(payload=payload):
                expected = subprocess_result(payload)
                actual = block_force_push.run(payload)
                self.assertEqual(actual, expected)
                codes.add(expected[0])
        return codes

    def test_run_matches_subprocess_for_allowed_payloads(self) -> None:
        codes = self.assert_parity([tool_payload(c) for c in ALLOW_COMMANDS])
        self.assertEqual(codes, {0})

    def test_run_matches_subprocess_for_blocked_payloads(self) -> None:
        codes = self.assert_parity([tool_payload(c) for c in BLOCK_COMMANDS])
        self.assertEqual(codes, {2})

    def test_run_matches_subprocess_for_empty_and_missing_command(self) -> None:
        codes = self.assert_parity(EDGE_PAYLOADS)
        self.assertEqual(codes, {0})

    def test_run_denies_force_push_with_exit_2_and_reason_on_stderr(self) -> None:
        code, out, err = block_force_push.run(tool_payload("git push --force"))
        self.assertEqual(code, 2)
        self.assertEqual(out, "")
        self.assertIn("BLOCKED", err)
        self.assertIn("force push", err)

    def test_run_allows_plain_push_with_empty_stdout_and_stderr(self) -> None:
        code, out, err = block_force_push.run(tool_payload("git push origin master"))
        self.assertEqual(code, 0)
        self.assertEqual(out, "")
        self.assertEqual(err, "")

    def test_run_allows_force_fetch_while_force_push_is_blocked(self) -> None:
        # Near miss: shares the "--force" token but must not be denied.
        self.assertEqual(block_force_push.run(tool_payload("git fetch --force"))[0], 0)
        self.assertEqual(block_force_push.run(tool_payload("git push --force"))[0], 2)


if __name__ == "__main__":
    unittest.main()
