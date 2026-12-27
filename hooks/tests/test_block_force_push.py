"""Tests for hooks/block_force_push.py."""

import json
import subprocess
import sys
import unittest
from pathlib import Path

HOOK = Path(__file__).resolve().parents[1] / "block_force_push.py"
sys.path.insert(0, str(HOOK.parent))

import block_force_push
from shell_parse import GitCall, git_calls, read_commands, tokenize


def run_hook(cmd: str, timeout: float = 5) -> subprocess.CompletedProcess[str]:
    payload = json.dumps({"tool_input": {"command": cmd}})
    return subprocess.run(
        [sys.executable, str(HOOK)],
        input=payload,
        capture_output=True,
        text=True,
        timeout=timeout,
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


class VerdictCase(unittest.TestCase):
    """Runs the real hook and checks the exit code together with stderr."""

    def assert_denied(self, cmd: str) -> None:
        r = run_hook(cmd)
        self.assertEqual(r.returncode, 2, cmd)
        self.assertIn("BLOCKED", r.stderr)
        self.assertIn("force push", r.stderr)

    def assert_allowed(self, cmd: str) -> None:
        r = run_hook(cmd)
        self.assertEqual((r.returncode, r.stdout, r.stderr), (0, "", ""), cmd)


class TestGluedAndNestedPushes(VerdictCase):
    def test_denies_push_glued_after_a_semicolon(self) -> None:
        self.assert_denied("echo a;git push -f")

    def test_denies_push_glued_after_an_add_all(self) -> None:
        self.assert_denied("git add -A;git push -f")

    def test_denies_push_behind_an_open_quote(self) -> None:
        self.assert_denied('echo "x; git push -f')

    def test_denies_push_glued_before_a_semicolon(self) -> None:
        self.assert_denied("git push --force;echo done")

    def test_denies_push_in_a_subshell(self) -> None:
        self.assert_denied("(git push -f)")

    def test_denies_push_in_a_command_substitution(self) -> None:
        self.assert_denied("$(git push -f)")

    def test_denies_push_in_an_assigned_command_substitution(self) -> None:
        self.assert_denied("x=$(git push -f)")

    def test_denies_push_in_a_bash_c_payload(self) -> None:
        self.assert_denied('bash -c "git push -f"')

    def test_denies_push_in_an_eval_payload(self) -> None:
        self.assert_denied('eval "git push -f"')

    def test_denies_force_after_a_hash_inside_a_word(self) -> None:
        self.assert_denied("git push origin fix#12 --force")

    def test_denies_mirror_push(self) -> None:
        self.assert_denied("git push --mirror origin")

    def test_denies_shortened_force_with_lease(self) -> None:
        self.assert_denied("git push --force-with")

    def test_denies_push_run_through_docker_exec(self) -> None:
        self.assert_denied("docker exec c git push -f")

    def test_denies_push_run_through_sudo(self) -> None:
        self.assert_denied("sudo -u bob git push -f")

    def test_denies_push_in_a_substitution_inside_a_parameter_default(self) -> None:
        self.assert_denied("echo ${X:-$(git push -f)}")

    def test_denies_push_in_an_ssh_here_document(self) -> None:
        self.assert_denied("ssh host <<EOF\ngit push -f\nEOF")

    def test_denies_forced_push_on_either_side_of_a_plain_push(self) -> None:
        self.assert_denied("git push -f; git push origin master")
        self.assert_denied("git push origin master; git push -f")

    def test_denies_forced_push_between_two_plain_pushes(self) -> None:
        self.assert_denied("git push origin a; git push -f; git push origin b")


class TestHarmlessCommandsNearAPush(VerdictCase):
    def test_allows_rm_force_on_the_line_after_a_push(self) -> None:
        self.assert_allowed("git push origin master\nrm -f build.log")

    def test_allows_rm_force_after_a_push_and_a_semicolon(self) -> None:
        self.assert_allowed("git push origin master; rm -f build.log")

    def test_allows_forced_add_before_a_plain_push(self) -> None:
        self.assert_allowed("git add -f x; git push origin master")

    def test_allows_echo_of_a_force_push(self) -> None:
        self.assert_allowed("echo git push -f")

    def test_allows_stash_push_with_a_short_f_flag(self) -> None:
        self.assert_allowed("git stash push -f")

    def test_allows_force_if_includes_without_a_force_flag(self) -> None:
        self.assert_allowed("git push --force-if-includes")

    def test_allows_plain_pushes_in_the_nested_forms(self) -> None:
        # Same shapes as the denied nested forms, without a force flag.
        for cmd in (
            "(git push origin master)",
            "x=$(git push origin master)",
            'bash -c "git push origin master"',
            "echo ${X:-$(git push origin master)}",
            "ssh host <<EOF\ngit push origin master\nEOF",
        ):
            with self.subTest(cmd=cmd):
                self.assert_allowed(cmd)

    def test_allows_plain_push_then_rm_force_beside_a_coarse_payload(self) -> None:
        exact = "git push origin master; rm -f build.log; "
        payload = "echo ${X:-$(echo a)}"
        cmd = f"{exact}bash -c '{payload}'"
        # Premise: only the payload is coarse, the outer text is read exactly.
        self.assertEqual(read_commands(cmd).coarse_texts, (payload,))
        self.assert_allowed(cmd)


class TestPushTextRunByAShell(VerdictCase):
    """What echo or printf writes and a shell then runs is a command."""

    def assert_only_force_denied(self, shape: str) -> None:
        """PUSH in the shape stands for a forced push, then for a plain one."""
        self.assert_denied(shape.replace("PUSH", "git push -f"))
        self.assert_allowed(shape.replace("PUSH", "git push origin master"))

    def test_denies_echo_in_a_command_substitution(self) -> None:
        self.assert_only_force_denied("$(echo PUSH)")

    def test_denies_echo_in_a_backtick_substitution(self) -> None:
        self.assert_only_force_denied("`echo PUSH`")

    def test_denies_eval_of_an_echo_substitution(self) -> None:
        self.assert_only_force_denied("eval $(echo PUSH)")

    def test_denies_bash_reading_a_process_substitution_of_echo(self) -> None:
        self.assert_only_force_denied("bash <(echo PUSH)")

    def test_denies_source_of_a_process_substitution_of_echo(self) -> None:
        self.assert_only_force_denied("source <(echo PUSH)")

    def test_denies_echo_in_a_brace_group_piped_into_bash(self) -> None:
        self.assert_only_force_denied("{ echo PUSH; } | bash")
        self.assert_only_force_denied("{ echo ls; echo PUSH; } | bash")

    def test_denies_echo_piped_into_bash_in_a_subshell(self) -> None:
        self.assert_only_force_denied("echo PUSH | (bash)")

    def test_denies_echo_piped_into_a_later_shell_of_a_subshell(self) -> None:
        for shape in (
            "echo PUSH | (cd /tmp; bash)",
            "echo PUSH | (true && bash)",
            "echo PUSH | (true; (true); bash)",
        ):
            with self.subTest(shape=shape):
                self.assert_only_force_denied(shape)

    def test_denies_echo_piped_through_tee_into_bash(self) -> None:
        self.assert_only_force_denied("echo PUSH | tee log | bash")

    def test_denies_echo_piped_into_xargs_env(self) -> None:
        self.assert_only_force_denied("echo PUSH | xargs env")

    def test_denies_echo_piped_into_ssh(self) -> None:
        self.assert_only_force_denied("echo PUSH | ssh host")

    def test_denies_echo_piped_into_a_sudo_shell(self) -> None:
        self.assert_only_force_denied("echo PUSH | sudo -s")

    def test_denies_echo_piped_into_a_sudo_shell_in_other_spellings(self) -> None:
        for flag in ("-Es", "-iH", "--shell", "--login"):
            with self.subTest(flag=flag):
                self.assert_only_force_denied(f"echo PUSH | sudo {flag}")

    def test_denies_echo_piped_into_the_shell_variable(self) -> None:
        self.assert_only_force_denied("echo PUSH | $SHELL")

    def test_denies_printf_in_a_substitution_run_by_eval(self) -> None:
        self.assert_only_force_denied("eval $(printf 'PUSH')")

    def test_denies_echo_arguments_joined_into_one_command(self) -> None:
        self.assert_denied("$(echo 'git push' origin \"-f\")")
        self.assert_allowed("$(echo 'git push' origin \"master\")")

    def test_allows_echo_of_a_force_push_that_no_shell_runs(self) -> None:
        for cmd in (
            "echo git push -f | tee log",
            "{ echo git push -f; } | cat",
        ):
            with self.subTest(cmd=cmd):
                self.assert_allowed(cmd)


class TestShellOptionOperands(VerdictCase):
    def test_denies_push_after_an_o_flag_in_the_middle_of_a_c_group(self) -> None:
        self.assert_denied("bash -euoc pipefail 'git push -f'")
        self.assert_allowed("bash -euoc pipefail 'git push origin master'")

    def test_denies_push_after_an_o_flag_at_the_start_of_a_group(self) -> None:
        self.assert_denied("bash -oe pipefail -c 'git push -f'")
        self.assert_allowed("bash -oe pipefail -c 'git push origin master'")


class TestForcedRefspecsAndBundledFlags(VerdictCase):
    def test_denies_plus_refspec_with_an_end_of_options_marker(self) -> None:
        for cmd in ("git push origin -- +master", "git push -- origin +master"):
            with self.subTest(cmd=cmd):
                self.assert_denied(cmd)

    def test_denies_plus_refspec_with_slashes_dashes_or_a_full_ref(self) -> None:
        for cmd in (
            "git push origin +feature/x-1",
            "git push origin +refs/heads/a:refs/heads/b",
        ):
            with self.subTest(cmd=cmd):
                self.assert_denied(cmd)

    def test_denies_f_in_the_middle_of_a_short_flag_group(self) -> None:
        self.assert_denied("git push -qfu origin master")


class TestShortenedFlags(VerdictCase):
    def assert_every_prefix_denied(self, shortest: str, flag: str, tail: str) -> None:
        self.assertTrue(flag.startswith(shortest))
        for size in range(len(shortest), len(flag) + 1):
            cmd = f"git push {flag[:size]}{tail} origin"
            with self.subTest(cmd=cmd):
                self.assert_denied(cmd)

    def test_denies_every_mirror_prefix(self) -> None:
        self.assert_every_prefix_denied("--m", "--mirror", "")

    def test_denies_every_force_with_lease_prefix(self) -> None:
        self.assert_every_prefix_denied("--force-w", "--force-with-lease", "")

    def test_denies_every_force_with_lease_prefix_with_a_value(self) -> None:
        self.assert_every_prefix_denied("--force-w", "--force-with-lease", "=a")

    def test_denies_shortest_mirror_prefix(self) -> None:
        self.assert_denied("git push --m origin")

    def test_denies_shortest_force_with_lease_prefix(self) -> None:
        self.assert_denied("git push --force-w origin master")

    def test_denies_force_with_lease_with_a_value(self) -> None:
        self.assert_denied("git push --force-with-lease=a")

    def test_allows_shortened_force_if_includes(self) -> None:
        self.assert_allowed("git push --force-i origin master")

    def test_allows_words_that_only_resemble_a_force_flag(self) -> None:
        for cmd in (
            "git push -- origin master",
            "git push --mirrors origin",
            "git push --force-with-leases origin",
            "git push --follow-tags origin",
            "git push origin feature-f",
            "git push origin +",
        ):
            with self.subTest(cmd=cmd):
                self.assert_allowed(cmd)


class TestIsForcedPush(unittest.TestCase):
    def only_call(self, command: str) -> GitCall:
        (call,) = git_calls(read_commands(command).commands)
        return call

    def test_true_only_for_a_push_with_a_force_argument(self) -> None:
        for command, forced in (
            ("git push origin master -f", True),
            ("git push -uf origin", True),
            ("git push origin master +dev", True),
            ("git push -u origin master dev --force", True),
            ("git push origin a b c +d", True),
            ("git push", False),
            ("git push -u origin master", False),
            ("git fetch -f", False),
            ("git fetch origin +master", False),
            ("git stash push -f", False),
            ("git add -f x", False),
            ("git branch -f dev", False),
            ("git checkout -f push", False),
        ):
            with self.subTest(command=command):
                call = self.only_call(command)
                self.assertIs(block_force_push.is_forced_push(call), forced)


class TestCoarseAndTruncatedReadings(VerdictCase):
    def crowd_out(self, first: str, last: str) -> str:
        """Put so many payloads between two commands that no later one is accepted."""
        fillers = "".join(f'eval "echo {i}"; ' for i in range(300))
        cmd = f"{first}; {fillers}{last}"
        self.assertTrue(read_commands(cmd).truncated)
        return cmd

    def test_coarse_text_gets_the_order_check_as_a_second_opinion(self) -> None:
        # The words of the push hold no force flag; only the order check sees -f.
        forced = "git push origin master; rm -f ${X:-$(echo a)}"
        plain = "git push origin master; rm -r ${X:-$(echo a)}"
        self.assertEqual(read_commands(forced).coarse_texts, (forced,))
        self.assertEqual(read_commands(plain).coarse_texts, (plain,))
        self.assertIs(block_force_push.is_force_push(forced), True)
        self.assertIs(block_force_push.is_force_push(plain), False)

    def test_every_coarse_text_gets_the_order_check(self) -> None:
        harmless = "echo ${X:-$(echo a)}"
        forced = "git push origin master; rm -f ${X:-$(echo a)}"
        for payloads in ((harmless, forced), (forced, harmless)):
            with self.subTest(payloads=payloads):
                cmd = "; ".join(f"bash -c '{p}'" for p in payloads)
                self.assertCountEqual(read_commands(cmd).coarse_texts, payloads)
                self.assertIs(block_force_push.is_force_push(cmd), True)

    def test_coarse_text_that_shlex_cannot_parse_is_denied(self) -> None:
        cmd = "git push -f; cat <<EOF\ndon't ${X:-$(echo a)}\nEOF"
        # Premise: the text is coarse, and shlex cannot read it.
        self.assertEqual(read_commands(cmd).coarse_texts, (cmd,))
        self.assertIsNone(tokenize(cmd, comments=True))
        self.assert_denied(cmd)

    def test_token_check_keeps_its_present_verdicts(self) -> None:
        for text, forced in (
            ("git push -f", True),
            ("git push --force", True),
            ("git push --force-with-lease=a", True),
            ("git push -fu", True),
            ("/usr/bin/git push -f", True),
            ("echo hi && git push -f", True),
            ("git push 'x", False),
            ("git push origin +master", True),
            ("git push origin master; rm -f x", True),
            ("git push origin master", False),
            ("git push --force-if-includes", False),
            ("git fetch --force", False),
            ("", False),
        ):
            with self.subTest(text=text):
                self.assertIs(block_force_push._is_forced_by_tokens(text), forced)

    def test_truncated_reading_denies_only_a_force_push_it_scanned(self) -> None:
        scanned = self.crowd_out("git push -f", 'eval "git push origin master"')
        unscanned = self.crowd_out("git push origin master", 'eval "git push -f"')
        # Premise: the payload with the push was never accepted.
        self.assertNotIn("git push -f", read_commands(unscanned).texts)
        self.assertIs(block_force_push.is_force_push(scanned), True)
        self.assertIs(block_force_push.is_force_push(unscanned), False)

    def test_denies_accepted_payload_when_later_payloads_hit_the_limit(self) -> None:
        later = "; ".join(f"ssh h a{i}" for i in range(64))
        forced = f'bash -c "git push -f"; {later}'
        # Premise: the 65th payload is one too many.
        self.assertTrue(read_commands(forced).truncated)
        self.assert_denied(forced)
        self.assert_allowed(f'bash -c "git push origin master"; {later}')


class TestQuotedGitBehindAnotherCommand(VerdictCase):
    """A quoted or escaped `git` that is not the command word is still judged."""

    def assert_only_force_denied(self, git: str) -> None:
        self.assert_denied(f"{git} push -f")
        self.assert_allowed(f"{git} push origin master")

    def test_denies_double_quoted_git_after_exec(self) -> None:
        self.assert_only_force_denied('exec "git"')

    def test_denies_escaped_git_after_exec(self) -> None:
        self.assert_only_force_denied("exec \\git")

    def test_denies_escaped_git_after_env_unset(self) -> None:
        self.assert_only_force_denied("env -u X \\git")

    def test_denies_double_quoted_git_after_sudo_user(self) -> None:
        self.assert_only_force_denied('sudo -u bob "git"')

    def test_denies_double_quoted_git_in_docker_exec(self) -> None:
        self.assert_only_force_denied('docker exec c "git"')

    def test_denies_quoted_git_with_global_options_before_push(self) -> None:
        self.assert_only_force_denied('exec "git" -C v -c a=b --no-pager')

    def test_denies_forced_quoted_push_among_plain_ones(self) -> None:
        plain = 'exec "git" push origin a'
        self.assert_denied(f'{plain}; exec "git" push -f; {plain}')

    def test_allows_quoted_git_argument_of_a_text_command(self) -> None:
        for command in ("echo", "printf", "rg", "grep"):
            with self.subTest(command=command):
                self.assert_allowed(f'{command} "git" push -f')

    def test_allows_quoted_words_that_are_not_a_git_push(self) -> None:
        for cmd in (
            'exec "gitk" push -f',
            'exec "git" stash push -f',
            'exec "git" fetch -f',
        ):
            with self.subTest(cmd=cmd):
                self.assert_allowed(cmd)

    def test_denies_more_quoted_git_words_than_are_judged(self) -> None:
        flags = '-u "git" ' * 64
        self.assert_denied(f'env {flags}"git" push -f')
        self.assert_allowed(f"env {flags}git push origin master")


class TestSplitPushWord(VerdictCase):
    """Quotes, backslashes and line continuations do not hide the word push."""

    def assert_only_force_denied(self, push: str, flag: str) -> None:
        self.assert_denied(f"git {push} {flag}")
        self.assert_allowed(f"git {push} origin master")

    def test_denies_push_split_by_double_quotes(self) -> None:
        self.assert_only_force_denied('pu"sh"', "-f")

    def test_denies_push_split_by_a_backslash(self) -> None:
        self.assert_only_force_denied("p\\ush", "--force")

    def test_denies_push_split_by_empty_single_quotes(self) -> None:
        self.assert_only_force_denied("pu''sh", "--mirror")

    def test_denies_push_split_by_a_line_continuation(self) -> None:
        self.assert_only_force_denied("pu\\\nsh", "-f")

    def test_allows_split_words_that_do_not_spell_push(self) -> None:
        for cmd in ('git pu"ll" -f', "git pu''sh-x -f", "git pu\nsh -f"):
            with self.subTest(cmd=cmd):
                self.assert_allowed(cmd)


if __name__ == "__main__":
    unittest.main()
