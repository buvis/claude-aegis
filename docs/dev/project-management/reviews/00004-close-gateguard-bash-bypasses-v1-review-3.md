---
prd: docs/dev/project-management/prds/wip/00004-close-gateguard-bash-bypasses-v1.md
review: 3
date: 2026-12-13
head_sha: 0a4976c70149d91f2f8ac8709711193aeeffe7ed
codex_thread_id: 01a27017-de2f-7c93-bd36-eb6560df56dc
reviewers: alice,blake,bob,carl
agents:
  alice: available
  blake: available
  bob: available
  carl: available
dispatch_rows:
  bob: 0de4da1f
  carl: 0195b593
---

# Review: 00004-close-gateguard-bash-bypasses-v1

Diff range: `cba82e9e5743f5c7021285ea4334eec98a943e7d..0a4976c70149d91f2f8ac8709711193aeeffe7ed`

codex_rung_guard: not fired

## Review Summary

Reviewed: 11 completed tasks (cycle-2 rework tasks 10, 11 included)
PRDs checked: 00004-close-gateguard-bash-bypasses-v1.md
Scope: incremental review of the cycle-2 rework commits (725bed5, 85eaa5a, ce0a244, cf88611).

### Agent Status

- Alice: ✅ Available (Claude subagent, consensus lens)
- Blake: ✅ Available (Claude subagent, blind lens, PRD-only)
- Bob: ✅ Available (codex, doubt lens + de-slop, resumed thread 01a27017)
- Carl: ✅ Available (gemini via copilot backend, UI/design lens)

Notes:

- Context pack: ok. No staging errors (`errors: []`).
- Mechanical test checks: no tautological-shape findings. The fail-first replay ran (`uv run --no-project --with pytest python -m pytest`) and produced one `[MECH]` 🟡 line — 40 touched tests pass against the pre-change code in `hooks/tests/test_gateguard_fact_force_destructive.py`. It was absorbed onto R10, which states the same computed fact for the same file; `mech-check` is appended to that row's finders.
- Ledger: present, so `consolidate_findings.py` ran with `--ledger`/`--ledger-dismiss BLAKE`. Four Blake re-raises were auto-dismissed; they are reproduced verbatim under "Auto-dismissed (ledger)" below.
- Carried forward: the cycle-2 verification-check queue entry (`-checks-2.json`) carries no `result`, so its check never reported. It returns as R12 with `Found by: verify-check`.
- Bob's VERIFY bucket is `(none)` this cycle, so no `-checks-3.json` queue was written.

## Consolidated Findings

