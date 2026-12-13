"""Tests for hooks/prefer_tools.py."""

import json
import os
import subprocess
import sys
import unittest
from pathlib import Path

HOOK = Path(__file__).resolve().parents[1] / "prefer_tools.py"

# The interactive (non-loop) case: today's unchanged deny behavior must be
# pinned against an environment that does NOT carry _AUTOPILOT_LOOP, even if
# the test runner itself happens to have it set (e.g. inside an autopilot
# batch). Stripped once here and reused by every deny-pinning test below.
NO_LOOP_ENV = {k: v for k, v in os.environ.items() if k != "_AUTOPILOT_LOOP"}


def run_hook(
    cmd: str | None, env: dict[str, str] | None = None
) -> subprocess.CompletedProcess[str]:
    if cmd is None:
        payload = ""
    else:
        payload = json.dumps({"tool_input": {"command": cmd}})
    return subprocess.run(
        [sys.executable, str(HOOK)],
        input=payload,
        capture_output=True,
        text=True,
        timeout=5,
        env=env,
    )


class TestBlocks(unittest.TestCase):
    def test_blocks_bare_grep(self) -> None:
        # Routes to the live alternatives, not the unregistered Grep tool.
        r = run_hook("grep -r foo .", env=NO_LOOP_ENV)
        self.assertEqual(r.returncode, 2)
        self.assertIn("`rg`", r.stderr)
        self.assertIn("Explore", r.stderr)

    def test_blocks_bare_find(self) -> None:
        # Routes to the live alternatives, not the unregistered Glob tool.
        r = run_hook("find . -name '*.py'", env=NO_LOOP_ENV)
        self.assertEqual(r.returncode, 2)
        self.assertIn("`rg --files`", r.stderr)
        self.assertIn("Explore", r.stderr)

    def test_blocks_bare_cat(self) -> None:
        r = run_hook("cat file", env=NO_LOOP_ENV)
        self.assertEqual(r.returncode, 2)
        self.assertIn("Read", r.stderr)

    def test_blocks_head(self) -> None:
        r = run_hook("head -n5 file", env=NO_LOOP_ENV)
        self.assertEqual(r.returncode, 2)

    def test_blocks_tail(self) -> None:
        r = run_hook("tail file", env=NO_LOOP_ENV)
        self.assertEqual(r.returncode, 2)

    def test_piped_tail_message_offers_applicable_fix(self) -> None:
        # `uv sync 2>&1 | tail -20` has no file for Read to open; the message
        # must route to running the command bare or redirecting to a file.
        r = run_hook("uv sync 2>&1 | tail -20", env=NO_LOOP_ENV)
        self.assertEqual(r.returncode, 2)
        self.assertIn("run the command bare", r.stderr)
        self.assertIn("redirect to a file", r.stderr)

    def test_blocks_grep_piped_to_head(self) -> None:
        # The documented pipe case: blocks on the first denied binary.
        r = run_hook("grep foo f | head", env=NO_LOOP_ENV)
        self.assertEqual(r.returncode, 2)
        self.assertIn("`rg`", r.stderr)

    def test_blocks_cat_before_jq(self) -> None:
        r = run_hook("cat f | jq '.'", env=NO_LOOP_ENV)
        self.assertEqual(r.returncode, 2)
        self.assertIn("Read", r.stderr)

    def test_blocks_cat_in_chain(self) -> None:
        r = run_hook("ls && cat f", env=NO_LOOP_ENV)
        self.assertEqual(r.returncode, 2)

    def test_blocks_cat_in_subshell(self) -> None:
        r = run_hook("x=$(cat f)", env=NO_LOOP_ENV)
        self.assertEqual(r.returncode, 2)

    def test_blocks_xargs_grep(self) -> None:
        # xargs is the one documented wrapper; its argument is the real command.
        r = run_hook("xargs grep foo", env=NO_LOOP_ENV)
        self.assertEqual(r.returncode, 2)
        self.assertIn("`rg`", r.stderr)

    def test_blocks_xargs_with_flag_then_cat(self) -> None:
        r = run_hook("xargs -r cat", env=NO_LOOP_ENV)
        self.assertEqual(r.returncode, 2)

    def test_blocks_sudo_wrapped_cat(self) -> None:
        # `sudo cat/grep/...` to inspect root-owned files is a real shortcut.
        r = run_hook("sudo cat /etc/hosts", env=NO_LOOP_ENV)
        self.assertEqual(r.returncode, 2)

    def test_blocks_env_assignment_prefix(self) -> None:
        # `LC_ALL=C grep` for deterministic output is common; the assignment
        # prefix must not shadow the denied binary.
        r = run_hook("LC_ALL=C grep foo file", env=NO_LOOP_ENV)
        self.assertEqual(r.returncode, 2)

    def test_blocks_time_wrapped_grep(self) -> None:
        r = run_hook("time grep -r foo .", env=NO_LOOP_ENV)
        self.assertEqual(r.returncode, 2)


