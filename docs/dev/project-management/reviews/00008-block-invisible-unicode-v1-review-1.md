---
prd: docs/dev/project-management/prds/wip/00008-block-invisible-unicode-v1.md
review: 1
date: 2026-12-14
head_sha: 513d9336fd09c9de98df4ebbcfe3918fafed4a71
codex_thread_id: 01a273e7-f869-7ac0-a658-7e9716004892
reviewers: alice,blake,bob
agents:
  alice: available
  blake: available
  bob: available
  carl: unavailable
dispatch_rows:
  bob: 6a6ed7c3
  carl: 38e4b8cf
---

# Review: 00008-block-invisible-unicode-v1

Diff range: `a6b8aa499ea731e4e67b65bd10a44d906ddcc35e..513d9336fd09c9de98df4ebbcfe3918fafed4a71`

codex_rung_guard: not fired

pack: ok

## Review Summary

Reviewed: 5 completed tasks
PRDs checked: 00008-block-invisible-unicode-v1.md

### Agent Status

- Alice: ✅ Available (consensus lens, native subagent)
- Blake: ✅ Available (blind lens, PRD-only)
- Bob: ✅ Available (doubt lens + de-slop, codex)
- Carl: ⚠️ Unavailable: gemini-run backend=copilot model=gemini-3.8-flash exited 1 with "You have exceeded your monthly quota" after reading the diff and running the suite; it published no findings and no rubric verdicts. Not exit 4, so no batch-level latch was written. The one-retry budget was deliberately not spent: a monthly-quota exhaustion is not transient and a retry only burns Copilot AI credits.

Consolidation ran through `consolidate_findings.py` (3 agent pairs). It merged three row pairs whose citations matched only after line-suffix stripping (R1, R2, R3) — logged, not silent.

Mechanical checks: the tautological-shape block checked 103 test functions in 1 file and emitted no `[MECH]` line. The fail-first replay ran 0 touched tests, because the new test module cannot be collected at base — the module under test does not exist there. That vacuity is itself raised as finding R3 rather than read as a pass.

## Consolidated Findings

| Ref | Consensus | Severity | Issue | File | Task | Found By |
|-----|-----------|----------|-------|------|------|----------|
| R1 | [3/3] | ⚪ | The block report has a gap: a MultiEdit with violations in several edits reports only the first offending edit and hides the rest until the retry. The design doc accepts this, and `test_reports_only_the_first_offending_field` pins it. Noted only; no action needed. | hooks/block_invisible_unicode.py:123 | 2 | ALICE, BLAKE, BOB |
| R2 | [2/3] | 🟡 | Simplification: main() repeats the scan, append and dead ternary three times. `content if isinstance(content, str) else ""` at lines 97, 102 and 112 can never take the else branch, because `vs` is non-empty only when the field is a `str`. The design doc and task 2 name this as known, so it is not a defect. A simpler shape keeps the behavior: build a list of `(field_value, bom_exempt)` pairs per tool (Write gives one pair, Edit gives one, MultiEdit gives one per dict edit), then loop once, scan each field and `block()` on the first non-empty result. That removes the dead ternaries and about 12 lines. Low-risk to defer, since the contract was copied verbatim by design. | hooks/block_invisible_unicode.py:93 | 2 | ALICE, BLAKE |
| R3 | [2/3] | ⚪ | The tests import the hook module directly (`importlib.import_module`) for the pure-function tests, while the design doc and capsule say hook tests are subprocess-only. The design left this undecided and task 1 allowed it. The fail-open, dispatch and cap-at-hook tests do use the subprocess harness, so this is acceptable. Fail-first replay is vacuous because the module is new at base. | hooks/tests/test_block_invisible_unicode.py:456 | 1 | ALICE, BOB |
| R4 | [1/3] | 🟡 | The changelog promises every violation and an unqualified leading BOM exemption. The hook reports at most ten violations from the first offending field and exempts a leading BOM only in `Write.content` | CHANGELOG.md:12 | 5 | BOB |
| R5 | [1/3] | 🟡 | Registering the hook made it user-visible one commit before the required changelog entry. The decision record confirms the split | docs/dev/project-management/autopilot/deferred/202612141530-deferred.json:6 | general | BOB |
| R6 | [1/3] | 🟡 | The hook retains every violation list even though it formats only the first offending field. The three fallback strings are unreachable because `_scan_field` returns violations only for strings | hooks/block_invisible_unicode.py:91 | 2 | BOB |
| R7 | [1/3] | 🟡 | The malformed-input tests use separate methods for equivalent type substitutions. Named subtests can preserve every payload and assertion with fewer repeated wrappers | hooks/tests/test_block_invisible_unicode.py:484 | 3 | BOB |
| R8 | [1/3] | 🟡 | The subprocess tests launch the script directly. They would still pass if the hook were removed from the matcher or placed after GateGuard | hooks/tests/test_block_invisible_unicode.py:236 | 4 | BOB |
| R9 | [1/3] | ⚪ | The new hook ignores `BUVIS_HOOK_DRY_RUN` and `BUVIS_DISABLED_HOOKS`, although five sibling hooks honor them. The PRD does not ask for them, and the README now says so (README.md:43). It is a conscious scope decision; consider a follow-up PRD if the harness should cover every block hook. | hooks/block_invisible_unicode.py | general | ALICE |
| R10 | [1/3] | ⚪ | The blocked set omits U+200E and U+200F (LRM/RLM), which gateguard's `_BIDI_RANGES` covers (hooks/gateguard_fact_force.py:518). This matches the PRD's pinned set, so it is correct. The design review log already notes it. | hooks/block_invisible_unicode.py:25 | 1 | ALICE |
| R11 | [1/3] | ⚪ | `_is_blocked` scans all 12 ranges linearly for every character. This is O(n*12), which is fine for the "no regex backtracking" requirement but not strictly single-set lookup. | hooks/block_invisible_unicode.py:44 | Phase 0 | BLAKE |

