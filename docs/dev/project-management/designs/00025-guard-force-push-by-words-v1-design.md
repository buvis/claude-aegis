# Design: read a force push from the words of the command (PRD 00025)

## Architecture fit

`hooks/shell_parse.py` is the shared parsing layer of the PreToolUse checks. It gains the reading layer (command word, calls, nested payloads, git subcommand) on top of `scan_commands` from `hooks/shell_scan.py`. `hooks/block_force_push.py` is the first check that uses it; it still runs through `hooks/dispatch.py` with the same `run(payload)` and block message. Stdlib only, tested floor 3.10, must import on 3.9.

Three prerequisites from PRD 00024 come first, because a check now depends on the scanner: (A) split `shell_scan.py` (798 of 800 lines); (B) `then`/`do` right after `((...))` or `]]` hides the body; (C) the coarse reading loses a command behind an escaped `<` or `>`.

## Module placement

Order of work: A, B, C, then PRD phases 0, 1, 2.

New:
- `hooks/shell_records.py` (A): a pure move out of `shell_scan.py`.
- `hooks/tests/test_shell_read.py`: `TestPeelWords`, `TestInvocations`, `TestReadCommands`, `TestGitCalls`.

Edits:
- `hooks/shell_scan.py` (A, B, C): imports the moved names; two local fixes.
- `hooks/tests/test_hooks_json.py` (A): add `"shell_records.py"` to `EXCLUDED_SCRIPTS`.
- `hooks/tests/test_shell_scan_bash.py`, `hooks/tests/test_shell_scan_coarse.py` (B, C): new rows.
- `hooks/shell_parse.py`: the reading layer (stays near 420 lines).
- `hooks/block_force_push.py`: `is_forced_push`, new `is_force_push`.
- `hooks/tests/test_block_force_push.py`: `TestGluedAndNestedPushes`, `TestHarmlessCommandsNearAPush`, `TestShortenedFlags`; present classes unchanged.
- `rules/development-workflow.md`, `CHANGELOG.md`.

## Interfaces & contracts

### A. `hooks/shell_records.py`

Move, unchanged, from `shell_scan.py`: `SEPARATORS`, `_PIPE_STDERR`, `_KEYWORDS`, `_TIME_WORDS`, `_REDIRECT_RE`, `_DESCRIPTOR_RE`, `_ASSIGNMENT_RE`, `class Redirect`, `class Command`, `class _Draft`. The file starts with `from __future__ import annotations`. `shell_scan.py` imports from it every one of these names that it uses, plus `SEPARATORS`, `_PIPE_STDERR`, `Redirect`, `Command`, so `shell_parse.py`'s present imports keep working. No behavior change; all present tests pass unchanged.

### B. `then` / `do` after a compound head

New method `_Draft.is_compound_head(self) -> bool` in `shell_records.py`: true when `len(self.words) > self.time_words`, the word `self.words[self.time_words]` is unquoted, and either (that word starts with `"(("` and it is the last word) or (that word is `"[["` and `self.words[-1] == "]]"` and `not self.quoted[-1]`). `_AFTER_COMPOUND = frozenset({"then", "do", "else", "elif", "fi", "done"})`.

- `_Scanner._add_word`: next to the present loop-head rule, on an unquoted word of `_AFTER_COMPOUND` when `command.is_compound_head()`: `self._separate(frame, ";")`, `self._open_command(frame)`, `self._add_keyword(frame, word)`, `return`. The text stays in the exact reading (`coarse` false), also when the test holds `&&`, `||`, parentheses or a quoted `;` or `>`.
- `_coarse_commands`: the coarse reading may have split inside `[[ ... ]]`, so there the rule is only: the word is in `_AFTER_COMPOUND`, `draft.words` is not empty and `draft.words[-1] == "]]"`. It ends the command and starts one with operator `";"` and keyword `part`. (`((` already splits at its parentheses.)

Wanted: for `if (( 1 )) then abc y; fi`, `if [[ -n 1 ]] then abc y; fi`, `if [[ -n 1 && -n 2 ]] then abc y; fi`, `if [[ -n "a;b" ]] then abc y; fi`, the `elif` and `else` forms and `while`/`until` with `do`, one command has `words == ("abc", "y")`.

