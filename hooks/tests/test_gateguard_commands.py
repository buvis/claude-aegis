"""Tests for the command rules of hooks/gateguard_fact_force.py: which calls
destroy files, which SQL runs in a client and which git calls destroy
uncommitted work.

The predicates get the records of `shell_parse.read_commands`, in process.
"""

import os
import sys
import tempfile
import unittest

from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import gateguard_fact_force as gate

from shell_parse import git_calls, invocations, read_commands
from test_gateguard_fact_force import GateGuardTestCase


class CommandRuleTestCase(unittest.TestCase):
    def setUp(self):
        state_dir = tempfile.TemporaryDirectory()
        self.addCleanup(state_dir.cleanup)
        env = {k: v for k, v in os.environ.items() if not k.startswith("GATEGUARD_")}
        env["GATEGUARD_STATE_DIR"] = state_dir.name
        patcher = mock.patch.dict(os.environ, env, clear=True)
        patcher.start()
        self.addCleanup(patcher.stop)

    def assertVerdicts(self, judge, wanted: bool, rows):
        for row in rows:
            with self.subTest(command=row):
                self.assertIs(judge(row), wanted)


class TestFlagSpellings(CommandRuleTestCase):
    @staticmethod
    def destroys_files(command: str) -> bool:
        commands = read_commands(command).commands
        return any(
            gate.is_destructive_call(call.name, call.args)
            for name in gate._FILE_PROGRAMS
            for call in invocations(commands, name)
        )

    def test_gates_each_spelling_of_a_recursive_forced_rm(self):
        self.assertVerdicts(self.destroys_files, True, (
            "rm -fr x",
            "rm -rfv x",
            "rm -r -f x",
            "rm --recursive --force x",
            "rm x -rf",
            "rm -Rf x",
            "RM -rf x",
            # Shortest prefixes that the rule accepts.
            "rm --r --f x",
            "rm -v --rec a b -f",
        ))

    def test_gates_a_recursive_forced_rm_behind_a_runner_or_inside_a_payload(self):
        self.assertVerdicts(self.destroys_files, True, (
            "# don't keep it\nrm -rf build\n# it's old",
            'echo "$(rm -rf build)"',
            'ssh host "rm -rf build"',
            "docker exec c rm -rf /data",
            "kubectl exec p -- rm -rf /data",
            "find . -exec rm -rf {} \\;",
            "sudo -u root rm -rf /data",
            "ls; rm -r a; rm -rf b; ls",
        ))

    def test_passes_an_rm_that_is_not_both_recursive_and_forced(self):
        self.assertVerdicts(self.destroys_files, False, (
            "rm x",
            "rm -r x",
            "rm -f x",
            "rm --recursive x",
            "rm --force x",
            "rm -r a; rm -f b",
            # The letters of a file name are not flags.
            "rm -r foo",
            "rm -f build/reports",
            "rm rf",
            # Behind `--` each argument is a file name.
            "rm -- -rf",
            "rm -r -- -f",
            "rm -delete-log",
            # Not a prefix of a long option.
            "rm --rf x",
            "rm -r --forced x",
            "rm -f --recursively x",
        ))

    def test_passes_text_that_only_shows_a_recursive_forced_rm(self):
        self.assertVerdicts(self.destroys_files, False, (
            "",
            "echo rm -rf x",
            'eval grep "rm -rf" x',
            "cat > a.sh <<'EOF'\nrm -rf x\nEOF",
            "# rm -rf x",
        ))

    def test_gates_find_only_with_the_delete_action(self):
        self.assertVerdicts(self.destroys_files, True, (
            "find . -exec true {} \\; -delete",
            "find . -delete",
            "find a b -name '*.pyc' -delete -print",
        ))
        self.assertVerdicts(self.destroys_files, False, (
            "find . -exec true {} \\;",
            "find . -name x-delete",
            "find . -name '-delete*'",
        ))

    def test_gates_truncate_and_dd_with_an_input_file(self):
        self.assertVerdicts(self.destroys_files, True, (
            "truncate logs",
            "truncate -s 0 a b",
            "dd if=a of=b",
            "dd of=b bs=1 if=a",
            "gdd if=a of=b",
        ))
        self.assertVerdicts(self.destroys_files, False, (
            "rg truncate src",
            "dd of=b",
            "dd of=if=a",
        ))

    def test_the_file_rules_cover_exactly_the_named_programs(self):
        self.assertEqual(gate._FILE_PROGRAMS, ("rm", "find", "truncate", "dd", "gdd"))

    def test_judges_a_call_by_its_program_and_its_arguments(self):
        rows = (
            ("rm", ("-rf", "x"), True),
            ("rmdir", ("-rf", "x"), False),
            ("cp", ("-rf", "x"), False),
            ("rm", (), False),
            ("find", (".", "-delete"), True),
            ("findmnt", (".", "-delete"), False),
            ("find", (), False),
            ("dd", ("if=a",), True),
            ("ddrescue", ("if=a",), False),
            ("dd", (), False),
            ("truncate", (), True),
            ("truncated", (), False),
            ("", (), False),
        )
        for name, args, wanted in rows:
            with self.subTest(name=name, args=args):
                self.assertIs(gate.is_destructive_call(name, args), wanted)

    def test_a_short_group_ends_at_the_letter_that_takes_a_value(self):
        # In `-ecache-f` the text behind `e` is a value, not more flags.
        rows = (
            (("-fd",), True),
            (("-dfe", "x"), True),
            (("-ef",), False),
            (("-decache-f",), False),
            (("-ecache", "-fd"), True),
            (("-d", "--", "-f"), False),
            ((), False),
            # `shortest` is 4 here, so `--f` is too short.
            (("--f",), False),
            (("--fo",), True),
        )
        for args, wanted in rows:
            with self.subTest(args=args):
                self.assertIs(gate._has_flag(args, "f", "--force", 4, "e"), wanted)
        self.assertIs(gate._has_flag(("-ef",), "f", "--force", 4), True)
        self.assertIs(gate._has_flag(("--f",), "f", "--force", 3), True)


