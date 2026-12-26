# Design: bound the scan time of a large command

## Architecture fit

All work lands in the check modules under `hooks/`. `hooks/dispatch.py` runs them in one child with a 4 s deadline; it does not change. The command reader of PRDs 00024 to 00026 (`shell_parse.read_commands`, `git_calls`, `invocations`) is linear and `lru_cache`d, so the checks of one dispatcher call share one reading.

## Module placement

Edits: `hooks/gateguard_fact_force.py` (one line, see "Input runners"), `hooks/validate_commit_msg.py`, `hooks/nag_sweep_fix.py`, `hooks/block_working_document_redirects.py`, `hooks/block_invisible_unicode.py`, `CHANGELOG.md`, and the four test modules of these hooks.
New: `hooks/tests/test_scan_time.py`.

## Interfaces & contracts

### Unicode scan (`hooks/block_invisible_unicode.py`)

```python
BLOCKED_RE = re.compile(
    "[" + "".join(f"\\U{start:08x}-\\U{end:08x}" for start, end in BLOCKED_RANGES) + "]"
)
```

`find_violations(text: str, bom_exempt: bool) -> list[Violation]` iterates `BLOCKED_RE.finditer(text)`: `cp = ord(m.group())`, `offset = m.start()`, and skips `bom_exempt and cp == BOM_CODEPOINT and offset == 0`. `BLOCKED_RANGES` stays the only constant to change. `_is_blocked` is deleted. In `TestIsBlocked` the four `_is_blocked(cp)` calls become `BLOCKED_RE.match(chr(cp))` with the same code points and verdicts.

### Commit check (`hooks/validate_commit_msg.py`, `hooks/nag_sweep_fix.py`)

Each module imports `from shell_parse import git_calls, read_commands`, deletes `GIT_COMMIT_RE`, and tests:

```python
any(call.subcommand == "commit" for call in git_calls(read_commands(command).commands))
```

- `validate_commit_msg.main`: this replaces `GIT_COMMIT_RE.search(command)`. `HEREDOC_TRIGGER_RE`, `MSG_FLAG_RE`, `extract_messages` and all messages do not change.
- `nag_sweep_fix.is_fix_commit(cmd, output)`: the same test on `cmd or ""` replaces the search. The output check and the catch-all of `main` do not change.
- No shared helper: the test is one expression in two places.

New test class `TestTextThatOnlyNamesACommit` in `test_validate_commit_msg.py`: allows `echo 'git commit -m "wip"'`, `rg "git commit -m wip" src`, and `cat > t.py <<'EOF'` with `git commit -m "wip"` in the body; denies `bash -c 'git commit -m "wip"'` and `git add a;git commit -m "wip"`. In `test_nag_sweep_fix.py`: the reminder comes after `(git commit -m "fix: a")` and not after `echo "git commit"` with a matching output.

### Redirect guard (`hooks/block_working_document_redirects.py`)

Imports: `from __future__ import annotations` (the stock macOS `python3` is 3.9, where `str | None` raises at import and the dispatcher then blocks every call; the CI job `python-3-9` imports each routed module) and `from shell_parse import Reading, invocations, read_commands`. `WORKING_DIR_RE` (the string), `REDIRECT_MSG`, `TEE_MSG`, `_HOOK_ID` and `run` do not change.

```python
WRITE_OPERATORS = frozenset({">", ">>", ">|", "&>", "&>>", "<>", ">&"})
_WORKING_DIR = re.compile(WORKING_DIR_RE)

def _verdict(reading: Reading) -> str | None:
    """The block message for the command read, or None."""
```

`_verdict` order:

1. `REDIRECT_MSG` when any `redirect` of any command of `reading.commands` has `redirect.operator in WRITE_OPERATORS` and `_WORKING_DIR.search(redirect.target)`.
2. `REDIRECT_MSG` from the text check: any text of `texts` matches `_WORKING_DIR.search` and holds `">"`. `texts` is `reading.coarse_texts`, plus `reading.texts[0]` when `reading.truncated`.
3. `TEE_MSG` when any argument of any `invocations(reading.commands, "tee")` call matches `_WORKING_DIR.search`.
4. `TEE_MSG` from the text check: any text of `texts` matches `_WORKING_DIR.search` and `re.search(r"\btee\b", text)`.
5. `None`.

