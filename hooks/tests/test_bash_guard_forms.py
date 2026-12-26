"""Shell forms that the Bash guard hooks must read the same way as bash."""

import os
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import prefer_tools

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


if __name__ == "__main__":
    unittest.main()
