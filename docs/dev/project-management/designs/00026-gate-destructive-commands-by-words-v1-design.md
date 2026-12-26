# Design: gate destructive commands by their words

## Architecture fit

All work lands in `hooks/gateguard_fact_force.py`, the PreToolUse fact gate run by `hooks/dispatch.py`. It stops reading Bash text with its own regex and shlex code and reads it with `hooks/shell_parse.py` (`read_commands`, `invocations`, `git_calls`), as `hooks/block_force_push.py` does. Gateguard stays a speed bump, not a sandbox. Stdlib only, Python 3.10+.

## Module placement

Edits: `hooks/gateguard_fact_force.py`, `skills/gateguard/SKILL.md`, `CHANGELOG.md`, `hooks/tests/test_gateguard_fact_force.py` (one test turns around), `hooks/tests/test_gateguard_fact_force_eval.py` (one test turns around).
New: `hooks/tests/test_gateguard_commands.py`, `hooks/tests/test_gateguard_paths.py`.
No new source module. The hook gets shorter (about 220 lines out, about 110 in).

## Interfaces & contracts

Imports added to `hooks/gateguard_fact_force.py`:

```python
import posixpath
from collections.abc import Iterator, Sequence
from block_force_push import is_forced_push
from shell_parse import (
    SHELL_NAMES, TEXT_COMMANDS, Command, GitCall, Reading, cuts_off_calls, git_calls,
    here_texts, invocations, peel_words, read_commands, strip_quoted,
)
```

`import shlex` and `tokenize` go; the string `shlex` appears nowhere in the file.

Deleted: `DESTRUCTIVE_BASH`, `_SHELL_C_NAMES`, `_OPERAND_FLAGS`, `_find_shell_c_payload`, `_MAX_NESTED_PAYLOADS`, `_nested_payloads`, `_is_flat_destructive`, `_SHELL_PUNCTUATION_CHARS`, `_split_newlines_quote_aware`, `_punctuation_aware_tokens`, `_is_git_discard`.

Constants:

```python
SQL_CLIENTS = ("psql", "mysql", "mariadb", "sqlite3", "duckdb", "sqlcmd", "clickhouse-client")
_FILE_PROGRAMS = ("rm", "find", "truncate", "dd", "gdd")  # `gdd` takes the `dd` rule
_SQL_RE = re.compile(r"\b(drop\s+table|delete\s+from|truncate)\b", re.IGNORECASE)
```

Functions:

```python
def _has_flag(args: Sequence[str], letters: str, long: str, shortest: int, value_letter: str = "") -> bool
```
True when an argument before `--` is a short group (starts with exactly one `-`) holding one of `letters` before the first `value_letter`, or starts with `--`, has at least `shortest` characters and is a prefix of `long`.

```python
def is_destructive_call(name: str, args: Sequence[str]) -> bool
```
`name` is the lower-case basename from `Invocation.name`.
- `rm`: `_has_flag(args, "rR", "--recursive", 3)` and `_has_flag(args, "f", "--force", 3)`.
- `find`: `"-delete" in args`.
- `truncate`: True.
- `dd`: any argument starts with `if=`.
- other: False.

```python
def is_destructive_git(call: GitCall) -> bool
```
- `clean`: `_has_flag(args, "f", "--force", 3, "e")` and not `_has_flag(args, "n", "--dry-run", 4, "e")`, both on the args with the separate value of `-e` and `--exclude` removed (the word after `--exclude`, or after a short group whose **first** `e` is its last character; in `-ecache` the value is attached, so `git clean -ecache -fd` gates and is a test row).
- `reset`: any argument before `--` with length >= 3 that starts with `--` and is a prefix of `--hard`.
- `checkout`, `switch`: `_has_discard_checkout_or_switch(call)`, same rules as today on `call.args` (`_DISCARD_ARGS`, a short group with `f`, and for checkout a long option outside `_CHECKOUT_SAFE_LONG`). It looks at all arguments, `--` included, as today. The signature stays `_has_discard_checkout_or_switch(tokens: list[str]) -> bool`; pass `["git", call.subcommand, *call.args]`.
- `restore`: True, except index only: `staged` and not `worktree`, where `staged = _has_flag(args, "S", "--staged", 4, "s")` and `worktree = _has_flag(args, "W", "--worktree", 3, "s")`.
- `stash`: `args[:1]` is `("drop",)` or `("clear",)`.
- `push`: `is_forced_push(call)`.
- other: False.

