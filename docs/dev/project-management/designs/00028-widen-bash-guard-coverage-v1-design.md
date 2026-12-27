# Design: widen the coverage of the Bash guards (PRD 00028)

## Architecture fit

Each guard is one module in `hooks/` with `run(payload)`, routed by `hooks/dispatch.py`. PRDs 00024 and 00025 added the shared reader (`scan_commands`, `read_commands`, `invocations`, `git_calls` in `hooks/shell_parse.py` and `hooks/shell_scan.py`). This work moves the last text-regex guards onto that reader and adds three checks to the Monitor route. No new module, no new dependency, Python 3.10+ (no crash on 3.9).

## Module placement

Edits only, one new test file.

- `hooks/shell_parse.py`: `WRAPPER_VALUE_FLAGS`; later removal of dead readers.
- `hooks/prefer_tools.py`, `hooks/validate_commit_msg.py`, `hooks/block_working_document_redirects.py`, `hooks/block_poll_loops.py`: guard changes.
- `hooks/dispatch.py`, `hooks/gateguard_fact_force.py`: Monitor.
- `rules/tools.md`, `rules/development-workflow.md`, `CHANGELOG.md`, `README.md` (the check table names the tools of each check).
- New `hooks/tests/test_bash_guard_forms.py`; edits to `test_shell_read.py`, `test_shell_parse.py`, `test_dispatch.py`, `test_scan_time.py`.
- Intended test changes: `test_shell_read.py:TestPeelWords.test_word_after_a_wrapper_flag_is_not_skipped_for_its_quote` pins the opposite of the PRD's `sudo -u "a b" cat f` and is reversed (update the `peel_words` docstring too). In `test_scan_time.py:large_commands` the row `git commit with repeated -m` now expects `conventional commit format` (`-m -m` is the message `-m`).

## Interfaces & contracts

### `hooks/shell_parse.py`

```python
WRAPPER_VALUE_FLAGS: dict[str, frozenset[str]]
```

| key | flags (exact words) |
|---|---|
| `sudo` | `-C -D -R -T -U -g -h -p -r -t -u --chdir --chroot --close-from --command-timeout --group --host --other-user --prompt --role --type --user` |
| `doas` | `-C -u` |
| `xargs` | `-E -I -J -L -P -R -S -a -d -n -s --arg-file --delimiter --max-args --max-chars --max-procs --process-slot-var` |
| `env` | `-C -P -a -u --argv0 --chdir --unset` |
| `timeout` | `-k -s --kill-after --signal` |
| `stdbuf` | `-e -i -o --error --input --output` |
| `nice` | `-n --adjustment` |
| `time` | `-f -o --format --output` |

`peel_words(words: Sequence[str]) -> tuple[int, list[str]]` keeps its signature and result meaning. It takes `value_flags = WRAPPER_VALUE_FLAGS.get(name, frozenset())`: a word in `value_flags` skips 2 words, any other word starting with `-` skips 1. A wrapper is matched when `name in WRAPPERS or name in WRAPPER_VALUE_FLAGS or name in BARE_POSITIONAL_WRAPPERS`; only `WRAPPERS` names are appended to the returned wrapper list (as today: `nice` and `timeout` are not reported).

Removal (after all guards moved): delete `quoted_spans`, `split_segments`, `peel_command`, `first_binary`, `OPERAND_WRAPPERS`, and what only they use (`_SUBSHELL_OPENERS`, `_SEPARATOR_ALT`, `_SUBSHELL_ALT`, `_SEGMENT_RE`, `_WALK_RE`, `_TOKEN_RE`, the `_PIPE_STDERR` import). Keep `strip_quoted`, `_QUOTED_RE`, `tokenize`, `split_token_segments`, `SEPARATORS` (used by `block_force_push`, `gateguard_fact_force`). Delete their tests in `test_shell_parse.py` (also the `OPERAND_WRAPPERS` tests), update the module docstring.

### `hooks/prefer_tools.py`

For each `command` of `scan_commands(cmd)`, in order:

