# Decision Audit Log: 00013-consolidate-pretooluse-dispatcher-v1

PRD: `00013-consolidate-pretooluse-dispatcher-v1.md`
Started: 2026-12-14T15:14:47Z
Completed: 2026-12-14T15:14:47Z
Autonomous: 10  |  Deferred: 1  |  Doubts: 0

### [autonomous] 2026-12-14T15:14:47Z

**Decision**: PRD and design doc both count 3 checks on PreToolUse[Edit|Write|MultiEdit], but hooks.json now registers 4 (block_invisible_unicode.py, added by PRD 00008 after 00013 was written).

**Choice**: dispatch.ROUTES mirrors the registered set, not the PRD's stale count: protect_config, block_suppression_markers, block_invisible_unicode, gateguard_fact_force. Dropping a registered check would silently disable a shipped policy and break the zero-behavior-change metric.

### [autonomous] 2026-12-14T15:14:47Z

**Decision**: Nine single-voice medium/low findings discarded (R2, R4, R7, R12, R14, R15, R16, R19, R22); one 2/3 finding deferred as a PRD-vs-task-contract conflict (R3, subprocess fallback timeout); eight consensus medium findings swept into the tail sweep (R1, R5, R6, R8, R9, R10, R11, R13)

**Choice**: discard 9, defer 1, sweep 8

**Rationale**: Cycle 1 converged: no critical or high finding, and the doubt-roster constraint gate certified. Single-voice medium/low rows are discarded per the gate's single-voice rule and recorded in the ledger; R3 contradicts the PRD's explicit no-per-check-timeout decision, so it is deferred rather than implemented; the eight multi-voice rows are swept by normal work tasks before finalize.

### [autonomous] 2026-12-14T15:14:47Z

**Decision**: Real PreToolUse envelopes always carry an identical `hookEventName: "PreToolUse"` (prefer_tools.py:145, gateguard_fact_force.py:713). `_merge_inner` warns "dropped hookSpecificOutput key 'hookEventName'" whenever any two envelopes meet, e.g. a loop-mode prefer_tools advisory plus a gateguard deny, even though the values are equal and nothing is lost. Skip the warning when `merged[key] == value`. The dispatch tests use stub envelopes without `hookEventName`, so this real shape is untested. Add a case that merges the real prefer_tools allow envelope with the gateguard deny envelope.

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-14T15:14:47Z

**Decision**: `_aggregate` takes a parallel optional names list solely to support tests that omit check identity. Carry each name with its result so collision messages always identify the check and result order cannot misattribute a warning; the `names=None` placeholder "a routed check" branch is reachable only from tests.

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-14T15:14:47Z

**Decision**: The required overlap test uses stub envelopes. It cannot catch a change to the actual `prefer_tools` advisory, gateguard denial, or their routing. Add a dispatcher subprocess test with both real checks, isolated gateguard state, and assertions for the final deny, fact list, and advisory.

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-14T15:14:47Z

**Decision**: The completeness assertion accepts registration under any event as evidence that a script is covered, and hedges with `or`: a PreToolUse check moved to PostToolUse, or a new PreToolUse script registered directly in hooks.json and bypassing the dispatcher, still satisfies it. Assert the exact three PreToolUse dispatcher registrations, check PreToolUse membership in `ROUTES`, and check `nag_sweep_fix.py` under PostToolUse separately.

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-14T15:14:47Z

**Decision**: The supplied base replay reports that `test_payload_reaches_main_through_read_input` passes against the pre-change code. Make the assertion require the payload to reach the callback through `capture_main`, and confirm the test fails when that transfer is removed.

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-14T15:14:47Z

**Decision**: The supplied base replay reports that `test_monitor_payload_gets_same_triple_as_bash_payload` passes against the pre-change code. Consolidate this comparison into the existing parity cases that assert the expected Monitor decision.

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-14T15:14:47Z

**Decision**: The supplied base replay reports that `test_run_fails_open_on_malformed_payloads_as_subprocess` passes against the pre-change code. Require both entry points to return the same explicit allow result for malformed fields.

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-14T15:14:47Z

**Decision**: The supplied base replay reports that `test_run_loop_advisory_envelope_bytes_match_subprocess` passes against the pre-change code. Fold its fixture into the real dispatcher overlap test or pin the full expected advisory independently.

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [deferred] 2026-12-14T15:14:47Z

**Decision**: The subprocess fallback omits the timeout required by its specific contract. A stalled child can consume the full matcher budget before later checks run.

**Choice**: deferred

**Rationale**: deferred by review-close
