# Assumption ledger

Assumptions recorded by `/autopilot:work` dispatches, newest plan last.

## PRD 00008 (batch 202612141530)

### Task 1 - blocked-set constants and find_violations

Tess (test author):

- `find_violations` returns a plain `list` that compares equal to a list of `Violation` tuples.
- `_line_number("a\nb", 1)` is 1, because the newline at offset 1 has no newline before it.
- Offset 0 is line 1, including for empty text.
- A second U+FEFF at offset 1 is reported even with `bom_exempt=True`.
- Offsets are code point indexes (Python string indexes), not UTF-8 bytes.
- U+0000 to U+FFFF and U+10000 and above are all scanned by code point, with no surrogate handling.

Ivan (qwen):

- pytest is unavailable in the active python; ran via `python3 -m unittest` instead, same test file.
- `find_violations` does not truncate at `MAX_REPORTED_VIOLATIONS`; truncation belongs in `main()`.
- BOM exemption applies only to the Write tool's leading `content` BOM; Edit/MultiEdit strings are not exempt.
- Hook `main()` is untested by the task-1 spec; it followed the sibling hook's structure. (Out of task-1 scope; task 2 owns `main()` and replaces it against the design contract.)

### Task 2 - main dispatch and per-violation report

Tess (test author):

- `U+E0000` is unassigned, so `unicodedata.name` gives no name; `<unnamed>` is tested with it.
- The asserted names come from `unicodedata`: `ZERO WIDTH SPACE`, `WORD JOINER`, `HANGUL FILLER`, `MONGOLIAN VOWEL SEPARATOR`, `TAG LATIN CAPITAL LETTER A`.
- `_format_report` takes violation offsets that are valid for the `text` it is given.
- The stderr from `block()` ends with a single `\n` (`print`), so the test `rstrip("\n")`s before the exact-equality check.
- In the Write-with-`new_string` and Edit-with-`content` tests, the stray field is ignored, since the contract names one field per tool.

Ivan (qwen): none.

### Task 3 - fail-open guards and report cap

Tess (test author):

- Non-string fields holding ZWSP inside a list or dict (for example `content: [ZWSP]`) must exit 0, as the brief states for non-string payloads.
- The edits-as-dict case includes a ZWSP and expects exit 0, following the brief's "every case must exit 0" rule.
- The violation line format `  U+XXXX NAME at line N` and the `_format_report(text, violations)` signature come from the existing tests in the file, not from reading the implementation.
- Violation lines are identified by the prefix `  U+`.

No implementor was dispatched: the guards and the cap were already present from task 2's verbatim contract copy, and the new tests were green on first run.

### Task 4 - register the hook in hooks.json

Ivan (qwen): none recorded.

### Task 5 - document the hook in README and CHANGELOG

Ivan (Claude Sonnet):

- The brief's "after `block_suppression_markers.py` and before `gateguard_fact_force.py`" left room for several row positions. The README inventory row went after `protect_config.py`, because reading `hooks/hooks.json` to check the exact registration order was outside the allowlist.
- A closing sentence saying the hook does not honor the debug flags was added to the new paragraph. The brief did not ask for it.
- The CHANGELOG entry was placed first in `### Added` (the brief did not specify a position).

### Planning

- The PRD sequences the CHANGELOG entry as its own Phase 2 task, so the feature commits (tasks 1-4) land before any changelog line. Followed the PRD sequence; the changelog lands in task 5 with the README. The hook is not registered until task 4, so nothing is user-visible before then.
- The hook does not adopt the `BUVIS_HOOK_DRY_RUN` / `BUVIS_DISABLED_HOOKS` flag harness that five other hooks carry. Neither the PRD nor the design doc asks for it.

## PRD 00010-guard-gateguard-transcript-parse-v1

### Task 1 — A1 regression test (Ivan)

