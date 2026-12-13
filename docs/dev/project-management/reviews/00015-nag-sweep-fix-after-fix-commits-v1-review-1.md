---
prd: docs/dev/project-management/prds/wip/00015-nag-sweep-fix-after-fix-commits-v1.md
review: 1
date: 2026-12-13
head_sha: 3d57f9bfd62224d70eba8ce780d831afbd1738e5
codex_thread_id: 01a2717f-9f25-7a42-b0e2-4ece0ca681ba
reviewers: alice,blake,bob,carl
agents:
  alice: available
  blake: available
  bob: available
  carl: available
dispatch_rows:
  bob: 1079001b
  carl: 6e8dee06
---

# Review: 00015-nag-sweep-fix-after-fix-commits-v1

Diff range: `770945f9830578ba71e7433d4e95c113a3d19d46..3d57f9bfd62224d70eba8ce780d831afbd1738e5`

codex_rung_guard: not fired

## Review Summary

Reviewed: 2 completed tasks
PRDs checked: 00015-nag-sweep-fix-after-fix-commits-v1

### Agent Status

- Alice (consensus, Claude subagent): available, ran
- Blake (blind, PRD-only): available, ran
- Bob (doubt, codex): available, ran
- Carl (UI/design, gemini via copilot): available, ran

Notes:
- `--replay-cmd` was omitted this cycle: the suite is `unittest discover` run
  with the test directory as cwd, so a repo-root pytest replay would error on
  imports rather than report a fail-first result. The replay block is therefore
  absent, not empty.
- Tautological-shape check ran over 25 test functions in 1 file and emitted no
  `[MECH]` line.
- Context pack: ok.

## Consolidated Findings

| Ref | Consensus | Severity | Issue | File | Task | Found By |
|-----|-----------|----------|-------|------|------|----------|
| R1 | [4/4] | 🟠 | `main()` has no catch-all, so the handler exits 1 on some payloads. The PRD and design require exit 0 with no output on every path, including the handler's own errors. I ran the hook with three payloads: `{"tool_input":null}`, a string `tool_response`, and a non-string `command`. All three gave exit 1 and a traceback (`AttributeError` on `None.get`, `AttributeError` on `str.get`, and `TypeError` from `re.search(int)`). A try/except around the body that exits 0 would fix it. | hooks/nag_sweep_fix.py:47 | 1 | ALICE, BLAKE, BOB, CARL |
| R2 | [3/4] | 🟠 | No test covers the PRD's "handler itself raises, so exit 0 with no output" error case. The design's test outline requires a non-dict `tool_input`, a non-string `command` or `tool_response`, and similar. `TestMainNeverCrashesOnBadInput` only covers malformed JSON and empty stdin, which `read_input()` already absorbs. A test with such a payload would fail against the current code, so it would pin the missing catch-all. | hooks/tests/test_nag_sweep_fix.py:211 | 1 | ALICE, BLAKE, CARL |
| R3 | [2/4] | 🟡 | The last-summary-line rule is untested against multi-line editor or `-F` bodies. The type is read from the subject in stdout, as the spec requires. Existing tests simulate this only through the `-m` payload shape. No test uses a `-F` or editor command line with a matching stdout. | hooks/tests/test_nag_sweep_fix.py:43 | Phase 0 | BLAKE, BOB |
| R4 | [3/4] | 🟡 | `COMMIT_LINE_RE` departs from the design contract's `COMMIT_SUMMARY_RE` (`^\[[^\]\n]*? sha\] (.+)$`) and is looser in three ways the reviewers name separately. ALICE: the implemented `.+?` tolerates a `]` inside a branch name, so the design's documented accepted gap does not apply, and `\s*(.*)` also accepts an empty subject; either align with the contract or note the deliberate change, and add a test for whichever is intended. BOB: the summary matcher accepts `[master abc1234]fix: x` as a completed fix, while the specified Git summary requires a space after the closing bracket. CARL: COMMIT_LINE_RE uses .+? instead of [^\]\n]*?, allowing cross-bracket matching on multi-bracket lines. | hooks/nag_sweep_fix.py:20 | 1 | ALICE, BOB, CARL |
| R5 | [1/4] | 🟡 | Simplification: the loop that keeps the last match can be `matches = [m for m in map(COMMIT_LINE_RE.match, (output or "").splitlines()) if m]` followed by `matches[-1]`. It would drop the mutable `match = None` sentinel. Behaviour is unchanged. | hooks/nag_sweep_fix.py:34 | 1 | ALICE |
| R7 | [1/4] | 🟡 | The output test checks the SHA and command name separately. It would accept `/sweep-fix` with no SHA argument and would miss a newline inside `additionalContext`. | hooks/tests/test_nag_sweep_fix.py:150 | 1 | BOB |
| R8 | [1/4] | 🟡 | The plain `cat` and plain `echo` helper tests exercise the same rejection path with identical output. Keep the echo case, which ties the command to the fixture output. | hooks/tests/test_nag_sweep_fix.py:118 | 1 | BOB |
| R9 | [1/4] | 🟡 | Top-level sys.path.insert in hook module mutates global sys.path contrary to test docstring and repo hook conventions | hooks/nag_sweep_fix.py:15 | 1 | CARL |
| R11 | [1/4] | ⚪ | The design left open whether to extend `hooks/tests/test_hooks_json.py` to assert that the entry sits at `hooks.PostToolUse` with matcher `Bash`. The current suite only checks registration and timeouts generically. A nesting-level assertion for `PostToolUse` was not added. | hooks/tests/test_hooks_json.py | 2 | ALICE |
| R12 | [1/4] | ⚪ | Housekeeping files are bundled into this diff: autopilot metrics, the deferred JSON, the split-note, and the 00013 PRD move to hold. I treat them as loop-state artifacts, not scope creep. | N/A | general | ALICE |
| R13 | [1/4] | ⚪ | The GIT_COMMIT_RE detector is loose. It matches `git log --grep commit` and `git -C x commit-tree`, and `\bcommit\b` also matches `commit-graph`. The summary-line requirement in stdout limits false positives. The risk is low, since git output would also need to match `[branch sha] fix: ...`. | hooks/nag_sweep_fix.py:19 | Phase 0 | BLAKE |

