---
prd: docs/dev/project-management/prds/wip/00030-correct-messages-and-documents-v1.md
review: 1
date: 2026-12-27
head_sha: 2e5f32357f66fdfc22d7fcc1a689733b536ccc83
codex_thread_id: 01a2b6f5-0757-7df1-84a3-b686f8a13d62
reviewers: alice,blake,bob
agents:
  alice: available
  blake: available
  bob: available
  carl: unavailable
dispatch_rows:
  bob: 900b0676
  carl: e91df424
---

# Review: 00030-correct-messages-and-documents-v1

Diff range: `76e781b795bbd8f5baf8a8c3df9989b64e2b3b48..2e5f32357f66fdfc22d7fcc1a689733b536ccc83`

codex_rung_guard: not fired

pack: ok

## Review Summary

Reviewed: 7 completed tasks. No critical or high finding from any reviewer.

- Carl: unavailable. The copilot backend answers `Model "gemini-3.8-flash" is not available`, exit 1, on the first run and on the one retry. The UI lens did not run; the diff has no UI.
- Consolidation: `consolidate_findings.py`, then edited by hand. The script left three pairs apart that name one defect in one file (changelog lines, hook id constant, file length). They are merged here as R1, R2 and R3, so the numbers are not those of the script. `mech-check` is added as finder where a mechanical replay line names the same tests.

### Measured by the main session

- **Fail-first replay:** the staged replay ran with pytest, which counts a test as passed when only its subtests fail. A replay with `unittest` of the current tests on the base code (`76e781b`) fails in `test_deny_first_line.py` (all 4 tests), `test_hook_flags.py` (7), `test_nag_sweep_fix.py` (7), `test_prefer_tools.py` (6), `test_block_poll_loops.py` (4), `test_block_invisible_unicode.py` (6), `test_gateguard_fact_force.py` (7), `test_gateguard_fact_force_destructive.py` (6) and `test_validate_commit_msg.py` (1). This closes R10 to R13.
- `test_readme.py` passes on the base. The base table already had each check and tool, and the tests that change a copy of the README show that the safeguard can fail.
- **Prerequisites:** PRDs 00028 and 00029 are both in `prds/done/`. This closes R14.
- **VERIFY items of Bob:** all five were run or checked above, so none is queued.

## Consolidated Findings

