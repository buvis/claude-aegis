---
prd: docs/dev/project-management/prds/wip/00004-close-gateguard-bash-bypasses-v1.md
review: 4
date: 2026-12-13
head_sha: c4472ddb245aad0bee25f2b7ab916d6ab8aab6ab
codex_thread_id: 01a27017-de2f-7c93-bd36-eb6560df56dc
reviewers: alice,blake,bob,carl
agents:
  alice: available
  blake: available
  bob: available
  carl: available
dispatch_rows:
  bob: 9221c62e
  carl: 7eb80d2a
---

# Review: 00004-close-gateguard-bash-bypasses-v1

Diff range: `0a4976c70149d91f2f8ac8709711193aeeffe7ed..c4472ddb245aad0bee25f2b7ab916d6ab8aab6ab`

codex_rung_guard: not fired

## Review Summary

Reviewed: 13 completed tasks (cycle-3 rework tasks 12, 13 included)
PRDs checked: 00004-close-gateguard-bash-bypasses-v1.md
Scope: incremental review of the cycle-3 rework commits (7c99bf1, fcd7def, 4f9eefc, 96c7777).

### Agent Status

- Alice: ✅ Available (Claude subagent, consensus lens)
- Blake: ✅ Available (Claude subagent, blind lens, PRD-only)
- Bob: ✅ Available (codex, doubt lens + de-slop, resumed thread 01a27017)
- Carl: ✅ Available (gemini via copilot backend, UI/design lens)

Notes:

- Context pack: ok. No staging errors (`errors: []`).
- Mechanical test checks: no tautological-shape findings. The fail-first replay produced one `[MECH]` 🟡 line — 2 touched tests pass against the pre-change code in `hooks/tests/test_gateguard_fact_force_destructive.py` (`test_allows_quoted_arg_on_first_real_newline_separated_line`, `test_denies_backslash_newline_continuation_checkout_discard`). Bob raised both as R5 (VERIFY) and R7 (KNOWN) naming the same file and tests, so `mech-check` is appended to those rows' finders.
- Ledger: present, so `consolidate_findings.py` ran with `--ledger`/`--ledger-dismiss BLAKE`. Three Blake re-raises were auto-dismissed; they are reproduced verbatim under "Auto-dismissed (ledger)" below. One of them is the settled batch-end deferral of the unbounded `eval` recursion.
- Carried forward: the cycle-3 verification-check queue entry (`-checks-3.json`) records `result.exit` 0, so nothing is carried forward this cycle.
- Bob's VERIFY bucket holds two command-bearing entries, written to `-checks-4.json`.
- Gate counts: `autopilot verify` recorded `exit 0` with no parseable counts, because this project's suite reports in unittest's `Ran N tests ... OK` form. The numbers in the `Tests:` line are read from the gate log (`docs/dev/tmp/gate-c4472dd.log`).

## Consolidated Findings

| Ref | Consensus | Severity | Issue | File | Task | Found By |
|-----|-----------|----------|-------|------|------|----------|
| R1 | [2/4] | 🟡 | `_split_newlines_quote_aware` tracks quote state with no backslash-escape handling, so an escaped quote inside a double-quoted operand ends the quote early. I ran `git checkout "a\" <newline>" -f` through `_is_destructive`. It returns False, but bash runs a forced checkout. The unescaped-quote shapes (`git checkout "a<newline>b" -f`, the single-quoted form, the continuation forms) all deny correctly. This is an edge case under the PRD's bypass-hunt cap and not a cycle-3 regression, since the old split-on-every-newline code also allowed it. Fix: skip the character after a backslash while inside double quotes, and add a deny case for `git checkout "a\" <newline>" -f` next to the `eqn1` test. | hooks/gateguard_fact_force.py:189 | 12 | ALICE, BOB |
| R2 | [1/4] | 🟠 | FIX — A quoted operand containing only a newline still ends the Git segment. `shlex` returns the literal newline as operand data, but the separator check treats it as punctuation. A discard flag after that operand is missed. The new test covers a newline surrounded by other characters. | hooks/gateguard_fact_force.py:176 | 12 | BOB |
| R3 | [1/4] | 🟡 | The design doc is still stale. Cycle-3 ledger entry R3 was discarded on the reason that "the R1 fix task rewrites the same newline contract, so the doc is corrected there". Task 12 did not touch the doc, and this diff has no design-doc change, so that reason no longer holds. The doc still shows `shlex.join(eval_args)` at line 49 and prose defending it at lines 69-84. It still shows `_SHELL_PUNCTUATION_CHARS = ";&|\n"` and the whole-string `_punctuation_aware_tokens` at line 89 onward. It does not mention the backslash-newline join or `_split_newlines_quote_aware`. Fix: describe the flat `" ".join`, the continuation removal and the quote-aware newline split. | docs/dev/project-management/designs/00004-close-gateguard-bash-bypasses-v1-design.md:49 | 12 | ALICE |
| R4 | [1/4] | 🟡 | FIX — The design update promised as part of the newline rework is absent. Its shipped-code examples still show `shlex.join()` for `eval` and omit the new newline handling. The changelog's incorrect `eval` claim was removed. | docs/dev/project-management/designs/00004-close-gateguard-bash-bypasses-v1-design.md:49 | 13 | BOB |
| R5 | [1/4] | 🟡 | VERIFY — Mechanical replay reports that the continuation test passes at base `0a4976c70149`. That conflicts with the base tokenizer's physical-line split. Verify the two subtests with the release suite's `unittest` runner. | hooks/tests/test_gateguard_fact_force_destructive.py:347 | 12 | BOB, mech-check |
| R6 | [1/4] | 🟡 | VERIFY — The carried-forward Git replay records exit 0 without identifying the revision or hook path. This leaves the original question unanswered about whether the path-qualified and individually quoted tests fail against `4212a02785c4`. | docs/dev/project-management/reviews/00004-close-gateguard-bash-bypasses-v1-checks-3.json:8 | 6 | BOB |
| R7 | [1/4] | 🟡 | KNOWN — Mechanical replay reports that the quoted-branch allow test passes at base. This is an unchanged-behavior control for the real newline between two commands. | hooks/tests/test_gateguard_fact_force_destructive.py:373 | 12 | BOB, mech-check |
| R8 | [1/4] | ⚪ | `_extra_destructive_pattern` catches only `re.error`. A pathological operator regex that raises `RecursionError` or `OverflowError` during compile would crash the hook. A catastrophic-backtracking regex would also hang it. This is operator-supplied input and a low risk. | hooks/gateguard_fact_force.py:83 | env knob | BLAKE |
| R9 | [1/4] | ⚪ | The new `_is_git_discard` also fires on non-git commands whose tokens contain git words, for example `echo git checkout -f`. This is consistent with the upstream token semantics and is harmless. | hooks/gateguard_fact_force.py:260 | Phase 0 | BLAKE |

