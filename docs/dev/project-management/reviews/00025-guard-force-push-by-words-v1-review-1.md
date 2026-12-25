---
prd: docs/dev/project-management/prds/wip/00025-guard-force-push-by-words-v1.md
review: 1
date: 2026-12-25
head_sha: 0785413fb96cfba8f7d8732ceccd95a67c802ef0
codex_thread_id: 01a2ad9a-ab33-7351-8bb5-c0da9f115613
reviewers: alice,blake,bob
agents:
  alice: available
  blake: available
  bob: available
  carl: unavailable
dispatch_rows:
  bob: 7a043488
  carl: a93e531f
---

# Review: 00025-guard-force-push-by-words-v1

Diff range: `1ed78f74a168d3346fec35cd017272067a3f771a..0785413fb96cfba8f7d8732ceccd95a67c802ef0`

codex_rung_guard: not fired

pack: ok

## Review Summary

Reviewed: 9 completed tasks (full review)
PRDs checked: 00025-guard-force-push-by-words-v1

### Agent Status

- Alice: ✅ Available (native Claude subagent, consensus lens)
- Blake: ✅ Available (native Claude subagent, blind/PRD-only lens)
- Bob: ✅ Available (codex, doubt lens + de-slop, rubric D1-D5)
- Carl: ⚠️ Unavailable: gemini-run backend copilot, model gemini-3.8-flash, exit 1 twice (first run and the one retry): "Model gemini-3.8-flash is not available". Not the permanent exit-4 class, so Carl is not latched for the batch.
- Eve: ⏸️ Disabled: resolved doubt reviewer is `codex`, and no task was implemented by codex.

Consensus engine: `legacy` (single Alice subagent).

### Consolidation notes

- **The final merge was model-side.** `consolidate_findings.py` ran, but it folded about ten different defects of `hooks/shell_parse.py` into one row and kept some pairs apart (call cap, truncation, `push` shortcut, open-quote test). The main session split and merged them by defect.
- When reviewers gave one defect different severities, the row has the highest one. R4 was Low for Alice and High (KNOWN) for Bob; R5 the same.
- Bob's two VERIFY items were checked in this session (R18 and R23), so none is queued.
- Cycle 1: no earlier checks file, nothing is carried forward.

### Checks the main session ran