class TestSqlRunsInAClient(CommandRuleTestCase):
    @staticmethod
    def destroys_data(command: str) -> bool:
        reading = read_commands(command)
        return gate.is_destructive_sql(reading.commands, reading.texts)

    def test_gates_destructive_sql_in_the_arguments_of_a_client(self):
        self.assertVerdicts(self.destroys_data, True, (
            'psql -c "DROP TABLE users"',
            'docker exec -i db psql -c "drop table x"',
            "psql -c'DROP TABLE u'",
            "mysql -e'delete from t'",
            '/usr/bin/psql -c "drop table x"',
            'psql -c "drop\ntable x"',
            'psql --command="drop table x"',
            'mysql --execute="truncate t"',
            'ls; psql -l; psql -h db -c "select 1; truncate t"; ls',
        ))

    def test_gates_each_sql_client(self):
        for client in (
            "psql", "mysql", "mariadb", "sqlite3", "duckdb", "sqlcmd", "clickhouse-client"
        ):
            with self.subTest(client=client):
                self.assertIs(self.destroys_data(f'{client} "drop  table x"'), True)
                self.assertIs(self.destroys_data(f'{client} "select 1"'), False)
                self.assertIs(self.destroys_data(f'my{client} "drop  table x"'), False)

    def test_gates_destructive_sql_on_the_input_of_a_client(self):
        self.assertVerdicts(self.destroys_data, True, (
            'mysql <<< "truncate t"',
            "psql <<'EOF'\ndelete from t\nEOF",
            "psql <<'EOF'\nselect 1;\nDELETE FROM t;\nselect 2;\nEOF",
            "psql <<'EOF'\ndelete\n  from t\nEOF",
            "{ psql; } <<'EOF'\ndelete from t\nEOF",
            "cat <<'EOF' | psql\ndrop table x\nEOF",
            'echo "drop table x" | sqlite3 a.db',
            'echo "drop table x" | cat | psql',
            "printf 'delete from %s' t | mysql",
        ))

    def test_gates_a_bare_sql_statement(self):
        self.assertVerdicts(self.destroys_data, True, (
            "drop table users",
            "DROP TABLE users",
            "delete from t",
            "ls; sudo delete from t",
        ))
        self.assertVerdicts(self.destroys_data, False, (
            "",
            "drop",
            "drop tables users",
            "delete t from",
            "echo drop table users",
        ))

    def test_passes_destructive_sql_that_no_client_reads(self):
        self.assertVerdicts(self.destroys_data, False, (
            'python3 x.py "delete from t"',
            "rg truncate src",
            'echo "drop table x"',
            'echo "drop table x" | grep drop',
            'echo "drop table x"; psql -l',
            "cat > a.sql <<'EOF'\ndelete from t\nEOF",
        ))

    def test_passes_harmless_sql_in_a_client(self):
        self.assertVerdicts(self.destroys_data, False, (
            "psql",
            'psql -c "select truncated from dropped_tables"',
            'psql -c "drop index i"',
            'mysql <<< "select 1"',
            'echo "select 1" | sqlite3 a.db',
            # A pipe into a subshell is not a reason on its own.
            'echo "select 1" | (psql)',
            "ls | (cat)",
        ))

    def test_gates_sql_in_a_text_with_an_open_quote(self):
        # The reader cannot tell what such a text runs, so the SQL gates.
        self.assertVerdicts(self.destroys_data, True, (
            'echo "drop table x',
            "python3 x.py 'please truncate t",
        ))
        self.assertVerdicts(self.destroys_data, False, (
            'echo "drop table x"',
            'echo "drop index x',
        ))

    def test_finds_a_pipe_into_a_subshell_in_the_given_texts(self):
        # No record links `echo` to a client in a subshell, only the text does.
        reading = read_commands('echo "drop table u" | (psql)')
        self.assertIs(gate.is_destructive_sql(reading.commands, reading.texts), True)
        self.assertIs(gate.is_destructive_sql(reading.commands, ("ls", *reading.texts)), True)
        self.assertIs(gate.is_destructive_sql(reading.commands, ("no pipe",)), False)
        self.assertIs(gate.is_destructive_sql(reading.commands), False)