## Alice

[ALICE] 🟠 `main()` has no catch-all, so the handler exits 1 on some payloads. The PRD and design require exit 0 with no output on every path, including the handler's own errors. I ran the hook with three payloads: `{"tool_input":null}`, a string `tool_response`, and a non-string `command`. All three gave exit 1 and a traceback (`AttributeError` on `None.get`, `AttributeError` on `str.get`, and `TypeError` from `re.search(int)`). A try/except around the body that exits 0 would fix it. | File: hooks/nag_sweep_fix.py:47 | Task: 1
[ALICE] 🟠 No test covers the PRD's "handler itself raises, so exit 0 with no output" error case. `TestMainNeverCrashesOnBadInput` only covers malformed JSON and empty stdin, which `read_input()` already absorbs. | File: hooks/tests/test_nag_sweep_fix.py:211 | Task: 1
[ALICE] 🟡 `COMMIT_LINE_RE` and the line-by-line loop depart from the design contract's `COMMIT_SUMMARY_RE`. | File: hooks/nag_sweep_fix.py:20 | Task: 1
[ALICE] 🟡 Simplification: the last-match loop can be a comprehension plus `matches[-1]`, dropping the `match = None` sentinel. | File: hooks/nag_sweep_fix.py:34 | Task: 1
[ALICE] 🟡 `main()` has no docstring; the design contract specifies one stating "always exits 0". | File: hooks/nag_sweep_fix.py:47 | Task: 1
[ALICE] ⚪ No nesting-level assertion for `PostToolUse` was added to `test_hooks_json.py`. | File: hooks/tests/test_hooks_json.py | Task: 2
[ALICE] ⚪ Housekeeping loop-state files are bundled into this diff; not scope creep. | File: N/A | Task: general

All 387 tests under `hooks/tests` pass (181 subtests) per Alice's own run. The CHANGELOG has one `**aegis**:` line under Added. `hooks/hooks.json` places `PostToolUse` inside the top-level `hooks` object, matcher `Bash`, timeout 5. Function sizes 21 and 18 lines.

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

## Blake

[BLAKE] 🟠 main() has no try/except, so the spec's "exits 0 on every path, including its own errors (then with no output)" is not guaranteed. `data.get("tool_input", {}).get("command")` and `data.get("tool_response", {}).get("stdout")` raise AttributeError when either field is a non-dict. A key present with value null defeats the `{}` default. | File: hooks/nag_sweep_fix.py:47 | Task: Phase 0 (main)
[BLAKE] 🟡 The spec's "Error case: the handler itself raises → exit 0 with no output" has no test. | File: hooks/tests/test_nag_sweep_fix.py:211 | Task: Phase 0 (tests)
[BLAKE] ⚪ The GIT_COMMIT_RE detector is loose (`git log --grep commit`, `commit-tree`, `commit-graph`); risk low because stdout must also match the summary shape. | File: hooks/nag_sweep_fix.py:19 | Task: Phase 0
[BLAKE] ⚪ The last-summary-line rule is untested against multi-line editor or `-F` bodies. | File: hooks/tests/test_nag_sweep_fix.py:43 | Task: Phase 0

