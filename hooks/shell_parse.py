"""Canonical shell-command parsing: quoting, tokenizing, segmentation, and
first-binary resolution. Stdlib only, Python 3.10+. Same-directory import,
like _common.py: `from shell_parse import ...`.

Two segment splitters exist on purpose. shlex keeps an unspaced separator glued
to its neighbours at token level (`a&&b` is one token), so token-level
`split_token_segments` cannot see that split; string-level `split_segments`
finds it. Use the string-level one whenever a missed separator would hide a
command.

A third reader, `scan_commands` (from `shell_scan`), returns one record per
command and falls back to a coarse reading for text it cannot parse."""

# Keeps the `X | None` annotations below out of the runtime: the stock macOS
# `python3` is 3.9, where they raise TypeError at import. The tested floor
# stays 3.10 (see `_common.py`); a hook must only not crash on 3.9.
from __future__ import annotations

import functools
import re
import shlex
from collections import Counter
from collections.abc import Iterator, Sequence
from os.path import basename
from typing import NamedTuple

# `X as X` marks a re-export.
from shell_scan import _PIPE_STDERR, SEPARATORS
from shell_scan import Command as Command
from shell_scan import Redirect as Redirect
from shell_scan import scan_commands as scan_commands

# Matches a single- or double-quoted span. Byte-identical to the regex that
# today exists separately in prefer_tools.py (QUOTED_RE) and
# gateguard_fact_force.py (_QUOTED_RE).
_QUOTED_RE = re.compile(r"'[^']*'|\"[^\"]*\"")

# Subshell/command-substitution openers: `$(` and backtick. Treated as
# separators at string level (they start a new nested command).
_SUBSHELL_OPENERS = ("$(", "`")

# Regex alternation of SEPARATORS, longest-first so `&&`/`||` match before the
# single-character `&`/`|` alternatives (Python re tries alternatives
# left-to-right and stops at the first match).
_SEPARATOR_ALT = "|".join(
    re.escape(s) for s in sorted(SEPARATORS, key=len, reverse=True)
)
_SUBSHELL_ALT = "|".join(re.escape(s) for s in _SUBSHELL_OPENERS)
_SEGMENT_RE = re.compile(
    f"{re.escape(_PIPE_STDERR)}|{_SEPARATOR_ALT}|{_SUBSHELL_ALT}",
)
# Walk a command: a quoted span is skipped (consumed, not captured), a
# separator or subshell opener (group 1) marks a split point.
_WALK_RE = re.compile(f"{_QUOTED_RE.pattern}|({_SEGMENT_RE.pattern})")

# Wrappers whose effective command is the next non-flag token, with no
# separate-token operand of their own. (`nice` is in OPERAND_WRAPPERS and
# `timeout` in BARE_POSITIONAL_WRAPPERS instead, because each takes an operand
# that plain flag-peeling cannot express.)
WRAPPERS = frozenset(
    {"xargs", "time", "sudo", "command", "env", "nohup", "stdbuf", "doas"},
)

# The flags of each wrapper that take their value as a separate word
# (`sudo -u root`). Read by `peel_words`; `peel_command` uses OPERAND_WRAPPERS.
WRAPPER_VALUE_FLAGS: dict[str, frozenset[str]] = {
    "sudo": frozenset(
        {
            "-C",
            "-D",
            "-R",
            "-T",
            "-U",
            "-g",
            "-h",
            "-p",
            "-r",
            "-t",
            "-u",
            "--chdir",
            "--chroot",
            "--close-from",
            "--command-timeout",
            "--group",
            "--host",
            "--other-user",
            "--prompt",
            "--role",
            "--type",
            "--user",
        },
    ),
    "doas": frozenset({"-C", "-u"}),
    "xargs": frozenset(
        {
            "-E",
            "-I",
            "-J",
            "-L",
            "-P",
            "-R",
            "-S",
            "-a",
            "-d",
            "-n",
            "-s",
            "--arg-file",
            "--delimiter",
            "--max-args",
            "--max-chars",
            "--max-procs",
            "--process-slot-var",
        },
    ),
    "env": frozenset({"-C", "-P", "-a", "-u", "--argv0", "--chdir", "--unset"}),
    "timeout": frozenset({"-k", "-s", "--kill-after", "--signal"}),
    "stdbuf": frozenset({"-e", "-i", "-o", "--error", "--input", "--output"}),
    "nice": frozenset({"-n", "--adjustment"}),
    "time": frozenset({"-f", "-o", "--format", "--output"}),
}

