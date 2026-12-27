"""Tests for the readers in hooks/shell_parse.py that take scanned words."""

import itertools
import shlex
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # hooks/
import shell_parse
from test_scan_growth import SHRINK, assert_linear, cpu_seconds
from test_shell_scan import _command

# The flags of each wrapper that take their value as a separate word.
VALUE_FLAGS = {
    "sudo": "-C -D -R -T -U -g -h -p -r -t -u --chdir --chroot --close-from"
    " --command-timeout --group --host --other-user --prompt --role --type --user",
    "doas": "-C -u",
    "xargs": "-E -I -J -L -P -R -S -a -d -n -s --arg-file --delimiter --max-args"
    " --max-chars --max-procs --process-slot-var",
    "env": "-C -P -a -u --argv0 --chdir --unset",
    "timeout": "-k -s --kill-after --signal",
    "stdbuf": "-e -i -o --error --input --output",
    "nice": "-n --adjustment",
    "time": "-f -o --format --output",
}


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
                (["sudo", "env", "xargs", "rm"], 3, "rm", ["sudo", "env", "xargs"]),
                (["LC_ALL=C", "grep", "x"], 1, "grep", []),
                (["sudo", "FOO=1", "rm"], 2, "rm", ["sudo"]),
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
                ("sudo env A=b nice -n 5 rm -rf /".split(), 6, "rm", ["sudo", "env"]),
                ("sudo timeout 5 nice -n 5 rm".split(), 6, "rm", ["sudo"]),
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

    def test_value_of_a_wrapper_flag_is_skipped_quoted_or_not(self) -> None:
        self.assert_peels(
            [
                (["sudo", "-u", '"a b"', "cat", "f"], 3, "cat", ["sudo"]),
                (["sudo", "-u", "a b", "cat", "f"], 3, "cat", ["sudo"]),
                (["xargs", "-I", "'{}'", "rm"], 3, "rm", ["xargs"]),
                (["/usr/bin/sudo", "-u", '"a', "cat"], 3, "cat", ["sudo"]),
            ]
        )

    def test_command_word_is_found_behind_the_separate_value_of_a_flag(self) -> None:
        self.assert_peels(
            [
                ("sudo -u root cat f".split(), 3, "cat", ["sudo"]),
                ("xargs -n 1 cat".split(), 3, "cat", ["xargs"]),
                ("env -u FOO cat f".split(), 3, "cat", ["env"]),
                ("timeout -k 1 5 grep x".split(), 4, "grep", []),
                ("timeout -s KILL 5 grep x".split(), 4, "grep", []),
                # Flags with and without a value, and one wrapper after another.
                ("sudo -E -u root -g wheel rm x".split(), 6, "rm", ["sudo"]),
                ("sudo -u root env -u FOO A=b rm".split(), 7, "rm", ["sudo", "env"]),
                # A value that looks like a wrapper or a flag is still a value.
                ("sudo -u env cat f".split(), 3, "cat", ["sudo"]),
                ("nice -n -5 cat f".split(), 3, "cat", []),
                ("xargs -n 1 -P 4 rm".split(), 5, "rm", ["xargs"]),
                ("xargs -n 1 -r rm".split(), 4, "rm", ["xargs"]),
                ("sudo -u root -E rm".split(), 4, "rm", ["sudo"]),
                ("sudo -u root -- rm x".split(), 4, "rm", ["sudo"]),
            ]
        )

    def test_value_flags_of_each_wrapper_are_the_agreed_ones(self) -> None:
        self.assertEqual(
            shell_parse.WRAPPER_VALUE_FLAGS,
            {name: frozenset(flags.split()) for name, flags in VALUE_FLAGS.items()},
        )

    def test_value_of_every_value_flag_is_skipped_separate_or_attached(self) -> None:
        for name, flags in VALUE_FLAGS.items():
            wrappers = [] if name in ("nice", "timeout") else [name]
            duration = ["5"] if name == "timeout" else []
            for flag in flags.split():
                attached = flag + ("=value" if flag.startswith("--") else "value")
                for head in ([name, flag, "value"], [name, attached]):
                    words = [*head, *duration, "cat", "f"]
                    self.assert_peels([(words, len(words) - 2, "cat", wrappers)])

    def test_flag_without_a_separate_value_skips_only_itself(self) -> None:
        self.assert_peels(
            [
                ("xargs -n1 cat".split(), 2, "cat", ["xargs"]),
                ("sudo -uroot cat f".split(), 2, "cat", ["sudo"]),
                ("sudo --user=root cat f".split(), 2, "cat", ["sudo"]),
                ("timeout --signal=KILL 5 grep x".split(), 3, "grep", []),
                # The flag takes a value only after another wrapper.
                ("sudo -n cat f".split(), 2, "cat", ["sudo"]),
                ("xargs -p cat".split(), 2, "cat", ["xargs"]),
                ("command -p cat f".split(), 2, "cat", ["command"]),
                ("env -i rm x".split(), 2, "rm", ["env"]),
                ("time -p rm x".split(), 2, "rm", ["time"]),
                # Only the case of the letter differs from a value flag.
                ("doas -U cat f".split(), 2, "cat", ["doas"]),
                ("sudo -H rm x".split(), 2, "rm", ["sudo"]),
                ("stdbuf -oL rm x".split(), 2, "rm", ["stdbuf"]),
                ("nice -n5 rm x".split(), 2, "rm", []),
                ("env --unset=FOO rm x".split(), 2, "rm", ["env"]),
                ("sudo -- rm x".split(), 2, "rm", ["sudo"]),
            ]
        )

    def test_quote_characters_are_part_of_the_word(self) -> None:
        self.assert_peels(
            [
                (['"sudo"', "tail"], 0, '"sudo"', []),
                (["sudo", "'env'", "tail"], 1, "'env'", ["sudo"]),
            ]
        )

    def test_every_plain_wrapper_and_every_pair_is_peeled_and_reported(self) -> None:
        self.assertTrue(shell_parse.WRAPPERS)
        for count in (1, 2):
            for names in itertools.product(sorted(shell_parse.WRAPPERS), repeat=count):
                self.assert_peels([([*names, "rm"], count, "rm", [*names])])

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
                (["sudo", "timeout", "5", "rm", "x"], 3, "rm", ["sudo"]),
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
            (["sudo", "-u"], (2, ["sudo"])),
            (["sudo", "-u", "root"], (3, ["sudo"])),
            (["timeout", "-k"], (2, [])),
            (["timeout", "-k", "1"], (3, [])),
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

    def test_cost_of_a_long_command_is_linear(self) -> None:
        # Each call holds a copy of the words after it. For `git` and `find` that is
        # most of the work, and 64 copies are up to 38 MB. The number of copied
        # words is linear, but on a GitHub runner a character cost 2.1 times as
        # much as in a quarter of the text, probably because the copies do not fit
        # in the cache. So here the small text is 64 times shorter (limit 8).
        for name, copies_shrink in (("git", 64), ("find", 64), ("sudo", SHRINK)):
            word = f"{name} "
            for names, expected, shrink in (
                ((name,), 64, copies_shrink),
                (("rm",), 0, SHRINK),
            ):
                small, full = (
                    word * (n // len(word)) for n in (300_000 // shrink, 300_000)
                )

                def cost(text: str) -> float:
                    commands = shell_parse.scan_commands(text)
                    self.assertEqual(
                        len(shell_parse.invocations(commands, *names)), expected
                    )
                    return cpu_seconds(
                        lambda: shell_parse.invocations(commands, *names)
                    ) / len(text)

                with self.subTest(word=word, names=names):
                    assert_linear(self, cost, small, full)


def _evals(count: int) -> str:
    """count eval commands, each with its own payload: n0, n1, ..."""
    return "; ".join(f"eval n{i}" for i in range(count))


class TestReadCommands(unittest.TestCase):
    def assert_payload(self, texts: list[str], payload: str = "rm x") -> None:
        """payload is the only payload of each text, and its rm is read."""
        for text in texts:
            with self.subTest(text=text):
                reading = shell_parse.read_commands(text)
                self.assertEqual(reading.texts, (text, payload))
                self.assertIs(reading.truncated, False)
                self.assertEqual(reading.coarse_texts, ())
                top = len(shell_parse.scan_commands(text))
                calls = shell_parse.invocations(reading.commands[top:], "rm")
                self.assertEqual([call.args for call in calls], [("x",)])

    def assert_no_payload(self, texts: list[str]) -> None:
        for text in texts:
            with self.subTest(text=text):
                self.assertEqual(
                    shell_parse.read_commands(text),
                    (shell_parse.scan_commands(text), (text,), False, ()),
                )

    def assert_payloads(self, rows: list[tuple[str, list[str]]]) -> None:
        """Each row is (text, payloads), the payloads in any order."""
        for text, payloads in rows:
            with self.subTest(text=text):
                reading = shell_parse.read_commands(text)
                self.assertEqual(reading.texts[0], text)
                self.assertCountEqual(reading.texts[1:], payloads)

    def test_text_without_a_payload_is_its_own_reading(self) -> None:
        self.assertEqual(
            shell_parse.read_commands(""),
            shell_parse.Reading(
                commands=(), texts=("",), truncated=False, coarse_texts=()
            ),
        )
        self.assert_no_payload(["rm x", "ls; git log | cat"])

    def test_argument_of_a_shell_c_flag_is_read(self) -> None:
        self.assert_payload(
            [
                "bash -c 'rm x'",
                "bash -xc 'rm x'",
                "bash -x -c 'rm x'",
                "bash -c -- 'rm x'",
                "bash -O extglob -c 'rm x'",
                "bash +O extglob -c 'rm x'",
                "bash --rcfile f -c 'rm x'",
                "bash --init-file f -c 'rm x'",
                "bash --norc -c 'rm x'",
                "bash -c 'rm x' name 'rm y'",
                "sudo /bin/BASH -c 'rm x'",
                "docker exec c bash -c 'rm x'",
                "echo \"$(bash -c 'rm x')\"",
            ]
        )

    def test_shell_without_a_c_argument_has_no_payload(self) -> None:
        self.assert_no_payload(
            [
                "bash",
                "bash -c",
                "bash -c ''",
                "bash -x 'rm x'",
                "bash --norc 'rm x'",
                "bash -O extglob 'rm x'",
                "bash script -c 'rm x'",
                "echo bash -c 'rm x'",
            ]
        )

    def test_every_shell_name_is_read_and_a_similar_name_is_not(self) -> None:
        names = "bash sh zsh dash ksh ash mksh fish csh tcsh".split()
        self.assertEqual(shell_parse.SHELL_NAMES, frozenset(names))
        for name in names:
            self.assert_payload([f"{name} -c 'rm x'", f"echo rm x | {name}"])
            self.assert_no_payload([f"{name}ful -c 'rm x'", f"my{name} <<< 'rm x'"])

    def test_here_document_and_here_string_of_a_shell_or_ssh_are_read(self) -> None:
        for call in ("bash", "docker exec -i c sh", "ssh host", "ssh -p 22 host"):
            self.assert_payload([f"{call} <<< 'rm x'"])
            self.assert_payload(
                [
                    f"{call} <<EOF\nrm x\nEOF\n",
                    f"{call} <<'EOF'\nrm x\nEOF",
                    f"{call} <<-EOF\n\trm x\n\tEOF\n",
                ],
                "rm x\n",
            )
            self.assert_no_payload(
                [f"{call} < 'rm x'", f"{call} > 'rm x'", f"{call} <<EOF\nEOF\n"]
            )

    def test_text_piped_into_a_shell_is_read(self) -> None:
        self.assert_payload(
            [
                "echo rm x | bash",
                "echo 'rm x' | bash -s",
                "printf 'rm x' | bash",
                "sudo /bin/echo rm x | bash",
                "echo rm x | sudo sh",
                "echo rm x | docker exec -i c bash",
                "cat <<< 'rm x' | bash",
                "echo rm x | tee f | bash",
            ]
        )
        self.assert_payload(
            [
                "cat <<'EOF' | bash\nrm x\nEOF",
                "cat <<EOF | docker exec -i c sh\nrm x\nEOF\n",
                "cat <<-EOF | bash\n\trm x\n\tEOF\n",
            ],
            "rm x\n",
        )

    def test_text_that_is_not_piped_into_a_shell_is_not_read(self) -> None:
        self.assert_no_payload(
            [
                "cat > f <<'EOF'\nrm x\nEOF\n",
                "cat <<'EOF' | tee f\nrm x\nEOF\n",
                "cat <<< 'rm x'; bash",
                "echo rm x && bash",
                "echo rm x | tee f",
                "bash | echo rm x",
                "echo | bash",
                # Only the arguments of echo and the here-documents of cat count.
                "echo <<< 'rm x' | bash",
                "cat 'rm x' | bash",
                "cat < 'rm x' | bash",
                "grep a <<< 'rm x' | bash",
                "echos 'rm x' | bash",
            ]
        )

    def test_arguments_of_eval_are_read(self) -> None:
        self.assert_payload(
            ["eval rm x", "eval 'rm x'", "eval 'rm' \"x\"", "ls && eval rm x"]
        )
        self.assert_payload(["builtin eval 'rm x'", "command eval 'rm x'"])
        self.assert_no_payload(["eval", "eval ''", "evaluate 'rm x'", "echo eval rm x"])
        # `eval` is a builtin of the shell, so no other program runs it.
        self.assert_no_payload(["yq eval 'rm x' a.yaml", "node cli.cjs eval --json 'rm x'"])

    def test_words_after_the_ssh_host_are_read(self) -> None:
        self.assert_payload(
            [
                "ssh host rm x",
                "ssh host 'rm x'",
                'ssh -p 22 host "rm x"',
                "ssh -p22 host rm x",
                "ssh -v -p 22 -i key user@host rm x",
                "docker exec c ssh host 'rm x'",
            ]
        )
        self.assert_no_payload(
            ["ssh", "ssh host", "ssh -p 22 'rm x'", "ssh -v 'rm x'", "sshd host 'rm x'"]
        )

    def test_only_an_ssh_option_with_an_operand_takes_the_next_word(self) -> None:
        for letter in "BbcDEeFIiJLlmOoPpQRSWw":
            self.assert_payload([f"ssh -{letter} value host 'rm x'"])
        for letter in "46AaCfGgKkMNnqsTtVvXxYy":
            self.assert_payload([f"ssh -{letter} host 'rm x'"])

    def test_watch_trap_and_su_are_read_as_the_command_word(self) -> None:
        self.assert_payload(
            [
                "watch rm x",
                "sudo watch 'rm x'",
                "trap 'rm x' EXIT",
                "trap -- 'rm x' EXIT INT",
                "su -c 'rm x'",
                "su - root -c 'rm x'",
                "su root --command 'rm x'",
                "sudo su --command='rm x' root",
            ]
        )

    def test_watch_trap_and_su_elsewhere_or_without_a_text_are_not_read(self) -> None:
        self.assert_no_payload(
            [
                "docker exec c watch 'rm x'",
                "docker exec c trap 'rm x' EXIT",
                "docker exec c su -c 'rm x'",
                "watch",
                "trap",
                "trap --",
                "su 'rm x'",
                "su -c",
                "su --commands='rm x'",
                "watchman 'rm x'",
                "trapped 'rm x'",
                "sum -c 'rm x'",
            ]
        )

    def test_every_payload_of_a_text_is_read(self) -> None:
        self.assert_payloads(
            [
                ("echo ls | bash -c 'rm x' <<< pwd", ["ls", "rm x", "pwd"]),
                ("bash <<< ls <<< 'rm x'", ["ls", "rm x"]),
                ("cat <<< ls <<< 'rm x' | bash", ["ls", "rm x"]),
                ("ssh host ls <<< 'rm x'", ["ls", "rm x"]),
                ("eval ls 'a; rm x'", ["ls a; rm x"]),
                ("watch -n 5 'rm x'", ["-n 5 rm x"]),
                ("eval ls; su -c 'rm x'; trap pwd EXIT", ["ls", "rm x", "pwd"]),
            ]
        )

    def test_eight_nested_levels_are_read(self) -> None:
        levels = ["rm x"]
        for _ in range(8):
            levels.append(f"bash -c {shlex.quote(levels[-1])}")
        reading = shell_parse.read_commands(levels[-1])
        self.assertEqual(reading.texts, tuple(reversed(levels)))
        self.assertIs(reading.truncated, False)
        self.assertEqual(
            shell_parse.invocations(reading.commands, "rm"), (("rm", ("x",), 8),)
        )

    def test_texts_are_read_once_in_first_seen_order(self) -> None:
        text = "eval 'eval c'; eval b; eval b; eval 'eval c'"
        reading = shell_parse.read_commands(text)
        self.assertEqual(reading.texts, (text, "eval c", "b", "c"))
        self.assertEqual(
            [command.words for command in reading.commands[4:]],
            [("eval", "c"), ("b",), ("c",)],
        )

    def test_parent_and_previous_point_into_the_whole_reading(self) -> None:
        reading = shell_parse.read_commands("ls; eval 'a | b'; eval 'echo $(c)'")
        self.assertEqual(
            reading.commands,
            (
                _command("ls"),
                _command("eval", "a | b", operator=";", quoted=(False, True)),
                _command("eval", "echo $(c)", operator=";", quoted=(False, True)),
                _command("a"),
                _command("b", operator="|", previous=3),
                _command("echo", "$(c)"),
                _command("c", operator="$(", parent=5),
            ),
        )

    def test_coarse_texts_holds_each_text_with_a_coarse_reading(self) -> None:
        nested = "eval 'echo \"a'; eval ls; eval 'echo \"b'"
        for text, expected in (
            (nested, ('echo "a', 'echo "b')),
            ('eval ls; echo "a', ('eval ls; echo "a',)),
            # An accepted payload is scanned although a later one is refused.
            (f"eval 'echo \"a'; {_evals(64)}", ('echo "a',)),
            # The coarse payload comes too late to be accepted.
            (f"{_evals(64)}; eval 'echo \"a'", ()),
        ):
            with self.subTest(text=text):
                self.assertEqual(shell_parse.read_commands(text).coarse_texts, expected)

    def test_reading_stops_at_the_65th_distinct_payload(self) -> None:
        names = tuple(f"n{i}" for i in range(64))
        for text in (_evals(64), _evals(64) + "; eval n0; eval ''"):
            with self.subTest(text=text):
                reading = shell_parse.read_commands(text)
                self.assertIs(reading.truncated, False)
                self.assertEqual(reading.texts, (text, *names))
                self.assertEqual(reading.commands[-1].words, ("n63",))
        for count in (65, 70):
            with self.subTest(count=count):
                text = _evals(count)
                reading = shell_parse.read_commands(text)
                self.assertIs(reading.truncated, True)
                self.assertEqual(reading.texts, (text, *names))
                self.assertEqual(reading.coarse_texts, ())
                # Every accepted payload is scanned, and no refused one.
                self.assertEqual(
                    [command.words for command in reading.commands[count:]],
                    [(name,) for name in names],
                )

    def test_payload_limit_is_shared_by_the_nested_texts(self) -> None:
        for count, truncated in ((63, False), (64, True)):
            with self.subTest(count=count):
                reading = shell_parse.read_commands(f"bash -c '{_evals(count)}'")
                self.assertIs(reading.truncated, truncated)
                self.assertEqual(len(reading.texts), 65)
                calls = shell_parse.invocations(reading.commands, "eval")
                self.assertEqual(len(calls), count)
                # bash, its evals, and the 63 accepted payloads of those.
                self.assertEqual(len(reading.commands), 1 + count + 63)

    def test_reading_stops_past_a_million_payload_characters(self) -> None:
        a, b = "a", "b"
        for payloads, accepted, truncated in (
            ([a * 1_000_000], [(a, 1_000_000)], False),
            ([a * 1_000_001, b], [], True),
            ([a * 600_000, b * 400_000], [(a, 600_000), (b, 400_000)], False),
            ([a * 600_000, b * 400_001], [(a, 600_000)], True),
            # The space between two arguments counts.
            ([a * 499_999 + " " + b * 500_000], [(a, 1_000_000)], False),
            ([a * 500_000 + " " + b * 500_000], [], True),
            # A repeat adds nothing, but it must fit in what is left.
            ([a * 400_000] * 2 + [b * 600_000], [(a, 400_000), (b, 600_000)], False),
            ([a * 600_000] * 2, [(a, 600_000)], True),
        ):
            with self.subTest(sizes=[len(payload) for payload in payloads]):
                text = "; ".join(f"eval {payload}" for payload in payloads)
                reading = shell_parse.read_commands(text)
                self.assertIs(reading.truncated, truncated)
                # Sizes, because a diff of the texts themselves is very slow.
                found = [(payload[0], len(payload)) for payload in reading.texts[1:]]
                self.assertEqual(found, accepted)
                # One command for each eval and one for each accepted payload.
                self.assertEqual(len(reading.commands), len(payloads) + len(accepted))

    def test_same_text_is_read_from_the_cache(self) -> None:
        self.assertEqual(shell_parse.read_commands.cache_parameters()["maxsize"], 128)
        first = shell_parse.read_commands("eval 'rm cached'")
        self.assertIs(shell_parse.read_commands("eval 'rm cached'"), first)

    def test_cost_of_many_eval_words_is_linear(self) -> None:
        def cost(text: str) -> float:
            shell_parse.scan_commands.cache_clear()
            shell_parse.read_commands.cache_clear()
            seconds = cpu_seconds(lambda: shell_parse.read_commands(text))
            reading = shell_parse.read_commands(text)
            self.assertIs(reading.truncated, True)
            # The limit of 1,000,000 characters holds the payloads of both sizes
            # at about the same amount, so the length of `text` says too little.
            return seconds / sum(map(len, reading.texts))

        for name, head, unit, count in (
            ("words", "eval " * 60, "a ", 50_000),
            ("one word", "eval " * 60, "a", 100_000),
            ("only eval", "", "eval ", 60_000),
        ):
            with self.subTest(name=name):
                small, full = (head + unit * n for n in (count // SHRINK, count))
                assert_linear(self, cost, small, full)


if __name__ == "__main__":
    unittest.main()
