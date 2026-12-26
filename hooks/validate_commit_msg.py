"""PreToolUse Bash hook: validate `git commit` messages.

Enforces conventional commit format (`<type>(<scope>): <description>`),
rejects Co-Authored-By and other generated-by boilerplate, and refuses
heredoc commit construction (policy is a plain, single-line `-m`).

The words of each `git commit` come from `shell_parse` and are read as git
reads them: every `-m` / `--message` value (repeated, attached, grouped as in
`-am`, a shortened long option), quoted or not. A sign-off (`-s`, `--signoff`)
and a boilerplate `--trailer` are refused too. Each commit of a command is
checked on its own. A commit with no message in its words (`-F file`, an editor
commit) is allowed. An unquoted type prefix (`-m fix: ok`) is allowed as well:
git takes only `fix:` as the message there.

Text that the shell scanner cannot parse (an array, a function, quotes inside
`${...}`, an open quote) gets a coarse reading, whose words do not give the
message. There a regex over the whole text finds the quoted messages, and
boilerplate or a heredoc anywhere in the text is refused. The words of each
commit are also read from the text, with quoted separators kept in their word
and comments skipped, to find a sign-off or a boilerplate `--trailer`. Commits
read this way are not each checked: an unquoted message (`-m wip`) is not
checked, and only the first quoted subject of all commits is checked. This is
accepted by design.

Policy: aegis/rules/development-workflow.md (Commit Messages section).
"""

import re
import shlex
import sys
from collections.abc import Iterator, Sequence

from _common import allow, capture_main, read_input
from lib.hook_flags import emit, is_disabled
from shell_parse import Command, GitCall, git_calls, read_commands

_HOOK_ID = "validate_commit_msg"

CONVENTIONAL_RE = re.compile(
    r"^(fix|feat|perf|refactor|style|test|docs|build|ops|chore)"
    r"(\([a-zA-Z0-9_./-]+\))?!?: [a-z]"
)
# Boilerplate trailers start their own line, possibly behind decoration (an
# emoji, a bullet, `>` quoting). `(?:^|\n)[^A-Za-z\n]*` anchors to a line start
# and skips any non-letter prefix - so it catches `🤖 Generated with Claude
# Code` while still ignoring a subject that merely names the term mid-sentence
# (`fix: document the generated-by rule`).
BOILERPLATE_RE = re.compile(
    r"(?:^|\n)[^A-Za-z\n]*(?:co-authored-by|signed-off-by|generated-by|generated with)",
    re.IGNORECASE,
)
# A real heredoc command-substitution (`$(cat <<DELIM ... )`). Policy forbids
# heredoc commits outright, so detecting the construction is enough - the body
# is not parsed. The `$(` requirement avoids firing on a literal "cat <<" that
# merely appears inside a quoted message.
HEREDOC_TRIGGER_RE = re.compile(r"\$\(\s*cat\s*<<")
# The `-m` / `--message` values of a text with a coarse reading: -m "x", -m 'x',
# -m"x", -am "x", --message "x", -m=x, --message=x. A bare (unquoted) value is
# only taken after `=`; a space-separated bare token is NOT captured.
_COARSE_MSG_RE = re.compile(
    r"(?<![\w=-])(?:--message|-[a-zA-Z]*m)"
    r"(?:=\s*(\"[^\"]*\"|'[^']*'|[^\s]+)"
    r"|\s*(\"[^\"]*\"|'[^']*'))"
)
# A whole unquoted message that is only a type prefix, as in `-m fix: ok`.
PREFIX_ONLY_RE = re.compile(
    r"(fix|feat|perf|refactor|style|test|docs|build|ops|chore)!?:"
)
# A command separator, a comment, or a word with its quotes. An open quote runs
# to the end. A word takes any `#` inside it, so a match that starts with `#`
# starts a word.
_TEXT_TOKEN_RE = re.compile(
    r"""[;&|()\n]|#[^\n]*"""
    r"""|(?:"(?:\\.|[^"\\])*"?|\$'(?:\\.|[^'\\])*'?|'[^']*'?|\\."""
    r"""|[^\s;&|()"'\\$]+|\$)+""",
    re.DOTALL,
)
_SEPARATORS = frozenset(";&|()\n")
_QUOTING_RE = re.compile(
    r"""\$?"((?:\\.|[^"\\])*)"?|\$'((?:\\.|[^'\\])*)'?|'([^']*)'?|\\(.)""",
    re.DOTALL,
)
# Long options of `git commit`, besides --message and --trailer, that take the
# next word as their value. Their `=` forms are one word.
_LONG_VALUE_OPTIONS = frozenset(
    {
        "--author",
        "--cleanup",
        "--date",
        "--file",
        "--fixup",
        "--pathspec-from-file",
        "--reedit-message",
        "--reuse-message",
        "--squash",
        "--template",
    }
)