# Wrappers whose own command-selecting form takes a value in a SEPARATE token
# that is not itself a wrapped command. Maps the wrapper name to the flags
# whose own value-token must also be skipped (nice's `-n 10`). `nice` has NO
# bare positional of its own - every one of its forms (`-n 10`, old-style `-5`,
# or no flag at all) is followed directly by the wrapped command.
OPERAND_WRAPPERS: dict[str, frozenset[str]] = {
    "nice": frozenset({"-n"}),
}

# Wrappers whose own command-selecting form takes an UNFLAGGED positional value
# (`timeout 5 grep ...` - "5" is timeout's own duration). Separate from
# OPERAND_WRAPPERS because this positional is skipped unconditionally once past
# any leading flags, whereas `nice` has no such positional to skip. A wrapper
# cannot be in both sets.
BARE_POSITIONAL_WRAPPERS: frozenset[str] = frozenset({"timeout"})

# Commands whose arguments are text or patterns, never a command to run.
TEXT_COMMANDS = frozenset({"echo", "printf", "rg", "grep"})

# Commands that write their arguments, which may then be run.
_WRITERS = frozenset({"echo", "printf"})

# A pipe (`|` or `|&`, not `||`) into a subshell.
_PIPED_SUBSHELL_RE = re.compile(r"(?<!\|)\|&?\s*\(")

# A pipe into a compound command, or a process substitution: the records do not
# show what reads there.
_UNTRACED_PIPE_RE = re.compile(
    r"(?<!\|)\|&?\s*(?:[({]|(?:if|while|until|for|case)\b)|>\(",
)

# Commands that never run what they read.
_PLAIN_READERS = frozenset(
    [
        "cat",
        "git",
        "grep",
        "head",
        "jq",
        "less",
        "pbcopy",
        "rg",
        "sed",
        "sort",
        "tail",
        "tee",
        "wc",
    ],
)

# Readers that hand their here-document on unchanged, or nearly so.
_PASSERS = frozenset({"cat", "head", "sed", "sort", "tail", "tee"})

# Most calls `invocations` reports for one command. Each call copies the words
# after it, so without a cap a long run of one name takes quadratic time.
_MAX_CALLS = 64

# Shells: each runs its `-c` argument, or else the text on its stdin.
SHELL_NAMES = frozenset(
    {"bash", "sh", "zsh", "dash", "ksh", "ash", "mksh", "fish", "csh", "tcsh"},
)

# Long shell flags whose operand is the next word, unless that word starts with
# `-`.
_SHELL_OPERAND_FLAGS = frozenset({"--rcfile", "--init-file"})

# Commands that may run what a substitution gives them, also behind a wrapper.
# `eval`, `source` and `.` count only as the command word.
_OUTPUT_RUNNERS = SHELL_NAMES | {"ssh", "su", "$shell"}

# ssh options that always take the next word.
_SSH_OPERAND_FLAGS = frozenset(f"-{letter}" for letter in "BbcDEeFIiJLlmOoPpQRSWw")

# git global options that take the next word. Their `=` forms are one word.
_GIT_OPERAND_FLAGS = frozenset(
    {
        "-C",
        "-c",
        "--git-dir",
        "--work-tree",
        "--namespace",
        "--config-env",
        "--attr-source",
    },
)

# Redirects whose target is the text itself, not a file name.
_HERE_OPERATORS = frozenset({"<<", "<<-", "<<<"})

