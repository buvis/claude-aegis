---
prd: docs/dev/project-management/prds/wip/00013-consolidate-pretooluse-dispatcher-v1.md
review: 1
date: 2026-12-14
head_sha: e2c8b7e3f73db2a6ad42aebcef0ee5d0b1a98cd2
codex_thread_id: 01a2750c-4434-7910-ad19-c90fc9d7bb02
reviewers: alice,blake,bob
agents:
  alice: available
  blake: available
  bob: available
  carl: unavailable
dispatch_rows:
  bob: cc3cdfce
  carl: eb20154b
---

# Review: 00013-consolidate-pretooluse-dispatcher-v1

Diff range: `cb0c4bef2464bf68439c2bb2de92ca72fc34341c..e2c8b7e3f73db2a6ad42aebcef0ee5d0b1a98cd2`

codex_rung_guard: not fired

pack: ok

## Review Summary

Reviewed: 15 completed tasks
PRDs checked: 00013-consolidate-pretooluse-dispatcher-v1

### Agent Status

- Alice: ✅ Available (native Claude subagent, consensus lens)
- Blake: ✅ Available (native Claude subagent, blind/PRD-only lens)
- Bob: ✅ Available (codex, doubt lens + de-slop, rubric D1-D5)
- Carl: ⚠️ Unavailable: gemini-run backend copilot, model gemini-3.8-flash, exit 1 — "You have exceeded your monthly quota". One-off runtime failure, not the permanent exit-4 configuration failure, so Carl is not latched for the batch. Not retried: the stderr names monthly quota exhaustion, which an unchanged re-dispatch cannot clear.
- Eve: ⏸️ Disabled: resolved doubt reviewer is `codex` and no task was implemented by codex, so the codex doubt-roster guard did not fire.

Consensus engine: `legacy` (single Alice subagent).

## Consolidated Findings

