"""Canonical shell-command parsing: quoting, tokenizing, segmentation, and
first-binary resolution. Stdlib only, Python 3.10+. Same-directory import,
like _common.py: `from shell_parse import ...`.

Two segment splitters exist on purpose. shlex keeps an unspaced separator glued
to its neighbours at token level (`a&&b` is one token), so token-level
`split_token_segments` cannot see that split; string-level `split_segments`
finds it. Use the string-level one whenever a missed separator would hide a
command."""

# Keeps the `X | None` annotations below out of the runtime: the stock macOS
# `python3` is 3.9, where they raise TypeError at import. The tested floor
# stays 3.10 (see `_common.py`); a hook must only not crash on 3.9.
from __future__ import annotations

import functools
import re
import shlex
from os.path import basename
from typing import NamedTuple

# Matches a single- or double-quoted span. Byte-identical to the regex that
# today exists separately in prefer_tools.py (QUOTED_RE) and
# gateguard_fact_force.py (_QUOTED_RE).
_QUOTED_RE = re.compile(r"'[^']*'|\"[^\"]*\"")

# The unified separator set: && || ; | & (single `&` closes the A6
# `sleep 1 & cat file` hole).
SEPARATORS = ("&&", "||", ";", "|", "&")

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
# bash's pipe-stderr operator. It is matched FIRST, ahead of the bare `|`, and
# reported as the plain `|` separator: it is one operator, and a consumer that
# asks "was this segment introduced by a pipe?" must get the same answer for
# `a |& b` as for `a | b`. Splitting it into `|` + `&` instead would make the
# segment start with `&` and hide the real command behind it.
_PIPE_STDERR = "|&"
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
        if operator == "&" and command[: m.start()].endswith((">", "<")):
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


def first_binary(segment: str) -> str:
    """Resolve the effective first command of one segment: peel subshell
    openers, env-var assignments (`FOO=bar`), and wrappers (with their operand
    flags/positionals), then basename the result. Returns "" when the segment
    has no command word left after peeling."""
    i, tokens, _ = peel_command(segment)
    return basename(tokens[i]) if i < len(tokens) else ""


# --- Linear scanner: `scan_commands` ---

# Read as keywords, not words, while the command has no word yet.
_KEYWORDS = frozenset(
    "if then elif else fi do done while until esac ! { }".split()
)
_UNSUPPORTED_COMMANDS = ("coproc", "function")
# Each of these is a word of its own inside `[[ ... ]]`.
_TEST_OPERATORS = ("<", ">", "&&", "||")
_PROCESS_OPENERS = ("<(", ">(")
# Deepest nesting that is read. It keeps the recursion below Python's limit.
_MAX_DEPTH = 64

# What the scanner reads next at one level (`_Frame.state`).
_IN_COMMAND = "command"
_IN_TEST = "test"  # between `[[` and `]]`
_AT_CASE_ITEM = "case item"  # before a pattern list or `esac`
_IN_CASE_PATTERN = "case pattern"  # inside a pattern list, before its `)`

# An unquoted character of this set ends a word.
_METACHARACTERS = " \t\n;&|()<>"
_BLANK_RE = re.compile(r"[ \t]+")
_PLAIN_RE = re.compile(r"[^ \t\n;&|()<>\\'\"$`#]+")
_DOUBLE_QUOTED_RE = re.compile(r"[^\"\\$`]+")
# Longest first. `&>`, `;&` and `;;&` are matched whole so that they are refused,
# not read as a separator plus a rest.
_OPERATOR_RE = re.compile(r"&>|;;?&|&&|\|\||;;|\|&|\(\(|[;&|()<>\n]")
# `$(`, `${`, `$[` and `$$`; bash drops a line continuation after the `$`.
_EXPANSION_RE = re.compile(r"\$(?:\\\n)*[$({\[]")
_ARITHMETIC_RE = re.compile(rf"\$'|{_EXPANSION_RE.pattern}|[()'\"\\`]")
_PARAMETER_RE = re.compile(rf"\\[\s\S]|{_EXPANSION_RE.pattern}|[<>]\(|['\"`}}]")
# After `${`: `${ a; }` and `${| a; }` run commands, also past line continuations.
_BRACED_COMMAND_RE = re.compile(r"(?:\\\n)*[ \t\n|]")

