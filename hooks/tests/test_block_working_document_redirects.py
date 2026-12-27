"""Tests for hooks/block_working_document_redirects.py."""

import json
import os
import subprocess
import sys
import unittest
from pathlib import Path

HOOK = Path(__file__).resolve().parents[1] / "block_working_document_redirects.py"
sys.path.insert(0, str(HOOK.parent))

import block_working_document_redirects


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

    def test_redirect_inside_payload_of_other_launchers_still_blocked(self) -> None:
        # `fish`, `csh` and `tcsh` take `-c` like the POSIX shells, `su -c`
        # runs its argument through a shell, `watch` hands its arguments to
        # `sh -c`, and `trap` runs its argument later. A subshell paren glued
        # to the shell name hides nothing. The quotes delimit a payload in each.
        for cmd in (
            'fish -c "echo x > docs/dev/tmp/y"',
            'csh -c "echo x > docs/dev/tmp/y"',
            'tcsh -c "echo x > docs/dev/tmp/y"',
            'ash -c "echo x > docs/dev/tmp/y"',
            'mksh -c "echo x > docs/dev/tmp/y"',
            'su -c "echo x > docs/dev/tmp/y"',
            'watch "echo x > docs/dev/tmp/y"',
            'watch -n 1 "echo x > docs/dev/tmp/y"',
            "trap 'echo x > docs/dev/tmp/y' EXIT",
            '(bash -c "echo x > docs/dev/tmp/y")',
        ):
            with self.subTest(command=cmd):
                r = run_hook(cmd)
                self.assertEqual(r.returncode, 2)
                self.assertIn("shell redirect", r.stderr)

    def test_escaped_quote_does_not_hide_an_active_redirect(self) -> None:
        # A backslash-escaped quote is a literal character. The quote regex
        # reads it as a delimiter, so the text between two of them is not
        # quoted and a redirect in it is real.
        cases = [
            ('echo \\"x > docs/dev/tmp/y; echo \\"', "shell redirect"),
            ("echo \\'x > docs/dev/tmp/y; echo \\'", "shell redirect"),
            ('echo \\"x | tee docs/dev/tmp/y; echo \\"', "`tee` writes"),
        ]
        for cmd, fragment in cases:
            with self.subTest(command=cmd):
                r = run_hook(cmd)
                self.assertEqual(r.returncode, 2)
                self.assertIn(fragment, r.stderr)

    def test_quote_characters_in_comments_do_not_hide_a_redirect(self) -> None:
        # A quote character in a comment delimits nothing, but the quote regex
        # pairs the two apostrophes across the lines and covers the operator.
        r = run_hook("# don't forget\necho x > docs/dev/tmp/y\n# it's done")
        self.assertEqual(r.returncode, 2)
        self.assertIn("shell redirect", r.stderr)

    def test_quote_characters_in_a_here_document_do_not_hide_a_redirect(self) -> None:
        # The body of a here-document is data: its apostrophe opens nothing,
        # but the quote regex pairs it with the one on the last line.
        r = run_hook("cat <<EOF\nit's here\nEOF\necho x > docs/dev/tmp/y\necho it's")
        self.assertEqual(r.returncode, 2)
        self.assertIn("shell redirect", r.stderr)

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

    def test_substitution_syntax_inside_single_quoted_message_allowed(self) -> None:
        # Substitution never runs inside single quotes, so a `$(` or a
        # backtick there is plain text and the message keeps its carve-out.
        for cmd in (
            "git commit -m 'block `> docs/dev/tmp/` redirects'",
            "git commit -m 'use $(x), not > docs/dev/tmp/'",
        ):
            with self.subTest(command=cmd):
                r = run_hook(cmd)
                self.assertEqual(r.returncode, 0)

    def test_quoted_message_keeps_its_carve_out_across_lines(self) -> None:
        # A newline inside or after a quoted message changes nothing, and a
        # `#` inside the message is not a comment.
        for cmd in (
            'git commit -m "docs: move plan\n\na.md -> docs/dev/tmp/a.md"',
            'git commit -m "block > docs/dev/tmp/"\n',
            'git commit -m "fix #12: block > docs/dev/tmp/"',
        ):
            with self.subTest(command=cmd):
                r = run_hook(cmd)
                self.assertEqual(r.returncode, 0)

    def test_runner_name_as_a_plain_word_keeps_the_carve_out(self) -> None:
        # `watch` runs a payload only as the command itself, not as the
        # subcommand of another program.
        r = run_hook('git commit -m "plans -> docs/dev/tmp/" && gh run watch')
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


