---
prd: docs/dev/project-management/prds/wip/00028-widen-bash-guard-coverage-v1.md
review: 1
date: 2026-12-26
head_sha: c25897e315030b99d5ffd1861715300d4635596d
codex_thread_id: 01a2b46e-af0c-7882-bcb5-1dcc7ee9b88f
reviewers: alice,blake,bob
agents:
  alice: available
  blake: available
  bob: available
  carl: unavailable
dispatch_rows:
  bob: ffa85ba3
  carl: 2c247431
---

# Review: 00028-widen-bash-guard-coverage-v1

Diff range: `4791a3b173b1b4b660b2a70a7f8e88b461d52289..c25897e315030b99d5ffd1861715300d4635596d`

codex_rung_guard: not fired

Carl: unavailable. The copilot backend refused model `gemini-3.8-flash` ("is not available") with exit 1, on the first run and on the one retry. The runner did not class it as permanent (exit 4), so he is not latched for the batch. This diff has no UI.

Context pack: ok. Consolidation: `consolidate_findings.py`. Edits: pipe characters inside issue text are written as words, and `mech-check` is added as finder to R15 and R16, which name the same tests as the two replay lines.

Rows folded by the coordinator, because the script missed the paraphrase (the raw outputs hold both texts):

- R7 takes in Bob's VERIFY item on the brace word (was R14).
- R8 takes in Bob's FIX item on the quoted prefix (was R11).
- R19 takes in Bob's item on the same docstring line (was R25).
- R6 gets Blake as second finder: his R9 also says that CHANGELOG.md:20 is wrong about unreadable commands. R9 stays as its own row for the behavior.

The refs R11, R14 and R25 are therefore unused. R28 and R29 repeat R20.

## Review Summary

Reviewed: 8 completed tasks
PRDs checked: 00028-widen-bash-guard-coverage-v1

### Checks run by the coordinator

The commands were run through the hooks of the base and of HEAD.

- R5 confirmed: the three example commands pass at HEAD. They passed at the base too, so no verdict got weaker, but the PRD wants a denial for the open quote with a forbidden trailer. The same commands with the message `fix: a` are denied.
- R6, R9, R17 confirmed: `x=(1); git commit -m wip` passes at the base and at HEAD.
- R7 confirmed: `tee docs/dev/tmp/f{x,/../../y}` was denied at the base and passes at HEAD.
- R8: `git commit -m "fix:"` is denied at HEAD. Only the test is missing.
- R10 confirmed: the five commands pass at the base and at HEAD.
- R22 confirmed: `while (test ! -f done); ...` was denied at the base and passes at HEAD.
- R15, R16: resolved. The replay runs the tests with pytest, which counts a test as passed when only its subtests fail. With `unittest`, 20 of the 24 tests of `test_bash_guard_forms.py` fail against the base, and the removed-reader test fails for all five names. The four that pass pin verdicts that must not change.

## Consolidated Findings

