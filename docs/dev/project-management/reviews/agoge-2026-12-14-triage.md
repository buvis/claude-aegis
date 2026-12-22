# Triage of the two QA reports of 2026-12-14

Date: 2026-12-14. Done in an attended Claude session, under the standing authorization of the owner. No person walked the packets. Sources: `audit-results/agoge-2026-12-14.md` (report A, 45 findings, after batch 202612131348) and `audit-results/agoge-2026-12-14-2.md` (report B, 41 findings, after batch 202612141530). 28 findings of report B repeat report A. A finding is named by its report and number: A2, B5.

The owner can change each disposition. No PRD exists yet for the open groups; the groups are in `intake/new/00023-qa-round-2026-12-14/idea.md`.

## Closed

| Finding | Disposition |
|---|---|
| A4, A5, A7, A21, A28, A44 (part) | Fixed in the triage of batch 202612131348 (`reviews/202612131348-triage.md`). B10 is what stays of A7. |
| A33 | Fixed by PRD 00010. |
| B2 | Fixed in the triage of batch 202612141530 (`reviews/202612141530-triage.md`). |
| A17 (the `&` case), A18 (the redirect case) | Fixed by PRD 00011 and its triage. The other cases are in groups 4 and 7. |

## Decisions of the owner (3), made 2026-12-20

Each one is against the text of a PRD that the owner approved, so Claude did not decide it. The owner decided the three on 2026-12-20, and the work is on `master`. The decisions replace the PRD text that they are against.

| Finding | The question | The PRD text that it is against | Decision and work |
|---|---|---|---|
| A2 (high) | In loop mode, `prefer_tools.py` answers `permissionDecision: allow` for the whole command line. One `cat` then approves each other command on the line. QA recommends: send `additionalContext` only. | PRD 00003: "This envelope is final". | The owner: "it must do what is safest and in all cases". Claude read this as: no exception in loop mode. `prefer_tools.py` denies a bash reader in a loop session as in each other session, and `_AUTOPILOT_LOOP` changes no verdict. The exception of PRD 00003 was never released. Commit `9e8819c`. |
| B1 (high) | One slow check makes the dispatcher pass its limit of 5 s. The denial of a fast check (force push) is then lost. QA recommends: fast blocking checks first, stop at the first denial. | PRD 00013: "Runs ALL matching checks ..., never short-circuits". | The owner: block in aegis and in the host. A watchdog process blocks the call when the checks pass 4 s, and the hook entries set `onFailure: block`. The dispatcher still runs all checks. |
| B5 (high) | A check that fails makes the dispatcher exit 0 with the error on stderr only, where the host does not show it. The old separate hooks exited 1. QA recommends: a visible warning. | PRD 00013: a failed check is "isolated and treated as an allow". | The owner: deny the call. A failed check blocks the call and names itself; `BUVIS_DISABLED_HOOKS=<check>` switches it off. Claude also removed the catch-all of gateguard, which made the same silent allow inside one check; the owner can reverse that part. |

### Review of the decision work

An independent Claude reviewer read the work on 2026-12-20 (experiments on copies, Python 3.9 to 3.14, 20 mutations). It found no way to get an `allow` from the loop variable and no invalid output of the real checks, and 8 items.

| # | Finding | Disposition |
|---|---|---|
| 1 (high) | The deadline was a signal handler. Python 3.9 and 3.10 serve a signal late inside some regular expressions: 13 to 32 s for a large command. | Fixed: a watchdog process stops the checks at the deadline on each Python version. The slow expressions themselves stay in group 5. |
| 2 (medium) | A Write over a file that is not UTF-8 failed in `block_suppression_markers.py`, so each Write to that file was blocked as "check failed". | Fixed. This is also B24 (= A15). |
| 3 (medium) | With no catch-all, gateguard blocked each call for a state directory that it cannot read, for `"last_active": null` and for a lone surrogate. | Fixed: a damaged state file counts as fresh (B22 = A13) and a lone surrogate is encoded (B13). A state directory that gateguard cannot read stays a block: without state the gate cannot work, and the message names the check and the switch. |
| 4 (medium, latent) | A check that calls `sys.exit(0)` dropped the block of a sibling, and `sys.exit("message")` counted as an allow. No check does this today. | Fixed. Two tests that pinned the old contract changed with it: `test_does_not_swallow_a_checks_systemexit_as_a_crash` (`test_dispatch.py`) and `test_non_int_system_exit_code_is_code_zero` (`test__common.py`). |
| 5 (low) | Input that is not JSON: exit 0. Input that is not UTF-8: exit 1. | The second is fixed: a failure of the process that runs the checks blocks the call. The first stays: the host sends a JSON object each time, and `read_input` is the contract of each hook for input that is not one. The README names it. |
| 6 (low) | A write error at the deadline skipped the exit. At the deadline the reasons of earlier checks are lost. | The first is fixed. The second is accepted: the call is blocked, and the next try gives the other reasons. |
| 7 (tests) | 5 mutations that matter passed all tests. | Tests added for each. |
| 8 (documents) | "names the slow check" was false on Python 3.10; "aegis fails closed" claimed too much; "always exits 0" was old. | Fixed. The README now lists the two things that do not block. |