### C. Escaped `<` and `>` in the coarse reading

In `shell_scan.py`: `_ESCAPED_ANGLE_RE = re.compile(r"\\[\\<>]")`. `_coarse_commands` replaces each match with two spaces, after `_join_lines` and before `.translate(_QUOTING_TO_BLANKS)`. An escaped backslash is consumed as a pair, so `\\>` keeps its real redirect. Wanted: the texts `c\>&a; "` and `x \>|c; "` (the open quote forces the coarse reading) give a command whose first word is `a`, and `c`.

### Reading layer, `hooks/shell_parse.py`

```python
def peel_words(words: Sequence[str]) -> tuple[int, list[str]]: ...

TEXT_COMMANDS = frozenset({"echo", "printf", "rg", "grep"})
SHELL_NAMES = frozenset({"bash", "sh", "zsh", "dash", "ksh", "ash", "mksh", "fish", "csh", "tcsh"})

class Invocation(NamedTuple):
    name: str
    args: tuple[str, ...]
    command: int

def invocations(commands: Sequence[Command], *names: str) -> tuple[Invocation, ...]: ...

class Reading(NamedTuple):
    commands: tuple[Command, ...]
    texts: tuple[str, ...]
    truncated: bool
    coarse_texts: tuple[str, ...]

@functools.lru_cache(maxsize=128)
def read_commands(text: str) -> Reading: ...

class GitCall(NamedTuple):
    subcommand: str
    args: tuple[str, ...]
    command: int

def git_calls(commands: Sequence[Command]) -> tuple[GitCall, ...]: ...
```

- `peel_words`: returns `(index, wrappers)`, `index == len(words)` when there is no command word. Same rules and tables as `peel_command` (`_ENV_ASSIGN_RE`, `WRAPPERS`, `OPERAND_WRAPPERS`, `BARE_POSITIONAL_WRAPPERS`), except: a wrapper is matched by `basename(word)` (and that basename goes into `wrappers`, only for `WRAPPERS` names), and there is no skip of a quoted word after a wrapper flag.
- `invocations`: word `i` of command `n` is a call when `basename(word).lower()` is in `names` and (`i` is the `peel_words` index or `not command.quoted[i]`). When the lower-case basename of the command word is in `TEXT_COMMANDS` and `not command.coarse`, only the command word can be a call. `name` is that lower-case basename, `args = words[i+1:]`, `command = n`. At most `_MAX_CALLS = 64` per command.
- `read_commands`: worklist in first-seen order. Each text goes through `scan_commands`; `parent` and `previous` get the offset of that text's first command (`None` stays `None`). `texts[0]` is `text`; each accepted distinct payload follows. `coarse_texts` holds, in order, each text that was scanned and gave a `coarse` command. `_MAX_PAYLOADS = 64` distinct payloads (the text itself not counted), `_MAX_PAYLOAD_CHARS = 1_000_000` together. A payload's length (`sum(map(len, parts)) + len(parts) - 1`) is checked against the remaining characters before the join, also for a payload that turns out to be a repeat; an accepted repeat adds nothing to the totals. At the first payload past either limit, reading stops at once and `truncated` is true; commands already read stay. Empty payloads are dropped.
- Payload sources, from the commands of one text:
  - each call of `SHELL_NAMES`: the `-c` argument (rules copied from `_find_shell_c_payload` in `gateguard_fact_force.py`: a `-c` or single-dash group ending in `c`, optional `--` after it, `-O +O --rcfile --init-file` take an operand, the first other non-flag word ends the scan); the `target` of each `<<`, `<<-`, `<<<` redirect of that command; and when `previous` is set, by the command word of the left command: `echo`/`printf` → its arguments joined with spaces, `cat` → the targets of its `<<`, `<<-`, `<<<` redirects.
  - each call of `eval`: its arguments joined with spaces.
  - each call of `ssh`: the `target` of each `<<`, `<<-`, `<<<` redirect of that command (the remote shell runs it; an addition to the PRD list), and the words after the host joined with spaces. The host is the first argument that does not start with `-`; `-B -b -c -D -E -e -F -I -i -J -L -l -m -O -o -P -p -Q -R -S -W -w` each consume the next word.
  - only when it is the command word: `watch` → arguments joined; `trap` → first argument that is not `--`; `su` → the argument of `-c` or `--command` (also `--command=X`).
