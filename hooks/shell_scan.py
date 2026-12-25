"""Linear shell scanner: `scan_commands` reads a command text into its simple
commands. Stdlib only, same-directory import. `shell_parse` re-exports it."""

# Keeps the `X | None` annotations out of the runtime, as in `shell_parse.py`.
from __future__ import annotations

import functools
import re
from typing import NamedTuple

# The unified separator set: && || ; | & (single `&` closes the A6
# `sleep 1 & cat file` hole).
SEPARATORS = ("&&", "||", ";", "|", "&")

# bash's pipe-stderr operator. It is matched FIRST, ahead of the bare `|`, and
# reported as the plain `|` separator: it is one operator, and a consumer that
# asks "was this segment introduced by a pipe?" must get the same answer for
# `a |& b` as for `a | b`. Splitting it into `|` + `&` instead would make the
# segment start with `&` and hide the real command behind it.
_PIPE_STDERR = "|&"

# Read as keywords, not words, while the command has no word or redirect yet.
_KEYWORDS = frozenset(
    "if then elif else fi do done while until esac ! { }".split()
)
# After a leading `time`, bash still expects a command behind these words.
_TIME_WORDS = _KEYWORDS | {"time", "-p", "--"}
_UNSUPPORTED_COMMANDS = ("coproc", "function")
# Each of these is a word of its own inside `[[ ... ]]`.
_TEST_OPERATORS = ("<", ">", "&&", "||")
_PROCESS_OPENERS = ("<(", ">(")
_HERE_DOCUMENT_OPERATORS = ("<<", "<<-")
# Each operator that a line continuation can split into a shorter one and a rest.
_LONG_OPERATORS = frozenset(
    "&& || ;; ;& ;;& |& (( $(( &> &>> >> >| <> >& <& << <<- <<< <( >(".split()
)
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
_CONTINUATIONS_RE = re.compile(r"(?:\\\n)+")
_PLAIN_RE = re.compile(r"[^ \t\n;&|()<>\\'\"$`#]+")
_DOUBLE_QUOTED_RE = re.compile(r"[^\"\\$`]+")
# Longest first. `;&` and `;;&` are matched whole so that they are refused, not
# read as a separator plus a rest.
_OPERATOR_RE = re.compile(r";;?&|&&|\|\||;;|\|&|\(\(|[;&|()<>\n]")
_REDIRECT_RE = re.compile(r"&>>|<<-|<<<|&>|>>|>\||<>|>&|<&|<<|[<>]")
_DESCRIPTOR_RE = re.compile(r"[0-9]+")
_BRACKET_RE = re.compile(r"[\[\]]")
_SUBSCRIPT_RE = re.compile(r"[A-Za-z_]\w*\[")
_ASSIGNMENT_RE = re.compile(r"[A-Za-z_]\w*(?:\[[\s\S]*\])?\+?=")
# `$(`, `${`, `$[` and `$$`; bash drops a line continuation after the `$`.
_EXPANSION_RE = re.compile(r"\$(?:\\\n)*[$({\[]")
_DOLLAR_QUOTE_RE = re.compile(r"\$(?:\\\n)*['\"]")
_ARITHMETIC_RE = re.compile(rf"\$(?:\\\n)*'|{_EXPANSION_RE.pattern}|[()'\"\\`]")
_PARAMETER_RE = re.compile(rf"\\[\s\S]|{_EXPANSION_RE.pattern}|[<>](?:\\\n)*\(|['\"`}}]")
# After `${`: `${ a; }` and `${| a; }` run commands, also past line continuations.
_BRACED_COMMAND_RE = re.compile(r"(?:\\\n)*[ \t\n|]")

