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
