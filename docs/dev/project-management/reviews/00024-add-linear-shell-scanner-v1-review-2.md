---
prd: docs/dev/project-management/prds/wip/00024-add-linear-shell-scanner-v1.md
review: 2
date: 2026-12-25
head_sha: f4b7680004f2ede7e3bd38d4dbad01f3a50dd44a
codex_thread_id: 01a2acfd-56ac-7713-9bbd-816da40663d3
reviewers: alice,blake,bob
agents:
  alice: available
  blake: available
  bob: available
  carl: unavailable
dispatch_rows:
  bob: b7d48813
  carl: ea138dfa
---

# Review: 00024-add-linear-shell-scanner-v1

Diff range: `961438b72f4b8133ee75dc6c121b3809e4a75bfa..f4b7680004f2ede7e3bd38d4dbad01f3a50dd44a`

codex_rung_guard: not fired

pack: ok

## Review Summary

Reviewed: 13 completed tasks (incremental review of rework tasks 10 to 13; Blake read the whole implementation)
PRDs checked: 00024-add-linear-shell-scanner-v1

All 13 findings that cycle 1 sent to rework are fixed. No reviewer re-raised one of them, and the regression tests of tasks 10 and 13 fail on the cycle 1 code.

### Agent Status

- Alice: ✅ Available (native Claude subagent, consensus lens)
- Blake: ✅ Available (native Claude subagent, blind/PRD-only lens)
- Bob: ✅ Available (codex, doubt lens + de-slop, rubric D1-D5, resumed cycle 1 thread)
- Carl: ⚠️ Unavailable: gemini-run backend copilot, model gemini-3.8-flash, exit 1 twice (first run and the one retry): "Model gemini-3.8-flash is not available". Not the permanent exit-4 class, so Carl is not latched for the batch.
- Eve: ⏸️ Disabled: resolved doubt reviewer is `codex`, and no task was implemented by codex.

Consensus engine: `legacy` (single Alice subagent).

### Consolidation notes

- **The final merge was model-side.** `consolidate_findings.py` ran, but it folded Blake's `time [[` finding (R3) into Alice's `then` finding (R1). They are different defects, so R1 has one voice, not two. It also folded R15 into R13; they are separate here.
- The script auto-dismissed two Blake findings through the ledger. The dismissal of R18 is right in effect. The other one was wrong: it matched R2, which says that the coarse reading loses a command, to a cycle 1 entry with the reason "it only finds more commands". R2 is back in the table.
- The `[MECH]` replay lines are R21 to R25.
- Cycle 1 has no checks file, so nothing is carried forward. Bob's one VERIFY item (R11) ran in this session, so none is queued.

### Checks the main session ran

- **R1, R2, R3, R4 and R12** ran with harmless functions on bash 5.3 and 3.2, and with the scanner of cycle 1 and of HEAD. R1 to R4 give the same records in both versions, so the rework did not cause them. Bash 3.2 rejects the texts of R1. R12 is new: cycle 1 gave `abc y`, HEAD gives `a` and `bc y`.
- **Base replay (R21 to R25).** HEAD's tests ran with `python3 -m unittest` on a copy of `hooks/` with the two modules of cycle 1: 28, 20, 113, 20 and 0 subtest failures, plus 1 in the timing file and 9 in the bash table.
- **Coverage timing (R11).** The timing file passes with coverage on Python 3.10.

## Consolidated Findings