```python
def is_destructive_sql(commands: Sequence[Command]) -> bool
```
True when any of:
1. A command whose words from `peel_words` onward start with `drop table` or `delete from` (compare `" ".join(words[index:index + 2]).lower()`).
2. A command with `coarse` set whose `" ".join(words)` matches `_SQL_RE`.
3. When `invocations(commands, name)` finds a call for any `name` of `SQL_CLIENTS`, `_SQL_RE` matches one of:
   - the joined arguments of such a call, where an argument that starts with `-c` or `-e` also counts without those two characters (`psql -c'DROP TABLE u'`);
   - a text of `here_texts(command)` of **any** command of the reading (a redirect on a subshell or brace group is on the record of `)` or `}`, and a client inside an ssh string has no pipe link);
   - the joined arguments of **any** command whose command word basename is `echo` or `printf`, when the reading holds a pipe (a command with `previous` set, or a command with `operator == "("` preceded by a pipe, tested as `"|" in command_text` for any text of the reading).

So the signature is `is_destructive_sql(commands: Sequence[Command], texts: Sequence[str] = ()) -> bool`, and the pipe test is: any command has `previous` set, or any of `texts` holds `|`. `commands` includes the re-read commands of `_quoted_runs`, so a quoted client (`docker exec -i db "psql" <<EOF`) counts, and the here-documents come from the original records, which keep their redirects.

```python
def _quoted_runs(commands: Sequence[Command]) -> list[Command] | None
```
None means that one command holds more than 64 such words; the caller gates. The names matched are `("rm", "find", "dd", "git", *SHELL_NAMES, *SQL_CLIENTS)`. `truncate` is left out, so that `git commit -m "truncate"` stays data.
A quoted or escaped program name behind a runner that is not peeled (`docker exec c \rm -rf x`, `sudo -u bob "git" checkout .`) is not a call for `invocations`. As `block_force_push._read_from_quoted_git` does: for each command whose command word is not in `TEXT_COMMANDS`, for each word `i` with `quoted[i]`, not the command word, whose lower-case basename is one of those names, return `command._replace(words=words[i:], quoted=(False, *(True,) * rest), redirects=())`.

```python
def _extra_texts(reading: Reading, reread: Sequence[Command]) -> Iterator[str]
```
Texts that `read_commands` does not extract, to be judged as commands:
- for a command of `reread` whose `words[0]` basename is in `SHELL_NAMES` and that has a short group holding `c`: each later word after that group that does not start with `-`;
- when the reading runs some shell (`invocations` finds a name of `(*SHELL_NAMES, "su", "at")`, or a command word is `eval`, `source` or `.`, or a command holds a word `sudo` or `doas` and also `--shell`, `--login` or a short group with `s` or `i`, as in `sudo -iu bob <<EOF`): each text of `here_texts` of every command. This covers `{ bash; } <<EOF`, `su - bob <<EOF`, `cat <<EOF | su bob`, `at now <<EOF` and `while read l; do eval "$l"; done <<EOF`.

```python
def _is_destructive_reading(reading: Reading, reread: Sequence[Command]) -> bool
def _is_destructive(command: str) -> bool   # signature unchanged
```
`_is_destructive` is a worklist of texts, starting with `command`, each distinct text judged once; more than 64 extra texts means True. For each text: `reading = read_commands(text)`, `reread = _quoted_runs(reading.commands)` (over the cap -> True), then `_is_destructive_reading`, then queue `_extra_texts`.

