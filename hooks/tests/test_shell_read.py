"""Tests for the readers in hooks/shell_parse.py that take scanned words."""

import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # hooks/
import shell_parse


class TestPeelWords(unittest.TestCase):
    def assert_peels(self, rows: list[tuple[list[str], int, str, list[str]]]) -> None:
        """Each row is (words, index, command word, wrappers)."""
        for words, index, word, wrappers in rows:
            with self.subTest(words=words):
                self.assertEqual(shell_parse.peel_words(words), (index, wrappers))
                self.assertEqual(words[index], word)

    def test_finds_the_command_word_behind_plain_wrappers_and_assignments(self) -> None:
        self.assert_peels(
            [
                (["tail", "-5", "file"], 0, "tail", []),
                (["sudo", "xargs", "tail", "-5"], 2, "tail", ["sudo", "xargs"]),
                (["LC_ALL=C", "grep", "x"], 1, "grep", []),
                # The words of `$(/bin/cat file)`: the word keeps its path.
                (["/bin/cat", "file"], 0, "/bin/cat", []),
            ]
        )

    def test_operand_and_bare_positional_wrappers_are_not_reported_as_plain(
        self,
    ) -> None:
        self.assert_peels(
            [
                (["nice", "-n", "5", "tail", "-5"], 3, "tail", []),
                (["timeout", "5", "tail", "-5"], 2, "tail", []),
                (["timeout", "5", "grep", "pat"], 2, "grep", []),
                (["nice", "-n", "5", "xargs", "tail", "-5"], 4, "tail", ["xargs"]),
                (
                    ["sudo", "env", "A=b", "nice", "-n", "5", "rm", "-rf", "/"],
                    6,
                    "rm",
                    ["sudo", "env"],
                ),
            ]
        )

    def test_index_equals_word_count_when_no_command_word_is_left(self) -> None:
        for words, wrappers in (
            ([], []),
            (["sudo"], ["sudo"]),
            (["/usr/bin/sudo", "env"], ["sudo", "env"]),
            (["FOO=bar"], []),
            (["timeout", "5"], []),
        ):
            with self.subTest(words=words):
                self.assertEqual(shell_parse.peel_words(words), (len(words), wrappers))

    def test_path_qualified_wrapper_is_peeled_and_reported_by_basename(self) -> None:
        self.assert_peels(
            [
                (["/usr/bin/sudo", "tail", "-5"], 1, "tail", ["sudo"]),
                (["sudo", "/usr/bin/xargs", "rm"], 2, "rm", ["sudo", "xargs"]),
                (["./env", "A=b", "/bin/rm", "x"], 2, "/bin/rm", ["env"]),
                (["/usr/bin/nice", "-n", "5", "tail"], 3, "tail", []),
                (["/opt/bin/timeout", "5", "grep", "x"], 2, "grep", []),
            ]
        )

    def test_word_that_only_resembles_a_wrapper_is_the_command_word(self) -> None:
        self.assert_peels(
            [
                (["sudoku", "tail"], 0, "sudoku", []),
                (["/usr/bin/sudoku", "tail"], 0, "/usr/bin/sudoku", []),
                (["/opt/sudo/run", "tail"], 0, "/opt/sudo/run", []),
                (["/usr/bin/nicer", "-n", "5", "tail"], 0, "/usr/bin/nicer", []),
                (["timeouts", "5", "tail"], 0, "timeouts", []),
                # A wrapper name after the command word is an argument.
                (["grep", "/usr/bin/sudo", "A=b"], 0, "grep", []),
            ]
        )

    def test_assignment_of_a_wrapper_path_is_not_a_wrapper(self) -> None:
        self.assert_peels(
            [
                (["A=/usr/bin/sudo", "tail"], 1, "tail", []),
                (["env", "A=/usr/bin/xargs", "rm"], 2, "rm", ["env"]),
                # Not a variable name, so not an assignment.
                (["1A=b", "tail"], 0, "1A=b", []),
            ]
        )

    def test_word_after_a_wrapper_flag_is_not_skipped_for_its_quote(self) -> None:
        self.assert_peels(
            [
                (["sudo", "-u", '"a b"', "cat", "f"], 2, '"a b"', ["sudo"]),
                (["sudo", "-u", "a b", "cat", "f"], 2, "a b", ["sudo"]),
                (["xargs", "-I", "'{}'", "rm"], 2, "'{}'", ["xargs"]),
                (["/usr/bin/sudo", "-u", '"a', "cat"], 2, '"a', ["sudo"]),
            ]
        )

    def test_quote_characters_are_part_of_the_word(self) -> None:
        self.assert_peels(
            [
                (['"sudo"', "tail"], 0, '"sudo"', []),
                (["sudo", "'env'", "tail"], 1, "'env'", ["sudo"]),
            ]
        )

    def test_every_plain_wrapper_is_peeled_and_reported(self) -> None:
        self.assertTrue(shell_parse.WRAPPERS)
        self.assert_peels(
            [([w, "rm"], 1, "rm", [w]) for w in sorted(shell_parse.WRAPPERS)]
        )

    def test_nice_skips_a_value_only_after_its_n_flag(self) -> None:
        self.assert_peels(
            [
                (["nice", "rm", "-rf", "/"], 1, "rm", []),
                (["nice", "-5", "rm", "-rf"], 2, "rm", []),
            ]
        )

    def test_timeout_skips_its_flags_and_one_duration_then_peels_on(self) -> None:
        self.assert_peels(
            [
                (["timeout", "--foreground", "5", "rm"], 3, "rm", []),
                (["timeout", "5", "sudo", "rm"], 3, "rm", ["sudo"]),
            ]
        )

    def test_every_leading_flag_of_a_wrapper_is_skipped(self) -> None:
        self.assert_peels([(["sudo", "-E", "-n", "rm"], 3, "rm", ["sudo"])])

    def test_lowercase_and_digit_assignments_are_all_skipped(self) -> None:
        self.assert_peels([(["foo=1", "A1=x", "rm"], 2, "rm", [])])

    def test_index_stays_within_the_words_when_an_operand_is_missing(self) -> None:
        for words, expected in (
            (["timeout"], (1, [])),
            (["nice", "-n"], (2, [])),
        ):
            with self.subTest(words=words):
                self.assertEqual(shell_parse.peel_words(words), expected)

    def test_repeated_wrapper_is_reported_each_time(self) -> None:
        self.assert_peels([(["sudo", "sudo", "rm"], 2, "rm", ["sudo", "sudo"])])

    def test_reads_a_tuple_and_leaves_a_list_as_it_was(self) -> None:
        self.assertEqual(
            shell_parse.peel_words(("sudo", "env", "A=b", "rm")), (3, ["sudo", "env"])
        )
        words = ["/usr/bin/sudo", "A=b", "rm", "-rf"]
        shell_parse.peel_words(words)
        self.assertEqual(words, ["/usr/bin/sudo", "A=b", "rm", "-rf"])


