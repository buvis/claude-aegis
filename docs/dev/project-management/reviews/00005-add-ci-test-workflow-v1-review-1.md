---
prd: docs/dev/project-management/prds/wip/00005-add-ci-test-workflow-v1.md
review: 1
date: 2026-12-13
head_sha: 6a2296ffb3c7692da61dfa2c332a20a63d39927d
codex_thread_id: 01a27085-726b-7c03-9ea8-83c0ae6552b2
reviewers: alice,blake,bob,carl
agents:
  alice: available
  blake: available
  bob: available
  carl: available
dispatch_rows:
  bob: 0c369e3b
  carl: 293aafc9
---

# Review: 00005-add-ci-test-workflow-v1

Diff range: `0909c1f9b2b8c7c43416cc7bd46e321c59e9a736..6a2296ffb3c7692da61dfa2c332a20a63d39927d`

codex_rung_guard: not fired

pack: ok. Consolidation ran via `consolidate_findings.py` (no ledger flags: cycle 1 had no prior ledger).

## Consolidated Findings

| Ref | Consensus | Severity | Issue | File | Task | Found By |
|-----|-----------|----------|-------|------|------|----------|
| R1 | [3/4] | 🟡 | No evidence that the mutation checks were run. The PRD exit criterion says "mutation checks demonstrated in the task notes", and the task contract says to record the three results in the notes or commit message. The commit message for aeef420 is only the subject line. The fail-first replay shows all 4 new tests pass against the base commit. This is expected for new tests over an already-valid hooks.json, but with no recorded mutation results nothing shows they can fail. Record the results for the dropped `hooks` key, the dangling path and the unregistered gateguard in the PRD notes or the review log. | hooks/tests/test_hooks_json.py:1 | 1 | ALICE, BOB, CARL, mech-check |
| R2 | [3/4] | 🟡 | Task 1 assertion (3) matches the script name as a substring of `command` (`script in entry["command"]`). A hook name that is a substring of another registered name could pass while unregistered. All 8 current hooks have unique names, so there is no live defect. | hooks/tests/test_hooks_json.py:49 | 1 | BLAKE, BOB, CARL |
| R3 | [2/4] | 🟡 | `test_every_entry_has_type_and_numeric_timeout` reads `entry["type"]` and `entry["timeout"]` directly. An entry missing either key raises a bare KeyError, so the named failure message is never reached. Use `entry.get("type")` and `entry.get("timeout")`. The contract also says the message names the offending matcher block. `_registered_commands` flattens the matcher away, so only the command dict is named. Also, `isinstance(True, int)` is true, so a boolean timeout passes as "numeric". Exclude bool. | hooks/tests/test_hooks_json.py:445 | 1 | ALICE, CARL |
| R4 | [2/4] | 🟡 | Assertion (2) uses `command.partition("${CLAUDE_PLUGIN_ROOT}/")[2]`. A command without that placeholder gives an empty relative path. It still fails, because `REPO_ROOT` is not a file. The failure message names the command but does not say the placeholder is missing, so the culprit is less clear than the spec's "named culprit". | hooks/tests/test_hooks_json.py:34 | 1 | BLAKE, CARL |
| R5 | [2/4] | 🟡 | The architecture summary says the new test follows the subprocess fixture pattern. Replace that clause with “reads the hook manifest and lists the hook scripts” to match the implementation. | docs/dev/project-management/designs/00005-add-ci-test-workflow-v1-design.md:8 | 1 | BOB, CARL |
| R6 | [1/4] | 🟡 | The script existence check discards everything before `${CLAUDE_PLUGIN_ROOT}/` and accepts any existing file relative to the repo root. A mistyped launcher or a target outside `hooks/` can pass. Validate the full command shape and require the target to resolve under `hooks/`. | hooks/tests/test_hooks_json.py:34 | 1 | BOB |
| R7 | [1/4] | 🟡 | The metadata check accepts JSON booleans as integer timeouts. Missing fields raise `KeyError` before the assertion can identify the matcher and command. Use an exact integer type check and retain matcher context for required-field failures. | hooks/tests/test_hooks_json.py:54 | 1 | BOB |
| R8 | [1/4] | ⚪ | The registration check in `test_every_hook_script_is_registered` is a substring test (`script in entry["command"]`). A command for `xprefer_tools.py` would satisfy `prefer_tools.py`. Matching the exact path `hooks/<script>` after `${CLAUDE_PLUGIN_ROOT}/` is stricter and costs the same. | hooks/tests/test_hooks_json.py:434 | 1 | ALICE |
| R9 | [1/4] | ⚪ | The Windows-out-of-scope comment sits below `jobs:`, between `jobs:` and `test:`. The design and task contract say "above the `jobs:` key". The file also has no trailing newline. | .github/workflows/test.yml:15 | 2 | ALICE |
| R10 | [1/4] | ⚪ | Assertion (4) uses `isinstance(entry["timeout"], int)`. This accepts `True` and rejects a float such as `5.0`. "Numeric" is slightly mis-modelled. A missing `timeout` or `type` key raises KeyError instead of a named assertion message. The test still fails, so the spec is met. | hooks/tests/test_hooks_json.py:57 | 1 | BLAKE |
| R11 | [1/4] | ⚪ | I could not verify the "mutation checks demonstrated in the task notes" exit criterion. There is no committed record. I read the test code and it should fail on each mutation: missing `hooks` key, dangling path, or unregistered gateguard. The test gate passed. | N/A | 1 | BLAKE |
| R12 | [1/4] | ⚪ | The coverage report omits hook execution in child processes. The design records subprocess coverage as outside this PRD. | .github/workflows/test.yml:24 | 2 | BOB |
| R13 | [1/4] | ⚪ | Workflow file `.github/workflows/test.yml` lacks a trailing newline | .github/workflows/test.yml:24 | 2 | CARL |

