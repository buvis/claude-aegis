---
prd: docs/dev/project-management/prds/wip/00004-close-gateguard-bash-bypasses-v1.md
review: 2
date: 2026-12-13
head_sha: cba82e9e5743f5c7021285ea4334eec98a943e7d
codex_thread_id: 01a27017-de2f-7c93-bd36-eb6560df56dc
reviewers: alice,blake,bob,carl
agents:
  alice: available
  blake: available
  bob: available
  carl: available
dispatch_rows:
  bob: 90c391c2
  carl: 5cb4bb4a
---

# Review: 00004-close-gateguard-bash-bypasses-v1

Diff range: `4212a02785c476688b0567b1b260ec5eb3198c21..cba82e9e5743f5c7021285ea4334eec98a943e7d`

codex_rung_guard: not fired

## Review Summary

Reviewed: 9 completed tasks (cycle 1 rework tasks 6-9 included)
PRDs checked: 00004-close-gateguard-bash-bypasses-v1.md
Scope: incremental review of the cycle-1 rework commits.

### Agent Status

- Alice: ✅ Available (Claude subagent, consensus lens)
- Blake: ✅ Available (Claude subagent, blind lens, PRD-only)
- Bob: ✅ Available (codex, doubt lens + de-slop, resumed thread 01a27017)
- Carl: ✅ Available (gemini via copilot backend, UI/design lens)

Notes:

