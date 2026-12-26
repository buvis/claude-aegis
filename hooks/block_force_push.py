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
from collections.abc import Sequence
from itertools import islice

from _common import allow, block, capture_main, read_input
from shell_parse import (
    TEXT_COMMANDS,
    Command,
    GitCall,
    cuts_off_calls,
    feeds_unknown_reader,
    git_calls,
    here_texts,
    invocations,
    peel_words,
    read_commands,
    split_token_segments,
    tokenize,
    unread_here_texts,
    written_texts,
)

BLOCK_MSG = (
    "If this force push is genuinely needed, ask the user to run it "
    "themselves with the `!` prefix (e.g. `! git push --force-with-lease "
    "origin master`), which bypasses this hook.\n"
    "BLOCKED: force push is not run automatically. `git push` with --force, "
    "-f, --force-with-lease, or a +refspec rewrites remote history. "
    "Policy: aegis/rules/development-workflow.md (Force Push section)."
)


# A separator or a newline. `>&` and `&>` are redirects, so their `&` is not one.
_BREAK_RE = re.compile(r"(?<![<>])&(?!>)|[;|()\n]")
# A `$(...)` that holds no parentheses.
_SUBSTITUTION_RE = re.compile(r"\$\([^()]*\)")
# What can be glued to a word in a text that was not parsed.
_GLUE_RE = re.compile(r"[;&|()]")
# Line continuations, quotes and backslashes.
_QUOTING_RE = re.compile(r"""\\\n|["'\\]""")
# What ends a word when the text is not cut into commands.
_SPLIT_RE = re.compile(r"[\s;&|()<>{}`]")
# A `+` refspec whose name comes from a substitution or from braces.
_PLUS_NAME_RE = re.compile(r"\+[`{]")
# A line continuation: an odd number of backslashes before the newline.
_CONTINUATION_RE = re.compile(r"(?<!\\)((?:\\\\)*)\\\n")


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

    A text that was read coarsely also gets the order check. A text written into
    a pipe that may run it, or handed to an unread here-document consumer, gets
    the token check. So does the whole text when a limit cut the reading short.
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
    if any(map(_is_forced_in_order, reading.coarse_texts)):
        return True
    # The token checks come last: they are the slow ones on a very long word.
    texts = []
    if reading.truncated or cuts_off_calls(reading.commands, "git"):
        texts.append(command)
    if _substitutes_force_argument(reading.commands):
        return True
    if _feeds_force_argument(reading.commands):
        return True
    written = [*unread_here_texts(reading.commands)]
    if feeds_unknown_reader(reading.texts, reading.commands):
        written.extend(text for _, text in written_texts(reading.commands))
    for text in written:
        texts.extend(_lines_to_check(text))
    return any(map(_is_forced_by_tokens, texts))


def _is_forced_in_order(text: str) -> bool:
    """True when `git`, then `push`, then a force argument stand in the text, at
    any distance.

    A coarse text has no reliable command limits, so it is not cut into segments:
    a wrong cut would part the flag from its `push`. The price is a denial of
    `git push; rm -f x` in such a text.
    """
    bare = _QUOTING_RE.sub("", text)
    words = _SPLIT_RE.sub(" ", _PLUS_NAME_RE.sub("+x ", bare)).split()
    git = next((i for i, w in enumerate(words) if is_git_token(w.lower())), len(words))
    if "push" not in words[git:]:
        return False
    return any(map(_is_force_argument, words[words.index("push", git) + 1 :]))


def _lines_to_check(text: str) -> list[str]:
    """The lines of a written text: a `-f` on a later line belongs to another
    command. A quote that spans lines needs the whole text as well."""
    if not _mentions_push(text):
        return []
    lines = _CONTINUATION_RE.sub(r"\1", text).split("\n")
    if any(tokenize(line, comments=True) is None for line in lines):
        return [*lines, text]
    return lines


def _mentions_push(text: str) -> bool:
    """Whether `push` is in the text; quotes and backslashes can split the word."""
    return "push" in _QUOTING_RE.sub("", text)


def _substitutes_force_argument(commands: Sequence[Command]) -> bool:
    """True for `git push $(echo -f)`: a substitution writes the force flag."""
    pushes = {c.command for c in git_calls(commands) if c.subcommand == "push"}
    return any(
        command.parent in pushes and any(map(_is_force_argument, text.split()))
        for command, text in written_texts(commands)
    )


def _feeds_force_argument(commands: Sequence[Command]) -> bool:
    """True for `xargs git push <<< -f`: stdin gives git its arguments."""
    for call in invocations(commands, "git"):
        command = commands[call.command]
        if "xargs" not in peel_words(command.words)[1]:
            continue
        stdin = [word for text in here_texts(command) for word in text.split()]
        pushes = "push" in call.args or stdin[:1] == ["push"]
        if pushes and any(map(_is_force_argument, stdin)):
            return True
    return False


def _read_from_quoted_git(command: Command) -> list[Command] | None:
    """Re-read the command from each quoted or escaped `git` among its words.

    `exec "git" push -f` or `docker exec c \\git push -f` may run that word.
    A text command (`echo`, `rg`) only takes it as data. At most 64 are read,
    so a very long command stays cheap; None means there are more, to be denied.
    """
    index, _ = peel_words(command.words)
    if index < len(command.words):
        if command.words[index].rsplit("/", 1)[-1].lower() in TEXT_COMMANDS:
            return []
    found = (
        i
        for i, (word, quoted) in enumerate(zip(command.words, command.quoted))
        if quoted and is_git_token(word.lower())
    )
    starts = list(islice(found, 65))
    if len(starts) > 64:
        return None
    # Later words count as quoted, so each re-read gives one call and stays cheap.
    return [
        command._replace(
            words=command.words[i:],
            quoted=(False, *(True,) * (len(command.words) - i - 1)),
        )
        for i in starts
    ]


def _is_forced_by_tokens(text: str) -> bool:
    """True when any token segment of the text is a forced `git push`, as
    written or with the separators that touch a word set apart."""
    if not _mentions_push(text):
        return False
    if _has_forced_segment(text) or _has_forced_segment(_set_apart(text)):
        return True
    # A separator inside a substitution would take the flag away from its `push`.
    flat = text
    for _ in range(8):  # bounded, so deep nesting stays within the hook timeout
        flat, found = _SUBSTITUTION_RE.subn("x", flat)
        if not found:
            break
    return flat != text and _has_forced_segment(_set_apart(flat))


def _set_apart(text: str) -> str:
    # The newline stays, since it ends a comment.
    return _BREAK_RE.sub(lambda m: " ;\n" if m[0] == "\n" else " ; ", text)


def _has_forced_segment(text: str) -> bool:
    tokens = tokenize(text, comments=True)
    if tokens is None:
        # Unparseable command. A force push is unlikely to be unparseable, and
        # blocking on ambiguity would be noisy; allow it through.
        return False
    for segment in split_token_segments(tokens):
        if "push" not in segment:
            continue
        if not any(is_git_token(_GLUE_RE.split(t)[-1]) for t in segment):
            continue
        push_args = segment[segment.index("push") + 1 :]
        # Each word also up to its glue, so `--force;echo` counts as `--force`.
        push_args += [_GLUE_RE.split(a, maxsplit=1)[0] for a in push_args]
        if is_forced_push(GitCall("push", tuple(push_args), 0)):
            return True
    return False


def main() -> None:
    data = read_input()
    command = (data.get("tool_input") or {}).get("command") or ""
    # `$'...'` can spell the word with escapes.
    if "$'" not in command and not _mentions_push(command):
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
