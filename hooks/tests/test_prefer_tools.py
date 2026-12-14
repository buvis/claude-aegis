"""Tests for hooks/prefer_tools.py."""

import json
import os
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

HOOK = Path(__file__).resolve().parents[1] / "prefer_tools.py"
sys.path.insert(0, str(HOOK.parent))

import prefer_tools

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
        # `uv sync 2>&1 | tail -20` has no file for Read to open: tail reads
        # the pipe, so the stream-aware rule now allows it outright.
        r = run_hook("uv sync 2>&1 | tail -20", env=NO_LOOP_ENV)
        self.assertEqual(r.returncode, 0)
        self.assertEqual(r.stdout, "")
        self.assertEqual(r.stderr, "")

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

    def test_dry_run_previews_block_without_blocking(self) -> None:
        env = dict(NO_LOOP_ENV)
        env["BUVIS_HOOK_DRY_RUN"] = "1"
        r = run_hook("cat file", env=env)
        self.assertEqual(r.returncode, 0)
        self.assertIn("[DryRun] prefer_tools would block:", r.stderr)
        self.assertIn("tool=Bash", r.stderr)
        self.assertIn("target=cat file", r.stderr)


class TestAllows(unittest.TestCase):
    def test_allows_rg(self) -> None:
        # The whole point: rg is the sanctioned alternative. Run without the
        # loop variable, so this pins the interactive allow (plain exit 0,
        # nothing on stdout) even inside an autopilot batch.
        r = run_hook("rg foo", env=NO_LOOP_ENV)
        self.assertEqual(r.returncode, 0)
        self.assertEqual(r.stdout, "")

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

    def _assert_allows_every_deny_fixture_with_envelope(
        self, loop_value: str
    ) -> None:
        env = _env_with_loop(loop_value)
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

    def test_loop_env_set_nonempty_allows_every_deny_fixture_with_envelope(
        self,
    ) -> None:
        self._assert_allows_every_deny_fixture_with_envelope("1")

    def test_loop_env_set_empty_string_allows_every_deny_fixture_with_envelope(
        self,
    ) -> None:
        # Presence, not truthiness: an empty string still counts as "set".
        self._assert_allows_every_deny_fixture_with_envelope("")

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
        self.assertIn("cat", ctx_cat)
        self.assertIn("grep", ctx_grep)
        self.assertNotEqual(ctx_cat, ctx_grep)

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

    def test_loop_advisory_names_the_first_denied_binary_only(self) -> None:
        # One advisory for each command: a later denied segment adds none.
        r = run_hook("cat a | grep b", env=_env_with_loop("1"))
        self.assertEqual(r.returncode, 0)
        self.assertEqual(
            json.loads(r.stdout)["hookSpecificOutput"]["additionalContext"],
            "Loop mode: allowed bash `cat` (would be blocked interactively). "
            "Use the Read tool, or pass the filename straight to the next tool "
            "(e.g. `jq '...' file`).",
        )

    def test_empty_command_allowed_with_loop_env_set(self) -> None:
        # Boundary: the empty-input short circuit must not crash or change
        # shape just because the exemption env var is present.
        r = run_hook("", env=_env_with_loop("1"))
        self.assertEqual(r.returncode, 0)


