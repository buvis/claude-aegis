---
prd: docs/dev/project-management/prds/wip/00015-nag-sweep-fix-after-fix-commits-v1.md
review: 2
date: 2026-12-13
head_sha: 2c277abe123cc04772b296fe1e753592ceacd12e
codex_thread_id: 01a2717f-9f25-7a42-b0e2-4ece0ca681ba
reviewers: alice,blake,bob,carl
agents:
  alice: available
  blake: available
  bob: available
  carl: available
dispatch_rows:
  bob: 61886d54
  carl: b8762c42
---

# Review: 00015-nag-sweep-fix-after-fix-commits-v1

Diff range: `3d57f9bfd62224d70eba8ce780d831afbd1738e5..2c277abe123cc04772b296fe1e753592ceacd12e`

codex_rung_guard: not fired

## Review Summary

Reviewed: 4 completed tasks (incremental review of the cycle 1 rework)
PRDs checked: 00015-nag-sweep-fix-after-fix-commits-v1

### Agent Status

- Alice (consensus, Claude subagent): available, ran
- Blake (blind, PRD-only): available, ran
- Bob (doubt, codex): available, ran, resumed codex thread `01a2717f-9f25-7a42-b0e2-4ece0ca681ba`
- Carl (UI/design, gemini via copilot): available, ran

Notes:
- `--replay-cmd` was omitted again this cycle, for the same reason as cycle 1:
  the suite is `unittest discover` run with the test directory as cwd, so a
  repo-root pytest replay would error on imports rather than report a
  fail-first result. The replay block is absent, not empty.
- Tautological-shape check ran over 28 test functions in 1 file and emitted no
  `[MECH]` line.
- Context pack: ok.
- Carl's backend reported both the narrow test file and `dev/bin/release-checks`
  as green.

## Consolidated Findings

| Ref | Consensus | Severity | Issue | File | Task | Found By |
|-----|-----------|----------|-------|------|------|----------|
| R1 | [2/4] | 🟡 | test_malformed_payload_shapes_exit_zero_with_no_output puts two bad shapes in one payload. `tool_input` is a string, so `.get` raises on line 50 of hooks/nag_sweep_fix.py before `tool_response.stdout: 12345` is read. The non-string-stdout path (`(output or "").splitlines()` on an int) and the `null` field cases are never exercised. Split it into one payload per shape. Give the numeric-stdout case a matching `git commit` command so it reaches the splitlines call. | hooks/tests/test_nag_sweep_fix.py:224 | 4 | ALICE, BOB |
| R2 | [2/4] | 🟡 | The new class TestIsFixCommitUsesLastSummaryLineAcrossBodyShapes pins existing behaviour, so both tests would also pass on the pre-change code. That is acceptable, since they close the R3 coverage gap. The method name `..._with_multiline_body` is misleading for the `-F` case, whose stdout has only a diffstat line after the summary. | hooks/tests/test_nag_sweep_fix.py:238 | 4 | ALICE, BOB |
| R3 | [1/4] | 🟡 | The tightened COMMIT_LINE_RE has no test. R4 asked for a test of whichever behaviour is intended. The rework changed the regex to require a space after `]`, a non-empty subject, and no `]` inside the bracket segment. No added test covers any of these. Reverting the line to the old `^\[.+?\s+([0-9a-f]{4,40})\]\s*(.*)$` would still pass all 386 tests. Add negative cases to hooks/tests/test_nag_sweep_fix.py. For example, `[master abc1234]fix: x` returns None, `[master abc1234] ` with an empty subject returns None, and `[a]b abc1234] fix: x` returns None. | hooks/tests/test_nag_sweep_fix.py:96 | 4 | ALICE |
| R4 | [1/4] | ⚪ | The nag line is "Commit {sha} looks like a fix. Consider running /sweep-fix {sha}." It is one line and names the sha and `/sweep-fix {sha}`. Spec-compliant. Noted only because the tests assert the sha and `/sweep-fix` separately and never assert the exact `/sweep-fix {sha}` string. | hooks/tests/test_nag_sweep_fix.py:167 | 2 | BLAKE |
| R5 | [1/4] | ⚪ | There is no end-to-end test of the handler for a `-F` or editor commit through `main()`. The `-F` and editor cases are covered only at the `is_fix_commit` level, with a multi-line stdout. The spec's message-side read is still pinned. | hooks/tests/test_nag_sweep_fix.py:238 | 2 | BLAKE |