# Most distinct payloads `read_commands` reads, and their most characters
# together. The outermost text counts toward neither.
_MAX_PAYLOADS = 64
_MAX_PAYLOAD_CHARS = 1_000_000

_ENV_ASSIGN_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")

# Tokenize on whitespace, but keep a quoted span (which may contain spaces,
# e.g. `FOO="a b"` or `-u "a b"`) fused into its surrounding token.
_TOKEN_RE = re.compile(r"(?:[^\s'\"]+|'[^']*'|\"[^\"]*\")+")


def quoted_spans(command: str) -> list[tuple[int, int]]:
    """Return (start, end) offsets of every single- or double-quoted span in
    `command`, in order. `start`/`end` are the offsets of the opening and
    closing quote characters' span (end is exclusive, like `str` slicing)."""
    return [(m.start(), m.end()) for m in _QUOTED_RE.finditer(command)]


def strip_quoted(command: str) -> str:
    """Remove every quoted span from `command`, built on the same regex
    `quoted_spans` reads, so the two views can never diverge."""
    return _QUOTED_RE.sub("", command)


def tokenize(command: str, *, comments: bool = False) -> list[str] | None:
    """shlex-tokenize `command`. Returns None on ValueError (unparseable
    quoting, e.g. an unterminated quote) instead of raising - every caller
    decides its own fail-open/fail-closed stance on None."""
    try:
        return shlex.split(command, comments=comments)
    except ValueError:
        return None


def split_segments(command: str) -> list[tuple[str, str]]:
    """Split `command` into (separator, raw_segment) pairs at string level,
    skipping separators inside quoted spans. The first pair's separator is
    "" (never None). `separator` is one of SEPARATORS or a subshell opener
    ("$(" or "`") - whichever operator introduced that segment. Only the
    OPENING backtick of a pair splits; the closing one stays in its segment,
    the way `$(`'s closing `)` does."""
    segments: list[tuple[str, str]] = []
    separator = ""
    start = 0
    backtick_open = False
    for m in _WALK_RE.finditer(command):
        operator = m.group(1)
        if operator is None:
            continue
        if operator == "&" and command.endswith((">", "<"), 0, m.start()):
            # An `&` directly after a redirect operator is that redirect's
            # fd-duplication (`2>&1`, `>&2`, `<&3`), not a background
            # separator. The reverse order (`&>`) stays a separator by the
            # module's documented choice.
            continue
        if operator == _PIPE_STDERR:
            operator = "|"
        if operator == "`":
            if backtick_open:
                backtick_open = False
                continue
            backtick_open = True
        segments.append((separator, command[start : m.start()]))
        separator, start = operator, m.end()
    segments.append((separator, command[start:]))
    return segments


def split_token_segments(tokens: list[str]) -> list[list[str]]:
    """Split a shlex-tokenized command on SEPARATORS, token level. A GLUED
    separator stays inside its token (`a&&b` is one token) and is not split on.
    A separator that is a token of its own IS split on, even when the source
    quoted or backslash-escaped it (`echo ";" x` tokenizes to
    `["echo", ";", "x"]`, which is indistinguishable from a real separator at
    this level). Callers that need that quoting fidelity use the string-level
    `split_segments`."""
    result: list[list[str]] = []
    current: list[str] = []
    for token in tokens:
        if token in SEPARATORS:
            if current:
                result.append(current)
            current = []
        else:
            current.append(token)
    if current:
        result.append(current)
    return result


