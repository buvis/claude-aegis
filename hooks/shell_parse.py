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

import re
import shlex
from collections.abc import Sequence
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
    f"{re.escape(_PIPE_STDERR)}|{_SEPARATOR_ALT}|{_SUBSHELL_ALT}"
)
# Walk a command: a quoted span is skipped (consumed, not captured), a
# separator or subshell opener (group 1) marks a split point.
_WALK_RE = re.compile(f"{_QUOTED_RE.pattern}|({_SEGMENT_RE.pattern})")

# Wrappers whose effective command is the next non-flag token, with no
# separate-token operand of their own. (`nice` is in OPERAND_WRAPPERS and
# `timeout` in BARE_POSITIONAL_WRAPPERS instead, because each takes an operand
# that plain flag-peeling cannot express.)
WRAPPERS = frozenset(
    {"xargs", "time", "sudo", "command", "env", "nohup", "stdbuf", "doas"}
)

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

# Most calls `invocations` reports for one command. Each call copies the words
# after it, so without a cap a long run of one name takes quadratic time.
_MAX_CALLS = 64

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
    (`/usr/bin/sudo` is reported as `sudo`), and a quoted word after a wrapper
    flag is not skipped: quote characters here are part of the word.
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
        elif name not in OPERAND_WRAPPERS and name not in BARE_POSITIONAL_WRAPPERS:
            break
        value_flags = OPERAND_WRAPPERS.get(name, frozenset())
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


def first_binary(segment: str) -> str:
    """Resolve the effective first command of one segment: peel subshell
    openers, env-var assignments (`FOO=bar`), and wrappers (with their operand
    flags/positionals), then basename the result. Returns "" when the segment
    has no command word left after peeling."""
    i, tokens, _ = peel_command(segment)
    return basename(tokens[i]) if i < len(tokens) else ""
