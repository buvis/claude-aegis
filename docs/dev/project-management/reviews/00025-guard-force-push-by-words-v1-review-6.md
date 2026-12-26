---
prd: docs/dev/project-management/prds/hold/00025-guard-force-push-by-words-v1.md
review: 6
date: 2026-12-26
head_sha: af48ec8
codex_thread_id: 01a2ad9a-ab33-7351-8bb5-c0da9f115613
reviewers: alice,blake,bob
agents:
  alice: available
  blake: available
  bob: available
  carl: disabled
dispatch_rows:
  bob: 3589afb1
---

# Review: 00025-guard-force-push-by-words-v1

Diff range: `3ccad19..af48ec8`

codex_rung_guard: not fired

pack: ok

## Review Summary

Verification round for the fix of cycle 5. Carl was not dispatched: the model is still not available. The main session merged the rows by defect.

## Consolidated Findings

PIPE stands for the pipe sign. FIXED rows are fixed in the commit that follows `af48ec8`.

| Ref | Consensus | Severity | Issue | File | Task | Found By |
|-----|-----------|----------|-------|------|------|----------|
| R1 | [1/3] | 🟠 | FIXED. `xargs git push` with the flag in a here-string or here-document passed; the pre-PRD guard denied it | hooks/shell_parse.py:525 | general | BLAKE |
| R2 | [2/3] | 🟠 | FIXED. A substitution with inner parentheses still hid a glued force flag | hooks/block_force_push.py:173 | general | BOB, ALICE |
| R3 | [1/3] | 🟡 | FIXED. The substitution rewrite could match across quoted literals; the rewrite is removed | hooks/block_force_push.py:49 | general | BOB |
| R4 | [1/3] | 🟡 | A literal backslash-n in `printf` text joins the flag; the pre-PRD guard passed it too | hooks/shell_parse.py:500 | general | BLAKE |
| R5 | [1/3] | 🟡 | A plain push and `rm -f` in a coarse text are still denied | hooks/block_force_push.py:170 | general | BLAKE |
| R6 | [1/3] | 🟡 | The new tests have few allow rows for substitutions | hooks/tests/test_block_force_push_regressions.py:86 | general | BOB |
| R7 | [1/3] | 🟡 | The token check reads the same text twice when nothing is set apart | hooks/block_force_push.py:170 | general | BOB |
| R8 | [1/3] | 🟡 | A written text with an open quote is checked whole | hooks/block_force_push.py:116 | general | BOB |
| R9 | [1/3] | ⚪ | `git push $(echo -)f` passes; the pre-PRD guard denied it | hooks/block_force_push.py:131 | general | BLAKE |
| R10 | [1/3] | ⚪ | A wrapper flag value that names a text command hides the push; PRD 00028 adds value flags | hooks/shell_parse.py:348 | general | BLAKE |
| R11 | [1/3] | ⚪ | A script written to a file and run by the same command passes | hooks/block_force_push.py:104 | general | BLAKE |
| R12 | [1/3] | ⚪ | Differences from the PRD text: `git_calls` skips, `Reading` field, `-c` rule, extra payload sources | hooks/shell_parse.py:376 | general | BLAKE |

## Alice

Raised R2.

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

Raised R1, R4, R5, R9, R10, R11, R12.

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

Raised R2, R3, R6, R7, R8.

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
D1: pass
D2: pass
D3: pass
D4: pass
D5: pass

Verdict: 12 findings

The gate could not parse the unittest summary, so the count comes from a later run of `dev/bin/release-checks` (`Ran 1181 tests`, `OK`).

Tests: 1181 passed (suite run this cycle)