- Used `python3 -m unittest discover` in place of `pytest`, because `pytest` is not
  installed in the session python (`No module named pytest`).
  **Orchestrator resolution:** confirmed independently. The repo's CI
  (`.github/workflows/test.yml`) installs pytest and runs
  `python -m pytest hooks/tests/ -q --cov=hooks`. Locally the equivalent is
  `uv run --no-project --with pytest python -m pytest hooks/tests/ -q`, which was
  run and reproduced the red: **498 passed, 1 failed** (the new test, with the
  expected `AttributeError: 'list' object has no attribute 'get'`). That uv form is
  the suite command for this plan's step-7 verification.
- Used session id `"m1"` for the Edit payload. Arbitrary but isolated — the base
  class gives each test its own `GATEGUARD_STATE_DIR`, so the id only has to be
  distinct from other tests in the file.
- Passed `r.stderr` as the assertion message on the returncode check so the hook's
  traceback is visible when the test fails. Deliberate and kept.

### Task 2 — isinstance guard (Tess, then qwen)

- **Tess corrected a defect in the design doc, and she was right.** The design doc
  prescribes `json.dumps('foo "Read" <target> bar')` as the JSON-string fixture,
  claiming its serialized bytes contain the pre-filter's literal needle `"Read"`.
  They do not: `json.dumps` escapes the inner quotes, so the bytes after `Read`
  are `\"`. Verified empirically — the design-doc form does NOT contain the
  needle, so that test would have passed for the wrong reason (skipped at the
  pre-filter, never reaching the JSON parse the guard protects). Tess used
  `json.dumps('/x/y.py "Read')` instead, whose closing string quote supplies the
  second `"`; that form does contain the needle, confirmed. **Note for the review
  phase:** the design doc's own `## Review log` records dispatch 1 as having
  *fixed* this exact point, so a reviewer "fixed" it into the wrong form and
  dispatch 2 confirmed it. The design doc on disk is still wrong here; the tests
  are right.
- Tess added a near-miss negative the brief had not listed
  (`test_read_of_other_file_after_malformed_line_still_denies`: malformed line,
  then a genuine Read of a *different* file, expect deny). Kept — it is what stops
  a "skipped line counted as a found Read" shortcut from passing.
- Session ids `mt2`, `mt3`, `mt4`, distinct from task 1's `m1`. Arbitrary;
  each test gets its own isolated state dir anyway.
- qwen reported `ASSUMPTIONS: none`. Its diff is byte-identical to the design
  doc's prescribed contract.

### Task 3 — main() fail-open guard (Tess x2, qwen, then Claude Sonnet)

- Tess stubbed `read_input` with `lambda: {}` rather than feeding real stdin, and
  loads a fresh module object per test so patches cannot leak. Kept.
- Tess added a `None`-from-`evaluate` test the brief had not listed, to pin that
  the allow path is unchanged. Kept.
- **The plan's own test strategy under-specified this task, and it nearly
  shipped a half-done guard.** The PRD names three call sites whose exceptions
  must fail open (`prune_stale_state_files()`, `read_input()`, `evaluate()`), but
  the design doc's `## Test strategy outline` only ever makes `evaluate` raise.
  Tess, writing from that spec, tested only `evaluate`. qwen then implemented a
  guard around the `evaluate(data)` call alone — and passed 6/6. Caught by reading
  the diff against the PRD contract, not by the green gate. Closed by a Tess
  strengthen dispatch (three tests: `OSError` from prune, `RuntimeError` from
  `read_input`, and `SystemExit` from prune still propagating), committed red at
  `5055108`, then fixed at `0897c15`.
  **Note for the review phase:** the design doc's test strategy is still
  incomplete on disk. The committed tests now exceed it.
- qwen's one-shot attempt for this task was spent on the partial implementation,
  so the contract fix was dispatched to Claude Sonnet per the one-shot-per-task
  budget. qwen and Sonnet both reported `ASSUMPTIONS: none`.

### Review cycle 1 rework (tasks 5-7, micro lane)

- Task 5: guarded `transcript_has_read_of` against a truthy non-dict `message` or
  `input` value (both now checked with `isinstance(..., dict)` before `.get`),
  closing the gap where only the top-level entry was guarded.
