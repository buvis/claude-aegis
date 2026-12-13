---
prd: docs/dev/project-management/prds/wip/00003-exempt-autopilot-loop-from-style-hooks-v1.md
review: 1
date: 2026-12-13
head_sha: 54dc328f8e88c119d6ec9ccd31d281bf2dd00a6d
codex_thread_id: 01a26fb1-d187-7560-aab5-6d98dbe50dc3
reviewers: alice,blake,bob,carl
agents:
  alice: available
  blake: available
  bob: available
  carl: available
dispatch_rows:
  bob: 55af53ec
  carl: 9a01b745
---

# Review: 00003-exempt-autopilot-loop-from-style-hooks-v1

Diff range: `392a9eb7e00f859ad96855427c168eb9bfc910f2..54dc328f8e88c119d6ec9ccd31d281bf2dd00a6d`

codex_rung_guard: not fired

## Review Summary

Reviewed: 3 completed tasks
PRDs checked: 00003-exempt-autopilot-loop-from-style-hooks-v1.md

### Agent Status

- Alice: ✅ Available (Claude subagent, consensus lens)
- Blake: ✅ Available (Claude subagent, blind lens, PRD-only)
- Bob: ✅ Available (codex, doubt lens D1-D5 + de-slop)
- Carl: ✅ Available (gemini via copilot backend; could not read repo files directly — permission denied in its sandbox — so its review rests on the inlined context, diff and PRD)

