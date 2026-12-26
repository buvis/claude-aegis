---
prd: docs/dev/project-management/prds/wip/00027-bound-bash-scan-time-v1.md
review: 2
date: 2026-12-26
head_sha: f968c0771fdfd7fc3402177e2b9fac51af389979
codex_thread_id: 01a2b411-3f41-7122-8875-3a0ef89a47cc
reviewers: alice,blake,bob
agents:
  alice: available
  blake: available
  bob: available
  carl: unavailable
dispatch_rows:
  bob: 85ffffe7
  carl: c66eb580
---

# Review: 00027-bound-bash-scan-time-v1

Diff range: `4020d7fc62188e38a795583c77c899e063a5fa5b..f968c0771fdfd7fc3402177e2b9fac51af389979`

codex_rung_guard: not fired

Carl: unavailable. The copilot backend refused model `gemini-3.8-flash` ("is not available") with exit 1, on the first run and on the one retry. The runner did not class it as permanent (exit 4), so he is not latched for the batch. This diff has no UI.

Context pack: ok. Consolidation: `consolidate_findings.py`. Edits to its output: the pipe characters in the pattern of R1 are written as words, and `mech-check` is added as finder to R8, which names the same tests as the replay line.

The script folded three findings into R1 because they name the same code. Two of them are the closing-quote defect or its near twin (Alice; Bob on `2>& 1` and `2>"/dev/null"`). The third is Blake's wider claim that an unparsed command with a tree path and any other `>` or the word `tee` is denied. The design accepts that over-denial. R6 is the same closing-quote defect as R1, in the truncated reading.

## Review Summary

Reviewed: 5 completed tasks (incremental: task 5, the cycle 1 rework)
PRDs checked: 00027-bound-bash-scan-time-v1

### Checks run by the coordinator

Verdicts of the redirect hook at the PRD base (80f47b2), at cycle 1 (4020d7f) and at HEAD:

- The HIGH finding of cycle 1 is resolved: every command it quoted is allowed at HEAD.
- R1 confirmed: both commands are allow, deny, deny. The two rows from Bob and the truncated row (R6) give the same three verdicts.
- R2: the command does write a file named `notes:`, but its verdicts are allow, deny, allow. The same command without the array is allowed at all three revisions, and so is `cd docs/dev/tmp/ && echo x > notes`. The PRD denies a redirect whose target matches `WORKING_DIR_RE`, and `notes:` does not. The exception needs a bare `name:` after the arrow, so it can never hide a target that holds a guarded path. Not a defect against the PRD.
- R5: the verdicts are allow, deny, allow. No guarded path is in the target.
- R7: the command that Bob proposes is denied at HEAD. Only the test row is missing.
- R8: resolved. With `unittest`, the new allow test fails for all seven rows against the cycle 1 hooks. The replay uses pytest, which hides failures that are only in subtests. The new deny test passes there by design: it pins verdicts that must not change.
- The dismissed Blake finding on here-documents, probed for five shapes: `{ bash; }`, `(bash)`, `source /dev/stdin`, `su` and `$BASH` were denied at the base and are allowed since cycle 1. The rework did not change them. The design names `source /dev/stdin` and a pipe into a group as accepted losses. It does not name a here-document on a group, on a subshell, on `su` or on `$BASH`, so the ledger reason of cycle 1 is too wide. The design's general reason (a tool convention, not a security boundary) still covers them. The gap is recorded as a deferred decision, so that it is visible at batch end.

## Consolidated Findings