# One line of a here-document body and its newline. With an unquoted delimiter,
# a backslash takes the next character along, so a continued line is one match.
_LITERAL_LINE_RE = re.compile(r"([^\n]*)(\n?)")
_CONTINUED_LINE_RE = re.compile(r"((?:[^\\\n]+|\\[\s\S]?)*)(\n?)")
_BODY_RE = re.compile(rf"\\[\s\S]|{_EXPANSION_RE.pattern}|`")

_BACKTICKS_RE = re.compile(r"`([^`\\]*(?:\\[\s\S][^`\\]*)*)`")
_BACKTICK_ESCAPE_RE = re.compile(r"\\([`\\$])")
_QUOTED_BACKTICK_ESCAPE_RE = re.compile(r"\\([`\\$\"])")

# The coarse reading: quoting characters are blanks, and a `$` that opens no
# substitution belongs to its word. `${ a; }` runs a command, `${ a}` does not.
_QUOTING_TO_BLANKS = str.maketrans("'\"\\", "   ")
_COARSE_OPENER = r"\(|\{(?=[ \t])(?![ \t]*[^ \t\n;&|()<>`]*\})"
_COARSE_TOKEN_RE = re.compile(
    rf"(?P<redirect>{_REDIRECT_RE.pattern})"
    rf"|(?P<separator>&&|\|\||\|&|\$(?:{_COARSE_OPENER})|[;|&()`\n])"
    rf"|(?P<word>(?:[^ \t\n;&|()<>`$]+|\$(?!{_COARSE_OPENER}))+)"
)
_COARSE_OPERATORS = {_PIPE_STDERR: "|", "${": "$("}
# A `#` that can begin a comment; the coarse reading does not track quotes.
_COMMENT_START_RE = re.compile(r"(?:^|[ \t;&|()<>`])#")

_ANSI_C_RE = re.compile(r"\$(?:\\\n)*'([^'\\]*(?:\\[\s\S][^'\\]*)*)'")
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
    """One redirect of a command, its target with the quotes removed. The
    target of a here-document is its body."""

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


class _HereDocument(NamedTuple):
    """A here-document whose body is not read yet: `redirects[index]` of the
    command `owner`."""

    owner: int
    index: int
    operator: str
    delimiter: str
    quoted: bool


class _Draft:
    """A `Command` under construction."""

    def __init__(self, operator: str, parent: int | None, previous: int | None):
        self.operator = operator
        self.parent = parent
        self.previous = previous
        self.keywords: list[str] = []
        self.words: list[str] = []
        self.quoted: list[bool] = []
        self.redirects: list[Redirect] = []
        self.time_words = 0  # length of the leading `time`, `time -p !`, ...
        self.takes_assignment = True  # the next word can be an assignment

    def add_word(self, word: str, quoted: bool) -> None:
        is_time_word = word == "time" or (self.words and word in _TIME_WORDS)
        if is_time_word and not quoted and self.time_words == len(self.words):
            self.time_words += 1
        elif not _ASSIGNMENT_RE.match(word):
            self.takes_assignment = False
        self.words.append(word)
        self.quoted.append(quoted)

    def is_loop_head(self) -> bool:
        """True for `for X` and `select X`, also after `time`. An unquoted `do`
        starts the loop body there, without a separator."""
        return (
            len(self.words) == self.time_words + 2
            and self.words[-2] in ("for", "select")
            and not any(self.quoted[-2:])
            and not self.redirects
        )

    def is_case_head(self, size: int) -> bool:
        """True for the first `size` words of `case X in`."""
        return (
            len(self.words) == size
            and self.words[0] == "case"
            and not self.quoted[0]
            and not self.redirects
        )

    def build(self) -> Command:
        return Command(
            operator=self.operator,
            keywords=tuple(self.keywords),
            words=tuple(self.words),
            quoted=tuple(self.quoted),
            redirects=tuple(self.redirects),
            parent=self.parent,
            previous=self.previous,
            coarse=False,
        )


