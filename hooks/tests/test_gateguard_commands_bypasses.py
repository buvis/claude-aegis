"""Tests for the verdict of hooks/gateguard_fact_force.py on destructive text
that reaches a shell, a job runner, git or an SQL client in a form that once
passed the gate.
"""

import sys
import unittest

from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from test_gateguard_commands import GateVerdictTestCase, heredoc

PIPE_READERS = (
    "su",
    "su - bob",
    "at now",
    ". /dev/stdin",
    "source /dev/stdin",
    "sudo -u bob -s",
    "{ bash; }",
    'while read l; do eval "$l"; done',
)
JOB_RUNNERS = ("parallel", "batch", "crontab -")


class TestTextPipedIntoAShell(GateVerdictTestCase):
    def test_gates_unquoted_echo_text_piped_into_each_shell_reader(self):
        self.assertGated(*(f"echo rm -rf x | {reader}" for reader in PIPE_READERS))

    def test_gates_quoted_echo_text_piped_into_each_shell_reader(self):
        self.assertGated(*(f'echo "rm -rf x" | {reader}' for reader in PIPE_READERS))
        self.assertGated(
            *(f"echo 'git reset --hard' | {reader}" for reader in PIPE_READERS)
        )

    def test_gates_printf_text_piped_into_a_shell_reader(self):
        self.assertGated(
            "printf 'rm -rf x\\n' | su",
            "printf 'git reset --hard\\n' | at now",
        )

    def test_gates_a_destructive_pipe_that_follows_a_harmless_one(self):
        self.assertGated("echo ls -l | su ; echo rm -rf x | su")

    def test_passes_harmless_text_piped_into_each_shell_reader(self):
        self.assertPassed(*(f"echo ls -l | {reader}" for reader in PIPE_READERS))
        self.assertPassed("printf 'ls -l\\n' | su", "")

    def test_passes_destructive_text_that_no_shell_reads(self):
        self.assertPassed(
            "echo rm -rf x",
            "echo rm -rf x | cat",
            # "sum" starts like "su" and runs nothing.
            "echo rm -rf x | sum",
            heredoc("cat > a.sh <<'EOF'", "rm -rf x"),
        )


class TestInputOfAJobRunner(GateVerdictTestCase):
    def test_gates_a_here_document_that_each_job_runner_runs(self):
        for body in ("rm -rf x", "git reset --hard", "ls -l\nrm -rf x\nls -a"):
            self.assertGated(
                *(heredoc(f"{runner} <<EOF", body) for runner in JOB_RUNNERS)
            )

    def test_gates_a_here_document_piped_into_parallel(self):
        self.assertGated(heredoc("cat <<EOF | parallel", "git reset --hard"))

    def test_gates_echo_text_piped_into_parallel(self):
        self.assertGated(
            "echo rm -rf x | parallel",
            'echo "git reset --hard" | parallel',
        )

    def test_passes_harmless_input_of_each_job_runner(self):
        self.assertPassed(
            *(heredoc(f"{runner} <<EOF", "ls -l\nrm -r x") for runner in JOB_RUNNERS)
        )
        self.assertPassed(
            heredoc("cat <<EOF | parallel", "git status"),
            "echo ls -l | parallel",
        )


class TestGitArgumentsThatLookLikeTheEndOfFindExec(GateVerdictTestCase):
    def test_gates_a_destructive_git_call_past_a_plus_or_semicolon_argument(self):
        self.assertGated(
            "git clean -e + -f",
            "git clean -e '+' -fd",
            'git clean -e ";" -fd',
            "git checkout + .",
        )

    def test_passes_a_dry_run_past_a_plus_or_semicolon_argument(self):
        self.assertPassed(
            "git clean -e + -n",
            'git clean -e ";" -nd',
        )

    def test_gates_a_destructive_git_call_that_find_runs(self):
        self.assertGated("find . -exec git clean -f {} \\; -print")
        self.assertPassed("find . -exec git clean -n {} \\; -print")


class TestSqlAttachedToAFlag(GateVerdictTestCase):
    def test_gates_destructive_sql_attached_to_a_combined_or_other_flag(self):
        self.assertGated(
            "psql -tAc'DROP TABLE users'",
            "mysql -Ne'truncate t'",
            'mysql -Be"truncate t"',
            'sqlcmd -Q"drop table x"',
        )

    def test_passes_harmless_sql_attached_to_the_same_flags(self):
        self.assertPassed(
            "psql -tAc'SELECT 1'",
            "mysql -Ne'select 1'",
            'mysql -Be"select 2"',
            'sqlcmd -Q"select 1"',
        )


if __name__ == "__main__":
    unittest.main()
