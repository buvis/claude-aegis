---
prd: docs/dev/project-management/prds/done/00025-guard-force-push-by-words-v1.md
review: 9
date: 2026-12-26
head_sha: 84494465ee3e2c7bd292ccf9e122f1e5cb82a95b
codex_thread_id: 01a2ad9a-ab33-7351-8bb5-c0da9f115613
reviewers: alice,blake,bob
agents:
  alice: available
  blake: available
  bob: available
  carl: unavailable
dispatch_rows:
  bob: af264e87
  carl: 66770319
---

# Review: 00025-guard-force-push-by-words-v1

Diff range: `a19a696..8449446` (the only code commit is `8449446`)

codex_rung_guard: not fired

pack: ok

## Review Summary

No critical or high finding. PRD 00025 moves to `prds/done/`.

`8449446` closes R1 of review 8 for all four causes, and R2 of review 8. But it also lets some forced pushes pass that `a19a696` denied (R2, R3 and R4 below). They are rated medium, because no such command is in the local transcripts.

- Carl: unavailable. `gemini-3.8-flash` is not available on copilot; exit 1 on the run and on the one retry.
- All reviewers got the same severity scale. High: a force push that a person or an agent would write in daily work passes, also when no version denied it. Medium: only a contrived force push passes, or a harmless command is denied.
- The main session merged the rows by defect and measured the commands of R1 to R4 with three versions: before the PRD, `a19a696` and `8449446`.
- Known rows of reviews 7 and 8 were not raised again by Alice and Bob. They stay open for the triage of step 9.

### Answers to the two questions of the plan

- A forced push that `a19a696` denied and `8449446` allows: yes, three contrived kinds (R2, R3, R4).
- A verdict of a text with an exact reading: none changed. 30,362 random exact texts and 1592 real ones gave the same verdict, and the new check reads only `coarse_texts`. One limit: an exact outer text with a coarse payload, such as `bash -c '...'` with an array inside, can change, because the payload is a coarse text.

### Measured by the main session

- Real commands: 1615 different Bash commands of the local transcripts contain "push", 23 of them with a coarse reading. Both versions give the same verdict for each one.
- Random texts: 2267 coarse texts lost their denial. In the 60 that were printed, the denied words were mostly a `push` before the first `git`.
- Shape of R2 (an array that starts with `push`): 0 of 134,451 different Bash commands. Shape of R3 (a stray backslash before a line that starts with `git` or `push`): 0 of 134,430.
- Time of the order check: 0.013 s or less for four texts of about 300 KB.

## Consolidated Findings

PIPE stands for the pipe sign. "D D a" gives the verdicts before the PRD, at `a19a696` and at `8449446` (D denied, a allowed).

