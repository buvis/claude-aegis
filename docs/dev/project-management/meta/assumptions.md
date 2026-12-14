# Assumptions ledger — 00010-guard-gateguard-transcript-parse-v1

## Task 1 — A1 regression test (Ivan)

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

## Task 2 — isinstance guard (Tess, then qwen)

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

## Task 3 — main() fail-open guard (Tess x2, qwen, then Claude Sonnet)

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