- Task 6: folded `TestMainFailOpen`'s `_run_main`/`_run_main_patched` and
  `_raiser`/`_raising` helpers into one `_run_main(self, evaluate=None, **patches)`
  plus one `_raising` factory.
- Task 7: this entry — the PRD 00008 ledger history, previously overwritten
  wholesale, is restored above under its own heading; this PRD's section is
  appended under a new heading rather than replacing the file.

## PRD 00011 (extract shared shell parser, batch 202612141530)

### 1: TDD hooks/shell_parse.py: the canonical shell-parsing module

Test author (Tess), initial draft:

- `split_segments` segment whitespace is unspecified ("raw_segment"), so segment text is asserted after `.strip()`; separators are asserted exactly.
- Whether a `$(`/backtick segment keeps its closing `)` or backtick is unspecified, so those assertions `.rstrip(")")` / ``.rstrip("`")`` the text instead of pinning either form.
- `split_token_segments` output for an empty token list and for consecutive separators (whether empty inner lists appear) is unspecified, so those two tests assert only on the non-empty segments.
- `comments=` is assumed to carry shlex's meaning (comment text dropped when True, kept as tokens when False); only keyword-only-ness was pinned by the contract.
- `first_binary("timeout 5")` and `first_binary("sudo")` are assumed to return `""` (wrapper peeled, no command word left), per the "no command word left after peeling" rule.
- Multiple leading env-var assignments (`LC_ALL=C LANG=C awk prog`) are assumed all peeled, from the plural wording in the docstring.
- `self.subTest` used instead of `pytest.mark.parametrize` per the dispatch, overriding the strunk python-testing hook guidance shown at write time.

Test author (Tess), adversarial strengthen pass:

- `tokenize` has no isinstance guard, so a non-string argument escapes as `AttributeError` (shlex calling `.read`) or `TypeError`; the test accepts either.
- `split_token_segments` may or may not emit empty segments for trailing/consecutive separators, so those two tests filter empties; the three-command tests assert exact lists, where no empties can arise.
- `timeout -k`-style separate-token flags are out of contract, so only the inline `--signal=9` form is pinned.
- The quoted command word case (`'"/bin/cat" file'` -> `cat"`) was deliberately NOT pinned: nothing in the requirements says whether `first_binary` unquotes its command word, and inventing that would be a made-up contract. Flagged for the module spec instead.

Implementor (Ivan), initial pass:

