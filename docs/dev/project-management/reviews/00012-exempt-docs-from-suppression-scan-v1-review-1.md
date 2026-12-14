---
prd: 00012-exempt-docs-from-suppression-scan-v1.md
cycle: 1
date: 2026-12-14
head_sha: 1f55828ca67a1031828380fb809ccfd900e36b41
codex_thread_id: 01a274a4-d6f3-7cb0-85ff-4ba5302e6473
reviewers: alice,blake,bob
---

# Review cycle 1 — 00012-exempt-docs-from-suppression-scan-v1

Diff range: fdfd7c8848245ac077d703ca9e7916abffdb9cf1..1f55828ca67a1031828380fb809ccfd900e36b41 (full review, the PRD's whole work range)

codex_rung_guard: not fired

carl: runtime failure (exit 1, copilot backend, model gemini-3.8-flash: "You have exceeded your monthly quota"). Not exit 4, so Carl is not latched for the batch; his `ui` lens is `failed` this cycle. Consensus counts are therefore out of 3 reviewers, not 4.

pack: ok

## Consolidated Findings

| Ref | Consensus | Severity | Issue | File | Task | Found By |
|-----|-----------|----------|-------|------|------|----------|
| R1 | [2/3] | 🟡 | assumptions.md was overwritten wholesale again. It now holds only PRD 00012 tasks 1-2, so the PRD 00008, 00010 and 00011 sections (about 250 lines of history) are gone. Tasks 3-5 of this PRD have no entry either. Earlier review cycles already restored this file once for PRD 00010 and again for PRD 00011. Fix: restore the prior sections from `git show fdfd7c8:docs/dev/project-management/meta/assumptions.md`, then append the PRD 00012 section under its own heading and add tasks 3-5. | docs/dev/project-management/meta/assumptions.md:1 | general | ALICE, BOB |
| R2 | [2/3] | 🟡 | gateguard keeps a second private alias line, `_WORKING_DOC_EXTENSIONS = WORKING_DOC_EXTENSIONS`, and imports the public name. The PRD and design contract say `from _common import WORKING_DOC_EXTENSIONS as _WORKING_DOC_EXTENSIONS`, which does the same job with one statement and no extra line. Identity holds and nothing changes in behavior, but the code differs from the written contract. Ivan recorded the deviation in the ledger. | hooks/gateguard_fact_force.py:39 | 1 | ALICE, BOB |
| R3 | [3/3] | 🟡 | The fail-first replay block lists `test_allows_marker_added_to_markdown_notes` as passing against the pre-change code. That does not match what I measured. I extracted the hook at fdfd7c8 and fed it an Edit payload for `notes.md` with the noqa marker. It exited 2 and printed BLOCKED, so the test (which expects 0) fails at base. The replay flag looks like an overlay or harness artifact, not a tautological test. The other two replay "passes" are deliberate characterization tests of unchanged behavior: `test_still_blocks_marker_added_to_python_file` and `test_blocks_write_without_file_path`. They pin the PRD's matrix rows. | hooks/tests/test_block_suppression_markers.py:198 | 2 | ALICE, BOB, mech-check |
| R4 | [1/3] | 🟡 | The uppercase TXT test deletes any existing file at a shared temporary path. Use `TemporaryDirectory` and pass a fresh `NOTES.TXT` path inside it. | hooks/tests/test_block_suppression_markers.py:208 | 2 | BOB |
| R5 | [1/3] | 🟡 | The hook tests never exercise the `.rst` exemption through a tool payload. Add a marker-bearing `.rst` Edit to the document path cases. | hooks/tests/test_block_suppression_markers.py:198 | 2 | BOB |
| R6 | [1/3] | 🟡 | Gateguard exceeds the 800-line limit. The capsule already records the file split as deferred. | hooks/gateguard_fact_force.py:803 | general | BOB |
| R7 | [1/3] | ⚪ | The gate's `isinstance(target, str)` guard has no test for a non-string `file_path` such as an int or null. The no-`file_path` Write test covers only the empty-string fallthrough. A one-row test would pin the "non-string falls through to the scan" contract. | hooks/tests/test_block_suppression_markers.py:223 | 3 | ALICE |
| R8 | [1/3] | ⚪ | The README says the scan covers code files only, although the hook also scans other nonexempt targets. Describe the four extension exemptions and keep the code-fence note. | README.md:16 | 4 | BOB |
| R9 | [1/3] | ⚪ | The capsule says `hold/` is empty and PRDs 00011 through 00013 are in backlog, contradicting the updated batch list. Remove the stale sentence. | docs/dev/project-management/meta/project-capsule.md:39 | general | BOB |

The mechanical replay check reported three touched tests passing against the pre-change code (test_allows_marker_added_to_markdown_notes, test_blocks_write_without_file_path, test_still_blocks_marker_added_to_python_file, in hooks/tests/test_block_suppression_markers.py). It names the same file and the same tests as R3, so it was absorbed into that row and counted as a third finder there. The tautological-test detector reported nothing.

No prior cycle exists, so nothing was carried forward and no settled-decisions ledger was passed to consolidation.

No verification-check queue was written this cycle: Eve did not run (the resolved doubt reviewer is `codex`, and the codex doubt-roster guard did not fire), and `"bob"` is a reserved queue source — `agents/bob.md` defines no VERIFY bucket, so his VERIFY item is not queued. It also names no single runnable command (it asks for two runs against two different revisions), so it would not qualify anyway. Not queued: source reserved and command shape.

## Alice

Consensus engine: legacy (single Task subagent).

[ALICE] 🟡 assumptions.md was overwritten wholesale again. It now holds only PRD 00012 tasks 1-2, so the PRD 00008, 00010 and 00011 sections (about 250 lines of history) are gone. Tasks 3-5 of this PRD have no entry either. | File: docs/dev/project-management/meta/assumptions.md:1 | Task: general
[ALICE] ⚪ gateguard keeps a second private alias line, `_WORKING_DOC_EXTENSIONS = WORKING_DOC_EXTENSIONS`, and imports the public name. The PRD and design contract say `from _common import WORKING_DOC_EXTENSIONS as _WORKING_DOC_EXTENSIONS`. Identity holds and nothing changes in behavior, but the code differs from the written contract. | File: hooks/gateguard_fact_force.py:39 | Task: 1
[ALICE] ⚪ The gate's `isinstance(target, str)` guard has no test for a non-string `file_path` such as an int or null. | File: hooks/tests/test_block_suppression_markers.py:223 | Task: 3
[ALICE] ⚪ The fail-first replay block lists `test_allows_marker_added_to_markdown_notes` as passing against the pre-change code. That does not match what I measured: the hook extracted at fdfd7c8 exits 2 and prints BLOCKED for a `notes.md` Edit with the noqa marker, so the test fails at base. The replay flag looks like a harness artifact, not a tautological test. | File: hooks/tests/test_block_suppression_markers.py:198 | Task: 2

Checks she ran: `uv run --no-project --with pytest python -m pytest hooks/tests/ -q` → 616 passed, 527 subtests passed, no skips and no xfails. `emit("allow", ...)` ends in `sys.exit(0)` (`hooks/lib/hook_flags.py:37-56`), so the gate at `hooks/block_suppression_markers.py:67` returns before any scan. The gate sits after `ctx` is built and before the per-tool dispatch; `count_markers` and `diff_added` are unchanged. `main` is 46 lines. `gateguard_fact_force.py` was already over 800 lines before this diff, and the capsule records the split as deferred, so she does not count it against this PRD.

She left `/tmp/alice-base-0001` (her base-hook extract) behind: warden refused her `rm -r`.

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
R13: pass

## Blake

[BLAKE] ✅ No issues found | File: N/A | Task: general

Blake checked every spec item against the code and ran `python3 -m unittest hooks.tests.test_block_suppression_markers` (27 tests, all passing). He did not rerun the full suite and could not confirm the fail-first property, because there is no pre-fix build available to him.

What he verified: the shared constant at `hooks/_common.py:16` with no second definition anywhere in the repo; the gateguard import at `:39` and alias at `:343` with the call site at `:543` unchanged and `assertIs` identity asserted at `hooks/tests/test_block_suppression_markers.py:135`; the extension gate at `hooks/block_suppression_markers.py:67` running before the per-tool dispatch at `:72`, case-insensitive, with a missing or non-string path falling through to the scan; unchanged `main` / `count_markers` / `diff_added` signatures; fixtures building every marker with `marker()` so the test file holds no literal marker; all five PRD matrix rows; the README hook-table row; the CHANGELOG entry under `### Fixed` in `[Unreleased]`.

He found no scope creep, no new dependencies, flags or extra parameters, and confirmed the dry-run and disable flags still apply because the gate goes through `emit`. The one security-relevant residue he names — markers hidden inside doc code fences — is accepted by the spec.

B1: pass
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

Codex ran successfully (exit 0) on the inlined prompt; no fallback was needed.

[BOB] 🟡 The assumptions ledger drops the history for PRDs 00008, 00010, and 00011, including the record of earlier restorations. Restore the ledger from the review base and append the PRD 00012 section. | File: docs/dev/project-management/meta/assumptions.md:1 | Task: general
[BOB] 🟡 The fail-first replay shows the required Markdown Edit regression passing against the base. The Python and pathless Write rows also pass, as expected for tests that preserve existing behavior. Verify the Markdown row against the hook immediately before the gate was added. | File: hooks/tests/test_block_suppression_markers.py:198 | Task: 2
[BOB] 🟡 The uppercase TXT test deletes any existing file at a shared temporary path. Use `TemporaryDirectory` and pass a fresh `NOTES.TXT` path inside it. | File: hooks/tests/test_block_suppression_markers.py:208 | Task: 2
[BOB] 🟡 The hook tests never exercise the `.rst` exemption through a tool payload. Add a marker-bearing `.rst` Edit to the document path cases. | File: hooks/tests/test_block_suppression_markers.py:198 | Task: 2
[BOB] 🟡 Gateguard imports the tuple under its public name and then assigns the private alias. Import it directly as `_WORKING_DOC_EXTENSIONS`, as the design specifies. | File: hooks/gateguard_fact_force.py:39 | Task: 1
[BOB] ⚪ The README says the scan covers code files only, although the hook also scans other nonexempt targets. Describe the four extension exemptions and keep the code-fence note. | File: README.md:16 | Task: 4
[BOB] ⚪ The capsule says `hold/` is empty and PRDs 00011 through 00013 are in backlog, contradicting the updated batch list. Remove the stale sentence. | File: docs/dev/project-management/meta/project-capsule.md:39 | Task: general
[BOB] 🟡 Gateguard exceeds the 800-line limit. The capsule already records the file split as deferred. | File: hooks/gateguard_fact_force.py:803 | Task: general

FIX:
- Restore the prior assumption history — docs/dev/project-management/meta/assumptions.md:1 — restore the base ledger and append PRD 00012.
- Isolate the uppercase TXT fixture — hooks/tests/test_block_suppression_markers.py:208 — use `TemporaryDirectory` and remove the shared-path deletion.
- Cover `.rst` through the hook — hooks/tests/test_block_suppression_markers.py:198 — add a marker-bearing `.rst` Edit and assert exit 0.
- Import the private alias directly — hooks/gateguard_fact_force.py:39 — use `as _WORKING_DOC_EXTENSIONS` and remove the module-level assignment.
- Correct the README scope — README.md:16 — list the four suffix exemptions and keep the code-fence note.
- Remove the stale backlog and hold summary — docs/dev/project-management/meta/project-capsule.md:39 — keep the updated batch list as the status record.

VERIFY:
- Confirm the Markdown Edit regression fails first — run the current regression test against the revision immediately before Task 3 and then against the reviewed revision. Require hook exit 2 with `noqa` in stderr before the gate and exit 0 after it.

KNOWN:
- Gateguard exceeds 800 lines — the capsule already records the split as deferred, and the shared constant change does not require that refactor.

R1: fail
R2: fail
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

D1: pass
D2: pass
D3: pass
D4: pass
D5: pass

## Carl

Carl: unavailable this cycle (runtime failure, exit 1). Backend `copilot`, model `gemini-3.8-flash`, stderr: "You have exceeded your monthly quota". No output file was published and no retry was issued against unchanged quota state. Not latched for the batch (exit 1 is a one-off runtime failure, not the exit-4 permanent-unavailability contract).

Verdict: 9 findings
Tests: 616 passed, 0 failed, 0 skipped (suite run this cycle, `dev/bin/release-checks` exit 0, unittest summary "Ran 616 tests ... OK"; `autopilot verify` exited 3 because its counts parser does not read unittest's summary form, so the numbers are read from the gate log docs/dev/tmp/gate-1f55828.log)