No 🔴 Critical and no 🟠 High finding was raised by any lens.

## Alice (consensus lens)

4 findings: 2 🟡 Medium, 2 ⚪ Low (R1, R3, R8, R9). Alice read the workflow, the
badge and the new manifest test against the PRD and the design doc.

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

## Blake (blind lens, PRD-only)

4 findings, all ⚪ Low (R2 restated, R4, R10, R11). Blake located the code himself
and confirmed every PRD acceptance criterion: the workflow triggers on push to
`master` and on `pull_request`, the matrix is ubuntu/macos × Python 3.10/3.13, the
pytest call carries `--cov=hooks --cov-report=term` with no `--cov-fail-under`, the
Windows-out-of-scope comment is present, the README badge links to the workflow, and
the new manifest test covers all four assertion groups with stdlib only. He found no
scope creep in the three implementation commits.

B1-B19: pass (all 19)

## Bob (doubt lens + de-slop, codex)

6 findings: 5 🟡 Medium, 1 ⚪ Low.

FIX:
- Validate the full registration command and require its target to resolve under `hooks/` - hooks/tests/test_hooks_json.py:34
- Require exact script registration - hooks/tests/test_hooks_json.py:49
- Reject boolean timeouts and report malformed entries in context - hooks/tests/test_hooks_json.py:54
- Correct the architecture summary - docs/dev/project-management/designs/00005-add-ci-test-workflow-v1-design.md:8

VERIFY:
- Confirm the three Phase 0 mutations - run the new test file against separate
  manifest copies with the `hooks` key removed, a script path made dangling and
  `gateguard_fact_force.py` unregistered, then record each named failure in the task
  notes. Not queued to `checks-1.json`: the item needs three hand-built manifest
  copies, so it names no single exact runnable command. It stays finding R1 and the
  tail sweep carries it.

KNOWN:
- Child-process execution is absent from the coverage report - subprocess
  instrumentation is outside this PRD's reporting contract.

R1: fail
R2: fail
R3: pass
R4: pass
R6: pass
R7: pass
R8: pass
R9: fail
R10: fail
R11: pass
R12: pass
R13: pass

D1: pass
D2: pass
D3: pass
D4: pass
D5: pass

## Carl (UI & design lens, gemini via copilot)

6 findings: 4 🟡 Medium, 2 ⚪ Low, overlapping Alice's and Bob's. Carl's own
attempts to run the suite were refused by the sandbox (no interactive approver), so
his verdicts rest on static reading plus this cycle's test-gate line.

R1: pass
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

## Mechanical checks

- Tautological test shapes: none found.
- Fail-first replay: one `[MECH]` 🟡 line (4 touched tests pass against the
  pre-change code), absorbed into R1.

Verdict: 13 findings
Tests: 298 passed, 0 failed, 0 skipped (suite run this cycle)

## Mutation checks (task 4 rework, R1/R11)

Manually mutated `hooks/hooks.json`, ran `hooks/tests/test_hooks_json.py`
against each mutation, then restored the file via `git checkout --`:

- Dropped the top-level `hooks` key (renamed to `hooksX`): `test_top_level_hooks_key_present` FAILED.
- Pointed one registered command at a nonexistent script (`protect_config_typo.py`): `test_every_registered_script_exists` FAILED.
- Removed both `gateguard_fact_force.py` registrations: `test_every_hook_script_is_registered` FAILED.

Post-restore: `hooks/tests/test_hooks_json.py` - 4 passed, 0 failed.
