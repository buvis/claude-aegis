---
prd: docs/dev/project-management/prds/wip/00029-widen-edit-guard-coverage-v1.md
review: 2
date: 2026-12-27
head_sha: 676b0fbb4da6047b79f211421550a94025c8cbb3
codex_thread_id: 01a2b4b8-65d3-7b10-91e0-4e7df01661d9
reviewers: alice,blake,bob
agents:
  alice: available
  blake: available
  bob: available
  carl: unavailable
dispatch_rows:
  bob: 4f2add8b
  carl: c8fcae2e
---

# Review: 00029-widen-edit-guard-coverage-v1

Diff range: `50a48a806377e42f94e0a45f29d3b0861f3fe48b..676b0fbb4da6047b79f211421550a94025c8cbb3` (incremental: the rework of cycle 1)

codex_rung_guard: not fired

Carl: unavailable. The copilot backend refused model `gemini-3.8-flash` ("is not available") with exit 1, on the first run and on the one retry. The runner did not class it as permanent (exit 4), so he is not latched for the batch. This diff has no UI.

Context pack: ok. Consolidation: `consolidate_findings.py`, with these corrections by hand:

- The script folded three different mypy defects into one row with full consensus. They are R1 (Bob, quoted values), R13 (Alice and Blake, another first option) and R14 (Blake, a lone switched-off setting) now, each with its own finders and severity.
- Alice's and Bob's findings on the empty-text test are the same finding, so R4 names both.
- `mech-check` is added as finder to R12, which names the three tests of the one replay line.
- The pipes in the regular expressions of R10 and R13 are left out, because they break the table.

## Review Summary

Reviewed: the 3 rework tasks of cycle 1 (tasks 8, 9, 10)
PRDs checked: 00029-widen-edit-guard-coverage-v1

Prior findings: R2, R3, R6, R13 and R26 of cycle 1 are resolved (Alice ran the new rows against the old code). R1 of cycle 1 stays a settled deferral.

### Checks run by the coordinator

- R1: confirmed. The hook of the PRD base, of cycle 1 and of HEAD ran on the same edits. `ignore-errors=False, enable-error-code="misc,ignore-without-code"` to the same with `ignore-errors=True`: the PRD base passes it, cycle 1 denied it, HEAD passes it. So the rework lost this verdict again. mypy itself reports an error with the old comment and none with the new one. A new comment of the first form suppresses nothing, but HEAD denies it; the PRD base denied it too, and cycle 1 did not.
- R3: checked in the transcript of task 9. The `python3` replacement went out in the same message as the gated edits of that task, so the fact-forcing gate never saw it. It replaces `self.verdict(` by `verdict(` in one test file and nothing else. The three reviewers read that diff, and 1438 tests pass. No code defect remains. The skipped gate itself stays a fact and is named in the batch report.

## Consolidated Findings