def peel_command(segment: str) -> tuple[int, list[str], list[str]]:
    """Peel one segment down to its command word.

    Returns `(index, tokens, wrappers)`: the index of the command word in
    `tokens`, the segment's tokens (a quoted span stays fused into one token),
    and the plain `WRAPPERS` names peeled. `index == len(tokens)` means empty.

    `first_binary` wraps this. Callers needing the tokens after the command
    word, or the peeled wrappers, call it directly: two copies of this peel
    drifted apart once already, so it lives here, not in `first_binary`.
    """
    seg = segment.strip()
    while opener := next((o for o in _SUBSHELL_OPENERS if seg.startswith(o)), ""):
        seg = seg[len(opener) :].lstrip()
    tokens = _TOKEN_RE.findall(seg)
    wrappers: list[str] = []
    i = 0
    while i < len(tokens):
        # Assignments are peeled here, not once before the loop, so that the
        # `env VAR=value cmd` form after a wrapper is peeled too.
        if _ENV_ASSIGN_RE.match(tokens[i]):
            i += 1
            continue
        word = tokens[i]
        if word in WRAPPERS:
            wrappers.append(word)
            i += 1
            while i < len(tokens) and tokens[i].startswith("-"):
                i += 1
                if i < len(tokens) and tokens[i][:1] in ("'", '"'):
                    i += 1
            continue
        if word in OPERAND_WRAPPERS:
            skip_value_flags = OPERAND_WRAPPERS[word]
            i += 1
            while i < len(tokens) and tokens[i].startswith("-"):
                flag = tokens[i]
                i += 1
                if flag in skip_value_flags and i < len(tokens):
                    i += 1
            continue
        if word in BARE_POSITIONAL_WRAPPERS:
            i += 1
            while i < len(tokens) and tokens[i].startswith("-"):
                i += 1
            if i < len(tokens):
                i += 1  # the wrapper's own bare positional operand (DURATION)
            continue
        break
    return i, tokens, wrappers


def peel_words(words: Sequence[str]) -> tuple[int, list[str]]:
    """Peel already-split words (a `Command`'s) down to the command word.

    Returns `(index, wrappers)`; `index == len(words)` means no command word.
    Same rules as `peel_command`, except that a wrapper is matched by basename
    (`/usr/bin/sudo` is reported as `sudo`), and the word after a wrapper flag
    is skipped, quoted or not, only when `WRAPPER_VALUE_FLAGS` lists the flag.
    """
    wrappers: list[str] = []
    i = 0
    while i < len(words):
        if _ENV_ASSIGN_RE.match(words[i]):
            i += 1
            continue
        name = basename(words[i])
        if name in WRAPPERS:
            wrappers.append(name)
        elif name not in WRAPPER_VALUE_FLAGS and name not in BARE_POSITIONAL_WRAPPERS:
            break
        value_flags = WRAPPER_VALUE_FLAGS.get(name, frozenset())
        i += 1
        while i < len(words) and words[i].startswith("-"):
            i += 2 if words[i] in value_flags else 1
        if name in BARE_POSITIONAL_WRAPPERS:
            i += 1  # the wrapper's own bare positional operand (DURATION)
    return min(i, len(words)), wrappers


class Invocation(NamedTuple):
    """One call of a named command. `name` is its lower-case basename, `args`
    the words after it, `command` the index into the commands given."""

    name: str
    args: tuple[str, ...]
    command: int


def invocations(commands: Sequence[Command], *names: str) -> tuple[Invocation, ...]:
    """Find every call of `names` (lower-case basenames) in `commands`.

    Any word can be a call, since an unknown wrapper may run its arguments
    (`docker exec c rm x`). Two exceptions: a quoted word is a call only as the
    command word, and in a `TEXT_COMMANDS` command that is not coarse, only the
    command word is a call. At most `_MAX_CALLS` calls are reported per command.
    """
    calls: list[Invocation] = []
    for number, command in enumerate(commands):
        words = command.words
        index, _ = peel_words(words)
        positions = range(len(words))
        if not command.coarse and index < len(words):
            if basename(words[index]).lower() in TEXT_COMMANDS:
                positions = range(index, index + 1)
        found = 0
        for i in positions:
            name = basename(words[i]).lower()
            if name in names and (i == index or not command.quoted[i]):
                calls.append(Invocation(name, tuple(words[i + 1 :]), number))
                found += 1
                if found == _MAX_CALLS:
                    break
    return tuple(calls)


class GitCall(NamedTuple):
    """One git call. `subcommand` is as written, `args` the words after it,
    `command` the index into the commands given."""

    subcommand: str
    args: tuple[str, ...]
    command: int


