"""Tests for hooks/validate_commit_msg.py."""

import json
import os
import subprocess
import sys
import unittest
from pathlib import Path

HOOK = Path(__file__).resolve().parents[1] / "validate_commit_msg.py"
sys.path.insert(0, str(HOOK.parent))

import validate_commit_msg


def run_hook(cmd: str, env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    payload = json.dumps({"tool_input": {"command": cmd}})
    run_env = os.environ.copy()
    if env:
        run_env.update(env)
    return subprocess.run(
        [sys.executable, str(HOOK)],
        input=payload,
        capture_output=True,
        text=True,
        timeout=5,
        env=run_env,
    )


class TestAllows(unittest.TestCase):
    def test_allows_valid_with_scope(self) -> None:
        r = run_hook('git commit -m "fix(scope): some change"')
        self.assertEqual(r.returncode, 0)

    def test_allows_valid_no_scope(self) -> None:
        r = run_hook('git commit -m "feat: add new thing"')
        self.assertEqual(r.returncode, 0)

    def test_allows_breaking_marker(self) -> None:
        r = run_hook('git commit -m "fix!: breaking change"')
        self.assertEqual(r.returncode, 0)

    def test_allows_breaking_with_scope(self) -> None:
        r = run_hook('git commit -m "feat(api)!: drop legacy endpoint"')
        self.assertEqual(r.returncode, 0)

    def test_allows_single_quoted(self) -> None:
        r = run_hook("git commit -m 'docs: clarify readme'")
        self.assertEqual(r.returncode, 0)

    def test_allows_amend_without_m(self) -> None:
        r = run_hook("git commit --amend")
        self.assertEqual(r.returncode, 0)

    def test_allows_non_git_commit(self) -> None:
        r = run_hook("git status")
        self.assertEqual(r.returncode, 0)

    def test_allows_unrelated_command(self) -> None:
        r = run_hook("ls -la")
        self.assertEqual(r.returncode, 0)

    def test_allows_commit_from_file(self) -> None:
        # -F supplies the message from a file; nothing to parse, so allow.
        r = run_hook("git commit -F /tmp/msg.txt")
        self.assertEqual(r.returncode, 0)

    def test_allows_unquoted_space_separated_m(self) -> None:
        # Malformed shell (git rejects it); a space-separated bare token is not
        # captured as the message, so the hook does not misleadingly block it.
        r = run_hook("git commit -m fix: ok")
        self.assertEqual(r.returncode, 0)

    def test_allows_message_containing_cat_substring_when_valid(self) -> None:
        # A literal "cat <<" inside a message (no $()) must NOT be treated as a
        # heredoc construction.
        r = run_hook('git commit -m "fix: cat << is fine in body"')
        self.assertEqual(r.returncode, 0)

    def test_allows_subject_mentioning_boilerplate_term(self) -> None:
        # Line-anchored: a subject that merely names a trailer term is fine;
        # only a trailer at the start of its own line is boilerplate.
        r = run_hook('git commit -m "fix: document the generated-by trailer rule"')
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


class TestBlocks(unittest.TestCase):
    def test_blocks_capitalized_subject(self) -> None:
        r = run_hook('git commit -m "Fix typo"')
        self.assertEqual(r.returncode, 2)
        self.assertIn("BLOCKED", r.stderr)
        self.assertIn("conventional commit format", r.stderr)

    def test_validates_message_containing_cat_substring(self) -> None:
        # Literal "cat <<" (no $()) still goes through conventional validation.
        r = run_hook('git commit -m "Fix: cat << broken"')
        self.assertEqual(r.returncode, 2)
        self.assertIn("conventional commit format", r.stderr)

    def test_blocks_trailing_period(self) -> None:
        r = run_hook('git commit -m "fix: ends with period."')
        self.assertEqual(r.returncode, 2)
        self.assertIn("must not end with a period", r.stderr)

    def test_blocks_unknown_type(self) -> None:
        r = run_hook('git commit -m "wrong-type: foo"')
        self.assertEqual(r.returncode, 2)
        self.assertIn("conventional commit format", r.stderr)

    def test_blocks_signed_off_by(self) -> None:
        cmd = 'git commit -m "fix: something\n\nSigned-Off-By: someone"'
        r = run_hook(cmd)
        self.assertEqual(r.returncode, 2)
        self.assertIn("forbidden boilerplate", r.stderr)

    def test_blocks_generated_with(self) -> None:
        cmd = 'git commit -m "fix: thing\n\nGenerated with Some-Tool"'
        r = run_hook(cmd)
        self.assertEqual(r.returncode, 2)
        self.assertIn("forbidden boilerplate", r.stderr)

    def test_blocks_co_authored_in_inline_message(self) -> None:
        cmd = 'git commit -m "fix: thing\n\nCo-authored-by: alice"'
        r = run_hook(cmd)
        self.assertEqual(r.returncode, 2)

    def test_blocks_co_authored_by_in_second_m_flag(self) -> None:
        # Idiomatic multi -m (subject + trailer); the second -m must be checked.
        r = run_hook('git commit -m "fix: ok" -m "Co-Authored-By: someone <s@x.com>"')
        self.assertEqual(r.returncode, 2)
        self.assertIn("forbidden boilerplate", r.stderr)

    def test_blocks_long_message_flag(self) -> None:
        r = run_hook('git commit --message="Co-Authored-By: bob"')
        self.assertEqual(r.returncode, 2)
        self.assertIn("forbidden boilerplate", r.stderr)

    def test_blocks_emoji_prefixed_generated_footer(self) -> None:
        # The default Claude Code footer; the emoji prefix must not shield it.
        r = run_hook('git commit -m "feat: add thing\n\n🤖 Generated with Claude Code"')
        self.assertEqual(r.returncode, 2)
        self.assertIn("forbidden boilerplate", r.stderr)

    def test_blocks_no_space_after_m(self) -> None:
        r = run_hook('git commit -m"Bad subject"')
        self.assertEqual(r.returncode, 2)
        self.assertIn("conventional commit format", r.stderr)

    def test_blocks_grouped_short_flags(self) -> None:
        # -am is the common "stage all + message" form.
        r = run_hook('git commit -am "Bad subject"')
        self.assertEqual(r.returncode, 2)
        self.assertIn("conventional commit format", r.stderr)

    def test_blocks_env_prefixed_commit(self) -> None:
        r = run_hook('GIT_EDITOR=true git commit -m "Bad capital"')
        self.assertEqual(r.returncode, 2)
        self.assertIn("conventional commit format", r.stderr)

    def test_blocks_config_prefixed_commit(self) -> None:
        r = run_hook('git -c core.editor=true commit -m "Bad capital"')
        self.assertEqual(r.returncode, 2)

    def test_dry_run_previews_block_without_blocking(self) -> None:
        cmd = 'git commit -m "fix: something\n\nSigned-Off-By: someone"'
        r = run_hook(cmd, env={"BUVIS_HOOK_DRY_RUN": "1"})
        self.assertEqual(r.returncode, 0)
        self.assertIn(
            "[DryRun] validate_commit_msg would block:", r.stderr
        )
        self.assertIn("tool=Bash", r.stderr)
        self.assertIn(f"target={cmd}", r.stderr)

    def test_dry_run_preview_omits_text_past_command_character_200(self) -> None:
        marker = "zqx-marker-7719"
        head = 'git commit -m "Bad '
        cmd = f'{head}{"a" * (200 - len(head))}{marker}"'
        self.assertEqual(cmd.index(marker), 200)

        # Control: the real block echoes the subject, so the marker can leak.
        blocked = run_hook(cmd, env={"BUVIS_HOOK_DRY_RUN": ""})
        self.assertEqual(blocked.returncode, 2)
        self.assertIn(marker, blocked.stderr)

        r = run_hook(cmd, env={"BUVIS_HOOK_DRY_RUN": "1"})
        self.assertEqual(r.returncode, 0)
        self.assertIn("[DryRun] validate_commit_msg would block:", r.stderr)
        self.assertIn(f"target={cmd[:200]}... ({len(cmd)} characters))", r.stderr)
        self.assertNotIn(marker, r.stderr)


class TestHeredoc(unittest.TestCase):
    """Heredoc commit construction is forbidden outright (policy: plain -m)."""

    def test_blocks_heredoc_valid_message(self) -> None:
        cmd = "git commit -m \"$(cat <<'EOF'\nfix: handle edge case\nEOF\n)\""
        r = run_hook(cmd)
        self.assertEqual(r.returncode, 2)
        self.assertIn("heredoc", r.stderr)

    def test_blocks_heredoc_unquoted_eof(self) -> None:
        cmd = "git commit -m \"$(cat <<EOF\nfeat: new thing\nEOF\n)\""
        r = run_hook(cmd)
        self.assertEqual(r.returncode, 2)
        self.assertIn("heredoc", r.stderr)

    def test_blocks_heredoc_non_eof_delimiter(self) -> None:
        # Previously a silent total-validation bypass; now blocked wholesale.
        cmd = "git commit -m \"$(cat <<COMMIT_MSG\nfix: ok\nCOMMIT_MSG\n)\""
        r = run_hook(cmd)
        self.assertEqual(r.returncode, 2)
        self.assertIn("heredoc", r.stderr)

    def test_blocks_heredoc_with_whitespace_after_dollar_paren(self) -> None:
        cmd = "git commit -m \"$( cat <<EOF\nfix: spaced heredoc\nEOF\n)\""
        r = run_hook(cmd)
        self.assertEqual(r.returncode, 2)
        self.assertIn("heredoc", r.stderr)

    def test_blocks_heredoc_carrying_boilerplate(self) -> None:
        cmd = (
            "git commit -m \"$(cat <<'EOF'\n"
            "fix: do thing\n\n"
            "Co-Authored-By: someone <s@example.com>\n"
            "EOF\n)\""
        )
        r = run_hook(cmd)
        self.assertEqual(r.returncode, 2)


class TestTextThatOnlyNamesACommit(unittest.TestCase):
    """Only a commit the shell would run is validated, not text naming one."""

    def assert_allowed(self, cmd: str) -> None:
        r = run_hook(cmd)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stderr, "")

    def assert_denied(self, cmd: str) -> None:
        r = run_hook(cmd)
        self.assertEqual(r.returncode, 2)
        self.assertIn("BLOCKED", r.stderr)
        self.assertIn("conventional commit format", r.stderr)

    def test_allows_echo_of_quoted_commit(self) -> None:
        self.assert_allowed("echo 'git commit -m \"wip\"'")

    def test_allows_search_for_quoted_commit(self) -> None:
        self.assert_allowed('rg "git commit -m wip" src')

    def test_allows_heredoc_body_written_to_file(self) -> None:
        self.assert_allowed("cat > t.py <<'EOF'\ngit commit -m \"wip\"\nEOF")

    def test_allows_tag_message_holding_the_word_commit(self) -> None:
        self.assert_allowed('git tag -m "Mark the last commit" v1.0')

    def test_denies_commit_inside_bash_c(self) -> None:
        self.assert_denied("bash -c 'git commit -m \"wip\"'")

    def test_denies_commit_after_semicolon_without_space(self) -> None:
        self.assert_denied('git add a;git commit -m "wip"')

    def test_allows_valid_commit_inside_bash_c_and_after_semicolon(self) -> None:
        # Same shapes as the two denials; only the message differs.
        for cmd in (
            "bash -c 'git commit -m \"fix: a\"'",
            'git add a;git commit -m "feat: b"',
        ):
            with self.subTest(cmd=cmd):
                self.assert_allowed(cmd)

    def test_denies_real_commit_that_follows_text_naming_one(self) -> None:
        # Text naming a commit must not exempt the rest of the command.
        for cmd in (
            "echo 'git commit -m \"wip\"'; git commit -m \"wip\"",
            "cat > t.py <<'EOF'\ngit commit -m \"wip\"\nEOF\ngit commit -m \"wip\"",
        ):
            with self.subTest(cmd=cmd):
                self.assert_denied(cmd)

    def test_denies_commit_after_a_harmless_first_command(self) -> None:
        # The first command's name must not exempt the commit after it.
        for cmd in (
            'echo hi; git commit -m "wip"',
            'git tag v1; git commit -m "wip"',
        ):
            with self.subTest(cmd=cmd):
                self.assert_denied(cmd)

    def test_denies_commit_followed_by_another_git_command(self) -> None:
        self.assert_denied('git commit -m "wip"; git push')

    def test_denies_commit_in_and_list_or_list_and_subshell(self) -> None:
        for cmd in (
            'git add a && git commit -m "wip"',
            'false || git commit -m "wip"',
            '(git commit -m "wip")',
        ):
            with self.subTest(cmd=cmd):
                self.assert_denied(cmd)

    def test_denies_commit_in_text_that_a_shell_runs(self) -> None:
        for cmd in (
            "sh -c 'git commit -m \"wip\"'",
            "eval 'git commit -m \"wip\"'",
            "bash <<'EOF'\ngit commit -m \"wip\"\nEOF",
        ):
            with self.subTest(cmd=cmd):
                self.assert_denied(cmd)

    def test_denies_commit_in_another_directory(self) -> None:
        self.assert_denied('git -C sub commit -m "wip"')