class TestStreamHeadTailAllows(unittest.TestCase):
    """`head`/`tail` reading a pipe (right after `|`, no file operand) is a
    plain allow: exit 0, empty stdout, no advisory."""

    def _assert_plain_allow(self, cmd: str) -> None:
        r = run_hook(cmd, env=NO_LOOP_ENV)
        self.assertEqual(r.returncode, 0, msg=r.stderr)
        self.assertEqual(r.stdout, "")
        self.assertEqual(r.stderr, "")

    def test_allows_tail_on_piped_command_output(self) -> None:
        for cmd in ["cargo test | tail -20", "cmd | tail -5", "foo | tail -5"]:
            with self.subTest(cmd=cmd):
                self._assert_plain_allow(cmd)

    def test_allows_head_on_piped_command_output(self) -> None:
        for cmd in ["some-cmd | head -5", "cmd | head -c 100"]:
            with self.subTest(cmd=cmd):
                self._assert_plain_allow(cmd)

    def test_allows_every_count_flag_form_after_pipe(self) -> None:
        flags = ["-n20", "-n 20", "--lines=20", "-20", "-c 100"]
        for binary in ["tail", "head"]:
            for flag in flags:
                cmd = f"cmd | {binary} {flag}"
                with self.subTest(cmd=cmd):
                    self._assert_plain_allow(cmd)

    def test_allows_bare_tail_after_pipe_with_no_operand(self) -> None:
        self._assert_plain_allow("cmd | tail")

    def test_allows_bare_double_dash_with_nothing_after(self) -> None:
        self._assert_plain_allow("cmd | tail --")

    def test_allows_wrapper_between_pipe_and_tail(self) -> None:
        self._assert_plain_allow("cmd | sudo tail -n 20")

    def test_allows_stream_with_unlisted_producer_count_and_spacing(self) -> None:
        # Producers, counts, and spacing used nowhere else in this file, so a
        # whitelist of fixture strings cannot pass.
        for cmd in [
            "make build | tail -37",
            "npm test |  head  -n 3",
            "pytest -x --maxfail=2 | tail --lines=113",
            "docker compose logs web | head -c 4096",
        ]:
            with self.subTest(cmd=cmd):
                self._assert_plain_allow(cmd)

    def test_allows_stream_tail_nested_inside_substitution(self) -> None:
        # tail still reads the pipe inside `$(...)`, with no file operand.
        self._assert_plain_allow("x=$(cargo test | tail -5)")

    def test_allows_quoted_numeric_count_after_pipe(self) -> None:
        # A quoted count is not a file operand; quotes alone must not deny.
        self._assert_plain_allow('cmd | tail -n "20"')

    def test_allows_stderr_redirect_before_pipe(self) -> None:
        # `2>&1` belongs to the producer; head/tail still reads the pipe.
        for cmd in ["cmd 2>&1 | tail -20", "make check 2>&1 | head -n 40"]:
            with self.subTest(cmd=cmd):
                self._assert_plain_allow(cmd)

    def test_allows_plus_offset_count_forms_after_pipe(self) -> None:
        # `+N` trims from the start instead of the end; still just a count.
        for cmd in [
            "cmd | tail -n +2",
            "cmd | tail -c +5",
            "cmd | tail --lines +2",
            # The same counts glued to the flag.
            "cmd | tail -n+2",
            "cmd | tail -c+5",
            "cmd | tail --lines=+2",
            "cmd | tail --bytes=+5",
        ]:
            with self.subTest(cmd=cmd):
                self._assert_plain_allow(cmd)

    def test_allows_stdout_redirect_token_after_count_flag(self) -> None:
        # The redirect targets tail/head's own stdout, not a file operand to
        # read, so it must not turn the stream-consumer case into a deny.
        for cmd in [
            "cmd | tail -5 2>/dev/null",
            "cmd | tail -5 1>&2",
            "cmd | tail -5 > out.txt",
        ]:
            with self.subTest(cmd=cmd):
                self._assert_plain_allow(cmd)

    def test_stream_allow_emits_no_advisory_in_loop_mode(self) -> None:
        # An allowed stream tail is not a would-be deny, so loop mode must not
        # wrap it in an advisory envelope; a file tail in loop mode still is.
        for value in ["1", ""]:
            with self.subTest(loop_value=value):
                env = _env_with_loop(value)
                r = run_hook("cargo test | tail -20", env=env)
                self.assertEqual(r.returncode, 0)
                self.assertEqual(r.stdout, "")
                r_file = run_hook("cmd | tail -20 file.log", env=env)
                self.assertEqual(r_file.returncode, 0)
                hso = json.loads(r_file.stdout)["hookSpecificOutput"]
                self.assertEqual(hso["permissionDecision"], "allow")
                self.assertIn("tail", hso["additionalContext"])