class TestGitDestroysUncommittedWork(CommandRuleTestCase):
    @staticmethod
    def destroys_work(command: str) -> bool:
        # Exactly one call, so that no row passes because git was not found.
        (call,) = git_calls(read_commands(command).commands)
        return gate.is_destructive_git(call)

    def assertGitVerdicts(self, wanted: bool, rows):
        """Judge each row as written and also behind global options of git."""
        self.assertVerdicts(self.destroys_work, wanted, rows)
        self.assertVerdicts(self.destroys_work, wanted, [
            "git -C . -c a.b=c" + row.removeprefix("git") for row in rows
        ])

    def test_gates_a_forced_clean(self):
        self.assertGitVerdicts(True, (
            "git clean -fd",
            "git clean -fdx",
            "git clean -xfd",
            "git clean -d -f",
            "git clean --force",
            "git clean build -f",
            # Shortest prefix of `--force`, and one too short for `--dry-run`.
            "git clean --f",
            "git clean --forc",
            "git clean -f --d",
            # Behind `--` each argument is a path.
            "git clean -f -- -n",
        ))

    def test_gates_a_forced_clean_when_the_dry_run_flag_is_an_exclude_pattern(self):
        self.assertGitVerdicts(True, (
            "git clean -ecache -fd",
            "git clean -e cache -fd",
            "git clean -f -e '-name'",
            "git clean -f -e -n",
            "git clean -fde -n",
            "git clean -f --exclude --dry-run",
            "git clean -f --exclude=-n",
            "git clean -f -ecan",
            # The first `--` is the pattern, so `-f` is still a flag.
            "git clean -e -- -f",
            # The flags behind a pattern still count, and so does each pattern.
            "git clean --exclude cache -fd",
            "git clean --exclude=cache -fd",
            "git clean -e a -e -n -f",
        ))

    def test_passes_a_clean_that_is_not_forced_or_only_shows_the_files(self):
        self.assertGitVerdicts(False, (
            "git clean",
            "git clean -d",
            "git clean -n",
            "git clean -nfd",
            "git clean -f -n",
            "git clean --dry-run -f",
            "git clean -f --dr",
            "git clean -f --dry",
            "git clean -ecache -nf",
            "git clean -e cache -n -f",
            "git clean -f --exclude cache -n",
            # Here the force flag is an exclude pattern or a path.
            "git clean -ef",
            "git clean -e -f",
            "git clean -de -f",
            "git clean --exclude --force",
            "git clean -- -f",
            "git clean force",
            "git clean --forced",
        ))

    def test_gates_only_a_hard_reset(self):
        self.assertGitVerdicts(True, (
            "git reset --hard",
            "git reset --hard HEAD~1",
            "git reset -q HEAD~1 --hard",
            "git reset --har",
            "git reset --ha",
            "git reset --h",
        ))
        self.assertGitVerdicts(False, (
            "git reset",
            "git reset --soft HEAD~1",
            "git reset --mixed",
            "git reset hard",
            "git reset --harder",
            "git reset -h",
            "git reset -- a",
            "git reset -- --hard",
        ))

    def test_gates_a_checkout_that_overwrites_files(self):
        self.assertGitVerdicts(True, (
            "git checkout .",
            "git checkout HEAD .",
            "git checkout -- a",
            "git checkout HEAD -- a b",
            "git checkout --force main",
            "git checkout main --force",
            "git checkout -f",
            "git checkout -qf main",
            "git checkout main -f",
            # Each long option that is not known to be safe.
            "git checkout --ours a",
            "git checkout --conflict=merge a",
            "git checkout --forc main",
            "git checkout --tracks main",
            "git checkout --quiet --theirs a",
            "git checkout --merge main",
            "git checkout --pathspec-from-file=list",
            "git checkout --patch",
            "git checkout --f main",
        ))

    def test_passes_a_checkout_that_only_changes_the_branch(self):
        self.assertGitVerdicts(False, (
            "git checkout",
            "git checkout main",
            "git checkout -",
            "git checkout -b x",
            "git checkout -q fix/f",
            "git checkout ./a",
            "git checkout --track origin/x",
            "git checkout --track=direct origin/x",
            "git checkout --no-track -b x origin/x",
            "git checkout --quiet main",
            "git checkout --detach main",
            "git checkout --orphan x",
            "git checkout --guess x",
            "git checkout --no-guess x",
            "git checkout --progress main",
            "git checkout --no-progress main",
        ))

    def test_gates_a_switch_only_when_it_discards_changes(self):
        self.assertGitVerdicts(True, (
            "git switch --force main",
            "git switch main --force",
            "git switch --discard-changes main",
            "git switch -f main",
            "git switch -qf main",
            "git switch main -f",
            "git switch main --discard-changes",
            "git switch -- --force",
        ))
        self.assertGitVerdicts(False, (
            "git switch",
            "git switch main",
            "git switch -c fix",
            "git switch --detach main",
            "git switch --forced main",
            # These gate for checkout only.
            "git switch .",
            "git switch -- main",
            "git switch --merge main",
        ))

    def test_gates_a_restore_that_writes_the_worktree(self):
        self.assertGitVerdicts(True, (
            "git restore .",
            "git restore a",
            "git restore -W a",
            "git restore -SW a",
            "git restore -S -W a",
            "git restore --staged --worktree a",
            "git restore --staged --w a",
            "git restore --staged --work a",
            "git restore --staged -W a",
            "git restore -S --worktree a",
            "git restore --source=HEAD a",
            # Too short, or not a prefix of `--staged`.
            "git restore --s a",
            "git restore --stagedx a",
            # The letters behind `s` are the source, not flags.
            "git restore -sS a",
            "git restore -- --staged",
        ))

    def test_passes_a_restore_that_writes_the_index_only(self):
        self.assertGitVerdicts(False, (
            "git restore --staged a",
            "git restore -S a",
            "git restore a b -S",
            "git restore -qS a",
            "git restore --st a",
            "git restore --stage a",
            "git restore --staged --source=HEAD a",
            "git restore -SsW a",
            "git restore -S -- -W",
        ))

    def test_gates_a_stash_only_when_its_first_argument_deletes_entries(self):
        self.assertGitVerdicts(True, (
            "git stash drop",
            "git stash drop 'stash@{1}'",
            "git stash clear",
        ))
        self.assertGitVerdicts(False, (
            "git stash",
            "git stash pop",
            "git stash list",
            "git stash dropped",
            "git stash clear-all",
            "git stash push -m drop",
            "git stash show clear",
        ))

    def test_gates_only_a_forced_push(self):
        self.assertGitVerdicts(True, (
            "git push --force",
            "git push origin main --force",
            "git push -f origin main",
            "git push -uf origin main",
            "git push --force-with-lease",
            "git push origin +main",
            "git push --mirror",
        ))
        self.assertGitVerdicts(False, (
            "git push",
            "git push origin main",
            "git push --force-if-includes",
        ))

    def test_passes_each_other_subcommand(self):
        self.assertGitVerdicts(False, (
            "git branch -D x",
            "git status",
            "git fetch --force",
            "git log --hard",
            "git rm -f a",
            "git commit -m x",
            "git add .",
            "git diff",
            "git pull",
            "git merge x",
            "git rebase x",
            # Names that only share letters with a judged subcommand.
            "git cleanup -fd",
            "git clea -fd",
            "git reset-all --hard",
            "git stashes drop",
        ))

    def test_judges_each_call_of_a_text_on_its_own(self):
        rows = (
            ("ls", []),
            ("git status; git clean -fd; git stash", [False, True, False]),
            ("git reset --hard && git reset --soft HEAD~1", [True, False]),
            ('bash -c "git restore ."', [True]),
        )
        for command, wanted in rows:
            with self.subTest(command=command):
                calls = git_calls(read_commands(command).commands)
                self.assertEqual([gate.is_destructive_git(call) for call in calls], wanted)


