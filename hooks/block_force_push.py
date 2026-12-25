"""PreToolUse Bash hook: block force pushes from running automatically.

A `git push` carrying a force indicator (`--force`, `-f`, `--force-with-lease`,
`--mirror`, or a `+`-prefixed refspec) can overwrite commits on the remote.
This hook denies such a push (exit 2). It does not make force pushing impossible: the
block message points the user at the `!` prefix, which runs a command outside
the agent tool layer and so bypasses this hook. The effect is that a force
push always takes a deliberate human action and never runs silently.

Policy: aegis/rules/development-workflow.md (Force Push section).
"""

from __future__ import annotations

import re
import sys
from itertools import islice

from _common import allow, block, capture_main, read_input
from shell_parse import (
    TEXT_COMMANDS,
    Command,
    GitCall,
    git_calls,
    peel_words,
    read_commands,
    split_token_segments,
    tokenize,
)

BLOCK_MSG = (
    "If this force push is genuinely needed, ask the user to run it "
    "themselves with the `!` prefix (e.g. `! git push --force-with-lease "
    "origin master`), which bypasses this hook.\n"
    "BLOCKED: force push is not run automatically. `git push` with --force, "
    "-f, --force-with-lease, or a +refspec rewrites remote history. "
    "Policy: aegis/rules/development-workflow.md (Force Push section)."
)


def is_git_token(token: str) -> bool:
    """True for `git` invoked bare or by path (`/usr/bin/git`, `./git`)."""
    return token == "git" or token.endswith("/git")


def _is_force_argument(arg: str) -> bool:
    """True for a `git push` argument that forces the update.

    That is `--force`, `--force-with-lease` or `--mirror` (git accepts any
    unambiguous prefix; `--force-w` is the shortest that cannot mean
    `--force-if-includes`), a short flag group holding `f`, or a `+` refspec.
    """
    if arg.startswith("+"):
        return len(arg) > 1
    if not arg.startswith("--"):
        return arg.startswith("-") and "f" in arg
    name = arg.split("=", 1)[0]
    if name.startswith("--force-w") and "--force-with-lease".startswith(name):
        return True
    return arg == "--force" or (len(arg) >= 3 and "--mirror".startswith(arg))


def is_forced_push(call: GitCall) -> bool:
    """True when the git call is a `push` carrying a force indicator."""
    return call.subcommand == "push" and any(map(_is_force_argument, call.args))


def is_force_push(command: str) -> bool:
    """True when the command runs a forced `git push`, nested commands included.

    Only the texts that were read coarsely get the token check as well.
    """
    reading = read_commands(command)
    commands = [*reading.commands]
    for parsed in reading.commands:
        reread = _read_from_quoted_git(parsed)
        if reread is None:
            return True
        commands.extend(reread)
    if any(is_forced_push(call) for call in git_calls(commands)):
        return True
    return any(map(_is_forced_by_tokens, reading.coarse_texts))


def _read_from_quoted_git(command: Command) -> list[Command] | None:
    """Re-read the command from each quoted or escaped `git` among its words.

    `exec "git" push -f` or `docker exec c \\git push -f` may run that word.
    A text command (`echo`, `rg`) only takes it as data. At most 64 are read,
    so a very long command stays cheap; None means there are more, to be denied.
    """
    index, _ = peel_words(command.words)
    if index < len(command.words):
        if command.words[index].rsplit("/", 1)[-1] in TEXT_COMMANDS:
            return []
    found = (
        i
        for i, (word, quoted) in enumerate(zip(command.words, command.quoted))
        if quoted and is_git_token(word)
    )
    starts = list(islice(found, 65))
    if len(starts) > 64:
        return None
    return [
        command._replace(
            words=command.words[i:],
            quoted=(False, *command.quoted[i + 1 :]),
        )
        for i in starts
    ]


def _is_forced_by_tokens(text: str) -> bool:
    """True when any token segment of the text is a forced `git push`."""
    tokens = tokenize(text, comments=True)
    if tokens is None:
        # Unparseable command. A force push is unlikely to be unparseable, and
        # blocking on ambiguity would be noisy; allow it through.
        return False
    for segment in split_token_segments(tokens):
        if not any(is_git_token(t) for t in segment) or "push" not in segment:
            continue
        push_args = segment[segment.index("push") + 1 :]
        if is_forced_push(GitCall("push", tuple(push_args), 0)):
            return True
    return False


def main() -> None:
    data = read_input()
    command = (data.get("tool_input") or {}).get("command") or ""
    # Quotes, backslashes and line continuations can split the word.
    if "push" not in re.sub(r"""\\\n|["'\\]""", "", command):
        allow()
    if is_force_push(command):
        block(BLOCK_MSG)
    allow()


def run(payload: dict) -> tuple[int, str, str]:
    return capture_main(main, payload)


if __name__ == "__main__":
    _code, _out, _err = run(read_input())
    if _out:
        sys.stdout.write(_out)
    if _err:
        sys.stderr.write(_err)
    sys.exit(_code)
