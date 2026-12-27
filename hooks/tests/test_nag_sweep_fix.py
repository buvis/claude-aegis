"""Tests for hooks/nag_sweep_fix.py.

Covers is_fix_commit() directly (in-process import, following
test_deny_first_line.py's importlib-without-sys.path-mutation pattern) and
main() end-to-end via subprocess stdin/stdout, following the pattern used by
other hooks/tests/*.py files (e.g. test_block_poll_loops.py).
"""

import importlib.util
import json
import os
import subprocess
import sys
import unittest
from pathlib import Path

HOOKS_DIR = Path(__file__).resolve().parents[1]
HOOK = HOOKS_DIR / "nag_sweep_fix.py"


def _load_nag_sweep_fix_module():
    """Import hooks/nag_sweep_fix.py without mutating sys.path."""
    spec = importlib.util.spec_from_file_location("nag_sweep_fix", HOOK)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


_MODULE = _load_nag_sweep_fix_module()
is_fix_commit = _MODULE.is_fix_commit


def run_hook(
    payload: str, flags: dict[str, str] | None = None
) -> subprocess.CompletedProcess[str]:
    """Run the hook with only the hook flags given in `flags`."""
    env = {
        key: value
        for key, value in os.environ.items()
        if key not in ("BUVIS_DISABLED_HOOKS", "BUVIS_HOOK_DRY_RUN")
    }
    env.update(flags or {})
    return subprocess.run(
        [sys.executable, str(HOOK)],
        input=payload,
        capture_output=True,
        text=True,
        timeout=5,
        env=env,
    )


class TestIsFixCommitAcceptsEveryConventionalFixShape(unittest.TestCase):
    def test_returns_sha_for_fix_colon(self) -> None:
        cmd = 'git commit -m "fix: handle empty input"'
        out = "[master abc1234] fix: handle empty input\n 1 file changed, 2 insertions(+)\n"
        self.assertEqual(is_fix_commit(cmd, out), "abc1234")

    def test_returns_sha_for_fix_with_scope(self) -> None:
        cmd = 'git commit -m "fix(parser): handle empty input"'
        out = "[master 9f3e2d1] fix(parser): handle empty input\n"
        self.assertEqual(is_fix_commit(cmd, out), "9f3e2d1")

    def test_returns_sha_for_fix_bang(self) -> None:
        cmd = 'git commit -m "fix!: break api"'
        out = "[master 1122334] fix!: break api\n"
        self.assertEqual(is_fix_commit(cmd, out), "1122334")

    def test_returns_sha_for_fix_scope_bang(self) -> None:
        cmd = 'git commit -m "fix(api)!: break api"'
        out = "[master 5566778] fix(api)!: break api\n"
        self.assertEqual(is_fix_commit(cmd, out), "5566778")


class TestIsFixCommitHandlesBracketPrefixVariants(unittest.TestCase):
    def test_returns_sha_for_detached_head_bracket(self) -> None:
        cmd = 'git commit -m "fix: x"'
        out = "[detached HEAD aa11bb2] fix: x\n"
        self.assertEqual(is_fix_commit(cmd, out), "aa11bb2")

    def test_returns_sha_for_root_commit_bracket(self) -> None:
        cmd = 'git commit -m "fix: initial"'
        out = "[master (root-commit) cc33dd4] fix: initial\n"
        self.assertEqual(is_fix_commit(cmd, out), "cc33dd4")


class TestIsFixCommitRejectsNonFixTypes(unittest.TestCase):
    def test_returns_none_for_feat_subject(self) -> None:
        cmd = 'git commit -m "feat: add thing"'
        out = "[master ee55ff6] feat: add thing\n"
        self.assertIsNone(is_fix_commit(cmd, out))

    def test_returns_none_for_chore_subject(self) -> None:
        cmd = 'git commit -m "chore: bump deps"'
        out = "[master 0a1b2c3] chore: bump deps\n"
        self.assertIsNone(is_fix_commit(cmd, out))

    def test_returns_none_for_fixup_subject_near_miss(self) -> None:
        # "fixup:" shares the "fix" prefix with "fix:" but is not the same
        # conventional-commit type and must not match.
        cmd = 'git commit -m "fixup: oops"'
        out = "[master abc1234] fixup: oops\n"
        self.assertIsNone(is_fix_commit(cmd, out))


