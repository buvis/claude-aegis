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

## PRD 00006-fix-prefer-tools-stream-false-positives-v1

### Task 1: Implement stream-aware head/tail verdicts and grep pipe message in prefer_tools.py

- (Tess) The message for the `cmd | tail -20 file.log` deny was not pinned by the task; asserted only that stderr contains `Read` and `tail`, matching the existing file-case wording, rather than inventing a new message string.
- (Tess) Read "each flag form after `|`" as covering `head` as well as `tail`; added `head` versions of every flag form and a matching `cmd | head -5 file.log` deny case.
- (Tess) Read "allow" as exit 0 with empty stdout even in loop mode, so a stream `tail` that is allowed must not produce the loop advisory envelope.
- (Tess) Added extra adversarial cases not named in the task: `tail -100 file.log | rg x` (a file `tail` at the start of a pipe still denies) and `git log | grep fix` (a second command in front of `grep`).
- (Ivan) A quoted digit-only count (`-n "20"`) counts as a count operand, not a file operand, to satisfy `test_allows_quoted_numeric_count_after_pipe`.
- (Ivan) A trailing `)` is stripped from a segment before its tokens are checked for flags, to handle a stream tail nested inside a command substitution, e.g. `x=$(cargo test | tail -5)`.
- (Ivan) The existing `SEGMENT_RE` pattern is reused directly inside the new `_WALK_RE` walker rather than introducing a separate `_SEGMENT_SPLIT_RE` constant the design sketched.
- (Ivan) The grep pipe-position message swap is inlined in `main()` rather than factored into a separate `_deny_reason` helper, since it has exactly one call site.

### Task 4 ([D1] hooks/prefer_tools.py — decision-gate rework)

- (Tess) For the xargs finding's `find . -name x | xargs head -3` example, substituted `ls | xargs head -3` as the producer: `find` is itself a denied binary, so the literal example would already deny on its first segment and the new test couldn't pin the xargs-laundering behavior specifically.
- (Tess) Treated "two distinct trigger commands denied, one wrapper-level near-miss allowed" per new test class as sufficient DEVON-proofing, matching the existing file's density, given the small well-scoped task and rule 9 (simplicity first).
- (Ivan, initial) Assumed a wrapper flag's value is quoted-or-absent (skip exactly one token when quoted) for `sudo -u "a b"`, rather than a full per-wrapper flags-with-values table, since only that one case is exercised by the tests.
- (Ivan, initial) Duplicated the subshell/env-assignment peeling logic between `_peel` and a new `_wrapped_by_xargs` helper rather than widening `_peel`'s return signature, to keep the diff surgical; Pat's review flagged this (LOW) and the retry fixed it by having `_peel` return the peeled wrapper tokens directly.
- (Ivan, retry) For the bare two-token redirect form (`>`/`>>` followed by a separate target token), treated the target as consumed by the redirect and continued scanning past it, per the retry instruction's explicit wording.
