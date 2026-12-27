"""The records `shell_scan` builds, and the shell syntax they share with it.
Stdlib only, same-directory import."""

# Keeps the `X | None` annotations out of the runtime, as in `shell_parse.py`.
from __future__ import annotations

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
# Right after `((...))` or `[[ ... ]]`, these need no separator before them.
_AFTER_COMPOUND = frozenset({"then", "do", "else", "elif", "fi", "done"})
# After a leading `time`, bash still expects a command behind these words.
_TIME_WORDS = _KEYWORDS | {"time", "-p", "--"}

_REDIRECT_RE = re.compile(r"&>>|<<-|<<<|&>|>>|>\||<>|>&|<&|<<|[<>]")
_DESCRIPTOR_RE = re.compile(r"[0-9]+")
_ASSIGNMENT_RE = re.compile(r"[A-Za-z_]\w*(?:\[[\s\S]*\])?\+?=")


class Redirect(NamedTuple):
    """One redirect of a command, its target with the quotes removed. The
    target of a here-document is its body."""

    operator: str
    target: str


class Command(NamedTuple):
    """One simple command. `operator` introduced it, `quoted[i]` tells whether
    any part of `words[i]` was quoted, `previous` is the index of the command
    that pipes into it, `parent` the index of the command that holds its
    substitution. `coarse` marks a best-effort reading. `in_quotes` tells
    whether that substitution, or one around it, stands in double quotes; a
    coarse reading does not know it."""

    operator: str
    keywords: tuple[str, ...]
    words: tuple[str, ...]
    quoted: tuple[bool, ...]
    redirects: tuple[Redirect, ...]
    parent: int | None
    previous: int | None
    coarse: bool
    in_quotes: bool = False


class _Draft:
    """A `Command` under construction."""

    def __init__(
        self,
        operator: str,
        parent: int | None,
        previous: int | None,
        in_quotes: bool = False,
    ):
        self.operator = operator
        self.parent = parent
        self.previous = previous
        self.in_quotes = in_quotes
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

    def is_compound_head(self) -> bool:
        """True for a whole `((...))` or `[[ ... ]]`, also after `time`. An
        unquoted word of `_AFTER_COMPOUND` ends it, without a separator."""
        size = len(self.words) - self.time_words
        if size < 1 or self.quoted[self.time_words] or self.redirects:
            return False
        first = self.words[self.time_words]
        if first == "[[":
            return self.words[-1] == "]]" and not self.quoted[-1]
        return size == 1 and first.startswith("((")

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
            in_quotes=self.in_quotes,
        )