| Ref | Consensus | Severity | Issue | File | Task | Found By |
|-----|-----------|----------|-------|------|------|----------|
| R1 | [2/4] | 🟠 | The newline pre-split in `_punctuation_aware_tokens` introduces a regression in the git discard gate. It splits on every `\n`, including backslash-continuation newlines and newlines inside quotes, which are not command separators in the shell. I ran `_is_destructive` on `git checkout feature \<newline> -f` and on `git checkout feature \<newline>--force`. Both return False, but bash runs them as a forced checkout. The tokens come back as [['git','checkout','feature','\\'],['-f']]. `git checkout "a<newline>b" -f` also returns False. The previous whole-string `shlex` pass kept both shapes in one segment. Fix: split only on newlines outside quotes and not preceded by a backslash. Joining `\<newline>` first and then splitting the remaining newlines would also work. Add allow and deny cases for the continuation and quoted-newline shapes next to the existing `nl1`/`nl2` tests. | hooks/gateguard_fact_force.py:192 | 10 | ALICE, BOB |
| R2 | [2/4] | 🟡 | The CHANGELOG now contradicts the shipped behavior. The entry says eval handling is "robust to a quoted search pattern passed to `eval`, e.g. `eval grep "rm -rf" x`". That command now denies, and the rework test `test_eval_multi_arg_search_pattern_denies` asserts the deny. The earlier finding asked for the changelog to be corrected. Fix: remove that clause. | CHANGELOG.md:21 | 10 | ALICE, BOB |
| R3 | [1/4] | 🟡 | The design doc is stale after this rework. It still shows `payload = ... else shlex.join(eval_args)` and prose defending `shlex.join` (design doc lines 49 and 69-84). Its `_punctuation_aware_tokens` listing (line 97 onward) shows the whole-string lexer, not the per-line split, and the `\n` in `_SHELL_PUNCTUATION_CHARS` now does nothing. The doc was not touched in this diff. Cycle 2 asked for the eval-join and newline-contract doc update, and it is still open. Fix: describe the flat `" ".join` and the per-line split. Also drop `\n` from `_SHELL_PUNCTUATION_CHARS` and the docstring claim that shlex splits on it. | docs/dev/project-management/designs/00004-close-gateguard-bash-bypasses-v1-design.md:49 | 10 | ALICE |
| R4 | [1/4] | 🟡 | Eval pin coverage is thin. Only the `eval grep "rm -rf" x` shape is pinned. The two bypass shapes reported last cycle have no direct test: `eval "rm -rf" /` and `eval echo "x; rm -rf /"`. I confirmed both now deny, so the code is right. A later switch back to a re-quoting join would only be caught through the grep fixture. Add both as deny cases in `test_gateguard_fact_force_eval.py`. | hooks/tests/test_gateguard_fact_force_eval.py:61 | 10 | ALICE |
| R5 | [1/4] | 🟡 | `git checkout --track origin/x`, `git checkout --quiet main` and `git checkout --detach` still deny. The old `git\s+checkout\s+--` fragment stays in DESTRUCTIVE_BASH and matches any long option. The PRD says `--track` and branch switching "stay allowed". I confirmed this by calling `_is_destructive` directly. `git checkout -b x --track origin/x` is allowed, and `git switch --detach` is allowed, so the gate treats checkout and switch inconsistently. | hooks/gateguard_fact_force.py:49 | 0 | BLAKE |
| R6 | [1/4] | 🟡 | Global git options before the subcommand bypass the discard check. `git -C . checkout -f` and `git --no-pager checkout .` return not-destructive, because `_has_discard_checkout_or_switch` only looks at the token right after `git`. The PRD names no such form and says to cap the bypass hunt, so I rate this Medium. It is a live data-loss path. | hooks/gateguard_fact_force.py:214 | 0 | BLAKE |
| R7 | [1/4] | 🟡 | FIX — The restored space join makes the single-argument branch redundant. Joining a one-element list already returns the original argument. Replace the conditional with one join and reduce the comment to Bash's argument-joining rule. | hooks/gateguard_fact_force.py:151 | 10 | BOB |
| R8 | [1/4] | 🟡 | FIX — The new test module imports `TestLineOneAndClosingLine` directly. `unittest` discovery collects the imported test class again. The replay lists all six of its methods under the new module. | hooks/tests/test_gateguard_fact_force_destructive.py:15 | 11 | BOB |
| R9 | [1/4] | 🟡 | FIX — The new single-argument `eval` deny test repeats the same command and outcome already covered by `test_eval_destructive_payload_denies`. Keep the existing test and the two new multi-argument cases. | hooks/tests/test_gateguard_fact_force_destructive.py:111 | 10 | BOB |
| R10 | [2/4] | 🟡 | KNOWN — Mechanical replay reports 40 tests green at base. After separating the duplicate collection and redundant single-argument case above, passing moved tests and unchanged-behavior controls are expected. The replay reports four tests that fail at base. | hooks/tests/test_gateguard_fact_force_destructive.py:18 | general | BOB, mech-check |
| R11 | [1/4] | ⚪ | The extra-regex check is not at "the top of `_is_destructive`". It is a helper called after the token loop. Behavior is equivalent, because the memo cache gives exactly one warning. A hostile or deep nesting of `bash -c` or `eval` could still hit Python's recursion limit. I found no `RecursionError` guard, and `main` does not catch exceptions. I did not test this at depth. | hooks/gateguard_fact_force.py:138 | 1 | BLAKE |
| R12 | [1/4] | 🟡 | Carried forward from cycle 2: the queued verification check never reported a result. `env -u GATEGUARD_BASH_EXTRA_DESTRUCTIVE uv run --no-project --with pytest python -m pytest -q hooks/tests/test_gateguard_fact_force.py -k 'test_denies_individually_quoted_checkout_tokens or test_denies_path_qualified_git_checkout_discard'` is recorded in `-checks-2.json` with no `result` entry, so the cycle-2 fail-first conflict it was queued to settle is still unverified. The two named tests moved to `hooks/tests/test_gateguard_fact_force_destructive.py` in commit cf88611, so the command's `-k` selection now matches nothing in the file it names. | hooks/tests/test_gateguard_fact_force.py:589 | 6 | verify-check |