| Ref | Consensus | Severity | Issue | File | Task | Found By |
|-----|-----------|----------|-------|------|------|----------|
| R1 | [1/3] | 🟠 | The new mypy pattern treats commas inside quoted option values as option separators. `ignore-errors=False, enable-error-code="misc,ignore-without-code"` now matches `ignore` and reads as blanket, so changing it to `ignore-errors=True` passes. Skip quoted values as complete units and test both verdicts. | hooks/block_suppression_markers.py:33 | 8 | BOB |
| R2 | [2/3] | 🟡 | The new test module repeats `ALLOWED`, `assert_denied` and `assert_passes` line for line from `TestCodesOfAMarker` (hooks/tests/test_block_suppression_markers_codes.py:39 and :49-56). This is the same kind of duplication that task 9 just removed for `verdict` and `java`. Move `ALLOWED` and `VerdictCase` into test_block_suppression_markers.py, import both, and make `TestCodesOfAMarker` subclass `VerdictCase` | hooks/tests/test_block_suppression_markers_rework.py:33 | 9 | ALICE, BOB |
| R3 | [1/3] | 🟠 | The assumptions record says Ivan bypassed a refused Edit through a Python command. Check the original refusal and subsequent tool records against the fact-forcing prerequisite. Require normal gated validation of the affected edit. | docs/dev/project-management/meta/assumptions.md:749 | 9 | BOB |
| R4 | [2/3] | 🟡 | `test_empty_text_has_no_markers` passes against the base code (I ran it against 50a48a8). It is unrelated to its class `TestAdjacentNoqaCodes`, and `test_text_without_a_marker_gives_an_empty_list` already covers `find_markers("")`. Delete it | hooks/tests/test_block_suppression_markers_rework.py:159 | 8 | ALICE, BOB |
| R5 | [1/3] | 🟡 | An unchanged marker whose list the parser cannot read is identified by the next 2000 characters of text, so a change to the code below it is denied as a new marker; run and confirmed for Kotlin `@Suppress(names = ["A"])`, a Java list with a `/* */` comment inside, and a Rust `reason` with an escaped quote | hooks/block_suppression_markers.py:151 | Phase 1 | BLAKE |
| R6 | [1/3] | 🟡 | `test_later_ignore_errors_covers_all_codes` also passes if the marker yields an unrelated nonempty code set. Add `self.assert_reads(new, MYPY, set())` to establish blanket coverage. | hooks/tests/test_block_suppression_markers_rework.py:68 | 8 | BOB |
| R7 | [1/3] | 🟡 | The new Write test builds its own payload despite the existing `write_payload` helper. Import and reuse that helper. | hooks/tests/test_block_suppression_markers_rework.py:170 | 9 | BOB |
| R8 | [1/3] | 🟡 | Dispatch IDs `f0337ad9` and `1ba72bbe` each have two completion records with conflicting durations in both metrics files. The metrics writer is outside this PRD's edit-guard scope. | docs/dev/project-management/autopilot/dispatch-metrics.jsonl:1270 | general | BOB |
| R9 | [1/3] | ⚪ | The file name `test_block_suppression_markers_rework.py` names the workflow step, not what the tests cover. Rename it for its content, or move its classes into the `_codes` module | hooks/tests/test_block_suppression_markers_rework.py:1 | 8 | ALICE |
| R10 | [1/3] | ⚪ | The changelog lists "a mypy `disable-error-code` behind `ignore-errors=False` and other options" among the newly blocked forms. The released pattern (v0.5.0) already blocked it, because it matched `ignore-errors`. The rework fixed a regression that was never released, so drop that clause | CHANGELOG.md:21 | 10 | ALICE |
| R12 | [1/3] | ⚪ | The three replayed tests pass against the base because Task 9 only changes their helper calls. Their existing verdicts must remain unchanged. | hooks/tests/test_block_suppression_markers.py:615 | 9 | BOB, mech-check |
| R13 | [2/3] | ⚪ | A mypy marker behind a first option other than `ignore-errors=False` is still not found. `added_markers` returns `[]` for a new `# mypy: warn-unused-ignores, disable-error-code=misc` and for `# mypy: strict-equality, ignore-errors`. The release (v0.5.0) passed these too, so this is not a regression. Skipping any leading option also flattens the nested quantifier, plus one test row | hooks/block_suppression_markers.py:32 | 8 | ALICE, BLAKE |
| R14 | [1/3] | ⚪ | Unrequested loosening: a lone `# mypy: ignore-errors=False` was denied before this change and is now allowed; the PRD asks for no change to the mypy pattern | hooks/block_suppression_markers.py:20 | Phase 1 | BLAKE |

### Auto-dismissed (ledger)

- BLAKE 🟠 The headline widening still passes through a minimal Edit, because Edit and MultiEdit compare only the snippets (hooks/block_suppression_markers.py:283). Reason: the design names this limit in Risks, and the count-based check had it too. It matches R11 of cycle 1.
- BLAKE 🟡 A marker that widens its scope passes, because only codes are compared within one label (hooks/block_suppression_markers.py:258). Reason: the PRD compares codes only, and the design names this limit.
- BLAKE 🟡 An unchanged marker with more than 2000 characters after it on the same line is reported as added (hooks/block_suppression_markers.py:165). Reason: the design names this price in Risks.

## Alice

Five findings: R2, R4, R9, R10, R13. Full text: `docs/dev/tmp/alice-output-00029c2.txt`.

R1: pass
R2: fail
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

Six findings: R5, R13, R14, and the three that the ledger dismissed. Full text: `docs/dev/tmp/blake-output-00029c2.txt`.

B1: fail
B2: pass
B3: pass
B4: pass
B5: pass
B6: fail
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

Codex, doubt and de-slop lens. FIX: R1, R2, R4, R6, R7. VERIFY: R3 (checked above; not queued: command shape, it names no project check). KNOWN: R8, R12. Full text: `docs/dev/tmp/bob-output-00029c2.txt`.

R1: fail
R2: fail
R3: pass
R4: pass
R6: pass
R7: pass
R8: pass
R9: fail
R10: pass
R11: pass
R12: pass
R13: pass
D1: pass
D2: pass
D3: pass
D4: pass
D5: pass

Verdict: 13 findings
Tests: 1438 passed, 0 failed, 0 skipped (suite run this cycle with dev/bin/release-checks, exit 0; count read from the unittest summary in the gate log)