def git_calls(commands: Sequence[Command]) -> tuple[GitCall, ...]:
    """Find every call of git in `commands` that has a subcommand: the first
    word that is not a global option, the operand of one, or an expansion
    (`$OPTS`), which may hold options. `invocations` decides what is a call."""
    calls: list[GitCall] = []
    for _, args, command in invocations(commands, "git"):
        i = 0
        while i < len(args) and args[i].startswith(("-", "$", "`")):
            i += 2 if args[i] in _GIT_OPERAND_FLAGS else 1
        if i < len(args):
            calls.append(GitCall(args[i], args[i + 1 :], command))
    return tuple(calls)


class Reading(NamedTuple):
    """All commands of a text and of the payloads nested in it. `texts` holds
    the text, then each distinct payload in first-seen order. `truncated` means
    a limit stopped the reading, so commands may be missing. `coarse_texts`
    holds each scanned text that gave a coarse command."""

    commands: tuple[Command, ...]
    texts: tuple[str, ...]
    truncated: bool
    coarse_texts: tuple[str, ...]


def _shell_argument(args: Sequence[str]) -> Sequence[str]:
    """The `-c` argument of a shell called with `args`, as zero or one word: the
    first word after the `-c` flag that is not a flag or the operand of one."""
    has_c_flag = False
    i = 0
    while i < len(args) and args[i].startswith(("-", "+")):
        arg = args[i]
        i += 1
        if arg == "--" and has_c_flag:
            break
        is_long = arg.startswith("--")
        if arg.startswith("-") and not is_long and "c" in arg:
            has_c_flag = True
        # `o` or `O` anywhere in a group (`-euoc pipefail`) takes an operand.
        if arg in _SHELL_OPERAND_FLAGS or (not is_long and set("oO") & set(arg)):
            if i < len(args) and not args[i].startswith("-"):
                i += 1
    return args[i : i + 1] if has_c_flag else ()


def _ssh_words(args: Sequence[str]) -> Sequence[str]:
    """The words after the host of an ssh called with `args`."""
    i = 0
    while i < len(args) and args[i].startswith("-"):
        i += 2 if args[i] in _SSH_OPERAND_FLAGS else 1
    return args[i + 1 :]


def _here_payloads(command: Command) -> Iterator[Sequence[str]]:
    for redirect in command.redirects:
        if redirect.operator in _HERE_OPERATORS:
            yield (redirect.target,)


def here_texts(command: Command) -> Iterator[str]:
    """Each here-document and here-string that `command` reads."""
    for parts in _here_payloads(command):
        yield " ".join(parts)


def _command_word(command: Command) -> tuple[str, Sequence[str]]:
    """The lower-case basename of the command word, and the words after it."""
    index, _ = peel_words(command.words)
    if index == len(command.words):
        return "", ()
    return basename(command.words[index]).lower(), command.words[index + 1 :]


def _runs_stdin(command: Command) -> bool:
    """Whether `command` runs the text on its stdin as commands."""
    if invocations((command,), *SHELL_NAMES):
        return True
    if any(not _ssh_words(call.args) for call in invocations((command,), "ssh")):
        return True
    words = command.words
    index, wrappers = peel_words(words)
    if index < len(words):
        return words[index] in ("$SHELL", "${SHELL}")
    if "sudo" in wrappers:
        return any(
            word in ("--shell", "--login")
            or (word[:1] == "-" and word[:2] != "--" and bool(set("si") & set(word)))
            for word in words
        )
    return "xargs" in wrappers and "env" in wrappers


def _group_start(commands: Sequence[Command], end: int, seen: set[int]) -> int:
    """The index of the `{` command of the brace group that the empty command
    `end` closes, or of the last command walked before it."""
    depth = 0
    for number in range(end, -1, -1):
        member = commands[number]
        if not member.words:
            depth += 1
        elif member.operator == "{":
            depth -= 1
            if depth <= 0:
                return number
        if number - 1 in seen:
            return number
    return 0