class TestIsFixCommitRequiresAMatchingSummaryLine(unittest.TestCase):
    def test_returns_none_when_output_has_no_bracketed_line(self) -> None:
        cmd = 'git commit -m "fix: x"'
        out = "On branch master\nnothing to commit, working tree clean\n"
        self.assertIsNone(is_fix_commit(cmd, out))

    def test_returns_none_for_empty_output(self) -> None:
        cmd = 'git commit -m "fix: x"'
        self.assertIsNone(is_fix_commit(cmd, ""))

    def test_returns_none_for_quiet_commit_with_empty_output(self) -> None:
        cmd = 'git commit --quiet -m "fix: x"'
        self.assertIsNone(is_fix_commit(cmd, ""))


class TestIsFixCommitRequiresAGitCommitCommand(unittest.TestCase):
    def test_returns_none_when_command_is_plain_echo_even_if_output_matches(self) -> None:
        # The single most important case: output alone must never be trusted.
        matching_line = "[master abc1234] fix: x\n"
        cmd = f'echo "{matching_line.strip()}"'
        self.assertIsNone(is_fix_commit(cmd, matching_line))

    def test_returns_none_when_command_is_plain_cat_even_if_output_matches(self) -> None:
        matching_line = "[master abc1234] fix: x\n"
        cmd = "cat captured_output.txt"
        self.assertIsNone(is_fix_commit(cmd, matching_line))

    def test_returns_none_when_echo_only_names_a_commit_even_if_output_matches(self) -> None:
        cmd = 'echo "git commit"'
        self.assertIsNone(is_fix_commit(cmd, "[master abc1234] fix: a\n"))

    def test_returns_sha_for_commit_that_follows_an_echo_naming_one(self) -> None:
        cmd = 'echo "git commit"; git commit -m "fix: b"'
        out = "git commit\n[master 9f3e2d1] fix: b\n"
        self.assertEqual(is_fix_commit(cmd, out), "9f3e2d1")

    def test_returns_sha_for_fix_commit_inside_subshell(self) -> None:
        cmd = '(git commit -m "fix: a")'
        self.assertEqual(is_fix_commit(cmd, "[master abc1234] fix: a\n"), "abc1234")
        self.assertEqual(is_fix_commit(cmd, "[master 5566778] fix: a\n"), "5566778")

    def test_returns_none_for_feat_commit_inside_subshell(self) -> None:
        cmd = '(git commit -m "feat: a")'
        self.assertIsNone(is_fix_commit(cmd, "[master abc1234] feat: a\n"))

    def test_returns_none_when_other_commands_only_name_a_commit(self) -> None:
        for cmd in (
            'rg "git commit" src',
            'git tag -m "Mark the last commit" v1.0',
            "cat > t.py <<'EOF'\ngit commit -m \"fix: a\"\nEOF",
        ):
            with self.subTest(cmd=cmd):
                self.assertIsNone(is_fix_commit(cmd, "[master abc1234] fix: a\n"))

    def test_returns_sha_for_every_shape_of_real_commit(self) -> None:
        for cmd, sha in (
            ('git -C sub commit -m "fix: a"', "1a2b3c4"),
            ('git add a && git commit -m "fix: a"', "2b3c4d5"),
            ('git commit -m "fix: a"; git push', "3c4d5e6"),
            ("bash -c 'git commit -m \"fix: a\"'", "4d5e6f7"),
        ):
            with self.subTest(cmd=cmd):
                self.assertEqual(is_fix_commit(cmd, f"[master {sha}] fix: a\n"), sha)