class TestDisable(unittest.TestCase):
    def test_disabled_via_env_allows_otherwise_blocked_payload(self) -> None:
        # Co-Authored-By trailer would normally block (see
        # test_blocks_co_authored_in_inline_message); disabling the hook via
        # BUVIS_DISABLED_HOOKS must allow it instead, with a warning.
        cmd = 'git commit -m "fix: thing\n\nCo-authored-by: alice"'
        r = run_hook(cmd, env={"BUVIS_DISABLED_HOOKS": "validate_commit_msg"})
        self.assertEqual(r.returncode, 0)
        self.assertIn(
            "[HookDisabled] validate_commit_msg is disabled via BUVIS_DISABLED_HOOKS",
            r.stderr,
        )


def subprocess_result(payload: dict) -> tuple[int, str, str]:
    r = subprocess.run(
        [sys.executable, str(HOOK)],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        timeout=5,
    )
    return r.returncode, r.stdout, r.stderr


PARITY_ALLOW = [
    {"tool_input": {"command": 'git commit -m "fix: ok"'}},
    {"tool_input": {"command": 'git commit -m "feat(scope): add thing"'}},
    {"tool_input": {"command": "git status"}},
]
PARITY_BLOCK = [
    {"tool_input": {"command": 'git commit -m "Fix: ok"'}},
    {"tool_input": {"command": 'git commit -m "fix: thing\n\nCo-authored-by: alice"'}},
    {"tool_input": {"command": "git commit -m \"$(cat <<'EOF'\nfix: x\nEOF\n)\""}},
]
PARITY_EDGE = [
    {},
    {"tool_input": {}},
]


class TestRunParity(unittest.TestCase):
    """run(payload) must match the subprocess path byte for byte."""

    def assert_parity(self, payloads: list[dict]) -> set[int]:
        codes = set()
        for payload in payloads:
            with self.subTest(payload=payload):
                expected = subprocess_result(payload)
                actual = validate_commit_msg.run(payload)
                self.assertEqual(actual, expected)
                codes.add(expected[0])
        return codes

    def test_run_matches_subprocess_for_allowed_payloads(self) -> None:
        codes = self.assert_parity(PARITY_ALLOW)
        self.assertEqual(codes, {0})

    def test_run_matches_subprocess_for_blocked_payloads(self) -> None:
        codes = self.assert_parity(PARITY_BLOCK)
        self.assertEqual(codes, {2})

    def test_run_matches_subprocess_for_empty_and_missing_command(self) -> None:
        codes = self.assert_parity(PARITY_EDGE)
        self.assertEqual(codes, {0})


if __name__ == "__main__":
    unittest.main()
