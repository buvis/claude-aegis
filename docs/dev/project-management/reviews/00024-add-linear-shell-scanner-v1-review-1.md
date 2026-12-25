---
prd: docs/dev/project-management/prds/wip/00024-add-linear-shell-scanner-v1.md
review: 1
date: 2026-12-25
head_sha: 961438b72f4b8133ee75dc6c121b3809e4a75bfa
codex_thread_id: 01a2acfd-56ac-7713-9bbd-816da40663d3
reviewers: alice,blake,bob
agents:
  alice: available
  blake: available
  bob: available
  carl: unavailable
dispatch_rows:
  bob: c294b6c5
  carl: 32f80cbd
---

# Review: 00024-add-linear-shell-scanner-v1

Diff range: `1ae055a769187a787312663e30c20c7f4dfec2a0..961438b72f4b8133ee75dc6c121b3809e4a75bfa`

codex_rung_guard: not fired

pack: ok

## Review Summary

Reviewed: 9 completed tasks (full review)
PRDs checked: 00024-add-linear-shell-scanner-v1

### Agent Status

- Alice: ✅ Available (native Claude subagent, consensus lens)
- Blake: ✅ Available (native Claude subagent, blind/PRD-only lens)
- Bob: ✅ Available (codex, doubt lens + de-slop, rubric D1-D5)
- Carl: ⚠️ Unavailable: gemini-run backend copilot, model gemini-3.8-flash, exit 1 twice (first run and the one retry): "Model gemini-3.8-flash is not available". Not the permanent exit-4 class, so Carl is not latched for the batch.
- Eve: ⏸️ Disabled: resolved doubt reviewer is `codex`, and no task was implemented by codex.

Consensus engine: `legacy` (single Alice subagent).

### Consolidation notes

- **The final merge was model-side.** `consolidate_findings.py` ran, but it folded different defects of `hooks/shell_scan.py` into one row: its first row held the continuation defect, the coarse join, `for NAME do`, the leading newline and the depth limit, and its second row held the open subscript and the quadratic body. The main session split them again, and merged three pairs that the script kept apart (`${` operator, private re-exports, array fixtures).
- R5 was raised from Medium to High by the main session: Alice did not check bash, the main session did (below), and the defect has the same effect as R1.
- The `[MECH]` replay lines are R23 to R26 and R31.
- Cycle 1: no earlier checks file, nothing is carried forward. Bob's five VERIFY items were run in this session, so none is queued.

### Checks the main session ran

- **Bash comparison.** The probe texts of R1, R3, R5 and R14 ran with harmless functions on bash 5.3 and 3.2. Bash runs the command that the scanner hides in: `a <<\<NL>-E`, `a <\<NL><<E`, `$\<NL>'b' x`, `a[1<NL><<2]=3` and `time a[1 <<2]=3`. For the `;` and `#` forms of R5, bash stops with an arithmetic error and does not run the next command. For R3 the scanner output was reproduced; the bash run is Alice's. For R2 both runs are Alice's.
- **Time (R4).** 150, 300 and 600 KB take 0.05, 0.15 and 0.65 s.
- **Base replay (R23 to R26).** HEAD's tests ran with `python3 -m unittest` on a copy of `hooks/` with the base parser: 83, 51, 16 and 333 errors.
- **Coverage timing (R27).** `pytest --cov` of the two timing files passes; the slowest test takes 0.84 s for all shapes together. The CI matrix was not run.

## Consolidated Findings