### Auto-dismissed (ledger)

- [BLAKE] 🟡 Scope creep beyond the PRD. `_is_git_discard` and `_punctuation_aware_tokens` add a custom shlex segment lexer, basename matching for `/usr/bin/git`, and quoted-operand handling such as `git checkout "-f"`. The eval branch also treats a single argument differently from several. The PRD asked for a simple token check inside the existing `_is_destructive` token loop. The extra code adds about 60 lines and a larger bypass surface. It also causes false positives: `echo git checkout -f` denies, because `_is_git_discard` runs on the unstripped command. The PRD requires the `_strip_quoted` search-pattern exemption to keep working. The tested quoted greps do stay allowed, but unquoted `echo` and `grep` forms now deny. | File: hooks/gateguard_fact_force.py:175 — single-voice; the reviewer himself scopes it out under the PRD's bypass-hunt cap
- [BLAKE] ⚪ The PRD asks to "document the divergence from upstream memoization in the module docstring". The memoization note sits in the `_extra_destructive_pattern` docstring, and the module docstring (lines 1-24) does not mention it. | File: hooks/gateguard_fact_force.py:62 — single-voice
- [BLAKE] ⚪ `find . -delete-log` denies. The `find` fragment ends with `-delete\b`, and `\b` matches before `-`. The PRD's cross-segment case, `find . ; rm -delete-log`, correctly allows. | File: hooks/gateguard_fact_force.py:51 — single-voice
- [BLAKE] ⚪ The CHANGELOG matches the spec: a `### Fixed` entry for checkout/switch, eval and find-delete, and an `### Added` entry for the env knob, both prefixed `**aegis**:`. The Fixed entry mentions the stricter `HEAD -- path` behavior. README has no contradicted claims (my search found none). | File: CHANGELOG.md:12 — single-voice; reviewer states the CHANGELOG satisfies the spec

## Alice

Findings: R1 (🟠 newline pre-split breaks continuations and quoted newlines), R2 (🟡 CHANGELOG contradicts shipped eval behavior), R3 (🟡 design doc stale), R4 (🟡 eval pin coverage thin).

Prior-finding status as reported by Alice:

- Cycle-2 R1 (eval multi-argument bypass): resolved. `eval "rm -rf" /` and `eval echo "x; rm -rf /"` now deny; the flat space-join is at hooks/gateguard_fact_force.py:163.
- Cycle-2 R2/R3 (newline false deny): resolved for the unquoted case. `git checkout feature\nls -f` allows and `echo hi\ngit checkout -f` denies, pinned at hooks/tests/test_gateguard_fact_force_destructive.py:332 and :340. The fix opened R1 above.
- Cycle-2 R10/R13 (800-line cap): resolved. Main test file 495 lines, new file 384, eval file 76.
- Cycle-2 R11 (fail-first conflict): `test_eval_multi_arg_search_pattern_denies` fails against the old code, so it is not tautological.
- Settled items (unbounded eval recursion and others) were not re-raised.