Both redirect steps come before both `tee` steps, because a redirect is reported before a `tee`. The text check covers what the records cannot show: the coarse reading splits at `$(`, a backtick and parentheses, so a target such as `$(pwd)/docs/dev/tmp/y` loses its path; a truncated reading misses whole commands. It can deny a command that only reads; that is accepted.

`main` keeps the disabled check, the empty-command allow and `ctx`, then calls `_verdict(read_commands(cmd))` and emits `block` with the message or `allow`. Steps 1 and 2 also see the coarse commands, which are part of `reading.commands`.

Deleted: `REDIRECT_RE`, `TEE_RE`, `_SHELLS`, `_SHELL_RUNNERS`, `_ESCAPED_QUOTE_RE`, `_COMMENT_OR_HEREDOC_RE`, `_in_spans`, `_spans_untrusted`, `_is_nested_shell_payload`, and the imports of `basename`, `first_binary`, `quoted_spans`, `split_segments`, `tokenize`.

New test class `TestTextThatOnlyNamesARedirect`: allows `cat > a.sh <<'EOF'` with the body line `echo x > docs/dev/tmp/y`, and `echo a # > docs/dev/tmp/y`; denies `bash <<'EOF'` with that line. A row with `echo $"a" > $(pwd)/docs/dev/tmp/y; tee docs/dev/tmp/z` asserts the redirect message. Rows for the text check: more than 64 distinct `bash -c` payloads followed by one that writes into `docs/dev/tmp/` is denied; `echo $"a" > $(pwd)/docs/dev/tmp/y` is denied.

### Input runners (`hooks/gateguard_fact_force.py`)

`_runs_input` asks only whether any call exists, and makes one `invocations` pass for each name. It becomes one pass, with the same verdict:

```python
if invocations(commands, *SHELL_NAMES, *_INPUT_RUNNERS):
```

The rest of `_runs_input` does not change. Measured cause: with `$(a) ` repeated to 300 KB (60,001 commands) the whole call needs about 2.0 s, 1.4 s of it in gateguard; this change removes about 0.4 s there. When the time test still needs more than 1.5 s for a shape on the build machine, cut more gateguard passes without a change of a verdict (`_MAX_CALLS` counts per `invocations` call, so passes that feed `cuts_off_calls` or that report calls stay per name). The 1.5 s figure only triggers profiling: the test limit goes to 3 s only when a CI cell measures more than 2 s for a linear scan, as the PRD says.

### Time test (`hooks/tests/test_scan_time.py`)

Class `TestLargeCommandsFinish`, method `test_scan_time`, one `subTest` per shape, each command about 300,000 characters:

- `'echo "' + "a" * N + '"'`
- `"echo " + "a" * N`
- `"cat <<'EOF'\n" + "a line of text\n" * n + "EOF"`
- `"eval " * 60 + "a " * n`
- each of `"git "`, `"find "`, `">"`, `"tee "`, `"& "`, `";"`, `"'a' "`, `"$(a) "`, `"# x\n"`, `"while "`, repeated
- `"git commit " + "-m " * n`

It runs `[sys.executable, "hooks/dispatch.py" (absolute)]` with `{"tool_name": "Bash", "tool_input": {"command": ...}}` on stdin. The environment is the caller's without any name that starts with `GATEGUARD_` or `BUVIS_`, plus `GATEGUARD_STATE_DIR` set to a new temporary directory per subtest. Asserts: wall time < 2.0 s, exit code in `(0, 2)`, and stderr holds none of `"did not finish its checks"`, `"dispatch: "`, `"the aegis check"`, `"the aegis dispatcher failed"` (a crashed check or dispatcher also exits 2, and quickly). The subprocess has `timeout=30`, so a stalled call fails the subtest instead of hanging. The listed shapes are the contract.

When a shape needs more than 2 s because of a check not named here, that scan is made linear with no change of a verdict.

### CHANGELOG

Under `[Unreleased]` / `### Fixed`: one line that large commands and writes no longer get blocked for scan time, one line that text which only names a commit or a redirect is no longer blocked.

## Data flow

