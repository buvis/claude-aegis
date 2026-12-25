---
catchup: force
default_model: opus
model_tier_rationale: a hand-written shell grammar scanner whose record shape four later PRDs consume
---

# Add one linear shell scanner

Source: `docs/dev/project-management/intake/processed/00023-qa-round-2026-12-14/discovery.md` (P2)
Scope: repo

## Overview

### Problem Statement

Six checks read a shell command, each with its own regular expressions or with `shlex`. Each one models another part of the shell. So a guard misses usual spellings, a guard denies harmless text, and large commands take too long.

`shlex` is quadratic on one large argument: 75, 150 and 300 KB take 0.05, 0.22 and 0.71 s (measured 2026-12-24). A one-pass regular expression takes less than 0.001 s for each. `split_segments` has a second quadratic step: for each `&` it copies the whole text before it (QA findings B9 and B20).

This PRD adds one scanner that reads a command once. It changes no verdict. PRDs 00025 to 00028 move the checks to it.

### Target Users

The people who maintain the checks of aegis: one place to correct when the shell is read wrongly.

### Success Metrics

- 300 KB of each shape in `TestScanIsLinear` is scanned in less than 1 s.
- Each row of the bash table and of the `shlex` list gives equal words.
- No verdict of a present test changes.

## Functional Decomposition

### Capability: Scan a command