class TestStreamHeadTailDenies(unittest.TestCase):
    """`head`/`tail` that reads a file, follows a log, or sits behind a
    non-pipe separator stays denied."""

    def _assert_denied(self, cmd: str) -> None:
        r = run_hook(cmd, env=NO_LOOP_ENV)
        self.assertEqual(r.returncode, 2, msg=f"{cmd!r} was not denied")
        self.assertEqual(r.stdout, "")
        self.assertTrue(r.stderr)

    def test_denies_head_and_tail_on_a_file(self) -> None:
        for cmd in ["tail -100 file.log", "head file", "tail -100 file.log | rg x"]:
            with self.subTest(cmd=cmd):
                self._assert_denied(cmd)

    def test_denies_follow_mode_in_and_out_of_pipe(self) -> None:
        for cmd in [
            "tail -f log",
            "cmd | tail -f log",
            "cmd | tail -F log",
            "cmd | tail --follow=name log",
        ]:
            with self.subTest(cmd=cmd):
                self._assert_denied(cmd)

    def test_denies_file_operand_after_pipe(self) -> None:
        for cmd in [
            "cmd | tail -20 file.log",
            "cmd | head -5 file.log",
            'cmd | tail -n 20 "file.log"',
            "cmd | tail -n 20 'file.log'",
            # Extensionless, slash-free operands: no dot or slash to key on.
            "cmd | tail -20 mylog",
            "cmd | head -5 README",
        ]:
            with self.subTest(cmd=cmd):
                self._assert_denied(cmd)

    def test_piped_tail_with_file_operand_routes_to_read(self) -> None:
        r = run_hook("cmd | tail -20 file.log", env=NO_LOOP_ENV)
        self.assertEqual(r.returncode, 2)
        self.assertIn("Read", r.stderr)
        self.assertIn("tail", r.stderr)

    def test_denies_operand_after_double_dash(self) -> None:
        # After `--`, even an option-shaped token is a literal file operand.
        for cmd in ["cmd | tail -- file", "cmd | tail -- -20"]:
            with self.subTest(cmd=cmd):
                self._assert_denied(cmd)

    def test_denies_tail_behind_non_pipe_separator(self) -> None:
        for cmd in [
            "cargo test && tail f.log",
            "cargo test && tail out.log",
            "echo $(tail f.log)",
            "cargo test; tail out.log",
            "cargo test || tail out.log",
            "cargo test; `tail out.log`",
            # No operand at all, or an extensionless one.
            "cargo test && tail -20",
            "cargo test; head -5 README",
            # An earlier, unrelated pipe must not count as tail's separator.
            "ls | wc && tail -20 out",
            "ls | wc; head -n 3",
        ]:
            with self.subTest(cmd=cmd):
                self._assert_denied(cmd)

    def test_denies_input_redirect_operand_after_pipe(self) -> None:
        # `<` makes head/tail read a file, not the pipe.
        for cmd in ["cmd | tail -20 < file.log", "cmd | head <log"]:
            with self.subTest(cmd=cmd):
                self._assert_denied(cmd)

    def test_denies_input_redirect_glued_to_an_output_redirect(self) -> None:
        # An output redirect must not hide the input redirect next to it.
        for cmd in [
            "echo hi | tail -5 2>/dev/null<file.log",
            "echo hi | tail -5 >out<file.log",
            "echo hi | tail -5 > out<file.log",
            "echo hi | head -n 3 2>&1<notes",
        ]:
            with self.subTest(cmd=cmd):
                self._assert_denied(cmd)

    def test_denies_count_from_command_substitution(self) -> None:
        for cmd in ['cmd | tail -n "$(cat file)"', "cmd | tail -n $(cat file)"]:
            with self.subTest(cmd=cmd):
                self._assert_denied(cmd)

    def test_denies_operand_supplied_by_adjacent_substitution(self) -> None:
        # The real operand comes from an unchecked `$(...)` segment.
        for cmd in [
            "foo | tail $(echo /etc/passwd)",
            "foo | tail -n $(cat count_file)",
            "foo | tail `echo /etc/passwd`",
        ]:
            with self.subTest(cmd=cmd):
                self._assert_denied(cmd)


class TestGrepPipeMessage(unittest.TestCase):
    def test_piped_grep_message_names_file_and_stream_forms(self) -> None:
        # Three different stream producers: the message must not be keyed to one.
        for cmd in ["ps aux | grep foo", "git log | grep fix", "cargo test | grep FAIL"]:
            with self.subTest(cmd=cmd):
                r = run_hook(cmd, env=NO_LOOP_ENV)
                self.assertEqual(r.returncode, 2)
                self.assertIn("rg <pattern> <path>", r.stderr)
                self.assertIn("cmd | rg <pattern>", r.stderr)

    def test_piped_grep_message_does_not_name_grep_tool(self) -> None:
        # The native Grep tool is unregistered; the deny message must route to
        # the live alternative without naming the unavailable tool.
        r = run_hook("cmd | grep foo", env=NO_LOOP_ENV)
        self.assertEqual(r.returncode, 2)
        self.assertNotIn("grep tool", r.stderr.lower())