| Ref | Consensus | Severity | Issue | File | Task | Found By |
|-----|-----------|----------|-------|------|------|----------|
| R1 | [2/3] | 🟡 | No test covers the loop-word branch for coarse, `time` and `function` commands. I deleted lines 73-79 in a /tmp copy, and test_bash_guard_forms.py and test_block_poll_loops.py stayed green. Add a deny row such as `time while pgrep x; do sleep 1; done` and one coarse loop row | hooks/block_poll_loops.py:75 | 5 | ALICE, BOB |
| R2 | [2/3] | 🟡 | No test covers the coarse-reading substitution-operand guard. With `operand_cut_off` disabled in a /tmp copy, test_prefer_tools.py and test_bash_guard_forms.py stayed green. Add a deny row such as `a=(1); ls` piped to `tail $(echo f)` | hooks/prefer_tools.py:114 | 2 | ALICE, BOB |
| R3 | [2/3] | 🟡 | `_walk_args` nests five block levels (while, elif, for, elif, if), over the 4-level limit. Move the short-group loop into a helper such as `_read_short_group(arg)` that returns the sign-off flag, the value letter and the attached value | hooks/validate_commit_msg.py:139 | 3 | ALICE, BOB |
| R4 | [2/3] | 🟡 | `commit_messages` has no production caller (only tests), and `_call_refusal` walks the same arguments twice: `_walk_args` directly, then again inside `has_forbidden_trailer`. Take `messages, trailers, signoff` from one walk and share a small trailer/sign-off predicate with `has_forbidden_trailer`. Keep `commit_messages`, because the PRD names it as an export | hooks/validate_commit_msg.py:193 | 3 | ALICE, BOB |
| R5 | [1/3] | 🟠 | Sign-off and `--trailer` denial is lost in any command read coarsely (array, function, open quote) when the message holds `(`, `;`, `&`, a pipe or a newline. `_coarse_commands` splits inside the quotes, so the later `-s`/`--trailer` falls out of the commit's args, and the whole-text `BOILERPLATE_RE` only matches at a line start. Examples that pass: `files=(a b); git commit -m "fix(core): a" --trailer "Co-Authored-By: x"`, the same with `-s`, and `git commit -m "fix(core): a" --trailer "Co-Authored-By: x` (open quote). The last is the PRD "Error case", which wants a denial; the tests only use a message with no separator. Found by code trace, not run. | hooks/validate_commit_msg.py:183 | 3 | BLAKE |
| R6 | [2/3] | 🟡 | The docs overstate commit checking in commands the scanner cannot read. They say such commands are "stricter" and that each commit is checked. In fact `a=(1); git commit -m wip`, `f() { :; }; git commit -m wip` and `a=(1); git commit -m "fix: a" && git commit -m "Bad"` all pass (run against HEAD). The design accepts the behavior, so correct CHANGELOG.md:20, rules/development-workflow.md:26 and the hooks/validate_commit_msg.py:10 docstring: unquoted messages are not checked there, and only the first quoted subject of all commits is | CHANGELOG.md:20 | 8 | ALICE, BLAKE |
| R7 | [2/3] | 🟡 | A redirect verdict got weaker. `tee docs/dev/tmp/f{x,/../../y}` was denied at base and passes at HEAD, because `normpath` resolves the `..` inside the unexpanded brace word, while bash still writes docs/dev/tmp/fx. Verified: `_names_working_dir` returns False and the raw regex matches. Add `or "{" in path` to the raw-search condition and add a test row | hooks/block_working_document_redirects.py:47 | 4 | ALICE, BOB |
| R8 | [2/3] | 🟡 | No test pins that a quoted prefix-only message is still denied. With the `cmd.quoted` condition forced true in a /tmp copy, test_bash_guard_forms.py and test_validate_commit_msg.py stayed green, so `git commit -m "fix:"` could start to pass unnoticed. Add that deny row | hooks/validate_commit_msg.py:202 | 3 | ALICE, BOB |
| R9 | [1/3] | 🟡 | Coarse commits are still read by the old regex over the whole text (`MSG_FLAG_RE`/`extract_messages` renamed to `_COARSE_MSG_RE`/`_coarse_messages`), not from the `GitCall` args. So `x=(1); git commit -m wip`, `-am wip`, `--mess "Bad"`, `f() { git commit -m wip; }; f` and `git commit -m wip && echo "${x:-"y"}"` all pass, against the table row for `-m wip`. CHANGELOG.md:20 says these unreadable commands are "stricter"; for commit messages they are weaker. Found by code trace, not run. | hooks/validate_commit_msg.py:185 | 3 | BLAKE |
| R10 | [1/3] | 🟡 | `peel_words` skips a value only when the whole word is in the table, so a grouped short flag whose last letter takes a value hides the command. `sudo -iu postgres cat f`, `sudo -Eu root cat f`, `env -iu FOO cat f`, `xargs -0n 1 cat` and `timeout -vk 1 5 grep x` all pass `prefer_tools`, because the value (or the duration) is read as the command word. `rules/tools.md` says a reader behind a wrapper and its flags is denied. Found by code trace, not run. | hooks/shell_parse.py:250 | 1 | BLAKE |
| R12 | [1/3] | 🟡 | Tests inherit `BUVIS_DISABLED_HOOKS`, which can disable the checks under test. Clear that variable for in-process checks and dispatcher subprocesses. | hooks/tests/test_bash_guard_forms.py:21 | general | BOB |
| R13 | [1/3] | 🟡 | `run_monitor` collects and concatenates state filenames for every call although only one test uses them. Return the dispatcher result directly and inspect the temporary directory inside the state test. | hooks/tests/test_bash_guard_forms.py:594 | 6 | BOB |
| R15 | [1/3] | 🟡 | Mechanical replay reports 21 passing tests against the base, including changed reader and commit verdicts. Repeat the overlay with unittest discovery, confirm imported hook paths belong to the base worktree and capture individual subtest failures. | hooks/tests/test_bash_guard_forms.py:75 | general | BOB, mech-check |
| R16 | [1/3] | 🟡 | Mechanical replay reports six passing tests against the base, including the assertion that removed readers are absent. Run `TestRemovedReaders` alone against the base and confirm which `shell_parse` module loads. The other five tests preserve existing behavior. | hooks/tests/test_shell_parse.py:29 | 7 | BOB, mech-check |
| R17 | [1/3] | 🟡 | Coarse commit handling checks only the first combined subject and omits space-separated unquoted values. The approved design explicitly retains this limitation because coarse records lose message boundaries. This departs from the PRD's per-commit requirement. | hooks/validate_commit_msg.py:180 | 3 | BOB |
| R18 | [1/3] | ⚪ | The changelog line for text that passes now leaves out two commands that base denied and HEAD allows: `git commit -F - <<< "$(cat <<EOF ...)"`, and a reader after `;` in a here-document fed to `bash`. The design accepts both, but neither is "harmless text", and rules/development-workflow.md:28 still says heredoc commit construction is blocked outright | CHANGELOG.md:21 | 8 | ALICE |
| R19 | [2/3] | ⚪ | The docstring says quoted text and `echo` arguments do not count, but `_checks_file` matches `TASK_OUTPUT_RE` against every word, quoted ones and `echo` arguments included. A test asserts that a quoted `"a.output"` counts. Limit the sentence to command names and loop keywords | hooks/block_poll_loops.py:23 | 5 | ALICE, BOB |
| R20 | [1/3] | ⚪ | Touched files exceed 800 lines: gateguard_fact_force.py has 1011 and tests/test_dispatch.py has 1160. Both were over before this diff (the gateguard split is already deferred), and the diff adds a few lines to each | hooks/gateguard_fact_force.py:896 | 6 | ALICE |
| R21 | [1/3] | ⚪ | The process check needs an argument that starts with `-p` or `--pid`, so a grouped `while ps -fp 123; do sleep 1; done` passes. | hooks/block_poll_loops.py:86 | 5 | BLAKE |
| R22 | [1/3] | ⚪ | A header that opens with `(`, or a newline right after `while`, leaves the header as the bare word `while`, which `EXIT_RE` rejects. `while (test ! -f done); do sleep 1; stat done; done` therefore passes. This follows the PRD wording ("words of that command"), but it is a real wait loop. Found by code trace, not run. | hooks/block_poll_loops.py:72 | 5 | BLAKE |
| R23 | [1/3] | ⚪ | A here-document body is stored as a redirect target and is matched against `TASK_OUTPUT_RE`. An `until curl ...; do sleep 1; done` followed by `cat <<EOF` text that mentions `/tasks/` is denied, although the text is harmless. | hooks/block_poll_loops.py:98 | 5 | BLAKE |
| R24 | [1/3] | ⚪ | The exported `commit_messages` has no caller outside the tests. The hook reads `_walk_args` directly, so the `commit_messages` rows do not test the path the hook takes for the verdict. | hooks/validate_commit_msg.py:155 | 3 | BLAKE |
| R26 | [1/3] | ⚪ | The documented completion exits omit conditional `while` headers. Add the supported header form and its example. | rules/tools.md:37 | 8 | BOB |
| R27 | [1/3] | ⚪ | `run_with_deadline` spans 62 lines. The function predates this change and the Monitor routing task does not modify it. | hooks/dispatch.py:206 | 6 | BOB |
| R28 | [1/3] | ⚪ | The GateGuard module exceeds 800 lines. The existing module already exceeded the limit and this task changes only its tool mapping. | hooks/gateguard_fact_force.py:1001 | 6 | BOB |
| R29 | [1/3] | ⚪ | The dispatcher test module exceeds 800 lines. Its existing size predates the route assertion change. | hooks/tests/test_dispatch.py:1124 | 6 | BOB |

## Alice

Ten findings. Full text: `docs/dev/tmp/alice-output-00028c1.txt`. She proved the three missing tests (R1, R2, R8) by mutation in a copy.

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
R13: fail

## Blake

Seven findings, one high (R5). Full text: `docs/dev/tmp/blake-output-00028c1.txt`. He ran the new test file on Python 3.10 and 3.13: 24 tests passed on each.

B1: fail
B2: pass
B3: pass
B4: pass
B5: fail
B6: pass
B7: pass
B8: pass
B9: pass
B10: fail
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

Codex, doubt and de-slop lens. FIX: 9, VERIFY: 3 (all run above, none queued as a check), KNOWN: 4.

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
R12: fail
R13: fail
D1: pass
D2: pass
D3: pass
D4: pass
D5: pass

Verdict: 26 findings
Tests: 1305 passed, 0 failed, 0 skipped (suite run this cycle with dev/bin/release-checks, exit 0; count read from the unittest summary in the gate log)