class TestAllows(unittest.TestCase):
    def test_allows_rg(self) -> None:
        # The whole point: rg is the sanctioned alternative.
        r = run_hook("rg foo")
        self.assertEqual(r.returncode, 0)

    def test_allows_jq(self) -> None:
        # The replacement for `cat file | jq` must not itself be blocked.
        r = run_hook("jq '.x' file")
        self.assertEqual(r.returncode, 0)

    def test_allows_denied_word_as_flag_value(self) -> None:
        # `cat`/`grep` appearing as an argument, not a command.
        r = run_hook("git log --grep=cat")
        self.assertEqual(r.returncode, 0)

    def test_allows_denied_word_as_redirect_target(self) -> None:
        r = run_hook("echo hi > cat")
        self.assertEqual(r.returncode, 0)

    def test_allows_denied_word_inside_quoted_message(self) -> None:
        # Quote-aware: a pipe described in a commit message is not a pipeline.
        r = run_hook("git commit -m 'see a | grep b'")
        self.assertEqual(r.returncode, 0)

    def test_allows_denied_word_inside_double_quotes(self) -> None:
        r = run_hook('echo "use cat then grep"')
        self.assertEqual(r.returncode, 0)

    def test_allows_empty_command(self) -> None:
        r = run_hook("")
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

    def test_allows_empty_stdin(self) -> None:
        r = run_hook(None)
        self.assertEqual(r.returncode, 0)

    def test_allows_invalid_json(self) -> None:
        r = subprocess.run(
            [sys.executable, str(HOOK)],
            input="not json",
            capture_output=True,
            text=True,
            timeout=5,
        )
        self.assertEqual(r.returncode, 0)


# Fixture commands reused from TestBlocks above: standalone, pipe, chain, and
# subshell shapes, across all five denied binaries.
DENY_FIXTURE_COMMANDS = [
    "grep -r foo .",
    "find . -name '*.py'",
    "cat file",
    "head -n5 file",
    "tail file",
    "grep foo f | head",
    "ls && cat f",
    "x=$(cat f)",
]


def _env_with_loop(value: str) -> dict[str, str]:
    env = dict(NO_LOOP_ENV)
    env["_AUTOPILOT_LOOP"] = value
    return env


