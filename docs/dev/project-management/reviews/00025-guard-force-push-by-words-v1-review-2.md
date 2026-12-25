---
prd: docs/dev/project-management/prds/wip/00025-guard-force-push-by-words-v1.md
review: 2
date: 2026-12-25
head_sha: 4ba6b46938a2420b3f00b5496673e70a9a3933c9
codex_thread_id: 01a2ad9a-ab33-7351-8bb5-c0da9f115613
reviewers: alice,blake,bob
agents:
  alice: available
  blake: available
  bob: available
  carl: unavailable
dispatch_rows:
  bob: 61fdbd9c
  carl: 9f5556e3
---

# Review: 00025-guard-force-push-by-words-v1

Diff range: `0785413fb96cfba8f7d8732ceccd95a67c802ef0..4ba6b46938a2420b3f00b5496673e70a9a3933c9`

codex_rung_guard: not fired

pack: ok

## Review Summary

Reviewed: 13 completed tasks (incremental review of rework tasks 10 to 13)
PRDs checked: 00025-guard-force-push-by-words-v1

### Agent Status

- Alice: ✅ Available (native Claude subagent, consensus lens)
- Blake: ✅ Available (native Claude subagent, blind/PRD-only lens)
- Bob: ✅ Available (codex, resumed thread, doubt lens + de-slop, rubric D1-D5)
- Carl: ⚠️ Unavailable: gemini-run backend copilot, model gemini-3.8-flash, exit 1 twice (first run and the one retry): "Model gemini-3.8-flash is not available". Not the permanent exit-4 class, so Carl is not latched for the batch.
- Eve: ⏸️ Disabled: resolved doubt reviewer is `codex`, and no task was implemented by codex.

Consensus engine: `legacy` (single Alice subagent).

### Consolidation notes

- **The final merge was model-side.** `consolidate_findings.py` ran and gave 27 rows. It folded different defects into its rows 1 and 2 and kept paraphrases apart (push shortcut, sudo operand, quoted git re-read). The main session merged them by defect.
- When reviewers gave one defect different severities, the row has the highest one. R4 was Low for Alice, Medium for Blake and High for Bob. R5 was Medium for Alice and High for Bob.
- Bob's two VERIFY items were checked in this session (the brace group is R1, the replay is R10), so none is queued.
- Cycle 1 has no checks file, so nothing is carried forward.
- Auto-dismissed by the ledger, both from Blake: the second token check on coarse texts (`hooks/block_force_push.py:82`), and the fourth field `coarse_texts` of `Reading` (`hooks/shell_parse.py:359`). Both match discarded cycle 1 findings.

### Checks the main session ran

- **Three versions compared.** Probes ran through the hook at the PRD base, at the cycle 1 head and at HEAD. The probed forms of R1, R2 and R3 are denied at the base and allowed at both later versions. So the PRD lost them, and the rework did not. The probes check the verdict of the hook. They do not run the pushes.
- **R4** is allowed at all three versions.
- **R5 comes from the rework.** The 80 KB command takes 44 MB at the cycle 1 head and 1347 MB at HEAD.
- **R6 and R7:** the over-64 case and the commit message are allowed at the base and at the cycle 1 head, and denied at HEAD. The `find` case is denied at the base and at HEAD.
- **Cycle 1 findings R1 to R4 and R7 to R10:** the exact commands they name are now denied, except that the open forms of R1 and R7 continue here as R1 to R4.

## Consolidated Findings