_BACKTICKS_RE = re.compile(r"`([^`\\]*(?:\\[\s\S][^`\\]*)*)`")
_BACKTICK_ESCAPE_RE = re.compile(r"\\([`\\$])")
_QUOTED_BACKTICK_ESCAPE_RE = re.compile(r"\\([`\\$\"])")

_ANSI_C_RE = re.compile(r"\$'([^'\\]*(?:\\[\s\S][^'\\]*)*)'")
_ANSI_C_ESCAPE_RE = re.compile(
    r"\\(?:([abefnrtv\\'\"])|([0-7]{1,3})"
    r"|x([0-9a-fA-F]{1,2})|u([0-9a-fA-F]{1,4})|U([0-9a-fA-F]{1,8}))"
)
_ANSI_C_ESCAPES = {
    "a": "\a",
    "b": "\b",
    "e": "\x1b",
    "f": "\f",
    "n": "\n",
    "r": "\r",
    "t": "\t",
    "v": "\v",
    "\\": "\\",
    "'": "'",
    '"': '"',
}


class Redirect(NamedTuple):
    """One redirect of a command, its target with the quotes removed."""

    operator: str
    target: str


class Command(NamedTuple):
    """One simple command. `operator` introduced it, `quoted[i]` tells whether
    any part of `words[i]` was quoted, `previous` is the index of the command
    that pipes into it, `parent` the index of the command that holds its
    substitution. `coarse` marks a best-effort reading."""

    operator: str
    keywords: tuple[str, ...]
    words: tuple[str, ...]
    quoted: tuple[bool, ...]
    redirects: tuple[Redirect, ...]
    parent: int | None
    previous: int | None
    coarse: bool


class _Unparsed(Exception):
    """The text is malformed, or uses syntax the scanner does not read."""


class _Draft:
    """A `Command` under construction."""

    def __init__(self, operator: str, parent: int | None, previous: int | None):
        self.operator = operator
        self.parent = parent
        self.previous = previous
        self.keywords: list[str] = []
        self.words: list[str] = []
        self.quoted: list[bool] = []

    def is_case_head(self, size: int) -> bool:
        """True for the first `size` words of `case X in`."""
        return len(self.words) == size and self.words[0] == "case" and not self.quoted[0]

    def build(self) -> Command:
        return Command(
            operator=self.operator,
            keywords=tuple(self.keywords),
            words=tuple(self.words),
            quoted=tuple(self.quoted),
            redirects=(),
            parent=self.parent,
            previous=self.previous,
            coarse=False,
        )


class _Frame:
    """The scanner state of one substitution level."""

    def __init__(self, opener: str = "", parent: int | None = None):
        self.in_parentheses = opener.endswith("(")
        self.parent = parent
        self.state = _IN_COMMAND
        self.operator = opener  # the separator before the next command
        self.command: int | None = None  # index of the command in progress
        self.last: int | None = None  # index of the last finished command
        self.parts: list[str] | None = None  # the word in progress
        self.quoted = False
        self.subshells = 0
        self.cases = 0


def _decode_ansi_c_escape(match: re.Match[str]) -> str:
    name, octal, *_ = match.groups()
    if name:
        return _ANSI_C_ESCAPES[name]
    if octal:
        return chr(int(octal, 8) & 0xFF)  # bash keeps one byte
    code = int(match.group(match.lastindex or 0), 16)
    return chr(code) if code <= 0x10FFFF else match.group()