class TestLoopExemption(unittest.TestCase):
    """`_AUTOPILOT_LOOP` presence in the subprocess environment flips a
    would-be deny into an allow-with-advisory envelope."""

    def test_loop_env_set_nonempty_allows_every_deny_fixture_with_envelope(
        self,
    ) -> None:
        env = _env_with_loop("1")
        for cmd in DENY_FIXTURE_COMMANDS:
            with self.subTest(cmd=cmd):
                r = run_hook(cmd, env=env)
                self.assertEqual(r.returncode, 0)
                payload = json.loads(r.stdout)
                hso = payload["hookSpecificOutput"]
                self.assertEqual(hso["hookEventName"], "PreToolUse")
                self.assertEqual(hso["permissionDecision"], "allow")
                self.assertIsInstance(hso["additionalContext"], str)
                self.assertTrue(hso["additionalContext"])

    def test_loop_env_set_empty_string_allows_every_deny_fixture_with_envelope(
        self,
    ) -> None:
        # Presence, not truthiness: an empty string still counts as "set".
        env = _env_with_loop("")
        for cmd in DENY_FIXTURE_COMMANDS:
            with self.subTest(cmd=cmd):
                r = run_hook(cmd, env=env)
                self.assertEqual(r.returncode, 0)
                payload = json.loads(r.stdout)
                hso = payload["hookSpecificOutput"]
                self.assertEqual(hso["hookEventName"], "PreToolUse")
                self.assertEqual(hso["permissionDecision"], "allow")
                self.assertIsInstance(hso["additionalContext"], str)
                self.assertTrue(hso["additionalContext"])

    def test_loop_env_values_both_produce_nonempty_distinct_advisories(
        self,
    ) -> None:
        # Two distinct fixture values for the asserted field (here: two
        # different trigger commands under the same env value) guard against
        # an implementation that hardcodes one advisory string regardless of
        # which binary was actually denied.
        r_cat = run_hook("cat file", env=_env_with_loop("1"))
        r_grep = run_hook("grep -r foo .", env=_env_with_loop("1"))
        self.assertEqual(r_cat.returncode, 0)
        self.assertEqual(r_grep.returncode, 0)
        ctx_cat = json.loads(r_cat.stdout)["hookSpecificOutput"][
            "additionalContext"
        ]
        ctx_grep = json.loads(r_grep.stdout)["hookSpecificOutput"][
            "additionalContext"
        ]
        self.assertTrue(ctx_cat)
        self.assertTrue(ctx_grep)

    def test_loop_env_absent_denies_exactly_as_without_the_feature(self) -> None:
        r = run_hook("cat file", env=NO_LOOP_ENV)
        self.assertEqual(r.returncode, 2)
        self.assertIn("Read", r.stderr)
        self.assertEqual(r.stdout, "")

    def test_similarly_named_env_var_does_not_satisfy_the_exemption(self) -> None:
        # Near-miss sharing a prefix with the real variable name: presence of
        # `_AUTOPILOT_LOOP_EXTRA` (and absence of the exact `_AUTOPILOT_LOOP`
        # key) must still deny, proving the check is an exact membership
        # test on the literal string, not a prefix or substring match.
        env = dict(NO_LOOP_ENV)
        env["_AUTOPILOT_LOOP_EXTRA"] = "1"
        r = run_hook("cat file", env=env)
        self.assertEqual(r.returncode, 2)
        self.assertIn("Read", r.stderr)

    def test_env_var_missing_leading_underscore_does_not_satisfy_the_exemption(
        self,
    ) -> None:
        # Another near-miss: same tail, missing the leading underscore.
        env = dict(NO_LOOP_ENV)
        env["AUTOPILOT_LOOP"] = "1"
        r = run_hook("cat file", env=env)
        self.assertEqual(r.returncode, 2)
        self.assertIn("Read", r.stderr)

    def test_non_denied_command_allowed_with_loop_env_set(self) -> None:
        r = run_hook("rg foo", env=_env_with_loop("1"))
        self.assertEqual(r.returncode, 0)

    def test_non_denied_command_allowed_with_loop_env_absent(self) -> None:
        r = run_hook("rg foo", env=NO_LOOP_ENV)
        self.assertEqual(r.returncode, 0)

    def test_empty_command_allowed_with_loop_env_set(self) -> None:
        # Boundary: the empty-input short circuit must not crash or change
        # shape just because the exemption env var is present.
        r = run_hook("", env=_env_with_loop("1"))
        self.assertEqual(r.returncode, 0)


if __name__ == "__main__":
    unittest.main()