| Ref | Consensus | Severity | Issue | File | Task | Found By |
|-----|-----------|----------|-------|------|------|----------|
| R1 | [2/3] | 🟠 | A line continuation (backslash-newline) inside a multi-character token hides commands, with `coarse` false. `cat <<\<NL>-E<NL>body<NL>E<NL>rm -rf y` is read as `<<` with delimiter `-E`, so `rm` lands in the here-document body; bash reads `<<-E` and runs the next command. `a <\<NL><<E<NL>b x` hides `b x` in the same way. `$\<NL>'b' x` gives the word `$b`, bash runs `b`; `echo $\<NL>'\''; rm -rf y #'` gives one `echo` command and no `rm`. `(\<NL>(x<<E))<NL>rm -rf y<NL>E` also swallows `rm`. Fix: skip continuations before the quote test after `$`, and raise `_Unparsed` when a continuation splits an operator. The design accepts split operators only because it assumed that they over-read. | hooks/shell_scan.py:655 | general | ALICE, BLAKE |
| R2 | [2/3] | 🟠 | The coarse reading deletes every backslash-newline, also where bash sees no continuation, so a command disappears into the previous one. `x=(1); echo a\\<NL>rm -rf y` gives the words `echo a rm -rf y`, and `x=(1) # note \<NL>rm -rf y` gives `# note rm -rf y`. Bash runs the second line in both cases. The PRD says to split at newline. Fix: keep the joined reading for a real continuation, but never lose the command that starts on the next line (join only after an odd number of backslashes, and do not join away a line after a comment). `test_continuations_are_deleted_whatever_the_number_of_backslashes` pins the wrong behavior and must change with the fix. | hooks/shell_scan.py:706 | 4 | ALICE, BLAKE |
| R3 | [2/3] | 🟠 | `for x do rm -rf "$x"; done` (also `select`) is valid bash, but `do rm -rf $x` becomes arguments of the `for` command, parsed and not coarse, so the command of the loop body is hidden. Design review note N1 asked for `_Unparsed` on `for NAME do`. Fix: raise `_Unparsed` when the third word of a `for` or `select` command is an unquoted `do`, and add a test. | hooks/shell_scan.py:355 | 1 | ALICE, BOB |
| R4 | [2/3] | 🟠 | `_read_body` builds `document.delimiter + ")"` for every nested body line, so the run time is quadratic when the delimiter length and the line count grow together (measured: 300 KB 0.15 s, 600 KB 0.65 s, 1.8 MB 4.8 s). It contradicts the linear requirement. Compute the text once before the loop and add this shape to `TestScanIsLinear`. | hooks/shell_scan.py:623 | 3 | BLAKE, BOB |
| R5 | [1/3] | 🟠 | Open array subscripts hide commands, with `coarse` false. `a[1<NL><<2]=3<NL>b x` and `time a[1 <<2]=3<NL>b x` give `b x` as a here-document body, and bash 3.2 and 5.3 run `b x`. `a[1;<<2]=3<NL>rm x` and `a[1 #]=3; echo z` lose the last command in the same way. Fix: raise `_Unparsed` when a word in assignment position ends with its subscript open. | hooks/shell_scan.py:302 | 3 | ALICE |
| R6 | [1/3] | 🟠 | The assumption ledger replaces about 535 lines of history with nine lines and deletes the sections of earlier PRDs. Restore the text of `git show 1ae055a769187a787312663e30c20c7f4dfec2a0:docs/dev/project-management/meta/assumptions.md` and append PRD 00024 under its own heading. | docs/dev/project-management/meta/assumptions.md:1 | general | BOB |
| R7 | [3/3] | 🟡 | After a leading blank line or comment line, the first command gets operator `\n` (`# c<NL>echo a`). The PRD gives the first command the empty operator, and design question Q3 asks for the same. Four later PRDs consume this record. Fix: ignore a newline separator while no command was opened at the top level; test a leading comment and a leading blank line. | hooks/shell_scan.py:280 | 1 | ALICE, BLAKE, BOB |
| R8 | [2/3] | 🟡 | A `(` that touches a word is parsed, not refused, when the word is a keyword: `!(a)` and `if(a)` give a subshell reading that is not coarse, although the PRD and the design ask for the coarse reading. Check adjacency before the keyword promotion and add a regression test. | hooks/shell_scan.py:295 | 1 | BLAKE, BOB |
| R9 | [2/3] | 🟡 | `shell_parse` re-exports the private names `_MAX_DEPTH` and `_Unparsed`. Nothing uses `_Unparsed` through it, and only one test line reads `_MAX_DEPTH`. Drop both re-exports and have that test import `shell_scan`. | hooks/shell_parse.py:21 | 4 | ALICE, BOB |
| R10 | [2/3] | 🟡 | The coarse reading returns the operator `${` (for example for `echo ${ a; }`), which is outside the operator list of the PRD. Normalize it to the documented `$(` and assert the complete record. | hooks/shell_scan.py:719 | 4 | BLAKE, BOB |
| R11 | [2/3] | 🟡 | `TestNotParsed` has no array assignment: the PRD error case `x=(a b); rm y`, the two design fixtures (`x=(1); git push 2>&1 --force` and its continuation form) and an extended pattern such as `@(a)` are missing. Add them and assert the complete coarse records. | hooks/tests/test_shell_scan_coarse.py:84 | 4 | BLAKE, BOB |
| R12 | [2/3] | ⚪ | The module docstring of `shell_parse` does not name the third reader (`scan_commands`) and its coarse fallback, which task 4 and the design require. | hooks/shell_parse.py:1 | 4 | ALICE, BOB |
| R13 | [2/3] | ⚪ | The scanner lives in the new module `hooks/shell_scan.py` and its tests in several files, but the design still names `hooks/shell_parse.py` and one test file, so its discovery pattern omits six suites. Document the split in the design and use the pattern `test_shell_scan*.py`. | docs/dev/project-management/designs/00024-add-linear-shell-scanner-v1-design.md:7 | general | BLAKE, BOB |
| R14 | [1/3] | 🟡 | The scanner reads substitutions in a here-document delimiter word as commands. Bash only removes quotes from the delimiter and does not run them. Separate delimiter reading from ordinary target expansion. | hooks/shell_scan.py:447 | 3 | BOB |
| R15 | [1/3] | 🟡 | `_count` discards the arguments of every call in a NAMES row, also of literal calls beside expanded calls. Apply the comparison rule per call. | hooks/tests/test_shell_scan_bash.py:120 | 5 | BOB |
| R16 | [1/3] | 🟡 | `_bash_calls` discards stderr and ignores the process result. Capture diagnostics and validate the expected exit status of each row. | hooks/tests/test_shell_scan_bash.py:133 | 5 | BOB |
| R17 | [1/3] | 🟡 | The bash recorder omits the argument count that design note C5 asks for. | hooks/tests/test_shell_scan_bash.py:21 | 5 | BOB |
| R18 | [1/3] | 🟡 | The timing test discards every scanner result, so an implementation that drops large inputs can meet the deadline. Assert representative results outside the timed interval. | hooks/tests/test_shell_scan_linear.py:36 | 7 | BOB |
| R19 | [1/3] | 🟡 | The deep-input test accepts both Boolean results of `_is_parsed`. Assert successful parsing, or call the scanner directly. | hooks/tests/test_shell_scan_substitutions.py:485 | 2 | BOB |
| R20 | [1/3] | 🟡 | `_read_word_part` calls `run.group()` twice and builds a list of bracket matches. Bind the text once and iterate over `finditer`. | hooks/shell_scan.py:362 | 1 | BOB |
| R21 | [1/3] | 🟡 | `_add_word` runs `_ASSIGNMENT_RE.match` on every argument after `takes_assignment` is false. Guard the match with `command.takes_assignment`. | hooks/shell_scan.py:353 | 3 | BOB |
| R22 | [1/3] | 🟡 | `_read_dollar` matches the expansion opener, then `_skip_dollar` matches it again. Pass the match on. | hooks/shell_scan.py:424 | 2 | BOB |
| R23 | [1/3] | 🟡 | Replay: scanner word tests pass in the base replay despite calling the new API. Inspect the individual subtests on the base. | hooks/tests/test_shell_scan.py:65 | 1 | BOB, mech-check |
| R24 | [1/3] | 🟡 | Replay: all three bash comparison tests pass in the base replay. | hooks/tests/test_shell_scan_bash.py:169 | 5 | BOB, mech-check |
| R25 | [1/3] | 🟡 | Replay: the 300 KB timing test passes in the base replay despite the new cache API. | hooks/tests/test_shell_scan_linear.py:36 | 7 | BOB, mech-check |
| R26 | [1/3] | 🟡 | Replay: both shlex comparisons pass in the base replay. | hooks/tests/test_shell_scan_shlex.py:389 | 6 | BOB, mech-check |
| R27 | [1/3] | 🟡 | The workflow runs the timing tests with coverage. Check both one-second limits under instrumentation. | .github/workflows/test.yml:27 | 7 | BOB |
| R28 | [1/3] | ⚪ | Some behavior has no test: an unquoted here-document that ends in a backslash, `[[ 1<2 ]]` keeping the word `1`, and several subscript accept or refuse forms. | hooks/tests/test_shell_scan_redirects.py | 3 | ALICE |
| R29 | [1/3] | ⚪ | The coarse reading splits words only at space and tab, not at every whitespace character: `\r`, `\f`, `\v` and U+00A0 stay inside words, and a test pins this. | hooks/shell_scan.py:77 | general | BLAKE |
| R30 | [1/3] | ⚪ | The depth limit also counts here-document bodies and double quotes inside arithmetic, so a text with 64 or fewer nested substitutions can be coarse. | hooks/shell_scan.py:602 | general | BLAKE |
| R31 | [1/3] | 🟡 | Replay: eight touched segment tests pass against the previous implementation. They preserve segmentation behavior by design; task 8 changes the run time only and has its own timing regression. | hooks/tests/test_shell_parse.py:179 | 8 | BOB, mech-check |
| R32 | [1/3] | ⚪ | Pipelines that enter a brace group or a subshell lose the `previous` relation. Design note N5 assigns this limit to PRD 00025. | hooks/shell_scan.py:333 | general | BOB |
| R33 | [1/3] | ⚪ | The scanner does not treat `time` as a keyword prefix. Design note N2 assigns this limit to PRD 00025. | hooks/shell_scan.py:342 | general | BOB |
| R34 | [1/3] | ⚪ | Dispatch ID `4c634162` has two completion records with different elapsed times. The writer belongs to Autopilot, outside this PRD. | docs/dev/project-management/autopilot/dispatch-metrics.jsonl:632 | general | BOB |

## Alice

Raised R1, R2, R3, R5, R7, R9, R12 and R28.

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

Raised R1, R2, R4, R7, R8, R10, R11, R13, R29 and R30.

B1: fail
B2: fail
B3: fail
B4: fail
B5: fail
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

Raised R3, R4 and R6 to R27 (FIX and VERIFY), and R31 to R34 (KNOWN).

R1: fail
R2: fail
R3: pass
R4: pass
R6: pass
R7: pass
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

Verdict: 34 findings

The gate could not parse the unittest summary, so the count below comes from its log (`Ran 956 tests`, `OK`, exit 0).

Tests: 956 passed (suite run this cycle)
