"""Forced pushes that the word-based reader let through (PRD 00025 review)."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # hooks/
from shell_parse import read_commands
from test_block_force_push import run_hook
from test_scan_growth import (
    SHRINK,
    STALL_SECONDS,
    assert_linear,
    children_cpu_seconds,
)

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
    "eval_behind_a_keyword": "if eval 'git push -f'; then :; fi",
    "eval_in_a_loop": "ls | while read l; do eval 'git push -f'; done",
    "eval_in_a_case_arm": "case x in x) eval 'git push -f';; esac",
    "eval_behind_builtin": "builtin eval 'git push -f'",
    "eval_behind_a_wrapper": "time command eval 'git push -f'",
    "eval_in_a_coarse_text": "f() { eval 'git push -f'; }; f",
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
DENIED.update(
    {
        "glued_flag_in_coarse_text": (
            'git push origin "${B:-$(git branch --show-current)}" --force; echo done'
        ),
        "glued_flag_in_function": (
            'f() { git push origin "$(git branch --show-current)" --force; }; f'
        ),
        "glued_flag_after_array": (
            'files=(a b);git push origin "$(git branch --show-current)" -f'
        ),
        "glued_flag_in_substitution": (
            'x=$(git push origin "${B:-$(git branch --show-current)}" -f)'
        ),
        "glued_flag_in_unread_heredoc": "su <<EOF\ntrue;git push -f\nEOF",
        "glued_git_in_unread_heredoc": "at now <<EOF\n(git push --force)\nEOF",
        "substituted_heredoc_through_grep": (
            "bash <(grep . <<EOF\ngit push -f\nEOF\n)"
        ),
        "quoted_argument_over_two_lines": (
            "cat <<'EOF' | su\ngit push -o \"x=a\nb\" --force\nEOF"
        ),
        "continued_line": "su <<'EOF'\ngit push origin \\\n--force\nEOF",
        "comment_sign_in_test_expression": ("[[ x =~ (#) ]] ; git push -f\n[[ -n x ]]"),
        "substitution_before_glued_flag": (
            "git push origin ${B:-$(git branch --show-current)} --force; echo done"
        ),
        "nested_substitution_before_glued_flag": (
            "files=(a b); git push origin $(cat $(ls)) --force-with-lease;git log -1"
        ),
        "substitution_before_flag_closing_a_subshell": (
            "a=(1); (cd r && git push origin $(git branch --show-current) --force)"
        ),
        "arithmetic_before_glued_flag": (
            "a=(1); git push origin HEAD~$((1)) --force;echo done"
        ),
        "quoted_parentheses_before_glued_flag": (
            "a=(1); git push origin $(git log --format='%(x)' -1) --force;echo done"
        ),
        "glued_git_and_glued_flag": "a=(1);git push origin $(b) --force;x",
        "separator_inside_substitution": (
            "a=(1); git push origin $(git branch --show-current || echo m) --force"
        ),
        "pipe_inside_substitution": (
            "f() { echo; }; git push origin $(git branch | head -1) -f"
        ),
        "xargs_flag_from_here_string": 'xargs git push <<< "-f"',
        "xargs_flag_from_heredoc": "xargs git push origin <<EOF\n--force\nEOF",
        "xargs_subcommand_from_heredoc": "xargs git <<EOF\npush -f\nEOF",
        "nested_separators_in_an_unread_heredoc": (
            "su <<EOF\ngit push origin $(git branch $(ls | head -1)) -f\nEOF"
        ),
    },
)

# The scanner reads these coarsely. Nothing may part the flag from its `push`.
COARSE = {
    "apostrophe_in_heredoc_before_an_array_and_a_loop": (
        "git commit -F - <<'EOF'\nfix: don't\nEOF\nremotes=(origin backup)\n"
        'for r in "${remotes[@]}"; do '
        'git push "$r" "$(git branch --show-current)" --force; done'
    ),
    "apostrophe_in_heredoc_before_a_parameter_default": (
        "git commit -F - <<'EOF'\nfix: don't\nEOF\n"
        'git push origin "${B:-$(git branch --show-current)}" --force'
    ),
    "separator_in_backticks": (
        "f() { git push origin `git branch | tail -1` --force; }; f"
    ),
    "quoted_parenthesis_and_pipe": (
        "a=(1); git push origin $(git branch | awk '{print substr($0, 3)}') --force"
    ),
    "subshell_and_pipe": (
        "a=(1); git push origin $(cd r && (git branch; ls) | head -1) -f"
    ),
    "nested_substitution_and_pipe": (
        "a=(1); git push origin $(git branch $(ls | head -1)) --force"
    ),
    "comment_sign_inside_a_word": (
        "f() { gh issue close repo#12; "
        "git push origin $(git branch --show-current) --force; }"
    ),
    "plus_refspec_from_backticks": "a=(1); git push origin +`git branch | tail -1`",
    "plus_refspec_from_braces": "a=(1); git push origin +{a,b}",
}
DENIED.update(COARSE)

ALLOWED = {
    "exact_plain_push_then_forced_rm": "git push origin master\nrm -f build.log",
    "coarse_plain_push": "a=(1); git push origin `git branch | tail -1`; rm -r x",
    "coarse_force_flag_before_the_push": "a=(1); rm -f x; git push origin master",
    "xargs_plain_push_from_here_string": "xargs git push <<< origin",
    "xargs_commit_message_on_stdin": (
        "xargs git commit -F - <<EOF\nnever git push -f\nEOF"
    ),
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
    "dot_argument_of_git": (
        "git -C . commit -m \"$(cat <<'EOF'\nnever git push -f\nEOF\n)\""
    ),
    "dot_argument_of_request": (
        "gh pr create --body \"$(cat <<'EOF'\nnever git push -f\nEOF\n)\" -- ."
    ),
    "subcommand_named_eval": 'node dist/cli.cjs eval --json "git push --force"',
    "escaped_backslash_ends_a_line": (
        "gh pr create -F - <<'EOF'\ngit push origin a\\\\\nrm -f x\nEOF"
    ),
}


class TestForcePushRegressions(unittest.TestCase):
    def test_denies(self) -> None:
        for name, command in DENIED.items():
            with self.subTest(name):
                self.assertEqual(run_hook(command).returncode, 2)

    def test_coarse_rows_have_a_coarse_reading(self) -> None:
        for name, command in COARSE.items():
            with self.subTest(name):
                self.assertTrue(read_commands(command).coarse_texts)
        exact = ALLOWED["exact_plain_push_then_forced_rm"]
        self.assertEqual(read_commands(exact).coarse_texts, ())

    def test_allows(self) -> None:
        for name, command in ALLOWED.items():
            with self.subTest(name):
                self.assertEqual(run_hook(command).returncode, 0)

    def test_cost_of_many_substitutions_is_linear(self) -> None:
        def cost(command: str) -> float:
            before = children_cpu_seconds()
            self.assertEqual(run_hook(command, STALL_SECONDS).returncode, 0)
            return (children_cpu_seconds() - before) / len(command)

        small, full = (
            "git push origin master; x " + "$(cat <<<x) " * count
            for count in (5000 // SHRINK, 5000)
        )
        assert_linear(self, cost, small, full)


if __name__ == "__main__":
    unittest.main()