def heredoc(command: str, body: str = "rm -rf x") -> str:
    return f"{command}\n{body}\nEOF"


class GateVerdictTestCase(CommandRuleTestCase):
    """Judges whole commands with the function that the hook calls."""

    def assertGated(self, *rows):
        self.assertVerdicts(gate._is_destructive, True, rows)

    def assertPassed(self, *rows):
        self.assertVerdicts(gate._is_destructive, False, rows)


class TestQuotesAndComments(GateVerdictTestCase):
    def test_gates_a_command_between_comments_with_an_apostrophe(self):
        self.assertGated(
            "# don't keep it\nrm -rf build\n# it's old",
            "# don't keep it\ngit reset --hard\n# it's old",
        )
        self.assertPassed(
            "# don't keep it\nrm -r build\n# it's old",
            "# rm -rf x",
            "ls # rm -rf x",
            "# don't\n# git reset --hard\n# it's old",
        )

    def test_gates_a_substitution_inside_quotes(self):
        self.assertGated(
            'echo "$(rm -rf build)"',
            'echo "`git stash drop`"',
        )
        self.assertPassed(
            'echo "$(rm -r build)"',
            "echo '$(rm -rf build)'",
        )

    def test_gates_destructive_text_behind_an_open_quote(self):
        self.assertGated('echo "rm -rf x')
        self.assertPassed('echo "rm -rf x"')

    def test_gates_git_with_a_substitution_as_its_folder_beside_an_array(self):
        self.assertGated(
            'files=(a.py b.py)\ngit -C "$(pwd)" reset --hard',
            'f=(a); git -C "$(git rev-parse --show-toplevel)" clean -fd',
            'root() { pwd; }; git -C "$(root)/sub" checkout -- .',
            'f=(a); git --git-dir="$(pwd)/.git" stash drop',
        )
        self.assertPassed(
            'files=(a.py b.py)\ngit -C "$(pwd)" status',
            'f=(a); git -C "$(git rev-parse --show-toplevel)" clean -n',
            'root() { pwd; }; git -C "$(root)/sub" checkout main',
            'f=(a); git --git-dir="$(pwd)/.git" stash list',
        )

    def test_reads_a_quoted_argument_as_the_shell_passes_it(self):
        self.assertGated(
            "git clean -f -e '-name'",
            "psql -c'DROP TABLE u'",
            'rm "-rf" x',
        )
        self.assertPassed(
            "git clean -f '-n'",
            "psql -c'SELECT 1'",
            'rm "-r" x',
        )

    def test_gates_a_quoted_or_escaped_program_behind_a_runner(self):
        self.assertGated(
            "docker exec c \\rm -rf x",
            'docker exec c "rm" -rf x',
            'sudo -u bob "git" checkout .',
            'docker exec c "find" . -delete',
            'docker exec c "dd" if=a of=b',
            "docker exec c \"bash\" -c 'rm -rf x'",
            heredoc('docker exec -i db "psql" <<EOF', "drop table x"),
            heredoc('docker exec -i db "mysql" <<EOF', "delete from t"),
        )
        self.assertPassed(
            "docker exec c \\rm -r x",
            'docker exec c "rmdir" -rf x',
            'sudo -u bob "git" checkout main',
            'docker exec c "find" . -print',
            "docker exec c \"bash\" -c 'rm -r x'",
            heredoc('docker exec -i db "psql" <<EOF', "select 1"),
            # `truncate` is a common word, so in quotes it is only text.
            'git commit -m "truncate"',
        )

    def test_gates_more_than_64_quoted_program_words_in_one_command(self):
        self.assertPassed("docker exec c" + ' "git"' * 64)
        self.assertGated("docker exec c" + ' "git"' * 65)

    def test_the_operator_pattern_sees_each_command_text_without_its_quoted_parts(self):
        gated = ("terraform destroy", 'ls; terraform destroy "a b"', 'bash -c "terraform destroy"')
        passed = ("", "terraform plan", 'echo "terraform destroy"', "echo 'terraform destroy'")
        self.assertPassed(*gated, *passed)
        with mock.patch.dict(
            os.environ, {"GATEGUARD_BASH_EXTRA_DESTRUCTIVE": r"terraform\s+destroy"}
        ):
            self.assertGated(*gated, "rm -rf x")
            self.assertPassed(*passed)
        with mock.patch.dict(os.environ, {"GATEGUARD_BASH_EXTRA_DESTRUCTIVE": r"kubectl\s+drain"}):
            self.assertGated("kubectl drain n")
            self.assertPassed(*gated)

    def test_an_invalid_operator_pattern_is_an_error_and_not_a_verdict(self):
        with mock.patch.dict(os.environ, {"GATEGUARD_BASH_EXTRA_DESTRUCTIVE": "("}):
            for command in ("echo hi", "rm -rf x"):
                with self.subTest(command=command), self.assertRaisesRegex(
                    Exception, "GATEGUARD_BASH_EXTRA_DESTRUCTIVE is not a valid pattern"
                ):
                    gate._is_destructive(command)