class TestIsFixCommitUsesOnlyTheLastSummaryLine(unittest.TestCase):
    def test_last_line_wins_when_fix_follows_feat(self) -> None:
        cmd = 'git commit -m "fix: new"'
        out = "[master 1111111] feat: old\n[master 2222222] fix: new\n"
        self.assertEqual(is_fix_commit(cmd, out), "2222222")

    def test_last_line_loses_when_feat_follows_fix(self) -> None:
        cmd = 'git commit -m "fix: old"'
        out = "[master 3333333] fix: old\n[master 4444444] feat: new\n"
        self.assertIsNone(is_fix_commit(cmd, out))


class TestIsFixCommitNeverRaises(unittest.TestCase):
    def test_none_command_and_none_output_return_none_without_raising(self) -> None:
        self.assertIsNone(is_fix_commit(None, None))

    def test_none_command_with_matching_output_returns_none(self) -> None:
        out = "[master abc1234] fix: x\n"
        self.assertIsNone(is_fix_commit(None, out))

    def test_matching_command_with_none_output_returns_none(self) -> None:
        cmd = 'git commit -m "fix: x"'
        self.assertIsNone(is_fix_commit(cmd, None))


class TestMainWritesNagLineOnlyForFixCommits(unittest.TestCase):
    def test_fix_payload_emits_one_json_line_with_sha_and_sweep_fix(self) -> None:
        payload = json.dumps(
            {
                "tool_input": {"command": 'git commit -m "fix: handle empty input"'},
                "tool_response": {
                    "stdout": "[master abc1234] fix: handle empty input\n"
                },
            }
        )
        r = run_hook(payload)
        self.assertEqual(r.returncode, 0)
        self.assertEqual(r.stderr, "")
        lines = r.stdout.splitlines()
        self.assertEqual(len(lines), 1)
        envelope = json.loads(lines[0])
        hso = envelope["hookSpecificOutput"]
        self.assertEqual(hso["hookEventName"], "PostToolUse")
        self.assertIn("abc1234", hso["additionalContext"])
        self.assertIn("/sweep-fix", hso["additionalContext"])

    def test_fix_payload_with_different_sha_reflects_that_sha_not_a_hardcode(self) -> None:
        payload = json.dumps(
            {
                "tool_input": {"command": 'git commit -m "fix(parser): x"'},
                "tool_response": {
                    "stdout": "[master 9f3e2d1] fix(parser): x\n"
                },
            }
        )
        r = run_hook(payload)
        self.assertEqual(r.returncode, 0)
        envelope = json.loads(r.stdout.splitlines()[0])
        additional_context = envelope["hookSpecificOutput"]["additionalContext"]
        self.assertIn("9f3e2d1", additional_context)
        self.assertNotIn("abc1234", additional_context)

    def test_feat_payload_emits_nothing(self) -> None:
        payload = json.dumps(
            {
                "tool_input": {"command": 'git commit -m "feat: add thing"'},
                "tool_response": {"stdout": "[master ee55ff6] feat: add thing\n"},
            }
        )
        r = run_hook(payload)
        self.assertEqual(r.returncode, 0)
        self.assertEqual(r.stdout, "")
        self.assertEqual(r.stderr, "")

    def test_non_git_commit_command_with_matching_output_emits_nothing(self) -> None:
        payload = json.dumps(
            {
                "tool_input": {"command": "echo '[master abc1234] fix: x'"},
                "tool_response": {"stdout": "[master abc1234] fix: x\n"},
            }
        )
        r = run_hook(payload)
        self.assertEqual(r.returncode, 0)
        self.assertEqual(r.stdout, "")
        self.assertEqual(r.stderr, "")


