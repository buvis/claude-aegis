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

    def test_passes_printed_text_that_no_pipe_carries_to_a_shell(self):
        self.assertPassed(
            'echo "rm -rf x" > notes.txt; ls | sh',
            'echo "rm -rf x" >> notes.txt; ls | sh',
            "echo 'git restore .' || bash -c 'true'",
            'echo "drop table x" > a.sql; ls | wc -l; psql -l',
            'echo "drop table x" || psql -l',
        )

    def test_gates_printed_text_that_a_process_substitution_carries_to_a_shell(self):
        self.assertGated(
            "echo rm -rf x > >(bash)",
            "echo rm -rf x | tee >(bash)",
            "echo rm -rf x | tee a.txt | bash",
        )

    def test_reads_a_written_newline_of_printf_as_the_end_of_a_line(self):
        self.assertGated(
            "printf 'ls\\nrm -rf x\\n' | su",
            "printf 'select 1;\\ndrop table x;\\n' | psql",
        )
        self.assertPassed("printf 'select 1;\\ndrop index x;\\n' | psql")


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
            # With a force flag, only the dry run decides.
            "git clean -f -e + -n",
            'git clean -f -e ";" -n',
        )

    def test_gates_a_destructive_git_call_that_find_runs(self):
        self.assertGated("find . -exec git clean -f {} \\; -print")
        self.assertPassed("find . -exec git clean -n {} \\; -print")

    def test_a_find_action_ends_at_a_semicolon_or_at_a_plus_behind_the_braces(self):
        # `-print` holds an `n`, so it reads as a dry run when git gets it.
        self.assertGated(
            "find . -exec git clean -e + -f {} \\; -print",
            "find . -exec git clean -f -e + {} ';' -print",
            "find . -exec git clean -e + -f {} + -print",
            "find . -exec true {} \\; -exec git clean -f {} \\; -print",
            "find . -exec true {} + -exec git clean -f {} + -print",
            "sudo -u bob find . -exec git clean -f {} \\; -print",
        )
        self.assertPassed(
            "find . -exec git clean -e + -n {} \\; -print",
            "find . -exec git clean -e {} + -print",
            "find . -exec git status \\; -exec true -f \\; -print",
            "echo find . -exec git clean -f {} \\; -print",
            "find . -exec",
            "find . -exec \\;",
        )

    def test_every_find_action_and_every_program_in_it_is_read(self):
        for action in ("-exec", "-execdir", "-ok", "-okdir"):
            self.assertGated(
                f"find . {action} git clean -f {{}} \\; -print",
                f'find . {action} "git" clean -f {{}} \\; -print',
                f"find . {action} docker exec c git clean -f {{}} \\; -print",
                f'find . {action} docker exec c "git" clean -f {{}} \\; -print',
            )


class TestSqlAttachedToAFlag(GateVerdictTestCase):
    def test_gates_destructive_sql_attached_to_a_combined_or_other_flag(self):
        self.assertGated(
            "psql -tAc'DROP TABLE users'",
            "mysql -Ne'truncate t'",
            'mysql -Be"truncate t"',
            'sqlcmd -Q"drop table x"',
        )

    def test_gates_destructive_sql_behind_any_group_of_flag_letters(self):
        for group in ("-ec", "-Xec", "-eQ", "-q", "-c", "-Nse", "-cce", "-1c"):
            for sql in ("DROP TABLE users", "delete from t", "truncate t"):
                self.assertGated(f"psql {group}'{sql}'", f"psql -h db {group}'{sql}' a")

    def test_passes_a_longer_word_that_ends_like_destructive_sql(self):
        self.assertPassed(
            "psql -ec'select log_truncate from t'",
            "psql -c 'select undelete from t'",
            "psql -ec'select 1' -f nodrop table",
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
