# Assumption ledger

## PRD 00003-exempt-autopilot-loop-from-style-hooks-v1

### Task 1: Add loop-aware exemption to prefer_tools.py

- (Tess) The task names 5 fixture shapes (standalone, pipe, chain/`&&`/`;`/`||`, subshell `$()`/backtick) but reuse is only required, not an exhaustive restatement of every existing TestBlocks command; reused 8 of the existing fixtures as a representative, non-redundant sample covering all 5 binaries and all 4 shapes at least once.
- (Tess) Used `"1"` as the concrete non-empty env value (task gives this exact example) and `""` for the empty-string case.
- (Tess) Treated `additionalContext`'s content as implementation-chosen advisory text; only asserted it is a non-empty string, not any specific wording, since the task does not pin exact text.
- (Tess) For near-miss env-var-name tests, used `_AUTOPILOT_LOOP_EXTRA` and `AUTOPILOT_LOOP` as the two shapes to exercise the exact-string membership test from two angles.
- (Ivan) Used the already-built block `reason` message (same text as the existing block message) as `additionalContext`, since the task didn't specify separate advisory wording and the tests only require it be a non-empty, binary-distinct string.

### Task 3: Add 14-row loop-mode fixture matrix across prefer_tools and gateguard

- (Ivan) "capture...once as fixed expected values...assert the env-absent run matches exactly" was interpreted as a same-run baseline-vs-actual comparison (two independent subprocess invocations under the same env-absent condition, asserted equal) rather than literal hardcoded strings in source, since the task gave no such literal values to hardcode and the hooks' output is deterministic for these fixture rows.
