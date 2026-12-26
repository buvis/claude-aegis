"""Tests for the verdict of hooks/gateguard_fact_force.py on a destructive
command that is nested in another command, or that is past a limit of the
reader. The plain rows are in test_gateguard_commands.py.
"""

import os
import sys
import unittest

from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import gateguard_fact_force as gate

# The module, not its test classes: an imported test class would run again here.
import test_gateguard_commands as plain

from shell_parse import SHELL_NAMES
from test_gateguard_commands import GateVerdictTestCase, heredoc

SQL_CLIENTS = ("psql", "mysql", "mariadb", "sqlite3", "duckdb", "sqlcmd", "clickhouse-client")


class TestCommandsPastALimit(GateVerdictTestCase):
    def test_gates_a_destructive_call_behind_more_calls_than_the_reader_reports(self):
        self.assertGated("docker exec c" + " git status" * 64 + " git clean -f")
        self.assertPassed("docker exec c" + " git status" * 60)

    def test_gates_a_command_with_more_payloads_than_the_reader_reads(self):
        def shells(count: int) -> str:
            return " ; ".join(f"sh -c 'echo {i}'" for i in range(count))

        self.assertGated(shells(65) + " ; sh -c 'rm -rf x'", shells(65))
        self.assertPassed(shells(64))

    def test_gates_a_payload_that_is_too_long_to_read(self):
        # No subTest: its label would print a million characters.
        too_long = "bash -c 'echo " + "a" * 1_000_001 + "; rm -rf x'"
        self.assertIs(gate._is_destructive(too_long), True)
        self.assertIs(gate._is_destructive("bash -c 'echo " + "a" * 1_000 + "'"), False)

    def test_gates_more_than_64_quoted_shell_names_in_one_command(self):
        self.assertPassed("docker exec c" + ' "zsh"' * 64)
        self.assertGated("docker exec c" + ' "zsh"' * 65)


class TestQuotedProgramBehindARunner(GateVerdictTestCase):
    def test_gates_each_quoted_shell_that_runs_a_destructive_argument(self):
        for shell in sorted(SHELL_NAMES):
            self.assertGated(
                f"docker exec c \"{shell}\" -c 'rm -rf x'",
                f"docker exec c \"/bin/{shell}\" -c 'git reset --hard'",
            )
            self.assertPassed(f"docker exec c \"{shell}\" -c 'rm -r x'")

    def test_gates_each_quoted_sql_client_that_gets_destructive_sql(self):
        for client in SQL_CLIENTS:
            self.assertGated(
                f'docker exec c "{client}" a.db "drop table x"',
                heredoc(f'docker exec -i c "{client}" <<EOF', "delete from t"),
            )
            self.assertPassed(f'docker exec c "{client}" a.db "select 1"')

    def test_gates_a_quoted_file_program_or_git_by_its_lower_case_basename(self):
        self.assertGated(
            'docker exec c "/bin/rm" -rf x',
            'docker exec c "RM" -rf x',
            'docker exec c "/usr/bin/find" . -delete',
            'docker exec c "/bin/dd" if=a of=b',
            'docker exec c "/usr/bin/git" clean -f',
        )
        self.assertPassed(
            'docker exec c "/bin/rm" -r x',
            'docker exec c "/usr/bin/find" . -print',
            'docker exec c "/bin/dd" of=b',
            'docker exec c "/usr/bin/git" clean -n',
        )

    def test_passes_a_quoted_word_that_is_not_read_as_a_program(self):
        self.assertPassed(
            # Only rm, find, dd, git, the shells and the SQL clients are read again.
            'docker exec c "truncate" -s 0 a',
            'docker exec c "gdd" if=a of=b',
            # A print or search command runs none of its arguments.
            'echo "rm" -rf x',
            'rg "git" clean -f',
        )


class TestRulesReachEachNestedText(GateVerdictTestCase):
    def test_gates_an_input_or_a_quoted_program_inside_a_shell_argument(self):
        self.assertGated(
            "bash -c 'su - bob <<EOF\nrm -rf x\nEOF'",
            "bash -c 'docker exec c \"rm\" -rf x'",
        )
        self.assertPassed(
            "bash -c 'su - bob <<EOF\nrm -r x\nEOF'",
            "bash -c 'docker exec c \"rm\" -r x'",
        )

    def test_gates_a_here_document_line_that_runs_a_destructive_payload(self):
        inputs = plain.TestCommandsBehindARunner.SHELL_INPUTS
        for body in (
            "bash -c 'rm -rf x'",
            "eval 'git reset --hard'",
            'docker exec c "rm" -rf x',
            # A here-document inside the here-document.
            "su - alice <<X\nrm -rf x\nX",
        ):
            self.assertGated(*(heredoc(command, body) for command in inputs))
        for body in ("bash -c 'rm -r x'", "su - alice <<X\nrm -r x\nX"):
            self.assertPassed(*(heredoc(command, body) for command in inputs))

    def test_gates_a_here_document_of_each_command_that_starts_a_shell(self):
        inputs = (
            "sudo -iu alice <<EOF",
            "sudo --login <<EOF",
            "sudo --shell <<EOF",
            "doas -s <<EOF",
            "{ su - bob; } <<EOF",
            "{ at now; } <<EOF",
            "source /dev/stdin <<EOF",
            ". /dev/stdin <<EOF",
            *(f"{{ {shell}; }} <<EOF" for shell in sorted(SHELL_NAMES)),
        )
        self.assertGated(*(heredoc(command) for command in inputs))
        self.assertPassed(*(heredoc(command, "rm -r x") for command in inputs))

    def test_the_arguments_of_git_end_at_the_semicolon_and_not_at_the_braces(self):
        self.assertGated(
            "find . -exec git clean -f \\; -print",
            "find . -exec git clean {} -f \\;",
        )
        self.assertPassed(
            "find . -exec git clean -d \\; -print",
            "find . -exec git clean -f {} -n \\;",
        )

    def test_the_operator_pattern_sees_the_argument_of_a_quoted_shell(self):
        gated = "docker exec c \"bash\" -c 'terraform destroy'"
        self.assertPassed(gated)
        with mock.patch.dict(
            os.environ, {"GATEGUARD_BASH_EXTRA_DESTRUCTIVE": r"terraform\s+destroy"}
        ):
            self.assertGated(gated)
            self.assertPassed(
                "docker exec c \"bash\" -c 'terraform plan'",
                "docker exec c \"bash\" -c 'echo \"terraform destroy\"'",
            )


if __name__ == "__main__":
    unittest.main()
