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

    def test_redirect_reaching_a_shell_without_dash_c_still_blocked(self) -> None:
        # A payload reaches a nested shell by here-string, by pipe and by
        # `sh -s` too, not only through `-c`. The quoted-span carve-out must
        # not apply to any of them.
        for cmd in (
            'echo "echo x > docs/dev/tmp/y" | bash',
            'bash <<< "echo x > docs/dev/tmp/y"',
            'sh -s <<< "echo x > docs/dev/tmp/y"',
            'bash -xc "echo x > docs/dev/tmp/y"',
        ):
            with self.subTest(command=cmd):
                r = run_hook(cmd)
                self.assertEqual(r.returncode, 2)
                self.assertIn("shell redirect", r.stderr)

    def test_redirect_inside_eval_payload_still_blocked(self) -> None:
        # `eval` runs its quoted argument, so the redirect inside it is real.
        r = run_hook("eval 'echo x > docs/dev/tmp/y'")
        self.assertEqual(r.returncode, 2)
        self.assertIn("shell redirect", r.stderr)

    def test_redirect_inside_command_substitution_in_quotes_still_blocked(
        self,
    ) -> None:
        # Command substitution inside a double-quoted span is a real nested
        # command, so the quoted-span carve-out must not apply even with no
        # shell/eval token present.
        for cmd in (
            'echo "$(echo x > docs/dev/tmp/y)"',
            'echo "`echo x > docs/dev/tmp/y`"',
        ):
            with self.subTest(command=cmd):
                r = run_hook(cmd)
                self.assertEqual(r.returncode, 2)

    def test_redirect_reaching_shell_glued_to_pipe_still_blocked(self) -> None:
        # shlex leaves an unspaced pipe glued to the shell name
        # (`"echo x > ..." |bash` tokenizes the segment as `|bash`, not
        # `bash`), so whole-command tokenizing misses it; per-segment
        # tokenizing must not.
        for cmd in (
            'echo "echo x > docs/dev/tmp/y"|bash',
            'echo "echo x > docs/dev/tmp/y" |bash',
            'echo "echo x > docs/dev/tmp/y"| bash',
        ):
            with self.subTest(command=cmd):
                r = run_hook(cmd)
                self.assertEqual(r.returncode, 2)

    def test_unparseable_quoting_fails_closed_and_blocks(self) -> None:
        # An unterminated quote makes the token scan unreliable, so the hook
        # must keep the stricter pre-carve-out view rather than fail open.
        r = run_hook('echo "x > docs/dev/tmp/y')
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

    def test_blocks_every_write_shape_into_working_trees(self) -> None:
        # Varied producers, file names, path depths and write operators: the
        # rule is "any shell write into either working tree", not a fixed list
        # of command strings.
        cases = [
            ("printf '%s' hi > docs/dev/tmp/notes.txt", "shell redirect"),
            (
                "date >> docs/dev/project-management/reviews/2026/r1.md",
                "shell redirect",
            ),
            ("jq . in.json &> docs/dev/tmp/a/b/c/deep.json", "shell redirect"),
            (
                "sed -n 1p a.txt >| docs/dev/project-management/meta/keeper.md",
                "shell redirect",
            ),
            ("echo hi 2> docs/dev/tmp/err.log", "shell redirect"),
            ("python3 gen.py | tee docs/dev/tmp/out/log.txt", "`tee` writes"),
            (
                "rg foo src | tee -a docs/dev/project-management/audits/a.md",
                "`tee` writes",
            ),
        ]
        for cmd, fragment in cases:
            with self.subTest(cmd=cmd):
                r = run_hook(cmd)
                self.assertEqual(r.returncode, 2)
                self.assertIn(fragment, r.stderr)

    def test_blocks_redirect_following_quoted_message(self) -> None:
        # A quoted argument earlier in the command does not neutralize a real
        # redirect that follows it; the command name is irrelevant.
        r = run_hook('git commit -m "note" > docs/dev/tmp/out.md')
        self.assertEqual(r.returncode, 2)
        self.assertIn("shell redirect", r.stderr)

    def test_blocks_tee_write_even_when_stdin_is_redirected(self) -> None:
        # `<` protects a READ from a working tree, not a write to one in the
        # same command: here `tee` writes into docs/dev/tmp.
        r = run_hook("tee docs/dev/tmp/x.md < /etc/hosts")
        self.assertEqual(r.returncode, 2)
        self.assertIn("`tee` writes", r.stderr)

    def test_blocks_redirect_without_space_after_operator(self) -> None:
        # Whitespace around the operator is optional in shell syntax.
        cases = [
            "echo x >docs/dev/tmp/f.md",
            "echo x >>docs/dev/tmp/f.md",
            "echo x 2>docs/dev/tmp/f.md",
        ]
        for cmd in cases:
            with self.subTest(cmd=cmd):
                r = run_hook(cmd)
                self.assertEqual(r.returncode, 2)
                self.assertIn("shell redirect", r.stderr)

    def test_dry_run_previews_redirect_block_without_blocking(self) -> None:
        # Dry run covers the redirect branch too, not just the tee branch.
        r = run_hook(
            "echo foo > docs/dev/project-management/x.md",
            env={"BUVIS_HOOK_DRY_RUN": "1"},
        )
        self.assertEqual(r.returncode, 0)
        self.assertIn(
            "[DryRun] block_working_document_redirects would block:", r.stderr
        )
        self.assertIn("tool=Bash", r.stderr)
        self.assertIn(
            "target=echo foo > docs/dev/project-management/x.md", r.stderr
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

    def test_allows_redirect_to_docs_outside_the_working_trees(self) -> None:
        # Only docs/dev/project-management/ and docs/dev/tmp/ are fenced; the
        # rest of docs/ is ordinary content.
        cases = [
            "echo x > docs/README.md",
            "echo x > docs/dev/guide.md",
            "echo x >> docs/dev/project-management-notes.md",
        ]
        for cmd in cases:
            with self.subTest(cmd=cmd):
                r = run_hook(cmd)
                self.assertEqual(r.returncode, 0)

    def test_allows_redirects_unrelated_to_working_documents(self) -> None:
        # The hook fences two directories, it does not police redirects.
        cases = [
            "ls > /tmp/out.txt",
            "echo x >> build/log.txt",
            "make 2> errs.txt",
            "cargo build | tee /tmp/build.log",
        ]
        for cmd in cases:
            with self.subTest(cmd=cmd):
                r = run_hook(cmd)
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

    def test_unrelated_hook_disabled_still_blocks_redirect(self) -> None:
        # Only this hook's own id switches it off.
        r = run_hook(
            "echo x > docs/dev/tmp/foo.txt",
            env={"BUVIS_DISABLED_HOOKS": "some_other_hook"},
        )
        self.assertEqual(r.returncode, 2)
        self.assertIn("shell redirect", r.stderr)


if __name__ == "__main__":
    unittest.main()