- **Guard probes.** Every allowed command named in R1 to R4 (except the `$SHELL` and `source <(...)` forms, which are Blake's) ran through the hook at HEAD and exits 0. All unquoted `echo` forms of R1 and the forms of R4 are still denied by the earlier token logic (`_is_forced_by_tokens`), so they are regressions.
- **Old against new guard.** On generated one-command pushes (wrappers, git spellings, global options, force forms), the only real pushes that lost their denial are those of R4. The other lost denials use options that git does not take with a separate value (`--exec-path x`, `--list-cmds x`, `--super-prefix x`).
- **Python 3.13.** `test_shell_*.py`: 350 tests, OK.

## Consolidated Findings

| Ref | Consensus | Severity | Issue | File | Task | Found By |
|-----|-----------|----------|-------|------|------|----------|
| R1 | [3/3] | 🟠 | Text that `echo` or `printf` writes and a shell then runs is no longer read, so a forced push passes that the base denied. Substitution forms: `$(echo git push -f)`, the backtick form, `eval $(echo git push -f)`, `bash <(echo git push -f)`, `source <(echo git push -f)`. Pipe forms (written here with PIPE for the pipe sign): `{ echo git push -f; } PIPE bash`, `echo git push -f PIPE (bash)`, `PIPE tee log PIPE bash`, `PIPE xargs env`, `PIPE ssh host`, `PIPE sudo -s`, `PIPE $SHELL`. The text-command exception of `invocations` drops the inner words. The PRD risk section allows only the deny-to-pass rows of its table to newly pass. Fix: when the output of an `echo` or `printf` command can be run (the command is inside a substitution, or something reads it through a pipe), read its arguments joined with spaces as a payload; keep plain `echo git push -f` allowed; add one named hook test for each form | hooks/shell_parse.py:307 | 6 | ALICE, BLAKE, BOB |
| R2 | [3/3] | 🟠 | Payloads accepted within the limits are never scanned when a later payload hits a limit, because the `break` also ends the outer worklist. `bash -c "git push -f"` followed by 64 commands `ssh h aN` (715 characters) is allowed, and nothing gates `truncated` until PRD 00026. Fix: at a limit stop accepting new payloads, set `truncated`, but still scan the payloads already accepted (they are inside the 1,000,000 character budget); keep the 1.5 s limit for 300 KB of `eval `; the two tests that pin unscanned accepted payloads change with the fix; add a hook test for the command above | hooks/shell_parse.py:481 | 6 | ALICE, BLAKE, BOB |
| R3 | [2/3] | 🟠 | `_shell_argument` takes the operand of `o` or `O` only when the letter is last in a short flag group. `bash -euoc pipefail 'git push -f'` and `bash -oe pipefail -c 'git push -f'` are allowed, and bash runs the push. Fix: take the operand for an `o` or `O` anywhere in a single-dash or plus group, and add both forms as test rows | hooks/shell_parse.py:370 | 6 | ALICE, BOB |
| R4 | [2/3] | 🟠 | A quoted or escaped `git` that is not the command word is not a call, so pushes that the base denied now pass: `exec "git" push -f`, `exec \git push -f`, `env -u X \git push -f`, `sudo -u bob "git" push -f`, `docker exec c "git" push -f`. The call rule of the PRD causes this, and its risk section forbids it. Fix in the guard, not in `invocations` (whose contract stays): also judge a quoted word whose path basename is git, when the command word is not a text command and `push` follows the global options; add named hook tests, and keep `echo "git" push -f` allowed | hooks/block_force_push.py:61 | 8 | ALICE, BOB |
| R5 | [2/3] | 🟠 | The cap of 64 calls for each command drops later calls without a signal, so 64 words `git` before `-exec git push --force` hide the push. The base denied it | hooks/shell_parse.py:316 | 5 | ALICE, BOB |
| R6 | [1/3] | 🟠 | Grouped parentheses inside `[[ ... ]]` give a coarse reading, although the design of prerequisite B asks for the exact reading also when the test holds parentheses. Handle grouping in the test scanner and move the grouped row from the refused rows to the parsed rows | hooks/tests/test_shell_scan_bash.py:155 | 2 | BOB |
| R7 | [2/3] | 🟡 | `main` allows any command without the literal text `push` before the reader runs. `git pu"sh" -f`, `git p\ush --force` and `git pu''sh --mirror` exit 0 from the hook, while `is_force_push` returns True for each. Fix: make the shortcut look at the text without quotes, backslashes and line continuations, or drop it; add hook tests for the split words | hooks/block_force_push.py:91 | 8 | BLAKE, BOB |
| R8 | [3/3] | 🟡 | `git_calls` skips a leading word that starts with a backtick. That is an extension to the contract, and no test covers it. Add a regression row with a backtick substitution before the subcommand | hooks/shell_parse.py:337 | 7 | ALICE, BLAKE, BOB |
| R9 | [2/3] | 🟡 | Two named critical scenarios of the PRD have no hook-level test: `git add -A;git push -f`, and `echo "x; git push -f` with an open quote. Both are denied when probed. Add tests that check exit 2 and the block message | hooks/tests/test_block_force_push.py:226 | 8 | BLAKE, BOB |
| R10 | [2/3] | ⚪ | The README hook table lists only `--force`, `-f`, `--force-with-lease` and `+refspec`. It omits `--mirror`, the shortened forms and nested commands | README.md:21 | 9 | ALICE, BLAKE |
| R11 | [1/3] | 🟡 | A second check runs the earlier token logic on every coarse text and brings back false denials: after `echo "${X:-$(date)}";` or `function f { :; };`, a plain push followed by `rm -f build.log`, `echo git push -f` and `git stash push -f` are denied | hooks/block_force_push.py:69 | general | BLAKE |
| R12 | [1/3] | 🟡 | `_payloads` groups calls by program type and loses the first-seen order within a command: `eval bash -c pwd` queues `pwd` before `bash -c pwd` | hooks/shell_parse.py:428 | 6 | BOB |
| R13 | [1/3] | 🟡 | The truncation test places the forced payload after 300 fillers, so it never enters `Reading.texts`. The case of an accepted but unscanned payload is missing | hooks/tests/test_block_force_push.py:455 | 8 | BOB |
| R14 | [1/3] | 🟡 | The wrapper test derives its expected names from the production `WRAPPERS` table, so removing a wrapper also removes its test case | hooks/tests/test_shell_read.py:114 | 4 | BOB |
| R15 | [1/3] | 🟡 | `invocations` wraps a tuple slice in another `tuple()` call | hooks/shell_parse.py:314 | 5 | BOB |
| R16 | [1/3] | 🟡 | The shortest mirror-prefix test repeats a command that `assert_every_prefix_denied` already runs | hooks/tests/test_block_force_push.py:352 | 8 | BOB |
| R17 | [1/3] | 🟡 | The rule promises that every genuine force push takes a human action, although the design permits incomplete readings. State the detection limits | rules/development-workflow.md:41 | 9 | BOB |
| R18 | [1/3] | 🟡 | [MECH] Eleven tests of the git reader pass in the base replay, although the base has no `git_calls` | hooks/tests/test_shell_git.py:12 | 7 | BOB, mech-check |
| R19 | [1/3] | ⚪ | The attached form `su -c'git push -f'` is not read as a payload (same verdict at the base) | hooks/shell_parse.py:418 | 6 | ALICE |
| R20 | [1/3] | ⚪ | `Reading` has a fourth field, `coarse_texts`, that the PRD does not define | hooks/shell_parse.py:353 | general | BLAKE |
| R21 | [1/3] | ⚪ | Here-documents and here-strings are read for `ssh` calls too. The PRD lists them for shells only | hooks/shell_parse.py:434 | general | BLAKE |
| R22 | [1/3] | ⚪ | `_shell_argument` departs from the flag rules of `_find_shell_c_payload`: it accepts `c` anywhere in a short group and keeps reading flags after `-c` | hooks/shell_parse.py:367 | general | BLAKE |
| R23 | [1/3] | ⚪ | The release result does not name both required Python versions | hooks/tests/test_shell_git.py:1 | 7 | BOB |

## Alice

Raised R1, R2, R3, R4, R5, R8, R10, R19.

R1: fail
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

## Blake

Raised R1, R2, R7, R8, R9, R10, R11, R20, R21, R22.

B1: fail
B2: fail
B3: fail
B4: pass
B5: pass
B6: fail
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

Raised R1, R2, R3, R4, R5, R6, R7, R8, R9, R12, R13, R14, R15, R16, R17, R18, R23. R4 and R5 and his part of R2 and R7 were in his KNOWN bucket, R18 and R23 in VERIFY.

R1: fail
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
D1: pass
D2: pass
D3: pass
D4: pass
D5: pass

Verdict: 23 findings

The gate could not parse the unittest summary, so the count below comes from its log (`Ran 1140 tests`, `OK`, exit 0).

Tests: 1140 passed (suite run this cycle)
