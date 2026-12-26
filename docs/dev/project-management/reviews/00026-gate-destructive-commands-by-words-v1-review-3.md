---
prd: docs/dev/project-management/prds/done/00026-gate-destructive-commands-by-words-v1.md
review: 3
date: 2026-12-26
head_sha: 8752e352f3ec8425464acf1b88f27c32d22a0cce
codex_thread_id: 01a2b20f-17f6-7130-a88e-c5dec93a162e
reviewers: alice,blake,bob
agents:
  alice: available
  blake: available
  bob: available
  carl: unavailable
dispatch_rows:
  bob: f86d0518
  carl: de384a05
---

# Review: 00026-gate-destructive-commands-by-words-v1

Diff range: `21581c6..8752e35` (code commits: `e820a7a`, `ceac3f6` and `c45b469`)

codex_rung_guard: not fired

pack: ok

## Review Summary

No critical or high finding. PRD 00026 moves to `prds/done/`.

The two high findings of review 2 are closed. The three commits also let some commands pass that `21581c6` stopped (R1, R2 and R3). They are rated medium, because no recorded command has one of these shapes.

- Carl: unavailable. `gemini-3.8-flash` is not available on copilot: exit 1 on the run and on the one retry.
- Alice and Blake ran as generic workers with their rendered prompts, because their own agent types have no Write tool, and test scripts had to be files.
- All reviewers got one severity scale. High: a destructive command or a forced push that a person or an agent would write in daily work passes, or the hook lets a call run that a check blocked. Medium: only a contrived command passes, or a harmless command is gated.
- The reviewers got the dropped rows of `202612261116-triage.md` as settled decisions. None was reopened: no recorded real command was found for one.
- Part 2 of plan step 12, the design change `deac2ac`, is not in this file. Its result is in the review log of `designs/00029-widen-edit-guard-coverage-v1-design.md`.

### Answers to the questions of the plan

- **A command that `21581c6` stopped and `c45b469` lets through.** Yes, contrived ones only. Behind `eval`: R1, for the push guard and the fact gate. Behind a redirect: R2 and R3, for the fact gate only. The usual forms stay denied: `eval` as the command word, behind `!`, an assignment, a redirect, `command`, `builtin` or `time`, in each compound command, in a function, and in the payloads of `bash -c` and `ssh`.
- **The dispatcher with no JSON.** It still blocks with exit 2. Alice ran 18 cases with false checks, 3 with the real checks and 3 with a closed output pipe: a block with empty stderr, with a JSON denial, with plain text of another check, a check that raises or exits, a killed child, and the watchdog. Not run: a live host.

### Measured by the main session

- **Recorded commands:** 137,822 different Bash commands of the local transcripts, at `21581c6` and at HEAD. 10 push denials and 29 questions are gone, none is new. This is the number of the triage. The changed commands that were read hand a text to `eval` of the warden command line, and none runs it in the shell.
- **Fail-first replay:** the stage skipped it (no pytest), so it ran with unittest. The test modules of HEAD fail on the code of `21581c6` in the new rows of all three commits.
- **Named commands:** each command of R1, R2, R3, R4, R5, R6, R8, R9 and R10 was run through both versions. "Base" and "HEAD" in the table are these verdicts.
- **Shapes of R5, R8 and R10:** 0 recorded commands. Shape of R4: only probe scripts of reviews.

## Consolidated Findings

PIPE stands for the pipe sign.