| Ref | Consensus | Severity | Issue | File | Task | Found By |
|-----|-----------|----------|-------|------|------|----------|
| R1 | [2/3] | 🟡 | The changelog adds four Changed entries where the design requires three. Merge the separate gateguard skill entry into the denial messages entry. | CHANGELOG.md:17 | 7 | BOB, ALICE |
| R2 | [2/3] | 🟡 | The reminder duplicates the hook identifier in the disabled check and preview. Define the required `_HOOK_ID = "nag_sweep_fix"` and use it in both places. | hooks/nag_sweep_fix.py:55 | 1 | BOB, ALICE |
| R3 | [2/3] | ⚪ | `gateguard_fact_force.py` has 1023 lines, over the 800-line limit. The excess predates the diff, and task 3 says not to split the file here. | hooks/gateguard_fact_force.py:800 | 3 | ALICE, BOB |
| R4 | [1/3] | 🟡 | The gateguard skill does not list the same triggers as the code. It says quoted text that nothing runs and the arguments of `echo` or `rg` do not count. In a command the scanner reads coarsely (array, function, quotes inside `${...}`) they do count. The skill has no coarse-reading exception. Line 57 also leaves out `git switch --force`, which the code gates | skills/gateguard/SKILL.md:61 | Phase 2 | BLAKE |
| R5 | [1/3] | 🟡 | The README says any non-empty dry-run value enables the flag. The reminder test at hooks/tests/test_nag_sweep_fix.py:421 confirms that whitespace alone disables it. Say "any non-blank value." | README.md:38 | 6 | BOB |
| R6 | [1/3] | 🟡 | The disabled-before-read test accepts an implementation that reads the payload before checking the flag. Mock `read_input` and assert that the disabled path never calls it. | hooks/tests/test_nag_sweep_fix.py:394 | 1 | BOB |
| R7 | [1/3] | 🟡 | The pipe examples describe `head -n file` and `tail -n file` as file operands. The `-n` option consumes `file` as its count. Use `head -n 5 file` and `tail -n 5 file` in both examples and the table. | rules/tools.md:24 | 7 | BOB |
| R8 | [1/3] | 🟡 | `_table_tools` accepts any pipe-prefixed line under the heading, even when the Markdown table header and separator are absent. Require the table structure and add a mutation test that removes its separator. | hooks/tests/test_readme.py:22 | 6 | BOB |
| R9 | [1/3] | 🟡 | Four test methods repeatedly launch the same hook for each fixture. Combine the two layout assertions and the two policy assertions within their respective classes, reusing each subprocess result. | hooks/tests/test_deny_first_line.py:159 | 4 | BOB |
| R10 | [1/3] | 🟡 | Replay reports four denial tests passing against base despite changed expected messages. | hooks/tests/test_deny_first_line.py:159 | 4 | BOB, mech-check |
| R11 | [1/3] | 🟡 | Replay reports five preview tests passing against base. | hooks/tests/test_hook_flags.py:311 | 2 | BOB, mech-check |
| R12 | [1/3] | 🟡 | Replay reports seven reminder tests passing against base. | hooks/tests/test_nag_sweep_fix.py:379 | 1 | BOB, mech-check |
| R13 | [1/3] | 🟡 | Replay reports seven cat advice tests passing against base. | hooks/tests/test_prefer_tools.py:656 | 5 | BOB, mech-check |
| R14 | [1/3] | 🟡 | The supplied batch record lists both prerequisites on hold. Check that both files are in `prds/done/` before closing this PRD. | docs/dev/project-management/prds/wip/00030-correct-messages-and-documents-v1.md:3 | general | BOB |
| R15 | [1/3] | 🟡 | The reminder's broad exception handler silently discards unexpected failures in the new preview and reminder paths. Preserve silent handling of malformed input and report unexpected failures without printing the payload or changing the exit status. | hooks/nag_sweep_fix.py:81 | 1 | BOB |
| R16 | [1/3] | 🟡 | All seven README tests pass against base because its table already lists the routed checks and tools. The mutation tests still exercise the new documentation safeguard. | hooks/tests/test_readme.py:76 | 6 | BOB, mech-check |
| R17 | [1/3] | ⚪ | The Debug flags text says that "their output" (the five checks and the reminder hook) shows up only in the host's hook events and not in the session. That is false for the normal `nag_sweep_fix` reminder, which reaches the agent as `additionalContext`. Say "the disabled warning and the dry-run preview" instead of "their output" | README.md:45 | 6 | ALICE |
| R18 | [1/3] | ⚪ | A `cat` that only reads is told "Use the Write tool to create the file." when only stderr goes to a file (`cat a 2>err.log`), because the redirect check ignores the file descriptor. The PRD says a `cat` with a file argument and no write keeps the Read advice. | hooks/prefer_tools.py:110 | Phase 1 | BLAKE |
| R19 | [1/3] | ⚪ | An appending `cat` gets an extra second line, "To append, use Edit and keep the present content.", which is not in the PRD ("only the first line changes"). The line does stop Write from overwriting the file, so it needs a PRD note rather than removal | hooks/prefer_tools.py:118 | Phase 1 | BLAKE |
| R20 | [1/3] | ⚪ | A standalone `cat <<X` supplies standard input without creating a file. The Write advice follows the explicit design and acceptance tests. Correcting that distinction requires a contract change. | hooks/prefer_tools.py:108 | 5 | BOB |

## Alice

Raised R1, R2, R3 and R17.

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

Raised R4, R18 and R19.

B1: fail
B2: pass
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
B16: fail
B17: pass
B18: pass
B19: pass

## Bob

Raised R1 to R3, R5 to R16 and R20.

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
R13: fail
D1: pass
D2: pass
D3: pass
D4: pass
D5: pass

Verdict: 20 findings

The gate parser cannot read the unittest summary, so the count comes from the log of the staged gate run of `dev/bin/release-checks`: `Ran 1472 tests`, `OK`, exit 0.

Tests: 1472 passed (suite run this cycle)
