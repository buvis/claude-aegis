---
prd: docs/dev/project-management/prds/hold/00025-guard-force-push-by-words-v1.md
review: 7
date: 2026-12-26
head_sha: 8d034d9
codex_thread_id: 01a2ad9a-ab33-7351-8bb5-c0da9f115613
reviewers: alice,blake,bob
agents:
  alice: available
  blake: available
  bob: available
  carl: disabled
dispatch_rows:
  bob: f80ea5f4
---

# Review: 00025-guard-force-push-by-words-v1

Diff range: `af48ec8..8d034d9`

codex_rung_guard: not fired

pack: ok

## Review Summary

Last round. Carl was not dispatched: the model is still not available. The main session merged the rows by defect. The fix of R1 came after this round and no reviewer checked it, so PRD 00025 stays in `prds/hold`.

## Consolidated Findings

PIPE stands for the pipe sign. FIXED rows are fixed in the commit that follows `8d034d9`.

| Ref | Consensus | Severity | Issue | File | Task | Found By |
|-----|-----------|----------|-------|------|------|----------|
| R1 | [2/3] | 🟠 | FIXED, not reviewed. A separator inside `$(...)` split `push` from its force flag; `af48ec8` denied it | hooks/block_force_push.py:189 | general | ALICE, BOB |
| R2 | [1/3] | 🟡 | A pipe into `xargs git push` with the flag in a here-document passes; the pre-PRD guard denied it | hooks/block_force_push.py:146 | general | ALICE |
| R3 | [1/3] | 🟡 | `xargs git tag push` and `xargs git stash push` with `-f` on stdin are denied | hooks/block_force_push.py:147 | general | BOB |
| R4 | [1/3] | 🟡 | The xargs check ignores quoting and stdin redirect order | hooks/block_force_push.py:146 | general | BOB |
| R5 | [1/3] | 🟡 | Quoted `doc;git` and `--force;x` arguments can read as a command and a flag in a coarse text | hooks/block_force_push.py:201 | general | BOB |
| R6 | [1/3] | 🟡 | Test gaps: the xargs commit message row and the allow rows for substitutions | hooks/tests/test_block_force_push_regressions.py:110 | general | BOB |
| R7 | [1/3] | 🟡 | Redundant tokenizing and argument copies | hooks/block_force_push.py:188 | general | BOB |
| R8 | [2/3] | 🟡 | `here_texts` is not reused by the two older readers | hooks/shell_parse.py:429 | general | ALICE, BOB |
| R9 | [1/3] | 🟡 | A written text with an open quote is checked whole | hooks/block_force_push.py:115 | general | BOB |
| R10 | [1/3] | 🟡 | A here-string keeps only its first word in a coarse reading; the pre-PRD guard passed it too | hooks/shell_scan.py:729 | general | BLAKE |
| R11 | [1/3] | 🟡 | A literal backslash-n in `printf` text joins the flag; the pre-PRD guard passed it too | hooks/shell_parse.py:506 | general | BLAKE |
| R12 | [1/3] | 🟡 | New false denials for echo text when an unrelated pipe is present | hooks/block_force_push.py:108 | general | BLAKE |
| R13 | [1/3] | 🟡 | A here-document in a variable or a script file that is then run passes; the pre-PRD guard denied it | hooks/shell_parse.py:523 | general | BLAKE |
| R14 | [1/3] | ⚪ | A wrapper flag value that names a text command hides the push; PRD 00028 adds value flags | hooks/shell_parse.py:347 | general | BLAKE |
| R15 | [1/3] | ⚪ | The token check does not join line continuations in one rare coarse form | hooks/block_force_push.py:188 | general | BLAKE |
| R16 | [1/3] | ⚪ | The untraced-pipe check ignores an escaped quote | hooks/shell_parse.py:540 | general | BLAKE |
| R17 | [1/3] | ⚪ | Differences from the PRD text: `Reading` field, `git_calls` skips, extra checks | hooks/shell_parse.py:392 | general | BLAKE |

## Alice

Raised R1, R2, R8.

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

## Blake

Raised R10, R11, R12, R13, R14, R15, R16, R17.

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

Raised R1, R3, R4, R5, R6, R7, R8, R9.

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

Verdict: 17 findings

The gate could not parse the unittest summary, so the count comes from a later run of `dev/bin/release-checks` (`Ran 1181 tests`, `OK`).

Tests: 1181 passed (suite run this cycle)
