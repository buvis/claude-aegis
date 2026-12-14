"""Tests for hooks/block_working_document_redirects.py."""

import json
import os
import subprocess
import sys
import unittest
from pathlib import Path

HOOK = Path(__file__).resolve().parents[1] / "block_working_document_redirects.py"


def run_hook(
    cmd: str | None, env: dict[str, str] | None = None
) -> subprocess.CompletedProcess[str]:
    if cmd is None:
        payload = ""
    else:
        payload = json.dumps({"tool_input": {"command": cmd}})
    run_env = None
    if env is not None:
        run_env = {**os.environ, **env}
    return subprocess.run(
        [sys.executable, str(HOOK)],
        input=payload,
        capture_output=True,
        text=True,
        timeout=5,
        env=run_env,
    )


class TestBlocks(unittest.TestCase):
    def test_blocks_single_gt_redirect(self) -> None:
        r = run_hook("echo foo > docs/dev/project-management/x.md")
        self.assertEqual(r.returncode, 2)
        self.assertIn("shell redirect", r.stderr)

    def test_blocks_double_gt_redirect(self) -> None:
        r = run_hook("echo foo >> docs/dev/project-management/x.md")
        self.assertEqual(r.returncode, 2)
        self.assertIn("shell redirect", r.stderr)

    def test_blocks_amp_gt_redirect(self) -> None:
        r = run_hook("echo foo &> docs/dev/project-management/x.md")
        self.assertEqual(r.returncode, 2)

    def test_blocks_redirect_with_spaces(self) -> None:
        r = run_hook("cat README.md   >   docs/dev/project-management/foo.md")
        self.assertEqual(r.returncode, 2)

    def test_blocks_tee_to_project_management(self) -> None:
        r = run_hook("echo foo | tee docs/dev/project-management/x.md")
        self.assertEqual(r.returncode, 2)
        self.assertIn("tee", r.stderr)

    def test_blocks_tee_a_flag(self) -> None:
        r = run_hook("echo foo | tee -a docs/dev/project-management/x.md")
        self.assertEqual(r.returncode, 2)

    def test_blocks_redirect_into_nested_project_management(self) -> None:
        r = run_hook("echo foo > docs/dev/project-management/prds/wip/note.md")
        self.assertEqual(r.returncode, 2)

    def test_blocks_noclobber_override(self) -> None:
        # `>|` is a real write redirect (noclobber override).
        r = run_hook("echo foo >| docs/dev/project-management/x.md")
        self.assertEqual(r.returncode, 2)

    def test_blocks_double_quoted_redirect_target(self) -> None:
        # A quoted path is a normal redirect target (required for spaces).
        r = run_hook('echo foo > "docs/dev/project-management/x.md"')
        self.assertEqual(r.returncode, 2)

    def test_blocks_single_quoted_redirect_target(self) -> None:
        r = run_hook("echo foo > 'docs/dev/project-management/x.md'")
        self.assertEqual(r.returncode, 2)

    def test_blocks_redirect_to_dev_tmp(self) -> None:
        r = run_hook("echo foo > docs/dev/tmp/x.md")
        self.assertEqual(r.returncode, 2)

    def test_blocks_tee_to_dev_tmp(self) -> None:
        r = run_hook("echo foo | tee docs/dev/tmp/x.md")
        self.assertEqual(r.returncode, 2)

    def test_redirect_inside_shell_c_payload_still_blocked(self) -> None:
        # The quotes delimit a `-c` payload the nested shell runs, so the
        # redirect inside them is real.
        r = run_hook('bash -c "echo x > docs/dev/tmp/y"')
        self.assertEqual(r.returncode, 2)
        self.assertIn("shell redirect", r.stderr)

    def test_dry_run_previews_block_without_blocking(self) -> None:
        r = run_hook(
            "echo foo | tee docs/dev/project-management/x.md",
            env={"BUVIS_HOOK_DRY_RUN": "1"},
        )
        self.assertEqual(r.returncode, 0)
        self.assertIn(
            "[DryRun] block_working_document_redirects would block:", r.stderr
        )
        self.assertIn("tool=Bash", r.stderr)
        self.assertIn(
            "target=echo foo | tee docs/dev/project-management/x.md", r.stderr
        )


class TestAllows(unittest.TestCase):
    def test_allows_redirect_to_tmp(self) -> None:
        r = run_hook("echo foo > /tmp/x.md")
        self.assertEqual(r.returncode, 0)

    def test_allows_read_of_project_management(self) -> None:
        r = run_hook("cat docs/dev/project-management/foo.md")
        self.assertEqual(r.returncode, 0)

    def test_allows_grep_in_project_management(self) -> None:
        r = run_hook("grep -r foo docs/dev/project-management/")
        self.assertEqual(r.returncode, 0)

    def test_allows_tee_reading_from_project_management(self) -> None:
        # Reads FROM docs/dev/project-management and writes elsewhere; no write into docs/dev/project-management.
        r = run_hook("tee /tmp/a < docs/dev/project-management/x.md")
        self.assertEqual(r.returncode, 0)

    def test_redirect_operator_inside_quoted_message_allowed(self) -> None:
        # The `>` sits inside the quoted commit message, so it is plain text.
        r = run_hook('git commit -m "block > docs/dev/tmp/"')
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


class TestDisabled(unittest.TestCase):
    def test_disabled_via_env_allows_blockable_redirect(self) -> None:
        env = dict(os.environ, BUVIS_DISABLED_HOOKS="block_working_document_redirects")
        payload = json.dumps(
            {"tool_input": {"command": "echo x > docs/dev/tmp/foo.txt"}}
        )
        r = subprocess.run(
            [sys.executable, str(HOOK)],
            input=payload,
            capture_output=True,
            text=True,
            timeout=5,
            env=env,
        )
        self.assertEqual(r.returncode, 0)
        self.assertIn(
            "[HookDisabled] block_working_document_redirects is disabled via "
            "BUVIS_DISABLED_HOOKS",
            r.stderr,
        )


if __name__ == "__main__":
    unittest.main()
