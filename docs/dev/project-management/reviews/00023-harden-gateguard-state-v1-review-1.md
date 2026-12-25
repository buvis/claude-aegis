---
prd: docs/dev/project-management/prds/wip/00023-harden-gateguard-state-v1.md
review: 1
date: 2026-12-25
head_sha: a99f02ff6727873080c896a2089cdf2ea49be9d5
codex_thread_id: 01a2aca0-959b-7e01-a548-0a51619a8140
reviewers: alice,blake,bob
agents:
  alice: available
  blake: available
  bob: available
  carl: unavailable
dispatch_rows:
  bob: 80f8719c
  carl: da72c4b6
---

# Review: 00023-harden-gateguard-state-v1

Diff range: `5dc08a5e2c71276783b2eb4056f2faab38e281e3..a99f02ff6727873080c896a2089cdf2ea49be9d5`

codex_rung_guard: not fired

pack: ok

## Review Summary

Reviewed: 6 completed tasks
PRDs checked: 00023-harden-gateguard-state-v1

### Agent Status

- Alice: ✅ Available (native Claude subagent, consensus lens)
- Blake: ✅ Available (native Claude subagent, blind/PRD-only lens)
- Bob: ✅ Available (codex, doubt lens + de-slop, rubric D1-D5)
- Carl: ⚠️ Unavailable: gemini-run backend copilot, model gemini-3.8-flash, exit 1 twice (first run and the one retry): "Model gemini-3.8-flash is not available". Exit 1 is not the permanent exit-4 class, so Carl is not latched for the batch.
- Eve: ⏸️ Disabled: resolved doubt reviewer is `codex`, and no task was implemented by codex.

Consensus engine: `legacy` (single Alice subagent).

### Consolidation notes

- `consolidate_findings.py` produced 26 rows, each with one voice. Four pairs describe one defect in different words, or on the production line and on the test line. The main session merged them by hand: the overflow in `load_state` (Bob, Blake), the untested growth guard (Bob, Alice), the 800-line limit (Alice, Bob), and the isolation run (Bob, Blake). The higher severity stays. 22 rows remain.
- The three `[MECH]` replay lines name the test files of R11, R12 and R13, so `mech-check` is added to their finders.

### Checks the main session ran

- **Replay claim (R11, R12).** HEAD's tests were laid over the base commit in a temporary worktree and run with `python3 -m unittest`: 70 tests, 67 failures and 88 errors counted per subtest. Each `resolve_state_dir` and `state_lock` test fails there, `test_run_with_empty_value_leaves_old_state_file_in_working_directory` fails, and `test_parallel_hooks_of_one_session_keep_every_mark` fails in all 10 rounds. The replay ran pytest, which counts a test whose subtests fail as passed. 17 tests do pass at base; they pin behavior that must not change.
- **Isolation (R13).** This cycle did not run the modules with the variable set: warden blocked the `env` command. The build transcript of task 1 shows the runs: failing before the change, passing after it, with the variable set, unset, and with `GATEGUARD_EXEMPT_GLOBS='*'`.
- **Overflow (R4).** Reproduced: `load_state` raises `OverflowError` for a 401-digit `last_active`, and returns the marks for `NaN` and `1e999`, so such state never expires.
- **Python 3.10 (R1, R2).** Confirmed in the source of 3.10.22: `pathlib.py:296` binds `unlink = os.unlink` at import, and `Path.unlink` calls that accessor. CI runs 3.10. Not run on 3.10.

## Consolidated Findings

