---
prd: docs/dev/project-management/prds/wip/00026-gate-destructive-commands-by-words-v1.md
review: 2
date: 2026-12-26
head_sha: 80cea6deb5fd840dc97f809af6e2a53c2ec69f7c
codex_thread_id: 01a2b20f-17f6-7130-a88e-c5dec93a162e
reviewers: alice,blake,bob
agents:
  alice: available
  blake: available
  bob: available
  carl: unavailable
dispatch_rows:
  bob: 80dcda90
  carl: 6042840c
---

# Review: 00026-gate-destructive-commands-by-words-v1

Diff range: `0f00a11b158eeabfa3bd09447a4a9330ea2af983..80cea6deb5fd840dc97f809af6e2a53c2ec69f7c`

codex_rung_guard: not fired

pack: ok

## Review Summary

Reviewed: 7 completed tasks (incremental review of the cycle 1 rework, tasks 6 and 7)
PRDs checked: 00026-gate-destructive-commands-by-words-v1

### Agent Status

- Alice: ✅ Available (native Claude subagent, consensus lens)
- Blake: ✅ Available (native Claude subagent, blind/PRD-only lens)
- Bob: ✅ Available (codex, doubt lens + de-slop, rubric D1-D5)
- Carl: ⚠️ Unavailable: gemini-run backend copilot, model gemini-3.8-flash, exit 1 twice (first run and the one retry): "Model gemini-3.8-flash is not available". Not the permanent exit-4 class, so Carl is not latched for the batch.
- Eve: ⏸️ Disabled: resolved doubt reviewer is `codex`, and no task was implemented by codex.

Consensus engine: `legacy` (single Alice subagent).

### Consolidation notes

- **The final merge was model-side.** `consolidate_findings.py` ran and gave 13 rows. It kept Bob's report of the grouped SQL flag apart from the same defect of Alice and Blake (now R1), and it dropped Alice's line on unpiped `echo` text (now in R3). The main session corrected both.
- R1 was Medium for Alice and High for Blake and Bob. R3 was Low for Alice and Medium for Bob. Each row has the highest severity.
- Bob's VERIFY item was run in this session: the claim is true (R7). Nothing is queued.
- There is no checks file of cycle 1, so nothing is carried forward.

### Auto-dismissed (ledger)

- Blake, Medium: a shell word anywhere makes every here-document and piped echo count as run. Discarded in cycle 1: the design accepts it, it asks more, never less.
- Blake, Medium: with an SQL client, every here-document and echo is searched. Discarded in cycle 1: the design chose the wider reading.
- Blake, Low: `gdd` is gated under the `dd` rule. Discarded in cycle 1: the base gates it too.

### Checks the main session ran

- **The commands named in R1 to R4 of cycle 1 are gated at HEAD.** The probe scripts ran each named pipe reader, job runner, git form and attached SQL form through `_is_destructive`.
- **R1 and R2 below are true.** `psql -ec'DROP TABLE users'`, `sqlcmd -q"drop table x"` and `find . -exec git clean -e + -f {} \; -print` pass at HEAD. They pass at the base commit d24c534 too, so the PRD made no gated command of these pass. They are gaps in the fix, not lost gates.
- **R3 is true.** `echo 'rm -rf x' > n.txt`, then `ls` piped into `sh`, passes at the base and is gated at HEAD.
- **R5 is true for a dry run with a force flag:** `git clean -f -e + -n` is gated at HEAD. The base gates it too.
- **R12.** `rg` finds no `/repo/tmp/../src/a.py` in the path tests.

## Consolidated Findings

