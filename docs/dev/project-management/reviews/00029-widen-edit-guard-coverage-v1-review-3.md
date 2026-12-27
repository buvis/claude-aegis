---
prd: docs/dev/project-management/prds/done/00029-widen-edit-guard-coverage-v1.md
review: 3
date: 2026-12-27
head_sha: ca58ec7ce3829a32034ee2d1ac50579779d55cdd
codex_thread_id: 01a2b4b8-65d3-7b10-91e0-4e7df01661d9
reviewers: alice,blake,bob
agents:
  alice: available
  blake: available
  bob: available
  carl: unavailable
dispatch_rows:
  bob: 4fa90b68
  carl: e9628951
---

# Review: 00029-widen-edit-guard-coverage-v1

Diff range: `bff46ed..ca58ec7` (code commit for this PRD: `d59a122`)

codex_rung_guard: not fired

pack: ok

## Review Summary

No critical or high finding, from any reviewer. PRD 00029 moves to `prds/done/`. The high finding of review 2 (commas inside quoted mypy values) is closed. One changelog sentence is corrected in `826851b`; the marker check itself is unchanged.

- Carl: unavailable. `gemini-3.8-flash` is not available on copilot: exit 1. No retry, because the retry for PRD 00028 in the same session gave the same error.
- Alice and Blake ran as generic workers with their rendered prompts, because their own agent types have no Write tool, and test scripts had to be files.
- All reviewers got one severity scale. High: an ordinary edit gets a wrong verdict, a false denial that the release does not have or a pass that the PRD forbids. Medium: only a contrived edit gets a wrong verdict, or a document or a test is wrong.
- The consolidation script merged rows that name the same file but not the same defect. The table below separates them by hand, so its numbers are not those of the script.

### Answers to the questions

- **Does the fix deny an ordinary edit that the release v0.5.0 allows? No.** On 12,726 recorded edits with a marker the fix changes no verdict against the base. HEAD denies 9 that the release allows, and the base denies the same 9. All 9 are code of this check or probe scripts of reviews. (Alice compared Write calls with the file on disk and counts 5.) Alice changed the code behind each of 30 unread Rust lists of the local cargo registry, and all 30 pass now.
- **Does the fix let an ordinary edit pass that widens a suppression? No.** Three shapes that the base denied pass: a list that gains a code behind a comment with `)`, a `type: ignore[` list that goes on in the next line (not a valid marker), and a new mypy comment with `disable-error-code` behind `ignore-errors=False`. The triage gives up the first and the third. No recorded edit has one of them.

### Measured by the main session

- **Recorded edits:** 12,726 on the release, the base and HEAD. No check crashed.
- **Fail-first replay:** the stage skipped it (no pytest), so it ran with unittest. The marker tests of HEAD fail on the base code in the rows of the three new rules.
- **Rows R1 to R4, R6 and the change of the comment style:** run on the three versions. HEAD and the base give the same verdicts.
- **Python 3.10:** the 107 marker tests pass.

## Consolidated Findings