Payload -> `dispatch.py` -> each Bash check -> `read_commands(command)` (cached) -> `Reading.commands` -> `git_calls` / `redirects` / `invocations` -> verdict. Write payload -> `find_violations` -> `BLOCKED_RE.finditer`.

## Reuse inventory

- `hooks/shell_parse.py:read_commands` - all commands including nested shell, `eval`, `ssh`, `su`, `watch`, `trap`, here-document and pipe-to-shell payloads; `.truncated` marks a hit limit.
- `hooks/shell_parse.py:git_calls` - subcommand after global options.
- `hooks/shell_parse.py:invocations` - calls of `tee` with their args; quoted words and text-command arguments are not calls.
- `hooks/shell_records.py:Redirect` - operator and unquoted target.
- `hooks/block_force_push.py:is_force_push` - the pattern of a guard that reads through `read_commands` and handles `truncated`.

## Alternatives considered

1. Smallest diff: keep the regexes and make each one linear (bounded repetition, a pre-check for the literal). Rejected: the PRD asks for real targets (findings A18), and the quote heuristics stay wrong.
2. Chosen: read both guards from the scanner. It removes about 100 lines of heuristics and fixes the false denials.
3. Also run `unread_here_texts` / `written_texts` in the redirect guard, as the force-push guard does. Rejected: it denies a here-document for `python3`, which the PRD lists as a verdict that becomes an allow.

## Risks & edge cases

- Writes that become an allow, because the records do not show that the text runs: `source /dev/stdin <<EOF`; a payload held in a variable (`cmd='…'; eval "$cmd"`); a pipe into a group or loop (`| { bash; }`, `| while read l; do eval "$l"; done`); a script written and then run; `PROMPT_COMMAND='…' bash -i`. The guard enforces a tool convention, not a security boundary; accepted.
- Real commits that the commit check no longer sees: `git submodule foreach '…'`, `git rebase --exec '…'`, a payload in a variable, a quoted `"git"` behind `exec` or `flock`. Accepted. False denials that go away also cover a tag message that holds the word commit (add one such row to `TestTextThatOnlyNamesACommit`).
- `shell_parse.quoted_spans` loses its last production caller; `strip_quoted` and the tests use the same regex, so it stays.
- A commit inside a payload past a reader limit is not seen by the commit check. It needs more than 64 payloads or 1,000,000 characters of nested text; accepted.
- New, stricter denials: a quoted target with spaces or split quoting (`> docs/dev/"tmp"/x`) is now seen. Both are real writes.
- 2 s can be too tight for a CI machine: then raise the test limit to 3 s and write the measured value beside it.
- Likely next changes: PRD 00028 (message extraction and more bash guard coverage) builds on the same records; PRD 00030 corrects messages. Nothing here boxes them in.

## Test strategy outline

Present tests of the four modules pass without a change, except the four `TestIsBlocked` calls. New rows as named above. One timing test for 10 MB plain text through `find_violations` (< 1 s). `TestLargeCommandsFinish` for the whole call. Gate: `dev/bin/release-checks`; tests also on Python 3.10. Import check of the changed modules with `/usr/bin/python3` (3.9).

## Review log

dispatch 1 (claude): cardinal-sin 0, blocker 3, non-blocker 5, question 2
- blockers 1-3 fixed in Interfaces & contracts (3.9 import, one-pass `_runs_input`, text check of coarse texts)
- non-blockers 4-8 (more new allows, crashed-check asserts, over-denial, `quoted_spans`) and questions 9-10 (truncated rows, shape list is the contract): taken into the doc
dispatch 2 (codex): cardinal-sin 0, blocker 2, non-blocker 4, question 0
- blockers fixed: the time test rejects "the aegis dispatcher failed"; both redirect checks run before both `tee` checks
- non-blocker (open): `echo "$(echo 'git commit -m "wip"')"` and the same shape with a redirect are still denied, because `_payloads` rereads nested `echo` words
- non-blocker (open): `_has_discard_checkout_or_switch` is quadratic for repeated `git checkout` pairs, a shape outside the PRD list
- non-blockers taken into the doc: subprocess timeout; 1.5 s triggers profiling only
dispatch 3 (codex): cardinal-sin 0, blocker 0, non-blocker 1, question 0
- non-blocker (accepted): an unparsed command whose only write is a `tee` but that holds another `>` gets the redirect message; the block itself is right
