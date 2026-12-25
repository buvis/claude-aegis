---
prd: docs/dev/project-management/prds/wip/00023-harden-gateguard-state-v1.md
review: 2
date: 2026-12-25
head_sha: 6240167493084345e8617c791aafdfe808edb286
codex_thread_id: 01a2aca0-959b-7e01-a548-0a51619a8140
reviewers: alice,blake,bob
agents:
  alice: available
  blake: available
  bob: available
  carl: unavailable
dispatch_rows:
  bob: ac8b3378
  carl: 80b7f748
---

# Review: 00023-harden-gateguard-state-v1

Diff range: `a99f02ff6727873080c896a2089cdf2ea49be9d5..6240167493084345e8617c791aafdfe808edb286`

codex_rung_guard: not fired

pack: ok

## Review Summary

Reviewed: 9 completed tasks (incremental: the rework tasks 7, 8, 9)
PRDs checked: 00023-harden-gateguard-state-v1

### Agent Status

- Alice: ✅ Available (native Claude subagent, consensus lens)
- Blake: ✅ Available (native Claude subagent, blind/PRD-only lens)
- Bob: ✅ Available (codex, doubt lens + de-slop, rubric D1-D5, resumed cycle 1 thread)
- Carl: ⚠️ Unavailable: gemini-run backend copilot, model gemini-3.8-flash, exit 1 twice (first run and the one retry): "Model gemini-3.8-flash is not available". Not the permanent exit-4 class, so Carl is not latched for the batch.
- Eve: ⏸️ Disabled: resolved doubt reviewer is `codex`, and no task was implemented by codex.

Consensus engine: `legacy` (single Alice subagent).

### Consolidation notes

- `consolidate_findings.py` produced rows R1 to R5. The first `[MECH]` replay line names three tests of `test_gateguard_state.py`; `mech-check` is added to the finders of R1 and R3, which name two of them. R6 holds the rest of the `[MECH]` output.
- No checks file of cycle 1 exists, so nothing is carried forward. Bob's one VERIFY item (R3) was run in this session, so it is not queued.

### Checks the main session ran

- **Timestamp test (R3).** HEAD's tests were laid over `a99f02ff` in a temporary worktree and run with `python3 -m unittest`. `TestLoadStateTimestamp` fails there: 3 failures (`NaN`, `Infinity`, `1e999`) and 1 `OverflowError` (401-digit integer). It passes at HEAD. The replay ran pytest, which counts a test whose subtests fail as passed.
- **Growth test (R1).** On a copy of `hooks/` with the bounded read and the length check removed, `test_rejects_file_that_grew_after_the_size_check` fails. The test covers a guard that existed at the base, so it passes there by design.
- **Python 3.10.** The two fixed tests were not run on 3.10 in this session. Alice raised the defect in cycle 1 and has no finding now. CI runs 3.10.

## Consolidated Findings

| Ref | Consensus | Severity | Issue | File | Task | Found By |
|-----|-----------|----------|-------|------|------|----------|
| R1 | [1/3] | 🟡 | Prior R8 is partly resolved. The growth test permits an 8 MiB allocation despite the 1 MiB plus one byte read limit. Use a recording reader to assert the exact read bound and retain the preservation check. This also removes the 64 MiB fixture. | hooks/tests/test_gateguard_state.py:313 | 7 | BOB, mech-check |
| R2 | [1/3] | 🟡 | Every remaining `lock_at_each` caller watches one function. Replace `*names`, `of=os`, the nested wrapper factory and `mock.patch.multiple` with an explicit owner, one method name and `mock.patch.object`. | hooks/tests/test_gateguard_state_lock.py:94 | 8 | BOB |
| R3 | [1/3] | 🟡 | The timestamp regression passes the mechanical replay despite the previous cycle reproducing the defect. Overlay the revised test on `a99f02ff` and run `python3 -m unittest discover -s hooks/tests -p test_gateguard_state.py -k TestLoadStateTimestamp` to confirm the failing subtests. | hooks/tests/test_gateguard_state.py:330 | 9 | BOB, mech-check |
| R4 | [1/3] | ⚪ | Behavior beyond the spec: `load_state` now expires a state whose `last_active` is not a finite number (and catches ValueError and RecursionError), with its own CHANGELOG entry at CHANGELOG.md:19 that no task asks for | hooks/gateguard_fact_force.py:464 | general | BLAKE |
| R5 | [1/3] | ⚪ | Dispatch IDs `80f8719c` and `da72c4b6` each have two completion records with different durations. Correcting the metrics producer belongs to Autopilot and falls outside this state-hardening PRD. | docs/dev/project-management/autopilot/dispatch-metrics.jsonl:601 | general | BOB |
| R6 | [1/3] | 🟡 | 2 touched tests pass against the pre-change code: test_file_that_vanishes_before_its_delete_does_not_stop_the_run (hooks/tests/test_gateguard_state.py) and test_state_file_is_deleted_under_the_one_lock_taken_for_it | hooks/tests/test_gateguard_state_lock.py | general | mech-check |

### Auto-dismissed (ledger)

- [BLAKE] ⚪ The pruner also takes `state_lock` (the spec names only `mark_checked` and the `is_checked` heartbeat). It reads and parses up to 1 MB under the lock for each old `state-*.json`, including foreign files that are never deleted, on every run. File: hooks/gateguard_fact_force.py:576. Matched reason: single-voice
- [BLAKE] ⚪ `TestParallelMarks` and the other lock tests are in a new file that the spec's structure does not list, so the Phase 1 exit command does not run them. File: hooks/tests/test_gateguard_state_lock.py:110. Matched reason: single-voice

## Alice

No issues found.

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

Raised R4 and the two auto-dismissed lines.

B6: fail (R4). B1 to B5 and B7 to B19: pass

## Bob

Raised R1, R2 (FIX), R3 (VERIFY) and R5 (KNOWN).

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
R13: fail

D1: pass
D2: pass
D3: pass
D4: pass
D5: pass

Verdict: 6 findings

The gate could not parse the unittest summary, so the count below comes from its log (`Ran 827 tests`, `OK`, exit 0).

Tests: 827 passed (suite run this cycle)
