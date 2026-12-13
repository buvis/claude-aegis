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

## PRD 00004-close-gateguard-bash-bypasses-v1

### Task 2: Implement eval payload recursion in _is_destructive

- (Tess) Deny cases assert the reason contains "rollback", matching the existing destructive-bash tests, not the "Destructive command detected" line.
- (Tess) The near-miss allow case `eval "git checkout feature"` is a choice to pair with the deny case, not from the spec.
- (Tess) The deep-nest test uses an `eval "..."` wrapper per layer, with the same escaping as the existing `bash -c` nesting test.
- (Tess) Devon-proof six-lens checks were applied only in the form that fits these behaviors; no separate tests were added for lenses the spec does not name (e.g. error surfacing, dependency plumbing).
- (Ivan) `eval` arguments are joined with single spaces before the recursive check, matching shell word-joining for these tests.

### Task 3: Add find -delete fragment to DESTRUCTIVE_BASH

- (Tess) The deny reason for find-delete uses the same "Destructive command detected"/"rollback" message shape as the other DESTRUCTIVE_BASH-family deny tests, since the task gave no separate message spec for this fragment.

### Task 4: Add GATEGUARD_BASH_EXTRA_DESTRUCTIVE operator env knob

- (Tess) The warning message format is exactly `[gateguard] invalid GATEGUARD_BASH_EXTRA_DESTRUCTIVE:` as a stderr line prefix, per the task's literal wording; asserted only via `startswith`, no inferred suffix content.
- (Tess) `None` means "pop the var from env" (unset sentinel); empty string `""` is tested as a distinct, separate case, since the task explicitly distinguishes "unset or empty string" as two values that must both have no effect.
- (Tess) Added one near-miss case (`terraform plan` against the `terraform\s+destroy` pattern) and one regression case (built-in destructive detection still works when the extra regex is invalid) beyond the literal spec list, as direct applications of the DEVON-PROOF rubric rather than new scope.