Context pack: ok. Mechanical test checks: 35 test functions scanned in 2 test files, zero tautological shapes found. Fail-first replay: skipped (the runner's interpreter lacked pytest) — recorded below as R11.

## Consolidated Findings

| Ref | Consensus | Severity | Issue | File | Task | Found By |
|-----|-----------|----------|-------|------|------|----------|
| R1 | [4/4] | 🟠 | The env-absent leg of test_loop_fixtures_verdicts is tautological. It compares two independent runs of the same current code (r_expected against r_actual) and never pins the pre-change bytes. The task and the design doc both required fixed expected exit code, stdout and stderr captured from the pre-change hooks. A change to the interactive deny text or exit code would pass both runs identically, so this leg cannot catch a regression to interactive behavior. The only fixed checks are returncode 2 (prefer_tools rows) and a deny shape (gateguard rows). Hardcode the expected stderr text and exit code per row, or at least pin each row's full stderr/stdout. | hooks/tests/test_loop_fixtures.py:402 | 3 | ALICE, BLAKE, BOB, CARL |
| R2 | [4/4] | 🟠 | The loop advisory does not match the PRD or the design contract. The PRD asks for a "<one-line advisory>". The code reuses the multi-line block reason (it contains "\n") as additionalContext. That text says "Blocked bash `grep`. ..." inside an envelope with permissionDecision "allow". The model is told a command was blocked when it was allowed, which invites the apology/retry turn this PRD exists to remove. The contract specified `_loop_advisory(first)` returning "Loop mode: allowed bash `{first}` (would be blocked interactively). {target}". | hooks/prefer_tools.py:99 | 1 | ALICE, BLAKE, BOB, CARL |
| R3 | [3/4] | 🟡 | test_loop_env_values_both_produce_nonempty_distinct_advisories asserts only that both advisories are non-empty. Its name and comment promise distinct, per-binary advisories, but there is no assertNotEqual, and nothing checks that the advisory names the matched binary or is non-constant. A hardcoded advisory string would pass. Add an assertion that the advisory contains the matched binary (`cat` or `grep`) and that the two differ. | hooks/tests/test_prefer_tools.py:650 | 1 | ALICE, BOB, CARL |
| R4 | [3/4] | 🟡 | test_loop_env_absent_denies_exactly_as_without_the_feature duplicates TestBlocks.test_blocks_bare_cat. test_non_denied_command_allowed_with_loop_env_absent duplicates TestAllows.test_allows_rg. The `value` argument in the first two TestLoopExemption tests is also copy-pasted (empty-string and non-empty bodies are identical apart from env), so one parametrized helper would remove about 15 lines. | hooks/tests/test_prefer_tools.py:670 | 1 | ALICE, BOB, CARL |
| R5 | [2/4] | 🟡 | The contract symbols are missing. There is no `_AUTOPILOT_LOOP_ENV` constant, `_loop_advisory`, `allow_with_advisory` (NoReturn), and no `loop_mode` computed once before the segment loop. The literal check sits inline in the deny branch, and the envelope is printed, then `allow()` is called. Behavior is equivalent, but the design chose named helpers so the fixtures have one place to point at, and the task said "verbatim". The inline block is also 12 lines of nesting inside main(). Extract `allow_with_advisory` and `_loop_advisory` as specified, which also fixes the advisory text. | hooks/prefer_tools.py:105 | 1 | ALICE, CARL |
| R6 | [2/4] | 🟡 | Temporary state cleanup silently ignores filesystem errors. Use the standard temporary-directory context manager to keep cleanup failures visible. | hooks/tests/test_loop_fixtures.py:78 | 3 | BOB, CARL |
| R7 | [1/4] | 🟡 | The loop-mode tests never assert the advisory's content or that it is one line, so the PRD "one-line advisory" requirement is unpinned. A multi-line advisory (R2) passes every test. | hooks/tests/test_prefer_tools.py:619 | 1 | ALICE |
| R8 | [1/4] | 🟡 | The supplied suite exited 0. The design also requires a live Autopilot check that the active hook allows the command and Claude Code delivers the advisory as a system reminder. The review record has no result for that check. (not queued: command shape — the check needs live-session observation, not one runnable command) | hooks/prefer_tools.py:105 | 1 | BOB |
| R9 | [1/4] | ⚪ | The fixture test runs its env-present and env-absent legs sequentially inside one subTest loop with five subprocess calls per prefer_tools row and a 5s timeout each. The runtime is fine at about 0.7s today, but the design doc's real-chain dogfood check (advisory arriving as a system-reminder in the live loop session) has no recorded evidence in the assumptions or capsule. | docs/dev/project-management/meta/assumptions.md:1 | general | ALICE |
| R10 | [1/4] | ⚪ | When several segments match, only the first matching segment produces an advisory. The advisory then ends the hook with `allow()`. This is consistent with the spec's "one advisory" but is not checked by a test. | hooks/prefer_tools.py:105 | 1 | BLAKE |
| R11 | [1/4] | ⚪ | The supplied fail-first replay produced no results because its interpreter lacked pytest. | hooks/tests/test_prefer_tools.py:199 | general | BOB |

## Alice

Consensus lens, implementation-aware. Alice ran `test_prefer_tools.py` (34 tests) and `test_loop_fixtures.py` (1 test) under unittest; both passed. She raised R1, R2, R5, R3, R7, R4 and R9.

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

## Blake

Blind lens, PRD-only. Blake located the code himself and verified: the env check uses `"_AUTOPILOT_LOOP" in os.environ` so an empty string counts as set; the loop envelope matches the spec with exit 0; the interactive path still blocks with exit 2 and the same message; gateguard is unchanged and rows 12-14 still deny in loop mode; `LOOP_FIXTURES` carries the 14 rows with a fresh `GATEGUARD_STATE_DIR` and a unique `session_id` per run; the existing deny tests strip `_AUTOPILOT_LOOP`; the CHANGELOG entry is present under `### Changed` prefixed `**aegis**:`. He raised R2 (as the advisory not being one line), R1 and R10. He did not rerun the full suite.

B1: fail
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

Doubt lens (D1-D5 + de-slop), codex, static-only sandbox. He raised R2, R1, R3, R4, R6, R8 and R11.

FIX:
- Wrong advisory text — hooks/prefer_tools.py:105 — Use the specified `_loop_advisory` and `allow_with_advisory` helpers, check the loop flag before scanning, and assert the exact one-line advisory in the tests.
- Interactive baseline comes from the revised hook — hooks/tests/test_loop_fixtures.py:102 — Capture fixed exit codes and raw output bytes from the pre-change revision for all 14 rows, then compare one interactive run per row against those values.
- Distinct-advisories test accepts identical messages — hooks/tests/test_prefer_tools.py:230 — Check each command's expected advisory in the fixture test and remove the redundant test.
- Duplicate loop-value tests — hooks/tests/test_prefer_tools.py:199 — Run the same assertions in subtests for `"1"` and `""`.
- Cleanup suppresses errors — hooks/tests/test_loop_fixtures.py:78 — Scope each GateGuard subprocess to a `TemporaryDirectory()` with default cleanup.

VERIFY:
- Live advisory delivery — In an Autopilot session using the reviewed hook revision, run `grep foo .` as a Bash tool call. Confirm the hook allows it and the matching one-line advisory appears in the system-reminder stream. (not queued: command shape — needs live-session observation, not one runnable command)
- Fail-first evidence — Run the non-empty and empty loop tests against the base hooks at `392a9eb7e00f` with pytest available. Confirm both fail on the loop-allow expectation. (not queued: command shape — names no single runnable command line)

KNOWN:
- (none)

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

## Carl

Frontend & design specialist, gemini on the copilot backend. His sandbox denied direct reads of `hooks/prefer_tools.py` and every `git` invocation, so his review rests on the inlined review context, diff and PRD. He raised R2, R1, R3, R6, R4 and a low-severity note that the loop env lookup is evaluated inside the segment loop rather than once before scanning (folded into R5).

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

Verdict: 11 findings
Tests: 250 passed, 0 failed, 0 skipped (suite run this cycle, `dev/bin/release-checks` exit 0, unittest summary "Ran 250 tests ... OK"; the counts parser does not read unittest's summary form, so the numbers are read from the gate log)