#### Feature: Return the simple commands
- **Description**: One function returns each simple command of a text, with its words, its redirects and its relation to the others.
- **Inputs**: `scan_commands(command: str)`.
- **Outputs**: `tuple[Command, ...]` in the order in which the commands start. `Command` is a `NamedTuple`:
  - `operator: str` - what stands before the command: `""` for the first one, or one of `;` `&` `|` `&&` `||` `;;` `(` `)` `{` `$(` `` ` `` `<(` `>(` or a newline. `|&` is reported as `|`.
  - `keywords: tuple[str, ...]` - the shell keywords in front of the command word.
  - `words: tuple[str, ...]` - assignments, command word and arguments, with quotes removed.
  - `quoted: tuple[bool, ...]` - for each word, true when a part of it is quoted.
  - `redirects: tuple[Redirect, ...]` - `Redirect` is a `NamedTuple` of `operator: str` and `target: str`.
  - `parent: int | None` - the index of the command that holds this one as a substitution.
  - `previous: int | None` - the index of the command on the left, when the operator is `|`.
  - `coarse: bool` - true for each command of a text that was not parsed.
- **Behavior**: a command with no words, no keywords and no redirects is not returned, and no index points to it. An LRU cache of the standard library with 128 entries shares the result between the checks of one call.

#### Feature: Read words and quotes
- **Description**: Words come out as the shell passes them to the program.
- **Inputs**: the text.
- **Outputs**: `words` and `quoted`.
- **Behavior**:
  - `'...'` is literal. In `"..."` a backslash escapes only `$`, `` ` ``, `"`, `\` and a newline. Outside quotes it makes the next character literal. A backslash before a newline removes both.
  - `$'...'` decodes `\n \t \r \\ \' \" \a \b \e \f \v`, `\xHH`, `\uHHHH`, `\UHHHHHHHH` and up to three octal digits. Another escape stays as written.
  - Parts that touch form one word. `$name`, `${...}` and `$((...))` stay in the word as written, and so does the text of a substitution.
  - `#` begins a comment only at the start of a word, up to the end of the line.

#### Feature: Read separators, groups, keywords and substitutions
- **Description**: The command word is found behind each construct that can stand before it.
- **Inputs**: the text.
- **Outputs**: the operator, the keywords, the parent and the previous command.
- **Behavior**:
  - Unquoted `;`, `&`, `|`, `&&`, `||`, `|&`, `;;` and a newline end a command. An `&` that belongs to a redirect (`2>&1`, `&>`) does not.
  - `(` where a command can start opens a subshell. The keywords are `if then elif else fi do done while until esac ! { }`; they count only unquoted, in front of the command word. `for`, `select` and `case` with their words are one command. After `case WORD in` and after `;;`, the text up to `)` is a pattern and gives no command.
  - Between `[[` and `]]`, the characters `<`, `>`, `&&` and `||` are words. `((...))` where a command can start is one word, as written.
  - `$(...)` and backticks give nested commands, also in double quotes. `<(...)` and `>(...)` do too. Inside `$((...))` and `((...))`, `<<` is not a here-document. Inside backticks, a backslash before `` ` ``, `\` or `$` is removed first.

#### Feature: Read redirects and here-documents
- **Description**: Redirect targets are separate from the arguments.
- **Inputs**: the text.
- **Outputs**: `redirects`.
- **Behavior**:
  - The operators are `> >> >| &> &>> <> < >& <& << <<- <<<`. A number that touches the operator on the left is dropped. The target is the next word, without quotes.
  - For `<<` and `<<-` the target is the body; `<<-` removes leading tabs. The body is data. Only when no part of the delimiter is quoted, its substitutions give nested commands, with the owner of the redirect as `parent`. Several here-documents of one line get their bodies in order. A body without its end line goes to the end of the text, as in bash.

### Capability: Not parsed

#### Feature: Refuse unknown syntax and give a coarse reading
- **Description**: The scanner never guesses. A text that it does not know still gives commands, so that each guard has one code path.
- **Inputs**: a text with one of these: an open quote or substitution at its end; a `)` that closes nothing; more than 64 nested substitutions; a `(` that touches a word or follows the words of a command (arrays, functions, extended patterns), also between `[[` and `]]`; `${...}` that holds a quote or a substitution; `$"`, `;&`, `;;&`; the keywords coproc and function.
- **Outputs**: commands of the whole text, each with `coarse` true.
- **Behavior**: in linear time and with no exception: replace each quote character and backslash with a space; split at `&&`, `||`, `;`, `|`, `&`, `(`, `)`, `` ` ``, `$(` and newline; take the word after a redirect operator as its target; split the rest at whitespace; move the keywords in front to their field. Comments and here-document bodies are not removed. `quoted` is false, `parent` is `None`, `previous` is set after `|`. No check uses the result in this PRD.

### Capability: Linear splitting and the Python floor

#### Feature: Look at the end of the text before an ampersand without a copy
- **Description**: `split_segments` becomes linear (B20).
- **Inputs**: a command with many `&`.
- **Outputs**: the same segments as today.
- **Behavior**: replace `command[: m.start()].endswith((">", "<"))` with `command.endswith((">", "<"), 0, m.start())`.

#### Feature: Test Python 3.9
- **Description**: The stock Python of macOS is 3.9, and no CI job runs it.
- **Inputs**: the workflow `test`.
- **Outputs**: a job `python-3-9` on `ubuntu-latest`.
- **Behavior**: the job imports `dispatch`, `nag_sweep_fix` and each module that `ROUTES` names, and runs `python -m unittest discover -s hooks/tests -p "test_dispatch.py"`. Both pass today (checked 2026-12-24 with Python 3.9). It is not a cell of the matrix, because other test files do not load on 3.9.

## Structural Decomposition

### Repository Structure

```
CHANGELOG.md                      # entry for B20 only
.github/
└── workflows/
    └── test.yml                  # Maps to: Test Python 3.9
hooks/
├── shell_parse.py                # Maps to: Scan a command, Not parsed, Linear splitting
└── tests/
    ├── test_shell_scan.py        # new tests of the scanner
    └── test_shell_parse.py       # one timing test for split_segments
```

### Module: shell scanner
- **Maps to capability**: Scan a command, Not parsed, Linear splitting
- **Location**: `hooks/shell_parse.py`
- **Responsibility**: turn a command text into simple commands, in one pass.
- New symbols: `Command`, `Redirect`, `scan_commands`, `test_shell_scan`, `TestScanWords`, `TestScanSeparators`, `TestScanRedirects`, `TestScanSubstitutions`, `TestNotParsed`, `TestScanAgreesWithBash`, `TestScanAgreesWithShlex`, `TestScanIsLinear`
- **Exports**: `scan_commands(command)`, `Command`, `Redirect`
- **Notes**: the scanner jumps to the next special character with compiled patterns and never copies the rest of the text. The file stays below 800 lines and keeps `from __future__ import annotations`.

## Dependency Graph

### Foundation Layer (Phase 0)
No dependencies - built first.

- **words and separators**

### Core Layer (Phase 1)
- **substitutions, redirects, coarse reading**: Depends on [words and separators]

### Integration Layer (Phase 2)
- **bash table, time, CI job**: Depends on [substitutions, redirects, coarse reading]

## Implementation Phases

### Phase 0: Foundation
**Goal**: commands without substitutions and redirects are read.

**Tasks**:
- [ ] Add `Redirect`, `Command` and `scan_commands` with words, quotes, comments, separators, groups and keywords in `hooks/shell_parse.py` (no deps) - Acceptance: `TestScanWords` and `TestScanSeparators` cover `a;b`, `a&&b||c`, `a|&b`, two lines, `(a; b)`, `{ a; }`, `if a; then b; fi`, `while ! a; do b; done`, `git push origin feature#1 -f`, `a # don't` before a second line, `\;`, a line continuation, `$'a\nb'`, `a "" b`, `case $x in a|b) c;; *) d;; esac`, `[[ a < b && c ]]`, `(( i < 3 ))`.

**Exit Criteria**: `python3 -m unittest discover -s hooks/tests -p "test_shell_scan.py"` passes.

### Phase 1: Core
**Goal**: nested commands, redirects and unknown syntax are read.

**Tasks**:
- [ ] Add substitutions (depends on: Phase 0) - Acceptance: `TestScanSubstitutions` covers `$( )`, backticks, both in double and in single quotes, `<( )`, `>( )`, `$((1<<2))` and two levels of nesting, and checks `parent`.
- [ ] Add redirects and here-documents (depends on: the task above) - Acceptance: `TestScanRedirects` covers each operator, `2>&1`, `>out`, `> "a b"`, a quoted and an unquoted delimiter with `$(rm x)` in the body, `<<-` with tabs, two here-documents on one line, one inside `$( )`, a body with an apostrophe, a missing end line.
- [ ] Add the coarse reading (depends on: the tasks above) - Acceptance: `TestNotParsed` covers each input of the feature. `echo "a; rm -rf x` gives a command with the words `rm -rf x`; `echo "x > out` gives the target `out`; each command has `coarse` true. 64 nested `$(` are parsed, 65 are not.

**Exit Criteria**: the module test passes on Python 3.10 and 3.13.

### Phase 2: Integration
**Goal**: the scanner agrees with real programs, and it is linear.

**Tasks**:
- [ ] Add `TestScanAgreesWithBash` (depends on: Phase 1) - Acceptance: at least 30 texts with operators, comments, here-documents, keywords, `case`, `$'...'`, substitutions and process substitution. Bash runs each text with functions `a`, `b`, `c` (true) and `n` (false) that only write their name and arguments to a file in a temporary directory. The calls that bash made equal the scanner's commands with these names, as a multiset. The class is skipped without `bash`; a row with `|&` or `&>>` is skipped on bash 3.
- [ ] Add `TestScanAgreesWithShlex` (depends on: Phase 1) - Acceptance: for each command in the present test files that has no operator, comment, redirect, substitution or here-document (at least 40, copied as a literal list), `scan_commands(c)[0].words` equals `tuple(shlex.split(c))`.
- [ ] Add `TestScanIsLinear` (depends on: Phase 1) - Acceptance: 300 KB of each shape takes less than 1 s: one quoted argument, one word, one here-document body, and each of these repeated: `git `, `find `, `eval `, `& `, `;`, `>`, `'a' `, `$(a) `, `# x` lines, `\\`, `${a} `; and one open quote before 300 KB of `a `.
- [ ] Make `split_segments` linear with a timing test in `hooks/tests/test_shell_parse.py`, and add one Fixed line to `CHANGELOG.md` under `[Unreleased]` (no deps) - Acceptance: 1 MB of `& ` is split in less than 1 s.
- [ ] Add the job `python-3-9` to `.github/workflows/test.yml` (depends on: the tasks above) - Acceptance: the two commands of the job pass locally with `uv run --no-project --python 3.9`.

**Exit Criteria**: `dev/bin/release-checks` passes, and no check module is changed.

## Test Strategy

### Critical Scenarios
- **Happy path**: `cd a && FOO=1 git push "$b" > out.txt` → Expected: two commands; the second has the words `FOO=1`, `git`, `push`, `$b`, the last one quoted, and one redirect.
- **Edge case**: a quoted here-document whose body holds `rm -rf x` and an apostrophe → Expected: the body is a redirect target, and no command `rm` is returned.
- **Error case**: `x=(a b); rm y` → Expected: coarse commands, one with the words `rm y`, no exception.

## Risks

- **The scanner reads a text differently from the shell**: no check uses it yet, and two tests compare it with bash and with `shlex`.
- **Usual syntax ends in the coarse reading** (arrays, functions): the coarse reading only finds more commands, so a guard gets stricter there, never weaker.
- **A timing test fails on a slow CI machine**: the limit is far above the measured one-pass time.
