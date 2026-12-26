---
prd: docs/dev/project-management/prds/hold/00025-guard-force-push-by-words-v1.md
review: 3
date: 2026-12-25
head_sha: c0bffd4e032ccb61028bde7e408b7a854c1f6ca5
codex_thread_id: 01a2ad9a-ab33-7351-8bb5-c0da9f115613
reviewers: alice,blake,bob
agents:
  alice: available
  blake: available
  bob: available
  carl: unavailable
dispatch_rows:
  bob: 4249a8fc
  carl: 2515d78c
---

# Review: 00025-guard-force-push-by-words-v1

Diff range: `4ba6b46938a2420b3f00b5496673e70a9a3933c9..c0bffd4`

codex_rung_guard: not fired

pack: ok

## Review Summary

Standalone run with the PRD in `prds/hold/`, so no tasks and no autopilot state.

### Agent Status

- Alice: available (consensus lens)
- Blake: available (blind, PRD-only lens)
- Bob: available (codex, resumed thread, doubt and de-slop lens)
- Carl: unavailable. `gemini-3.8-flash` is not available on copilot; exit 1 on the run and on the one retry.

### Consolidation notes

- `consolidate_findings.py` auto-dismissed Blake's critical finding (R0) as a match of an unrelated single-voice entry. That is wrong: the finding was reproduced. It is restored below.
- The other ledger dismissals stand.

## Consolidated Findings

PIPE stands for the pipe sign. Disposition: the fix is in commit `4d8ccc2`, or the row stays open below the critical and high bar.

| Ref | Consensus | Severity | Issue | File | Task | Found By |
|-----|-----------|----------|-------|------|------|----------|
| R0 | [1/3] | 🔴 | FIXED. A here-document of `su`, `sudo -s`, `$SHELL`, `at`, `source`, `.`, `parallel` or `xargs env` was not read; the pre-PRD guard denied it | hooks/shell_parse.py:567 | general | BLAKE |
| R2 | [1/3] | 🟠 | FIXED. A `cat` here-document in a substitution whose output runs was not read | hooks/shell_parse.py:575 | general | ALICE |
| R3 | [1/3] | 🟠 | FIXED. A here-document that passes through `sed`, `sort` or `tee` to a shell was not read | hooks/shell_parse.py:498 | general | BLAKE |
| R4 | [1/3] | 🟠 | FIXED. The compound-pipe check looked at the outer text only, not at nested payloads | hooks/block_force_push.py:94 | 10 | BOB |
| R1 | [2/3] | 🟡 | `_payloads` and `_runs_stdin` compute the shell and ssh calls twice | hooks/shell_parse.py:569 | general | ALICE, BOB |
| R5 | [1/3] | 🟡 | A writer with a stderr redirect to a file is skipped, so `echo git push -f 2>>err.log PIPE su` passes | hooks/shell_parse.py:503 | general | ALICE |
| R6 | [1/3] | 🟡 | FIXED. A `tee` here-document was token-checked only, so a glued separator passed | hooks/shell_parse.py:494 | general | ALICE |
| R7 | [1/3] | 🟡 | FIXED. The check of a written here-document joined its lines | hooks/block_force_push.py:141 | general | ALICE |
| R8 | [2/3] | 🟡 | The quoted-`git` re-read memory fix has no performance test | hooks/block_force_push.py:131 | general | ALICE, BOB |
| R9 | [2/3] | 🟡 | A quoted `git` that is only data can still be denied | hooks/block_force_push.py:126 | general | ALICE, BOB |
| R10 | [1/3] | 🟡 | FIXED. The Force Push rule did not state the coarse check for unread consumers | rules/development-workflow.md:41 | general | ALICE |
| R11 | [1/3] | 🟡 | The `push` text test is written twice | hooks/block_force_push.py:139 | general | ALICE |
| R12 | [1/3] | 🟡 | `Reading` has a fourth field that the PRD does not list; the design defines it | hooks/shell_parse.py:385 | general | BLAKE |
| R13 | [2/3] | 🟡 | One unknown reader turns on the token check for every writer, also outside its pipe | hooks/shell_parse.py:515 | general | ALICE, BOB |
| R14 | [1/3] | 🟡 | `echo "git stash push -f" PIPE bash` is denied | hooks/block_force_push.py:95 | 10 | BOB |
| R15 | [1/3] | 🟡 | A force-looking substitution in an option value is denied | hooks/block_force_push.py:99 | 11 | BOB |
| R16 | [1/3] | 🟡 | Exactly 64 calls count as cut off | hooks/shell_parse.py:526 | 11 | BOB |
| R17 | [1/3] | 🟡 | `written_texts` joins words before a size limit applies | hooks/shell_parse.py:507 | 10 | BOB |
| R18 | [1/3] | 🟡 | Git calls are enumerated three times | hooks/block_force_push.py:86 | 11 | BOB |
| R20 | [1/3] | 🟡 | The `pipe_inside_quotes` row redirects its only writer, so it cannot fail | hooks/tests/test_block_force_push_regressions.py:37 | 10 | BOB |
| R22 | [1/3] | 🟡 | The fail-first replay collected no test of the new file | hooks/tests/test_block_force_push_regressions.py:42 | general | BOB |
| R23 | [1/3] | 🟡 | Every `echo` in a substitution is read as a command, so a commit message built that way can be denied | hooks/shell_parse.py:575 | 10 | ALICE, BOB |
| R24 | [1/3] | 🟡 | A bash array or a function definition gives a coarse reading, so a plain push followed by `rm -f` is denied; kept by design | hooks/block_force_push.py:89 | general | BLAKE |
| R25 | [1/3] | ⚪ | The project capsule shows PRD 00029 as work in progress | docs/dev/project-management/meta/project-capsule.md:54 | general | BOB |
| R26 | [1/3] | ⚪ | `git_calls` also skips words that start with `$` or a backtick | hooks/shell_parse.py:369 | general | BLAKE |
| R27 | [1/3] | ⚪ | `su -lc'...'` with the argument attached to the flag is not read | hooks/shell_parse.py:543 | general | BLAKE |
| R28 | [1/3] | ⚪ | `sudo -u grep git push -f` is allowed | hooks/shell_parse.py:339 | general | BLAKE |

### Checks the main session ran

- Three versions compared through the hook: before the PRD, before `519633f`, and at HEAD. The 16 here-document forms of R0, R2 and R3 were denied before the PRD and allowed at both later versions.
- The high findings that cycle 2 deferred are denied at HEAD: compound pipes, stdin readers, `( )` groups, `$'...'` spelling. The cycle 1 cap finding (64 `git` words before `-exec`) is denied too.
- One cycle 1 high was still open: a test expression with parentheses gave a coarse reading. Fixed in `4d8ccc2`. One row of `test_shell_scan.py` moved from refused to parsed, as the 00025 design asks.
- R22: the 21 new rows failed against the code before `4d8ccc2`.

## Alice

Raised R1, R2, R5, R6, R7, R8, R9, R10, R11, R13, R23.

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

Raised R0, R3, R12, R13, R24, R26, R27, R28.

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

Raised R1, R4, R8, R9, R13, R14, R15, R16, R17, R18, R20, R22, R23, R25.

R1: fail
R2: fail
R3: pass
R4: fail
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

Verdict: 28 findings

The gate could not parse the unittest summary, so the count comes from its log (`Ran 1180 tests`, `OK`, exit 0).

Tests: 1180 passed (suite run this cycle)