### Auto-dismissed (ledger)

- [BLAKE] ⚪ GIT_COMMIT_RE (`\bgit\b[^|;&]*\bcommit\b`) is loose. It also matches `git commit-tree`, `git log --grep commit` and similar. The match still needs a bracketed summary line with a fix subject, so false nags are very unlikely. A tighter regex would be safer. | File: hooks/nag_sweep_fix.py:19 — single-voice; the stdout summary-line requirement already gates every false positive the reviewer names

## Alice

[ALICE] 🟡 The tightened COMMIT_LINE_RE has no test. R4 asked for a test of whichever behaviour is intended. The rework changed the regex to require a space after `]`, a non-empty subject, and no `]` inside the bracket segment. No added test covers any of these. Reverting the line to the old `^\[.+?\s+([0-9a-f]{4,40})\]\s*(.*)$` would still pass all 386 tests. Add negative cases to hooks/tests/test_nag_sweep_fix.py. For example, `[master abc1234]fix: x` returns None, `[master abc1234] ` with an empty subject returns None, and `[a]b abc1234] fix: x` returns None. | File: hooks/tests/test_nag_sweep_fix.py:96 | Task: 4
[ALICE] ⚪ test_malformed_payload_shapes_exit_zero_with_no_output puts two bad shapes in one payload. `tool_input` is a string, so `.get` raises on line 50 of hooks/nag_sweep_fix.py before `tool_response.stdout: 12345` is read. The non-string-stdout path (`(output or "").splitlines()` on an int) and the `null` field cases are never exercised. Split it into one payload per shape. Give the numeric-stdout case a matching `git commit` command so it reaches the splitlines call. | File: hooks/tests/test_nag_sweep_fix.py:224 | Task: 4
[ALICE] ⚪ The new class TestIsFixCommitUsesLastSummaryLineAcrossBodyShapes pins existing behaviour, so both tests would also pass on the pre-change code. That is acceptable, since they close the R3 coverage gap. The method name `..._with_multiline_body` is misleading for the `-F` case, whose stdout has only a diffstat line after the summary. | File: hooks/tests/test_nag_sweep_fix.py:238 | Task: 4

Prior findings:
- R1 (catch-all): resolved. `main()` wraps the body in try/except Exception and exits 0 after it (hooks/nag_sweep_fix.py:47-65).
- R2 (no test for bad payloads): resolved. The new test would fail on the old code. The numeric-stdout half is dead (see the ⚪ finding above).
- R3 (-F and editor bodies): resolved by the two new tests. Both put the fix subject only in stdout.
- R4 (COMMIT_LINE_RE looseness): the code is aligned with the design contract at hooks/nag_sweep_fix.py:20. It is untested, per the 🟡 finding above.
- Settled items R5 and R7-R13: not re-raised.

Mechanical facts: `is_fix_commit` is 21 lines and `main` is 19 lines. The two Python files stay well under 800 lines. No debug statements or TODOs were added.

R1: fail
R2: pass
R3: pass
R4: pass
R6: pass
R7: pass
R8: pass
R9: pass
R10: pass
R11: pass
R12: pass
R13: pass

## Blake

