---
prd: docs/dev/project-management/prds/wip/00004-close-gateguard-bash-bypasses-v1.md
review: 1
date: 2026-12-13
head_sha: 4212a02785c476688b0567b1b260ec5eb3198c21
codex_thread_id: 01a27017-de2f-7c93-bd36-eb6560df56dc
reviewers: alice,blake,bob,carl
agents:
  alice: available
  blake: available
  bob: available
  carl: available
dispatch_rows:
  bob: 23a42337
  carl: 141d90b5
---

# Review: 00004-close-gateguard-bash-bypasses-v1

Diff range: `0bbc3e582864cfefe427e315b59f8b0e1b8baf74..4212a02785c476688b0567b1b260ec5eb3198c21`

codex_rung_guard: not fired

## Review Summary

Reviewed: 5 completed tasks
PRDs checked: 00004-close-gateguard-bash-bypasses-v1.md

### Agent Status

- Alice: ✅ Available (Claude subagent, consensus lens)
- Blake: ✅ Available (Claude subagent, blind lens, PRD-only)
- Bob: ✅ Available (codex, doubt lens + de-slop, thread 01a27017)
- Carl: ✅ Available (gemini via copilot backend, UI/design lens)

Notes:

- Context pack: ok.
- Mechanical test checks: 104 test functions scanned across 4 test files, no `[MECH]` tautological-shape findings. Fail-first replay skipped: this project runs `unittest`, not pytest, so no `--replay-cmd` was passed.
- Ledger: none (cycle 1), so `consolidate_findings.py` ran without `--ledger`/`--ledger-dismiss`.
- Consolidation merged R1's citations after suffix stripping (`hooks/gateguard_fact_force.py:165` ~ `:175`).
- **Consolidation under-merged four defects, and the decision gate re-judged them as matched** (matching on issue text plus file is the gate's judgment call). `consolidate_findings.py` folds paraphrases only when wording is close enough, so the following pairs/trios came through as separate single-voice rows; their Consensus cells below are corrected to the real voice count, and the correction is recorded here rather than applied silently:
  - R1 + R2 — path-qualified / quoted `git` escaping discard gating (Alice, Carl, Bob).
  - R3 + R16 + R17 — design doc describes a tokenizer contract the implementation does not ship (Alice, Bob, Carl) — three voices.
  - R4 + R13 — the deep-`eval` test cannot fail as written (Alice, Bob) — two voices.
  - R5 + R14 — the mixed-family spot check duplicates existing fixtures (Alice, Bob) — two voices.
  - R8 + R9 — the `eval` re-join loses quoting and can produce a false denial on a benign quoted search (Blake, Bob) — two voices.
- Bob's VERIFY bucket item (README coverage check) names search terms but no exact runnable command, so it was **not queued** (not queued: no exact command); it stays an ordinary finding as R24. No `checks-1.json` was written this cycle.

## Consolidated Findings

| Ref | Consensus | Severity | Issue | File | Task | Found By |
|-----|-----------|----------|-------|------|------|----------|
| R1 | [2/4] | 🟠 | `_is_git_discard` matches the git token with `tokens[i] != "git"`, so `/usr/bin/git checkout -f` is allowed (confirmed: `_is_destructive` returns False). The contract is token-based, with `os.path.basename(tok) == "git"` and posix quote handling, and the shell-`-c` loop in the same function already uses `basename`. The quote-stripped `str.split()` approach also lets `git "checkout" -f` and `git checkout "-f"` through, because `_strip_quoted` deletes the quoted operand. Fix: build the tokens with `shlex`, using the contract's `_punctuation_aware_tokens` and `_has_discard_checkout_or_switch` (shlex with `punctuation_chars=";&\|"`), and match git by basename. Call it before the stripped-text fallback, as the contract says. | hooks/gateguard_fact_force.py:165 | 1 | ALICE, CARL |
| R2 | [1/4] | 🟠 | FIX — Git discard detection drops individually quoted arguments and misses path-qualified Git. `_strip_quoted()` removes valid shell words before the scan, and the scan requires a literal `git` token. This leaves working-tree discard forms ungated and violates the Task 1 tokenizer contract. | hooks/gateguard_fact_force.py:165 | 1 | BOB |
| R3 | [3/4] | 🟡 | The implementation does not follow the task 1 contract. `_punctuation_aware_tokens`, `_is_shell_separator`, `_has_discard_checkout_or_switch`, `_GIT_DISCARD_BUNDLE_CHARS` and `_SHELL_PUNCTUATION_CHARS` do not exist. A `_is_git_discard`/`_SEGMENT_SPLIT_RE`/`_DISCARD_ARGS` regex-and-split variant runs on `_strip_quoted` output instead, and the design doc still describes the contract version. Either restore the contract or update the design doc. | hooks/gateguard_fact_force.py:161 | 1 | ALICE, BOB, CARL |
| R4 | [2/4] | 🟡 | `test_deeply_nested_eval_does_not_crash` passes against the pre-change code, because `eval` was simply not recursed into. It asserts only exit 0 and empty stderr, so it cannot fail on the new eval recursion. Build the 8-layer eval around `rm -rf /` and also assert a deny envelope, which fails against the old code and still guards against a crash. | hooks/tests/test_gateguard_fact_force_eval.py:38 | 2 | ALICE, BOB |
| R5 | [2/4] | 🟡 | `test_mixed_destructive_family_spot_check` repeats the eval and find deny and allow cases already asserted in `test_eval_destructive_payload_denies`, `test_eval_benign_payload_allows`, `test_find_delete_denies` and `test_find_without_delete_allows`. It also lives in the find test file even though it covers eval. Delete it. | hooks/tests/test_gateguard_fact_force_find.py:42 | 3 | ALICE, BOB |
| R6 | [1/4] | 🟡 | There is no test for `\n` as a segment separator in `_SEGMENT_SPLIT_RE`, nor for a path-qualified or quoted `git` form. The first bypass above is therefore unpinned. Add `git checkout feature\nls -f` (allow) and `/usr/bin/git checkout -f` (deny) cases to the checkout tests. | hooks/tests/test_gateguard_fact_force.py:589 | 1 | ALICE |
| R7 | [1/4] | 🟡 | `_is_destructive` has no recursion bound, so a long `eval eval eval ...` chain crashes the hook. A 2000-token `eval` chain raised `RecursionError` when I called `_is_destructive` directly. `main()` has no guard, so the real hook would exit non-zero with a traceback. The module docstring says "Exit code is always 0", and the PRD says to bound eval recursion like the `-c` recursion and to assert exit 0 on deep nesting. The only nesting test uses 8 layers. `bash -c` nesting is unbounded in the same way. | hooks/gateguard_fact_force.py:150 | Phase 1 eval | BLAKE |
| R8 | [2/4] | 🟡 | `eval` with an unquoted multi-word payload is re-joined without its original quoting, so a quoted search pattern becomes a false positive. `eval grep "rm -rf" x` returned True (deny) after `shlex.split` and `" ".join`. The PRD mandates the join, so this follows the spec, but it weakens the "quoted-search exemption must keep working" goal for the `eval` shape. | hooks/gateguard_fact_force.py:151 | Phase 1 eval | BLAKE, BOB |
| R9 | [2/4] | 🟡 | FIX — The `eval` branch treats an argument named `eval` as a command. An ordinary search with separate quoted patterns for `eval` and a destructive command can trigger a false denial when the recursive scan joins those patterns into shell text. | hooks/gateguard_fact_force.py:149 | 2 | BLAKE, BOB |
| R10 | [1/4] | 🟡 | FIX — The `find` regex can confuse an option operand with a deletion action. In `find . -name -delete`, `-delete` is the name pattern, so the read-only search should allow. | hooks/gateguard_fact_force.py:52 | 3 | BOB |
| R11 | [1/4] | 🟡 | FIX — Regex compilation can raise `OverflowError` for an oversized repetition count or `RecursionError` during parsing. The handler catches only `re.error`, so these invalid settings escape the one-warning fail-open path. | hooks/gateguard_fact_force.py:82 | 4 | BOB |
| R12 | [1/4] | 🟡 | FIX — The operator-pattern suite omits the required mixed shell-and-`eval` warning test. It also leaves case-insensitive matching and the quoted-search exemption unpinned. | hooks/tests/test_gateguard_fact_force_extra.py:60 | 4 | BOB |
| R13 | [2/4] | 🟡 | FIX — The new deep-`eval` test checks only exit status and stderr. A hook that ignores the payload satisfies both assertions. The fixture already contains a destructive command, so assert the deny envelope as well. | hooks/tests/test_gateguard_fact_force_eval.py:38 | 2 | ALICE, BOB |
| R14 | [2/4] | 🟡 | FIX — The find suite's mixed-family spot check repeats fixtures already asserted in the eval and find suites. Delete the duplicate test and keep the focused assertions. | hooks/tests/test_gateguard_fact_force_find.py:42 | 3 | ALICE, BOB |
| R15 | [1/4] | 🟡 | FIX — The cache helper docstring repeats the PRD rationale and gives a recursion count unrelated to the helper's contract. Reduce it to the process lifetime, fail-open behavior, and single-warning guarantee. | hooks/gateguard_fact_force.py:61 | 4 | BOB |
| R16 | [3/4] | 🟡 | FIX — The design describes a tokenizer and helper names absent from the implementation, then claims direct tokenizer tests that the diff does not contain. Update the design after the checkout fix to describe the shipped code and actual test entry points. | docs/dev/project-management/designs/00004-close-gateguard-bash-bypasses-v1-design.md:59 | 1 | ALICE, BOB, CARL |
| R17 | [3/4] | 🟡 | Design doc interfaces and contracts drift from shipped implementation: documents _has_discard_checkout_or_switch and _punctuation_aware_tokens instead of _is_git_discard | docs/dev/project-management/designs/00004-close-gateguard-bash-bypasses-v1-design.md:100 | 1 | ALICE, BOB, CARL |
| R18 | [1/4] | ⚪ | Only one blank line separates the end of `_is_git_discard` from `CLAUDE_SETTINGS_PATH`, where PEP 8 and the file's own style use two. The `_SEGMENT_SPLIT_RE` and `_DISCARD_ARGS` constants sit between functions, after their first use site, instead of with the other module constants near the top. | hooks/gateguard_fact_force.py:185 | 1 | ALICE |
| R19 | [1/4] | ⚪ | The PRD says to compile the env var "at the top of `_is_destructive`". The code compiles it after the token loop, via a memoized helper (`_extra_destructive_pattern`). Behavior is the same, because recursion re-enters the function and the cache gives exactly one warning, so this is only a placement difference. | hooks/gateguard_fact_force.py:155 | Phase 1 knob | BLAKE |
| R20 | [1/4] | ⚪ | The PRD asks for the "compile-once-per-process vs upstream memoization" divergence to be documented in the module docstring. It is documented only in the helper's docstring. The module docstring never mentions `GATEGUARD_BASH_EXTRA_DESTRUCTIVE`. | hooks/gateguard_fact_force.py:1 | Phase 1 knob | BLAKE |
| R21 | [1/4] | ⚪ | The new tests are in three sibling files, not in `test_gateguard_fact_force.py` as the PRD's structure section says. The files are `test_gateguard_fact_force_eval.py`, `_find.py` and `_extra.py`. The checkout and switch tests are in the main file. The coverage matches the spec, so this is a layout deviation only. | hooks/tests/test_gateguard_fact_force_eval.py:1 | general | BLAKE |
| R22 | [1/4] | ⚪ | `git -C <dir> checkout -f` is not detected. `_is_git_discard` requires `sub` to be the token right after `git`. This is a known class of bypass and the PRD caps the bypass hunt, so I count it as out of scope and note it for visibility. | hooks/gateguard_fact_force.py:176 | Phase 0 | BLAKE |
| R23 | [1/4] | ⚪ | The checkout and switch detection is extra code beyond the PRD's stated "token loop inside `_is_destructive`". It adds `_is_git_discard`, `_SEGMENT_SPLIT_RE` and `_DISCARD_ARGS`, and it splits segments on separators. This segment-awareness is not in the PRD, and the code is correct for it. I found no spec violation. | hooks/gateguard_fact_force.py:161 | Phase 0 | BLAKE |
| R24 | [1/4] | ⚪ | VERIFY — The diff establishes the changelog edits. It does not record Task 5's required README coverage check. | CHANGELOG.md:19 | 5 | BOB |

## Alice

Alice's consensus lens raised R1, R3, R4, R5, R6 and R18 (see the table). Her headline finding is the path-qualified / quoted `git` bypass of `_is_git_discard`, which she confirmed by calling `_is_destructive` directly. She also flags that the shipped implementation diverges from the task 1 tokenizer contract in the design doc.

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

Blake reviewed PRD-only and located the code himself. He raised R7, R8, R19, R20, R21, R22 and R23.

What he checked and found correct:

- **Checkout deny list:** `-f`, `.`, `--force`, `-qf`, `HEAD -- path` and bare `--` deny.
- **Checkout and switch allows:** `-b feature`, plain branch checkout, `switch main`, `switch -c new` and the quoted `grep 'git checkout -f'` forms all allow.
- **Switch deny list:** `-f`, `--force` and `--discard-changes` deny.
- **`find -delete`:** the regex is segment-bound. `find . ; rm -delete-log` allows and `find . -name "*.tmp"` allows. `echo hi | find . -delete` denies. The quoted form allows.
- **`eval`:** quoted payloads are inspected.
- **Env knob:** the pattern is case-insensitive and matches the quote-stripped text. It reaches `bash -c` payloads by recursion. An invalid regex fails open with a single `[gateguard]` stderr line.
- **CHANGELOG:** a `### Fixed` entry and a `### Added` entry exist, both prefixed `**aegis**:`.
- **Out of scope:** interpreter payloads (`python -c`, `perl -e`) are not added.
- **Not checked:** the README check for contradicted claims, and the full suite (the test gate gave no counts).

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
B15: fail
B16: pass
B17: pass
B18: pass
B19: pass

## Bob

Bob carried the doubt rubric and the de-slop lens over the inlined context and diff. He raised R2, R9, R10, R11, R12, R13, R14, R15, R16 and the VERIFY item recorded as R24.

FIX:

- Git discard detection loses quoted words and path-qualified Git — hooks/gateguard_fact_force.py:165 — Apply the specified punctuation-aware tokenization to raw command text, use basename matching, and add first-hit deny tests for both forms.
- `eval` arguments trigger recursion — hooks/gateguard_fact_force.py:149 — Require a command-position `eval` and add a benign search regression.
- `find` name operands trigger deletion gating — hooks/gateguard_fact_force.py:52 — Distinguish the `-name` operand from the `-delete` action and test both cases.
- Invalid regex compiler exceptions escape — hooks/gateguard_fact_force.py:82 — Handle `OverflowError` and `RecursionError` through the existing cached warning path and test both.
- Operator-pattern contract has coverage gaps — hooks/tests/test_gateguard_fact_force_extra.py:60 — Assert allow plus one warning for an invalid pattern through nested shell and `eval`, then pin case-insensitive matching and quoted-search allowance.
- Deep `eval` test can pass without payload inspection — hooks/tests/test_gateguard_fact_force_eval.py:38 — Assert a first-hit deny envelope alongside the clean exit.
- Find spot check repeats fixtures — hooks/tests/test_gateguard_fact_force_find.py:42 — Remove the duplicate test.
- Cache docstring repeats implementation detail — hooks/gateguard_fact_force.py:61 — Keep the cache lifetime and warning guarantee.
- Design and tests disagree — docs/dev/project-management/designs/00004-close-gateguard-bash-bypasses-v1-design.md:59 — Reconcile helper names, tokenization, and test entry points with the final patch.

VERIFY:

- README coverage check — Search README files for `gateguard`, `checkout`, `switch`, `eval`, `-delete`, and `GATEGUARD_BASH_EXTRA_DESTRUCTIVE`. Compare each coverage claim with the PRD. (not queued: no exact command; stays an ordinary finding as R24)

KNOWN:

- (none)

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
R13: pass

D1: pass
D2: pass
D3: pass
D4: pass
D5: pass

## Carl

Carl ran on gemini via the copilot backend. The reviewed change touches no frontend or user-facing design surface, so his specialist lens had nothing to apply; he reviewed as a generalist and raised R1's bypass independently plus the design-doc drift (R17).

R1: pass
R2: pass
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

Verdict: 24 findings
Tests: 278 passed, 0 failed, 0 skipped (suite run this cycle, `dev/bin/release-checks` exit 0, unittest summary "Ran 278 tests ... OK"; the counts parser does not read unittest's summary form, so the numbers are read from the gate log)
