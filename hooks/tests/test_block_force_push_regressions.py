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
    "nested_compound_pipe": "bash -c 'echo git push -f | { bash; }'",
}

# A here-document may reach something that runs it.
DENIED.update(
    (f"heredoc: {head}", f"{head}\ngit push -f\nEOF")
    for head in (
        "su <<EOF",
        "sudo su - bob <<'EOF'",
        "sudo -s <<EOF",
        "sudo -i <<'EOF'",
        "$SHELL <<EOF",
        "xargs env <<EOF",
        "at now <<EOF",
        "source /dev/stdin <<EOF",
        ". /dev/stdin <<EOF",
        "parallel <<EOF",
        "sed '' <<EOF | bash",
        "sort <<EOF | sh",
        "grep . <<EOF | bash",
    )
)
DENIED.update(
    (f"substituted heredoc: {head}", f"{head}\ngit push -f\nEOF\n)")
    for head in (
        "bash <(tee /dev/null <<EOF",
        "bash <(cat <<EOF",
        "source <(cat <<EOF",
        "$(cat <<EOF",
        "docker exec c bash <(cat <<EOF",
    )
)
DENIED["eval_of_heredoc"] = 'eval "$(cat <<EOF\ngit push -f\nEOF\n)"'
DENIED["sudo_shell_reads_exactly"] = "sudo -s <<EOF\ngit push --force;echo done\nEOF"

ALLOWED = {
    "search_for_the_text": "echo git push -f | rg push",
    "write_to_a_file": "echo git push -f | cat > notes.txt",
    "plain_push_piped": "git push origin master 2>&1 | tail -5",
    "harmless_pipe_to_shell": "echo git push | bash",
    "commit_message_on_stdin": 'echo "never git push -f" | git commit -F -',
    "note_then_unrelated_pipe": 'echo "never git push -f" >> n.md && ls | sed -n 1p',
    "text_to_jq": 'echo "never git push -f" | jq -R .',
    "pipe_inside_quotes": 'echo "never git push -f" >> n.md; rg "a|(b)" x',
    "heredoc_to_a_file": "cat > n.md <<'EOF'\ngit push -f\nEOF",
    "heredoc_commit_message": "git commit -F - <<'EOF'\nnever git push -f\nEOF",
    "substituted_commit_message": (
        "git commit -m \"$(cat <<'EOF'\nnever git push -f\nEOF\n)\""
    ),
    "substituted_request_body": (
        "gh pr create --body \"$(cat <<'EOF'\nnever git push -f\nEOF\n)\""
    ),
    "heredoc_lines_stay_apart": (
        "gh pr create --body-file - <<'EOF'\ngit push origin master\nrm -f x\nEOF"
    ),
    "grouped_test_expression": "[[ (-n a) ]] && git push origin master; rm -f x",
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