| Ref | Consensus | Severity | Issue | File | Task | Found By |
|-----|-----------|----------|-------|------|------|----------|
| R1 | [2/3] | 🟡 | Real PreToolUse envelopes always carry an identical `hookEventName: "PreToolUse"` (prefer_tools.py:145, gateguard_fact_force.py:713). `_merge_inner` warns "dropped hookSpecificOutput key 'hookEventName'" whenever any two envelopes meet, e.g. a loop-mode prefer_tools advisory plus a gateguard deny, even though the values are equal and nothing is lost. Skip the warning when `merged[key] == value`. The dispatch tests use stub envelopes without `hookEventName`, so this real shape is untested. Add a case that merges the real prefer_tools allow envelope with the gateguard deny envelope. | hooks/dispatch.py:96 | 1 | ALICE, BLAKE |
| R2 | [1/3] | 🟡 | `_run_check` leaves `run` lookup and the subprocess fallback outside exception isolation. A launch or decoding error stops later checks and prevents aggregation of earlier denials. Use one `except Exception` boundary for import, lookup, and execution. Test that a fallback error preserves a sibling denial. | hooks/dispatch.py:60 | 2 | BOB |
| R3 | [2/3] | 🟡 | The subprocess fallback omits the timeout required by its specific contract. A stalled child can consume the full matcher budget before later checks run. Give the fallback a finite budget within the matcher deadline and test timeout isolation. | hooks/dispatch.py:47 | 2 | BOB, ALICE |
| R4 | [1/3] | 🟡 | Aggregation unpacks check results after the isolation boundary. A check that returns an invalid tuple can discard every sibling decision. Validate the result inside `_run_check` and test that an invalid result preserves a sibling denial. | hooks/dispatch.py:111 | 1 | BOB |
| R5 | [2/3] | 🟡 | The required overlap test uses stub envelopes. It cannot catch a change to the actual `prefer_tools` advisory, gateguard denial, or their routing. Add a dispatcher subprocess test with both real checks, isolated gateguard state, and assertions for the final deny, fact list, and advisory. | hooks/tests/test_dispatch.py:537 | general | BOB, BLAKE |
| R6 | [3/3] | 🟡 | The completeness assertion accepts registration under any event as evidence that a script is covered, and hedges with `or`: a PreToolUse check moved to PostToolUse, or a new PreToolUse script registered directly in hooks.json and bypassing the dispatcher, still satisfies it. Assert the exact three PreToolUse dispatcher registrations, check PreToolUse membership in `ROUTES`, and check `nag_sweep_fix.py` under PostToolUse separately. | hooks/tests/test_hooks_json.py:78 | 14 | BOB, BLAKE, mech-check |
| R7 | [1/3] | 🟡 | The parity tests compare `run()` with CLI wrappers that call the same `run()`. A shared capture regression can change both results equally. Keep the CLI comparison and pin representative legacy decisions and messages independently. | N/A | general | BOB |
| R8 | [2/3] | 🟡 | The supplied base replay reports that `test_payload_reaches_main_through_read_input` passes against the pre-change code. Make the assertion require the payload to reach the callback through `capture_main`, and confirm the test fails when that transfer is removed. | hooks/tests/test__common.py:174 | 3 | BOB, mech-check |
| R9 | [2/3] | 🟡 | The supplied base replay reports that `test_monitor_payload_gets_same_triple_as_bash_payload` passes against the pre-change code. Consolidate this comparison into the existing parity cases that assert the expected Monitor decision. | hooks/tests/test_block_poll_loops.py:237 | 7 | BOB, mech-check |
| R10 | [2/3] | 🟡 | The supplied base replay reports that `test_run_fails_open_on_malformed_payloads_as_subprocess` passes against the pre-change code. Require both entry points to return the same explicit allow result for malformed fields. | hooks/tests/test_gateguard_fact_force.py:732 | 9 | BOB, mech-check |
| R11 | [2/3] | 🟡 | The supplied base replay reports that `test_run_loop_advisory_envelope_bytes_match_subprocess` passes against the pre-change code. Fold its fixture into the real dispatcher overlap test or pin the full expected advisory independently. | hooks/tests/test_prefer_tools.py:686 | 6 | BOB, mech-check |
| R12 | [1/3] | 🟡 | `_PayloadStdin` duplicates the stream methods that `read_input()` needs. Use `io.StringIO` for the one-read JSON input and allocate the capture buffers before replacing `sys.stdin`. | hooks/_common.py:51 | 3 | BOB |
| R13 | [2/3] | 🟡 | `_aggregate` takes a parallel optional names list solely to support tests that omit check identity. Carry each name with its result so collision messages always identify the check and result order cannot misattribute a warning; the `names=None` placeholder "a routed check" branch is reachable only from tests. | hooks/dispatch.py:106 | 1 | BOB, ALICE |
| R14 | [1/3] | 🟡 | The dispatcher can emit a deny envelope on stdout and exit 2 with another denial on stderr. Run a Claude PreToolUse integration check with two benign fixture hooks, then with one dispatcher that combines their outputs. Compare the block decision and both messages that Claude delivers. (VERIFY bucket; not queued: command shape — the text names no single runnable command.) | hooks/dispatch.py:106 | 13 | BOB |
| R15 | [1/3] | 🟡 | The shared five-second matcher timeout can suppress all pending results when one in-process check stalls. The PRD explicitly adopts this shared timeout. The changelog should describe exception isolation precisely. | CHANGELOG.md:21 | 15 | BOB |
| R16 | [1/3] | 🟡 | `gateguard_fact_force.py` exceeds 800 lines. It already exceeded the limit before this PRD, which restricts the change to its entry point. Splitting the module belongs in separate work. | hooks/gateguard_fact_force.py:816 | 9 | BOB |
| R19 | [1/3] | ⚪ | Single-envelope output is re-serialised and gains a trailing newline. gateguard writes its deny JSON with `sys.stdout.write` and no newline; the dispatcher re-prints it with `print(json.dumps(...))`. The spec asks for "same message text", and the meaning is preserved, but it is not byte-identical to the standalone script. | hooks/dispatch.py:127 | 1 | BLAKE |
| R22 | [1/3] | ⚪ | Both the import-failure path and the crash path in `_run_check` fail open. A broken security check (`protect_config`, `block_force_push`, and so on) silently becomes an allow, with only a stderr traceback that exit 0 may hide from the operator. This matches the spec ("a raising check ... contributes exit 0"). It is a deliberate risk trade, not a defect. | hooks/dispatch.py:60 | 1 | BLAKE |