| Ref | Consensus | Severity | Issue | File | Task | Found By |
|-----|-----------|----------|-------|------|------|----------|
| R1 | [3/3] | 🟡 | New false denials in a coarse text, a a D: `a=(1); git push origin master && echo "built at $(date +%F)"`, `a=(1); git push origin main && git log PIPE tail -n +2`, `a=(1); git push; rm -f x`, a `git fetch --force` after `git log --grep 'push'`, and `a=(1); git status; echo "nothing to push yet"; rm -rf /tmp/x` with no push at all. `+%F` counts as a `+` refspec. The changelog does not name this price | hooks/block_force_push.py:125 | general | ALICE, BLAKE, BOB |
| R2 | [1/3] | 🟡 | Regression, D D a: a push in an array with a space or newline after the parenthesis, `args=( push --force origin main ); git "${args[@]}"`, because `push` stands before `git`. The form `args=(push --force origin main)` passes in all three versions | hooks/block_force_push.py:136 | general | ALICE |
| R3 | [2/3] | 🟡 | Regression: each backslash before a newline counts as a continuation, also in a comment or after another backslash, so `git` sticks to the word before it. A line `a=(1); # deploy\`, then `git push origin "$(git branch --show-current)" --force`, is D D a. `_CONTINUATION_RE` in the same file counts an escaped backslash correctly, but does not know comments | hooks/block_force_push.py:133 | general | ALICE, BLAKE |
| R4 | [1/3] | 🟡 | Regression, D D a: a substitution inside a flag group, `a=(1); git push origin main -u$(echo)f` and `-"$(true)"f` | hooks/block_force_push.py:134 | general | ALICE |
| R5 | [2/3] | 🟡 | Test gaps of the new rule. The tests stay green without the quote removal, and with `push` accepted before `git` (both confirmed by the main session). Alice reports the same for the splits at braces, at redirect signs and at backticks, for the brace in `_PLUS_NAME_RE`, for `.lower()` and for the need of a `git` word | hooks/tests/test_block_force_push_regressions.py:149 | general | ALICE, BOB |
| R6 | [1/3] | 🟡 | `comment_sign_inside_a_word` defines `f` and does not call it | hooks/tests/test_block_force_push_regressions.py:139 | general | BOB |
| R7 | [1/3] | 🟡 | `test_coarse_rows_have_a_coarse_reading` accepts any coarse payload, and it does not check the two coarse allow rows | hooks/tests/test_block_force_push_regressions.py:199 | general | BOB |
| R8 | [1/3] | 🟡 | `_is_forced_in_order` copies the words twice and looks for `push` twice; one iterator is enough | hooks/block_force_push.py:135 | general | BOB |
| R9 | [1/3] | 🟡 | `_SPLIT_RE` holds `\s`, which `str.split()` handles already | hooks/block_force_push.py:57 | general | BOB |
| R10 | [1/3] | 🟡 | A here-document for a program outside the plain-reader list is denied when it only mentions a force push, such as a PR body for `gh pr create --body-file -`. D D D | hooks/block_force_push.py:117 | Phase 2 | BLAKE |
| R11 | [1/3] | 🟡 | `git submodule foreach 'git push -f'` passes; a a a | hooks/shell_parse.py:590 | general | BLAKE |
| R12 | [2/3] | 🟡 | Three renamed tests pass against the old code. They keep existing behavior, and the new rows hold the regression coverage | hooks/tests/test_block_force_push.py:502 | general | BOB, mech-check |
| R13 | [1/3] | ⚪ | A git or a flag that only the shell can expand is not seen: `${GIT:-git} push -f`, `git push ${FORCE:+--force} origin`, `opts=(--force); git push origin master "${opts[@]}"`. The commands that the main session measured are a a a. Review 8 names this limit of design 1 | hooks/shell_parse.py:369 | general | BLAKE |
| R14 | [1/3] | ⚪ | Quoted commands for other runners are not read: `git rebase -x`, `script -c`, `tmux send-keys`, `env -S`, `runuser -c`, and `su` or `watch` behind `sudo -u NAME` | hooks/shell_parse.py:590 | general | BLAKE |
| R15 | [1/3] | ⚪ | The token check of a here-document with one long word takes 1 s at 200 KB and 5.7 s at 500 KB (measured by Blake) | hooks/block_force_push.py:230 | Phase 2 | BLAKE |

### Severity of R2 and R3

Both are regressions, and R2 also goes against the PRD risk "only the rows of the table may pass now". Alice rated both medium, and Blake rated R3 medium. The main session agrees, because no real command has either shape. The old denial of R2 was an accident of the segment check: the same array without the space always passed. A person who counts each regression as high can move the PRD back to `prds/hold/`.

### Not in the table

- Repeats of settled or known rows, all from Blake: the literal backslash-n in `printf` text, the `coarse_texts` field, the `git_calls` skips, the place of `TestGitCalls`, and behaviour beyond the PRD.
- The script merged R2 into R1, because both cite the same function. It also dismissed Blake's part of R1, and R11, R13 and R14, with ledger entries about other defects. The main session put them back.
- Bob asked for two checks. Both are done and pass. With the guard of `a19a696`, six of the new coarse rows fail. With one flattening pass, `nested_separators_in_an_unread_heredoc` fails.
- Correction to review 8: "The guard denies most of these today" about harmless flags behind a plain push is not true for the forms in R1.

## Alice

Raised R1, R2, R3, R4 and R5.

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

## Blake

Raised R1, R3, R10, R11, R13, R14, R15 and the repeats named above.

B1: fail
B2: fail
B3: pass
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

Raised R1, R5, R6, R7, R8, R9 and R12.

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

Verdict: 15 findings

The gate could not parse the unittest summary, so the count comes from its log of `dev/bin/release-checks` (`Ran 1182 tests`, `OK`, exit 0).

Tests: 1182 passed (suite run this cycle)
