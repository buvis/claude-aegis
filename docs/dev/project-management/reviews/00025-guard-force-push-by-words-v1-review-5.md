---
prd: docs/dev/project-management/prds/hold/00025-guard-force-push-by-words-v1.md
review: 5
date: 2026-12-26
head_sha: 3ccad19
codex_thread_id: 01a2ad9a-ab33-7351-8bb5-c0da9f115613
reviewers: alice,blake,bob
agents:
  alice: available
  blake: available
  bob: available
  carl: disabled
dispatch_rows:
  bob: 4d49c169
---

# Review: 00025-guard-force-push-by-words-v1

Diff range: `4d8ccc22552dd267efd66b609c04a70aa7dc5fdb..3ccad19`

codex_rung_guard: not fired

pack: ok

## Review Summary

Verification round for the fixes of cycle 4. Carl was not dispatched: the model is still not available. The main session merged the rows by defect.

## Consolidated Findings

PIPE stands for the pipe sign. FIXED rows are fixed after this round, in `af48ec8`.

| Ref | Consensus | Severity | Issue | File | Task | Found By |
|-----|-----------|----------|-------|------|------|----------|
| R1 | [1/3] | 🟠 | FIXED. A `$(...)` before a glued force flag hid the flag in a coarse reading | hooks/block_force_push.py:169 | general | ALICE |
| R2 | [2/3] | 🟡 | FIXED. The timeout test did not reach the parent cache | hooks/tests/test_block_force_push_regressions.py:136 | general | ALICE, BOB |
| R3 | [2/3] | 🟡 | A multi-line written text with an open quote is checked whole, which can join a plain push and `rm -f` | hooks/block_force_push.py:116 | general | ALICE, BOB |
| R4 | [1/3] | 🟡 | A glued mention in a stdin body for `gh -F -` is newly denied | hooks/block_force_push.py:169 | general | ALICE |
| R5 | [1/3] | 🟡 | A force flag glued to a redirect passes in a coarse reading; the pre-PRD guard passed it too | hooks/block_force_push.py:47 | general | ALICE |
| R6 | [1/3] | 🟡 | `builtin source <(...)` with a here-document passes | hooks/shell_parse.py:579 | general | ALICE |
| R7 | [1/3] | 🟡 | A here-document stored in a variable and then run passes | hooks/shell_parse.py:573 | general | BLAKE |
| R8 | [1/3] | 🟡 | A here-document written to a file that the same command runs passes | hooks/shell_parse.py:525 | general | BLAKE |
| R9 | [1/3] | 🟡 | A stderr redirect makes `written_texts` skip the text of a pipe | hooks/shell_parse.py:509 | general | BLAKE |
| R10 | [1/3] | 🟡 | A here-string keeps only its first word in a coarse reading; the pre-PRD guard passed it too | hooks/shell_scan.py:729 | general | BLAKE |
| R11 | [1/3] | 🟡 | New false denials for echo text piped to a reader that is not on the plain list | hooks/block_force_push.py:102 | general | BLAKE |
| R12 | [1/3] | 🟡 | `wc` counts as a reader that forwards its input | hooks/shell_parse.py:570 | general | BOB |
| R13 | [1/3] | 🟡 | `_read_test_operator` does not check that parentheses balance | hooks/shell_scan.py:673 | general | BOB |
| R14 | [1/3] | 🟡 | `_is_forced_by_tokens` and `_lines_to_check` tokenize the same text twice | hooks/block_force_push.py:114 | general | BOB |
| R15 | [1/3] | 🟡 | Small redundancy in the two here-document readers | hooks/shell_parse.py:522 | general | BOB |
| R16 | [1/3] | 🟡 | The changelog did not change with the rework; the existing entry covers the behavior | CHANGELOG.md:21 | general | BOB |
| R17 | [1/3] | ⚪ | A comment inside a multi-line `[[ ]]` that names a force push is denied | hooks/shell_scan.py:364 | general | ALICE |
| R18 | [1/3] | ⚪ | `env -u echo git push -f` and `sudo -g echo git push -f` pass; PRD 00028 adds value flags | hooks/shell_parse.py:347 | general | BLAKE |
| R19 | [1/3] | ⚪ | `git --shallow-file x push -f` passes; the PRD list omits this option | hooks/shell_parse.py:138 | general | BLAKE |
| R20 | [1/3] | ⚪ | A substitution glued to `--force` stays part of the flag word | hooks/block_force_push.py:71 | general | BLAKE |
| R21 | [1/3] | ⚪ | Differences from the PRD text: a fourth `Reading` field, `git_calls` skips, extra token checks | hooks/shell_parse.py:392 | general | BLAKE |

## Alice

Raised R1, R2, R3, R4, R5, R6, R17.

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

Raised R7, R8, R9, R10, R11, R18, R19, R20, R21.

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

Raised R2, R3, R12, R13, R14, R15, R16.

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

Verdict: 21 findings

The gate could not parse the unittest summary, so the count comes from a later run of `dev/bin/release-checks` (`Ran 1181 tests`, `OK`).

Tests: 1181 passed (suite run this cycle)