A second independent Claude reviewer read the watchdog work on 2026-12-21 (experiments on copies, Python 3.9, 3.10 and 3.13 on macOS, 43 mutations). It found no call that passes when the checks did not finish, and 11 items, none of them high.

| # | Finding | Disposition |
|---|---|---|
| 1 (medium, tests) | No test tied the command of `hooks.json` to the watchdog. | Fixed: a test runs `dispatch.py` as a script. |
| 2 (medium, old code) | When gateguard cannot save its state, it denied each retry with no end, and the switch did nothing. | Fixed: the error reaches the dispatcher, which names the check and the switch. The test `test_state_dir_mkdir_failure_does_not_crash` pinned the old contract and changed with it. |
| 3 (low) | A signal to the dispatcher left the checks with no limit. | Fixed: a timer of the system ends the process that runs the checks 1 s after the deadline. |
| 4 (low) | Exit 1 when the pipe or the fork fails together with an error, and when the host ignores SIGCHLD. | Fixed: an error of the dispatcher itself blocks the call, and the dispatcher resets SIGCHLD. |
| 5 (low) | The message at the deadline gave size as the only cause, and the time limit has no switch. | The message now starts with "Try again once". The README says that the time limit has no switch. |
| 6 (low, tests) | 6 mutations passed all tests. | Tests added for 4 of them. 2 stay: `names[0]` for `names[-1]` (equal unless two names come in one read) and the flush of stderr (it is line-buffered). |
| 7 (low) | The deadline test had a margin of 0.3 s. | The deadline in those tests is 1 s. |
| 8 (low, documents) | Wording in the README, the CHANGELOG and two docstrings. | Fixed. Not changed: the "Python 3.10+" notes in `_common.py`, `lib/hook_flags.py` and `shell_parse.py` (3.10 is the tested floor; the hooks must also run on 3.9). |
| 9 (low) | A long session id with a lone surrogate failed in `_hash_key`. | Fixed. A transcript path with a lone surrogate stays a block that names the check. |
| 10 (low) | A closed stdout or stderr blocks a call. | Accepted: the host gives pipes. |
| 11 (information) | A check with no `run`, or a check that starts its own process, can leave a process after the kill. No shipped check does this. | Accepted. |

The reviewer also found one more slow scan (`find ... -delete` in gateguard, 200 KB of text: blocked at 4 s). It is in group 5.

Checks on 2026-12-21 on macOS, after the fixes: 753 tests pass on Python 3.10, 3.13 and 3.15. The dispatcher tests pass on Python 3.9 (86 tests; the full suite does not load there, because test files use `X | None` annotations). Each of 11 mutations of the fixes of the second review fails a test. The 13 mutations of 2026-12-20 were not run again. A command of 100 KB is blocked at 4.07 s on Python 3.10 and at 4.03 s on Python 3.9, and `git status` passes in 0.09 s. Python 3.15 reads stdin with `surrogateescape`, so input that is not UTF-8 counts there as "not JSON": no check runs and the exit code is 0.

B29, decided by Claude on 2026-12-22 (the owner can reverse it): a `GATEGUARD_BASH_EXTRA_DESTRUCTIVE` value that is not a valid pattern is an error of the check, so Bash calls are blocked and the message names the variable. Before, the value was ignored with a warning on stderr, as PRD 00004 asked, and the QA report recommended a visible warning. Reason: this is the case of B5 (a guard that cannot run), where the owner chose a block over a warning. Not checked: a Claude Code older than 2.1.295 with the `onFailure` key, a live host, Windows. Linux was not run locally: the `test` workflow covers it.