def _upstream(
    commands: Sequence[Command],
    number: int | None,
    seen: set[int],
) -> Iterator[Command]:
    """The commands whose output reaches a pipe that starts at `number`: that
    command, the whole of a brace group that it closes, and the stages before.
    `seen` keeps a long pipeline from being walked once for each of its shells."""
    while number is not None and number not in seen:
        seen.add(number)
        left = commands[number]
        if left.words:
            yield left
            number = left.previous
            continue
        # The empty command of a `}`: take the whole group.
        start = _group_start(commands, number, seen)
        members = range(start, number)
        seen.update(members)
        yield from (commands[i] for i in members if commands[i].words)
        number = commands[start].previous


def _piped_payloads(left: Command) -> Iterator[Sequence[str]]:
    """The text that `left` writes into a pipe, when the words show it."""
    name, args = _command_word(left)
    if name in _WRITERS:
        yield args
    elif name in _PASSERS:
        yield from _here_payloads(left)


def written_texts(commands: Sequence[Command]) -> Iterator[tuple[Command, str]]:
    """Each text that an `echo`, `printf` or here-document reader of `commands`
    writes, except text that a redirect sends to a file."""
    for command in commands:
        if any(
            r.operator in (">", ">>") and not r.target.startswith(("/dev/", ">("))
            for r in command.redirects
        ):
            continue
        name, args = _command_word(command)
        if name in _WRITERS:
            yield command, " ".join(args)
        elif name in _PLAIN_READERS - {"git"}:  # that of git is a message
            for parts in _here_payloads(command):
                yield command, " ".join(parts)


def unread_here_texts(commands: Sequence[Command]) -> Iterator[str]:
    """Each here-document of a command that may run it in a way not read here."""
    for command in commands:
        if _command_word(command)[0] in _PLAIN_READERS or _runs_stdin(command):
            continue
        for parts in _here_payloads(command):
            yield " ".join(parts)


def feeds_unknown_reader(texts: Sequence[str], commands: Sequence[Command]) -> bool:
    """Whether a text may pipe into something that runs what it reads. Listing
    the runners never ends, so every consumer outside `_PLAIN_READERS` counts."""
    if any(_UNTRACED_PIPE_RE.search(_QUOTED_RE.sub("", text)) for text in texts):
        return True
    return any(
        command.previous is not None and _command_word(command)[0] not in _PLAIN_READERS
        for command in commands
    )


def cuts_off_calls(commands: Sequence[Command], name: str) -> bool:
    """Whether a command holds so many calls of `name` that some went unread."""
    counts = Counter(call.command for call in invocations(commands, name))
    return _MAX_CALLS in counts.values()


def _command_word_payloads(command: Command) -> Iterator[Sequence[str]]:
    """The payloads of commands that count only as the command word."""
    name, args = _command_word(command)
    if name == "watch":
        yield args
    elif name == "trap":
        yield args[1:2] if args[:1] == ("--",) else args[:1]
    elif name == "su":
        for i, arg in enumerate(args):
            if arg.startswith("--command="):
                yield (arg.partition("=")[2],)
            elif arg == "--command" or (
                arg.startswith("-") and not arg.startswith("--") and arg.endswith("c")
            ):
                yield args[i + 1 : i + 2]


def _substitutes_heredoc(command: Command) -> bool:
    """Whether a substitution may hand on the here-document of `command`."""
    if not any(_here_payloads(command)):
        return False
    name = _command_word(command)[0]
    return name in _PLAIN_READERS and name != "git"


def _runs_output(command: Command) -> bool:
    """Whether `command` runs what a substitution in it writes, as `bash <(…)`
    does. `git commit -m "$(…)"` does not."""
    index, _ = peel_words(command.words)
    if index < len(command.words) and command.words[index].startswith(("$(", "`")):
        return True
    if _command_word(command)[0] in ("eval", "source", "."):
        return True
    return bool(invocations((command,), *_OUTPUT_RUNNERS))


