---
prd: docs/dev/project-management/prds/wip/00010-guard-gateguard-transcript-parse-v1.md
review: 1
date: 2026-12-14
head_sha: 050c8472f53cd955d87ac83c13167bed5558067d
codex_thread_id: 01a27413-8aa5-79d0-a42d-23155e6ba304
reviewers: alice,blake,bob
agents:
  alice: available
  blake: available
  bob: available
  carl: unavailable
dispatch_rows:
  bob: 837960b2
  carl: 5856dea0
---

# Review: 00010-guard-gateguard-transcript-parse-v1

Diff range: `5e850397641ecb549619f06e539421eb97401947..050c8472f53cd955d87ac83c13167bed5558067d`

codex_rung_guard: not fired

pack: ok

## Review Summary

Reviewed: 4 completed tasks
PRDs checked: 00010-guard-gateguard-transcript-parse-v1.md

### Agent Status

- Alice: ✅ Available (native Claude subagent, consensus lens)
- Blake: ✅ Available (native Claude subagent, blind/PRD-only lens)
- Bob: ✅ Available (codex, doubt lens D1-D5 + de-slop)
- Carl: ⚠️ Unavailable: gemini-run.sh backend=copilot model=gemini-3.8-flash exited 1 — "You have exceeded your monthly quota". Retried once (same result). Not exit 4, so no batch-level latch was written; Carl is retried next cycle.
- Eve: ⏸️ Disabled: resolved doubt reviewer is `codex` and the codex doubt-roster guard did not fire (no task carries `attempts[].implementor == "codex"`).

## Consolidated Findings