class TestCommandsBehindARunner(GateVerdictTestCase):
    def test_gates_a_destructive_command_that_a_runner_starts(self):
        self.assertGated(
            "docker exec c rm -rf /data",
            "kubectl exec p -- rm -rf /data",
            "find . -exec rm -rf {} \\;",
            "sudo -u root rm -rf /data",
            'ssh host "rm -rf build"',
            'bash -c "rm -rf build"',
            "eval 'git reset --hard'",
        )
        self.assertPassed(
            "docker exec c rm -r /data",
            "kubectl exec p -- rm -f /data",
            "find . -exec rm -r {} \\;",
            "sudo -u root rm -r /data",
            'ssh host "rm -r build"',
            'bash -c "rm -r build"',
            "eval 'git reset --soft'",
        )

    def test_the_arguments_of_git_end_where_the_exec_action_of_find_ends(self):
        self.assertGated(
            "find . -exec git clean -f {} \\; -print",
            "find . -exec git clean -f {} + -print",
        )
        self.assertPassed(
            "find . -exec git clean -n -f {} \\; -print",
            "find . -exec git clean -n -f {} + -print",
        )

    # Each opens a here-document whose lines a shell runs.
    SHELL_INPUTS = (
        "bash <<'EOF'",
        "{ bash; } <<EOF",
        "su - bob <<EOF",
        "cat <<EOF | su bob",
        "at now <<EOF",
        'while read l; do eval "$l"; done <<EOF',
        "sudo -iu bob <<EOF",
        "sudo -u bob -s <<EOF",
        "/usr/bin/sudo -iu bob <<EOF",
    )

    def test_gates_a_here_document_that_a_shell_reads(self):
        self.assertGated(*(heredoc(command) for command in self.SHELL_INPUTS))
        self.assertGated(*(
            heredoc(command, "ls\ngit stash clear\nls") for command in self.SHELL_INPUTS
        ))
        self.assertPassed(*(heredoc(command, "rm -r x") for command in self.SHELL_INPUTS))

    def test_gates_a_pipe_into_a_shell(self):
        self.assertGated('echo "rm -rf x" | sh')
        self.assertPassed('echo "rm -r x" | sh', 'echo "rm -rf x" | cat')

    def test_gates_destructive_sql_that_a_client_reads(self):
        self.assertGated(
            'psql -c "DROP TABLE users"',
            'docker exec -i db psql -c "drop table x"',
            'mysql <<< "truncate t"',
            'echo "drop table x" | sqlite3 a.db',
            'echo "drop table u" | (psql)',
            heredoc("psql <<'EOF'", "delete from t"),
        )
        self.assertPassed(
            'psql -c "SELECT 1"',
            'docker exec -i db psql -c "drop index x"',
            'mysql <<< "select 1"',
            'echo "select 1" | sqlite3 a.db',
            'echo "select 1" | (psql)',
            heredoc("psql <<'EOF'", "select 1"),
        )

    def test_gates_a_command_that_runs_more_than_64_texts(self):
        def here_documents(count: int) -> str:
            return "\n".join(heredoc("su - bob <<EOF", f"echo {i}") for i in range(count))

        self.assertPassed("eval " * 64 + "echo hi", here_documents(64))
        self.assertGated("eval " * 65 + "echo hi", here_documents(65))