| Ref | Consensus | Severity | Issue | File | Task | Found By |
|-----|-----------|----------|-------|------|------|----------|
| R1 | [3/3] | 🟠 | R4 of cycle 1 is only partly fixed. `_SQL_FLAG_RE` cuts a flag group at its first `c`, `e` or `Q`, so `psql -ec'DROP TABLE users'`, `psql -Xec"drop table users"` and `sqlcmd -eQ"drop table users"` leave `cDROP` and pass. `sqlcmd -q"drop table x"` passes too, because `q` is not in the class. The changelog says that SQL attached to a grouped flag asks for facts. Cut up to the SQL word instead, and add a test row for each form | hooks/gateguard_fact_force.py:100 | 6 | ALICE, BLAKE, BOB |
| R2 | [1/3] | 🟠 | R3 of cycle 1 is only partly fixed. `find . -exec git clean -e + -f {} \; -print` passes: the full argument list reads `-print` as a dry run, and the cut list loses `-f`. Find the real end of the `find -exec` command, and add this case as a test row | hooks/gateguard_fact_force.py:238 | 6 | BOB |
| R3 | [2/3] | 🟡 | The rework reads the text of every `echo` and `printf` as commands when any text holds a pipe sign (also a logical OR) and any shell or runner word appears, even when the text goes to a file or nowhere. `echo "rm -rf x" > notes.txt` before `ls` piped into `sh`, and `echo 'git restore .'` before a logical OR with `bash -c 'true'`, now ask; both passed before. Require a real pipe, skip an `echo` that redirects to a file as `shell_parse.written_texts` does, and add negative tests | hooks/gateguard_fact_force.py:199 | 6 | ALICE, BOB |
| R4 | [1/3] | 🟡 | `_INPUT_RUNNERS` counts every `crontab` call as a reader of commands, also the read-only `crontab -l`. Limit it to the forms that read job definitions from standard input, and test both forms | hooks/gateguard_fact_force.py:102 | 6 | BOB |
| R5 | [1/3] | 🟡 | Neither dry-run test contains a force flag, so both pass even if the dry-run rule is removed. Add `git clean -f -e + -n` and its semicolon form. Both must pass, but the cut reading gates them | hooks/tests/test_gateguard_commands_bypasses.py:97 | 6 | BOB |
| R6 | [1/3] | 🟡 | Without a delimiter, a harmless git call runs `_git_args_destroy` twice with the same arguments. Return the full verdict directly when `end == len(args)` | hooks/gateguard_fact_force.py:239 | 6 | BOB |
| R7 | [1/3] | 🟡 | `_piped_echoes` joins the raw arguments of `printf` and does not apply the format. `printf 'git %s\n' 'reset --hard'` piped into `su` or `sh` passes (probed; the base passes it too) | hooks/gateguard_fact_force.py:205 | 6 | BOB |
| R8 | [1/3] | 🟡 | The PRD says that its list of new allows is complete, but the changelog declares more: `${X:-rm -rf build}` as the command word and `docker exec c \truncate -s 0 f` | CHANGELOG.md:25 | 1 | BLAKE |
| R9 | [1/3] | 🟡 | [MECH] 15 tests of the new module pass in the replay against the pre-change code | hooks/tests/test_gateguard_commands_bypasses.py | general | mech-check |
| R10 | [1/3] | ⚪ | The `\n` replacement for `printf` works on the shell path only. `printf 'select 1;\ndrop table x;\n'` piped into `psql` passes, because `\ndrop` has no word boundary. It passed before the rework too. Move the replacement into `_piped_echoes` | hooks/gateguard_fact_force.py:326 | 6 | ALICE |
| R11 | [1/3] | ⚪ | The skill still says that the arguments of `echo` do not count and names no job runner, although text that reaches `su`, `at`, `batch`, `parallel` or `crontab` now asks for facts | skills/gateguard/SKILL.md:61 | 7 | ALICE |
| R12 | [1/3] | ⚪ | The table row for an edit of `/repo/tmp/../src/a.py` has no test, although the PRD wants each row as a named test. By reading the code, the path is gated | hooks/tests/test_gateguard_paths.py:95 | 4 | BLAKE |
| R13 | [1/3] | ⚪ | Dispatch IDs `c7ea8606` and `f5b758fd` each have two completion records with different durations. The recorder belongs to the orchestration workflow, outside this PRD | docs/dev/project-management/autopilot/dispatch-metrics.jsonl:953 | general | BOB |

## Alice

Raised R1, R3, R10, R11.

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
R13: fail

## Blake

Raised R1, R8, R12, and the three auto-dismissed findings above.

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

Raised R1, R2, R3, R4, R5, R6, R7, R13. R7 was in his VERIFY bucket, R13 in KNOWN.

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
R13: fail
D1: pass
D2: pass
D3: pass
D4: pass
D5: pass

Verdict: 13 findings

The gate could not parse the unittest summary, so the count below comes from its log (`Ran 1285 tests`, `OK`, exit 0).

Tests: 1285 passed (suite run this cycle)