No 🔴 Critical and no 🟠 High finding was raised by any lens.

## Alice

Consensus lens, implementation-aware. Five findings (one 🟡, four ⚪), all listed above as R1, R2, R3, R9 and R10.

Her verified checks: the hook module matches the design doc's contract apart from the added `NamedTuple` import and comment wording; the blocked set is 12 ranges with ZWJ and the variation selectors excluded; the BOM exemption applies only at offset 0 of `Write.content`; `main()` is 41 lines; `hooks/hooks.json` places the entry after `block_suppression_markers` and before gateguard with timeout 5; README and CHANGELOG match behavior and the README hook counts are consistent; no hardcoded secrets, no injection surface, no debug or TODO markers; parse failures and non-dict payloads fail open through `_common.read_input`; the test file is 656 lines and every function is under 50 lines.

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

## Blake

Blind lens, PRD-only. He located the implementation himself and raised three ⚪ findings, listed above as R1, R2 and R11.

He verified against the spec: the blocked set matches exactly (Tag block, U+202A-202E, U+2066-2069, U+200B, U+200C, U+2060, U+FEFF, U+180E, U+115F, U+1160, U+3164, U+2061-2064); ZWJ and variation selectors are excluded and documented in the module docstring; the BOM exemption applies only at offset 0 of Write content and never to Edit or MultiEdit; the message format, `<unnamed>` fallback, ten-line cap, `... and N more` tail and footer are all as specified; fail-open guards cover non-dict `tool_input`, non-str `content` and `new_string`, non-list `edits` and non-dict edit entries; registration sits under the `Edit|Write|MultiEdit` matcher; README and CHANGELOG carry the required entries; the 50-violation case is covered. He found no extra features, parameters or dependencies.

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

Doubt lens plus de-slop, via codex. Seven findings (five 🟡, two ⚪), listed above as R1, R3, R4, R5, R6, R7 and R8.

FIX:
- Changelog accuracy — CHANGELOG.md:12 — state the ten-line cap, first-field reporting, and `Write.content` BOM exemption.
- Changelog timing — the registration commit landed one commit before the changelog entry; include the entry with registration in the landing commit.
- Violation retention — hooks/block_invisible_unicode.py:91 — type-check each field before scanning and retain only the first offending field, while preserving scanning of all MultiEdit entries.
- Repeated test wrappers — hooks/tests/test_block_invisible_unicode.py:484 — group equivalent malformed inputs into named `subTest` cases, keeping the mixed MultiEdit case separate.
- Registration coverage — hooks/tests/test_block_invisible_unicode.py:236 — add a manifest test for the matcher, command, five-second timeout, and placement between suppression scanning and GateGuard.

VERIFY:
- Fail-first evidence — move the hook import into the tests that need it, then replay the subprocess cases against `a6b8aa499ea7` and confirm they reach their assertions and fail. Not queued: command shape (the item describes a multi-step source edit plus a replay, not one runnable command line). It stays an ordinary finding, consolidated as R3.

KNOWN:
- MultiEdit report location — hooks/block_invisible_unicode.py:119 — the design explicitly selects first-field reporting and field-relative line numbers; adding an edit index or reporting later fields changes that contract.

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

D1: pass
D2: pass
D3: pass
D4: pass
D5: pass

## Carl

Carl: unavailable (copilot/gemini-3.8-flash exited 1, monthly quota exceeded). He read the diff, ran the hook suite and validated `hooks/hooks.json` before the quota cut him off, and published no findings and no rubric verdicts. His output file is not consolidated.

## Follow-up Tasks Created

None by this skill. Under autopilot the decision gate classifies the findings above and creates whatever tasks the cycle needs.

Verdict: 11 findings
Tests: 498 passed, 0 failed, 0 skipped (suite run this cycle)