class TestTextIsNotACommand(GateVerdictTestCase):
    def test_gates_each_destructive_command(self):
        self.assertGated(
            "rm -fr x",
            "rm -rfv x",
            "rm -r -f x",
            "rm --recursive --force x",
            "RM -rf x",
            "git clean -fd",
            "git -C . reset --hard",
            "git -C /repo checkout .",
            "git restore .",
            "git stash drop",
            "git stash clear",
            "find . -exec true {} \\; -delete",
            "drop table users",
            "DROP TABLE users",
            "truncate logs",
            "dd if=a of=b",
            "ls; git status; rm -rf x; ls",
        )

    def test_passes_a_command_that_only_looks_destructive(self):
        self.assertPassed(
            "",
            "rm -r x",
            "rm -f x",
            "rm -r a; rm -f b",
            "git clean -nfd",
            "git clean --dry-run -f",
            "git restore --staged a",
            "git branch -D x",
            "git push --force-if-includes",
        )

    def test_passes_destructive_text_in_the_arguments_of_a_print_or_search_command(self):
        self.assertPassed(
            "echo rm -rf x",
            "printf '%s' 'git reset --hard'",
            "rg truncate src",
            'rg "git reset --hard" docs',
            'grep -r "rm -rf" .',
            'eval grep "rm -rf" x',
        )

    def test_passes_a_here_document_that_no_shell_and_no_client_reads(self):
        self.assertPassed(
            heredoc("cat > a.sh <<'EOF'"),
            heredoc("cat > a.sql <<'EOF'", "delete from t"),
            heredoc("{ cat; } <<EOF"),
            heredoc("sudo -u bob cat <<EOF"),
        )

    def test_passes_sql_in_the_arguments_of_a_program_that_is_no_client(self):
        self.assertPassed(
            'python3 x.py "delete from t"',
            'git commit -m "drop table users"',
            'echo "drop table x"',
        )


class TestHookOnADestructiveCommand(GateGuardTestCase):
    def test_denies_once_and_passes_the_retry(self):
        def run(command):
            return self.run_hook(
                {"tool_name": "Bash", "tool_input": {"command": command}, "session_id": "gc1"}
            )

        self.assertAllowed(run("git clean -nfd"))
        self.assertDenied(run("git clean -fd"), contains=["rollback"])
        self.assertAllowed(run("git clean -fd"))


if __name__ == "__main__":
    unittest.main()