Alice reports 117 passed, 0 skipped or xfailed, with 71 subtests passed, from `uv run --no-project --with pytest python -m pytest hooks/tests -q -k gateguard`.

Rubric verdicts: R1: pass, R2: pass, R3: pass, R4: pass, R6: pass, R7: pass, R8: pass, R9: fail, R10: pass, R11: pass, R12: pass, R13: pass.

## Blake

Findings: R5 (🟡 long-option checkout forms still deny), R6 (🟡 global git options bypass the discard check), R11 (⚪ extra-regex check placement and unguarded recursion). Four further Blake findings were auto-dismissed against the ledger (above).

What he verified: he ran the five gateguard test files with uv and got 117 passed plus 71 subtests. Spot probes confirmed the spec's deny cases (`eval "rm -rf /"`, `eval eval eval "rm -rf /"`, `find . -delete`) and allow cases (`git checkout -b feature`, `git checkout feature`, `git switch -c new`, `git switch main`, `grep 'git checkout -f'`, `rg "git switch --discard-changes"`).

Rubric verdicts: B1: fail, B2: pass, B3: pass, B4: pass, B5: pass, B6: fail, B7: pass, B8: pass, B9: pass, B10: pass, B11: pass, B12: pass, B13: pass, B14: pass, B15: fail, B16: pass, B17: pass, B18: pass, B19: pass.

## Bob

Findings: R1 (🟠 shared with Alice), R2 (🟡 shared with Alice), R7 (🟡 redundant single-argument branch), R8 (🟡 imported test class collected twice), R9 (🟡 duplicate single-argument deny test), R10 (🟡 KNOWN, replay at base).

FIX:

- Physical-line splitting breaks shell quoting and continuations — hooks/gateguard_fact_force.py:192 — Preserve quote and escape state across lines. Split only at shell command boundaries. Add a multiline quoted-search allow case and a continued-checkout deny case.
- Redundant single-argument branch — hooks/gateguard_fact_force.py:151 — Use `" ".join(tokens[i + 1:])` for every argument count.
- Eval documentation contradicts the shipped behavior — CHANGELOG.md:21 — Remove the reversed search-pattern claim and update the design's `eval` example to show the space join.
- Imported test class is collected twice — hooks/tests/test_gateguard_fact_force_destructive.py:15 — Import the fixture module and qualify the message constants through it. Keep the test class out of the new module's namespace.
- Duplicate single-argument deny test — hooks/tests/test_gateguard_fact_force_destructive.py:111 — Remove the duplicate and retain the existing eval suite's assertion.

VERIFY:

- (none)

KNOWN:

- Moved tests and unchanged-behavior controls pass at base — Their purpose is to preserve behavior across the test-file split and classifier changes.

Rubric verdicts: R1: fail, R2: fail, R3: pass, R4: fail, R6: pass, R7: pass, R8: pass, R9: fail, R10: fail, R11: pass, R12: pass, R13: pass.

Doubt rubric: D1: pass, D2: pass, D3: pass, D4: pass, D5: pass.

## Carl

Backend: gemini via the `copilot` CLI. No issues found. He read the hook and the three gateguard test files, confirmed every test file and the hook are under the size caps and no function exceeds 50 lines, ran `uv run --no-project --with pytest python -m pytest hooks/tests/test_gateguard_fact_force*.py` and `./dev/bin/release-checks`, and reported both green.

Rubric verdicts: R1: pass, R2: pass, R3: pass, R4: pass, R6: pass, R7: pass, R8: pass, R9: pass, R10: pass, R11: pass, R12: pass, R13: pass.

Verdict: 12 findings
Tests: 291 passed, 0 failed, 0 skipped (suite run this cycle, `dev/bin/release-checks` exit 0, unittest summary "Ran 291 tests ... OK"; the counts parser does not read unittest's summary form, so the numbers are read from the gate log)