An independent reviewer read the B29 change on 2026-12-22 (7 items).

| Item | Finding | Disposition |
|---|---|---|
| 1 (medium) | A command that a built-in checkout rule gates first got the normal fact request, and its retry passed with no sign of the invalid value. | Fixed. The value is read before any verdict, so each Bash call is blocked. |
| 2 (low) | A repeat count that is too large (`x{4294967296}`) and nesting that is too deep blocked the call, but the message did not name the variable. | Fixed. |
| 3 (low) | Mutations of the rules survived the tests: a git command with an invalid value, invalid values other than an open bracket, Write and MultiEdit, the case of the letters. One assertion could not fail. | Fixed: tests added, the assertion removed. Not added: a test for a value of one space (it gates each command that has a space; the change did not touch this). |
| 4 (low) | The README and the CHANGELOG said more than the code did. | True after items 1 and 2. |
| 5 (low) | The message starts with the switch `BUVIS_DISABLED_HOOKS=gateguard_fact_force`, and the line that names the variable came after two tracebacks. With that switch the built-in Bash gate of gateguard is off too. | The traceback of the `re` module is removed, so the message is short. The switch is the documented meaning of B5: accepted. |
| 6 (information) | With the invalid value in the shell that runs the tests, 142 tests failed. | The base test case now removes the variable: 14 failures stay, in `test_dispatch.py`, `test_loop_fixtures.py`, `test_deny_first_line.py` and the in-process tests of `test_gateguard_fact_force.py`. Open, in group 6. |
| 7 (information) | Which values are valid depends on the Python version (`a++b` is valid from 3.11). | The README now says "Python `re` pattern for the `python3` that runs the hooks". |

## Open, accepted as work (8 groups)

| Group | Findings |
|---|---|
| 1. Dispatcher | B9 (each command is tokenized five times). B1 and B5: done on 2026-12-20, see above. |
| 2. Loop mode | Closed on 2026-12-20: no loop mode stays (A2), so B33 has no subject. |
| 3. Force-push guard | B3 (high; = A1): separators that touch the command, wrappers, `--mirror`, a `#` in a branch name. A30: `rm -f` on the next line is read as part of the push. |
| 4. Destructive commands in gateguard | B4 (high; = A6; intake 00021): usual flag spellings. B6 (= A8): quotes in comments and `$()` hide a command. B13 (a lone surrogate): fixed on 2026-12-20. B28 (= A40): a `..` path and a repo folder named `tmp`. |
| 5. Scan time | B7 (= A10), B8 (= A31), B10, B20, B21, A11: scans that are quadratic on large commands. Also the `find ... -delete` scan of gateguard (review of 2026-12-21). Since 2026-12-20 such a command is blocked at 4 s. |
| 6. Gateguard state | A12: an empty `GATEGUARD_STATE_DIR` makes the pruner delete `state-*.json` in the current directory. B12 (= A14), B23, A32. B22 (= A13): fixed on 2026-12-20. B29: fixed on 2026-12-22, see above. State that cannot be saved: fixed on 2026-12-21. From the B29 review: 14 tests take `GATEGUARD_BASH_EXTRA_DESTRUCTIVE` from the shell that runs them. |
| 7. Coverage of the other guards | B11 (= A3): a plugin path with a space. B14 (= A23), A22, A24: linter config. B15 (= A25): suppression markers. B24 (= A15): fixed on 2026-12-20. B16: more invisible code points. B25 (= A26): commit message forms. B26 (= A41): path forms of a redirect target. B27 (= A17), A27: newline as a separator. A16: commands through Monitor. A18 (commit and poll-loop cases). Intake 00022: wrapper value flags. |
| 8. Messages and documents | B17 (= A20), B18 (= A19), B19 (= A39), B31: message text. B30: dry run prints the full command. B32 (= A35), B34, B36, B37, B38 (= A43), B39 (= A42), B40 (= A45), B41, A34, A36, A38, A44 (rest): README, changelog and manifests. |

Not in a group: B35 (= A29). The central marketplace entry said "five hooks". Fixed on 2026-12-20: that entry and the two manifests of the plugin name nine checks.

## Notes

- Group 6 holds the one finding that can delete files outside the plugin (A12). Build it first.
- Groups 3 and 4 hold the two high findings that are older than the two batches (B3, B4). The release of the batch work does not make them worse.
- Group 8 changes message text that tests pin. Do it in one PRD, not by hand.