Rows R17, R18, R20 and R21 of the raw consolidation were merged into R3, R13, R6 and R5 respectively: they are the same defect in different words, and the merged rows carry the higher consensus. The five `[MECH]` lines of the context file's mechanical test-check blocks were absorbed into R6, R8, R9, R10 and R11.

## Alice

Three findings (one Medium, two Low), reproduced in the table above as R1, R3 (merged) and R13 (merged).

Checked and found sound: ROUTES matches the PRD and gateguard is routed under both Bash and Edit; each check's `run()` and `__main__` wrapper follow the contract and `main()` bodies are untouched; `capture_main` restores stdin, handles both exit conventions and lets ordinary exceptions propagate; isolation catches `Exception` only; deny beats allow in either order; hooks.json has one command per matcher; the `test_hooks_json` completeness rule reads `dispatch.ROUTES`; the CHANGELOG entry is present. Alice did not rerun the test suite, per instructions.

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

Five Low findings, reproduced above as R1 (merged), R19, R6 (merged), R5 (merged) and R22.

Verification summary: `hooks/hooks.json` has exactly 3 PreToolUse entries, each `python3 ${CLAUDE_PLUGIN_ROOT}/hooks/dispatch.py` with timeout 5 (the same value the folded entries had); the three matchers stay and PostToolUse `nag_sweep_fix` is untouched. `ROUTES` mirrors the pre-change hooks.json: Bash runs its six checks in the original order; `Edit|Write|MultiEdit` runs protect_config, block_suppression_markers, block_invisible_unicode and gateguard — block_invisible_unicode was already registered there, so the PRD's "three" undercounts and four is the correct parity; Monitor runs block_poll_loops only; an unrouted tool runs nothing and exits 0. All 9 routed checks expose `run(payload)` through `_common.capture_main` and keep a standalone `__main__`; `TestRunParity` classes exist for all 9. Live pipe-tests: `rm -rf` returned the gateguard deny envelope with the fact list; `cat foo` (loop env stripped) returned exit 2 with the prefer_tools message; `git push --force` returned exit 2 with the BLOCKED message; `ls -la` allowed silently. The CHANGELOG `[Unreleased]` entry names the 6-to-1 spawn reduction and the isolation guarantee. Blake did not rerun the suite.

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

Fifteen Medium findings across the FIX, VERIFY and KNOWN buckets, reproduced above as R2-R16.

FIX: R2, R3, R4, R5, R6, R7, R8, R9, R10, R11, R12, R13.
VERIFY: R14 (not queued: the text names no single runnable command; rubric D3 notwithstanding, the writer's command-shape rule refuses it).
KNOWN: R15 (shared five-second matcher timeout, adopted by the PRD), R16 (`gateguard_fact_force.py` over 800 lines, pre-existing and out of this PRD's scope).

Bob's consensus-rubric verdicts (R-set) disagree with Alice's on five rules. His `R1`, `R2`, `R9`, `R10` and `R13` fails are static-sandbox judgments: R13 is the pre-existing `gateguard_fact_force.py` size (his own KNOWN item calls it out of scope), and R1/R2/R9/R10 restate his Medium test-quality findings rather than naming a behavior defect. Alice, who read the same diff with the test gate in hand, passed all twelve. Recorded here for the audit trail; neither set is a Critical or High finding.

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
R13: fail

D1: pass
D2: pass
D3: pass
D4: pass
D5: pass

## Carl

Not run. gemini-run selected backend copilot, model gemini-3.8-flash, and the CLI exited 1 with "You have exceeded your monthly quota". No usable reviewer text was published; the pre-existing `-o` file from this cycle is empty and was not consolidated.

Verdict: 18 findings
Tests: 719 passed, 0 failed, 0 skipped (suite run this cycle, dev/bin/release-checks exit 0, unittest discover: Ran 719 tests, OK)
