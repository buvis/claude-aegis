---
prd: docs/dev/project-management/prds/wip/00001-lead-deny-messages-with-recovery-v1.md
review: 1
date: 2026-12-13
head_sha: 13f33015952c9698e7b9032d41b4b4a62f5056fc
codex_thread_id: 01a26f8a-1f1d-7622-83bb-13f324ccb00c
reviewers: alice,blake,bob,carl
agents:
  alice: available
  blake: available
  bob: available
  carl: available
dispatch_rows:
  bob: 16c4679b
  carl: 6a8104d0
---

# Review: 00001-lead-deny-messages-with-recovery-v1

Diff range: `dba9490..13f33015952c9698e7b9032d41b4b4a62f5056fc`

codex_rung_guard: not fired

pack: ok. Consolidation ran via `consolidate_findings.py` (no ledger flags: cycle 1 had no prior ledger).

## Consolidated Findings

| Ref | Consensus | Severity | Issue | File | Task | Found By |
|-----|-----------|----------|-------|------|------|----------|
| R1 | [3/4] | 🟡 | test_deny_line_one_is_recovery_step is the one touched test flagged as passing against pre-change code. The cause is the replay runner, not the test. The replay used pytest, and pytest without the pytest-subtests plugin drops subTest failures. The repo's own runner is unittest (dev/bin/release-checks:9), so it reports each row. I checked the base messages by reading them: prefer_tools led with "Blocked bash", block_poll_loops with "BLOCKED:", and gateguard with a bare "[Fact-Forcing Gate]". So no row can match its new line 1 on the old code. No change needed. Running this file under pytest would hide row failures. | hooks/tests/test_deny_first_line.py:119 | 1 | ALICE, BOB, BLAKE, mech-check |
| R2 | [2/4] | 🟡 | Task 6 said "add exactly one new test method". The diff adds a new class TestLineOneAndClosingLine with a helper and six test methods. Splitting by branch gives better failure isolation and meets the PRD acceptance criterion (the last line of each of the six texts is asserted, plus line 1). I record this as a minor deviation from the task text. No change needed. | hooks/tests/test_gateguard_fact_force.py:638 | 6 | ALICE, BOB |
| R3 | [1/4] | 🟡 | The fixture duplicates gateguard subprocess and environment setup. Reuse `GateGuardTestCase.run_hook()` and `_env()` for rows 12-14, with a fresh state directory and session for each row. | hooks/tests/test_deny_first_line.py:112 | 1 | BOB |
| R4 | [1/4] | ⚪ | The docstring of _load_prefer_tools_deny says "without a sys.path mutation", but the function inserts the hooks dir into sys.path and removes it afterwards. The insert is needed because prefer_tools imports _common. Fix the docstring to say "temporary sys.path insert". | hooks/tests/test_deny_first_line.py:25 | 1 | ALICE |
| R5 | [1/4] | ⚪ | The diff adds autopilot bookkeeping outside the PRD scope. dispatch-metrics.jsonl and loop-metrics.jsonl are committed twice, once under autopilot/ and once under autopilot/ledger/. A new project-management/.gitignore and a project-capsule refresh are also included. These come from the loop tooling and do not affect the hooks. Confirm the duplicate metrics copies are intended. | docs/dev/project-management/autopilot/dispatch-metrics.jsonl:1 | general | ALICE |
| R6 | [1/4] | ⚪ | I could not confirm from the repo that the red run of the fixture test was recorded in the task notes. Commit 1b84856 "pin deny-message line 1 to the recovery step (red)" suggests it was. | N/A | 1 | BLAKE |
| R7 | [1/4] | ⚪ | The design's Risks section tells readers to mutate `os.environ`, while its review log says to filter the subprocess environment. Update the Risks section to match the implemented approach. | docs/dev/project-management/designs/00001-lead-deny-messages-with-recovery-v1-design.md:1 | 1 | BOB |
| R8 | [1/4] | ⚪ | The capsule describes the Autopilot runtime directory as untracked, but this revision tracks four metrics files there. Label the statement as a pre-run snapshot or update it. | docs/dev/project-management/meta/project-capsule.md:31 | general | BOB |
| R9 | [1/4] | ⚪ | The required unattended instruction points to "the file itself" even when a Write target is new or a Bash operation has no single target file. | hooks/gateguard_fact_force.py:499 | 6 | BOB |

No 🔴 Critical and no 🟠 High finding was raised by any lens.

## Decision gate resolution of R1 (the mechanical replay flag)

The fail-first replay block flagged `test_deny_line_one_is_recovery_step` as passing
against the pre-change code. The decision gate re-ran that check itself, overlaying
only the reviewed test file onto the `dba9490` hooks and running it under the repo's
own runner:

```
python3 -m unittest discover -s <tmp>/hooks/tests -p test_deny_first_line.py
exit: 1
subTest failures: 14
AssertionError: '[Fact-Forcing Gate]' != '[Fact-Forcing Gate] Present the facts below, then retry the same operation.'
```

All 14 fixture rows fail against the pre-change hooks. The replay flag is a pytest
artifact (pytest without `pytest-subtests` discards `subTest` failures), not an
unpinned test. R1 is discarded as contradicting computed facts; Bob's VERIFY item
("Phase 0 fail-first result") is the same check and is resolved by this run, so it
was not queued to `checks-1.json`.

## Alice (consensus lens)

5 findings, all ⚪ Low, listed above (R1, R2, R4, R5 and the Task-6 deviation).
Alice independently refuted the replay flag by reading the base-revision message
texts.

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

## Blake (blind lens, PRD-only)

3 findings, all ⚪ Low (R1 restated, the line-2 coverage gap, and an unverifiable
note about the recorded red run). Blake confirmed each PRD acceptance criterion
against the code he found himself: all five hook message texts match the PRD
verbatim, the gateguard envelope is unchanged, the 14-row fixture and the
six-branch gateguard test exist, and the CHANGELOG entry is present under
`[Unreleased] / ### Changed`. Scope is limited to the five hooks, two test files
and CHANGELOG.

B1-B19: pass (all 19)

## Bob (doubt lens + de-slop, codex)

7 findings: 4 🟡 Medium, 3 ⚪ Low.

FIX:
- Duplicate gateguard setup - hooks/tests/test_deny_first_line.py:112
- Missing `grep` line-2 assertion - hooks/tests/test_deny_first_line.py:147
- Six new methods for Task 6 - hooks/tests/test_gateguard_fact_force.py:639
- Conflicting environment instructions - design doc Risks section
- Stale runtime tracking status - docs/dev/project-management/meta/project-capsule.md:31

VERIFY:
- Phase 0 fail-first result - overlay the reviewed test file on `dba9490` and run
  it under unittest (resolved by the decision gate, see above).

KNOWN:
- Gateguard's file-specific wording - the PRD pins the same closing line for all
  six messages; changing it needs a PRD amendment.

R1: fail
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

D1: pass
D2: pass
D3: pass
D4: pass
D5: pass

Bob's R1/R2 fails rest on the same replay flag the decision gate refuted above.

## Carl (UI & design lens, gemini via copilot)

`[CARL] ✅ No issues found`. Carl independently ran the unittest suite and an
overlay replay against the base revision before reporting.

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

## Mechanical checks

- Tautological test shapes: none found.
- Fail-first replay: one `[MECH]` 🟡 line, absorbed into R1 and refuted above.

Verdict: 9 findings
Tests: 240 passed, 0 failed, 0 skipped (suite run this cycle)
