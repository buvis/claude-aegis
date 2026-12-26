---
prd: docs/dev/project-management/prds/wip/00027-bound-bash-scan-time-v1.md
review: 1
date: 2026-12-26
head_sha: 4020d7fc62188e38a795583c77c899e063a5fa5b
codex_thread_id: 01a2b411-3f41-7122-8875-3a0ef89a47cc
reviewers: alice,blake,bob
agents:
  alice: available
  blake: available
  bob: available
  carl: unavailable
dispatch_rows:
  bob: 2b652264
  carl: a3ad302a
---

# Review: 00027-bound-bash-scan-time-v1

Diff range: `80f47b23066c6af919a6a3d094aa02b0717dde3e..4020d7fc62188e38a795583c77c899e063a5fa5b`

codex_rung_guard: not fired

Carl: unavailable. The copilot backend refused model `gemini-3.8-flash` ("is not available") with exit 1, on the first run and on the one retry. The runner did not class it as permanent (exit 4), so he is not latched for the batch. This diff has no UI.

Context pack: ok. Consolidation: `consolidate_findings.py`. Edits to its output: pipe characters inside issue cells are written as words or cut, and `mech-check` is added as finder to R11-R15, which name the same tests as the five replay lines.

The script did not fold three pairs of paraphrases: R4 with R18 (Alice, Bob), R19 with R22 (Alice, Bob), R20 with R24 (Blake, Bob).

## Review Summary

Reviewed: 4 completed tasks
PRDs checked: 00027-bound-bash-scan-time-v1

### Checks run by the coordinator

- R1 confirmed by execution against the base and HEAD hooks: `a=(1 2); ls docs/dev/tmp/ 2>/dev/null` and `f() { ls docs/dev/tmp/ 2>&1; }; f` were allowed and are now denied. The `tee` part of Blake's wording is not new: `f() { rg tee docs/dev/tmp/; }; f` was denied before too.
- R2 confirmed by execution: both example commits were denied and now pass unchecked.
- R5: the three combinations give the right verdict at HEAD (denied before, allowed now). Only the test rows are missing.
- R4 and R18: the original five test modules of the base, with only the four permitted `_is_blocked` replacements, all pass against the HEAD hooks.
- R11 to R15: resolved. The new tests run with `unittest` against the base code fail there: 182 failures and errors in the Unicode module, 6 in the redirect module, 4 in the reminder module, 3 in the commit module, and 4 shapes of the time test (`git `, `>`, `tee `, `$(a) `). The replay runs them with pytest, which counts a test as passed when only its subtests fail. The tests that do pass at the base pin verdicts that must not change.

## Consolidated Findings