[BLAKE] ⚪ GIT_COMMIT_RE (`\bgit\b[^|;&]*\bcommit\b`) is loose. It also matches `git commit-tree`, `git log --grep commit` and similar. The match still needs a bracketed summary line with a fix subject, so false nags are very unlikely. A tighter regex would be safer. | File: hooks/nag_sweep_fix.py:19 | Task: 1
[BLAKE] ⚪ The nag line is "Commit {sha} looks like a fix. Consider running /sweep-fix {sha}." It is one line and names the sha and `/sweep-fix {sha}`. Spec-compliant. Noted only because the tests assert the sha and `/sweep-fix` separately and never assert the exact `/sweep-fix {sha}` string. | File: hooks/tests/test_nag_sweep_fix.py:167 | Task: 2
[BLAKE] ⚪ There is no end-to-end test of the handler for a `-F` or editor commit through `main()`. The `-F` and editor cases are covered only at the `is_fix_commit` level, with a multi-line stdout. The spec's message-side read is still pinned. | File: hooks/tests/test_nag_sweep_fix.py:238 | Task: 2

Blake found no spec violations. Registration: `hooks/hooks.json:70` adds a single `PostToolUse` block with matcher `Bash`, timeout 5, pointing at `nag_sweep_fix.py`, the only registration of it. CHANGELOG carries one `**aegis**:` line. The test file has 28 tests, all passing on a narrow run, covering `fix:`, `fix(scope):`, `fix!:`, `fix(scope)!:`, `feat`, `chore`, a `fixup` near-miss, a failed or empty commit, a non-commit command, malformed input, and stderr empty with exit 0. `main()` wraps all work in `try/except Exception` and always calls `sys.exit(0)`. It prints exactly one JSON envelope, with no output on non-fix commits.

B1: pass
B2: pass
B3: pass
B4: pass
B5: pass
B6: pass
B7: pass
B8: pass
B9: pass
B10: pass
B11: pass
B12: pass
B13: pass
B14: pass
B15: pass
B16: pass
B17: pass
B18: pass
B19: pass

## Bob

[BOB] 🟡 The malformed-payload test fails at `tool_input.get()` before it reaches numeric `stdout`. It leaves the response and stdout error paths untested. The handler also relies on exceptions to reject invalid field types. | File: hooks/tests/test_nag_sweep_fix.py:224 | Task: 4
[BOB] 🟡 The stricter summary matcher has no regression test. Both new `-F` and editor fixtures pass against the previous matcher because they contain only well-formed summary lines. | File: hooks/tests/test_nag_sweep_fix.py:238 | Task: 4

FIX:
- Payload validation and coverage | hooks/nag_sweep_fix.py:49 | Check mapping and string types before use. Test invalid `tool_input`, null `tool_response`, and numeric `stdout` in separate payloads with the other fields valid.
- Stricter summary matching | hooks/nag_sweep_fix.py:20 | Add a negative case for `[master abc1234]fix: x` that fails against the old matcher. Keep the `-F` and editor cases as coverage for reading the subject from stdout.

VERIFY:
- (none)

KNOWN:
- (none)

R1: fail
R2: fail
R3: pass
R4: pass
R6: pass
R7: fail
R8: pass
R9: pass
R10: fail
R11: pass
R12: pass
R13: pass

D1: pass
D2: pass
D3: pass
D4: pass
D5: pass

## Carl

Backend: copilot (`gemini-run.sh`, exit 0).

[CARL] ✅ No issues found

Carl read the diff, the context, both changed files, and ran the narrow test file plus `dev/bin/release-checks`; both were green.

R1: pass
R2: pass
R3: pass
R4: pass
R6: pass
R7: pass
R8: pass
R9: pass
R10: pass
R11: pass
R12: pass
R13: pass

Verdict: 5 findings
Tests: 386 passed, 0 failed, 0 skipped (suite run this cycle, `dev/bin/release-checks` exit 0, unittest summary "Ran 386 tests ... OK"; `autopilot verify` exited 3 because its counts parser does not read unittest's summary form, so the numbers are read from the gate log docs/dev/tmp/gate-2c277ab.log)