class _Frame:
    """The scanner state of one substitution level."""

    def __init__(self, opener: str = "", parent: int | None = None):
        self.is_nested = bool(opener)
        self.in_parentheses = opener.endswith("(")
        self.parent = parent
        self.state = _IN_COMMAND
        self.operator = opener  # the separator before the next command
        self.command: int | None = None  # index of the command in progress
        self.last: int | None = None  # index of the last finished command
        self.parts: list[str] | None = None  # the word in progress
        self.quoted = False
        self.has_bracket = False  # the word in progress has an unquoted `[`
        self.open_brackets = 0  # depth in its first unquoted `[...]`
        self.redirect = ""  # the redirect operator that waits for its target
        self.here_documents: list[_HereDocument] = []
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
    backtick substitution or a here-document gets its own scanner, which adds to
    `commands`."""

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
        if frame.redirect:
            self._end_redirect(frame, "", quoted=False)
        if frame.cases or frame.state == _IN_TEST:
            raise _Unparsed
        if frame.is_nested and frame.here_documents:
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
        # A newline replaces no other separator and introduces no first command.
        if operator != "\n" or (frame.last is not None and not frame.operator):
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
        # `if(a)` holds a subshell, but `!(a)` can be a pattern.
        if word in _KEYWORDS and not quoted and self.text.startswith("(", self.pos):
            raise _Unparsed
        redirect = _REDIRECT_RE.match(self.text, self.pos)
        operator = redirect.group() if redirect else ""
        # Bash can read `a[1<<2]=3` as an assignment, without a here-document.
        if frame.has_bracket and operator in _HERE_DOCUMENT_OPERATORS:
            raise _Unparsed
        is_open_subscript = frame.open_brackets and _SUBSCRIPT_RE.match(word)
        frame.parts, frame.quoted = None, False
        frame.has_bracket, frame.open_brackets = False, 0
        if frame.redirect:
            self._end_redirect(frame, word, quoted=quoted)
        elif frame.state == _AT_CASE_ITEM and word == "esac" and not quoted:
            self._open_command(frame)
            self._add_keyword(frame, word)
        elif frame.state in (_AT_CASE_ITEM, _IN_CASE_PATTERN):
            frame.state = _IN_CASE_PATTERN
        elif not quoted and word in _KEYWORDS and not self._has_content(frame):
            self._add_keyword(frame, word)
        elif (
            # Drop the file descriptor of a redirect, such as the 2 of `2>f`.
            quoted
            or frame.state == _IN_TEST
            or not operator.startswith(("<", ">"))
            or not _DESCRIPTOR_RE.fullmatch(word)
        ):
            # In an assignment such as `a[1 + 2]=3`, bash reads on to the `]`.
            if is_open_subscript and self.commands[frame.command].takes_assignment:
                raise _Unparsed
            self._add_word(frame, word, quoted)

    def _has_content(self, frame: _Frame) -> bool:
        """True when the command in progress has a word or a redirect."""
        if frame.command is None:
            return False
        command = self.commands[frame.command]
        return bool(command.words or command.redirects)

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
        if not quoted and not self._has_content(frame):
            if word in _UNSUPPORTED_COMMANDS:
                raise _Unparsed
            if word == "[[":
                frame.state = _IN_TEST
        elif not quoted and word == "]]":
            frame.state = _IN_COMMAND
        elif not quoted and word == "do" and command.is_loop_head():
            raise _Unparsed
        command.add_word(word, quoted)
        if word == "in" and not quoted and command.is_case_head(3):
            self._end_command(frame)
            frame.cases += 1
            frame.state = _AT_CASE_ITEM

    def _read_word_part(self, frame: _Frame) -> None:
        char = self.text[self.pos]
        if run := _PLAIN_RE.match(self.text, self.pos):
            self.pos = run.end()
            self._add_part(frame, run.group(), quoted=False)
            for bracket in _BRACKET_RE.findall(run.group()):
                if bracket == "]":
                    frame.open_brackets -= frame.open_brackets > 0
                elif frame.open_brackets or not frame.has_bracket:
                    frame.has_bracket = True
                    frame.open_brackets += 1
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
        if quoted or not _DOLLAR_QUOTE_RE.match(self.text, self.pos):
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
        self._refuse_split(opener)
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
            if token[0] == "$" and token[-1] == "'":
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

    # Redirects

    def _start_redirect(self, frame: _Frame, operator: str) -> None:
        if frame.command is None:
            self._open_command(frame)
        frame.redirect = operator
        self.pos += len(operator)
        self._refuse_split(operator)

    def _end_redirect(self, frame: _Frame, word: str, *, quoted: bool) -> None:
        """Add the redirect with the target `word`, "" when it has none. For a
        here-document, `word` is the delimiter and the body comes later."""
        operator, frame.redirect = frame.redirect, ""
        redirects = self.commands[frame.command].redirects
        if operator in _HERE_DOCUMENT_OPERATORS:
            if not word:
                raise _Unparsed
            frame.here_documents.append(
                _HereDocument(frame.command, len(redirects), operator, word, quoted)
            )
            word = ""
        redirects.append(Redirect(operator, word))

    def _read_here_documents(self, frame: _Frame) -> None:
        """Read the bodies that start at `pos`, in the order of their operators."""
        for document in frame.here_documents:
            body = self._read_body(document, is_nested=frame.is_nested)
            redirects = self.commands[document.owner].redirects
            redirects[document.index] = Redirect(document.operator, body)
            if not document.quoted:
                self._enter()
                inner = _Scanner(body, self.commands, self.depth)
                inner._scan_body(_Frame(parent=document.owner))
                self.depth -= 1
        frame.here_documents = []

    def _read_body(self, document: _HereDocument, *, is_nested: bool) -> str:
        """Read up to and including the end line, or to the end of the text."""
        line_re = _LITERAL_LINE_RE if document.quoted else _CONTINUED_LINE_RE
        closer = document.delimiter + ")"
        lines: list[str] = []
        while self.pos < len(self.text):
            found = line_re.match(self.text, self.pos)
            self.pos = found.end()
            line, newline = found.groups()
            if not document.quoted:
                line = line.replace("\\\n", "")
            if document.operator == "<<-":
                line = line.lstrip("\t")
            if line == document.delimiter:
                break
            # Inside a substitution, bash can end the body at `E)` too.
            if is_nested and line.startswith(closer):
                raise _Unparsed
            lines.append(line + newline)
        return "".join(lines)

    def _scan_body(self, frame: _Frame) -> None:
        """Read the substitutions in a here-document body. Quotes are plain text
        there, so a backtick substitution keeps its `\\"`."""
        while found := _BODY_RE.search(self.text, self.pos):
            token = found.group()
            self.pos = found.start()
            if token == "`":
                self._skip_backticks(frame, quoted=False)
            elif token[0] == "\\" or token[-1] == "$":
                self.pos = found.end()
            else:
                self._skip_dollar(frame, quoted=False)

    # Operators: no word is in progress here

    def _next_operator(self) -> str:
        return _OPERATOR_RE.match(self.text, self.pos).group()

    def _refuse_split(self, operator: str) -> None:
        """Raise when continuations at `pos` split an operator after `operator`."""
        split = _CONTINUATIONS_RE.match(self.text, self.pos)
        if split and operator + self.text[split.end() : split.end() + 1] in _LONG_OPERATORS:
            raise _Unparsed

    def _skip_operator(self, frame: _Frame, operator: str) -> None:
        """Move past `operator`, and past the here-documents a newline starts."""
        self.pos += len(operator)
        self._refuse_split(operator)
        if operator == "\n":
            self._read_here_documents(frame)

    def _read_operator(self, frame: _Frame) -> None:
        if frame.redirect:
            self._end_redirect(frame, "", quoted=False)
        if redirect := _REDIRECT_RE.match(self.text, self.pos):
            self._start_redirect(frame, redirect.group())
            return
        operator = self._next_operator()
        if operator == "((" and not self._has_content(frame):
            self._read_arithmetic(frame)
            return
        self._skip_operator(frame, operator)
        if operator == "\n":
            # `in` may stand on a later line than `case X`.
            if frame.command is None or not self.commands[frame.command].is_case_head(2):
                self._separate(frame, operator)
        elif operator == "(" and not self._has_content(frame):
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
        self._skip_operator(frame, operator)
        if operator in _TEST_OPERATORS:
            self._add_word(frame, operator, quoted=False)
        elif operator != "\n":
            raise _Unparsed

    def _read_case_operator(self, frame: _Frame) -> None:
        char = self.text[self.pos]
        self._skip_operator(frame, char)
        if char == "(" and frame.state == _AT_CASE_ITEM:
            frame.state = _IN_CASE_PATTERN
        elif char == ")" and frame.state == _IN_CASE_PATTERN:
            frame.state = _IN_COMMAND
            self._separate(frame, char)
        elif char != "\n" and (char != "|" or frame.state == _AT_CASE_ITEM):
            raise _Unparsed


def _join_lines(text: str) -> str:
    """Drop the line continuations, except on a line that may end in a comment.
    An even run of backslashes escapes itself and continues no line."""
    joined: list[str] = []
    for line in text.split("\n"):
        backslashes = len(line) - len(line.rstrip("\\"))
        is_continued = backslashes % 2 and not _COMMENT_START_RE.search(line)
        joined.append(line[:-1] if is_continued else line + "\n")
    return "".join(joined)


def _coarse_commands(text: str) -> tuple[Command, ...]:
    """A best-effort reading of a text that `_Scanner` refuses. It splits at
    every separator, also inside quotes, and never raises."""
    # The added newline ends the last command.
    text = _join_lines(text).translate(_QUOTING_TO_BLANKS) + "\n"
    commands: list[Command] = []
    draft = _Draft("", None, None)
    needs_target = False  # the last redirect has no target yet
    for token in _COARSE_TOKEN_RE.finditer(text):
        part = token.group()
        if token.lastgroup == "separator":
            operator = draft.operator
            if draft.keywords or draft.words or draft.redirects:
                commands.append(draft.build()._replace(coarse=True))
                operator = ""
            # As in `_Scanner._separate`.
            if part != "\n" or (commands and not operator):
                operator = _COARSE_OPERATORS.get(part, part)
            is_piped = operator == "|" and commands
            draft = _Draft(operator, None, len(commands) - 1 if is_piped else None)
            needs_target = False
        elif token.lastgroup == "redirect":
            draft.redirects.append(Redirect(part, ""))
            needs_target = True
        elif needs_target:
            draft.redirects[-1] = draft.redirects[-1]._replace(target=part)
            needs_target = False
        elif part == "do" and draft.is_loop_head():
            commands.append(draft.build()._replace(coarse=True))
            draft = _Draft(";", None, None)
            draft.keywords.append(part)
        elif part in _KEYWORDS and not draft.words and not draft.redirects:
            draft.keywords.append(part)
            if part == "{":
                draft.operator, draft.previous = "{", None
        # Drop the file descriptor of a redirect. `2&>f` has none: 2 is a word.
        elif text[token.end()] not in "<>" or not _DESCRIPTOR_RE.fullmatch(part):
            draft.add_word(part, quoted=False)
    return tuple(commands)


@functools.lru_cache(maxsize=128)
def scan_commands(command: str) -> tuple[Command, ...]:
    """Read `command` into its simple commands, in the order they start.
    Malformed text, and syntax the scanner does not read, get a best-effort
    reading: every command of it is `coarse`."""
    try:
        return _Scanner(command, []).scan()
    except _Unparsed:
        return _coarse_commands(command)