class _Scanner:
    """Reads a command text once, left to right. `pos` only moves forward, and
    every pattern is matched at `pos`, so the run time is linear. The body of a
    backtick substitution gets its own scanner, which adds to `commands`."""

    def __init__(self, text: str, commands: list[_Draft], depth: int = 0):
        self.text = text
        self.pos = 0
        self.commands = commands
        self.depth = depth

    def scan(self) -> tuple[Command, ...]:
        self._scan_level(_Frame())
        return tuple(draft.build() for draft in self.commands)

    def _scan_level(self, frame: _Frame) -> None:
        """Read up to the end of the text or the `)` that closes this level."""
        while self.pos < len(self.text):
            if self.text[self.pos] not in _METACHARACTERS:
                self._read_word_part(frame)
            elif self.text.startswith(_PROCESS_OPENERS, self.pos):
                self._read_expansion(frame, quoted=False)
            elif frame.parts is not None:
                # Ending a word can change the state, so look at it again.
                self._end_word(frame)
            elif blank := _BLANK_RE.match(self.text, self.pos):
                self.pos = blank.end()
            elif self._at_closer(frame):
                break
            elif frame.state == _IN_COMMAND:
                self._read_operator(frame)
            elif frame.state == _IN_TEST:
                self._read_test_operator(frame)
            else:
                self._read_case_operator(frame)
        if frame.parts is not None:
            self._end_word(frame)
        if frame.cases or frame.state == _IN_TEST:
            raise _Unparsed

    def _at_closer(self, frame: _Frame) -> bool:
        return (
            frame.in_parentheses
            and frame.state == _IN_COMMAND
            and not frame.subshells
            and self.text[self.pos] == ")"
        )

    def _enter(self) -> None:
        if self.depth == _MAX_DEPTH:
            raise _Unparsed
        self.depth += 1

    # Commands

    def _open_command(self, frame: _Frame) -> None:
        previous = frame.last if frame.operator == "|" else None
        frame.command = len(self.commands)
        self.commands.append(_Draft(frame.operator, frame.parent, previous))
        frame.operator = ""

    def _end_command(self, frame: _Frame) -> None:
        if frame.command is not None:
            frame.last = frame.command
            frame.command = None

    def _separate(self, frame: _Frame, operator: str) -> None:
        self._end_command(frame)
        # A newline never replaces another separator.
        if operator != "\n" or not frame.operator:
            frame.operator = operator

    # Words

    def _add_part(self, frame: _Frame, part: str, *, quoted: bool) -> None:
        """Append to the word in progress; the first part starts the word, and
        the command when none is open. Case patterns belong to no command."""
        if frame.parts is None:
            frame.parts = []
            if frame.command is None and frame.state == _IN_COMMAND:
                self._open_command(frame)
        frame.parts.append(part)
        frame.quoted = frame.quoted or quoted

    def _end_word(self, frame: _Frame) -> None:
        word, quoted = "".join(frame.parts or ()), frame.quoted
        frame.parts, frame.quoted = None, False
        if frame.state == _AT_CASE_ITEM and word == "esac" and not quoted:
            self._open_command(frame)
            self._add_keyword(frame, word)
        elif frame.state in (_AT_CASE_ITEM, _IN_CASE_PATTERN):
            frame.state = _IN_CASE_PATTERN
        elif not quoted and word in _KEYWORDS and not self._has_words(frame):
            self._add_keyword(frame, word)
        else:
            self._add_word(frame, word, quoted)

    def _has_words(self, frame: _Frame) -> bool:
        return frame.command is not None and bool(self.commands[frame.command].words)

    def _add_keyword(self, frame: _Frame, keyword: str) -> None:
        command = self.commands[frame.command]
        command.keywords.append(keyword)
        if keyword == "{":
            command.operator, command.previous = "{", None
        elif keyword == "esac" and frame.cases:
            frame.cases -= 1
            frame.state = _IN_COMMAND

    def _add_word(self, frame: _Frame, word: str, quoted: bool) -> None:
        command = self.commands[frame.command]
        if not quoted and not command.words:
            if word in _UNSUPPORTED_COMMANDS:
                raise _Unparsed
            if word == "[[":
                frame.state = _IN_TEST
        elif not quoted and word == "]]":
            frame.state = _IN_COMMAND
        command.words.append(word)
        command.quoted.append(quoted)
        if word == "in" and not quoted and command.is_case_head(3):
            self._end_command(frame)
            frame.cases += 1
            frame.state = _AT_CASE_ITEM

    def _read_word_part(self, frame: _Frame) -> None:
        char = self.text[self.pos]
        if run := _PLAIN_RE.match(self.text, self.pos):
            self.pos = run.end()
            self._add_part(frame, run.group(), quoted=False)
        elif char == "\\":
            self._read_escape(frame)
        elif char == "'":
            self._read_single_quoted(frame)
        elif char == '"':
            self._read_double_quoted(frame)
        elif char == "$":
            self._read_dollar(frame, quoted=False)
        elif char == "`":
            self._read_expansion(frame, quoted=False)
        elif frame.parts is not None:
            self.pos += 1
            self._add_part(frame, "#", quoted=False)
        else:
            newline = self.text.find("\n", self.pos)
            self.pos = len(self.text) if newline < 0 else newline

    def _read_escape(self, frame: _Frame) -> None:
        escaped = self.text[self.pos + 1 : self.pos + 2]
        self.pos += 2
        if escaped != "\n":
            self._add_part(frame, escaped or "\\", quoted=bool(escaped))

    def _read_single_quoted(self, frame: _Frame) -> None:
        end = self.text.find("'", self.pos + 1)
        if end < 0:
            raise _Unparsed
        self._add_part(frame, self.text[self.pos + 1 : end], quoted=True)
        self.pos = end + 1

    def _read_double_quoted(self, frame: _Frame) -> None:
        self._add_part(frame, "", quoted=True)
        self.pos += 1
        while self.pos < len(self.text):
            char = self.text[self.pos]
            if char == '"':
                self.pos += 1
                return
            if run := _DOUBLE_QUOTED_RE.match(self.text, self.pos):
                self.pos = run.end()
                self._add_part(frame, run.group(), quoted=True)
            elif char == "\\":
                escaped = self.text[self.pos + 1 : self.pos + 2]
                self.pos += 2
                if escaped != "\n":
                    part = escaped if escaped in '$`"\\' else "\\" + escaped
                    self._add_part(frame, part, quoted=True)
            elif char == "$":
                self._read_dollar(frame, quoted=True)
            else:
                self._read_expansion(frame, quoted=True)
        raise _Unparsed

    def _read_dollar(self, frame: _Frame, *, quoted: bool) -> None:
        if expansion := _EXPANSION_RE.match(self.text, self.pos):
            if expansion.group()[-1] != "$":
                self._read_expansion(frame, quoted=quoted)
                return
            # `$$` is one parameter: its second `$` starts no expansion or quote.
            self.pos = expansion.end()
            self._add_part(frame, "$$", quoted=quoted)
            return
        if quoted or not self.text.startswith(("'", '"'), self.pos + 1):
            self.pos += 1
            self._add_part(frame, "$", quoted=quoted)
            return
        ansi_c = _ANSI_C_RE.match(self.text, self.pos)
        if ansi_c is None:  # an open `$'`, or `$"`
            raise _Unparsed
        self.pos = ansi_c.end()
        decoded = _ANSI_C_ESCAPE_RE.sub(_decode_ansi_c_escape, ansi_c.group(1))
        # Bash ends the string at a decoded NUL.
        self._add_part(frame, decoded.partition("\0")[0], quoted=True)

    # Expansions: their text stays in the word as written

    def _read_expansion(self, frame: _Frame, *, quoted: bool) -> None:
        # The word starts first, so its command gets the lower index.
        self._add_part(frame, "", quoted=quoted)
        start = self.pos
        if self.text[start] == "$":
            self._skip_dollar(frame, quoted=quoted)
        elif self.text[start] == "`":
            self._skip_backticks(frame, quoted=quoted)
        else:
            self._skip_substitution(frame, self.text[start : start + 2], start + 2)
        self._add_part(frame, self.text[start : self.pos], quoted=quoted)

    def _read_arithmetic(self, frame: _Frame) -> None:
        """Read the command `((...))` as one word."""
        self._add_part(frame, "", quoted=False)
        start = self.pos
        self._skip_arithmetic(frame, start + 2)
        self._add_part(frame, self.text[start : self.pos], quoted=False)
        self._end_word(frame)

    def _skip_dollar(self, frame: _Frame, *, quoted: bool) -> None:
        """Move past `$(...)`, `$((...))` or `${...}`."""
        opener = _EXPANSION_RE.match(self.text, self.pos)
        kind = opener.group()[-1]
        if kind == "{":
            self._skip_parameter()
        elif kind == "[":
            raise _Unparsed
        elif not self.text.startswith("(", opener.end()):
            self._skip_substitution(frame, "$(", opener.end())
        elif quoted:
            self._enter()
            self._skip_arithmetic(frame, opener.end() + 1)
            self.depth -= 1
        else:
            self._skip_arithmetic(frame, opener.end() + 1)

    def _skip_substitution(self, frame: _Frame, opener: str, start: int) -> None:
        self._enter()
        self.pos = start
        self._scan_level(_Frame(opener, self._holder(frame)))
        if self.pos >= len(self.text):  # no closing `)`
            raise _Unparsed
        self.pos += 1
        self.depth -= 1

    def _skip_backticks(self, frame: _Frame, *, quoted: bool) -> None:
        found = _BACKTICKS_RE.match(self.text, self.pos)
        if found is None:
            raise _Unparsed
        escape_re = _QUOTED_BACKTICK_ESCAPE_RE if quoted else _BACKTICK_ESCAPE_RE
        body = escape_re.sub(r"\1", found.group(1))
        self._enter()
        inner = _Scanner(body, self.commands, self.depth)
        inner._scan_level(_Frame("`", self._holder(frame)))
        self.depth -= 1
        self.pos = found.end()

    def _holder(self, frame: _Frame) -> int | None:
        """The parent of a substitution. A case pattern belongs to no command."""
        return frame.parent if frame.command is None else frame.command

    def _skip_parameter(self) -> None:
        """Move past `${...}`, which may hold only text and other `${...}`."""
        depth = 0
        while found := _PARAMETER_RE.search(self.text, self.pos):
            token = found.group()
            self.pos = found.end()
            if token[0] == "\\" or token[-1] == "$":
                continue
            if token == "}":
                depth -= 1
                if not depth:
                    return
            elif token[-1] != "{" or _BRACED_COMMAND_RE.match(self.text, self.pos):
                raise _Unparsed
            else:
                depth += 1
        raise _Unparsed

    def _skip_arithmetic(self, frame: _Frame, start: int) -> None:
        """Move past the `))` of an arithmetic text that starts at `start`.
        Quotes only hide parentheses: substitutions run inside both kinds."""
        self.pos = start
        depth = 0
        quote = ""
        while found := _ARITHMETIC_RE.search(self.text, self.pos):
            token = found.group()
            self.pos = found.start()
            if token == "`":
                self._skip_backticks(frame, quoted=quote == '"')
                continue
            if token[0] == "$" and token[-1] in "({[":
                self._skip_dollar(frame, quoted=True)
                continue
            self.pos = found.end()
            if token == "$'":
                raise _Unparsed
            if token == "\\":
                self.pos += quote != "'"
            elif token in "'\"":
                if quote in ("", token):
                    quote = "" if quote else token
                    if token == '"' and quote:
                        self._enter()
                    elif token == '"':
                        self.depth -= 1
            elif quote or token[0] == "$":
                continue
            elif token == "(":
                depth += 1
            elif depth:
                depth -= 1
            elif self.text.startswith(")", self.pos):
                self.pos += 1
                return
            else:
                raise _Unparsed
        raise _Unparsed

    # Operators: no word is in progress here

    def _next_operator(self) -> str:
        return _OPERATOR_RE.match(self.text, self.pos).group()

    def _read_operator(self, frame: _Frame) -> None:
        operator = self._next_operator()
        if operator == "((" and not self._has_words(frame):
            self._read_arithmetic(frame)
            return
        self.pos += len(operator)
        if operator == "\n":
            # `in` may stand on a later line than `case X`.
            if frame.command is None or not self.commands[frame.command].is_case_head(2):
                self._separate(frame, operator)
        elif operator == "(" and not self._has_words(frame):
            frame.subshells += 1
            self._separate(frame, operator)
        elif operator == ")" and frame.subshells:
            frame.subshells -= 1
            self._separate(frame, operator)
        elif operator == ";;":
            self._separate(frame, operator)
            if frame.cases:
                frame.state = _AT_CASE_ITEM
        elif operator in SEPARATORS or operator == _PIPE_STDERR:
            self._separate(frame, "|" if operator == _PIPE_STDERR else operator)
        else:
            raise _Unparsed

    def _read_test_operator(self, frame: _Frame) -> None:
        operator = self._next_operator()
        self.pos += len(operator)
        if operator in _TEST_OPERATORS:
            self._add_word(frame, operator, quoted=False)
        elif operator != "\n":
            raise _Unparsed

    def _read_case_operator(self, frame: _Frame) -> None:
        char = self.text[self.pos]
        self.pos += 1
        if char == "(" and frame.state == _AT_CASE_ITEM:
            frame.state = _IN_CASE_PATTERN
        elif char == ")" and frame.state == _IN_CASE_PATTERN:
            frame.state = _IN_COMMAND
            self._separate(frame, char)
        elif char != "\n" and (char != "|" or frame.state == _AT_CASE_ITEM):
            raise _Unparsed


@functools.lru_cache(maxsize=128)
def scan_commands(command: str) -> tuple[Command, ...]:
    """Read `command` into its simple commands, in the order they start.
    Raises `_Unparsed` for malformed text and for syntax the scanner does not
    read, such as redirects and here-documents."""
    return _Scanner(command, []).scan()