- `git_calls`: for each `invocations(commands, "git")`, skip global options: `-C -c --git-dir --work-tree --namespace --config-env --attr-source` consume two words, any other word starting with `-` one, and a word starting with `$` one (an expansion before the subcommand, `git $OPTS`). The next word is `subcommand`, the rest `args`. No next word: no `GitCall`.
- `peel_command`, `first_binary`, `split_segments`, `tokenize` stay unchanged.

### Guard, `hooks/block_force_push.py`

```python
def is_forced_push(call: GitCall) -> bool: ...
def is_force_push(command: str) -> bool: ...
def _is_forced_by_tokens(text: str) -> bool: ...
```

`is_force_push`: with `reading = read_commands(command)`, true when `is_forced_push` holds for one of `git_calls(reading.commands)`; else `any(map(_is_forced_by_tokens, reading.coarse_texts))`. The check is per text: a coarse payload never turns the token check on for an exactly read text, and a payload that truncation left unscanned is never read. The coarse reading can separate a push from its flags, so the present token check stays as a second opinion there, and no push that is denied today passes through that path.

`_is_forced_by_tokens` is today's `is_force_push` body: `tokenize(text, comments=True)` (`None` gives False), `split_token_segments`, a segment with an `is_git_token` word and `"push"`; the words after `push` go to `is_forced_push(GitCall("push", tuple(args), 0))`.

`is_forced_push` is true when `call.subcommand == "push"` and one argument is: `--force`; a name before `=` that starts with `--force-w` and is a prefix of `--force-with-lease`; a prefix of `--mirror` of at least three characters; a single-dash group holding `f`; or a `+` refspec of length above 1. Remove `FORCE_FLAGS`, `is_force_flag` and `is_plus_refspec`. Keep `is_git_token` and the `split_token_segments, tokenize` import. Keep `BLOCK_MSG`, `main`, `run`, and the `"push" not in command` shortcut. `truncated` alone does not block.

## Data flow

`command` → `main` (shortcut on `push`) → `read_commands` → (`scan_commands` per text → payload sources → worklist) → `git_calls` → `is_forced_push` (each coarse text: also `_is_forced_by_tokens`) → exit 2 with `BLOCK_MSG`, else 0.

## Reuse inventory

- `scan_commands`, `Command` (`hooks/shell_scan.py`): the only lexer the reading layer uses.
- `WRAPPERS`, `OPERAND_WRAPPERS`, `BARE_POSITIONAL_WRAPPERS`, `_ENV_ASSIGN_RE` (`hooks/shell_parse.py`): reused by `peel_words`.
- `_find_shell_c_payload`, `_OPERAND_FLAGS` (`hooks/gateguard_fact_force.py:128-155`): rules copied, not imported (a check must not import another check, and PRD 00026 removes the gateguard copy). `_nested_payloads` (`:165-196`) reads shlex tokens: not reusable.
- `capture_main`, `read_input`, `allow`, `block` (`hooks/_common.py`): unchanged.
- Invocation or git-subcommand reader: nothing found, greps tried: `rg "shell_parse|shell_scan|_find_shell_c_payload|is_force_push" hooks rules dev`.

## Alternatives considered

1. Smallest diff: keep `shlex`, pre-split with `split_segments`. Rejected: it sees no payloads, subshells or here-documents and reads an open quote as nothing; PRDs 00026-00028 need the same reading.
2. **Chosen:** reading layer in `shell_parse.py`, as the PRD places it. The extra size buys one contract for three later PRDs.
3. For A: move the coarse reader to its own module too. Rejected for now: it needs the same records module first, and moving the records alone leaves about 110 free lines.
4. For B: raise `_Unparsed`, as for `for NAME do`. Rejected: the coarse reading splits inside `[[ a && b ]]` and loses words; the split inside `_Scanner` keeps the exact reading.
5. For coarse texts: make the coarse reader track quotes. Rejected: it reads text nothing can parse; running today's token check beside it is smaller and cannot lose a present denial.

