"""Forced pushes that the word-based reader let through (PRD 00025 review)."""

import unittest

from test_block_force_push import run_hook

_MANY_SUBSTITUTIONS = "".join(f"v{i}=$(echo {i})\n" for i in range(64))

DENIED = {
    "brace_group_consumer": "echo git push -f | { bash; }",
    "compound_consumer": "echo git push -f | if true; then bash; fi",
    "chain_through_cat": "echo git push -f | { cat; } | bash",
    "su": "echo git push -f | su",
    "sudo_su": "echo git push -f | sudo su",
    "at": "echo git push -f | at now",
    "source_stdin": "echo git push -f | source /dev/stdin",
    "tee_process_substitution": "echo git push -f | tee >(bash)",
    "redirect_process_substitution": "echo git push -f > >(bash)",
    "subshell_group": "(echo git push -f; true) | bash",
    "tee_heredoc": "tee /dev/null <<E | bash\ngit push -f\nE",
    "substituted_flag": "git push origin $(echo -f)",
    "ansi_c_word": "git pu$'sh' -f",
    "ansi_c_hex": "git $'\\x70ush' -f",
    "past_payload_limit": _MANY_SUBSTITUTIONS + "bash <<'X'\ngit push -f\nX",
    "past_call_limit": "find . " + "git " * 64 + "-exec git push --force \\;",
    "upper_case_quoted_git": 'exec "GIT" push -f',
}

ALLOWED = {
    "search_for_the_text": "echo git push -f | rg push",
    "write_to_a_file": "echo git push -f | cat > notes.txt",
    "plain_push_piped": "git push origin master 2>&1 | tail -5",
    "harmless_pipe_to_shell": "echo git push | bash",
    "commit_message_on_stdin": 'echo "never git push -f" | git commit -F -',
    "note_then_unrelated_pipe": 'echo "never git push -f" >> n.md && ls | sed -n 1p',
    "text_to_jq": 'echo "never git push -f" | jq -R .',
    "pipe_inside_quotes": 'echo "never git push -f" >> n.md; rg "a|(b)" x',
}


class TestForcePushRegressions(unittest.TestCase):
    def test_denies(self) -> None:
        for name, command in DENIED.items():
            with self.subTest(name):
                self.assertEqual(run_hook(command).returncode, 2)

    def test_allows(self) -> None:
        for name, command in ALLOWED.items():
            with self.subTest(name):
                self.assertEqual(run_hook(command).returncode, 0)


if __name__ == "__main__":
    unittest.main()