| Ref | Consensus | Severity | Issue | File | Task | Found By |
|-----|-----------|----------|-------|------|------|----------|
| R1 | [2/3] | 🟡 | Some valid lists are not read, so an edit that does not widen them is denied: a Rust `reason` with a backslash, Kotlin `names = ["A", "B"]`, Kotlin and Java lists with a `//` comment, Rust lists with a `/* */` comment. The release allows them, the base denied them too | hooks/block_suppression_markers.py:117 | T1 | ALICE, BLAKE |
| R2 | [1/3] | 🟡 | "Only the first option of a mypy comment decides" holds for finding the marker, not for reading its codes: `disable-error-code=misc` to `disable-error-code=misc, warn-unreachable` is denied | hooks/block_suppression_markers.py:187 | T2 | ALICE |
| R3 | [1/3] | 🟡 | A reason word such as `py39` directly behind a `noqa` code is read as a second code | hooks/block_suppression_markers.py:169 | 1.4 | BLAKE |
| R4 | [1/3] | 🟡 | A word with `_` in the reason of a `nosec` counts as a code, so a new reason can be denied | hooks/block_suppression_markers.py:176 | 1.4 | BLAKE |
| R5 | [1/3] | 🟡 | All bandit names behind a `nosec` are one code, and they are dropped beside an id. Narrowing two names to one is denied, and adding a name behind an id passes | hooks/block_suppression_markers.py:177 | 1.4 | BLAKE |
| R6 | [1/3] | 🟡 | Codes are compared with letter case: `noqa: e501` to `noqa: E501` is denied | hooks/block_suppression_markers.py:171 | 1.4 | BLAKE |
| R7 | [1/3] | 🟡 | The README lists the blocked characters without the new ones | README.md:26 | 2.1 | BLAKE |
| R8 | [1/3] | 🟡 | An over-long Rust list with a `// f()` comment is its text up to that `)`, not the whole window | hooks/block_suppression_markers.py:158 | T1 | BOB |
| R9 | [1/3] | 🟡 | The test for over-long lists accepts any part of the input with 2000 characters | hooks/tests/test_block_suppression_markers_codes_find.py:281 | T1 | BOB |
| R10 | [1/3] | 🟡 | No test changes a mypy comment with quoted commas to `ignore-errors=True` | hooks/tests/test_block_suppression_markers_codes.py:165 | T2 | BOB |
| R11 | [1/3] | 🟡 | `_read_brackets` computes the text of an unread list also for a list that it can read | hooks/block_suppression_markers.py:130 | T1 | BOB |
| R12 | [1/3] | 🟡 | KNOWN: a change of the order of `ignore-errors=False, disable-error-code=misc` is denied | hooks/block_suppression_markers.py:32 | T2 | BOB |
| R13 | [1/3] | 🟡 | KNOWN: a code added behind a Java comment that holds `getItems()` passes | hooks/block_suppression_markers.py:130 | T1 | BOB |
| R14 | [1/3] | ⚪ | The README says "~40" config files; the hook holds 80 names | README.md:17 | 2.1 | BLAKE |
| R15 | [1/3] | ⚪ | Markers have no word end: `// eslint-disabled rules are listed here` is denied | hooks/block_suppression_markers.py:45 | 1.3 | BLAKE |
| R16 | [1/3] | ⚪ | Kotlin annotations with a use-site target (`@get:Suppress("X")`) pass | hooks/block_suppression_markers.py:61 | 1.3 | BLAKE |
| R17 | [1/3] | ⚪ | `allow` to `expect` and `@ts-ignore` to `@ts-expect-error` are denied, although the new form is stricter | hooks/block_suppression_markers.py:255 | general | BLAKE |

### Dispositions

- R2: the changelog sentence now says that the first option decides whether the comment is a marker (`826851b`). The code stays: the mypy pattern failed in reviews 1 and 2, so no case is added, and no local mypy comment has this form.
- R7 and R14: PRD 00030 holds both (README table and README Unicode paragraph). It is step 16 of the plan.
- Dropped, a price that the design names: R1, R4, R5, R12, R13. R1 is rare: one Rust list with a continued reason among about 32,600 local markers.
- Dropped, 0 recorded edits: R3, R6, R8, R15, R16, R17.
- Dropped, no wrong verdict: R9, R10, R11. Two present tests cover R10 together: the quoted commas pass, and `ignore-errors=False` to `True` is denied.

### Not in the table

Auto-dismissed with the ledger, all from Blake. For two of them the script matched a reason that does not fit, so the real reason is given here:

- A change from `/* eslint-disable-next-line a */` to `// eslint-disable-next-line a` is denied: the release denies it too.
- A new mypy comment with `disable-error-code` behind `ignore-errors=False` passes: the triage accepted it with `d59a122`.
- A marker with a wider range and the same codes passes, and a group code narrowed to one rule is denied: the design names both limits.

## Alice

Raised R1 and R2.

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

Raised R1, R3 to R7, R14 to R17 and the four dismissed rows. B1 fails on R3 to R6, B6 on the mypy exemption.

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

Raised R8 to R13.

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
D1: pass
D2: pass
D3: pass
D4: pass
D5: pass

Verdict: 17 findings

The staged gate run failed in 8 tests or subtests, all by wall time at a machine load of 60. The run that counts is `dev/bin/release-checks` at `3f6b4fa`, at a load of 3.5: `Ran 1433 tests`, `OK`, exit 0, with the time tests. The gate parser cannot read the unittest summary, so the count comes from that output.

Tests: 1433 passed (suite run this cycle)