NOT_CONVENTIONAL_TEMPLATE = """\
BLOCKED: commit message does not follow conventional commit format.
  Got: "{subject}"
  Expected: <type>(<scope>): <lowercase description>
  Types: fix|feat|perf|refactor|style|test|docs|build|ops|chore
  Rules: imperative present tense, no capital, no period, one line"""

TRAILING_PERIOD_TEMPLATE = """\
BLOCKED: commit message must not end with a period.
  Got: "{subject}\""""

BOILERPLATE_MSG = (
    "BLOCKED: commit message contains forbidden boilerplate "
    "(Co-Authored-By, Signed-Off-By, etc). Policy: do not include "
    "generated-by or co-authored-by trailers."
)

HEREDOC_MSG = (
    "BLOCKED: heredoc commit construction is not allowed. Use a simple "
    'single-line `git commit -m "<message>"`. '
    "Policy: aegis/rules/development-workflow.md (Commit Messages section)."
)


def _coarse_messages(command: str) -> list[str]:
    """All `-m` / `--message` values in order; empty when none are present."""
    out = []
    for eq_val, quoted_val in _COARSE_MSG_RE.findall(command):
        val = eq_val or quoted_val
        if len(val) >= 2 and val[0] in "\"'" and val[-1] == val[0]:
            val = val[1:-1]
        out.append(val)
    return out


def _read_short_group(arg: str) -> tuple[bool, str, str]:
    """Read a group of short options such as `-am`. Returns whether it asks for
    a sign-off, the letter that takes a value or "", and the attached value."""
    signoff = False
    for position, letter in enumerate(arg[1:], start=2):
        if letter == "s":
            signoff = True
        elif letter in "mCcFtuS":
            return signoff, letter, arg[position:]
    return signoff, "", ""


def _walk_args(
    args: Sequence[str],
) -> tuple[list[tuple[str, int]], list[str], bool]:
    """Read the words after `git commit` up to `--`. Returns the messages, each
    with the index of the word that holds it, the `--trailer` values, and
    whether a sign-off is asked for."""
    messages: list[tuple[str, int]] = []
    trailers: list[str] = []
    signoff = False
    i = 0
    while i < len(args) and args[i] != "--":
        arg = args[i]
        if arg.startswith("--"):
            name, equals, value = arg.partition("=")
            is_message = name.startswith("--me") and "--message".startswith(name)
            is_trailer = name.startswith("--tr") and "--trailer".startswith(name)
            if name.startswith("--si") and "--signoff".startswith(name):
                signoff = True
            if not equals and (is_message or is_trailer or name in _LONG_VALUE_OPTIONS):
                i += 1
                value = args[i] if i < len(args) else ""
            if is_message and i < len(args):
                messages.append((value, i))
            elif is_trailer:
                trailers.append(value)
        elif arg.startswith("-"):
            signs_off, letter, value = _read_short_group(arg)
            signoff = signoff or signs_off
            # -u and -S take only an attached value.
            if letter and not value and letter in "mCcFt":
                i += 1
                value = args[i] if i < len(args) else ""
            if letter == "m" and i < len(args):
                messages.append((value, i))
        i += 1
    return messages, trailers, signoff


def commit_messages(args: Sequence[str]) -> list[str]:
    """Every message value in `args`, the words after `git commit`, in order."""
    return [message for message, _ in _walk_args(args)[0]]


def has_forbidden_trailer(args: Sequence[str]) -> bool:
    """Whether `args`, the words after `git commit`, ask for a sign-off or add a
    boilerplate trailer."""
    _, trailers, signoff = _walk_args(args)
    return _is_forbidden(trailers, signoff)


def _is_forbidden(trailers: Sequence[str], signoff: bool) -> bool:
    return signoff or any(BOILERPLATE_RE.search(trailer) for trailer in trailers)


