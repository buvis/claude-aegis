---
prd: docs/dev/project-management/prds/wip/00003-exempt-autopilot-loop-from-style-hooks-v1.md
review: 2
date: 2026-12-13
head_sha: 7e0fb64332181b32ce4753f8a9c65befc025a082
codex_thread_id: 01a26fb1-d187-7560-aab5-6d98dbe50dc3
reviewers: alice,blake,bob,carl
agents:
  alice: available
  blake: available
  bob: available
  carl: available
dispatch_rows:
  bob: dd4e8eca
  carl: b883a456
---

# Review: 00003-exempt-autopilot-loop-from-style-hooks-v1

Diff range: `54dc328f8e88c119d6ec9ccd31d281bf2dd00a6d..7e0fb64332181b32ce4753f8a9c65befc025a082` (incremental — rework commits since cycle 1)

codex_rung_guard: not fired

## Review Summary

Reviewed: 6 completed tasks (3 original plan tasks, 3 `[D1]` rework tasks)
PRDs checked: 00003-exempt-autopilot-loop-from-style-hooks-v1.md

### Agent Status

- Alice: ✅ Available (Claude subagent, consensus lens, incremental)
- Blake: ✅ Available (Claude subagent, blind lens, PRD-only)
- Bob: ✅ Available (codex, doubt lens D1-D5 + de-slop, resumed cycle-1 thread)
- Carl: ✅ Available (gemini via copilot backend; read the diff and context in ranges, ran the hook suite itself)

Context pack: ok. Mechanical test checks: tautological-shape scan found none; the fail-first replay ran this cycle and reported four touched tests passing against the pre-change code (absorbed below as R10 and R11).

All four cycle-1 🟠/🟡 rework items (cycle-1 R1-R6) were verified resolved by Alice; Carl found no issues at all; Bob and Alice independently raised the same new Python 3.11 API problem.

## Consolidated Findings

| Ref | Consensus | Severity | Issue | File | Task | Found By |
|-----|-----------|----------|-------|------|------|----------|
| R1 | [2/4] | 🟠 | `self.enterContext(...)` needs Python 3.11 or later, but the repo declares a Python 3.10+ floor (`hooks/_common.py:3`). On 3.10 every row of the fixture test would raise AttributeError. Use `tempfile.TemporaryDirectory()` as a `with` block inside the helper or per-row, or `self.addCleanup(td.cleanup)` after `td = TemporaryDirectory()`. | hooks/tests/test_loop_fixtures.py:120 | 5 | ALICE, BOB |
| R2 | [1/4] | 🟡 | The interactive matrix pins prefer_tools text, but GateGuard still checks only selected JSON fields and ignores stderr. Text-mode capture also normalizes line endings. Task 3 requires fixed pre-change exit codes, stdout bytes, and stderr bytes for all 14 rows. | hooks/tests/test_loop_fixtures.py:140 | 3 | BOB |
| R3 | [1/4] | 🟡 | The cycle-2 replay confirms that the fixture matrix and all three touched advisory tests pass with the cycle-1 hook. That hook tells the model the command was blocked. The assertions accept the old wording even after the production fix. | N/A | general | BOB |
| R4 | [1/4] | ⚪ | `_temp_state_dir` assigns `d` and returns it on the next line. Return the `enterContext` result directly, or fold this into the fix above. | hooks/tests/test_loop_fixtures.py:120 | 5 | ALICE |
| R5 | [1/4] | ⚪ | A free-floating comment documents two tests that were removed. It is noise, so delete it. | hooks/tests/test_prefer_tools.py:273 | 6 | ALICE |
| R6 | [1/4] | ⚪ | Docs not updated for loop mode: rules/tools.md:3 and README.md:13 still describe prefer_tools.py as always blocking. The spec requires only a CHANGELOG entry, so this is optional. | README.md | general | BLAKE |
| R7 | [1/4] | ⚪ | Loop mode reports only the first denied binary in a multi-segment command, for example `grep x \| head`. The spec asks for one advisory line, so this matches. | hooks/prefer_tools.py:120 | general | BLAKE |
| R8 | [1/4] | ⚪ | The comment says `TestAllows.test_allows_rg` covers the env-absent case, but that test inherits `_AUTOPILOT_LOOP` from the runner. Removing the explicit case lost deterministic env-absent coverage for an unmatched command. | hooks/tests/test_prefer_tools.py:273 | 6 | BOB |
| R9 | [1/4] | ⚪ | Both dispatch logs repeat a review-resume event and record two successful completions with different timestamps for each of the same two dispatch IDs. The records give conflicting durations for those dispatches. | docs/dev/project-management/autopilot/dispatch-metrics.jsonl:29 | general | BOB |
| R10 | [1/4] | 🟡 | 1 touched test passes against the pre-change code: test_loop_fixtures_verdicts | hooks/tests/test_loop_fixtures.py | general | mech-check |
| R11 | [1/4] | 🟡 | 3 touched tests pass against the pre-change code: test_loop_env_set_empty_string_allows_every_deny_fixture_with_envelope, test_loop_env_set_nonempty_allows_every_deny_fixture_with_envelope, test_loop_env_values_both_produce_nonempty_distinct_advisories | hooks/tests/test_prefer_tools.py | general | mech-check |