class TestMainNeverCrashesOnBadInput(unittest.TestCase):
    def test_malformed_json_stdin_exits_zero_with_no_output(self) -> None:
        r = run_hook("not json at all")
        self.assertEqual(r.returncode, 0)
        self.assertEqual(r.stdout, "")
        self.assertEqual(r.stderr, "")

    def test_empty_stdin_exits_zero_with_no_output(self) -> None:
        r = run_hook("")
        self.assertEqual(r.returncode, 0)
        self.assertEqual(r.stdout, "")
        self.assertEqual(r.stderr, "")

    def test_non_dict_tool_input_exits_zero_with_no_output(self) -> None:
        payload = json.dumps(
            {
                "tool_input": "not a dict",
                "tool_response": {"stdout": "[master abc1234] fix: x\n"},
            }
        )
        r = run_hook(payload)
        self.assertEqual(r.returncode, 0)
        self.assertEqual(r.stdout, "")
        self.assertEqual(r.stderr, "")

    def test_non_string_stdout_exits_zero_with_no_output(self) -> None:
        payload = json.dumps(
            {
                "tool_input": {"command": "git commit -m 'fix: x'"},
                "tool_response": {"stdout": 12345},
            }
        )
        r = run_hook(payload)
        self.assertEqual(r.returncode, 0)
        self.assertEqual(r.stdout, "")
        self.assertEqual(r.stderr, "")

    def test_null_tool_input_exits_zero_with_no_output(self) -> None:
        payload = json.dumps({"tool_input": None, "tool_response": {}})
        r = run_hook(payload)
        self.assertEqual(r.returncode, 0)
        self.assertEqual(r.stdout, "")
        self.assertEqual(r.stderr, "")

    def test_null_stdout_exits_zero_with_no_output(self) -> None:
        payload = json.dumps(
            {
                "tool_input": {"command": "git commit -m 'fix: x'"},
                "tool_response": {"stdout": None},
            }
        )
        r = run_hook(payload)
        self.assertEqual(r.returncode, 0)
        self.assertEqual(r.stdout, "")
        self.assertEqual(r.stderr, "")

    def test_null_tool_response_exits_zero_with_no_output(self) -> None:
        payload = json.dumps(
            {
                "tool_input": {"command": "git commit -m 'fix: x'"},
                "tool_response": None,
            }
        )
        r = run_hook(payload)
        self.assertEqual(r.returncode, 0)
        self.assertEqual(r.stdout, "")
        self.assertEqual(r.stderr, "")


class TestIsFixCommitUsesLastSummaryLineAcrossBodyShapes(unittest.TestCase):
    def test_last_line_wins_for_dash_capital_f_with_diffstat_trailer(self) -> None:
        cmd = 'git commit -F /tmp/msg.txt'
        out = (
            "[master 1111111] chore: earlier change\n"
            "[master abc1234] fix: handle empty input\n"
            " 1 file changed, 2 insertions(+)\n"
        )
        self.assertEqual(is_fix_commit(cmd, out), "abc1234")

    def test_last_line_wins_for_plain_commit_with_editor_body(self) -> None:
        cmd = "git commit"
        out = (
            "[master 1111111] chore: earlier change\n"
            "[master 9f3e2d1] fix: handle empty input\n"
            "\n"
            "Longer explanation written in the editor.\n"
            "With a second paragraph.\n"
        )
        self.assertEqual(is_fix_commit(cmd, out), "9f3e2d1")


def _fix_payload(sha: str) -> str:
    return json.dumps(
        {
            "tool_input": {"command": 'git commit -m "fix: x"'},
            "tool_response": {"stdout": f"[master {sha}] fix: x\n"},
        }
    )


def _reminder(sha: str) -> str:
    return (
        f"Commit {sha} looks like a fix. Search the codebase for the same bug "
        "pattern. If the /sweep-fix skill is installed, you can run "
        f"/sweep-fix {sha}."
    )