def _git_commit_args(words: Sequence[str]) -> list[Sequence[str]]:
    """The words after `git commit` when `words`, one command, make such a call.
    `shell_parse` reads git's own options from the first `git` word on."""
    for start, word in enumerate(words):
        if word.rsplit("/", 1)[-1] == "git":
            commands = read_commands(shlex.join(words[start:])).commands
            calls = git_calls(commands)
            return [call.args for call in calls if call.subcommand == "commit"]
    return []


def _text_commit_args(command: str) -> Iterator[Sequence[str]]:
    """The words after `git commit` for each commit in the text of `command`,
    where a separator inside quotes (closed or still open) or in a comment ends
    nothing."""
    words: list[str] = []
    for token in [*_TEXT_TOKEN_RE.findall(command), ";"]:
        if token in _SEPARATORS:
            yield from _git_commit_args(words)
            words = []
            continue
        # Joined here, not before: a comment does not continue on the next line.
        token = token.replace("\\\n", "")
        if token and not token.startswith("#"):
            words.append(
                _QUOTING_RE.sub(lambda m: m[1] or m[2] or m[3] or m[4] or "", token)
            )


def _first_line(text: str) -> str:
    return next((line.strip() for line in text.splitlines() if line.strip()), "")


def _subject_refusal(subject: str) -> str:
    """Why `subject` is refused, or "" when it is good or empty."""
    if subject and not CONVENTIONAL_RE.match(subject):
        return NOT_CONVENTIONAL_TEMPLATE.format(subject=subject)
    if subject.endswith("."):
        return TRAILING_PERIOD_TEMPLATE.format(subject=subject)
    return ""


def _coarse_refusal(command: str, calls: Sequence[GitCall]) -> str:
    """Why the commits `calls`, all with a coarse reading, are refused, or "".
    The text is read once for all of them, so the time stays linear."""
    # The words of a coarse call can stop at a separator inside a message, so
    # the text is read for sign-offs and trailers too.
    every_args = [*(call.args for call in calls), *_text_commit_args(command)]
    if any(has_forbidden_trailer(args) for args in every_args):
        return BOILERPLATE_MSG
    text = "\n".join(_coarse_messages(command))
    if BOILERPLATE_RE.search(text):
        return BOILERPLATE_MSG
    return _subject_refusal(_first_line(text))


def _call_refusal(call: GitCall, cmd: Command) -> str:
    """Why the commit `call`, found in `cmd`, is refused, or ""."""
    messages, trailers, signoff = _walk_args(call.args)
    if any(HEREDOC_TRIGGER_RE.search(message) for message, _ in messages):
        return HEREDOC_MSG
    text = "\n\n".join(message for message, _ in messages)
    if _is_forbidden(trailers, signoff) or BOILERPLATE_RE.search(text):
        return BOILERPLATE_MSG
    subject = _first_line(text)
    if PREFIX_ONLY_RE.fullmatch(subject):
        start = len(cmd.words) - len(call.args)
        if not cmd.quoted[start + messages[0][1]]:
            return ""
    return _subject_refusal(subject)


def _refusal(command: str) -> str:
    """Why `command` is refused, or "" when it is allowed."""
    commands = read_commands(command).commands
    calls = [call for call in git_calls(commands) if call.subcommand == "commit"]
    if not calls:
        return ""
    if any(cmd.coarse for cmd in commands):
        if HEREDOC_TRIGGER_RE.search(command):
            return HEREDOC_MSG
        if BOILERPLATE_RE.search(command):
            return BOILERPLATE_MSG
    coarse_calls = [call for call in calls if commands[call.command].coarse]
    if coarse_calls and (refusal := _coarse_refusal(command, coarse_calls)):
        return refusal
    for call in calls:
        cmd = commands[call.command]
        if not cmd.coarse and (refusal := _call_refusal(call, cmd)):
            return refusal
    return ""


def main() -> None:
    if is_disabled(_HOOK_ID):
        allow()
    data = read_input()
    command = (data.get("tool_input") or {}).get("command") or ""
    refusal = _refusal(command)
    emit(
        "block" if refusal else "allow",
        refusal,
        hook_id=_HOOK_ID,
        ctx={"tool": "Bash", "target": command},
    )


def run(payload: dict) -> tuple[int, str, str]:
    return capture_main(main, payload)


if __name__ == "__main__":
    _code, _out, _err = run(read_input())
    if _out:
        sys.stdout.write(_out)
    if _err:
        sys.stderr.write(_err)
    sys.exit(_code)
