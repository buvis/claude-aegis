---
prd: docs/dev/project-management/prds/wip/00026-gate-destructive-commands-by-words-v1.md
review: 1
date: 2026-12-26
head_sha: 0f00a11b158eeabfa3bd09447a4a9330ea2af983
codex_thread_id: 01a2b20f-17f6-7130-a88e-c5dec93a162e
reviewers: alice,blake,bob
agents:
  alice: available
  blake: available
  bob: available
  carl: unavailable
dispatch_rows:
  bob: c7ea8606
  carl: f5b758fd
---

# Review: 00026-gate-destructive-commands-by-words-v1

Diff range: `d24c534ad8ea7a25530757a44f462db092a5d32e..0f00a11b158eeabfa3bd09447a4a9330ea2af983`

codex_rung_guard: not fired

pack: ok

## Review Summary

Reviewed: 5 completed tasks (full review)
PRDs checked: 00026-gate-destructive-commands-by-words-v1

### Agent Status

- Alice: ✅ Available (native Claude subagent, consensus lens)
- Blake: ✅ Available (native Claude subagent, blind/PRD-only lens)
- Bob: ✅ Available (codex, doubt lens + de-slop, rubric D1-D5)
- Carl: ⚠️ Unavailable: gemini-run backend copilot, model gemini-3.8-flash, exit 1 twice (first run and the one retry): "Model gemini-3.8-flash is not available". Not the permanent exit-4 class, so Carl is not latched for the batch.
- Eve: ⏸️ Disabled: resolved doubt reviewer is `codex`, and no task was implemented by codex.

Consensus engine: `legacy` (single Alice subagent).

### Consolidation notes

- **The final merge was model-side.** `consolidate_findings.py` ran and gave 24 rows, but it folded four different defects of `hooks/gateguard_fact_force.py` into one row and kept some pairs apart (attached SQL, piped shells, file size, changelog). The main session split and merged them by defect.
- When reviewers gave one defect different severities, the row has the highest one: R1 was Medium for Alice, R3 Low for Blake, R4 Medium for Alice, R7 Low for Bob.
- Bob's three VERIFY items are the mechanical replay lines. They were checked in this session (R17), so none is queued.
- Alice's eighth line is a comment on the same replay lines and is part of R17.
- Cycle 1: no earlier checks file and no ledger, nothing is carried forward.

### Checks the main session ran

- **Verdict probes at HEAD and at the base.** Each command named in R1 to R4 as a pass was run through `_is_destructive`, except Alice's `{ bash; }`, `while read` and `sqlcmd -Q` forms. The unquoted `echo` forms of R1, all forms of R2 and `git checkout + .` of R3 are gated at the base and pass at HEAD, so they are regressions. The `git clean -e + -f` form and the attached SQL of R4 pass at both.
- **False questions.** The `tee` and `m.txt` examples of R5 and R6 are gated at the base too. Only `echo 'drop table x'; ls` piped into `wc -l`, then `psql -l`, is a new question.
- **`gdd if=a of=b`** is gated at the base too, so R10 is wrong.
- **Replay.** The three new test modules were run with unittest on an export of the base commit. The tests fail there on missing symbols (`_has_flag`, `_FILE_PROGRAMS`). The replay tool counts a test whose subtests fail as a pass.

## Consolidated Findings