class TestQuotedEnvAndWrapperFlagDenial(unittest.TestCase):
    """A quoted value containing a space must not hide the denied binary
    behind an env assignment or a wrapper flag."""

    def test_denies_cat_behind_quoted_env_assignment_with_space(self) -> None:
        r = run_hook('FOO="a b" cat f', env=NO_LOOP_ENV)
        self.assertEqual(r.returncode, 2)
        self.assertIn("Read", r.stderr)

    def test_denies_cat_behind_sudo_quoted_flag_value_with_space(self) -> None:
        r = run_hook('sudo -u "a b" cat f', env=NO_LOOP_ENV)
        self.assertEqual(r.returncode, 2)
        self.assertIn("Read", r.stderr)

    def test_allows_rg_behind_quoted_env_assignment_without_space(self) -> None:
        # Near-miss, same shape (quoted env assignment) but no denied binary
        # and no embedded space: must still allow.
        r = run_hook('FOO="bar" rg pattern', env=NO_LOOP_ENV)
        self.assertEqual(r.returncode, 0)


class TestXargsStreamLaundering(unittest.TestCase):
    """`xargs` turns piped-in names into file operands for head/tail, so the
    stream-consumer exception must not apply when xargs is the wrapper."""

    def test_denies_tail_fed_filenames_via_xargs(self) -> None:
        r = run_hook("ls | xargs tail -5", env=NO_LOOP_ENV)
        self.assertEqual(r.returncode, 2)
        self.assertIn("Read", r.stderr)

    def test_denies_head_fed_filenames_via_xargs(self) -> None:
        r = run_hook("ls | xargs head -3", env=NO_LOOP_ENV)
        self.assertEqual(r.returncode, 2)
        self.assertIn("Read", r.stderr)

    def test_allows_sudo_wrapped_tail_after_pipe_unlike_xargs(self) -> None:
        # Near-miss: sudo does not turn stdin into operands, so it keeps the
        # stream-consumer exception that xargs must lose.
        r = run_hook("cmd | sudo tail -n 20", env=NO_LOOP_ENV)
        self.assertEqual(r.returncode, 0)
        self.assertEqual(r.stdout, "")
        self.assertEqual(r.stderr, "")


class TestHookDisable(unittest.TestCase):
    """`BUVIS_DISABLED_HOOKS=prefer_tools` exits 0 with a warning, even on a
    payload that would otherwise block."""

    def test_disabled_hook_allows_otherwise_blocked_grep_with_warning(self) -> None:
        env = dict(NO_LOOP_ENV)
        env["BUVIS_DISABLED_HOOKS"] = "prefer_tools"
        r = run_hook("grep -r foo .", env=env)
        self.assertEqual(r.returncode, 0)
        self.assertIn(
            "[HookDisabled] prefer_tools is disabled via BUVIS_DISABLED_HOOKS",
            r.stderr,
        )


class TestA6ParsingGaps(unittest.TestCase):
    def test_bare_path_cat_blocked(self) -> None:
        # Gap: bare absolute path to the binary.
        r = run_hook("/bin/cat file", env=NO_LOOP_ENV)
        self.assertEqual(r.returncode, 2)

    def test_ampersand_background_blocked(self) -> None:
        # Gap: `&` background separator.
        r = run_hook("sleep 1 & cat file", env=NO_LOOP_ENV)
        self.assertEqual(r.returncode, 2)

    def test_timeout_wrapped_blocked(self) -> None:
        # Gap: `timeout` wrapper.
        r = run_hook("timeout 5 grep pat", env=NO_LOOP_ENV)
        self.assertEqual(r.returncode, 2)

    def test_pipe_stderr_fed_tail_still_reads_the_stream(self) -> None:
        # `|&` pipes stdout+stderr: the tail behind it reads the stream, not a
        # file, so the 00006 stream rule must still allow it.
        r = run_hook("uv sync |& tail -20", env=NO_LOOP_ENV)
        self.assertEqual(r.returncode, 0)

    def test_pipe_stderr_fed_grep_is_still_blocked(self) -> None:
        # The stream exception is head/tail only; `grep` behind `|&` must not
        # slip past the deny.
        r = run_hook("uv sync |& grep error", env=NO_LOOP_ENV)
        self.assertEqual(r.returncode, 2)