| Ref | Consensus | Severity | Issue | File | Task | Found By |
|-----|-----------|----------|-------|------|------|----------|
| R1 | [2/3] | 🟠 | R1 of cycle 1 is only partly fixed: a brace group or compound command that receives a pipe is not read. With PIPE for the pipe sign, `echo git push -f PIPE { bash; }`, `PIPE { cat; } PIPE bash`, `PIPE if true; then bash; fi` and `PIPE while true; do bash; break; done` are allowed, and the pre-PRD guard denied each one. The scanner gives the inner shell `previous=None`, and only the `(` form has a text fallback. Fix: record the pipe into a compound command in the scanner, or apply the `fed` fallback to it, and add one hook test for each form | hooks/shell_parse.py:497 | 10 | ALICE, BOB |
| R2 | [3/3] | 🟠 | R1 of cycle 1 is only partly fixed: `_runs_stdin` misses common readers of piped text. With PIPE for the pipe sign, `echo git push -f PIPE su`, `PIPE sudo su`, `PIPE sudo -u bob -s`, `PIPE at now`, `PIPE source /dev/stdin`, `PIPE . /dev/stdin`, `PIPE tee >(bash)` and `echo git push -f > >(bash)` are allowed, and the pre-PRD guard denied them. `git push origin $(echo -f)` is lost too. Fix: treat `su`, `at` and `source` or `.` of `/dev/stdin` as stdin readers, find `-s` and `-i` behind `sudo -u NAME`, read the text of a writer for a `>(shell)`, and add test rows | hooks/shell_parse.py:404 | 10 | ALICE, BLAKE, BOB |
| R3 | [1/3] | 🟠 | A `( )` group feeds only its last command into the pipe walk. With PIPE for the pipe sign, `(echo git push -f; true) PIPE bash` and `(echo git push -f; echo ls) PIPE sh` are allowed, although the pre-PRD guard denied both. Fix: walk the whole subshell group, as for `{ }` | hooks/shell_parse.py:446 | 10 | BLAKE |
| R4 | [3/3] | 🟠 | The `push` shortcut of `main` still disagrees with the scanner for ANSI-C quoting: `git pu$'sh' -f`, `git p$'u'sh --force` and `git $'\x70ush' -f` exit 0 from the hook, while `is_force_push` returns True. The earlier versions allow them too. Fix: remove the shortcut, or send any text with `$'` to the reader, and add hook tests | hooks/block_force_push.py:133 | 11 | ALICE, BLAKE, BOB |
| R5 | [2/3] | 🟠 | The re-read from quoted `git` words multiplies the cap on calls: up to 64 re-reads each give up to 64 calls, and each call copies the rest of the line. 64 words `"git"` after `env`, then 20,000 words `git` and `push` (80 KB) take 1347 MB of memory at HEAD and 44 MB before the rework. A hook killed for memory does not deny. Fix: in each re-read mark all words after the first as quoted, so that it gives one call, and add a mixed quoted and unquoted performance test | hooks/block_force_push.py:104 | 11 | ALICE, BOB |
| R6 | [2/3] | 🟡 | A quoted `git` that is only data is denied: a command with more than 64 quoted `git` words is denied with no check of the subcommand or the force arguments, and `find . -name "git" -o -name push -newerf x` is denied. Keep the force-argument check for the 65th word and add a plain 65th-word case | hooks/block_force_push.py:102 | 11 | BLAKE, BOB |
| R7 | [2/3] | 🟡 | Every `echo` or `printf` in a substitution is read as a command, also when nothing runs its output. `git commit -m "$(echo 'docs: never git push -f')"` is denied now, and neither earlier version denied it | hooks/shell_parse.py:513 | 10 | ALICE, BOB |
| R8 | [2/3] | 🟡 | `_payloads` computes the shell and ssh calls, then `_runs_stdin` computes both again, and the substitution branch calls `_command_word(command)` twice. Pass the results on and bind the pair once | hooks/shell_parse.py:507 | 10 | ALICE, BOB |
| R9 | [2/3] | 🟡 | `_read_from_quoted_git` compares names with their case, unlike `invocations` and `_command_word`: `exec "GIT" push -f` is allowed and `ECHO "git" push -f` is denied. Use `basename(...).lower()` for both | hooks/block_force_push.py:94 | 11 | ALICE, BOB |
| R10 | [1/3] | 🟡 | [MECH] Nine touched hook tests pass against the cycle 1 code. The reviewer asks for a replay of the subshell and sudo spelling tests | hooks/tests/test_block_force_push.py:353 | general | BOB, mech-check |
| R11 | [1/3] | 🟡 | [MECH] The backtick regression test passes against the cycle 1 code | hooks/tests/test_shell_git.py:78 | 10 | BOB, mech-check |
| R12 | [1/3] | 🟡 | The limits of `_runs_stdin` have no negative test. Three mutations (any ssh call, any sudo without a command word, xargs without env) keep all tests green. Add allow rows for a pipe into `ssh host cat`, `sudo -v` and `xargs echo` | hooks/tests/test_block_force_push.py:365 | 10 | ALICE |
| R13 | [1/3] | 🟡 | `_group_start` treats every command without words as a closing brace, so `echo git push -f; true; > x PIPE bash` (PIPE is the pipe sign) collects unrelated earlier commands | hooks/shell_parse.py:429 | 10 | BOB |
| R14 | [1/3] | 🟡 | `_PIPED_SUBSHELL_RE` enables every subshell of the text, also when its match is inside a quoted argument | hooks/shell_parse.py:491 | 10 | BOB |
| R15 | [1/3] | 🟡 | `re.sub` raises TypeError when `command` is a list or a dictionary. Check that it is a string | hooks/block_force_push.py:133 | 11 | BOB |
| R16 | [1/3] | 🟡 | The short-option checks build two sets for two letters. Use membership checks | hooks/shell_parse.py:376 | 10 | BOB |
| R17 | [1/3] | 🟡 | The premise that gateguard gates a truncated reading is false today: 64 calls `ssh h aN` before `bash -c "git push -f"` pass both hooks | hooks/block_force_push.py:73 | general | BLAKE |
| R18 | [1/3] | ⚪ | `printf 'git push --force\n'` piped into bash passes, because the literal `\n` becomes part of the flag. The pre-PRD guard allowed it too | hooks/shell_parse.py:465 | Phase 1 | BLAKE |
| R19 | [1/3] | ⚪ | `git_calls` also skips words that start with `$` or a backtick. The PRD says that only words with `-` are skipped | hooks/shell_parse.py:343 | Phase 1 | BLAKE |
| R20 | [1/3] | ⚪ | Behaviour beyond the PRD: payloads from earlier pipe stages, groups, substitutions and pipes into ssh, `$SHELL`, `sudo -s` and `xargs env` | hooks/shell_parse.py:497 | Phase 1 | BLAKE |
| R21 | [1/3] | ⚪ | `TestGitCalls` is in `test_shell_git.py`, not in `test_shell_read.py` as the PRD structure says | hooks/tests/test_shell_git.py:11 | Phase 1 | BLAKE |

## Alice

Raised R1, R2, R4, R5, R7, R8, R9, R12.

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

Raised R2, R3, R4, R6, R17, R18, R19, R20, R21, and the two findings that the ledger dismissed.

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

Raised R1, R2, R4, R5, R6, R7, R8, R9, R10, R11, R13, R14, R15, R16. R7 and R11 were in his KNOWN bucket, R1 and R10 in VERIFY.

R1: fail
R2: fail
R3: pass
R4: pass
R6: pass
R7: fail
R8: pass
R9: fail
R10: fail
R11: pass
R12: pass
R13: pass
D1: pass
D2: pass
D3: pass
D4: pass
D5: pass

Verdict: 21 findings

The gate could not parse the unittest summary, so the count below comes from its log (`Ran 1178 tests`, `OK`, exit 0).

Tests: 1178 passed (suite run this cycle)