| Ref | Consensus | Severity | Issue | File | Task | Found By |
|-----|-----------|----------|-------|------|------|----------|
| R1 | [2/3] | 🟡 | `assumptions.md` was overwritten wholesale (63 lines removed, 64 added). The PRD 00008 ledger entries for tasks 1-5 and Planning are gone, although the header says "newest plan last". The PRD 00010 section should be appended under a new `## PRD 00010` heading instead. | docs/dev/project-management/meta/assumptions.md:1 | general | ALICE, BOB |
| R2 | [2/3] | 🟡 | `TestMainFailOpen` has duplicated helpers. `_run_main` (:411) and `_run_main_patched` (:459) differ only in how they patch, and `_raiser` (:419) and `_raising` (:469) both build a raising stub. Fold them into one runner that accepts `**patches` and one raise-factory. | hooks/tests/test_gateguard_fact_force.py:411 | 3 | ALICE, BOB |
| R3 | [2/3] | 🟡 | `hooks/gateguard_fact_force.py` was already over the 800-line file limit before this diff (about 821 lines). The diff adds 7 more (`main()` ends at line 824). Splitting it is out of scope for this PRD, so record it as a follow-up. | hooks/gateguard_fact_force.py:824 | 3 | ALICE, BOB |
| R4 | [1/3] | 🟡 | transcript_has_read_of still raises AttributeError for a JSON object whose "message" is a truthy non-dict (e.g. {"message":"Read /x/y.py"}), or whose Read block has a truthy non-dict "input". The PRD's isinstance guard covers only the top-level entry, so these are caught only by the main() fail-open. That still exits 0 and the Edit proceeds ungated, which is the same silent skip the PRD calls out. It goes beyond the literal spec, but it is the same class of bug. | hooks/gateguard_fact_force.py:614 | general | BLAKE |
| R5 | [1/3] | 🟡 | At line 614, the parser calls `.get()` on `message` without checking its type. A malformed message can end the scan and trigger fail-open, skipping later entries. Check the message type and continue scanning. | hooks/gateguard_fact_force.py | 2 | BOB |
| R6 | [1/3] | 🟡 | At line 360, the other-file fixture lacks the target path, so the byte pre-filter skips the record before the file-path comparison. Put the target in unrelated metadata on that record so the test reaches the comparison. | hooks/tests/test_gateguard_fact_force.py | 2 | BOB |
| R7 | [1/3] | 🟡 | Five touched tests pass against the base: deny output, empty allow output, and three interrupt or exit propagation cases. They preserve existing behavior and fail the rubric's pre-change replay rule. | hooks/tests/test_gateguard_fact_force.py | 3 | BOB, mech-check |
| R8 | [1/3] | ⚪ | `test_diagnostic_names_the_raised_exception_class` (ValueError) repeats `test_runtime_error_in_evaluate_returns_zero_with_diagnostic`, with the same asserts and a different class. The two could be one `subTest` loop over exception classes. | hooks/tests/test_gateguard_fact_force.py:432 | 3 | ALICE |
| R9 | [1/3] | ⚪ | The fail-first replay shows 5 touched tests pass against the pre-change code: `test_system_exit_still_propagates`, `test_keyboard_interrupt_still_propagates`, `test_system_exit_in_prune_still_propagates`, `test_deny_envelope_still_reaches_stdout_and_returns_zero` and `test_none_from_evaluate_writes_nothing_and_returns_zero`. They pin the PRD's invariants: `Exception` is caught but `BaseException` is not, and the deny and allow paths are unchanged. They would fail if `except BaseException` were introduced, so they are intentional and not tautological. | hooks/tests/test_gateguard_fact_force.py:439 | 3 | ALICE |
| R10 | [1/3] | ⚪ | The design doc still prescribes the JSON-string fixture `json.dumps('foo "Read" ...')`, which the doc itself says contains the `"Read"` bytes. It does not, so the pre-filter would skip it. The test's `json.dumps('/x/y.py "Read')` is correct, and its `assertIn('"Read"', line)` guards the assumption. The design doc and PRD still carry the wrong form. | docs/dev/project-management/prds/wip/00010-guard-gateguard-transcript-parse-v1.md | 2 | ALICE |
| R11 | [1/3] | ⚪ | The "list" and "string" non-dict variants are separate tests, not one parametrized test. The string test uses a contrived payload built to survive the byte pre-filter. Coverage is adequate, and the PRD's "parametrized" wording is met in spirit only. | hooks/tests/test_gateguard_fact_force.py:374 | general | BLAKE |
| R12 | [1/3] | ⚪ | The CHANGELOG entry is present under [Unreleased] > Fixed with the `**aegis**:` prefix. I could not verify the fail-first red-run record, which the PRD requires in the task notes, because I did not read git history or review files. | CHANGELOG.md:28 | general | BLAKE |
| R13 | [1/3] | ⚪ | Test gate counts were unavailable. I ran hooks/tests/test_gateguard_fact_force.py alone: 65 passed, 9 subtests passed, no skips. I did not run the full suite, so "entire suite green" is unverified by me. | N/A | general | BLAKE |
| R14 | [1/3] | ⚪ | The capsule's batch observation still describes both guards as missing and lists PRD 00010 in backlog. Label the observation as pre-fix and correct the backlog list. | docs/dev/project-management/meta/project-capsule.md | general | BOB |
| R15 | [1/3] | ⚪ | The changelog implies the exception handler prevents an ungated Edit. Unexpected errors still allow the Edit and now emit a diagnostic. State the two outcomes separately. | CHANGELOG.md | 4 | BOB |

Consolidation notes:

- `consolidate_findings.py` merged three citation pairs after suffix stripping (R1, R2, R3).
- The one `[MECH]` fail-first replay line was absorbed into R7 (same test file, same five tests); `mech-check` is appended to its finders. No tautological-shape `[MECH]` lines were emitted.
- R4 and R5 describe the same defect (a non-dict `message` value at `hooks/gateguard_fact_force.py:614`) in different words; `consolidate_findings.py` did not merge them because Blake cited the line number and Bob cited the bare path. The decision gate treats them as one finding raised by two reviewers.
- No carry-forward checks: cycle 1 has no prior queue file.
- No verification-check queue was written: Bob's VERIFY bucket is `(none)`, and `agents/bob.md` is not a queue source.

