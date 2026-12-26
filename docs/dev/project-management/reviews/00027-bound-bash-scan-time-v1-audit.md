# Decision Audit Log: 00027-bound-bash-scan-time-v1

PRD: `00027-bound-bash-scan-time-v1.md`
Started: 2026-12-26T21:05:40Z
Completed: 2026-12-26T21:05:40Z
Autonomous: 9  |  Deferred: 1  |  Doubts: 0

### [autonomous] 2026-12-26T21:05:40Z

**Decision**: How to bound the scan time and read redirect targets

**Choice**: Read commit checks and redirect guard from the scanner, text check for coarse and truncated readings, one-pass _runs_input

**Rationale**: Design review passed after 3 dispatches; open non-blockers: nested echo still denied, quadratic git checkout pair scan outside the PRD shapes

### [autonomous] 2026-12-26T21:05:40Z

**Decision**: The redirect guard now denies harmless reads in unreadable commands. Any coarse or truncated text with a tree path and any ">" is blocked (2>/dev/null, 2>&1, >&2, "->"). Verified old=allow, new=deny for `a=(1 2); ls docs/dev/tmp/ 2>/dev/null` and `f() { ls docs/dev/tmp/ 2>&1; }; f`. The PRD lists only new allows. The design accepted read-only over-denial, but the fix is small: in step 2 require a write operator before the path, as the old regex did. This must still match `> $(pwd)/docs/dev/tmp/y`

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-26T21:05:40Z

**Decision**: Redirect guard denies harmless reads in unreadable commands (R1)

**Choice**: Cycle 1: rework task 5, sonnet

**Rationale**: Confirmed by execution (old allow, new deny); bounded fix in one function

### [autonomous] 2026-12-26T21:05:40Z

**Decision**: Commit check no longer sees a real commit in an unreadable command such as a=(x); git -C DIR commit with a substitution (R2)

**Choice**: Cycle 1: discarded to the ledger

**Rationale**: Single voice; confirmed by execution, but the PRD fixes the rule that git_calls must show a commit

### [autonomous] 2026-12-26T21:05:40Z

**Decision**: 23 other medium and low findings (R3 to R25)

**Choice**: Cycle 1: discarded to the ledger

**Rationale**: Single voice, resolved by the unittest replay, or accepted in the design; each reason is in the review ledger

### [autonomous] 2026-12-26T21:05:40Z

**Decision**: Residual of prior R1: in an unreadable command, a harmless redirect just before a closing quote is still denied, because the lookahead takes the quote as part of the target. `a=(1); bash -c "ls docs/dev/tmp/ 2>/dev/null"` and `f() { bash -c "ls docs/dev/tmp/ 2>&1"; }; f` are denied (run at HEAD). If fixed, allow one quote only when a word boundary (the present lookahead) follows it, so `/dev/null"$p"` stays denied

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-26T21:05:40Z

**Decision**: Arrow exception hides a write to a file named notes: in an unreadable command (R2)

**Choice**: Cycle 2: discarded to the ledger

**Rationale**: Refuted by execution: the target holds no guarded path, the PRD rule allows it, and the parsed twin is allowed at the base, cycle 1 and HEAD

### [autonomous] 2026-12-26T21:05:40Z

**Decision**: Harmless redirect before a closing quote is still denied in an unreadable command (R1)

**Choice**: Cycle 2: tail sweep, task 6, sonnet

**Rationale**: Three voices; confirmed by execution; small change in one pattern

### [autonomous] 2026-12-26T21:05:40Z

**Decision**: 7 other single-voice medium and low findings (R3 to R9)

**Choice**: Cycle 2: discarded to the ledger

**Rationale**: Single voice, resolved by the unittest replay, or the same defect as R1; each reason is in the review ledger

### [deferred] 2026-12-26T21:05:40Z

**Decision**: Here-documents that a shell runs through a group, a subshell, su or $BASH are no longer read, so a guarded redirect or a bad commit message in the body passes (denied at the PRD base for the redirect guard)

**Choice**: Deferred to batch end

**Rationale**: Settled in cycle 1 as an accepted loss of the design, but the design names only source /dev/stdin and a pipe into a group; the other shapes rest on its general reason (tool convention, not a security boundary)