- Context pack: ok.
- Mechanical test checks: the fail-first replay ran this cycle (`uv run --no-project --with pytest python -m pytest`) and produced two `[MECH]` 🟡 findings. Both were absorbed into existing rows rather than added as new ones: the `test_gateguard_fact_force.py` replay line onto R11, the `test_gateguard_fact_force_eval.py` deep-eval line onto R12. No tautological-shape findings.
- Ledger: present, so `consolidate_findings.py` ran with `--ledger`/`--ledger-dismiss BLAKE`. Three Blake re-raises were auto-dismissed; they are reproduced verbatim under "Auto-dismissed (ledger)" below.
- Consolidation merged R1's citations after suffix stripping (`hooks/gateguard_fact_force.py:157` ~ `:156`).
- **Consolidation under-merged two defects, and the decision gate re-judged them as matched** (matching on issue text plus file is the gate's judgment call):
  - R2 + R3 — the `shlex` tokenizer swallows unquoted newlines, so a newline-separated command now false-denies (Bob, Alice) — two voices, highest severity 🟠.
  - R10 + R13 — `hooks/tests/test_gateguard_fact_force.py` exceeds the 800-line cap (Bob, Carl) — two voices.
  Their Consensus cells below are corrected to the real voice count.
- Bob's VERIFY bucket item names an exact runnable command, so it **was** queued to `docs/dev/project-management/reviews/00004-close-gateguard-bash-bypasses-v1-checks-2.json` and also stays an ordinary finding as R11.

## Consolidated Findings

| Ref | Consensus | Severity | Issue | File | Task | Found By |
|-----|-----------|----------|-------|------|------|----------|
| R1 | [2/4] | 🟠 | The `eval` multi-argument payload is rebuilt with `shlex.join`, which re-quotes each argument, but real `eval` joins its arguments with plain spaces and runs the result. A destructive command inside a quoted argument is therefore hidden from the scan. I confirmed `_is_destructive('eval "rm -rf" /')` and `_is_destructive('eval echo "x; rm -rf /"')` both return False. The flat `" ".join` the PRD mandates denied both. The rework closed the false positive on `eval grep "rm -rf" x` but opened a new bypass of the class this PRD closes. Fix: recurse on the space-joined payload as well, or also test the flat join. Single-argument `eval "rm -rf /"` still denies. | hooks/gateguard_fact_force.py:157 | 6 | ALICE, BOB |
| R2 | [2/4] | 🟠 | FIX — The Git tokenizer loses unquoted newlines because `shlex` still treats them as whitespace. A plain branch checkout followed on the next line by `ls -f` now falsely denies. The previous splitter kept those commands separate. | hooks/gateguard_fact_force.py:182 | 1 | BOB, ALICE |
| R3 | [2/4] | 🟠 | `\n` is in `_SHELL_PUNCTUATION_CHARS`, but `shlex` consumes newline as whitespace before it can become a punctuation token. The segment split on newline therefore never happens. `git checkout feature\nls -f` returns True (false deny), where the old `_SEGMENT_SPLIT_RE` version allowed it. This is a regression from the rework. The `_punctuation_aware_tokens` docstring and the design doc both claim newline splitting. Fix: split the command on newline before tokenizing, or clear `\n` from `lexer.whitespace`. Update the docstring and design doc to match. | hooks/gateguard_fact_force.py:170 | 6 | ALICE, BOB |
| R4 | [1/4] | 🟡 | No test pins either of the above. There is no multi-argument `eval` test where a quoted argument carries a destructive command, such as `eval "rm -rf" /`. There is no newline-separated checkout allow case, such as `git checkout feature\nls -f`. The new `eval grep "rm -rf" x` allow test passes against the `shlex.join` bypass, so it cannot catch the regression above. Add a deny test for the `eval echo "x; rm -rf /"` shape and an allow test for the newline case. | hooks/tests/test_gateguard_fact_force_eval.py:62 | 7 | ALICE |
| R5 | [1/4] | 🟡 | `find -delete` with no path argument (GNU find defaults to `.`) is not denied. The regex needs `find\s[^|;&]*\s-delete`, so `find -delete` fails to match; I ran it and `_is_destructive` returned False. The spec's examples all carry a path, so this is a narrow gap, but it is a real recursive-delete form. | hooks/gateguard_fact_force.py:51 | find -delete fragment | BLAKE |
| R6 | [1/4] | 🟡 | The `find` fragment's `[^|;&]*` class does not exclude newline. A multi-line command such as `find . -name x` newline `ls -delete-log` is denied, although the PRD requires `-delete` to belong to the same command segment as `find`. This is a false positive, and the cross-segment test only covers `;`. | hooks/gateguard_fact_force.py:51 | find -delete fragment | BLAKE |
| R7 | [1/4] | 🟡 | FIX — Prior R9 remains open. The token loop still treats any argument named `eval` as a command. When a benign command passes `eval` followed by one quoted argument containing destructive-looking text, the single-argument branch still inspects that text as executable code. | hooks/gateguard_fact_force.py:150 | 2 | BOB |
| R8 | [1/4] | 🟡 | FIX — The new Git early return skips operator-regex validation. A recognized Git discard command with an invalid setting now denies without the required warning. The previous cycle's placement decision relied on validation running before the Git check. | hooks/gateguard_fact_force.py:159 | 4 | BOB |
| R9 | [1/4] | 🟡 | FIX — The design still claims the glued-separator cases call `_has_discard_checkout_or_switch` directly. The tests use the hook subprocess and check its output. That part of prior R16 remains open. | docs/dev/project-management/designs/00004-close-gateguard-bash-bypasses-v1-design.md:29 | 9 | BOB |
| R10 | [2/4] | 🟡 | FIX — The main hook test file exceeds the 800-line cap. The supplied AST inventory places its last test at line 817. | hooks/tests/test_gateguard_fact_force.py:817 | 6 | BOB, CARL |
| R11 | [2/4] | 🟡 | VERIFY — Fail-first replay reports that both new Git tests pass at base `4212a02785c4`. That conflicts with the base diff, whose literal `git` match and quote stripping should miss these fixtures. Check which hook and environment the replay subprocess used. | hooks/tests/test_gateguard_fact_force.py:589 | 6 | BOB, mech-check |
| R12 | [2/4] | 🟡 | KNOWN — Fail-first replay reports that the strengthened deep-`eval` test passes against the immediate base. That base already inspects single-argument `eval` payloads. The new deny assertion guards that existing behavior. | hooks/tests/test_gateguard_fact_force_eval.py:38 | 7 | BOB, mech-check |
| R13 | [2/4] | 🟡 | File size of hooks/tests/test_gateguard_fact_force.py (823 lines) exceeds the 800-line limit | hooks/tests/test_gateguard_fact_force.py:823 | 1 | CARL, BOB |
| R14 | [1/4] | ⚪ | On a `ValueError` (unbalanced quote), `_punctuation_aware_tokens` returns one unsplit `command.split()` segment. A later command's `-f` can then be attributed to an earlier `git checkout`, for example `git checkout x; ls -f 'oops` returns True. This only errs toward a deny, and the old code behaved similarly. It is noted for visibility only. | hooks/gateguard_fact_force.py:186 | 6 | ALICE |
| R15 | [1/4] | ⚪ | The CHANGELOG puts the checkout/switch, eval and find-delete items in a single `### Fixed` bullet, and the env knob in an Added bullet (CHANGELOG.md:12 and CHANGELOG.md:21), both prefixed `**aegis**:`. That satisfies the spec. The stricter `HEAD -- path` behavior is noted. The eval entry adds scope text about quoted search patterns. I did not verify the README for contradicted claims. | CHANGELOG.md:21 | Phase 2 | BLAKE |
| R16 | [1/4] | ⚪ | Scope: the implementation adds basename matching for path-qualified git, quoted-operand tokenization with a segment-splitting lexer, and a `shlex.join` re-quote for multi-argument eval. None of these is in the PRD. They are small, in scope of the same capability, and tested, so I treat them as mild scope growth. Interpreter payloads (`python -c`, `perl -e`) are correctly not handled. | hooks/gateguard_fact_force.py:173 | general | BLAKE |

### Auto-dismissed (ledger)

- [BLAKE] 🟠 Unquoted nested `eval` causes exponential recursion in `_is_destructive`. The loop recurses at every `eval` token, and each level recurses again on the remaining eval tokens, so cost is about 2^n. I measured `eval eval ... echo hi` (the exact form the PRD names, "deep `eval eval ...` nesting does not crash (exit 0)"): n=18 took 2.3s, n=20 took 9s, n=22 took 36s. A hook-timeout kill would let a destructive command through, or the hook would hang. The only nesting test (hooks/tests/test_gateguard_fact_force_eval.py:38) uses 8 quoted layers, which never exercises this path. The spec said to bound recursion "the same way" as shell -c. | File: hooks/gateguard_fact_force.py:150 — requirements gap (PRD asks for a bounded eval recursion, the code is unbounded), raised by one lens only: deferred to batch end rather than discarded, so the verified crash stays visible
- [BLAKE] 🟡 The git discard check requires the subcommand to be the token right after `git`. `git -C . checkout -f` and `git -c k=v switch -f` return not-destructive (I ran `git -C . checkout -f` and got False). These are common forms, and they silently discard work, which is the PRD's highest-priority item. The PRD's token semantics ("after `git checkout`") don't strictly require handling them, so this is a known gap, not a spec violation. | File: hooks/gateguard_fact_force.py:196 — single-voice; the reviewer himself scopes it out under the PRD's bypass-hunt cap
- [BLAKE] ⚪ The PRD says to document the divergence from upstream memoization "in the module docstring". It is documented only in the `_extra_destructive_pattern` function docstring. The module docstring at hooks/gateguard_fact_force.py:1 is silent on it. | File: hooks/gateguard_fact_force.py:62 — single-voice

## Alice

Findings: R1 (🟠 eval `shlex.join` bypass), R3 (🟡 newline segment split never happens), R4 (🟡 neither is pinned by a test), R14 (⚪ unbalanced-quote fallback over-denies).

Prior-finding status as reported by Alice:

- R1/R2 (path-qualified and quoted git): resolved. The new tests pass, and the tokens are scanned from the raw command by basename.
- R3, R16, R17 (design doc drift): resolved apart from the newline claim above.
- R4/R13 (deep-eval deny assertion): resolved.
- R5/R14 (duplicate spot check): resolved.
- R8 (quoted search pattern after `eval`): resolved for the false positive. The fix introduced the bypass above.
- R7 is deferred per the settled decision and not re-raised.

Alice reports all 106 tests across the `test_gateguard_fact_force*.py` files pass, with no skips or xfails.

Rubric verdicts: R1: fail, R2: pass, R3: pass, R4: pass, R6: pass, R7: pass, R8: pass, R9: fail, R10: pass, R11: pass, R12: pass, R13: pass.

## Blake

Findings: R5 (🟡 `find -delete` with no path), R6 (🟡 find fragment spans newlines), R15 (⚪ CHANGELOG shape, README unverified), R16 (⚪ mild scope growth). Three further Blake findings were auto-dismissed against the ledger (above).

What he verified: checkout and switch discard forms deny and branch forms allow (tests at hooks/tests/test_gateguard_fact_force.py:532-660). The eval payload, find-delete and env knob tests exist in the three sibling test files. The env knob is memoized, so an invalid regex warns once, and it is checked against quote-stripped text, so it covers `bash -c` payloads by recursion. He notes the test gate reported no parsed counts, so he could not confirm the suite is green from that block.

Rubric verdicts: B1: fail, B2: pass, B3: pass, B4: fail, B5: pass, B6: pass, B7: pass, B8: pass, B9: pass, B10: pass, B11: pass, B12: pass, B13: pass, B14: pass, B15: fail, B16: pass, B17: pass, B18: pass, B19: pass.

## Bob

Findings: R1 (🟠 shared with Alice), R2 (🟠 newline tokenizer regression), R7 (🟡 argument named `eval`), R8 (🟡 Git early return skips the operator-regex warning), R9 (🟡 design misstates test entry points), R10 (🟡 test file over 800 lines), R11 (🟡 VERIFY), R12 (🟡 KNOWN).

FIX:

- Git newline regression — hooks/gateguard_fact_force.py:182 — Preserve unquoted newlines as command boundaries and add a multiline allow regression.
- Multi-argument `eval` changes the inspected program — hooks/gateguard_fact_force.py:156 — Inspect the space-joined argument values Bash evaluates, update the fixture to assert the intended shell semantics, and correct the design and changelog.
- Argument named `eval` triggers recursion — hooks/gateguard_fact_force.py:150 — Restrict recursion to command-position `eval` and add a benign argument regression.
- Git denial suppresses the invalid-regex warning — hooks/gateguard_fact_force.py:159 — Validate the operator pattern before returning the Git verdict. Assert both the deny envelope and exactly one warning.
- Design misstates test entry points — docs/dev/project-management/designs/00004-close-gateguard-bash-bypasses-v1-design.md:29 — Describe the subprocess assertions in the test strategy.
- Main hook test file exceeds 800 lines — hooks/tests/test_gateguard_fact_force.py:817 — Move the Git discard cases into a sibling test module that shares `GateGuardTestCase`.

VERIFY:

- Git fail-first results conflict with the base diff — From the `4212a02785c4` worktree with HEAD's Git test file overlaid, check that its `HOOK` resolves inside that worktree and points to the base hook. Run `env -u GATEGUARD_BASH_EXTRA_DESTRUCTIVE uv run --no-project --with pytest python -m pytest -q hooks/tests/test_gateguard_fact_force.py -k 'test_denies_individually_quoted_checkout_tokens or test_denies_path_qualified_git_checkout_discard'` and confirm both fail at base and pass at HEAD.

KNOWN:

- The strengthened deep-`eval` test passes at the immediate base — Its purpose is to preserve the existing nested-deny behavior while the rework changes multi-argument handling.

Rubric verdicts: R1: fail, R2: fail, R3: pass, R4: pass, R6: pass, R7: pass, R8: pass, R9: fail, R10: fail, R11: pass, R12: pass, R13: fail.

Doubt rubric: D1: pass, D2: pass, D3: pass, D4: pass, D5: pass.

## Carl

Backend: gemini via the `copilot` CLI. One finding: R13 (🟡 `hooks/tests/test_gateguard_fact_force.py` at 823 lines exceeds the 800-line limit). Carl ran `dev/bin/release-checks` himself and reported it green, and independently reproduced the base-versus-HEAD behavior of the new Git tests.

Rubric verdicts: R1: pass, R2: pass, R3: pass, R4: pass, R6: pass, R7: pass, R8: pass, R9: pass, R10: pass, R11: pass, R12: pass, R13: fail.

Verdict: 16 findings
Tests: 280 passed, 0 failed, 0 skipped (suite run this cycle, `dev/bin/release-checks` exit 0, unittest summary "Ran 280 tests ... OK"; the counts parser does not read unittest's summary form, so the numbers are read from the gate log)