def hook_triple(payload: dict, env: dict[str, str]) -> tuple[int, str, str]:
    r = subprocess.run(
        [sys.executable, str(HOOK)],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        timeout=5,
        env=env,
    )
    return r.returncode, r.stdout, r.stderr


def run_in_process(payload: dict, env: dict[str, str]) -> tuple[int, str, str]:
    with mock.patch.dict(os.environ, env, clear=True):
        return prefer_tools.run(payload)


class TestRunParity(unittest.TestCase):
    """run(payload) must match the subprocess path byte for byte."""

    def assert_parity(self, payloads: list[dict], env: dict[str, str]) -> set[int]:
        codes = set()
        for payload in payloads:
            with self.subTest(payload=payload):
                expected = hook_triple(payload, env)
                actual = run_in_process(payload, env)
                self.assertEqual(actual, expected)
                codes.add(expected[0])
        return codes

    def test_run_matches_subprocess_for_allowed_payloads(self) -> None:
        payloads = [
            {"tool_input": {"command": "rg foo"}},
            {"tool_input": {"command": "jq '.x' file"}},
            {"tool_input": {"command": "cmd | tail -20"}},
        ]
        codes = self.assert_parity(payloads, NO_LOOP_ENV)
        self.assertEqual(codes, {0})

    def test_run_matches_subprocess_for_blocked_payloads(self) -> None:
        payloads = [
            {"tool_input": {"command": "cat file"}},
            {"tool_input": {"command": "grep -r foo ."}},
            {"tool_input": {"command": "cmd | tail -20 file.log"}},
        ]
        codes = self.assert_parity(payloads, NO_LOOP_ENV)
        self.assertEqual(codes, {2})

    def test_run_matches_subprocess_for_empty_and_missing_command(self) -> None:
        payloads = [{}, {"tool_input": {}}, {"tool_input": {"command": ""}}]
        codes = self.assert_parity(payloads, NO_LOOP_ENV)
        self.assertEqual(codes, {0})

    def test_run_block_reason_goes_to_stderr_not_stdout(self) -> None:
        code, out, err = run_in_process(
            {"tool_input": {"command": "cat file"}}, NO_LOOP_ENV
        )
        self.assertEqual(code, 2)
        self.assertEqual(out, "")
        self.assertIn("Read", err)

    def test_run_blocks_cat_but_allows_rg_of_same_shape(self) -> None:
        blocked = run_in_process({"tool_input": {"command": "cat file"}}, NO_LOOP_ENV)
        allowed = run_in_process({"tool_input": {"command": "rg file"}}, NO_LOOP_ENV)
        self.assertEqual(blocked[0], 2)
        self.assertEqual(allowed, (0, "", ""))

    def test_run_loop_advisory_envelope_bytes_match_subprocess(self) -> None:
        for loop_value in ["1", ""]:
            env = _env_with_loop(loop_value)
            for cmd in ["cat file", "grep -r foo ."]:
                payload = {"tool_input": {"command": cmd}}
                with self.subTest(loop_value=loop_value, cmd=cmd):
                    expected = hook_triple(payload, env)
                    actual = run_in_process(payload, env)
                    self.assertEqual(actual, expected)
                    self.assertEqual(actual[0], 0)
                    hso = json.loads(actual[1])["hookSpecificOutput"]
                    self.assertEqual(hso["permissionDecision"], "allow")
                    first = cmd.split()[0]
                    expected_advisory = (
                        f"Loop mode: allowed bash `{first}` "
                        f"(would be blocked interactively). {prefer_tools.DENY[first]}"
                    )
                    self.assertEqual(hso["additionalContext"], expected_advisory)

    def test_run_loop_advisory_names_the_denied_binary_per_command(self) -> None:
        env = _env_with_loop("1")
        cat_out = run_in_process({"tool_input": {"command": "cat file"}}, env)[1]
        grep_out = run_in_process({"tool_input": {"command": "grep -r foo ."}}, env)[1]
        cat_ctx = json.loads(cat_out)["hookSpecificOutput"]["additionalContext"]
        grep_ctx = json.loads(grep_out)["hookSpecificOutput"]["additionalContext"]
        self.assertIn("cat", cat_ctx)
        self.assertIn("grep", grep_ctx)
        self.assertNotEqual(cat_ctx, grep_ctx)


if __name__ == "__main__":
    unittest.main()
