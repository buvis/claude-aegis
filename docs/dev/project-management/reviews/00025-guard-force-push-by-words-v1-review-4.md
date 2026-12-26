---
prd: docs/dev/project-management/prds/hold/00025-guard-force-push-by-words-v1.md
review: 4
date: 2026-12-25
head_sha: 4d8ccc22552dd267efd66b609c04a70aa7dc5fdb
codex_thread_id: 01a2ad9a-ab33-7351-8bb5-c0da9f115613
reviewers: alice,blake,bob
agents:
  alice: available
  blake: available
  bob: available
  carl: disabled
dispatch_rows:
  bob: 6f6bade8
---

# Review: 00025-guard-force-push-by-words-v1

Diff range: `c0bffd4e032ccb61028bde7e408b7a854c1f6ca5..4d8ccc22552dd267efd66b609c04a70aa7dc5fdb`

codex_rung_guard: not fired

pack: ok

## Review Summary

Verification round for the fixes of cycle 3. Carl was not dispatched: the model is still not available. The main session merged the rows by defect.

## Consolidated Findings

PIPE stands for the pipe sign. FIXED rows are fixed in the commit that follows `4d8ccc2`.

| Ref | Consensus | Severity | Issue | File | Task | Found By |
|-----|-----------|----------|-------|------|------|----------|
| R1 | [1/3] | 🔴 | FIXED. In a coarse reading, a force flag glued to a separator passed | hooks/block_force_push.py:144 | general | BLAKE |
| R2 | [2/3] | 🟠 | FIXED. The substitution check read the parent once for each child and could exceed the hook timeout | hooks/shell_parse.py:573 | general | ALICE, BOB |
| R3 | [1/3] | 🟠 | FIXED. A `#` after `(` in `[[ ]]` was read as a comment and hid the rest of the line | hooks/shell_scan.py:642 | general | ALICE |
| R4 | [1/3] | 🟠 | FIXED. `bash <(grep . <<EOF)` was not followed | hooks/shell_parse.py:567 | general | ALICE |
| R5 | [1/3] | 🟠 | FIXED. An unread here-document missed glued separators | hooks/block_force_push.py:95 | general | BOB |
| R6 | [2/3] | 🟡 | FIXED. `.`, `eval` and `source` matched as any word of the parent | hooks/shell_parse.py:573 | general | ALICE, BOB |
| R7 | [1/3] | 🟡 | FIXED. The line check lost a quoted argument that spans lines | hooks/block_force_push.py:100 | general | ALICE |
| R8 | [2/3] | 🟡 | FIXED. The line join ignored escaped backslashes and had no test | hooks/block_force_push.py:100 | general | ALICE, BOB |
| R9 | [1/3] | 🟡 | A here-document stored in a variable and then run passes | hooks/shell_parse.py:567 | general | ALICE |
| R10 | [1/3] | 🟡 | `git` counts as a plain reader also when stdin becomes its arguments or output | hooks/shell_parse.py:524 | general | ALICE |
| R11 | [1/3] | 🟡 | A plain push and `rm -f` in a coarse text are still denied | hooks/block_force_push.py:90 | general | BLAKE |
| R12 | [1/3] | 🟡 | A literal backslash-n in `printf` text joins the flag; the pre-PRD guard passed it too | hooks/shell_parse.py:495 | general | BLAKE |
| R13 | [1/3] | 🟡 | The heuristics deny mentions that the PRD does not ask to deny | hooks/block_force_push.py:95 | general | BLAKE |
| R14 | [1/3] | 🟡 | `_read_test_operator` does not check that parentheses balance | hooks/shell_scan.py:642 | general | BOB |
| R15 | [1/3] | 🟡 | Small redundancy in the two here-document readers | hooks/shell_parse.py:523 | general | BOB |
| R16 | [1/3] | 🟡 | The changed double-bracket test passes against the old code in the replay | hooks/tests/test_shell_scan.py:277 | general | BOB |
| R17 | [1/3] | ⚪ | `Reading` has a fourth field | hooks/shell_parse.py:382 | general | BLAKE |
| R18 | [1/3] | ⚪ | `sudo -u echo git push -f` passes; PRD 00028 adds value flags | hooks/shell_parse.py:316 | general | BLAKE |

## Alice

Raised R2, R3, R4, R6, R7, R8, R9, R10.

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

Raised R1, R11, R12, R13, R17, R18.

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

Raised R2, R5, R6, R8, R14, R15, R16.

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

Verdict: 18 findings

The gate could not parse the unittest summary, so the count comes from its log (`Ran 1180 tests`, `OK`, exit 0).

Tests: 1180 passed (suite run this cycle)