`_is_destructive_reading`, with `commands = [*reading.commands, *reread]`, in this order:
1. `reading.truncated` -> True.
2. the operator pattern: `extra.search(strip_quoted(t))` for any `t` in `reading.texts` -> True.
3. `is_destructive_call(c.name, c.args)` for any `c` of `invocations(commands, name)`, **one call for each** `name` of `_FILE_PROGRAMS` (the 64-call cap counts per call of `invocations`).
4. `is_destructive_git(call)` for any of `git_calls(commands)`.
5. `is_destructive_sql(commands, reading.texts)`.
6. `cuts_off_calls(reading.commands, name)` for any `name` of `(*_FILE_PROGRAMS, "git", *SQL_CLIENTS)` -> True.

`_eval_bash` is unchanged: it still reads `_extra_destructive_pattern()` first.

Paths:

```python
def _normalize_path(file_path: str) -> str
```
`""` stays `""`. Else `\` -> `/`, `posixpath.normpath`, then leading slashes collapsed to one.

```python
def temp_roots() -> tuple[str, ...]
```
`("/tmp/", "/private/tmp/", "/var/folders/", "/private/var/folders/")`, plus `_normalize_path($TMPDIR) + "/"` only when that value starts with `/`, is not `/`, is not the normalized home directory, and is neither the project directory nor a parent of it (`CLAUDE_PROJECT_DIR`, else `os.getcwd()`, normalized).

- `_WORKING_DOC_DIR_SEGMENTS` loses `"/tmp/"` and `"/var/folders/"`.
- `is_working_doc_path`: normalize with `_normalize_path` first; after the filename, extension and segment checks also return True when the normalized path starts with any of `temp_roots()`.
- `is_exempt_path`, `is_claude_settings_path`: normalize with `_normalize_path` first (the latter then lower-cases).
- State keys and deny messages keep the path as given.

Changelog, under `[Unreleased]`:
- Changed: names `git clean -fd`, `git restore`, `git stash drop`, `git stash clear` and a repository folder `tmp`; says a Bash command costs one fact request for each distinct command text.
- Fixed: the text that is no longer gated, and the flag spellings and `..` paths that passed.

`skills/gateguard/SKILL.md`: the trigger paragraph names each gated command; the exemption list names each temporary directory.

## Data flow

Bash: `_eval_bash` -> `_is_destructive` -> `read_commands` (commands, payload texts, truncated) -> file, git and SQL rules -> fact request keyed on the hash of the whole command text.
Edit: `file_path` -> `_normalize_path` inside each exemption predicate -> exempt or gated; the raw path stays the state key.

## Reuse inventory

- `hooks/shell_parse.py:read_commands` - payloads of `bash -c`, `eval`, `ssh`, here-documents, pipes into shells, substitutions, with limits (`truncated`).
- `hooks/shell_parse.py:invocations` - calls behind any runner; quoted words and `TEXT_COMMANDS` arguments are not calls; a coarse command reads all words.
- `hooks/shell_parse.py:git_calls` - subcommand past global options.
- `hooks/shell_parse.py:here_texts`, `peel_words`, `cuts_off_calls`, `strip_quoted`.
- `hooks/block_force_push.py:is_forced_push` - the push rule.
- `hooks/gateguard_fact_force.py:_has_discard_checkout_or_switch`, `_CHECKOUT_SAFE_LONG`, `_DISCARD_ARGS` - kept.
- `posixpath.normpath` - path resolution by text.

## Alternatives considered

1. Smallest diff: add more spellings to `DESTRUCTIVE_BASH`. Keeps the quote and comment errors, which are a third of the table. Rejected.
2. Chosen: word rules over `read_commands`. More new code than a regex, and it buys correct comments, quotes, nesting and flag order, and deletes about 200 lines of a second parser.
3. A rules table (program -> predicate data). Four file programs and six git subcommands do not justify it.

## Risks & edge cases

- Accepted losses: a word or redirect target that only contains `truncate` (`cat truncate.log`, the task name `rake db:truncate`); command text in an assignment or a parameter default (`${CMD:-...}`, which does run); upper-case flags or git subcommands; a quoted `"truncate"` argument stays data. The changelog names the `truncate` one.
- `git clean -f -n` and `--dry-run` become an allow, as the PRD `clean` rule says.
- `git commit -m "$(printf 'rm -rf x')"` is gated, because `read_commands` reads every substituted `echo` or `printf` as runnable text. `docker exec c \truncate` passes.
- A command that runs a shell and also writes a here-document with destructive text is gated, and so is an `echo` of SQL in a piped command that also runs an SQL client. Both ask more, never less.
- A SQL client behind an unknown variable (`$PSQL <<EOF`) is no longer gated. It is inside the PRD verdict list (a here-document that no shell and no SQL client reads).
- `git rm -rf x` is gated, because `rm` is found as a word. Gated today too.
- `git restore` of one file now asks; the changelog says so.
- A coarse text gates more: every word can be a call. That is the safe side.
- Next changes: PRD 00027 bounds scan time (the extra invocations passes are linear); PRD 00028 adds more programs, which is one more name in `_FILE_PROGRAMS` or one more git branch.

## Test strategy outline

Phase 0 tests call `is_destructive_call`, `is_destructive_git` and `is_destructive_sql` directly, on the records of `read_commands(row).commands` (through `invocations` and `git_calls`), because `_is_destructive` still holds the old regex then. Phase 0 leaves `_has_discard_checkout_or_switch` as it is (a list of tokens): `is_destructive_git` calls it with `["git", call.subcommand, *call.args]`, and this stays the final signature, so it does not change to take a `GitCall`. A coarse record has `quoted` False for every word (`shell_scan._coarse_commands`), so the open-quote row gates. Phase 1 adds the same rows, and the others, against `_is_destructive`. Rows for `sudo -iu bob <<EOF`, `sudo -u bob -s <<EOF`, `docker exec -i db "psql" <<EOF`, `psql -c'DROP TABLE u'`, `echo "drop table u" | (psql)` and `git clean -f -e '-name'` (all gate) are added.

`test_gateguard_commands.py`: classes `TestFlagSpellings`, `TestGitDestroysUncommittedWork`, `TestSqlRunsInAClient`, `TestQuotesAndComments`, `TestCommandsBehindARunner`, `TestTextIsNotACommand`, one subTest per row, in process against `_is_destructive`, plus subprocess checks of the happy path (deny, then retry passes). `test_gateguard_paths.py`: `TestTempPathIsAPlace`, `TestTmpdirValue`. Both remove each `GATEGUARD_*` variable and set `GATEGUARD_STATE_DIR` to a new directory. Turned around: `test_relative_tmp_dir_exempt` -> `test_tmp_dir_of_a_repository_is_gated`, `test_eval_multi_arg_search_pattern_denies` -> `test_eval_multi_arg_search_pattern_allows`. Gate: `dev/bin/release-checks`.

## Review log

- non-blocker: `truncate` substrings, assignment text and upper-case flags are lost (recorded under Risks).
- question: the separate value of `git clean -e` is not skipped (passes today too).
dispatch 1 (claude): cardinal-sin 0, blocker 2, non-blocker 5, question 2
dispatch 2 (codex): cardinal-sin 0, blocker 4, non-blocker 5, question 1
- non-blocker (dispatch 3): under `find -exec git clean -f {} \;` a later `-print` reads as `-n` and the call passes: cut git arguments at a `;` or `+` word when implementing, or add a test row. An absolute `/usr/bin/sudo` must be compared by basename in `_extra_texts`.
- the dispatch 3 blocker (attached `-e` value) is fixed above; no reviewer read that fix.
dispatch 3 (codex): cardinal-sin 0, blocker 1, non-blocker 4, question 1