| Ref | Consensus | Severity | Issue | File | Task | Found By |
|-----|-----------|----------|-------|------|------|----------|
| R1 | [1/3] | 🟠 | `if (( 1 )) then abc y; fi` and `if [[ -n 1 ]] then abc y; fi` (also `while` and `until` with `do`, and `elif`) hide the body command with `coarse` false. `then abc y` becomes words of the `((...))` or `[[` command. Bash 5.3 runs `abc y`; bash 3.2 rejects the text. This is the same class as the `for NAME do` defect of cycle 1: a keyword right after a compound head with no separator. Fix: treat an unquoted `then` or `do` after a `((...))` word or `]]` as the start of the body (or raise `_Unparsed`), and add bash table rows. The coarse reading also needs the split after `]]`, because it has no separator there either. | hooks/shell_scan.py:345 | 1 | ALICE |
| R2 | [1/3] | 🟡 | PRD gap: the coarse reading can lose a command that bash runs, against the risk note that it only finds more commands. Blanking the backslash turns a literal `\>` before `&` or a pipe character into a redirect operator, so the next word becomes a target and not a command: `c\>&a` runs `a`, and `\>` with a pipe to `c` runs `c`, but neither is returned as a command. This follows the specified algorithm and must be settled before the checks move to the scanner. | hooks/shell_scan.py:80 | general | BLAKE |
| R3 | [1/3] | 🟡 | `time [[ ... ]]` is not read as a test: `time [[ a && b ]]` splits at `&&` into two commands, and `time [[ x > f ]]` reports a redirect that bash never makes. This breaks the PRD rule that between `[[` and `]]` these characters are words. | hooks/shell_scan.py:377 | general | BLAKE |
| R4 | [1/3] | 🟡 | Keywords after `time` stay in `words`, so the command word is not found behind them: `time { a x; }` gives the words `time { a x`, and `time if a` and `time ! a` behave the same. `_TIME_WORDS` knows this form but is used only for assignment and loop-head tracking. | hooks/shell_scan.py:345 | general | BLAKE |
| R5 | [1/3] | 🟡 | `_refuse_split` treats a complete operator followed by a continuation at EOF as split. The empty slice leaves the original operator in `_LONG_OPERATORS`. Require `split.end() < len(self.text)` before testing membership and add a missing-target regression. | hooks/shell_scan.py:678 | 10 | BOB |
| R6 | [1/3] | 🟡 | The continuation tests omit split forms of `;&` and `;;&`, although `_LONG_OPERATORS` handles both. Assert coarse records for each split position. | hooks/tests/test_shell_scan_continuations.py:91 | 10 | BOB |
| R7 | [1/3] | 🟡 | `_join_lines` appends a newline to the final physical line, then `_coarse_commands` appends another. It also removes a terminal odd backslash without a following newline. Preserve the final physical line and let the caller add the single terminating newline. | hooks/shell_scan.py:738 | 10 | BOB |
| R8 | [1/3] | 🟡 | Two identical local `coarse` helpers duplicate the existing `_coarse` test helper. Import `_coarse` from `test_shell_scan_coarse` and remove both local definitions. | hooks/tests/test_shell_scan_redirects.py:579 | 10 | BOB |
| R9 | [1/3] | 🟡 | Both coarse command boundaries build a `Command` with `coarse=False` and rebuild it with `_replace(coarse=True)`. Let `_Draft.build` accept the coarse flag. | hooks/shell_scan.py:776 | 10 | BOB |
| R10 | [1/3] | 🟡 | `is_time_word` can hold an empty list instead of a Boolean on the first word. Use `word in _TIME_WORDS if self.words else word == "time"`. | hooks/shell_scan.py:165 | 10 | BOB |
| R11 | [1/3] | 🟡 | The new 3 MB regression applies the one-second limit to 750,000 body lines, and the earlier coverage measurement predates it. Check the instrumented Python 3.10 run. | hooks/tests/test_shell_scan_linear.py:51 | 10 | BOB |
| R12 | [1/3] | ⚪ | The rework lets the coarse reading lose a command name, not only arguments. `x=(1); echo " #"; a\<newline>bc y` gives the records `a` and `bc y`, while bash runs `abc y` and the cycle 1 code joined it. A quoted `#` earlier on the line stops the join. The recorded low gap and the design speak only of lost arguments, and the PRD says the coarse reading never makes a guard weaker. Fix: on such an ambiguous line, emit the joined reading as well as the split one. | hooks/shell_scan.py:744 | 4 | ALICE |
| R13 | [1/3] | ⚪ | Texts outside the listed inputs are also refused, among them valid bash such as `for x do a; done` and `b <<''`. For `b <<''` the coarse reading then returns the here-document body line as a command. | hooks/shell_scan.py:615 | general | BLAKE |
| R14 | [1/3] | ⚪ | `$'\xHH'` is decoded as a code point, not a byte: `$'\xc3\xa9'` gives two characters, while bash passes one. `$'\ud800'` puts a lone surrogate into `words`, which a later consumer cannot encode as UTF-8. | hooks/shell_scan.py:226 | general | BLAKE |
| R15 | [1/3] | ⚪ | An expansion in a here-document delimiter is scanned as a substitution: `: <<$(x)` returns a command `x`, but bash takes the delimiter literally and does not run it. | hooks/shell_scan.py:479 | general | BLAKE |
| R16 | [1/3] | ⚪ | PRD gap: a pipe into a group loses its relation. After a pipe into `{ sh; }` the command `sh` has operator `{` and `previous` None, so a later pipe-to-shell check cannot see the pipe from this record. | hooks/shell_scan.py:370 | general | BLAKE |
| R17 | [1/3] | ⚪ | Layout differs from the PRD. The scanner is in a new `hooks/shell_scan.py` (798 lines, 2 under the 800 limit) and is re-exported by `shell_parse.py`. The tests are spread over several files, so the Phase 0 exit command runs only part of them. | hooks/shell_parse.py:24 | general | BLAKE |
| R18 | [1/3] | ⚪ | The coarse reading differs from the specified algorithm. It deletes line continuations instead of blanking the backslash and splitting at the newline. It also splits at `${ ` and at a loop-head `do`, drops digits before a redirect, and splits words only at space, tab and newline. | hooks/shell_scan.py:749 | general | BLAKE |
| R19 | [1/3] | ⚪ | The revised coarse-reading contract omits the normalization of the brace substitution opener to `$(` and the handling of the pipe-stderr operator as one pipe. Document both rules alongside the separator list. | docs/dev/project-management/designs/00024-add-linear-shell-scanner-v1-design.md:89 | 11 | BOB |
| R20 | [1/3] | ⚪ | The replay reports 35 passing test methods against the incremental base. Its pytest summary cannot distinguish failed subtests from passing enclosing methods, as established in cycle 1. Correcting the replay collector belongs to Autopilot tooling. | N/A | general | BOB |
| R21 | [1/3] | 🟡 | Replay: 5 touched tests pass against the pre-change code. | hooks/tests/test_shell_scan.py | general | mech-check |
| R22 | [1/3] | 🟡 | Replay: 7 touched tests pass against the pre-change code. | hooks/tests/test_shell_scan_coarse.py | general | mech-check |
| R23 | [1/3] | 🟡 | Replay: 19 touched tests pass against the pre-change code. | hooks/tests/test_shell_scan_continuations.py | general | mech-check |
| R24 | [1/3] | 🟡 | Replay: 3 touched tests pass against the pre-change code. | hooks/tests/test_shell_scan_redirects.py | general | mech-check |
| R25 | [1/3] | 🟡 | Replay: 1 touched test passes against the pre-change code. | hooks/tests/test_shell_scan_substitutions.py | general | mech-check |

## Alice

Raised R1, R12.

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

Raised R2, R3, R4, R13, R14, R15, R16, R17, R18.

B1: fail
B2: pass
B3: fail
B4: pass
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

Raised R5, R6, R7, R8, R9, R10, R11, R19, R20.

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

Verdict: 25 findings

The gate could not parse the unittest summary, so the count below comes from its log (`Ran 990 tests`, `OK`, exit 0).

Tests: 990 passed (suite run this cycle)