class TestInvocations(unittest.TestCase):
    def assert_calls(
        self, names: tuple[str, ...], rows: list[tuple[str, list[tuple]]]
    ) -> None:
        """Each row is (text, calls), a call is (name, args, command)."""
        for text, calls in rows:
            with self.subTest(text=text, names=names):
                found = shell_parse.invocations(
                    shell_parse.scan_commands(text), *names
                )
                self.assertEqual(
                    found, tuple(shell_parse.Invocation(*call) for call in calls)
                )

    def test_finds_the_command_word_by_its_lower_case_basename(self) -> None:
        self.assert_calls(
            ("rm",),
            [
                ("/bin/rm x", [("rm", ("x",), 0)]),
                ("RM x", [("rm", ("x",), 0)]),
                ('"rm" x', [("rm", ("x",), 0)]),
                ('"/bin/RM" X "Y z"', [("rm", ("X", "Y z"), 0)]),
                ("rm", [("rm", (), 0)]),
            ],
        )

    def test_finds_an_unquoted_name_behind_other_words(self) -> None:
        self.assert_calls(
            ("rm",),
            [
                ("sudo -u root rm x", [("rm", ("x",), 0)]),
                ("docker exec c rm x", [("rm", ("x",), 0)]),
                ("docker exec c /bin/RM x", [("rm", ("x",), 0)]),
                ("find . -exec rm x {} +", [("rm", ("x", "{}", "+"), 0)]),
            ],
        )

    def test_quoted_name_is_a_call_only_as_the_command_word(self) -> None:
        self.assert_calls(
            ("rm",),
            [
                ('gh issue list --label "rm"', []),
                ("gh issue list --label rm", [("rm", (), 0)]),
                ('docker exec c "rm" x', []),
                # The wrapper is peeled, so the quoted word is the command word.
                ('sudo "rm" x', [("rm", ("x",), 0)]),
            ],
        )

    def test_name_after_a_text_command_is_not_a_call(self) -> None:
        self.assertEqual(
            shell_parse.TEXT_COMMANDS, frozenset({"echo", "printf", "rg", "grep"})
        )
        for command in ("echo", "printf", "rg", "grep"):
            self.assert_calls(
                ("rm",),
                [
                    (f"{command} rm x", []),
                    (f"/usr/bin/{command.upper()} rm x", []),
                    (f'"{command}" rm x', []),
                    (f"sudo {command} rm x", []),
                    # Near misses of a text command.
                    (f"{command}s rm x", [("rm", ("x",), 0)]),
                    (f"x{command} rm x", [("rm", ("x",), 0)]),
                    (f"git {command} rm x", [("rm", ("x",), 0)]),
                ],
            )
        self.assert_calls(("rm",), [("rg rm src", [])])

    def test_command_word_is_found_behind_assignments_and_operands(self) -> None:
        self.assert_calls(
            ("rm",),
            [
                ("A=b echo rm x", []),
                ("xargs grep rm x", []),
                ("timeout 5 grep rm x", []),
                ('env A=b "rm" x', [("rm", ("x",), 0)]),
            ],
        )

    def test_reads_substitutions_and_skips_keywords_and_redirects(self) -> None:
        self.assert_calls(
            ("rm",),
            [
                ("echo $(rm x)", [("rm", ("x",), 1)]),
                ("if rm x; then ls; fi", [("rm", ("x",), 0)]),
                ("rm x > f", [("rm", ("x",), 0)]),
            ],
        )

    def test_asked_wrapper_and_its_command_are_both_calls(self) -> None:
        self.assert_calls(
            ("sudo", "rm"),
            [("sudo rm x", [("sudo", ("rm", "x"), 0), ("rm", ("x",), 0)])],
        )

    def test_name_asked_twice_gives_each_call_once(self) -> None:
        self.assert_calls(("rm", "rm"), [("rm x", [("rm", ("x",), 0)])])

    def test_text_command_itself_is_a_call(self) -> None:
        self.assert_calls(
            ("rg", "grep"),
            [
                ("grep x f", [("grep", ("x", "f"), 0)]),
                ("sudo rg grep src", [("rg", ("grep", "src"), 0)]),
                ("rg rg", [("rg", ("rg",), 0)]),
            ],
        )

    def test_name_after_a_text_command_is_a_call_in_the_coarse_reading(self) -> None:
        self.assert_calls(
            ("rm",),
            [
                ('echo "rm x', [("rm", ("x",), 0)]),
                ('grep a /bin/RM "b c', [("rm", ("b", "c"), 0)]),
                ('echo "rm x"', []),
            ],
        )

    def test_word_that_only_resembles_a_name_is_not_a_call(self) -> None:
        self.assert_calls(
            ("rm",),
            [
                ("rmdir x", []),
                ("/bin/farm x", []),
                ("git-rm rm.sh -rm", []),
                ("/opt/rm/run x", []),
                # As in os.path.basename, a trailing slash leaves no name.
                ("ls /opt/rm/ x", []),
            ],
        )

    def test_every_asked_name_is_found_in_the_order_of_the_words(self) -> None:
        text = "docker exec c rm x; git rm Y | ls"
        docker = ("docker", ("exec", "c", "rm", "x"), 0)
        git = ("git", ("rm", "Y"), 1)
        rm_x = ("rm", ("x",), 0)
        rm_y = ("rm", ("Y",), 1)
        self.assert_calls(("rm", "git", "docker"), [(text, [docker, rm_x, git, rm_y])])
        self.assert_calls(("rm",), [(text, [rm_x, rm_y])])
        self.assert_calls(("ls",), [(text, [("ls", (), 2)])])
        self.assert_calls(("cat",), [(text, [])])
        self.assert_calls((), [(text, [])])

    def test_command_is_the_index_into_the_given_commands(self) -> None:
        commands = shell_parse.scan_commands("echo a; rm x; rm y z")
        self.assertEqual(
            shell_parse.invocations(commands, "rm"),
            (
                shell_parse.Invocation(name="rm", args=("x",), command=1),
                shell_parse.Invocation(name="rm", args=("y", "z"), command=2),
            ),
        )
        self.assertEqual(
            shell_parse.invocations(list(commands[2:]), "rm"),
            (shell_parse.Invocation(name="rm", args=("y", "z"), command=0),),
        )

    def test_text_without_a_command_word_is_read_without_an_error(self) -> None:
        self.assert_calls(
            ("rm", "sudo"),
            [
                ("", []),
                ("A=b", []),
                # The first command has a redirect and no words.
                ("> f; rm x", [("rm", ("x",), 1)]),
                # A wrapper alone is an unquoted word with an asked name.
                ("sudo", [("sudo", (), 0)]),
            ],
        )

    def test_command_after_a_hundred_commands_is_found(self) -> None:
        commands = shell_parse.scan_commands("git status;" * 100 + "git log -1")
        calls = shell_parse.invocations(commands, "git")
        self.assertEqual(len(calls), 101)
        self.assertEqual([call.command for call in calls], list(range(101)))
        self.assertEqual(calls[99], ("git", ("status",), 99))
        self.assertEqual(calls[100], ("git", ("log", "-1"), 100))

    def test_each_command_gives_its_first_64_calls_at_most(self) -> None:
        for count, expected in ((63, 63), (64, 64), (65, 64), (200, 64)):
            with self.subTest(count=count):
                text = "git " * count + "; rm x"
                calls = shell_parse.invocations(
                    shell_parse.scan_commands(text), "git", "rm"
                )
                self.assertEqual(
                    calls,
                    (
                        *(
                            ("git", ("git",) * (count - 1 - i), 0)
                            for i in range(expected)
                        ),
                        ("rm", ("x",), 1),
                    ),
                )

    def test_limit_is_shared_by_the_names_and_counts_only_calls(self) -> None:
        both = shell_parse.scan_commands("git rm " * 50)
        names = [call.name for call in shell_parse.invocations(both, "git", "rm")]
        self.assertEqual(names, ["git", "rm"] * 32)
        # Words that are not calls do not use up the limit.
        self.assert_calls(("rm",), [("a " * 200 + "rm x", [("rm", ("x",), 0)])])

    def test_long_command_is_read_in_less_than_a_second(self) -> None:
        for name in ("git", "find", "sudo"):
            word = f"{name} "
            commands = shell_parse.scan_commands(word * (300_000 // len(word)))
            for names, expected in (((name,), 64), (("rm",), 0)):
                with self.subTest(word=word, names=names):
                    start = time.perf_counter()
                    calls = shell_parse.invocations(commands, *names)
                    elapsed = time.perf_counter() - start
                    self.assertEqual(len(calls), expected)
                    self.assertLess(elapsed, 1.0)


if __name__ == "__main__":
    unittest.main()
