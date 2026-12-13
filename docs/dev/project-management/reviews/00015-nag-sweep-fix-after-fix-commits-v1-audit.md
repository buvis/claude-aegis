# Decision Audit Log: 00015-nag-sweep-fix-after-fix-commits-v1

PRD: `00015-nag-sweep-fix-after-fix-commits-v1.md`
Started: 2026-12-13T22:55:05Z
Completed: 2026-12-13T22:55:05Z
Autonomous: 12  |  Deferred: 0  |  Doubts: 0

### [autonomous] 2026-12-13T22:55:05Z

**Decision**: Design choice for PRD 00015 nag_sweep_fix hook

**Choice**: Chose a new PostToolUse/Bash hook reading gits commit summary line from tool_response.stdout, gated on a git-commit command check, reading the last bracket-shaped summary match for fix: type detection.

**Rationale**: 3 review dispatches (claude, codex, codex) found 3 real blockers (missing command gate, hooks.json nesting ambiguity, first-match-vs-last-match ordering), all fixed in the design doc; remaining non-blockers/questions (amend re-nag, --quiet detection gap, exotic ] branch names, no is_disabled kill switch) accepted as documented low-impact gaps on an advisory-only hook that never blocks.

### [autonomous] 2026-12-13T22:55:05Z

**Decision**: `main()` has no catch-all, so the handler exits 1 on some payloads. The PRD and design require exit 0 with no output on every path, including the handler's own errors. I ran the hook with three payloads: `{"tool_input":null}`, a string `tool_response`, and a non-string `command`. All three gave exit 1 and a traceback (`AttributeError` on `None.get`, `AttributeError` on `str.get`, and `TypeError` from `re.search(int)`). A try/except around the body that exits 0 would fix it.

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-13T22:55:05Z

**Decision**: No test covers the PRD's "handler itself raises, so exit 0 with no output" error case. The design's test outline requires a non-dict `tool_input`, a non-string `command` or `tool_response`, and similar. `TestMainNeverCrashesOnBadInput` only covers malformed JSON and empty stdin, which `read_input()` already absorbs. A test with such a payload would fail against the current code, so it would pin the missing catch-all.

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-13T22:55:05Z

**Decision**: The last-summary-line rule is untested against multi-line editor or `-F` bodies. The type is read from the subject in stdout, as the spec requires. Existing tests simulate this only through the `-m` payload shape. No test uses a `-F` or editor command line with a matching stdout.

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-13T22:55:05Z

**Decision**: `COMMIT_LINE_RE` departs from the design contract's `COMMIT_SUMMARY_RE` (`^\[[^\]\n]*? sha\] (.+)$`) and is looser in three ways the reviewers name separately. ALICE: the implemented `.+?` tolerates a `]` inside a branch name, so the design's documented accepted gap does not apply, and `\s*(.*)` also accepts an empty subject; either align with the contract or note the deliberate change, and add a test for whichever is intended. BOB: the summary matcher accepts `[master abc1234]fix: x` as a completed fix, while the specified Git summary requires a space after the closing bracket. CARL: COMMIT_LINE_RE uses .+? instead of [^\]\n]*?, allowing cross-bracket matching on multi-bracket lines.

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-13T22:55:05Z

**Decision**: R4/R6/R10: three reviewers raised the same COMMIT_LINE_RE looseness at hooks/nag_sweep_fix.py:20 in three wordings the consolidator did not merge

**Choice**: merged model-side into one R4 row at three-of-four consensus and classified it as a fix (cycle 1)

**Rationale**: the single-voice discard rule exists to drop lone opinions; three of four reviewers naming the same line is consensus, and review-close enforces the rule from the Consensus cell, so the cell had to state the real consensus

### [autonomous] 2026-12-13T22:55:05Z

**Decision**: R1 (4/4 high) missing catch-all in main(); R2 (3/4 high) no test for the handler-raises path; R3 (2/4 medium) no -F/editor coverage; R4 (3/4 medium) summary-line regex looser than the design contract

**Choice**: auto-fixed: queued as rework tasks 3 and 4 at sonnet (cycle 1)

**Rationale**: each fix is additive (a try/except boundary, tighter regex, extra tests) and changes no signature or schema, so the auto-fix row applies; no CRITICAL row, so no rework design was run

### [autonomous] 2026-12-13T22:55:05Z

**Decision**: R5, R7, R8, R9, R11, R12, R13: seven single-voice medium/low rows

**Choice**: discarded as single-voice and ledgered (cycle 1)

**Rationale**: the Classification single-voice rule; each is recorded in the PRD ledger with its reason so a re-raise is auto-dismissed next cycle

### [autonomous] 2026-12-13T22:55:05Z

**Decision**: test_malformed_payload_shapes_exit_zero_with_no_output puts two bad shapes in one payload. `tool_input` is a string, so `.get` raises on line 50 of hooks/nag_sweep_fix.py before `tool_response.stdout: 12345` is read. The non-string-stdout path (`(output or "").splitlines()` on an int) and the `null` field cases are never exercised. Split it into one payload per shape. Give the numeric-stdout case a matching `git commit` command so it reaches the splitlines call.

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-13T22:55:05Z

**Decision**: The new class TestIsFixCommitUsesLastSummaryLineAcrossBodyShapes pins existing behaviour, so both tests would also pass on the pre-change code. That is acceptable, since they close the R3 coverage gap. The method name `..._with_multiline_body` is misleading for the `-F` case, whose stdout has only a diffstat line after the summary.

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-13T22:55:05Z

**Decision**: R1/R2 (cycle 2): malformed-payload test covers only one shape; tail-sweep method name misleading for the -F case

**Choice**: auto-fix via tail sweep task 5

**Rationale**: two-reviewer consensus, additive test-only fixes, no CRITICAL/HIGH remained so the cycle converged

### [autonomous] 2026-12-13T22:55:05Z

**Decision**: R3, R4, R5 (cycle 2): untested tightened COMMIT_LINE_RE; exact /sweep-fix {sha} string unasserted; no end-to-end -F/editor test through main()

**Choice**: discarded, ledgered

**Rationale**: single-voice (1/4) medium or low findings; recorded in the settled-decisions ledger so a re-raise is auto-dismissed
