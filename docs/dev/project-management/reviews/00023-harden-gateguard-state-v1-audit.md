# Decision Audit Log: 00023-harden-gateguard-state-v1

PRD: `00023-harden-gateguard-state-v1.md`
Started: 2026-12-25T10:08:34Z
Completed: 2026-12-25T10:08:34Z
Autonomous: 6  |  Deferred: 1  |  Doubts: 0

### [autonomous] 2026-12-25T10:08:34Z

**Decision**: design choice for PRD 00023; the dispatch 3 blocker fix was not re-reviewed

**Choice**: PRD design (one flock file) plus no unlink in load_state, re-validation under the lock in the pruner, strict JSON constants, RecursionError as damaged state

**Rationale**: closes races and damaged-state cases found by review; non-blockers are in the design Review log

### [autonomous] 2026-12-25T10:08:34Z

**Decision**: Test fails on Python 3.10, which CI runs (.github/workflows/test.yml:20). It patches `os.unlink`/`os.remove`, but 3.10 `Path.unlink` calls `_NormalAccessor.unlink`, bound to `os.unlink` at import, so the mock never fires. Both files are deleted and `assertEqual(..., 1)` gets 0. Inject the failure by patching `Path.unlink`.

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-25T10:08:34Z

**Decision**: Same Python 3.10 cause: `lock_at_each("unlink", "remove")` patches `os`, which 3.10 `Path.unlink` bypasses, so `deletes` stays empty and `assertEqual(deletes, [(name, True)])` fails on the 3.10 CI jobs. Watch `Path.unlink` instead

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-25T10:08:34Z

**Decision**: The pruner rejects nonfinite timestamps, but `load_state` accepts them. `NaN` prevents expiry and heartbeat updates indefinitely. A 401-digit integer also raises `OverflowError` during subtraction. Validate timestamps before arithmetic and test both cases.

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-25T10:08:34Z

**Decision**: The oversized-file test exercises the initial size check only. Add a test that reports a small initial size and returns more than the limit when read. Assert the bounded read and preservation of the file.

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-25T10:08:34Z

**Decision**: Six medium/low findings of review cycle 2, none raised by two reviewers

**Choice**: discarded, no tail sweep

**Rationale**: single-voice, or refuted by a run in this session; reasons per finding are in the review ledger

### [deferred] 2026-12-25T10:08:34Z

**Decision**: File is over the 800-line limit: 915 lines, 833 before this diff, so the breach is older but this change adds 82 lines. The state I/O, lock and pruner section is a natural module to split out later (the design chose no new module). `hooks/tests/test_dispatch.py` is also over the limit from before (1149 lines)

**Choice**: deferred

**Rationale**: deferred by review-close