Verified as satisfied: the four `fix` subject forms return a sha and every other type returns None; the type is read from the stdout subject, not the command line; the envelope matches the spec shape; nothing reaches stderr on the tested paths; `hooks/hooks.json` carries exactly one `PostToolUse`/`Bash` registration with timeout 5; CHANGELOG has one `**aegis**:` line; no extra dependencies and no scope creep. Blake did not run the suite.

B1: fail
B2: pass
B3: pass
B4: pass
B5: fail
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

[BOB] 🟠 Valid JSON with `tool_response: null` raises `AttributeError` and exits nonzero. A numeric `stdout` also raises when the command matches. Both violate the silent exit-0 contract. | File: hooks/nag_sweep_fix.py:47 | Task: 1
[BOB] 🟡 The summary matcher accepts `[master abc1234]fix: x` as a completed fix. The specified Git summary requires a space after the closing bracket. | File: hooks/nag_sweep_fix.py:20 | Task: 1
[BOB] 🟡 Positive fixtures put the fix subject in both the command and stdout. They would miss a regression that also requires the subject in the command, breaking `-F` and editor commits. | File: hooks/tests/test_nag_sweep_fix.py:44 | Task: 1
[BOB] 🟡 The output test checks the SHA and command name separately. It would accept `/sweep-fix` with no SHA argument and would miss a newline inside `additionalContext`. | File: hooks/tests/test_nag_sweep_fix.py:150 | Task: 1
[BOB] 🟡 The plain `cat` and plain `echo` helper tests exercise the same rejection path with identical output. | File: hooks/tests/test_nag_sweep_fix.py:118 | Task: 1

FIX:
- Malformed payloads can exit nonzero | hooks/nag_sweep_fix.py:47 | Validate the payload types and restore the specified exception boundary. Add subprocess tests for a null response and numeric stdout.
- Malformed summary lines can trigger a nag | hooks/nag_sweep_fix.py:20 | Require the space after `]` and add a negative test for a missing separator.
- Message-source coverage is incomplete | hooks/tests/test_nag_sweep_fix.py:44 | Test `git commit -F message.txt` and bare `git commit` with fix subjects supplied only by stdout.
- The reminder test leaves the command argument and line count unchecked | hooks/tests/test_nag_sweep_fix.py:150 | Assert `/sweep-fix abc1234` and that the decoded context contains one line.
- The plain-command rejection test is redundant | hooks/tests/test_nag_sweep_fix.py:118 | Remove the `cat` helper case.

VERIFY:
- (none)

KNOWN:
- (none)

R1: fail
R2: pass
R3: pass
R4: pass
R6: pass
R7: fail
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

## Carl

Backend: copilot (`gemini-run.sh`, exit 0).

[CARL] 🟡 main() lacks exception handling catch-all and crashes on null tool_input or tool_response instead of exiting 0 | File: hooks/nag_sweep_fix.py:49 | Task: 1
[CARL] 🟡 Top-level sys.path.insert in hook module mutates global sys.path contrary to test docstring and repo hook conventions | File: hooks/nag_sweep_fix.py:15 | Task: 1
[CARL] 🟡 COMMIT_LINE_RE uses .+? instead of [^\]\n]*?, allowing cross-bracket matching on multi-bracket lines | File: hooks/nag_sweep_fix.py:20 | Task: 1
[CARL] 🟡 TestMainNeverCrashesOnBadInput omits tests for null or non-dict payload fields that cause hook crashes | File: hooks/tests/test_nag_sweep_fix.py:211 | Task: 1

R1: fail
R2: pass
R3: pass
R4: pass
R6: pass
R7: fail
R8: pass
R9: fail
R10: pass
R11: pass
R12: pass
R13: pass

Table note: the script left BOB's and CARL's `COMMIT_LINE_RE` rows separate from
ALICE's because the wordings diverge, though all three cite
`hooks/nag_sweep_fix.py:20` and name the same looseness. The decision gate
merged them model-side into R4 at three-of-four consensus; the source wordings are kept
verbatim inside that row and in each reviewer's own section below. Refs R6 and
R10 are therefore retired from this table.

Verdict: 11 findings
Tests: 383 passed, 0 failed, 0 skipped (suite run this cycle, `dev/bin/release-checks` exit 0, unittest summary "Ran 383 tests ... OK"; the counts parser does not read unittest's summary form, so the numbers are read from the gate log docs/dev/tmp/gate-20261213-c1-00015.log)