| Ref | Consensus | Severity | Issue | File | Task | Found By |
|-----|-----------|----------|-------|------|------|----------|
| R1 | [1/3] | 🟡 | `eval` does not count behind words that the shell accepts before a builtin but `peel_words` does not peel: `PATH+=:/x eval "git push --force"`, `a[1]=x eval`, `$DRY_RUN eval`, `time ! eval`, zsh `noglob eval`, a function such as `retry eval`. Base: denied. HEAD: passes both guards. Rule for the class: `eval` also counts when each word before it is an assignment, an expansion, `!` or a shell prefix word | hooks/shell_parse.py:628 | 3 | ALICE |
| R2 | [1/3] | 🟡 | The scanner drops the number of a descriptor, so `2>err.log` counts as output to a file. `echo "drop table x" 2>err.log PIPE psql`, and the same with `su`, asked at the base and passes now. A pipe into `bash` still asks. Rule for the class: keep the descriptor in the redirect record | hooks/gateguard_fact_force.py:207 | 1 | ALICE |
| R3 | [1/3] | 🟡 | Printed text that goes to a file, which the same command then runs, asks no more: `echo "DROP TABLE users;" > /tmp/q.sql && psql -f /tmp/q.sql PIPE tail -5`. The base asked only because of the unrelated pipe: without it, the command passes in both versions | hooks/gateguard_fact_force.py:206 | 1 | ALICE |
| R4 | [1/3] | 🟡 | A quoted command behind an unknown runner is not read: `git submodule foreach 'git push -f'`, also `tmux`, `git rebase --exec`, `npx -c`, `flock -c`. Same at the base | hooks/shell_parse.py:554 | general | BLAKE |
| R5 | [1/3] | 🟡 | `docker run --entrypoint sh img -c 'rm -rf /data'` passes, because the search for `-c` stops at `img`. Same at the base | hooks/shell_parse.py:395 | general | BLAKE |
| R6 | [1/3] | 🟡 | The word `truncate` as an argument of a harmless command asks: `npm run truncate`. The PRD wants this rule. Same at the base | hooks/gateguard_fact_force.py:188 | general | BLAKE |
| R7 | [1/3] | 🟡 | No test records the verdicts of R4, R5 and a commit here-document beside `bash x.sh` | hooks/tests/test_gateguard_commands.py:633 | general | BLAKE |
| R8 | [1/3] | 🟡 | `_find_runs` adds the action of `find` as its own command, but the whole `find` command is still judged too. So `find . -type f -exec rm -f {} \; -print` asks, because `-print` holds an `r`. Same at the base | hooks/gateguard_fact_force.py:371 | 1 | BOB |
| R9 | [1/3] | 🟡 | The pattern for a flag group also matches SQL text: `psql -c 'SELECT -log_truncate FROM metrics'` asks now and passed at the base | hooks/gateguard_fact_force.py:101 | 1 | BOB |
| R10 | [1/3] | 🟡 | `builtin echo eval 'git push --force'` is denied, although `echo` only prints it. Same at the base | hooks/shell_parse.py:628 | 3 | BOB |
| R11 | [1/3] | 🟡 | `is_destructive_sql(commands)` without `texts` does not see a pipe any more. Only tests can call it so: the hook always gives `texts` | hooks/gateguard_fact_force.py:205 | 1 | BOB |
| R12 | [1/3] | 🟡 | The tests of the flag groups use `psql` only. `sqlcmd -q` has no row of its own (it asks, measured) | hooks/tests/test_gateguard_commands_bypasses.py:171 | 1 | BOB |
| R13 | [1/3] | 🟡 | `_find_runs` copies the words of each command to add one `;`; `itertools.chain` does it without a copy | hooks/gateguard_fact_force.py:273 | 1 | BOB |
| R14 | [1/3] | ⚪ | The skill text lost a comma: "behind a runner (`sudo`, `docker exec`) after `find -exec`" reads as if the runner must stand behind `find -exec` | skills/gateguard/SKILL.md:61 | 1 | ALICE |
| R15 | [1/3] | ⚪ | `run_with_deadline` has 62 lines. Older than these commits | hooks/dispatch.py:201 | general | BOB |
| R16 | [1/3] | ⚪ | `test_dispatch.py` has over 800 lines. Older than these commits | hooks/tests/test_dispatch.py:1116 | general | BOB |

### Dispositions

All rows are dropped under gate 3 of `~/.claude/AGENTS.md`. Nothing was fixed in this review.

- R1, R2, R3, R5, R8, R9 and R10: 0 recorded commands. R3 is also a script on disk, which the scope rule of PRD 00004 leaves unread.
- R4: settled in the triage (row "9 R11, R14").
- R6: the PRD text wants it.
- R7, R11, R12, R13, R14, R15 and R16: no wrong verdict.

### Not in the table

- Auto-dismissed with the ledger, both from Blake: a here-document beside an unrelated shell call asks, and `gdd` takes the `dd` rule.
- Bob asked for the fail-first replay. It is done, see above.

## Alice

Raised R1, R2, R3 and R14. R13 fails only for the settled size of `gateguard_fact_force.py` (step 17 of the plan).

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
R13: fail

## Blake

Raised R4, R5, R6, R7 and the two dismissed rows.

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

Raised R8, R9, R10, R11, R12, R13, R15 and R16.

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
R12: fail
R13: fail
D1: pass
D2: pass
D3: pass
D4: pass
D5: pass

Verdict: 16 findings

The gate could not parse the unittest summary, so the count comes from its log of `dev/bin/release-checks` (`Ran 1292 tests`, `OK`, exit 0).

Tests: 1292 passed (suite run this cycle)