- The closing backtick of a pair is not a separator, and an unpaired backtick still is - the test pins the paired case only; the fail-closed reading was chosen for the unpaired one (an unpaired backtick still splits, so `` echo `rm -rf / `` cannot hide `rm`).
- Reformatting two vetted design lines to black's wrapping is acceptable (behavior identical).

Implementor (Ivan), review-fix pass:

- Removing the now-redundant pre-loop assignment peel counts as "remove what your change orphaned" rather than a contract change; behavior is identical either way.
- The three new test names and their placement (inside the existing `TestFirstBinary` and `TestSplitTokenSegments` classes) were free choices; the dispatch named only the assertions.
- `first_binary`'s own docstring was left as-is: it already says assignments are peeled and never claimed they must precede wrappers.

### 2: Write the three A6 regression tests in test_prefer_tools.py (fail-first)

Implementor (Ivan): none.

Orchestrator:

- The task's `Verify:` line names `python -m pytest`, but pytest is not installed in this environment. The equivalent `python3 -m unittest discover -s hooks/tests -p 'test_prefer_tools.py'` was run instead. Same for task 3.

### 3: Migrate prefer_tools.py onto split_segments + first_binary

Implementor (Ivan):

- A `&` right after a segment ending in `>` or `<` is a redirect fd-dup, not a background separator. (Accepted, and moved from his local workaround into `shell_parse.split_segments` itself.)

Orchestrator:

- `_peel()` keeps peeling wrappers locally, but now imports `WRAPPERS`, `OPERAND_WRAPPERS` and `BARE_POSITIONAL_WRAPPERS` from `shell_parse` and peels all three kinds, because `nice` moved out of `WRAPPERS` in the shared module and a `WRAPPERS`-only peel would wrongly deny `ls | nice tail -5`.
- The subshell-opener strip inside `_peel()` was deleted as dead code: `split_segments` splits AT `$(` and at the opening backtick, so a segment it yields never starts with one.
- `shell_parse.py` belongs in `test_hooks_json.EXCLUDED_SCRIPTS`: it is an imported library, not a registered hook.
- `&>` stays read as the `&` separator plus `> file` (pinned by an existing task-1 test); only the reverse order (`2>&1`) was changed.
- Pat's LOW on `_peel` duplicating `first_binary`'s peel was accepted and deferred to task 7, the sweep task, rather than fixed in task 3.

### 4: A7 fix: quoted-span filtering in block_working_document_redirects.py

Test author (Tess), initial draft:

- Assumed the `bash -c` block message carries the same `"shell redirect"` fragment as the plain `>` block message; verified by running the test.
- Assumed class placement by behavior (allow case in `TestAllows`, block case in `TestBlocks`); the dispatch named no class.
- Rule 3 (operator outside the quotes, target path quoted, still blocks) was deliberately NOT given a new test: `test_blocks_double_quoted_redirect_target` and `test_blocks_single_quoted_redirect_target` already pin it, and the dispatch asked for exactly two tests.

Test author (Tess), adversarial strengthen pass:

- `docs/dev/project-management-notes.md` (sibling file name, no directory slash) treated as in-contract to ALLOW, because the shipped match requires the trailing directory slash.
- `/tmp` and `build/` redirect targets treated as out of this hook's scope (it fences only the two working-document trees), so they must allow here even though a separate write-scope fence may govern them.

Implementor (Ivan):

- `from os.path import basename` was needed but not named in the contract's ADD list; shell_parse.py's import style was matched rather than pathlib, because these are shell tokens and not filesystem paths.
- `_SHELLS` placed as a module-level `frozenset`; the contract named the set without saying where to put it.
- The two checks were folded into one `(pattern, message)` loop rather than duplicating the span test; the contract described per-check behavior, not the code shape.
- "No carve-out under strict" expressed as an EMPTY `spans` list rather than a separate `search()` branch; equivalent because `any()` over an empty list is False.

Orchestrator:

- **Deliberate deviation from the design doc's contract.** The contract specified a dash-flag scan in `_is_shell_c_or_eval`, which only turned strict on `bash -c`. Pat found, and a probe confirmed, that this carved out and ALLOWED `echo "..." | bash`, `bash <<< "..."` and `sh -s <<< "..."`, all of which the pre-migration `search()` blocked. The flag scan was removed and the predicate (renamed `_is_nested_shell_payload`) now turns strict on any `eval` token or any token basenaming to a known shell. It can only over-block relative to both the pre-fix and the pre-migration behavior. Taken without asking because the contract as written reopened a hole in a security hook, which the PRD's own goal forbids.
- A non-shell interpreter payload (`python3 -c "...os.system(...)..."`) stays carved out by design; that is the gateguard hook's territory.
- The five LOW findings were applied by the orchestrator directly rather than by another Ivan dispatch, since Pat had specified each fix exactly.

### Task 7 - Sweep for leftover duplicated parsing and add the CHANGELOG entries

Orchestrator:

- **Waiver, one hit.** Sweep 1 matches `hooks/validate_commit_msg.py:47`, verbatim:
  `    r"(?:=\s*(\"[^\"]*\"|'[^']*'|[^\s]+)"`. That regex extracts the value of a
  git `-m` flag from a commit-message argument; it parses no shell command, has no
  separator, wrapper or subshell handling, and `shell_parse` exposes nothing it
  could call. It is therefore not a shadow copy of the shared parser, and the
  acceptance criterion's "no hits outside shell_parse.py" is waived for this one
  line rather than met by migrating or by narrowing the sweep pattern (narrowing
  would weaken the sweep for future tasks). Raised by Pat as a LOW on task 7.
- `prefer_tools.py`'s `TOKEN_RE` plus local `_peel()` was judged a genuine shadow copy of `first_binary`'s peel (also task 3's deferred Pat LOW) and fixed at the root: `peel_command()` extracted into `shell_parse.py`, `first_binary` reduced to a wrapper over it.
- The sweep was run and adjudicated by the orchestrator rather than dispatched to an implementor: the whole task is a read-only sweep plus one CHANGELOG edit and one deferred-LOW fix, all specified exactly.
- `peel_command`'s docstring was trimmed to bring the function to the 50-line style limit; no logic was changed to satisfy the gate.
- The CHANGELOG bullets describe the deny/allow effects as a hook user sees them; the parser extraction itself got no entry, per the task's own exemption.

### Review cycle 1 rework (tasks 8-10)

- Task 8: `_is_nested_shell_payload` now also treats a quoted span holding `$(`
  or a backtick as a nested payload outright, and tokenizes per
  `split_segments` segment instead of the whole command, so a shell name glued
  to an unspaced pipe (`echo x|bash`) is still detected.
- Task 9: named `timeout`'s own value-flag gap (`timeout -k 5 10 grep` ->
  `"10"`) alongside the already-deferred `sudo -u root rm` item in
  `docs/dev/project-management/autopilot/deferred/202612141530-deferred.json`
  — same class, same deferred record, no code change.
- Task 10: this entry — `assumptions.md` was overwritten wholesale again,
  dropping the PRD 00008 and PRD 00010 sections the same way the PRD 00010
  cycle-1 rework restored once already. Restored both sections verbatim from
  `git show 1601e27` and appended PRD 00011 under its own heading, rather than
  replacing the file.

## PRD 00012-exempt-docs-from-suppression-scan-v1

### 1: Hoist WORKING_DOC_EXTENSIONS into _common.py and import-alias it in gateguard

- Tess: `gateguard_fact_force` is importable with no import-time side effects (no stdin read, no exit).
- Tess: the gateguard module-level name is exactly `_WORKING_DOC_EXTENSIONS` (given in the task).
- Tess: tuple value checked by exact equality (order and contents), per the task text.
- Ivan: the alias `_WORKING_DOC_EXTENSIONS = WORKING_DOC_EXTENSIONS` (rather than importing under the private name) was chosen to keep the existing name and uses untouched.

### 2: Add the working-doc regression test and the exemption matrix tests

- Ivan: Edit rows build the payload with `edit()` and then add `file_path` to `tool_input`, because `edit()` has no path parameter.
- Ivan: the `NOTES.TXT` Write uses a nonexistent temp path named `aegis_nonexistent_NOTES.TXT`, deleted first if present, like the existing Write test.
- Ivan: the `noqa` marker is the fixture for all new rows.

### 3-5: gate addition, README row, CHANGELOG entry

No assumptions recorded by Ivan for tasks 3, 4 or 5 (all three reported `ASSUMPTIONS: none`).

### Review cycle 1 rework (tasks 6-7, micro lane)

- Task 6: orchestrator fix, no implementor dispatch. Collapsed gateguard's
  separate alias line (`_WORKING_DOC_EXTENSIONS = WORKING_DOC_EXTENSIONS`) into
  the import itself (`from _common import WORKING_DOC_EXTENSIONS as
  _WORKING_DOC_EXTENSIONS`), per the design contract Alice and Bob both flagged
  as deviated-from. Identity still holds; no behavior change.
- Task 7: this entry — `assumptions.md` was overwritten wholesale again,
  dropping the PRD 00008, 00010 and 00011 sections the same way earlier review
  cycles restored it twice already. Restored those sections verbatim from
  `git show fdfd7c8` and appended this PRD's section under its own heading,
  rather than replacing the file.