### Auto-dismissed (ledger)

- [BLAKE] 🟠 The eval branch recurses exponentially on chained `eval`. In `_is_destructive`, every `eval` token at index i recurses on `tokens[i+1:]`. A command like `eval eval ... echo hi` with n evals therefore costs about 2^n calls, each with a `shlex.split`. I measured 12 evals at 0.04s, 16 at 0.57s and 18 at 2.3s, about 4x per two layers. At roughly 30 evals the hook would hang for tens of minutes, a hook-hang DoS on every Bash call. The PRD requires recursion bounded the same way as the shell `-c` path and says "deep `eval eval ...` nesting does not crash". There is no depth cap, and the tests only use 8 layers (`hooks/tests/test_gateguard_fact_force_eval.py:46`). Fix: add a depth parameter, or recurse only for the first `eval` token and then break. | File: hooks/gateguard_fact_force.py:150 — requirements gap (PRD asks for a bounded eval recursion, the code is unbounded), raised by one lens only: deferred to batch end rather than discarded, so the verified crash stays visible
- [BLAKE] 🟡 Git discard detection misses git global options before the subcommand. `git -C /repo checkout -f` and `git -c k=v switch -f` pass, because the check requires `tokens[i+1]` to be `checkout` or `switch`. The PRD does not list this form, so it is a coverage gap rather than a spec violation. | File: hooks/gateguard_fact_force.py:247 — matches the cycle-2 settled discard of the same defect (global git options before the subcommand); the PRD caps the bypass hunt and names no such form
- [BLAKE] 🟡 The extra-regex compile is memoized in a process-global cache, not "compile at the top of `_is_destructive`". The PRD asked to document the divergence from upstream memoization in the module docstring, but the explanation sits in the helper docstring (hooks/gateguard_fact_force.py:62) and the module docstring (lines 1-24) does not mention it. The behavior is correct: one warning, fail-open. | File: hooks/gateguard_fact_force.py:61 — single-voice

## Alice

Findings: R1 (🟡 escaped quote in the newline splitter), R3 (🟡 design doc still stale).

Prior-finding status as reported by Alice:

- Cycle-3 R1 (newline pre-split breaks continuations and quoted newlines): resolved. She probed `git checkout feature \<newline>-f`, `... \<newline>  --force`, `git checkout "a<newline>b" -f` and `git checkout 'a<newline>b' -f`. All deny. `git checkout "feature"<newline>ls -f` allows and `echo hi<newline>git checkout -f` denies. New tests at hooks/tests/test_gateguard_fact_force_destructive.py:347, :360 and :371 cover the continuation, quoted-newline and real-newline-split shapes; the two deny tests fail against the cycle-3 head.
- Cycle-3 R2 (CHANGELOG contradicts eval behavior): resolved. The false clause is gone (CHANGELOG.md:21) and a new Fixed bullet describes the continuation and quoted-newline fix.
- Cycle-3 R3 (design doc stale): still open — R3 above.
- Cycle-3 R4-R11 are settled or discarded in the ledger and were not re-raised. R12, the queued verification check, now records `result.exit` 0 in `-checks-3.json`.