## Risks & edge cases

- A limit stops reading at once, so a push in a payload not yet read is missed past 64 payloads or 1,000,000 characters. The PRD says so; `Reading.truncated` lets gateguard gate it (PRD 00026).
- Coarse words carry no quotes, so a quoted mention of a forced push in a coarse text can be denied (safe direction).
- `echo ]] then` and similar stay unaffected (`is_compound_head` needs `[[` as first word).
- C turns a redirect into plain words for a literal `\>` inside single quotes. Words only increase, so no call is lost.
- Still open from 00024, not needed here: a command shown only as an argument word (`time function`, `coproc`) is still found by `invocations` when unquoted; the low finding on a split name after a quoted `#` stays deferred.
- `| {` and `| (` lose `previous`, so `echo x | (bash)` gives no pipe payload.
- Likely next changes: PRD 00026 uses `git_calls`, `invocations`, `Reading.texts`; PRD 00028 adds wrapper flags with a separate value to `peel_words` (a table, no signature change). Boxed in: `Invocation` gives no word position; a later need adds a field at the end.

## Test strategy outline

- A: full present suite, unchanged.
- Coarse second opinion: a named test for a push whose `${...}` default holds a substitution. `ssh` here-document: a named test. A harmless plain push then `rm -f` in an exact text, beside an unrelated coarse `bash -c` payload, is allowed. A forced push in an accepted payload left unscanned by truncation does not reach the token check.
- B: bash table rows with the `&&` and quoted-operator tests (the call must appear in the scanner result on every bash; execution gated to bash 5 or later), coarse rows for `]] then` and `]] do`, and `echo ]] then` stays parsed.
- C: coarse rows for `\>&`, `\>|`, and `\\>f` keeping its redirect.
- PRD acceptance lines verbatim for `TestPeelWords`, `TestInvocations`, `TestReadCommands`, `TestGitCalls` and the three guard classes (one named test per table row, plus the open-quote `echo "x; git push -f`).
- Gates: `python3 -m unittest discover -s hooks/tests`, the module test on 3.10 and 3.13, `dev/bin/release-checks`.

## Review log

- non-blocker: the `-c` rules miss a shell call with `-o pipefail` before `-c`, and a flag group where `c` is not last (the PRD prescribes the rules; today passes too).
- non-blocker: `printf`/`echo -e` pipe payloads keep a literal backslash-n as text (today passes too).
- non-blocker: a quoted `git` behind a wrapper flag value or an unknown program is denied today and passes under the PRD's call rule.
- non-blocker: the `"push" not in command` shortcut reads raw text (as today).
- non-blocker: about 1 MB of payload can take seconds against the 5 s hook timeout; PRD 00027 bounds scan time.
- question: repeated payload against the length limit - settled: length check first.
- question: `else`/`elif`/`fi`/`done` after `]]` - settled: covered by `_AFTER_COMPOUND`.

dispatch 1 (claude): cardinal-sin 0, blocker 3, non-blocker 7, question 2

- non-blocker: the 64-call cap per command (PRD) has no overflow signal in `Reading.truncated`.
- non-blocker: up to 64 `args` slices of one long command coexist in memory (PRD shape; linear).
- non-blocker: shell redirects and pipe payloads are read also when the shell takes its program from `-c` (safe direction; PRD list).
- question: a payload limit leaves accepted, unscanned payloads in `Reading.texts` - settled: `texts` keeps them, `commands` holds only what was scanned (PRD: reading stops).

dispatch 2 (codex): cardinal-sin 0, blocker 1, non-blocker 3, question 1

- dispatch 3 blocker (the guard rescanned payloads left unscanned by truncation): fixed after the dispatch with `Reading.coarse_texts`, the reviewer's suggested fix. The dispatch ceiling is reached, so no reviewer verified this edit.

dispatch 3 (codex): cardinal-sin 0, blocker 1, non-blocker 0, question 0
