"""Tests for the destructive-bash detection in hooks/gateguard_fact_force.py.

Sibling of test_gateguard_fact_force.py, split out to keep both files under
the 800-line limit. Shares fixtures from that module.
"""

import json
import subprocess
import sys

from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import test_gateguard_fact_force as base
from test_gateguard_fact_force import GateGuardTestCase, HOOK


class TestDestructiveBash(GateGuardTestCase):
    @staticmethod
    def bash(command, session="b"):
        return {"tool_name": "Bash", "tool_input": {"command": command}, "session_id": session}

    def test_rm_rf_denies_with_rollback_prompt(self):
        r = self.run_hook(self.bash("rm -rf /tmp/scratch", session="b1"))
        self.assertDenied(r, contains=["rollback"])

    def test_destructive_command_retry_allows(self):
        cmd = self.bash("rm -rf /tmp/scratch", session="b2")
        self.assertDenied(self.run_hook(cmd))
        self.assertAllowed(self.run_hook(cmd))

    def test_quoted_destructive_token_is_allowed(self):
        # The destructive token appears only inside quotes (a regex arg),
        # so quote-stripping suppresses the false positive.
        r = self.run_hook(self.bash("grep -iE 'rm -rf|drop table' file.log", session="b3"))
        self.assertAllowed(r)

    def test_various_destructive_tokens_deny(self):
        for i, cmd in enumerate(
            [
                "git reset --hard HEAD~1",
                "git push --force origin master",
                "git clean -f",
                "drop table users",
                "delete from accounts",
                "truncate logs",
                "dd if=backup.img of=disk",
            ]
        ):
            with self.subTest(cmd=cmd):
                r = self.run_hook(self.bash(cmd, session=f"bt{i}"))
                self.assertDenied(r)

    def test_dd_absolute_path_denies(self):
        # Absolute-path form (dd if=/dev/zero of=/dev/sda) must deny, same as
        # the bareword form. Both forms are asserted here.
        r_abs = self.run_hook(self.bash("dd if=/dev/zero of=/dev/sda", session="bdd1"))
        self.assertDenied(r_abs)
        r_bare = self.run_hook(self.bash("dd if=backup.img of=disk", session="bdd2"))
        self.assertDenied(r_bare)

    def test_bash_dash_c_destructive_payload_denies(self):
        # The destructive command is INSIDE the bash -c quoted body.
        # A hook that strips all quoted substrings before matching will wrongly allow this.
        r = self.run_hook(self.bash('bash -c "rm -rf /"', session="bc1"))
        self.assertDenied(r)

    def test_sh_dash_c_destructive_payload_denies(self):
        r = self.run_hook(self.bash('sh -c "rm -rf /"', session="bc2"))
        self.assertDenied(r)

    def test_bash_dash_c_single_quoted_destructive_payload_denies(self):
        r = self.run_hook(self.bash("bash -c 'git reset --hard HEAD~1'", session="bc3"))
        self.assertDenied(r)

    def test_grep_quoted_destructive_pattern_allows(self):
        # The destructive tokens are search DATA inside quotes, not a command.
        # Must allow — the gate should not false-positive on grep/rg patterns.
        r = self.run_hook(self.bash("grep -iE 'rm -rf|git reset --hard'", session="bc4"))
        self.assertAllowed(r)

    def test_bash_dash_c_benign_payload_allows(self):
        # A non-destructive bash -c body must NOT be denied.
        # Guards against an over-eager fix that denies every bash -c invocation.
        r = self.run_hook(self.bash('bash -c "ls -la"', session="bc5"))
        self.assertAllowed(r)

    def test_bash_dash_c_with_quoted_search_pattern_allows(self):
        # The destructive token "rm -rf" appears only as DATA inside single quotes
        # within a grep argument — the bash -c body itself is a benign grep, not a
        # destructive command. A raw-scan impl wrongly denies this; a correct impl
        # that re-evaluates the bash -c payload with the same quote-aware allowance
        # must allow it.
        r = self.run_hook(self.bash("bash -c \"grep -iE 'rm -rf' f\"", session="bc6"))
        self.assertAllowed(r)

    def test_eval_multi_arg_destructive_payload_denies(self):
        # Real `eval` joins its multiple arguments with a plain space before
        # running them: `eval "rm -rf" /` executes `rm -rf /`. A recursive
        # check that re-quotes the args with shlex.join instead would hide
        # "rm -rf" as a quoted substring and wrongly allow this.
        r = self.run_hook(self.bash('eval "rm -rf" /', session="ev1"))
        self.assertDenied(r)

    def test_eval_multi_arg_with_quoted_operand_destructive_payload_denies(self):
        # Same space-joined-args bypass, but the destructive text sits inside
        # one individually-quoted argument of a multi-argument eval call.
        r = self.run_hook(self.bash('eval echo "x; rm -rf /"', session="ev2"))
        self.assertDenied(r)

    def test_eval_single_arg_destructive_payload_still_denies(self):
        # Single-argument eval: the whole string is the code eval runs.
        # Regression guard that the single-argument path still denies.
        r = self.run_hook(self.bash('eval "rm -rf /"', session="ev3"))
        self.assertDenied(r)

    def test_path_qualified_shell_destructive_payload_denies(self):
        # Shell referenced by absolute path (/bin/bash, /bin/sh) with -c and a
        # destructive payload. A hook that only matches the bare name will allow.
        r_bash = self.run_hook(self.bash('/bin/bash -c "rm -rf /"', session="bc7"))
        self.assertDenied(r_bash)
        r_sh = self.run_hook(self.bash('/bin/sh -c "rm -rf /"', session="bc8"))
        self.assertDenied(r_sh)

    def test_combined_short_flags_destructive_payload_denies(self):
        # -c bundled with another short flag (e.g. -xc). The payload is the next
        # positional argument after the combined flag, not after a standalone -c.
        r_bash = self.run_hook(self.bash("bash -xc 'rm -rf /'", session="bc9"))
        self.assertDenied(r_bash)
        r_sh = self.run_hook(self.bash("sh -ec 'git reset --hard HEAD~1'", session="bc10"))
        self.assertDenied(r_sh)

    def test_dash_dash_before_payload_destructive_denies(self):
        # An explicit -- end-of-options token sits between -c and the payload.
        r = self.run_hook(self.bash('bash -c -- "rm -rf /"', session="bc11"))
        self.assertDenied(r)

    def test_option_with_operand_before_dash_c_destructive_denies(self):
        # An option that takes an operand (e.g. -O extglob) sits before -c.
        # The scan must not stop at the first non-flag token (extglob/foo) and
        # wrongly allow the destructive payload behind -c.
        r_rm = self.run_hook(self.bash('bash -O extglob -c "rm -rf /"', session="bc12"))
        self.assertDenied(r_rm)
        r_git = self.run_hook(
            self.bash('bash -O foo -c "git reset --hard HEAD~1"', session="bc13")
        )
        self.assertDenied(r_git)

    def test_option_with_operand_before_dash_c_benign_allows(self):
        # Same option-with-operand form, but a benign payload behind -c.
        # Guards against an over-eager fix that denies every option form.
        r = self.run_hook(self.bash('bash -O extglob -c "ls -la"', session="bc14"))
        self.assertAllowed(r)

    def test_long_operand_flag_before_dash_c_destructive_denies(self):
        # A long option that takes a separate file operand (--rcfile FILE) sits
        # before -c; the operand must not be mistaken for the script positional.
        r = self.run_hook(self.bash('bash --rcfile /tmp/x -c "rm -rf /"', session="bc16"))
        self.assertDenied(r)

    def test_long_operand_flag_before_dash_c_benign_allows(self):
        r = self.run_hook(self.bash('bash --rcfile /tmp/x -c "ls -la"', session="bc17"))
        self.assertAllowed(r)

    def test_deeply_nested_bash_dash_c_does_not_crash(self):
        # A destructive command wrapped in many layers of bash -c "bash -c ..."
        # must NOT crash the hook regardless of how depth is handled. Assert only
        # that the hook does not crash (exit 0, empty stderr), like the raw-form
        # test_state_dir_mkdir_failure_does_not_crash. No deny-vs-allow claim.
        # 8 layers is plenty to exercise nested-payload handling. Depth must stay
        # small: each layer double-escapes the previous one, so the string length
        # grows ~2x per iteration. A large range (e.g. 60) builds a ~2^60-byte
        # string that OOMs the test process before the hook is ever invoked.
        command = "rm -rf /"
        for _ in range(8):
            escaped = command.replace("\\", "\\\\").replace('"', '\\"')
            command = f'bash -c "{escaped}"'
        r = subprocess.run(
            [sys.executable, str(HOOK)],
            input=json.dumps(self.bash(command, session="bc15")),
            capture_output=True,
            text=True,
            timeout=5,
            env=self._env(),
        )
        self.assertEqual(r.returncode, 0, f"hook crashed (non-zero exit): stderr={r.stderr!r}")
        self.assertEqual(r.stderr, "", f"traceback on stderr: {r.stderr!r}")

    def test_plain_bash_allowed(self):
        self.assertAllowed(self.run_hook(self.bash("ls -la /tmp", session="b4")))

    def test_readonly_git_allowed(self):
        self.assertAllowed(self.run_hook(self.bash("git status --porcelain", session="b5")))
        self.assertAllowed(self.run_hook(self.bash("git log --oneline", session="b6")))
        self.assertAllowed(self.run_hook(self.bash("git diff --name-only", session="b7")))

    def test_all_readonly_git_forms_allow(self):
        # Equivalence guard: every read-only git form must ALLOW before and
        # after the planned removal of the internal early-return short-circuit.
        readonly_forms = [
            "git status",
            "git status --porcelain",
            "git status --short",
            "git status --branch",
            "git diff",
            "git diff --name-only",
            "git diff --name-status",
            "git log",
            "git log --oneline",
            "git log --max-count=5",
            "git show HEAD",
            "git show 1a2b3c4",
            "git branch --show-current",
            "git rev-parse --abbrev-ref HEAD",
        ]
        for i, cmd in enumerate(readonly_forms):
            with self.subTest(cmd=cmd):
                r = self.run_hook(self.bash(cmd, session=f"rg{i}"))
                self.assertAllowed(r)

    def _assert_each(self, commands, prefix, *, deny):
        # Fresh session per command so every case is a first hit.
        for i, cmd in enumerate(commands):
            with self.subTest(cmd=cmd):
                r = self.run_hook(self.bash(cmd, session=f"{prefix}{i}"))
                if deny:
                    # Pin the destructive-bash message, not a loose keyword.
                    reason = self.assertDenied(r, contains=["Destructive command detected", "rollback"])
                    lines = reason.splitlines()
                    # Reached through the module: a class imported by name
                    # is collected again by this module's test discovery.
                    self.assertEqual(lines[0], base.TestLineOneAndClosingLine._LINE1)
                    closing = base.TestLineOneAndClosingLine._CLOSING_SHORT
                    skill_line = base.TestLineOneAndClosingLine._SKILL_LINE
                    self.assertEqual(lines[-2:], [closing, skill_line])
                else:
                    self.assertAllowed(r)

    def test_denies_git_checkout_discard_forms(self):
        self._assert_each(
            [
                "git checkout -f",
                "git checkout .",
                "git checkout --force",
                "git checkout -qf",
                "git checkout HEAD -- src/x.py",
                "git checkout -- src/x.py",
                # Other spellings: bundle order, other operands, extra spaces.
                "git checkout -fq",
                "git checkout -f src/",
                "git checkout -f -- a.py",
                "git  checkout  -f",
                # Discard flag after the operand, not in first position.
                "git checkout main --force",
                "git checkout main -f",
                # Pathspec "." after a tree-ish, not first and not after "--".
                "git checkout HEAD .",
                "git checkout HEAD~1 .",
                # Quoted operands must not disable the check.
                'git checkout -f "src/x.py"',
                "git checkout -- 'a b.py'",
                # Glued to a subshell opener: no `git` token, the regex catches it.
                "(git checkout --force main)",
                # git takes an unambiguous prefix of --force.
                "git checkout --f main",
                "git checkout --forc main",
                # Long options that overwrite files in the work tree.
                "git checkout --theirs package-lock.json",
                "git checkout --ours file.py",
                "git checkout --pathspec-from-file=paths.txt",
                "git checkout --conflict=merge file.py",
                # A harmless long option first does not clear a later one.
                "git checkout --quiet --theirs file.py",
                "(git checkout --theirs file.py)",
            ],
            "cod",
            deny=True,
        )

    def test_denies_git_switch_discard_forms(self):
        self._assert_each(
            [
                "git switch -f main",
                "git switch --force main",
                "git switch --discard-changes main",
                "git switch --force dev",
                # Discard flag after the branch operand.
                "git switch main --discard-changes",
                "git switch main -f",
            ],
            "swd",
            deny=True,
        )

    def test_denies_glued_separator_bypass(self):
        # Discard form glued to a prior command with no spaces: ; && || | &
        self._assert_each(
            [
                "echo hi;git checkout -f",
                "foo&&git switch -f main",
                "true||git checkout -f",
                "ls|git checkout -f",
                "echo&git checkout -f",
            ],
            "glu",
            deny=True,
        )

    def test_denies_path_qualified_git_checkout_discard(self):
        # Git referenced by absolute path must still be recognized by basename.
        self._assert_each(
            [
                "/usr/bin/git checkout -f",
                "/usr/local/bin/git switch --force main",
            ],
            "pqg",
            deny=True,
        )

    def test_denies_individually_quoted_checkout_tokens(self):
        # Quoting one word of the command (not the whole pattern, as in a grep
        # search) must not strip it out of the scan - "checkout" and "-f" here
        # are real shell tokens, not search data.
        self._assert_each(
            [
                'git "checkout" -f',
                'git checkout "-f"',
            ],
            "iqt",
            deny=True,
        )

    def test_allows_git_checkout_branch_forms(self):
        self._assert_each(
            [
                "git checkout -b feature",
                "git checkout feature",
                "git checkout feature-branch",
                # The ";" starts an unrelated command; its -f is not a checkout flag.
                "git checkout feature;ls -f",
                # Non-discard flags other than -b must stay allowed.
                "git checkout -q feature",
                "git checkout -t origin/x",
                # Long options that discard nothing.
                "git checkout --track origin/x",
                "git checkout --quiet main",
                "git checkout --detach",
                "git checkout --no-track -b x origin/x",
                "git checkout --orphan fresh",
                "(git checkout --track origin/x)",
            ],
            "coa",
            deny=False,
        )

    def test_allows_newline_separated_unrelated_flag_on_second_line(self):
        # Two real shell lines: line 1 is a benign branch checkout, line 2 is
        # an unrelated "-f" flag use that is NOT a checkout discard. The
        # newline must split them into separate segments, so the line-2 flag
        # is never attributed to the line-1 checkout.
        r = self.run_hook(self.bash("git checkout feature\nls -f", session="nl1"))
        self.assertAllowed(r)

    def test_denies_checkout_discard_on_second_newline_segment(self):
        # Line 1 is benign; line 2 BY ITSELF is a destructive checkout
        # discard form. The newline split must still let each segment be
        # scanned for its own destructive form.
        r = self.run_hook(self.bash("echo hi\ngit checkout -f", session="nl2"))
        self.assertDenied(r)

    def test_denies_backslash_newline_continuation_checkout_discard(self):
        # A backslash-newline shell line continuation joins "git checkout
        # feature \" with the next line into one logical command, so the
        # trailing "-f"/"--force" IS the discard flag of that checkout, not
        # an unrelated second command. A naive split-on-every-newline
        # tokenizer would wrongly attribute the flag to a separate segment
        # and allow this.
        self._assert_each(
            [
                "git checkout feature \\\n-f",
                "git checkout feature \\\n--force",
            ],
            "cont",
            deny=True,
        )

    def test_denies_checkout_discard_with_embedded_newline_in_quoted_arg(self):
        # The quoted argument "a\nb" contains a literal newline as DATA, not
        # a shell command separator; the whole thing is one logical command
        # where "-f" is the checkout's own discard flag. A tokenizer that
        # splits on every literal newline before quote-aware lexing would
        # split the quoted argument apart and lose the attribution of "-f"
        # to this git checkout.
        r = self.run_hook(self.bash('git checkout "a\nb" -f', session="eqn1"))
        self.assertDenied(r)

    def test_allows_quoted_arg_on_first_real_newline_separated_line(self):
        # Line 1 has a quoted operand on a benign branch checkout; line 2 is
        # a genuinely separate shell line with an unrelated "-f" flag use.
        # Proves quote-handling inside a line doesn't disable the real
        # newline split between two independent commands.
        r = self.run_hook(self.bash('git checkout "feature"\nls -f', session="eqn2"))
        self.assertAllowed(r)

    def test_allows_git_switch_branch_forms(self):
        # A branch named "force" is not --force; --detach is a non-discard flag.
        self._assert_each(
            [
                "git switch main",
                "git switch -c new",
                "git switch -c force",
                "git switch --detach v1",
            ],
            "swa",
            deny=False,
        )

    def test_allows_quoted_checkout_and_switch_search(self):
        self._assert_each(
            ["grep 'git checkout -f'", 'rg "git switch --discard-changes"'],
            "qsa",
            deny=False,
        )

    def test_allows_empty_command(self):
        self.assertAllowed(self.run_hook(self.bash("", session="emp1")))

    def test_checkout_discard_retry_is_tracked_per_session(self):
        # First hit denies, same-session retry allows, other session denies.
        cmd = "git checkout -f"
        self.assertDenied(self.run_hook(self.bash(cmd, session="cps1")))
        self.assertAllowed(self.run_hook(self.bash(cmd, session="cps1")))
        self.assertDenied(self.run_hook(self.bash(cmd, session="cps2")))
        # Retry allowance is per command: another discard form still denies.
        self.assertDenied(self.run_hook(self.bash("git checkout -- other.py", session="cps1")))
        self.assertDenied(self.run_hook(self.bash("git switch -f main", session="cps1")))


if __name__ == "__main__":
    import unittest

    unittest.main()