def _payloads(text: str, commands: Sequence[Command]) -> Iterator[Sequence[str]]:
    """Yield the words of each payload in `commands`, the commands of `text`.
    The words are not joined, so that the caller can check their length first."""
    # The records do not show a pipe into `(`, so the text has to.
    piped_subshell = _PIPED_SUBSHELL_RE.search(text) is not None
    seen: set[int] = set()
    # What feeds each `(`, kept for the next shell: the records do not show
    # where a subshell ends, so any later shell may be inside it.
    fed: list[int] = []
    # Decided once for each parent: a long one may hold thousands of substitutions.
    runs_output: dict[int, bool] = {}
    for number, command in enumerate(commands):
        if number and command.operator == "(" and piped_subshell:
            fed.append(number - 1)
        shells = invocations((command,), *SHELL_NAMES)
        for call in shells:
            yield _shell_argument(call.args)
        remotes = invocations((command,), "ssh")
        for call in remotes:
            yield _ssh_words(call.args)
        runs_stdin = _runs_stdin(command)
        passed_on = False
        parent = command.parent
        if parent is not None and _substitutes_heredoc(command):
            if parent not in runs_output:
                runs_output[parent] = _runs_output(commands[parent])
            passed_on = runs_output[parent]
        if shells or remotes or runs_stdin or passed_on:
            yield from _here_payloads(command)
        if runs_stdin:
            for start in (command.previous, *fed):
                for left in _upstream(commands, start, seen):
                    yield from _piped_payloads(left)
            fed.clear()  # walked once, so `seen` has them
        # A shell may run what a substitution writes.
        if command.parent is not None and _command_word(command)[0] in _WRITERS:
            yield _command_word(command)[1]
        # A builtin: only the shell runs it, so `yq eval ...` runs no text.
        if command.coarse or _command_word(command)[0] in ("eval", "builtin"):
            for call in invocations((command,), "eval"):
                yield call.args
        yield from _command_word_payloads(command)


def _shift(command: Command, offset: int) -> Command:
    """Move the indexes of `command` from its own text to the whole reading."""
    parent, previous = command.parent, command.previous
    return command._replace(
        parent=None if parent is None else parent + offset,
        previous=None if previous is None else previous + offset,
    )


@functools.lru_cache(maxsize=128)
def read_commands(text: str) -> Reading:
    """Read `text` and, breadth first, each text that its commands run: the
    argument of `bash -c`, `eval` or `ssh`, a here-document of a shell, a pipe
    from `echo` into a shell, an `echo` in a substitution. No payload is
    accepted from the first one past `_MAX_PAYLOADS` or `_MAX_PAYLOAD_CHARS`
    on; those accepted before it are still scanned."""
    commands: list[Command] = []
    texts = [text]
    coarse_texts: list[str] = []
    seen = {text}
    remaining = _MAX_PAYLOAD_CHARS
    truncated = False
    for current in texts:  # grows while it is read
        scanned = scan_commands(current)
        offset = len(commands)
        commands.extend(_shift(command, offset) for command in scanned)
        if any(command.coarse for command in scanned):
            coarse_texts.append(current)
        for parts in () if truncated else _payloads(current, scanned):
            size = sum(map(len, parts)) + len(parts) - 1
            if size <= 0:
                continue
            if size > remaining:
                truncated = True
                break
            payload = " ".join(parts)
            if payload in seen:
                continue
            if len(texts) > _MAX_PAYLOADS:
                truncated = True
                break
            seen.add(payload)
            texts.append(payload)
            remaining -= size
    return Reading(tuple(commands), tuple(texts), truncated, tuple(coarse_texts))


def first_binary(segment: str) -> str:
    """Resolve the effective first command of one segment: peel subshell
    openers, env-var assignments (`FOO=bar`), and wrappers (with their operand
    flags/positionals), then basename the result. Returns "" when the segment
    has no command word left after peeling."""
    i, tokens, _ = peel_command(segment)
    return basename(tokens[i]) if i < len(tokens) else ""
