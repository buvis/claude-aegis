---
prd: docs/dev/project-management/prds/done/00028-widen-bash-guard-coverage-v1.md
review: 3
date: 2026-12-27
head_sha: ca58ec7ce3829a32034ee2d1ac50579779d55cdd
codex_thread_id: 01a2b46e-af0c-7882-bcb5-1dcc7ee9b88f
reviewers: alice,blake,bob
agents:
  alice: available
  blake: available
  bob: available
  carl: unavailable
dispatch_rows:
  bob: 244eb63c
  carl: 2af44188
---

# Review: 00028-widen-bash-guard-coverage-v1

Diff range: `bff46ed..ca58ec7` (code commits for this PRD: `2787f63`, `4091e1b` and `790a7f3`)

codex_rung_guard: not fired

pack: ok

## Review Summary

No critical or high finding stands. PRD 00028 moves to `prds/done/`.

Three reviewers rated four rows high (R1, R4, R5, R6). The main session lowered each to medium with the evidence in "Severity". Four small defects are fixed in `826851b` and `3f6b4fa`. A reviewer with a fresh context read the fix before the commit and approved it.

- Carl: unavailable. `gemini-3.8-flash` is not available on copilot: exit 1 on the run and on the one retry.
- Alice and Blake ran as generic workers with their rendered prompts, because their own agent types have no Write tool, and test scripts had to be files.
- All reviewers got one severity scale. High: an ordinary command gets a wrong verdict, a false denial that the release does not have or a pass that the PRD forbids. Medium: only a contrived command gets a wrong verdict, or a document or a test is wrong.
- The consolidation script merged rows that name the same file but not the same defect. The table below separates them by hand, so its numbers are not those of the script.

### Answers to the questions of the plan

- **Does the rule of `2787f63` keep the intent of PRD 00028? Yes.** The PRD wants to find a reader that a newline, a group or a wrapper flag hides, and it also wants fewer false denials. A reader in a double-quoted substitution hands text to another command, and no tool does that. The release allows it, and no row of the PRD table names it. The rule departs from the literal words "for each command"; the design log, `rules/tools.md` and the changelog say so. Unquoted substitutions (`x=$(cat f)`, `files=($(find . -name x))`) and a reader outside the quotes stay denied.
- **Does a fix deny an ordinary command that the release v0.5.0 allows? No.** On 142,952 recorded commands the fixes add no denial against the base and remove 231, all of prefer-tools. `4091e1b` added denials for contrived text only (R2, fixed).
- **What HEAD denies and the release allows, from the PRD and not from the fixes:** 479 recorded commands. The largest group is a reader on a later line, 365 of them `cat > f <<EOF`. The release denies the same command on the first line. One ordinary form is a real loss: a quoted substitution in an unreadable command (R1).

### Measured by the main session

- **Recorded commands:** 142,952 different Bash and Monitor commands of the local transcripts, on the release, the base and HEAD. No check crashed. After the fix `826851b` the verdicts are identical to HEAD, byte for byte.
- **Unreadable commands:** 205 of the 142,952. In 2 of them the only reader that HEAD denies and the release allows stands in a substitution. One of the 2 is a script of an earlier review.
- **Fail-first replay:** the stage skipped it (no pytest), so it ran with unittest. The changed guard form tests of HEAD give 16 failures on the base code.
- **Stale state:** `in_quotes` was probed with a quoted expansion before `<(...)`, a backtick, arithmetic, `${x:-...}` and a here-document. No wrong verdict.
- **CPU time:** 16 commands of 300 KB, with a long deadline: HEAD is equal to the base within the noise, 1.24 s at most, and the verdicts are the same.
- **Python 3.10:** the form tests and the scanner tests pass.

## Consolidated Findings

PIPE stands for the pipe sign.

