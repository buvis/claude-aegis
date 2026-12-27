"""Shell forms that the Bash guard hooks must read the same way as bash."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
import uuid
from pathlib import Path
from unittest import mock

HOOKS_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HOOKS_DIR))

import block_poll_loops
import block_working_document_redirects
import prefer_tools
import validate_commit_msg

NO_LOOP_ENV = {k: v for k, v in os.environ.items() if k != "_AUTOPILOT_LOOP"}


def run_prefer_tools(cmd: str) -> tuple[int, str, str]:
    with mock.patch.dict(os.environ, NO_LOOP_ENV, clear=True):
        return prefer_tools.run({"tool_input": {"command": cmd}})


class TestReaderPositions(unittest.TestCase):
    """prefer_tools denies a reader in every command position, and only there."""

    # (subtest name, command, denied binary)
    DENIED = [
        ("after newline", "echo a\ncat /etc/hosts", "cat"),
        ("subshell", "(cat /etc/hosts)", "cat"),
        ("brace group", "{ cat f; }", "cat"),
        ("if body", "if true; then cat f; fi", "cat"),
        ("sudo flag value", "sudo -u root cat f", "cat"),
        ("xargs flag value", "xargs -n 1 cat", "cat"),
        ("env flag value", "env -u FOO cat f", "cat"),
        ("timeout -k value", "timeout -k 1 5 grep x", "grep"),
        ("timeout -s value", "timeout -s KILL 5 grep x", "grep"),
        ("head in piped subshell", "a | (head -5)", "head"),
        ("head in piped brace group", "a | { head -5; }", "head"),
        ("substitution operand", "tail $(echo f)", "tail"),
        ("piped substitution operand", "a | tail $(echo f)", "tail"),
        ("reader after a passing piped head", "ls | head -5; cat f", "cat"),
        ("for body", 'for f in a b; do cat "$f"; done', "cat"),
        ("else body", "if false; then :; else cat f; fi", "cat"),
        ("negation", "! cat f", "cat"),
        ("after and-list operator", "ls && find . -name x", "find"),
        ("xargs -I value", "xargs -I {} cat {}", "cat"),
        ("nice -n value", "nice -n 5 cat f", "cat"),
        ("stdbuf -o value", "stdbuf -o L cat f", "cat"),
        ("piped tail with a non-count flag", "cmd | tail -f", "tail"),
        ("piped tail with here-string", "cmd | tail -5 <<< text", "tail"),
        ("case arm", "case x in a) cat f ;& b) ls ;; esac", "cat"),
        # An array makes the hook read the command coarsely.
        ("coarse piped tail substitution", "a=(1); ls | tail $(echo f)", "tail"),
        ("coarse piped head substitution", "a=(1); ls | head $(echo g)", "head"),
        ("substitution without quotes", "echo $(cat f)", "cat"),
        ("substitution beside a quoted one", 'echo "$(date)" $(cat f)', "cat"),
        ("substitution behind quoted text in its word", 'echo "a"/$(cat f)', "cat"),
        ("substitution in arithmetic", "echo $(( $(cat f) + 1 ))", "cat"),
        ("reader after a quoted substitution", 'echo "$(date)"; cat f', "cat"),
        ("reader that takes a quoted substitution", 'cat "$(ls)"', "cat"),
    ]

    PASSED = [
        ("piped head then newline", "ls | head -5\necho done"),
        ("piped head then comment", "ls | head -5 # first five"),
        ("piped tail with redirect", "a | tail -n 20 2>/dev/null"),
        ("bash -c payload", "bash -c 'cat f'"),
        ("quoted text", "echo 'cat /etc/hosts'"),
        # Near-misses: the shape of a denied row, without a denied reader.
        ("rg after newline", "echo a\nrg x /etc/hosts"),
        ("rg in subshell", "(rg x /etc/hosts)"),
        ("reader name as sudo flag value", "sudo -u cat rg x f"),
        ("pipe right before head in subshell", "(a | head -5)"),
        ("reader name as rg pattern", "rg cat src/"),
        ("empty command", ""),
        ("coarse piped tail with a count", "a=(1); ls | tail -n 5"),
        ("coarse git grep", 'a=(1); git -C "$(pwd)" grep x'),
        # In quotes, a substitution passes text on: no tool does that.
        ("file as a quoted argument", 'gh issue create --body "$(cat body.md)"'),
        (
            "here-document as a quoted argument",
            "gh pr create --body \"$(cat <<'EOF'\ntext\nEOF\n)\"",
        ),
        ("file in a quoted assignment", 'TOKEN="$(cat ~/.token)" bash run.sh'),
        ("quoted backticks", 'echo "`cat f`"'),
        ("pipe in a quoted substitution", 'x="$(ps aux | grep foo)"'),
        ("substitution nested in a quoted one", 'echo "$(ls $(cat f))"'),
        ("quoted one beside one without quotes", 'echo "$(cat f)" $(date)'),
        ("quoted arithmetic", 'echo "$(( $(cat f) + 1 ))"'),
    ]

    def test_denies_reader_in_command_position(self) -> None:
        for name, cmd, binary in self.DENIED:
            with self.subTest(name, cmd=cmd):
                code, out, err = run_prefer_tools(cmd)
                self.assertEqual((code, out), (2, ""))
                self.assertIn(f"Blocked bash `{binary}`.", err)

    def test_passes_stream_reader_and_text_that_is_not_a_command(self) -> None:
        for name, cmd in self.PASSED:
            with self.subTest(name, cmd=cmd):
                self.assertEqual(run_prefer_tools(cmd), (0, "", ""))

    def test_only_grep_that_reads_a_pipe_gets_the_pipe_message(self) -> None:
        file_message = prefer_tools.DENY["grep"]
        pipe_message = prefer_tools.DENY_GREP_PIPE
        for name, cmd, expected, other in [
            ("pipe", "ps aux | grep foo", pipe_message, file_message),
            ("no pipe", "timeout -k 1 5 grep x", file_message, pipe_message),
        ]:
            with self.subTest(name, cmd=cmd):
                code, _, err = run_prefer_tools(cmd)
                self.assertEqual(code, 2)
                self.assertIn("Blocked bash `grep`.", err)
                self.assertIn(expected, err)
                self.assertNotIn(other, err)


class TestCommitForms(unittest.TestCase):
    """validate_commit_msg reads the words of `git commit` as git does."""

    # (subtest name, command, subject that the refusal must quote)
    BAD_SUBJECT = [
        ("unquoted word", "git commit -m wip", "wip"),
        ("ANSI-C quotes", "git commit -m $'Bad subject'", "Bad subject"),
        ("quoted ; in a git option", "git -c 'a=b;c' commit -m \"Bad\"", "Bad"),
        ("-am group", 'git commit -am "Bad"', "Bad"),
        ("--mess prefix", 'git commit --mess "Bad"', "Bad"),
        ("-m=x keeps the equals sign", "git commit -m=x", "=x"),
        ("bad subject after -S", 'git commit -S -m "Bad"', "Bad"),
        ("unquoted prefix that is no type", "git commit -m Bad: ok", "Bad:"),
        ("first of two messages", 'git commit -m "Bad" -m "fix: a"', "Bad"),
        ("second commit", 'git commit -m "fix: a" && git commit -m wip', "wip"),
        ("capital after the type", 'git commit -m "fix: Add thing"', "fix: Add thing"),
        ("no space after the type", 'git commit -m "fix:add thing"', "fix:add thing"),
        ("-m after --no-verify", 'git commit --no-verify -m "wip"', "wip"),
        ("-m after a path", 'git commit f.txt -m "wip"', "wip"),
        (
            "commit after one with no message",
            "git commit --amend --no-edit && git commit -m wip",
            "wip",
        ),
        ("-nm group", 'git commit -nm "wip"', "wip"),
        ("empty first message", 'git commit -m "" -m "wip"', "wip"),
        ("double-quoted prefix only", 'git commit -m "fix:"', "fix:"),
        ("single-quoted prefix only", "git commit -m 'feat:'", "feat:"),
        # A function makes the hook read the command coarsely.
        (
            "coarse, folder from a substitution",
            'root() { pwd; }\ngit -C "$(root)" commit -m "Update stuff"',
            "Update stuff",
        ),
    ]

    FORBIDDEN_TRAILER = [
        ("--trailer", 'git commit -m "fix: a" --trailer "Co-Authored-By: x"'),
        ("--signoff", 'git commit -m "fix: a" --signoff'),
        ("-s", 'git commit -m "fix: a" -s'),
        ("-sm group", 'git commit -sm "fix: a"'),
        ("trailer in the second -m", 'git commit -m "fix: a" -m "Co-Authored-By: x"'),
        ("open quote in the message", 'git commit -m "fix: a\n\nCo-Authored-By: x'),
        (
            "open quote in --trailer",
            'git commit -m "fix: a" --trailer "Co-Authored-By: x',
        ),
        ("--signoff with no message", "git commit --amend --signoff"),
        (
            "-s in the second commit",
            'git commit -m "fix: a" && git commit -m "fix: b" -s',
        ),
        # Coarsely read commands: a boilerplate --trailer anywhere in the text.
        (
            "--trailer after an array, parenthesis in the message",
            'files=(a b); git commit -m "fix(core): a" --trailer "Co-Authored-By: x"',
        ),
        (
            "open quote in --trailer, parenthesis in the message",
            'git commit -m "fix(core): a" --trailer "Co-Authored-By: x',
        ),
        (
            "--trailer after an array, newline in the message",
            'f=(a); git commit -m "fix: a\n\nbody" --trailer "Signed-off-by: y"',
        ),
        (
            "--trailer after a function, & in the message",
            'f() { :; }; git commit -m "fix: a & b" --trailer "Generated-by: z"',
        ),
        (
            "shortened --trailer= after an array",
            'f=(a); git commit -m "fix(core): a" --trail="Co-Authored-By: x"',
        ),
        (
            "--trailer with its value on the next line",
            'f=(a); git commit -m "fix(core): a" --trailer \\\n  "Co-Authored-By: x"',
        ),
        (
            "--trailer in a coarsely read bash -c payload",
            "bash -c 'f=(a); git commit -m \"fix(core): a\" --trailer \"Co-Authored-By: x\"'",
        ),
        (
            "--trailer behind 2>&1",
            'f=(a); git commit -m "fix(core): a" 2>&1 --trailer "Co-Authored-By: x"',
        ),
        (
            "apostrophe in a here-document before the commit",
            "f=(a)\ntee f <<'EOF'\ndon't\nEOF\n"
            'git commit -m "fix(core): a" --trailer "Co-Authored-By: x"',
        ),
        # Coarsely read commands: a sign-off that no separator cuts off.
        ("-s after an array", 'f=(a); git commit -m "fix: a" -s'),
        ("--signoff behind 2>&1", 'f=(a); git commit -m "fix: a" 2>&1 --signoff'),
        ("-s in a coarse payload", "bash -c 'f=(a); git commit -m \"fix: a\" -s'"),
        ("--git-dir value", 'f=(a); git --git-dir /r commit -m "fix: a" -s'),
        ("--work-tree value", 'f=(a); git --work-tree /r commit -m "fix: a" -s'),
        ("git by its path", 'f=(a); /usr/bin/git commit -m "fix: a" -s'),
        (
            "wrapper directory argument that ends in /git",
            'f=(a); env -C /home/u/git git commit -m "fix: a" -s',
        ),
        ("apostrophe in a comment", 'a=(1) # don\'t\ngit commit -m "fix: a" -s'),
        (
            "-s, folder from a substitution",
            'f=(a)\ngit -C "$(git rev-parse --show-toplevel)" commit -s -m "fix: a"',
        ),
        (
            "--trailer, folder from a substitution",
            'f=(a); git -C "$(pwd)" commit -m "fix: a" --trailer "Co-Authored-By: x"',
        ),
    ]

    PASSED = [
        ("-S before -m", 'git commit -S -m "fix: a"'),
        ("unquoted type prefix", "git commit -m fix: ok"),
        ("message file", "git commit -F msg.txt"),
        ("coarse unquoted type and scope", "git commit -m feat(x): y"),
        # Near-misses: the shape of a denied row, without a denied message.
        ("ANSI-C quotes, good subject", "git commit -m $'fix: a'"),
        ("quoted ; and good subject", "git -c 'a=b;c' commit -m \"fix: a\""),
        ("-am group, good subject", 'git commit -am "fix: a"'),
        ("--mess prefix, good subject", 'git commit --mess "fix: a"'),
        ("harmless trailer", 'git commit -m "fix: a" --trailer "Refs: 12"'),
        ("body in the second -m", 'git commit -m "fix: a" -m "Body text"'),
        ("period at the end of the body", 'git commit -m "fix: a" -m "Body text."'),
        ("no message", "git commit --amend"),
        ("other git command", "git stash push -m wip"),
        ("commit as a name prefix", "git commit-tree -m wip HEAD"),
        ("commit in quoted text", "echo 'git commit -m wip'"),
        ("empty command", ""),
        # Coarsely read, separator in the message, nothing forbidden.
        ("array, ; in a good message", 'files=(a b); git commit -m "fix(core): a; b"'),
        (
            "array, | and newline, harmless trailer",
            'files=(a b); git commit -m "fix: a | b\n\nbody" --trailer "Refs: 12"',
        ),
        (
            "function, & in a good message, -S and --no-signoff",
            'f() { :; }; git commit -S -m "fix(core): a & b" --no-signoff',
        ),
        (
            "open quote in a harmless trailer",
            'git commit -m "fix(core): a; b" --trailer "Refs: 12',
        ),
        # Coarsely read, forbidden words that belong to no commit.
        ("printed sign-off", 'f=(a); git commit -m "fix: a"; echo git commit -s'),
        ("searched sign-off", 'f=(a); git commit -m "fix: a"; rg "git commit -s" src'),
        (
            "other option before a trailer key",
            'f=(a); git commit -m "docs: explain --track generated-by refs"',
        ),
        ("printed bad subject", 'f=(a); printf "%s" git commit -m "Bad"'),
        ("-s of another command", 'f=(a); git commit -m "fix(core): a"; curl -s x'),
        (
            "boilerplate as a search text",
            'f=(a); git commit -m "fix(core): a"; git log --grep "Co-Authored-By"',
        ),
        ("good commit, folder from a substitution", 'f=(a); git -C "$(pwd)" commit -m "fix: a"'),
        ("other call, folder from a substitution", 'f=(a); git -C "$(pwd)" log -s -m "Bad"'),
        ("printed, folder from a substitution", 'f=(a); echo "git -C $(pwd) commit -s"'),
        # Accepted loss: the coarse reading cuts the commit at the parenthesis.
        ("coarse sign-off behind a scope", 'f=(a); git commit -m "fix(core): a" -s'),
        # Accepted loss: it takes the `B` of the quoted value for the subcommand.
        ("coarse, quoted blank in an option", 'f=(a); git -c user.name="A B" commit -m "Bad"'),
    ]

    # (subtest name, words after `commit`, message values)
    MESSAGES = [
        ("no words", [], []),
        ("no message option", ["--amend", "f"], []),
        ("attached value", ["-mwip"], ["wip"]),
        ("equals sign after -m", ["-m=x"], ["=x"]),
        ("group with m last", ["-am", "Bad"], ["Bad"]),
        ("q before m in a group", ["-qm", "a"], ["a"]),
        ("after a long flag", ["--amend", "-m", "a"], ["a"]),
        ("after a path", ["f", "-m", "a"], ["a"]),
        ("--file takes the next word", ["--file", "-m", "-m", "y"], ["y"]),
        ("m takes the rest of the group", ["-ams", "f"], ["s"]),
        (
            "every spelling, in order",
            ["-m", "a", "--message", "b", "--message=c", "--mess", "d", "--me=e"],
            ["a", "b", "c", "d", "e"],
        ),
        ("longer than --message", ["--messages", "x"], []),
        ("stops at --", ["-m", "a", "--", "-m", "b"], ["a"]),
        ("S has no separate value", ["-S", "-m", "a"], ["a"]),
        ("u has no separate value", ["-u", "-m", "b"], ["b"]),
        ("S ends the group", ["-Sm", "x"], []),
        ("u ends the group", ["-um", "x"], []),
        *(
            (f"{letter} ends the group", [f"-{letter}m", "x"], [])
            for letter in "CcFt"
        ),
        *(
            (f"{letter} takes the next word", [f"-a{letter}", "-m", "-m", "y"], ["y"])
            for letter in "CcFt"
        ),
    ]

    # (subtest name, words after `commit`)
    TRAILER_WORDS = [
        ("-s", ["-s"]),
        ("s inside a group", ["-asm", "fix: a"]),
        ("v before s in a group", ["-vs"]),
        ("-s after a path", ["f", "-s"]),
        ("trailer key before an equals sign", ["--trailer", "Co-Authored-By=x"]),
        ("lowercase trailer key", ["--trailer", "co-authored-by: x"]),
        ("Generated-by trailer", ["--trailer", "Generated-by: x"]),
        ("--signoff", ["-m", "fix: a", "--signoff"]),
        ("shortest --signoff prefix", ["--si"]),
        ("--trailer with next word", ["--trailer", "Co-Authored-By: x"]),
        ("--trailer with equals sign", ["--trailer=Signed-off-by: x"]),
        ("shortest --trailer prefix", ["--tr", "Co-Authored-By: x"]),
        ("shortest prefix with equals sign", ["--tr=Co-Authored-By: x"]),
        (
            "second of three trailers",
            [
                *("--trailer", "Refs: 1"),
                *("--trailer", "Co-Authored-By: x"),
                *("--trailer", "Refs: 2"),
            ],
        ),
    ]

    NO_TRAILER_WORDS = [
        ("no words", []),
        ("-S", ["-S"]),
        ("s as the key of -S", ["-Ss"]),
        ("s as the value of -u", ["-us"]),
        ("s as the message", ["-ms"]),
        ("-s as the message", ["-m", "-s"]),
        ("-s as the file", ["-F", "-s"]),
        ("--no-signoff", ["--no-signoff"]),
        ("harmless trailers", ["--trailer", "Refs: 1", "--trailer=Refs: 2"]),
        ("trailer text in a message", ["-m", "Co-Authored-By: x"]),
        ("path after --", ["--", "-s"]),
    ]

    def run_hook(self, cmd: str) -> tuple[int, str, str]:
        return validate_commit_msg.run({"tool_input": {"command": cmd}})

    def test_denies_and_quotes_a_bad_subject(self) -> None:
        for name, cmd, subject in self.BAD_SUBJECT:
            with self.subTest(name, cmd=cmd):
                code, out, err = self.run_hook(cmd)
                self.assertEqual((code, out), (2, ""))
                self.assertIn("conventional commit format", err)
                self.assertIn(f'Got: "{subject}"', err)

    def test_denies_a_forbidden_trailer_or_sign_off(self) -> None:
        for name, cmd in self.FORBIDDEN_TRAILER:
            with self.subTest(name, cmd=cmd):
                code, out, err = self.run_hook(cmd)
                self.assertEqual((code, out), (2, ""))
                self.assertIn("boilerplate", err)
                self.assertNotIn("conventional commit format", err)

    def test_denies_a_subject_with_a_final_period_before_a_body(self) -> None:
        code, out, err = self.run_hook('git commit -m "fix: a." -m "Body text"')
        self.assertEqual((code, out), (2, ""))
        self.assertIn("must not end with a period", err)

    def test_passes_a_good_commit_and_text_that_is_not_a_commit(self) -> None:
        for name, cmd in self.PASSED:
            with self.subTest(name, cmd=cmd):
                self.assertEqual(self.run_hook(cmd), (0, "", ""))

    def test_reads_every_message_value_as_git_does(self) -> None:
        for name, args, expected in self.MESSAGES:
            with self.subTest(name, args=args):
                self.assertEqual(validate_commit_msg.commit_messages(args), expected)

    def test_finds_sign_off_and_boilerplate_trailers(self) -> None:
        for name, args in self.TRAILER_WORDS:
            with self.subTest(name, args=args):
                self.assertIs(validate_commit_msg.has_forbidden_trailer(args), True)

    def test_ignores_words_that_only_look_like_sign_off_or_trailers(self) -> None:
        for name, args in self.NO_TRAILER_WORDS:
            with self.subTest(name, args=args):
                self.assertIs(validate_commit_msg.has_forbidden_trailer(args), False)


class TestRedirectSpellings(unittest.TestCase):
    """block_working_document_redirects compares the path that bash writes to."""

    # (subtest name, path as the command spells it)
    DENIED_PATHS = [
        ("double slash", "docs//dev/tmp/a"),
        ("dot segment", "docs/dev/./tmp/a"),
        ("capitals", "Docs/Dev/Tmp/a"),
        ("quoted path with a space", '"my dir/docs/dev/tmp/a"'),
        ("dot-dot into the folder", "docs/x/../dev/project-management/a"),
        ("dot-dot after a substitution", "docs/dev/tmp/$(date)/../a"),
        ("dot-dot out after a variable", "docs/dev/tmp/$x/../../a"),
        ("dot-dot out after backticks", "docs/dev/tmp/`date`/../../a"),
        ("capitals in project-management", "docs/dev/Project-Management/a"),
        ("dot-dot that stays in the folder", "docs/dev/tmp/b/../a"),
        ("capitals before a variable", "Docs/Dev/Tmp/$x"),
        ("double slash before a variable", "docs//dev/tmp/$x"),
        ("two dot-dots into the folder", "docs/a/b/../../dev/tmp/a"),
        ("triple slash", "docs///dev/tmp/a"),
        ("two dot segments", "docs/././dev/tmp/a"),
        ("double slash before dot-dot out", "docs//dev/tmp/$x/../../a"),
        ("dot segment before dot-dot out", "docs/./dev/tmp/$x/../../a"),
    ]

    PASSED_PATHS = [
        ("dot-dot out of the folder", "docs/dev/tmp/../guide.md"),
        ("dot-dot out of project-management", "docs/dev/project-management/../a"),
        ("other docs file", "docs/guide.md"),
        ("folder name with a longer tail", "docs/dev/tmpfiles/a"),
        ("capitals and a longer tail", "Docs//Dev/./Tmpfiles/a"),
        ("two dot-dots out of the folder", "docs/dev/tmp/b/../../a"),
        ("variable in another path", "$TMPDIR/a"),
        ("backticks in another path", "out/`date`.log"),
    ]

    # (subtest name, command, message)
    DENIED_COMMANDS = [
        (
            "second redirect",
            "echo x > docs/guide.md; echo y > docs//dev/tmp/a",
            block_working_document_redirects.REDIRECT_MSG,
        ),
        (
            "first redirect",
            "echo y > docs//dev/tmp/a; echo x > docs/guide.md",
            block_working_document_redirects.REDIRECT_MSG,
        ),
        (
            "second tee file",
            "echo x | tee docs/guide.md Docs/Dev/Tmp/a",
            block_working_document_redirects.TEE_MSG,
        ),
        (
            "case that the scanner cannot read",
            "case x in a) echo x > Docs/Dev/Tmp/a ;& b) ls ;; esac",
            block_working_document_redirects.REDIRECT_MSG,
        ),
        (
            "tee in a case that the scanner cannot read",
            "case x in a) echo x | tee Docs/Dev/Tmp/a ;& b) ls ;; esac",
            block_working_document_redirects.TEE_MSG,
        ),
        (
            "append redirect",
            "echo x >> Docs/Dev/Tmp/a",
            block_working_document_redirects.REDIRECT_MSG,
        ),
        (
            "redirect of both streams",
            "echo x &> docs//dev/tmp/a",
            block_working_document_redirects.REDIRECT_MSG,
        ),
        (
            "write after more nested shells than the scanner reads",
            "; ".join(f"bash -c 'echo {n}'" for n in range(70))
            + "; bash -c 'echo x > Docs/Dev/Tmp/a'",
            block_working_document_redirects.REDIRECT_MSG,
        ),
        # bash expands the braces, so tee gets one word inside the folder.
        (
            "tee to a brace word in tmp",
            "echo x | tee docs/dev/tmp/f{x,/../../y}",
            block_working_document_redirects.TEE_MSG,
        ),
        (
            "tee to a brace word in project-management",
            "echo x | tee docs/dev/project-management/f{x,/../../y}",
            block_working_document_redirects.TEE_MSG,
        ),
        (
            "second tee file, inside path in the last brace part",
            "echo x | tee docs/guide.md docs/dev/tmp/g{/../../z,w}",
            block_working_document_redirects.TEE_MSG,
        ),
    ]

    PASSED_COMMANDS = [
        ("unread case, other file", "case x in a) echo x > Docs/a ;& b) ls ;; esac"),
        ("folder is only read", "wc -l Docs/Dev/Tmp/a > out.txt"),
        ("brace word beside tmp", "echo x | tee docs/dev/tmpfiles/f{x,/../../y}"),
        ("brace word in another folder", "echo x | tee docs/guide{a,b}.md"),
        ("empty command", ""),
    ]

    def run_hook(self, cmd: str) -> tuple[int, str, str]:
        return block_working_document_redirects.run({"tool_input": {"command": cmd}})

    def assert_denied(self, cmd: str, message: str) -> None:
        code, out, err = self.run_hook(cmd)
        self.assertEqual((code, out), (2, ""))
        self.assertEqual(err.strip(), message)

    def test_denies_a_redirect_to_every_spelling_of_the_folders(self) -> None:
        for name, path in self.DENIED_PATHS:
            cmd = f"echo x > {path}"
            with self.subTest(name, cmd=cmd):
                self.assert_denied(cmd, block_working_document_redirects.REDIRECT_MSG)

    def test_denies_tee_to_every_spelling_of_the_folders(self) -> None:
        for name, path in self.DENIED_PATHS:
            cmd = f"echo x | tee {path}"
            with self.subTest(name, cmd=cmd):
                self.assert_denied(cmd, block_working_document_redirects.TEE_MSG)

    def test_denies_a_write_anywhere_in_the_command(self) -> None:
        for name, cmd, message in self.DENIED_COMMANDS:
            with self.subTest(name, cmd=cmd):
                self.assert_denied(cmd, message)

    def test_passes_a_write_that_ends_outside_the_folders(self) -> None:
        for name, path in self.PASSED_PATHS:
            for cmd in (f"echo x > {path}", f"echo x | tee {path}"):
                with self.subTest(name, cmd=cmd):
                    self.assertEqual(self.run_hook(cmd), (0, "", ""))

    def test_passes_a_command_that_writes_no_file_in_the_folders(self) -> None:
        for name, cmd in self.PASSED_COMMANDS:
            with self.subTest(name, cmd=cmd):
                self.assertEqual(self.run_hook(cmd), (0, "", ""))


class TestPollLoopCommands(unittest.TestCase):
    """block_poll_loops judges the commands that bash runs, not their text."""

    # A process check needs no completion exit.
    DENIED_PROCESS_CHECKS = [
        ("ps -p", "while ps -p 1; do sleep 1; done"),
        ("ps --pid", "while ps --pid 1; do sleep 1; done"),
        ("ps --pid=", "while ps --pid=1; do sleep 1; done"),
        ("kill -0", "while kill -0 42; do sleep 5; done"),
        ("pgrep after until", "until ! pgrep x; do sleep 1; done"),
        ("pgrep in an endless loop", "while true; do pgrep x; sleep 5; done"),
        ("loop inside bash -c", "bash -c 'while ps -p 1; do sleep 1; done'"),
        (
            "second loop",
            "while read -r l; do echo a; done < f; while pgrep x; do sleep 1; done",
        ),
        (
            "first loop",
            "while pgrep x; do sleep 1; done; while read -r l; do echo a; done < f",
        ),
        ("loop in an if body", "if true; then while pgrep x; do sleep 1; done; fi"),
        ("sleep by path", "while pgrep x; do /bin/sleep 1; done"),
        ("pgrep by path", "while /usr/bin/pgrep x; do sleep 1; done"),
        ("kill -0 after sudo", "while sudo kill -0 42; do sleep 5; done"),
        ("ps -p after another flag", "while ps -o stat= -p 1; do sleep 1; done"),
        ("loop behind time", "time while pgrep x; do sleep 1; done"),
        ("coarsely read loop", "a=(1); while pgrep x; do sleep 1; done"),
        # Here the reader leaves `while` among the words.
        ("loop in a function", "function f { while pgrep x; do sleep 1; done; }; f"),
    ]

    DENIED_FILE_CHECKS = [
        (
            "wc flag and break",
            "while true; do wc -c f; sleep 5; test -s g && break; done",
        ),
        ("stat after until", "until stat f; do sleep 1; done"),
        (
            "du in a header that can end",
            'while [ "$(du -k f)" != "$n" ]; do sleep 1; done',
        ),
        ("*.output word", "until rg -q ok a.output; do sleep 2; done"),
        ("tasks/ word", "while ! rg -q ok /tmp/tasks/1.log; do sleep 2; done"),
        ("*.output redirect", "until read -r l < build.output; do sleep 1; done"),
        (
            "loop in a for body",
            "for i in 1 2; do until stat f; do sleep 1; done; done",
        ),
        ("quoted *.output word", 'until rg -q ok "a.output"; do sleep 2; done'),
        ("wc -l", "until wc -l f; do sleep 1; done"),
        ("wc long flag", "until wc --bytes f; do sleep 1; done"),
    ]

    PASSED_TEXT = [
        ("loop in double quotes", 'echo "while pgrep x; do sleep 1; done"'),
        (
            "loop in a quoted here-document",
            "cat > a.sh <<'EOF'\nwhile pgrep x; do sleep 1; done\nEOF",
        ),
        ("quoted pgrep", "while true; do echo 'pgrep x'; sleep 1; done"),
        ("pgrep as an argument", "while true; do echo pgrep; sleep 1; done"),
        ("quoted sleep", "while pgrep x; do echo 'sleep 1'; done"),
        ("quoted break", "while true; do wc -c f; echo 'break'; sleep 5; done"),
        ("break as an argument", "while true; do wc -c f; echo break; sleep 5; done"),
        ("sleep as an argument", "while pgrep x; do echo sleep; done"),
        ("du as an argument", "until curl -sf localhost; do echo du; sleep 1; done"),
        ("quoted function", "'function' f while x; pgrep x; sleep 1"),
    ]

    # Near-misses: the shape of a denied row, with one part of the rule absent.
    PASSED_COMMANDS = [
        ("ps without -p", "while true; do ps aux; sleep 1; done"),
        ("ps with a pid column", "while true; do ps -o pid; sleep 1; done"),
        ("ps without -p inside bash -c", "bash -c 'while ps aux; do sleep 1; done'"),
        ("kill with another signal", "while kill -9 42; do sleep 5; done"),
        ("kill with a named signal", "while kill -TERM 42; do sleep 5; done"),
        ("kill without a signal", "while kill 42; do sleep 5; done"),
        ("pgrep as a name prefix", "while pgrep-all x; do sleep 1; done"),
        ("no sleep", "while pgrep x; do echo a; done"),
        ("no loop", "pgrep x; sleep 1"),
        ("for loop", "for i in 1 2; do pgrep x; sleep 1; done"),
        ("size check with no exit", "while true; do stat f; sleep 5; done"),
        ("endless header :", "while :; do stat f; sleep 5; done"),
        ("endless header [ true ]", "while [ true ]; do stat f; sleep 5; done"),
        ("endless header [[ 1 ]]", "while [[ 1 ]]; do stat f; sleep 5; done"),
        ("output file with no exit", "while true; do wc a.output; sleep 5; done"),
        ("wc without a flag", "until wc f; do sleep 1; done"),
        ("longer suffix than .output", "until rg -q ok a.outputs; do sleep 2; done"),
        ("no process or file check", "until curl -sf localhost; do sleep 1; done"),
        ("empty command", ""),
    ]

    def run_hook(self, cmd: str) -> tuple[int, str, str]:
        return block_poll_loops.run({"tool_input": {"command": cmd}})

    def assert_all_denied(self, rows: list[tuple[str, str]]) -> None:
        for name, cmd in rows:
            with self.subTest(name, cmd=cmd):
                code, out, err = self.run_hook(cmd)
                self.assertEqual((code, out), (2, ""))
                self.assertIn("poll loop", err)

    def assert_all_passed(self, rows: list[tuple[str, str]]) -> None:
        for name, cmd in rows:
            with self.subTest(name, cmd=cmd):
                self.assertEqual(self.run_hook(cmd), (0, "", ""))

    def test_denies_a_loop_that_sleeps_and_checks_a_process(self) -> None:
        self.assert_all_denied(self.DENIED_PROCESS_CHECKS)

    def test_denies_a_loop_that_sleeps_until_a_file_check_ends_it(self) -> None:
        self.assert_all_denied(self.DENIED_FILE_CHECKS)

    def test_passes_loop_words_that_are_only_text(self) -> None:
        self.assert_all_passed(self.PASSED_TEXT)

    def test_passes_a_command_without_every_part_of_a_poll_loop(self) -> None:
        self.assert_all_passed(self.PASSED_COMMANDS)


class TestMonitorRoutes(unittest.TestCase):
    """The dispatcher runs the data guards, and only those, on a Monitor call."""

    # Text that only the denial of this guard has.
    GUARD_TEXT = {
        "redirect": block_working_document_redirects.REDIRECT_MSG,
        "poll loop": "poll loop detected",
        "force push": "BLOCKED: force push",
        "gateguard": "Destructive command detected",
    }

    # (subtest name, command, guards that must deny)
    DENIED = [
        ("force push", "git push -f", {"force push", "gateguard"}),
        ("long force flag", "git push --force", {"force push", "gateguard"}),
        # The same two guards deny this command on a Bash call.
        ("+refspec", "git push origin +master", {"force push", "gateguard"}),
        ("recursive delete", "rm -rf build", {"gateguard"}),
        ("hard reset", "git reset --hard", {"gateguard"}),
        ("redirect", "echo x > docs/dev/tmp/a", {"redirect"}),
        ("poll loop", "while pgrep x; do sleep 1; done", {"poll loop"}),
        (
            "one command for every guard",
            "echo x > docs/dev/tmp/a; while pgrep x; do sleep 1; done; git push -f",
            {"redirect", "poll loop", "force push", "gateguard"},
        ),
    ]

    PASSED = [
        # prefer_tools and validate_commit_msg deny these two on a Bash call.
        ("stream readers", "tail -f a.log | grep --line-buffered x"),
        ("bad commit subject", "git commit -m wip"),
        # Near-misses: the shape of a denied row, with nothing to deny.
        ("push without force", "git push"),
        ("delete of one file", "rm build"),
        ("recursive delete in quoted text", 'echo "rm -rf build"'),
        ("redirect to another folder", "echo x > docs/guide.md"),
        ("loop without sleep", "while pgrep x; do echo a; done"),
        ("empty command", ""),
    ]

    def run_call(
        self,
        cmd: str,
        state_dir: str,
        session_id: str,
        tool: str = "Monitor",
        **extra_env: str,
    ) -> tuple[int, str, str]:
        """Return the exit code, stdout and stderr of the dispatcher for one call."""
        payload = {
            "tool_name": tool,
            "tool_input": {
                "command": cmd,
                "description": "watch the build",
                "timeout_ms": 1000,
                "persistent": False,
            },
            "session_id": session_id,
        }
        env = {k: v for k, v in NO_LOOP_ENV.items() if not k.startswith("GATEGUARD_")}
        proc = subprocess.run(
            [sys.executable, str(HOOKS_DIR / "dispatch.py")],
            input=json.dumps(payload),
            capture_output=True,
            text=True,
            timeout=10,
            env={**env, **extra_env, "GATEGUARD_STATE_DIR": state_dir},
        )
        return proc.returncode, proc.stdout, proc.stderr

    def run_monitor(self, cmd: str) -> tuple[int, str, str, str]:
        """Run one call in a new session; return its result and gateguard state."""
        session_id = f"monitor-{uuid.uuid4().hex}"
        with tempfile.TemporaryDirectory() as state_dir:
            result = self.run_call(cmd, state_dir, session_id)
            state = [p.name for p in Path(state_dir).iterdir() if session_id in p.name]
        return (*result, "".join(state))

    def read_denial(self, code: int, out: str, err: str) -> str:
        """Return the reason that the host shows: stderr on exit 2, else the JSON."""
        if code == 2:
            self.assertEqual(out, "")
            return err
        self.assertEqual((code, err), (0, ""))
        self.assertNotEqual(out, "", "the call passed")
        verdict = json.loads(out)["hookSpecificOutput"]
        self.assertEqual(verdict["permissionDecision"], "deny")
        return verdict["permissionDecisionReason"]

    def assert_denied_by(self, guards: set[str], result: tuple[int, str, str]) -> None:
        reason = self.read_denial(*result)
        found = {g for g, text in self.GUARD_TEXT.items() if text in reason}
        self.assertEqual(found, guards)

    def test_denies_with_the_message_of_the_right_guards(self) -> None:
        for name, cmd, guards in self.DENIED:
            with self.subTest(name, cmd=cmd):
                self.assert_denied_by(guards, self.run_monitor(cmd)[:3])

    def test_passes_a_command_that_no_data_guard_denies(self) -> None:
        for name, cmd in self.PASSED:
            with self.subTest(name, cmd=cmd):
                self.assertEqual(self.run_monitor(cmd)[:3], (0, "", ""))

    def test_gateguard_records_the_session_in_the_new_state_directory(self) -> None:
        *_, state = self.run_monitor("rm -rf build")
        self.assertNotEqual(state, "")

    def test_retry_passes_and_another_delete_in_the_session_is_denied(self) -> None:
        session_id = f"monitor-{uuid.uuid4().hex}"
        with tempfile.TemporaryDirectory() as state_dir:
            first, retry, other = (
                self.run_call(cmd, state_dir, session_id)
                for cmd in ("rm -rf build", "rm -rf build", "rm -rf src")
            )
        self.assert_denied_by({"gateguard"}, first)
        self.assertEqual(retry, (0, "", ""))
        self.assert_denied_by({"gateguard"}, other)

    def test_autopilot_loop_gets_the_same_denial_as_on_a_bash_call(self) -> None:
        results = {}
        for tool in ("Monitor", "Bash"):
            with tempfile.TemporaryDirectory() as state_dir:
                results[tool] = self.run_call(
                    "rm -rf build",
                    state_dir,
                    f"loop-{uuid.uuid4().hex}",
                    tool=tool,
                    _AUTOPILOT_LOOP="12345",
                )
        self.assert_denied_by({"gateguard"}, results["Bash"])
        self.assertEqual(results["Monitor"], results["Bash"])


if __name__ == "__main__":
    unittest.main()