## Alice

Consensus lens, implementation-aware, incremental. Alice verified every cycle-1 finding she was handed: cycle-1 R1 (tautological env-absent leg) resolved by hardcoded DENY targets and fixed exit code / stdout / stderr assertions for the prefer_tools rows; cycle-1 R2 (advisory text) resolved by the contract's one-line `Loop mode: allowed bash ...` advisory; cycle-1 R3 (distinct-advisories test) resolved with assertions on the matched binary and inequality; cycle-1 R4 (duplicate tests) resolved by a shared helper; cycle-1 R5 (contract symbols) resolved — `_AUTOPILOT_LOOP_ENV`, `_loop_advisory`, `allow_with_advisory` (NoReturn) present and `loop_mode` computed once before the segment loop; cycle-1 R6 (silent temp cleanup) resolved in intent via `TemporaryDirectory`, with the Python-floor side effect she raises as R1 here. She ran the two touched test modules (33 tests, unittest) — all passed; she did not run the full suite. She judged the fail-first replay result expected, since the base revision already carried the inline loop exemption and this cycle is a behaviour-preserving refactor plus test tightening.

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

Blind lens, PRD-only. Blake located the code himself and confirmed: the env test is `"_AUTOPILOT_LOOP" in os.environ`, so an empty string counts as set; the envelope prints the exact `hookSpecificOutput` JSON with `permissionDecision: allow` and exits 0, and the advisory is a single line; matching logic is unchanged and only the verdict branches; interactive mode still calls `_common.block` with the same message and exit 2; gateguard carries no loop exemption and fixture rows 12-14 still deny in loop mode; all 14 spec rows are present, gateguard rows get a fresh temp `GATEGUARD_STATE_DIR` and a unique `session_id` per run, and the env-absent runs for rows 1-11 pin stderr against a fixed literal rather than a rerun; the existing deny tests drop `_AUTOPILOT_LOOP`; the CHANGELOG entry is under `[Unreleased]` / `### Changed` prefixed `**aegis**:`. He ran three test modules (34 tests, all OK) and did not run the full suite. He raised only two low-severity observations (R6, R7).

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

Doubt lens (D1-D5 + de-slop), codex, static-only sandbox, resumed his cycle-1 thread. He raised R1, R2, R3, R8 and R9.

FIX:
- Python 3.10 fixture failure — hooks/tests/test_loop_fixtures.py:117 — Use `TemporaryDirectory()` with a `with` block around each GateGuard subprocess so cleanup failures remain visible.
- Incomplete interactive baselines — hooks/tests/test_loop_fixtures.py:140 — Capture raw output and assert fixed pre-change exit codes, stdout, and stderr for all 14 rows. Keep `LOOP_FIXTURES` as the specified four-field table and store baseline data separately.
- Advisory assertions accept the cycle-1 denial wording — hooks/tests/test_prefer_tools.py:199 — Assert the expected allow advisory for both env values and for each prefer_tools row in `hooks/tests/test_loop_fixtures.py:123`. Fold the distinct-advisories test into those assertions.
- Env-absent `rg` coverage depends on the runner — hooks/tests/test_prefer_tools.py:118 — Pass `NO_LOOP_ENV` to `test_allows_rg` and remove the explanatory comment.
- Duplicate dispatch events — docs/dev/project-management/autopilot/dispatch-metrics.jsonl:29 — Reconcile the completion timestamps against the dispatch records and keep one resume event and one completion per dispatch ID in both copies.

VERIFY:
- (none)

KNOWN:
- (none)

R1: fail
R2: fail
R3: pass
R4: fail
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

Frontend & design specialist, gemini on the copilot backend. This cycle his sandbox allowed repo access: he read the diff and the review context in ranges, read the engram pack and CHANGELOG.md, ran `python3 -m unittest discover -s hooks/tests`, ran the two changed test modules, and checked `git status`. He reported no issues.

`[CARL] ✅ No issues found`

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

Verdict: 11 findings
Tests: 248 passed, 0 failed, 0 skipped (suite run this cycle, `dev/bin/release-checks` exit 0, unittest summary "Ran 248 tests ... OK"; the counts parser does not read unittest's summary form, so the numbers are read from the gate log)