- `index, wrappers = peel_words(command.words)`; no command word: skip.
- `first = basename(command.words[index])` (case as written); look up `DENY`.
- `rest = command.words[index + 1:]`.
- Pass when all hold: not (`command.coarse` and the next command's operator is `$(` or a backtick; the coarse reading cuts the operand off `tail $(..)`), `first in ("head", "tail")`, `command.operator == "|"`, `"xargs" not in wrappers`, `not any("<" in r.operator for r in command.redirects)`, `_is_stream_consumer(rest)`.
- `DENY_GREP_PIPE` when `first == "grep" and command.operator == "|"`.
- Messages, `ctx` and `emit` calls stay byte-identical.

`_is_stream_consumer(rest: Sequence[str]) -> bool`: the redirect branch and `_REDIRECT_RE` go away (redirects are not words). `_tokens_after_first` and `_wrapped_by_xargs` are deleted. A substitution stays a word of the outer command (`tail $(echo f)` has the word `$(echo f)`), so it is still denied, with no look at the next command.

Payloads of `bash -c` are not read (`scan_commands`, not `read_commands`). A `head`/`tail` whose operator is `{` or `(` (`a | (head -5)`) is denied: the pass needs operator `|`.

### `hooks/validate_commit_msg.py`

```python
def commit_messages(args: Sequence[str]) -> list[str]
def has_forbidden_trailer(args: Sequence[str]) -> bool
PREFIX_ONLY_RE = re.compile(
    r"(fix|feat|perf|refactor|style|test|docs|build|ops|chore)!?:"
)   # used with fullmatch; an unquoted `feat(x):` makes the text coarse
```

`extract_messages` and `MSG_FLAG_RE` stay only as private helpers of the coarse path (`_coarse_messages`, `_COARSE_MSG_RE`): the coarse reading blanks quotes and splits inside messages, so its words cannot give the message. This departs from the PRD's "replaces" to keep its "no verdict gets weaker". Both new functions share one private walk over `args` that stops at `--`:

- `--x[=v]`: a message when the name starts with `--me` and `"--message".startswith(name)`; a trailer when the name starts with `--tr` and `"--trailer".startswith(name)`; a sign-off when the name starts with `--si` and `"--signoff".startswith(name)`. Message and trailer take `v` after `=`, else consume the next word.
- A short group (`-` then not `-`): read letters left to right. `m`: the message is the rest of the group, else the next word (consumed); stop. One of `C c F t u S`: stop; the rest is its value; for `C c F t` with an empty rest, consume the next word. `s`: sign-off; go on.
- Any other word: skip.

`has_forbidden_trailer` is true for a sign-off, or a trailer value that `BOILERPLATE_RE.search` matches.

`main()`, with `reading = read_commands(command)` and `calls` = the `git_calls` with `subcommand == "commit"`:

1. No call: allow.
2. Any command of `reading.commands` is `coarse` and `HEREDOC_TRIGGER_RE` matches the whole text: `HEREDOC_MSG`. In the same case `BOILERPLATE_RE` on the whole text: `BOILERPLATE_MSG`.
3. Coarse calls (calls whose command is coarse). First `has_forbidden_trailer(call.args)` for each. Then, ONCE for all of them together and never in a loop over calls (linear time), today's rules on the whole text: `msgs = _coarse_messages(command)` joined with `\n`, then the boilerplate, subject and period rules; `HEREDOC_TRIGGER_RE` on the whole text. No record walk and no prefix exception. As today, only the first subject of the joined messages is checked: a departure from the PRD's per-call check, kept because the coarse words cannot tell which message belongs to which call, or a body `-m` from a subject. It is no weaker than today. An unquoted `-m feat(x): y` lands here (the `(` makes the text coarse) and passes, since `_COARSE_MSG_RE` does not take space-separated unquoted values; test it by name. `test_scan_time.py` gets a row with many coarse commits.
3a. For each other call, in order: `msgs = commit_messages(call.args)`. Any message matching `HEREDOC_TRIGGER_RE`: `HEREDOC_MSG`. `has_forbidden_trailer(call.args)` or `BOILERPLATE_RE` on `"\n\n".join(msgs)`: `BOILERPLATE_MSG`. Then the subject rules (first non-blank line; conventional; no trailing period) with today's messages.
4. Prefix exception: when the first message is a word the shell saw unquoted and `PREFIX_ONLY_RE.fullmatch(subject)`, skip the subject rules for that call. Unquoted is read from the command record: `start = len(cmd.words) - len(call.args)`, `cmd = reading.commands[call.command]`; the walk returns, per message, the index in `args` of the word that holds it, and the message is unquoted when `not cmd.quoted[start + i]`. The private walk therefore returns `(messages as (text, word_index), trailers, signoff)`; `commit_messages` returns the texts only.

### `hooks/block_working_document_redirects.py`

```python
_WORKING_DIR = re.compile(WORKING_DIR_RE, re.IGNORECASE)

def _names_working_dir(path: str) -> bool:
    return bool(_WORKING_DIR.search(posixpath.normpath(path.lower())))
```

`_names_working_dir` replaces `_WORKING_DIR.search` for redirect targets and `tee` arguments only. When the path holds `$` or a backtick, it is also true if `_WORKING_DIR.search(path)` is (normpath would resolve `..` through a substitution). The coarse and truncated text filter keeps `_WORKING_DIR.search(text)` (now case-blind).

### `hooks/block_poll_loops.py`

`main()` reads `commands = read_commands(cmd).commands` and imports `invocations`.

- loop: some command has `"while"` or `"until"` in `keywords`; or, in a command that is coarse or whose first word is `time` or `function`, an unquoted word `while` or `until`. The same words count for the `until` exit and the `while` header (header = that word and the words after it).
- sleep: `invocations(commands, "sleep")` not empty.
- process check: a `pgrep` call; a `kill` call with `"-0"` in `args`; a `ps` call with an arg that starts with `-p` or `--pid`.
- size check: a `wc` call with an arg starting `-`; a `stat` or `du` call.
- task path: `TASK_OUTPUT_RE` matches a word or a redirect target of some command.
- exit: a `break` call; `"until"` in some `keywords`; or, for a command with `"while"` in `keywords`, `EXIT_RE.search("while " + " ".join(command.words))`.
- Block when loop and sleep and (process check or ((size check or task path) and exit)).

`LOOP_RE`, `SLEEP_RE`, `SIZE_POLL_RE`, `PROC_POLL_RE` are deleted. `EXIT_RE`, `INFINITE_HEADER`, `TASK_OUTPUT_RE`, `MSG` stay. The module docstring keeps the rule.

### Monitor

- `dispatch.ROUTES["Monitor"] = ["block_working_document_redirects", "block_poll_loops", "block_force_push", "gateguard_fact_force"]`
- `gateguard_fact_force.TOOL_MAP` gets `"monitor": "Bash"`.
- `hooks.json` needs no change (the Monitor matcher already runs `dispatch.py`).
- `test_dispatch.py`: the route assertion names the four checks.

### Tests

`hooks/tests/test_bash_guard_forms.py` with classes `TestReaderPositions`, `TestCommitForms`, `TestRedirectSpellings`, `TestPollLoopCommands`, `TestMonitorRoutes`, one subtest per PRD table row. `TestPeelWords` lives in `test_shell_read.py`. `TestMonitorRoutes` runs `hooks/dispatch.py` as a subprocess, drops every `GATEGUARD_*` variable and sets a new `GATEGUARD_STATE_DIR` with a unique `session_id`.

## Data flow

Payload, then `dispatch.py`, then the routed check. The check reads `tool_input.command` once through `scan_commands` or `read_commands` (both cached per process, so guards in one dispatch share the scan) and applies its rules to the `Command` records.

## Reuse inventory

- `shell_parse.scan_commands`: one record per command with `operator`, `keywords`, `words`, `quoted`, `redirects`, `coarse`. Used by `prefer_tools`.
- `shell_parse.read_commands`: the same plus payloads. Used by poll loops, commit, redirects.
- `shell_parse.invocations`: calls of a name, quoted text excluded. Used for `sleep`, `pgrep`, `kill`, `ps`, `wc`, `stat`, `du`, `break`, `tee`.
- `shell_parse.git_calls` / `GitCall`: commit calls and their args.
- `shell_parse.peel_words`: command word behind wrappers.
- `posixpath.normpath` (stdlib): path normalization.
- argument-walking helper for git commit options: nothing found, greps tried: `extract_messages|MSG_FLAG_RE|trailer|signoff` over `hooks/`.

## Alternatives considered

1. Smallest diff: add patterns to the existing regexes (newline and `(` as separators, `\bps\s+-p`, a trailer regex, `//` replacement). Rejected: each missed spelling is a new pattern, and quoted text stays a false denial, which two PRD rows forbid.
2. Chosen: read the scanner records in each guard. The reader exists and is tested, so the diff stays small and removes four parsers.
3. One shared "guard context" object that scans once and hands records to all checks. Rejected: `lru_cache` already shares the scan; a new interface buys nothing.

## Risks & edge cases

- A clustered sudo or xargs flag whose last letter takes a value (`sudo -nu root cat f`) still hides the reader. Not in the PRD table; unchanged from today.
- Arrays, `f() {...}`, `coproc`, open quotes and quotes inside `${}` make a whole text coarse; quoted text is then read as words. `prefer_tools` can newly deny `rg "x; cat y"`, and the trailer check can deny a quoted `-s`. Named in the changelog.
- A reader inside a here-document of a shell (`bash <<EOF`) after `;` was denied and now passes: payloads are not read (PRD).
- `git commit -F - <<< "$(cat <<EOF ...)"` passes: the heredoc rule reads message arguments (PRD).
- `--m` is not read as `--message`: the PRD starts at `--me`.
- Two PRD "Today" cells are stale (`git -c 'a=b;c' commit -m "Bad"` and `"my dir/docs/dev/tmp/a"` are denied today); those subtests need not fail first.
- A truncated reading (more than 64 payloads or 1 MB) may hide a poll loop. It is a convenience guard, not a data guard.
- `a | { head -5; }` and `a | (head -5)` change from pass to deny.
- A force push or `rm` in a Monitor command is now gated; a mark is shared with Bash for the same command text.
- Scan time: every new walk is linear in words; `TestLargeCommandsFinish` covers it.
- Likely next changes: clustered wrapper flags (a change inside `peel_words` only), reading `bash -c` payloads in `prefer_tools` (swap to `read_commands`), more Monitor checks (one list entry). Nothing here boxes them in.

## Test strategy outline

- One named subtest per PRD table row, plus the extra rows of each task's acceptance line.
- The existing `test_prefer_tools.py`, `test_loop_fixtures.py`, `test_validate_commit_msg.py`, `test_block_poll_loops.py` pass unchanged.
- Python 3.10 and 3.13 on `test_bash_guard_forms.py`; then `dev/bin/release-checks`.

## Review log

- dispatch 1 non-blocker: coarse head/tail lost the substitution operand (fixed in the contract).
- dispatch 1 non-blocker: new coarse false denials (recorded in Risks).
- dispatch 1 non-blocker: poll loop behind `time` or `function` (fixed in the contract).
- dispatch 1 non-blocker: an existing test to reverse was not named (fixed).
- dispatch 1 non-blocker: normpath resolved `..` through a substitution (fixed).
- dispatch 1 non-blocker: two stale PRD cells; heredoc payload and `-F -` changes (recorded in Risks).
- dispatch 1 question: `--m` (recorded in Risks).
dispatch 1 (claude): cardinal-sin 0, blocker 3, non-blocker 7, question 1
- dispatch 2 non-blocker: the raw-text fallback denies `$root/docs/dev/tmp/../guide.md` (accepted: deny side, rare).
- dispatch 2 non-blocker: the value of another long option (`--file -s`) can read as a sign-off (accepted: deny side).
- dispatch 2 non-blocker: `time echo while` can read as a loop (accepted: needs sleep and a process check too).
- dispatch 2 question: the scoped unquoted prefix (answered in step 3 of the commit contract).
- dispatch 2: the codex sandbox could not read the repo, so its findings are from the design text only.
dispatch 2 (codex): cardinal-sin 0, blocker 2, non-blocker 3, question 1
- dispatch 3 non-blocker: the wording on unquoted values overstated the old regex limit (fixed).
dispatch 3 (codex): cardinal-sin 0, blocker 0, non-blocker 1, question 0
- changed 2026-12-27 in the triage of batch 202612262039, by an agent. Record: `reviews/202612262039-triage.md`. Reviewed 2026-12-27 with no high finding: `reviews/00028-widen-bash-guard-coverage-v1-review-3.md`. These rules replace the text above:
  - prefer-tools (`2787f63`): a command inside a double-quoted substitution is not judged. The command record has a new field, `in_quotes`.
  - commit check, step 3 (`4091e1b`): in an unreadable command, a forbidden trailer is found by one search in the whole text. A sign-off is found only among the arguments of the coarse calls.
  - loop (`790a7f3`): the first word `function` is not a case of its own, because such a text is always coarse.