class TestReminderHonorsTheFlags(unittest.TestCase):
    disabled_warning = (
        "[HookDisabled] nag_sweep_fix is disabled via BUVIS_DISABLED_HOOKS\n"
    )

    def assert_reminds(self, r: subprocess.CompletedProcess[str], sha: str) -> None:
        self.assertEqual(r.returncode, 0)
        self.assertEqual(r.stderr, "")
        hso = json.loads(r.stdout)["hookSpecificOutput"]
        self.assertEqual(hso["hookEventName"], "PostToolUse")
        self.assertEqual(hso["additionalContext"], _reminder(sha))

    def test_no_flag_emits_the_exact_reminder_text(self) -> None:
        for sha in ("abc1234", "9f3e2d1"):
            with self.subTest(sha=sha):
                self.assert_reminds(run_hook(_fix_payload(sha)), sha)

    def test_disabled_hook_warns_and_emits_no_reminder(self) -> None:
        for listed in ("nag_sweep_fix", "other_hook, nag_sweep_fix ,third"):
            with self.subTest(listed=listed):
                r = run_hook(
                    _fix_payload("abc1234"), {"BUVIS_DISABLED_HOOKS": listed}
                )
                self.assertEqual(r.returncode, 0)
                self.assertEqual(r.stdout, "")
                self.assertEqual(r.stderr, self.disabled_warning)

    def test_disabled_hook_warns_before_it_reads_the_payload(self) -> None:
        for payload in ("", "not json at all"):
            with self.subTest(payload=payload):
                r = run_hook(payload, {"BUVIS_DISABLED_HOOKS": "nag_sweep_fix"})
                self.assertEqual(r.returncode, 0)
                self.assertEqual(r.stdout, "")
                self.assertEqual(r.stderr, self.disabled_warning)

    def test_other_or_empty_disabled_list_still_reminds(self) -> None:
        for listed in ("", "nag_sweep", "nag_sweep_fix_extra,other_hook"):
            with self.subTest(listed=listed):
                r = run_hook(
                    _fix_payload("5566778"), {"BUVIS_DISABLED_HOOKS": listed}
                )
                self.assert_reminds(r, "5566778")

    def test_dry_run_previews_the_reminder_on_stderr_only(self) -> None:
        for sha, value in (("abc1234", "1"), ("9f3e2d1", "yes")):
            with self.subTest(sha=sha):
                r = run_hook(_fix_payload(sha), {"BUVIS_HOOK_DRY_RUN": value})
                self.assertEqual(r.returncode, 0)
                self.assertEqual(r.stdout, "")
                self.assertEqual(
                    r.stderr,
                    f"[DryRun] nag_sweep_fix would remind: {_reminder(sha)}\n",
                )

    def test_blank_dry_run_value_still_reminds(self) -> None:
        for value in ("", "   "):
            with self.subTest(value=value):
                r = run_hook(_fix_payload("1122334"), {"BUVIS_HOOK_DRY_RUN": value})
                self.assert_reminds(r, "1122334")

    def test_dry_run_without_a_fix_sha_stays_silent(self) -> None:
        payload = json.dumps(
            {
                "tool_input": {"command": 'git commit -m "feat: x"'},
                "tool_response": {"stdout": "[master ee55ff6] feat: x\n"},
            }
        )
        r = run_hook(payload, {"BUVIS_HOOK_DRY_RUN": "1"})
        self.assertEqual(r.returncode, 0)
        self.assertEqual(r.stdout, "")
        self.assertEqual(r.stderr, "")

    def test_disabled_hook_gives_no_dry_run_preview(self) -> None:
        r = run_hook(
            _fix_payload("abc1234"),
            {"BUVIS_DISABLED_HOOKS": "nag_sweep_fix", "BUVIS_HOOK_DRY_RUN": "1"},
        )
        self.assertEqual(r.returncode, 0)
        self.assertEqual(r.stdout, "")
        self.assertEqual(r.stderr, self.disabled_warning)


if __name__ == "__main__":
    unittest.main()