class TestTextThatOnlyNamesARedirect(unittest.TestCase):
    """Only a write the shell would do is denied, not text that names one."""

    def assert_allowed(self, cmd: str) -> None:
        r = run_hook(cmd)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stderr, "")

    def assert_denied(self, cmd: str, fragment: str) -> None:
        r = run_hook(cmd)
        self.assertEqual(r.returncode, 2)
        self.assertIn(fragment, r.stderr)

    def test_allows_here_document_body_written_to_a_file(self) -> None:
        for body in (
            "echo x > docs/dev/tmp/y",
            "echo x | tee docs/dev/project-management/y.md",
        ):
            with self.subTest(body=body):
                self.assert_allowed(f"cat > a.sh <<'EOF'\n{body}\nEOF")

    def test_denies_here_document_body_fed_to_a_shell(self) -> None:
        for body, fragment in (
            ("echo x > docs/dev/tmp/y", "shell redirect"),
            ("echo x | tee docs/dev/project-management/y.md", "`tee` writes"),
        ):
            with self.subTest(body=body):
                self.assert_denied(f"bash <<'EOF'\n{body}\nEOF", fragment)

    def test_allows_shell_here_document_that_writes_beside_the_trees(self) -> None:
        self.assert_allowed("bash <<'EOF'\necho x > docs/dev/tmpfile\nEOF")

    def test_allows_write_named_only_in_a_comment(self) -> None:
        for cmd in (
            "echo a # > docs/dev/tmp/y",
            "echo a # | tee docs/dev/project-management/y.md",
        ):
            with self.subTest(cmd=cmd):
                self.assert_allowed(cmd)

    def test_denies_redirect_after_a_hash_that_starts_no_comment(self) -> None:
        for cmd in (
            "echo a#b > docs/dev/tmp/y",
            "echo '#' > docs/dev/project-management/y.md",
        ):
            with self.subTest(cmd=cmd):
                self.assert_denied(cmd, "shell redirect")

    def test_denies_real_redirect_that_follows_text_naming_one(self) -> None:
        for cmd in (
            "cat > a.sh <<'EOF'\necho x > docs/dev/tmp/y\nEOF\necho x > docs/dev/tmp/y",
            "echo a # > docs/dev/tmp/y\necho a > docs/dev/tmp/y",
        ):
            with self.subTest(cmd=cmd):
                self.assert_denied(cmd, "shell redirect")

    def test_allows_tee_as_an_argument_of_another_command(self) -> None:
        self.assert_allowed("echo tee docs/dev/tmp/y")

    def test_denies_tee_with_a_tree_path_among_several_targets(self) -> None:
        self.assert_denied(
            "echo a | tee /tmp/a docs/dev/tmp/y /tmp/b", "`tee` writes"
        )

    def test_reports_the_redirect_when_a_tee_applies_too(self) -> None:
        # The $"..." commands cannot be read exactly; the others can.
        for cmd in (
            'echo $"a" > $(pwd)/docs/dev/tmp/y; tee docs/dev/tmp/z',
            "echo a > docs/dev/tmp/y; tee docs/dev/tmp/z",
            "tee docs/dev/tmp/z; echo a > docs/dev/tmp/y",
        ):
            with self.subTest(cmd=cmd):
                r = run_hook(cmd)
                self.assertEqual(r.returncode, 2)
                self.assertIn("shell redirect", r.stderr)
                self.assertNotIn("`tee` writes", r.stderr)

    def test_denies_unreadable_command_that_names_a_tree_and_a_write(self) -> None:
        for cmd, fragment in (
            ('echo $"a" > $(pwd)/docs/dev/tmp/y', "shell redirect"),
            (
                'echo $"a" | tee $(pwd)/docs/dev/project-management/y.md',
                "`tee` writes",
            ),
        ):
            with self.subTest(cmd=cmd):
                self.assert_denied(cmd, fragment)

    def test_allows_unreadable_command_without_both_a_tree_and_a_write(self) -> None:
        for cmd in (
            'echo $"a" > $(pwd)/docs/dev/tmpfile',
            'echo $"a" $(pwd)/docs/dev/tmp/y',
            'echo $"a" committee $(pwd)/docs/dev/tmp/y',
        ):
            with self.subTest(cmd=cmd):
                self.assert_allowed(cmd)

    def test_allows_unreadable_read_whose_redirects_write_no_file(self) -> None:
        for cmd in (
            "a=(1 2); ls docs/dev/tmp/ 2>/dev/null",
            "f() { ls docs/dev/tmp/ 2>&1; }; f",
            "a=(1 2); ls docs/dev/tmp/ >&2",
            "f() { ls docs/dev/tmp/ >/dev/null 2>&1; }; f",
            "a=(1); ls docs/dev/tmp/ &>/dev/null; ls >> /dev/null",
            "a=(1); ls docs/dev/tmp/ 3>&-",
            "f() { python3 -c 'def g() -> int: 1' docs/dev/tmp/y; }; f",
            'a=(1); bash -c "ls docs/dev/tmp/ 2>/dev/null"',
            'f() { bash -c "ls docs/dev/tmp/ 2>&1"; }; f',
            "a=(1); ls docs/dev/tmp/ 2>& 1",
            'a=(1); ls docs/dev/tmp/ 2>"/dev/null"',
        ):
            with self.subTest(cmd=cmd):
                self.assert_allowed(cmd)

    def test_denies_unreadable_write_beside_harmless_redirects(self) -> None:
        for cmd in (
            "f() { echo x > docs/dev/tmp/y; }; f",
            'a=(1); echo x > "$(git rev-parse --show-toplevel)/docs/dev/tmp/y"',
            "f() { ls 2>&1; echo x > docs/dev/tmp/y 2>/dev/null; }; f",
            "a=(1); echo x >&2docs/dev/tmp/y",
            "a=(1); echo x > /dev/null/../../docs/dev/tmp/y",
            "a=(1); echo x -> docs/dev/tmp/y",
            'a=(1); echo x -> "$(pwd)/docs/dev/tmp/y"',
            'a=(1); echo x >"/dev/null/../../docs/dev/tmp/y"',
        ):
            with self.subTest(cmd=cmd):
                self.assert_denied(cmd, "shell redirect")

    def test_allows_unreadable_command_that_writes_beside_the_trees(self) -> None:
        for cmd in (
            "a=(1 2); rg x docs/dev/tmp/ > /tmp/out.txt",
            'files=(a b); rg -l x docs/dev/project-management/reviews > "$TMPDIR/hits.txt"',
            'f() { rg x "$(pwd)/docs/dev/tmp/" >> "$(mktemp -d)/out.txt"; }; f',
            "a=(1); ls > /tmp/out.txt; ls docs/dev/tmp/",
            "a=(1); rg x > /tmp/out.txt docs/dev/tmp/",
            "a=(1); sort > /tmp/out.txt < docs/dev/tmp/in.txt",
            "a=(1); awk '$1 > 5' docs/dev/tmp/in.txt",
            "a=(1); rg 'a -> b' docs/dev/tmp/; echo 'done'",
            "a=(1); rg 'x `a > b` y' docs/dev/tmp/ `date`",
            'a=(1); echo x >/dev/null"$p" docs/dev/tmp/y',
            'a=(1); echo x >"/dev/null$p" docs/dev/tmp/y',
            # As in a command that can be read, the folder of `cd` does not count.
            "f() { cd docs/dev/tmp/ && echo x -> notes; }; f",
            "a=(1); ls docs/dev/tmp/ | tee /tmp/out.txt",
            'a=(1); ls docs/dev/tmp/ | tee "$(mktemp -d)/out.txt"; ls docs/dev/tmp/',
            "a=(1); tee /tmp/out.txt < docs/dev/tmp/in.txt",
            "a=(1); ls > >(rg -f docs/dev/tmp/words)",
            "a=(1); ls | tee >(rg -f docs/dev/tmp/words)",
            'a=(1); ls | tee "$(dirname "$(dirname "$(pwd)")")/out"; ls docs/dev/tmp/y',
        ):
            with self.subTest(cmd=cmd):
                self.assert_allowed(cmd)

    def test_denies_unreadable_write_with_a_computed_target(self) -> None:
        for cmd in (
            'a=(1); echo x > "$(git rev-parse --show-toplevel)"/docs/dev/tmp/y',
            'a=(1); echo x >> "$(dirname "$(git rev-parse --git-dir)")/docs/dev/tmp/y"',
            "a=(1); echo x > `git rev-parse --show-toplevel`/docs/dev/tmp/y",
            "a=(1); echo x > \\\n  $(pwd)/docs/dev/tmp/y",
            "a=(1); echo x >| $(pwd)/docs/dev/tmp/y",
            "a=(1); make &> $(pwd)/docs/dev/tmp/y",
            'a=(1); ls > "/data/Notes(old)/docs/dev/tmp/y"',
            'a=(1); ls > "$(dirname "$(dirname "$(dirname "$(pwd)")")")/docs/dev/tmp/y"',
        ):
            with self.subTest(cmd=cmd):
                self.assert_denied(cmd, "shell redirect")
        for cmd in (
            'a=(1); ls | tee "$(git rev-parse --show-toplevel)/docs/dev/tmp/y"',
            'a=(1); ls | tee "/data/Notes (old)/docs/dev/tmp/y"',
            'a=(1); ls | tee "$(dirname "$(dirname "$(dirname "$(pwd)")")")/docs/dev/tmp/y"',
            "a=(1); ls | tee -a /tmp/a > /dev/null $(pwd)/docs/dev/tmp/y",
        ):
            with self.subTest(cmd=cmd):
                self.assert_denied(cmd, "`tee` writes")

    def test_denies_write_that_follows_too_many_payloads_to_read(self) -> None:
        harmless = "; ".join(f"bash -c 'echo {n}'" for n in range(70))
        self.assert_denied(
            f"{harmless}; bash -c 'echo x > docs/dev/tmp/y'", "shell redirect"
        )

    def test_allows_harmless_redirect_that_follows_too_many_payloads_to_read(
        self,
    ) -> None:
        harmless = "; ".join(f"bash -c 'echo {n}'" for n in range(70))
        self.assert_allowed(f"{harmless}; bash -c 'ls docs/dev/tmp/ 2>/dev/null'")

    def test_denies_tee_that_follows_too_many_payloads_to_read(self) -> None:
        harmless = "; ".join(f"bash -c 'echo {n}'" for n in range(70))
        self.assert_denied(
            f"{harmless}; bash -c 'echo x | tee docs/dev/tmp/y'", "`tee` writes"
        )

    def test_denies_unreadable_payload_that_names_a_tree_and_a_write(self) -> None:
        # The outer command reads fine; only the payload does not.
        for cmd, fragment in (
            ("bash -c 'echo $\"a\" > $(pwd)/docs/dev/tmp/y'", "shell redirect"),
            ("bash -c 'echo $\"a\" | tee $(pwd)/docs/dev/tmp/y'", "`tee` writes"),
        ):
            with self.subTest(cmd=cmd):
                self.assert_denied(cmd, fragment)

    def test_denies_tree_path_that_does_not_start_the_target(self) -> None:
        for cmd, fragment in (
            ("echo x > /repo/docs/dev/tmp/y", "shell redirect"),
            ("echo x > ./docs/dev/tmp/y", "shell redirect"),
            ("echo x | tee /repo/docs/dev/tmp/y", "`tee` writes"),
        ):
            with self.subTest(cmd=cmd):
                self.assert_denied(cmd, fragment)

    def test_denies_second_redirect_of_a_command(self) -> None:
        self.assert_denied("make > /tmp/out 2> docs/dev/tmp/err.log", "shell redirect")

    def test_denies_less_common_write_operators(self) -> None:
        for cmd in (
            "echo x &>> docs/dev/tmp/y",
            "echo x >& docs/dev/tmp/y",
            "echo x 1<> docs/dev/tmp/y",
        ):
            with self.subTest(cmd=cmd):
                self.assert_denied(cmd, "shell redirect")

    def test_allows_here_string_that_names_a_tree(self) -> None:
        self.assert_allowed('cat <<< "docs/dev/tmp/y"')

    def test_denies_second_tee_of_a_command(self) -> None:
        self.assert_denied(
            "echo a | tee /tmp/a; echo b | tee docs/dev/tmp/y", "`tee` writes"
        )

    def test_denies_tee_run_by_sudo_or_by_full_path(self) -> None:
        for cmd in (
            "echo a | sudo tee docs/dev/tmp/y",
            "echo a | /usr/bin/tee docs/dev/tmp/y",
        ):
            with self.subTest(cmd=cmd):
                self.assert_denied(cmd, "`tee` writes")

    def test_allows_too_many_payloads_that_name_no_tree(self) -> None:
        harmless = "; ".join(f"bash -c 'echo {n}'" for n in range(70))
        self.assert_allowed(f"{harmless}; bash -c 'echo x > docs/dev/tmpfile'")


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
    {"tool_input": {"command": "echo x > /tmp/x.md"}},
    {"tool_input": {"command": "echo x > docs/README.md"}},
    {"tool_input": {"command": "echo x > docs/dev/project-management-notes.md"}},
]
PARITY_BLOCK = [
    {"tool_input": {"command": "echo x > docs/dev/tmp/x.md"}},
    {"tool_input": {"command": "echo x > docs/dev/project-management/x.md"}},
    {"tool_input": {"command": "echo foo | tee docs/dev/tmp/x.md"}},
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
                actual = block_working_document_redirects.run(payload)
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

    def test_run_reports_shell_redirect_reason_on_stderr(self) -> None:
        code, out, err = block_working_document_redirects.run(
            {"tool_input": {"command": "echo x > docs/dev/tmp/x.md"}}
        )
        self.assertEqual(code, 2)
        self.assertEqual(out, "")
        self.assertIn("shell redirect", err)

    def test_run_allows_same_shape_as_blocked_payload_when_target_is_outside(
        self,
    ) -> None:
        blocked = block_working_document_redirects.run(
            {"tool_input": {"command": "echo x > docs/dev/tmp/x.md"}}
        )
        allowed = block_working_document_redirects.run(
            {"tool_input": {"command": "echo x > docs/README.md"}}
        )
        self.assertEqual(blocked[0], 2)
        self.assertEqual(allowed, (0, "", ""))


if __name__ == "__main__":
    unittest.main()