| Ref | Consensus | Severity | Issue | File | Task | Found By |
|-----|-----------|----------|-------|------|------|----------|
| R1 | [1/3] | 🟠 | Test fails on Python 3.10, which CI runs (.github/workflows/test.yml:20). It patches `os.unlink`/`os.remove`, but 3.10 `Path.unlink` calls `_NormalAccessor.unlink`, bound to `os.unlink` at import, so the mock never fires. Both files are deleted and `assertEqual(..., 1)` gets 0. Inject the failure by patching `Path.unlink`. | hooks/tests/test_gateguard_state.py:489 | 3 | ALICE |
| R2 | [1/3] | 🟠 | Same Python 3.10 cause: `lock_at_each("unlink", "remove")` patches `os`, which 3.10 `Path.unlink` bypasses, so `deletes` stays empty and `assertEqual(deletes, [(name, True)])` fails on the 3.10 CI jobs. Watch `Path.unlink` instead | hooks/tests/test_gateguard_state_lock.py:424 | 4 | ALICE |
| R3 | [1/3] | 🟡 | `prune_stale_state_files` nests five blocks deep (try, for, try, with, if), above the limit of 4. Move the per-entry body into `_prune_entry(path, cutoff)` with early returns, and call it from the loop inside the existing per-entry `try/except OSError: continue`. Behavior stays the same | hooks/gateguard_fact_force.py:562 | 3 | ALICE |
| R4 | [2/3] | 🟡 | The pruner rejects nonfinite timestamps, but `load_state` accepts them. `NaN` prevents expiry and heartbeat updates indefinitely. A 401-digit integer also raises `OverflowError` during subtraction. Validate timestamps before arithmetic and test both cases. | hooks/gateguard_fact_force.py:465 | 4 | BOB, BLAKE |
| R5 | [1/3] | 🟡 | The replacement callback runs before every lock acquisition. Directory order can cause it to replace the candidate before its first check or recreate it after deletion. Use one candidate and assert exactly one callback. | hooks/tests/test_gateguard_state_lock.py:402 | 4 | BOB |
| R6 | [1/3] | 🟡 | The new test module imports gateguard before clearing inherited `GATEGUARD_*` variables. Import it under a scrubbed environment so collection cannot bind the operator's state directory. | hooks/tests/test_gateguard_state.py:25 | 2 | BOB |
| R7 | [1/3] | 🟡 | Every nonfinite JSON constant fixture places the constant in `last_active`. Removing `parse_constant` would still pass because `math.isfinite` rejects those timestamps. Add an otherwise valid object containing `NaN` in another field. | hooks/tests/test_gateguard_state.py:175 | 3 | BOB |
| R8 | [2/3] | 🟡 | The oversized-file test exercises the initial size check only. Add a test that reports a small initial size and returns more than the limit when read. Assert the bounded read and preservation of the file. | hooks/tests/test_gateguard_state.py:303 | 3 | BOB, ALICE |
| R9 | [1/3] | 🟡 | The parallel test checks stored marks but discards every verdict and never retries the edits. Assert initial denials and successful retries as required by the PRD test strategy. | hooks/tests/test_gateguard_state_lock.py:141 | 4 | BOB |
| R10 | [1/3] | 🟡 | Both real dispatcher tests repeat the same environment filtering. Extract their shared environment construction into a method on `TestRealCheckOverlapSubprocess` and retain each test's loop setting. | hooks/tests/test_dispatch.py:1094 | 1 | BOB |
| R11 | [1/3] | 🟡 | The replay reports 30 state tests passing against the base, including calls to the newly introduced `resolve_state_dir`. Check `gateguard_fact_force.__file__`, `HOOK`, and the imported module revision during replay. Repeat the empty-directory regression against `5dc08a5e2c71`. | hooks/tests/test_gateguard_state.py:40 | 2 | BOB, mech-check |
| R12 | [1/3] | 🟡 | The replay reports 15 lock tests passing against the base, including tests calling the newly introduced `state_lock`. Verify the imported module revision and rerun `TestParallelMarks.test_parallel_hooks_of_one_session_keep_every_mark` against the original unlocked implementation. Record a failing round. | hooks/tests/test_gateguard_state_lock.py:141 | 4 | BOB, mech-check |
| R13 | [2/3] | 🟡 | Three changed dispatcher tests pass against the base under the replay environment. Run all four isolation modules individually with `GATEGUARD_BASH_EXTRA_DESTRUCTIVE='('`, with `GATEGUARD_EXEMPT_GLOBS='*'`, and with both unset. Compare the invalid-pattern results with the original tests. | hooks/tests/test_dispatch.py:1091 | 1 | BOB, BLAKE, mech-check |
| R14 | [1/3] | 🟡 | The changelog promises that parallel calls never lose marks. Qualify this guarantee with working file locks because the documented fallback runs unlocked. | CHANGELOG.md:18 | 6 | BOB |
| R15 | [1/3] | 🟡 | A transient state read error still becomes empty state, which a subsequent save can use to overwrite existing marks. The design explicitly retains this pre-existing recovery behavior. | hooks/gateguard_fact_force.py:460 | 4 | BOB |
| R16 | [2/3] | ⚪ | File is over the 800-line limit: 915 lines, 833 before this diff, so the breach is older but this change adds 82 lines. The state I/O, lock and pruner section is a natural module to split out later (the design chose no new module). `hooks/tests/test_dispatch.py` is also over the limit from before (1149 lines) | hooks/gateguard_fact_force.py:431 | general | ALICE, BOB |
| R17 | [1/3] | ⚪ | The module docstring says the file tests how `GATEGUARD_STATE_DIR` resolves and which directory a run prunes. It also holds the `is_gateguard_state`, pruner content and unwritable-directory tests. Widen the docstring | hooks/tests/test_gateguard_state.py:1 | 3 | ALICE |
| R18 | [1/3] | ⚪ | The pruner also takes the directory lock, which the spec requires only for `mark_checked` and the heartbeat. A foreign old `state-*.json` is never deleted, so every later gateguard run, including a non-destructive Bash call, creates `gateguard.lock`, waits for the exclusive lock and reads that file again | hooks/gateguard_fact_force.py:575 | 3 | BLAKE |
| R19 | [1/3] | ⚪ | Two places that start the dispatcher in a test (`run_driver` and the `Popen` in the orphan test) inherit the outer `GATEGUARD_*` variables, although the spec says each test that starts a hook removes them. Both use stub routes, so no result changes today | hooks/tests/test_dispatch.py:658 | 1 | BLAKE |
| R20 | [1/3] | ⚪ | `TestParallelMarks` and the no-`fcntl` test are in a new module, `test_gateguard_state_lock.py`, which the spec's repository structure does not list; it places the new tests in `test_gateguard_state.py` | hooks/tests/test_gateguard_state_lock.py:110 | 4 | BLAKE |
| R21 | [1/3] | ⚪ | The design limits unlocked losses to one mark, although multiple writers can overwrite each other. State that multiple marks can be lost. | docs/dev/project-management/designs/00023-harden-gateguard-state-v1-design.md:67 | 4 | BOB |
| R22 | [1/3] | ⚪ | The project capsule still lists tasks 5 and 6 as open although both changes are present. Update the progress entry. | docs/dev/project-management/meta/project-capsule.md:7 | general | BOB |

## Alice

Raised R1, R2, R3, R16, R17, and the growth-guard half of R8.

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

## Blake

Raised R18, R19, R20, the overflow half of R4, and the unrun isolation check in R13.

B1 to B19: pass

## Bob

Raised R4 to R15, R21, R22, and the size limit in R16. His three VERIFY items are R11, R12 and R13; his two KNOWN items are R15 and R16.

R1: fail
R2: fail
R3: pass
R4: pass
R6: pass
R7: fail
R8: pass
R9: fail
R10: fail
R11: pass
R12: pass
R13: fail

D1: pass
D2: pass
D3: pass
D4: pass
D5: pass

Verdict: 22 findings

The gate could not parse the unittest summary, so the count below comes from its log (`Ran 825 tests`, `OK`, exit 0).

Tests: 825 passed (suite run this cycle)