Alice reports 120 passed, 0 skipped or xfailed, with 73 subtests passed, from `uv run --no-project --with pytest python -m pytest hooks/tests -q -k gateguard`.

Rubric verdicts: R1: pass, R2: pass, R3: pass, R4: pass, R6: pass, R7: pass, R8: pass, R9: pass, R10: pass, R11: pass, R12: pass, R13: pass.

## Blake

Findings: R8 (⚪ narrow `re.error`-only catch on the operator regex), R9 (⚪ `_is_git_discard` fires on git words in non-git commands). Three further Blake findings were auto-dismissed against the ledger (above), including his 🟠 re-raise of the settled, batch-end-deferred unbounded `eval` recursion.

What he verified: checkout/switch discard deny and allow sets match the spec (`-b` allow, single-dash `f` bundle, `--` and `.` tokens); the `find -delete` fragment stays segment-scoped and quote-exempt; the env knob leaves behavior unchanged when unset or empty, logs one warning on an invalid regex and fails open, and `bash -c` payloads recurse; the CHANGELOG Added and Fixed entries are present and prefixed `**aegis**:`. He did not rerun the suite — the test-gate block carried `exit 0` with no counts.

Rubric verdicts: B1: fail, B2: pass, B3: pass, B4: fail, B5: pass, B6: pass, B7: pass, B8: pass, B9: pass, B10: pass, B11: pass, B12: pass, B13: pass, B14: pass, B15: fail, B16: pass, B17: pass, B18: pass, B19: pass.

## Bob

Findings: R2 (🟠 quoted newline-only operand ends the git segment), R1 (🟡 shared with Alice), R4 (🟡 design examples stale), R5 (🟡 VERIFY continuation replay), R6 (🟡 VERIFY carried-forward replay provenance), R7 (🟡 KNOWN quoted-branch control passes at base).

FIX:

- Quoted newline operand becomes a separator — hooks/gateguard_fact_force.py:176 — Remove newline from the downstream punctuation set. Keep newline boundaries in the splitter and add a deny test for a newline-only operand.
- Newline scanner misreads shell quoting — hooks/gateguard_fact_force.py:179 — Handle escaped quotes, comments, and active continuations in one pass. Add regression cases for each.
- Design examples are stale — docs/dev/project-management/designs/00004-close-gateguard-bash-bypasses-v1-design.md:49 — Document the space join and the final tokenizer behavior.

VERIFY:

- Continuation replay — Overlay HEAD's test files on `0a4976c70149`, leave the base hook intact, and run `env -u GATEGUARD_BASH_EXTRA_DESTRUCTIVE PYTHONPATH=hooks/tests python3 -m unittest -v test_gateguard_fact_force_destructive.TestDestructiveBash.test_denies_backslash_newline_continuation_checkout_discard`. Confirm both subtests fail at base and pass at HEAD.
- Carried-forward Git replay — Overlay HEAD's test files on `4212a02785c4` and run `env -u GATEGUARD_BASH_EXTRA_DESTRUCTIVE PYTHONPATH=hooks/tests python3 -m unittest -v test_gateguard_fact_force_destructive.TestDestructiveBash.test_denies_individually_quoted_checkout_tokens test_gateguard_fact_force_destructive.TestDestructiveBash.test_denies_path_qualified_git_checkout_discard`. Repeat at HEAD. Record each revision, resolved `HOOK` path, and subtest result.

KNOWN:

- The quoted-branch allow test passes at base — It preserves an existing allowance across the tokenizer change.

Rubric verdicts: R1: fail, R2: fail, R3: pass, R4: pass, R6: pass, R7: pass, R8: pass, R9: fail, R10: pass, R11: pass, R12: pass, R13: pass.

Doubt rubric: D1: pass, D2: pass, D3: pass, D4: pass, D5: pass.

## Carl

Backend: gemini via the `copilot` CLI. No issues found. He read the diff and the full review context, re-read the new tokenizer and the discard helpers, checked the file sizes against the 800-line limit, ran `uv run --no-project --with pytest python -m pytest hooks/tests/ -q` and `./dev/bin/release-checks` (both green), and probed `_is_destructive` at base `0a4976c` and at HEAD for the continuation and embedded-newline shapes.

Rubric verdicts: R1: pass, R2: pass, R3: pass, R4: pass, R6: pass, R7: pass, R8: pass, R9: pass, R10: pass, R11: pass, R12: pass, R13: pass.

Verdict: 9 findings
Tests: 294 passed, 0 failed, 0 skipped (suite run this cycle, `dev/bin/release-checks` exit 0, unittest summary "Ran 294 tests ... OK"; the counts parser does not read unittest's summary form, so the numbers are read from the gate log)