| Ref | Consensus | Severity | Issue | File | Task | Found By |
|-----|-----------|----------|-------|------|------|----------|
| R1 | [3/3] | 🟡 | Residual of prior R1: in an unreadable command, a harmless redirect just before a closing quote is still denied, because the lookahead takes the quote as part of the target. `a=(1); bash -c "ls docs/dev/tmp/ 2>/dev/null"` and `f() { bash -c "ls docs/dev/tmp/ 2>&1"; }; f` are denied (run at HEAD). If fixed, allow one quote only when a word boundary (the present lookahead) follows it, so `/dev/null"$p"` stays denied | hooks/block_working_document_redirects.py:27 | 5 | ALICE, BLAKE, BOB |
| R2 | [1/3] | 🟠 | The arrow exception can remove a real redirect. In `a=(1); cd docs/dev/tmp/ && echo $(pwd) -> notes:` Bash writes to `notes:`. The regex removes the operator, and the recorded target lacks the directory prefix. Restrict the exception to inert text and add this denial case. | hooks/block_working_document_redirects.py:28 | 5 | BOB |
| R3 | [1/3] | 🟡 | A quoted command that a shell runs is not read as a payload, so the redirect guard allows it: `$SHELL -c 'echo x > docs/dev/tmp/y'`, and the same with `$BASH -c`, `runuser -c`, `flock /tmp/l -c` and `script -c` (all probed; `bash -c` is denied). `$SHELL -c 'git commit -m "wip"'` and `flock /tmp/l -c 'git commit -m "wip"'` also pass the commit check | hooks/shell_parse.py:604 | general | BLAKE |
| R4 | [1/3] | 🟡 | The commit check now skips commits from here-documents that a shell runs: `source /dev/stdin <<'EOF'`, `{ bash; } <<'EOF'`, `(bash) <<'EOF'` and `su <<'EOF'` with body `git commit -m "wip"` are all allowed, and `(bash) <<'EOF'` with a `fix:` commit gives no reminder. The spec allows only here-documents that no shell reads | hooks/validate_commit_msg.py:94 | 2 | BLAKE |
| R5 | [1/3] | 🟡 | The descriptor exception treats a backtick as an operand boundary. Bash concatenates an adjacent command substitution with the preceding digits, which can produce a filename. Remove the backtick from the boundary class and test a substituted filename. | hooks/block_working_document_redirects.py:27 | 5 | BOB |
| R6 | [1/3] | 🟡 | The truncated fallback still denies a harmless final `bash -c 'ls docs/dev/tmp/ 2>/dev/null'` after 70 distinct payloads. The closing quote prevents the `/dev/null` match. Handle the enclosing payload delimiter and add a truncated-read regression test. | hooks/block_working_document_redirects.py:55 | 5 | BOB |
| R7 | [1/3] | 🟡 | The mixed redirect test uses a literal guarded target that the record check can detect before the new regex runs. Add `a=(1); ls 2>&1; echo x > $(pwd)/docs/dev/tmp/y 2>/dev/null` to exercise the fallback with both harmless and real redirects. | hooks/tests/test_block_working_document_redirects.py:496 | 5 | BOB |
| R8 | [1/3] | 🟡 | The replay reports both new methods passing against `4020d7fc6218`. The denial method preserves existing behavior. Replay `test_allows_unreadable_read_whose_redirects_write_no_file` with unittest against that base and confirm individual failures for all three required allow cases, including `>&2`. | hooks/tests/test_block_working_document_redirects.py:483 | 5 | BOB, mech-check |
| R9 | [1/3] | ⚪ | Dispatch IDs `2b652264` and `a3ad302a` each have two completion records with conflicting elapsed times in both metrics files. The automation generates these records outside the redirect guard's scope. | docs/dev/project-management/autopilot/dispatch-metrics.jsonl:1030 | general | BOB |

### Auto-dismissed (ledger)

- BLAKE, high: the redirect guard allows writes from here-documents that a shell runs (`{ bash; }`, `(bash)`, loops, `source`, `su`, `at`, `parallel`, `$BASH`). File: hooks/shell_parse.py:443. Matched the cycle 1 entry; see the coordinator check above for the limit of that entry's reason.
- BLAKE, low: the commit check ignores `Reading.truncated`. File: hooks/validate_commit_msg.py:94. Reason: single voice; the design lists it as accepted.

## Alice

One finding: R1. She confirms that the HIGH finding of cycle 1 is resolved. Full text: `docs/dev/tmp/alice-output-00027c2.txt`.

R1: pass
R2: pass
R3: pass
R4: pass
R6: pass
R7: pass
R8: pass
R9: pass
R10: pass
R11: pass
R12: pass
R13: pass

## Blake

Five findings: R3, R4, one folded into R1, two auto-dismissed. Full text: `docs/dev/tmp/blake-output-00027c2.txt`.

B1: fail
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
B15: pass
B16: pass
B17: pass
B18: pass
B19: pass

## Bob

Codex (resumed thread), doubt and de-slop lens. FIX: R2, R5, R6, R7, one folded into R1. VERIFY: R8 (resolved above, not queued). KNOWN: R9.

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

Verdict: 9 findings
Tests: 1335 passed, 0 failed, 0 skipped (suite run this cycle with dev/bin/release-checks, exit 0; count read from the unittest summary in the gate log)
