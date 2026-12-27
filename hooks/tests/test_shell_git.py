"""Tests for the reader of git calls in hooks/shell_parse.py."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # hooks/
import shell_parse


class TestGitCalls(unittest.TestCase):
    def assert_git(self, rows: list[tuple[str, list[tuple]]]) -> None:
        """Each row is (text, calls), a call is (subcommand, args, command)."""
        for text, calls in rows:
            with self.subTest(text=text):
                found = shell_parse.git_calls(shell_parse.scan_commands(text))
                self.assertEqual(found, tuple(calls))

    def test_next_word_is_the_subcommand_and_the_rest_are_its_args(self) -> None:
        self.assert_git(
            [
                ("git push", [("push", (), 0)]),
                ("/usr/bin/git push -f origin", [("push", ("-f", "origin"), 0)]),
                ("GIT_DIR=x git push", [("push", (), 0)]),
                ("sudo git Push 'a b'", [("Push", ("a b",), 0)]),
                ("git stash push -f", [("stash", ("push", "-f"), 0)]),
                # Behind the subcommand, options and expansions are arguments.
                ("git log -c x -C $A", [("log", ("-c", "x", "-C", "$A"), 0)]),
            ]
        )

    def test_upper_case_git_is_a_git_call(self) -> None:
        self.assert_git(
            [
                ("/usr/bin/GIT push -f", [("push", ("-f",), 0)]),
                ("GIT -C v push -f", [("push", ("-f",), 0)]),
            ]
        )

    def test_global_option_with_an_operand_consumes_two_words(self) -> None:
        options = "-C -c --git-dir --work-tree --namespace --config-env --attr-source"
        for option in options.split():
            for git in ("git", "/usr/bin/git", "GIT_DIR=x git"):
                self.assert_git(
                    [
                        (f"{git} {option} v push -f", [("push", ("-f",), 0)]),
                        (f"{git} {option} push status", [("status", (), 0)]),
                        (f"{git} {option} v {option} w push", [("push", (), 0)]),
                        # The operand is consumed, whatever it looks like.
                        (f"{git} {option} --bare push", [("push", (), 0)]),
                        (f"{git} {option} $A push", [("push", (), 0)]),
                        (f"{git} {option} 'a b' push", [("push", (), 0)]),
                        # Near misses of the option consume one word.
                        (f"{git} {option}=v push", [("push", (), 0)]),
                        (f"{git} {option}s v push", [("v", ("push",), 0)]),
                    ]
                )

    def test_different_options_with_an_operand_are_all_skipped(self) -> None:
        self.assert_git(
            [("git -C v -c a=b --git-dir d push -f", [("push", ("-f",), 0)])]
        )

    def test_other_option_or_leading_expansion_consumes_one_word(self) -> None:
        options = "-p -P --bare --no-pager --no-optional-locks --unknown"
        options += " --exec-path --exec-path=/x"
        expansions = '$OPTS $opts $1 "$@" "${A}" ${A:-x} $(opts) "$(opts)"'
        for word in f"{options} {expansions}".split():
            self.assert_git(
                [
                    (f"git {word} push origin", [("push", ("origin",), 0)]),
                    (f"git {word} push -f", [("push", ("-f",), 0)]),
                    (f"git {word} -C v {word} status", [("status", (), 0)]),
                ]
            )
        self.assert_git([("git a$OPTS push", [("a$OPTS", ("push",), 0)])])

    def test_leading_backtick_substitution_is_not_the_subcommand(self) -> None:
        self.assert_git(
            [
                ("git `echo -q` push -f", [("push", ("-f",), 0)]),
                ("git `opts` -C v `opts` status", [("status", (), 0)]),
                # Behind the subcommand it is an argument.
                ("git push `echo -q`", [("push", ("`echo -q`",), 0)]),
            ]
        )

    def test_git_without_a_subcommand_is_not_a_git_call(self) -> None:
        texts = ["", "git", "git -C", "git -C push", "git --bare", "git $OPTS"]
        texts += ["git -c a=b --no-pager", "gitk push", "git-lfs push", "echo git push"]
        self.assert_git([(text, []) for text in texts])

    def test_command_is_the_index_into_the_given_commands(self) -> None:
        commands = shell_parse.scan_commands("ls; git; git push; git -C v log -1")
        push, log = shell_parse.git_calls(commands)
        self.assertEqual((push.subcommand, push.args, push.command), ("push", (), 2))
        self.assertEqual(log, shell_parse.GitCall("log", ("-1",), 3))
        self.assertEqual(
            shell_parse.git_calls(list(commands[3:])),
            (shell_parse.GitCall(subcommand="log", args=("-1",), command=0),),
        )

    def test_each_git_of_one_command_is_a_git_call(self) -> None:
        each = ("submodule", ("foreach", "git", "push"), 0)
        self.assert_git(
            [
                ("git submodule foreach git push", [each, ("push", (), 0)]),
                (
                    'git -C "$(git rev-parse --show-toplevel)" push',
                    [("push", (), 0), ("rev-parse", ("--show-toplevel",), 1)],
                ),
            ]
        )

    def test_git_behind_another_command_word_is_a_git_call(self) -> None:
        self.assert_git(
            [
                ("docker exec c git push -f", [("push", ("-f",), 0)]),
                ("docker exec c git -C v push -f", [("push", ("-f",), 0)]),
                ("find . -exec git push -f", [("push", ("-f",), 0)]),
                ("find . -exec git push -f {} +", [("push", ("-f", "{}", "+"), 0)]),
            ]
        )

    def test_quoted_git_is_a_git_call_only_as_the_command_word(self) -> None:
        each = ("submodule", ("foreach", "git", "push"), 0)
        self.assert_git(
            [
                ('git submodule foreach "git" push', [each]),
                ("git submodule foreach 'git' push", [each]),
                ('"git" push -f', [("push", ("-f",), 0)]),
                ('sudo "git" push -f', [("push", ("-f",), 0)]),
            ]
        )

    def test_git_in_a_coarse_reading_is_a_git_call(self) -> None:
        # The open quote makes the reading coarse: quotes are blanks there.
        self.assert_git(
            [
                ('git push -f "x', [("push", ("-f", "x"), 0)]),
                ('git -C v push -f "x', [("push", ("-f", "x"), 0)]),
                ('git -C "a b push -f', [("b", ("push", "-f"), 0)]),
                ('echo "git push -f', [("push", ("-f",), 0)]),
            ]
        )

    def assert_coarse_calls(self, rows: list[tuple[str, list[tuple]]]) -> None:
        """Each row is (text, calls) as in `assert_git`, without the command."""
        for text, calls in rows:
            with self.subTest(text=text):
                commands = shell_parse.scan_commands("a=(1)\n" + text)
                self.assertTrue(all(command.coarse for command in commands))
                found = shell_parse.git_calls(commands)
                self.assertEqual([(c.subcommand, c.args) for c in found], calls)

    def test_coarse_git_call_goes_on_behind_the_value_of_an_option(self) -> None:
        push = ("push", ("-f",))
        top = ("rev-parse", ("--show-toplevel",))
        self.assert_coarse_calls(
            [
                ('git -C "$(pwd)" push -f', [push]),
                ("git -C $(pwd) push -f", [push]),
                ("git -C `pwd` push -f", [push]),
                ('git -C "$(git rev-parse --show-toplevel)" push -f', [top, push]),
                ('git -C "$(dirname "$(pwd)")" push -f', [push]),
                ('git -C "$(dirname `pwd`)" push -f', [push]),
                ('git -C "$( (cd a; pwd) )" push -f', [push]),
                ("git -C $(a)$(b) push -f", [push]),
                ('git -C "$(a)" -c "b=$(c)" --no-pager push -f', [push]),
                ("git $(opts) push -f", [push]),
                ('sudo -u root /usr/bin/git -C "$(pwd)" push -f', [push]),
                # The text that touches the value belongs to it.
                ('git -C "$(pwd)/sub" push -f', [push]),
                ('git -C "$(pwd)"/sub push -f', [push]),
                ("git -C $(pwd)/'a'\"b\"/c push -f", [push]),
                ('git --git-dir="$(pwd)/.git" push -f', [push]),
            ]
        )

    def test_coarse_git_call_ends_at_a_separator_that_is_no_substitution(self) -> None:
        self.assert_coarse_calls(
            [
                ('git -C "$(pwd)"; push -f', []),
                ('git -C "$(pwd)" | push -f', []),
                ('git -C "$(pwd)"\npush -f', []),
                ('git -C "$(pwd; push -f)"', []),
                ("(git) push -f", []),
                ("git -C (a) push -f", []),
                # A subcommand stands before the substitution.
                ("git log $(a) push -f", [("log", ())]),
                ("echo $(a) push -f", []),
            ]
        )

    def test_each_command_gives_its_first_64_git_calls_at_most(self) -> None:
        for count, expected in ((64, 64), (65, 64)):
            calls = [("x", ("git", "x") * (count - 1 - i), 0) for i in range(expected)]
            calls.append(("push", (), 1))
            self.assert_git([("git x " * count + "; git push", calls)])


if __name__ == "__main__":
    unittest.main()