| Ref | Consensus | Severity | Issue | File | Task | Found By |
|-----|-----------|----------|-------|------|------|----------|
| R1 | [2/3] | 🟠 | Text that `echo` or `printf` pipes into a shell that `read_commands` does not trace is not read, although the here-document form of the same runner is gated. `echo rm -rf x` piped into `su`, `su - bob`, `at now`, `. /dev/stdin`, `source /dev/stdin`, `sudo -u bob -s`, `{ bash; }` or `while read l; do eval "$l"; done` passes, quoted or not. The base gated the unquoted forms. `_runs_a_shell` only queues `here_texts`: also queue the piped `echo` and `printf` text when a shell runs (`shell_parse.written_texts` gives it), and add a test row for each form | hooks/gateguard_fact_force.py:303 | 3 | ALICE, BLAKE |
| R2 | [1/3] | 🟠 | A here-document or piped text run by `parallel`, `batch` or `crontab -` is no longer read. `parallel <<EOF`, `batch <<EOF` and `crontab - <<EOF` with `rm -rf x`, and `cat <<EOF` with `git reset --hard` or `echo rm -rf x` piped into `parallel`, were gated at the base and now pass. These programs run the lines in a shell, so the closed list of new allows in the PRD does not cover them. Count them as shell runners and add a test row for each form | hooks/gateguard_fact_force.py:279 | 3 | BLAKE |
| R3 | [2/3] | 🟠 | Git arguments are cut at every word `+` or `;`, which is meant for the end of `find -exec`. `git clean -e + -f`, `git clean -e '+' -fd`, `git clean -e ";" -fd` and `git checkout + .` pass, although each destroys files, and the base gated the last one. Cut only at the real end of a `find -exec` command, keep `find . -exec git clean -f {} \; -print` gated, and add test rows | hooks/gateguard_fact_force.py:223 | 2 | BLAKE, BOB |
| R4 | [2/3] | 🟠 | SQL attached to a flag other than a leading `-c` or `-e` passes: `psql -tAc'DROP TABLE users'`, `mysql -Ne'truncate t'`, `mysql -Be"truncate t"` and `sqlcmd -Q"drop table x"`. The PRD gates destructive SQL in all input of an SQL client. The regex needs a word boundary, so cut the whole short flag group (also `-Q`) before the search, and add a test row for each form | hooks/gateguard_fact_force.py:207 | 1 | ALICE, BOB |
| R5 | [2/3] | 🟡 | Printed SQL is not tied to the pipe of the client. Any pipe sign in any text makes every `echo` argument count, also a quoted one or a logical OR, so `echo "drop table x"; ls` piped into `wc -l`, then `psql -l`, is gated. Any client also makes every here-document count, as in `cat > m.txt <<EOF` with `delete from t`, followed by `psql -l` | hooks/gateguard_fact_force.py:210 | 1 | BLAKE, BOB |
| R6 | [2/3] | 🟡 | A shell word anywhere makes every here-document run as shell code. `tee n.txt <<EOF` with `rm -rf x`, followed by `ls sh` or `source .venv/bin/activate`, is gated, and `sudo -u bob cat -s <<EOF` is read as a sudo shell because the options of `cat` count as options of sudo | hooks/gateguard_fact_force.py:288 | 3 | BLAKE, BOB |
| R7 | [2/3] | 🟡 | The file has 960 lines, over the 800-line limit, and this change grew it from about 916. Move the command rules (constants through `_is_destructive`) into their own module | hooks/gateguard_fact_force.py:88 | 3 | ALICE, BOB |
| R8 | [2/3] | ⚪ | The Fixed entry does not name all text that is no longer gated. It omits a here-document that no shell and no SQL client reads (`cat > a.sh <<'EOF'`), `git push --force-if-includes` alone, and two losses that the design accepts beside `cat truncate.log`: a command-word default such as `${X:-rm -rf build}`, and an escaped `\truncate` behind a runner (`docker exec c \truncate -s 0 f`) | CHANGELOG.md:25 | 5 | ALICE, BLAKE |
| R9 | [1/3] | ⚪ | `docker exec c \truncate -s 0 f` and `sudo -u bob \truncate -s 0 f` were gated before and now pass. An escaped word counts as quoted, and `_QUOTED_PROGRAMS` leaves out `truncate` | hooks/gateguard_fact_force.py:101 | 3 | BLAKE |
| R10 | [1/3] | ⚪ | `gdd` was added to the file-program rules. The PRD names only `rm`, `find`, `truncate` and `dd`, and the old pattern did not match `gdd` | hooks/gateguard_fact_force.py:97 | 1 | BLAKE |
| R11 | [1/3] | 🟡 | Simplification: the loop over single names in `_runs_a_shell` only tests existence. Replace it with one call `invocations(commands, *SHELL_NAMES, "su", "at")` | hooks/gateguard_fact_force.py:281 | 3 | ALICE |
| R12 | [1/3] | 🟡 | The retry test verifies repeated identical commands but never checks that a second distinct destructive command requests facts in the same session. Add that assertion | hooks/tests/test_gateguard_commands.py:776 | 3 | BOB |
| R13 | [1/3] | 🟡 | The unset-HOME test uses unrelated temporary directories. It would pass if home-directory detection stopped working without HOME. Supply a controlled home lookup and assert that its directory is rejected | hooks/tests/test_gateguard_paths.py:284 | 4 | BOB |
| R14 | [1/3] | 🟡 | Two tests duplicate the entire working-directory fallback matrix for absent and empty `CLAUDE_PROJECT_DIR`. Parameterize those two environment states in one test | hooks/tests/test_gateguard_paths.py:262 | 4 | BOB |
| R15 | [1/3] | 🟡 | The SQL predicate materializes every client call and joined SQL string before checking for matches. Check client arguments as they are visited and return immediately on a match | hooks/gateguard_fact_force.py:202 | 1 | BOB |
| R16 | [1/3] | 🟡 | The nested test module repeats the seven SQL client names already enumerated in the command tests. Define one expected-client tuple in the shared test module and reuse it | hooks/tests/test_gateguard_commands_nested.py:24 | 1 | BOB |
| R17 | [1/3] | 🟡 | [MECH] 46 command tests, 13 nested-command tests and 22 path tests pass in the base replay, although the base has none of the new symbols | hooks/tests/test_gateguard_commands.py:43 | general | BOB, mech-check |
| R18 | [1/3] | ⚪ | Stale comment: it still names the "/tmp/" segment, which this change removed from `_WORKING_DOC_DIR_SEGMENTS` | hooks/tests/test_gateguard_fact_force.py:255 | 4 | ALICE |

## Alice

Raised R1, R4, R7, R8, R11, R18, and the comment that is now part of R17.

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

Raised R1, R2, R3, R5, R6, R8, R9, R10.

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
B16: pass
B17: pass
B18: pass
B19: pass

## Bob

Raised R3, R4, R5, R6, R7, R12, R13, R14, R15, R16, R17. R7 was in his KNOWN bucket, R17 in VERIFY.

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

Verdict: 18 findings

The gate could not parse the unittest summary, so the count below comes from its log (`Ran 1270 tests`, `OK`, exit 0).

Tests: 1270 passed (suite run this cycle)