| Ref | Consensus | Severity | Issue | File | Task | Found By |
|-----|-----------|----------|-------|------|------|----------|
| R1 | [2/3] | 🟠 | The redirect guard now denies harmless reads in unreadable commands. Any coarse or truncated text with a tree path and any ">" is blocked (2>/dev/null, 2>&1, >&2, "->"). Verified old=allow, new=deny for `a=(1 2); ls docs/dev/tmp/ 2>/dev/null` and `f() { ls docs/dev/tmp/ 2>&1; }; f`. The PRD lists only new allows. The design accepted read-only over-denial, but the fix is small: in step 2 require a write operator before the path, as the old regex did. This must still match `> $(pwd)/docs/dev/tmp/y` | hooks/block_working_document_redirects.py:50 | 3 | ALICE, BLAKE |
| R2 | [1/3] | 🟡 | The commit check misses real commits in unreadable commands (arrays, functions), which the old regex caught. The coarse reading splits at "$(" and at spaces inside quotes. Verified: `a=(x); git -C $(pwd) commit` gives no commit call, and `a=(x); git -c user.name='a b' commit` gives subcommand "a", so a bad -m message now passes. The design's accepted losses do not list this. Fix: also apply the old git..commit regex to reading.coarse_texts, here and in hooks/nag_sweep_fix.py:32 | hooks/validate_commit_msg.py:94 | 2 | ALICE |
| R3 | [1/3] | 🟡 | Writes the shell would run are now allowed, though the spec only allows here-documents that no shell reads. Examples: `source /dev/stdin <<'EOF'`, `. /dev/stdin <<'EOF'`, `su <<'EOF'`, `at now <<'EOF'`, `(bash) <<'EOF'`, `{ bash; } <<'EOF'` with a redirect into a guarded tree in the body, and echo of that write piped into `{ bash; }`. `read_commands` reads none of these. gateguard already treats `su`, `at`, `batch`, `parallel` and `crontab` as input runners (hooks/gateguard_fact_force.py:108). The commit check shares the gap (traced in code, not run) | hooks/shell_parse.py:443 | 3 | BLAKE |
| R4 | [1/3] | 🟡 | The PRD permits changes only to four existing `_is_blocked` calls. Restore the original sampled tests, BOM tests, malformed-input tests and subprocess helper. Keep additional coverage separate. | hooks/tests/test_block_invisible_unicode.py:66 | 1 | BOB |
| R5 | [1/3] | 🟡 | The redirect tests omit the promised combination of quoted redirect text with an escaped quote, comment or unrelated here-document. Add allow cases for all three combinations. | hooks/tests/test_block_working_document_redirects.py:399 | 3 | BOB |
| R6 | [1/3] | 🟡 | Both commit messages in the mixed-command regression test are invalid. The test can pass by validating the inert message alone. Remove the message flag from the inert example so only the real commit supplies an invalid message. | hooks/tests/test_validate_commit_msg.py:276 | 2 | BOB |
| R7 | [1/3] | 🟡 | `refusal_reason` treats every decision other than `allow` as a refusal. Require an explicit `deny` before accepting a refusal reason, so an `ask` decision cannot satisfy a denial assertion. | hooks/tests/test_scan_time.py:124 | 4 | BOB |
| R8 | [1/3] | 🟡 | Three tests rebuild the same sequence of 70 harmless payloads. Extract one shared fixture for the reader-limit cases. | hooks/tests/test_block_working_document_redirects.py:483 | 3 | BOB |
| R9 | [1/3] | 🟡 | `_verdict` says coarse commands receive only text checks, although both record checks also inspect them. Correct the comment to describe the additional text checks. | hooks/block_working_document_redirects.py:39 | 3 | BOB |
| R10 | [1/3] | 🟡 | The changelog promises unconditional relief from quoted-text denials and scan timeouts. Qualify these claims to reflect the documented nested-echo and repeated-checkout exceptions. | CHANGELOG.md:28 | general | BOB |
| R11 | [1/3] | 🟡 | Replay reports 17 Unicode tests passing against a base that lacks `BLOCKED_RE`. Run the overlaid `TestIsBlocked` class with unittest against the base and inspect individual subtest failures and the imported module path. | hooks/tests/test_block_invisible_unicode.py:66 | 1 | BOB, mech-check |
| R12 | [1/3] | 🟡 | Replay reports 20 redirect tests passing against the base, including the two intended false-denial fixes. Run `test_allows_here_document_body_written_to_a_file` and `test_allows_write_named_only_in_a_comment` individually against the base dispatcher and inspect each subtest verdict. | hooks/tests/test_block_working_document_redirects.py:399 | 3 | BOB, mech-check |
| R13 | [1/3] | 🟡 | Replay reports five reminder tests passing against the base, including `test_returns_none_when_other_commands_only_name_a_commit`. Run that method against the base with unittest and check each command separately against the old regex. | hooks/tests/test_nag_sweep_fix.py:141 | 2 | BOB, mech-check |
| R14 | [1/3] | 🟡 | Both whole-call tests reportedly pass against the base despite the recorded quadratic scans. Run the overlaid `test_scan_time` against the base with unittest, confirm `DISPATCH` resolves inside that worktree and record elapsed time and stderr for each shape. | hooks/tests/test_scan_time.py:162 | 4 | BOB, mech-check |
| R15 | [1/3] | 🟡 | Replay reports ten commit tests passing against the base. Run `TestTextThatOnlyNamesACommit` against the base with unittest and distinguish unchanged verdicts from the intended false-denial fixes, including the quoted `rg` case. | hooks/tests/test_validate_commit_msg.py:249 | 2 | BOB, mech-check |
| R16 | [1/3] | ⚪ | Real writes and commits that were denied before now pass through `noglob eval '...'`, `nocorrect eval '...'` (zsh) and `fish --command '...'`. The quoted text runs, but it is not read as a payload, because eval must be the command word and only -c flags are read. Neither the PRD's allow list nor the design's risk list names these | hooks/shell_parse.py:628 | general | ALICE |
| R17 | [1/3] | ⚪ | The CHANGELOG names only verdicts that became allows. It omits the new denials a user will see: `>&` and `<>` writes into the trees, and unreadable commands that only read a tree path. The commit line also omits that the fix-commit reminder no longer fires on text that only names a commit | CHANGELOG.md:29 | general | ALICE |
| R18 | [1/3] | ⚪ | The PRD success metric says present tests pass without a change except the four _is_blocked calls. This file merged or removed other present tests (FailOpenFieldValues, envelope, BOM mid-string, sampled-range tests, subprocess_result) and added tests the PRD did not ask for. I saw no lost case | hooks/tests/test_block_invisible_unicode.py:628 | 1 | ALICE |
| R19 | [1/3] | ⚪ | The file is 1005 lines, over the 800-line limit. The excess predates this diff and was already deferred; this diff adds to it | hooks/gateguard_fact_force.py:199 | 4 | ALICE |
| R20 | [1/3] | ⚪ | A large harmless command can still hit the watchdog: 300 KB of `git checkout main ` or `git switch main ` took 4.04 s and was blocked in `gateguard_fact_force` (measured through dispatch.py). `_has_discard_checkout_or_switch` is quadratic and runs for up to 64 calls. These shapes are not in the spec's list and are artificial, but CHANGELOG.md:31 states the fix without that limit | hooks/gateguard_fact_force.py:147 | 4 | BLAKE |
| R21 | [1/3] | ⚪ | The commit check ignores `Reading.truncated`. A `git commit -m "wip"` inside a `bash -c` that follows more than 64 distinct payloads is not found, so its message is not validated. The redirect guard handles this case; the commit check does not (traced in code, not run) | hooks/validate_commit_msg.py:94 | 2 | BLAKE |
| R22 | [1/3] | ⚪ | `gateguard_fact_force.py` exceeds the 800-line limit. The existing size violation is explicitly deferred, and splitting the module exceeds this PRD's scope. | hooks/gateguard_fact_force.py:995 | 4 | BOB |
| R23 | [1/3] | ⚪ | Nested `echo` substitutions can still produce false denials. The design records this shared scanner limitation, and changing payload discovery exceeds the specified hook migration. | hooks/validate_commit_msg.py:94 | general | BOB |
| R24 | [1/3] | ⚪ | Repeated `git checkout` pairs retain quadratic behavior. The design explicitly excludes this shape from the timing contract. | hooks/gateguard_fact_force.py:147 | 4 | BOB |
| R25 | [1/3] | ⚪ | Commit message extraction still scans the entire command, so inert message text can invalidate a real commit. The PRD explicitly assigns extraction changes to 00028. | hooks/validate_commit_msg.py:77 | 2 | BOB |

## Alice

Six findings: R1, R2, R16, R17, R18, R19. Full text: `docs/dev/tmp/alice-output-00027c1.txt`.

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

Four findings: R1 (raised as high), R3, R20, R21. Full text: `docs/dev/tmp/blake-output-00027c1.txt`. He measured the time test on 3.10.22 and 3.13.14 as passing.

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

Codex, doubt and de-slop lens. FIX: R4 to R10. VERIFY: R11 to R15 (all resolved above, none queued as a check). KNOWN: R22 to R25.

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

Verdict: 25 findings
Tests: 1333 passed, 0 failed, 0 skipped (suite run this cycle with dev/bin/release-checks, exit 0; count read from the unittest summary in the gate log)