## Alice

Alice ran as a native Claude subagent on the staged consensus prompt. Her issue lines are R1, R2, R3, R8, R9 and R10 above.

Per-rule verdicts:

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
R13: fail

## Blake

Blake ran blind (PRD-only prompt: no diff, no file list, no design doc, no review history) and located the code himself. His issue lines are R4, R11, R12 and R13 above.

What he verified against the spec:

- The `isinstance` guard sits directly after `json.loads` and uses `continue`, so it skips the line without aborting the scan (`hooks/gateguard_fact_force.py:612`). A later genuine Read still allows; a Read of a different file after the malformed line still denies.
- `main()` wraps its whole body in `try/except Exception`, not `BaseException` (`hooks/gateguard_fact_force.py:813`). It prints `gateguard: internal error (<Name>), failing open` to stderr and returns 0.
- Tests cover `RuntimeError` in `evaluate`, plus `prune` and `read_input` failures, and check that `SystemExit` and `KeyboardInterrupt` propagate and that a deny still reaches stdout.
- The A1 regression is a subprocess test asserting exit 0 and a deny decision; its target path `/x/y.py` is not under `/tmp`.
- No scope creep: no new parameters, dependencies or flags.

Per-rule verdicts:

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

Bob ran on codex with the inlined prompt (context and full diff inlined verbatim; the sandbox cannot read files). His issue lines are R1, R2, R3, R5, R6, R7, R14 and R15 above.

Doubt buckets:

FIX:
- Malformed message ends the scan at `hooks/gateguard_fact_force.py:614`. Skip non-dict messages and cover the case with a regression test.
- Other-file fixture misses the comparison at `hooks/tests/test_gateguard_fact_force.py:360`. Add the target to unrelated metadata in the same record.
- Duplicate test runners at `hooks/tests/test_gateguard_fact_force.py:411`. Consolidate the runners and exception helpers.
- Lost ledger history at `docs/dev/project-management/meta/assumptions.md:1`. Restore PRD 00008 and append PRD 00010.
- Stale batch observation at `docs/dev/project-management/meta/project-capsule.md:39`. Label the pre-fix observations and correct backlog membership.
- Misleading fail-open wording at `CHANGELOG.md:28`. State that non-object lines are skipped and unexpected errors allow the action with a diagnostic.

VERIFY:
- (none)

KNOWN:
- Five tests pass against the base at `hooks/tests/test_gateguard_fact_force.py:439`. These tests protect behavior that the PRD requires the wrapper to preserve. Changing that behavior falls outside scope.
- The hook exceeds the file-size limit at `hooks/gateguard_fact_force.py:813`. The module already exceeded the limit, and splitting it falls outside scope.

Per-rule verdicts:

R1: pass
R2: fail
R3: pass
R4: pass
R6: pass
R7: fail
R8: pass
R9: fail
R10: pass
R11: pass
R12: pass
R13: fail

D1: pass
D2: pass
D3: pass
D4: pass
D5: pass

## Carl

Carl: unavailable (no review produced). `gemini-run.sh` resolved backend=copilot model=gemini-3.8-flash and exited 1 with "You have exceeded your monthly quota". Retried once under the one-retry budget; the retry returned the same quota refusal. Exit 1 is a runtime failure, not the exit-4 permanent-unavailability contract, so no `state.batch.unavailable_reviewers` latch was written and Carl is dispatched again next cycle. No Carl output file was consolidated.

Verdict: 15 findings
Tests: 511 passed, 0 failed, 0 skipped (suite run this cycle; `uv run --no-project --with pytest python -m pytest hooks/tests/ -q` exit 0, plus 332 subtests passed; `autopilot verify` exited 3 because its parser cannot read pytest's "N passed, M subtests passed" summary, so the counts were read from its own gate log docs/dev/tmp/gate-050c847.log)