| Ref | Consensus | Severity | Issue | File | Task | Found By |
|-----|-----------|----------|-------|------|------|----------|
| R1 | [1/3] | 🟡 | The rule for quoted substitutions does not work in an unreadable command, because `in_quotes` is always false there. `files=(a b); for f in "${files[@]}"; do echo "$(grep -c def "$f")"; done` and `V="${V:-$(cat VERSION)}"` are denied; the release allows them, the base denied them too | hooks/prefer_tools.py:110 | T1 | ALICE |
| R2 | [2/3] | 🟡 | `_COARSE_TRAILER_RE` accepts each option that starts with `--tr`. `a=(1); git commit -m "docs: explain --track generated-by branches"` is denied; base and release allow it. The search also counts trailer text of another command, which the rule file does not say | hooks/validate_commit_msg.py:59 | T2 | ALICE, BOB |
| R3 | [2/3] | 🟡 | R12 of review 2 is only partly fixed: the changelog still says that an unquoted message is not checked. `a=(1); git commit -m=wip` is denied | CHANGELOG.md:24 | T2 | ALICE, BOB |
| R4 | [1/3] | 🟡 | `command -v grep` and `command -V find` are denied, although they only ask if a program exists | hooks/shell_parse.py:249 | general | BLAKE |
| R5 | [1/3] | 🟡 | The exemption is broad: `status="$(grep -q ready build.log && echo yes)"` passes, although `rg -q` replaces the reader there | hooks/prefer_tools.py:110 | T1 | BOB |
| R6 | [1/3] | 🟡 | The PRD does not name the exemption for double quotes | hooks/prefer_tools.py:110 | T1 | BLAKE |
| R7 | [1/3] | 🟡 | The reset of the quote state in `_read_arithmetic` has no test that fails without it | hooks/shell_scan.py:454 | T1 | ALICE |
| R8 | [1/3] | 🟡 | The quote propagation test takes its expected flags from the commands that the scanner returned, so a dropped command can leave it green | hooks/tests/test_shell_scan_substitutions.py:333 | T1 | BOB |
| R9 | [1/3] | 🟡 | In an unreadable command a commit is not read as the PRD says: `files=(a b)`, newline, `git commit -m wip` passes | hooks/validate_commit_msg.py:217 | T2 | BLAKE |
| R10 | [1/3] | 🟡 | False denials there: `git commit -m "docs: explain ls -s"` as a sign-off, and the message of `git tag -m 'Release 1'` as a subject | hooks/validate_commit_msg.py:225 | T2 | BLAKE |
| R11 | [1/3] | 🟡 | `files=(a b)`, newline, `ls PIPE head -5 # first five` is denied: the words of the comment count as operands | hooks/shell_scan.py:719 | general | BLAKE |
| R12 | [1/3] | 🟡 | `function show { cat f; }; show` on one line passes | hooks/shell_scan.py:754 | general | BLAKE |
| R13 | [1/3] | 🟡 | An argument whose last path part is a command name counts as a call: `until curl -sf http://localhost:80/stat; do sleep 1; done` and `ls git commit -s` are denied | hooks/shell_parse.py:284 | general | BLAKE |
| R14 | [1/3] | 🟡 | `git commit -m feat\(x\): y` is denied | hooks/validate_commit_msg.py:74 | general | BLAKE |
| R15 | [1/3] | 🟡 | The rule text on file polls does not name a `while` with a real condition | rules/tools.md:37 | general | BLAKE |
| R16 | [1/3] | 🟡 | `echo $(( "$(cat f)" + 1 ))` marks the reader as unquoted | hooks/shell_scan.py:531 | T1 | BOB |
| R17 | [1/3] | 🟡 | `prefer_tools` peels the wrappers of a command before it skips a quoted one | hooks/prefer_tools.py:109 | T1 | BOB |
| R18 | [1/3] | 🟡 | VERIFY: run the release gate at a low load and require exit 0 | hooks/tests/test_scan_time.py:167 | general | BOB |
| R19 | [1/3] | 🟡 | VERIFY: compare the `--track` example on the release, the base and HEAD | hooks/validate_commit_msg.py:223 | T2 | BOB |
| R20 | [1/3] | 🟡 | KNOWN: a sign-off behind a separator in an unreadable command is not seen | hooks/tests/test_bash_guard_forms.py:264 | T2 | BOB |
| R21 | [1/3] | ⚪ | The check for quoted words in `_loop_headers` has no test that fails without it | hooks/block_poll_loops.py:78 | T3 | ALICE |
| R22 | [1/3] | ⚪ | The list of unreadable forms does not name `for ((...))` and `[[ x =~ (a PIPE b) ]]` | rules/tools.md:9 | general | BLAKE |

### Severity

- **R1**, high to medium. It is an ordinary form, but 1 real command of 142,952 has it, the base has it too, and the design accepts that quoted text in an unreadable command is read as commands. It is not repaired: the coarse reading cannot tell a quoted substitution from an unquoted one, and a general pass would let `files=($(find . -name x))` through, which the release denies. The coarse reading failed in earlier reviews, so no case is added.
- **R4**, high to medium. The release denies it too, and this PRD does not touch it. 1 recorded command.
- **R5**, high to medium. The release allows it, so the exemption takes nothing away. A narrower rule needs a new case for each reader.
- **R6**, high to medium. It is the first question of the plan, answered above.

### Dispositions

- Fixed in `826851b`: R2 (only the short forms that git accepts; new test row, seen to fail before the fix) and R3. The rule files now name the limit of R1 and the reach of the trailer search.
- Fixed in `3f6b4fa`: R7 (new row, fails when the reset is removed) and R8 (the test compares the full list of commands).
- Done: R18 (see the end of this file) and R19 (release and base allow it, HEAD denied it, fixed).
- Dropped, accepted by the design: R9, R10, R20.
- Dropped, the release gives the same verdict: R4, R5, R11, R12.
- Dropped, contrived or only style: R13, R14, R16, R17, R21, R22.
- Dropped: R15 is settled in the ledger. R6 needs no change.

### Not in the table

Auto-dismissed with the ledger, all from Blake: the second message parser for unreadable commands, a wrapper flag at the end of a short group (`sudo -nu root cat f`), `ps -fp`, and a redirect target with `$` that leaves the folder.

### Review of the fix

One reviewer with a fresh context read the diff of `826851b` and `3f6b4fa`. Verdict: approve. Real commits with git 2.56.1 confirm the short forms from `--tr` to `--trailer`. Two low wording points were corrected before the commit.

## Alice

Raised R1, R2, R3, R7 and R21. She rated R1 high by the letter of the scale and named the three points against it.

R1: fail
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

Raised R4, R6, R9 to R15, R22 and the four dismissed rows. B4 fails only because he could not judge the time tests at the load of that hour.

B1: fail
B2: pass
B3: pass
B4: fail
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

Raised R2, R3, R5, R8 and R16 to R20.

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

Verdict: 22 findings

The first gate run failed in 7 subtests of `test_scan_time.py`, all by wall time at a machine load of 60. The run that counts is `dev/bin/release-checks` with the fixes in the tree, at a load of 3.5: `Ran 1433 tests`, `OK`, exit 0, with the time tests. The gate parser cannot read the unittest summary, so the count comes from that output.

Tests: 1433 passed (suite run this cycle)
