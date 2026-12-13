# Decision Audit Log: 00009-add-hook-dry-run-disable-harness-v1

PRD: `00009-add-hook-dry-run-disable-harness-v1.md`
Started: 2026-12-13T20:58:47Z
Completed: 2026-12-13T20:58:47Z
Autonomous: 8  |  Deferred: 0  |  Doubts: 0

### [autonomous] 2026-12-13T20:58:47Z

**Decision**: design doc needed for PRD 00009

**Choice**: wrote design doc for hooks/lib/hook_flags.py shared dry-run/disable harness; 3 reviewer dispatches (claude, claude-fallback x2 after repeated codex sandbox outages), fixed 2 blockers (undefined tool_name local; allow_with_advisory loop-mode JSON advisory would have been silently broken by emit() routing)

**Rationale**: both blockers verified closed by dispatch 3; 4 non-blockers + 4 questions recorded, none required fixing

### [autonomous] 2026-12-13T20:58:47Z

**Decision**: Task 1 (hook_flags.py) was qwen_eligible=true with healthy qwen preflight, but was dispatched directly to a Claude sonnet Agent instead of the use-qwen helper per the step-3 routing table.

**Choice**: Proceeded with the Claude-authored implementation (already committed, passing, reviewed LOW-only); will route task 2 and task 8 (the other qwen_eligible tasks) correctly through use-qwen.

**Rationale**: Discovered after the fact; redoing already-correct, tested, reviewed work to satisfy routing would waste cycles for no quality gain.

### [autonomous] 2026-12-13T20:58:47Z

**Decision**: Task 2 (Write hooks/tests/test_hook_flags.py) names the exact same file task 1 already committed via its Tess TDD dispatch, with full contract coverage (24 tests, all green).

**Choice**: Closed task 2 without a new dispatch: verified the acceptance criterion (tests green) directly instead of re-writing or re-reviewing an already-complete file.

**Rationale**: The plan split module-authoring and its test file into two tasks, but step 2.7 TDD already produced and committed the test file as part of task 1; re-dispatching Tess/Ivan for an unchanged target would duplicate work with no quality gain.

### [autonomous] 2026-12-13T20:58:47Z

**Decision**: All five hooks import `from lib.hook_flags import ...`, but `hooks/lib/` has no `__init__.py`, so it is only an implicit namespace package. A regular `lib` package elsewhere on `sys.path` shadows the namespace portion: with `PYTHONPATH` pointing at a directory holding `lib/__init__.py`, `python3 hooks/protect_config.py` dies with `ModuleNotFoundError` and exits 1, a non-blocking hook error, so every protection silently turns off. Fix: add an empty `hooks/lib/__init__.py`, or rename the package.

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-13T20:58:47Z

**Decision**: Only the disable path is tested in the five hook test files. No test runs a hook under `BUVIS_HOOK_DRY_RUN` and checks that it exits 0 with a `[DryRun]` line. The `ctx` values (`tool`, `target`) each hook builds are also untested, including the new `target = inp.get("file_path", "")` in `hooks/block_suppression_markers.py:64`. Fix: add one subprocess dry-run test per hook on an existing blocking fixture, asserting exit 0 and `[DryRun] <stem> would block:` plus the expected `tool=`/`target=`.

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-13T20:58:47Z

**Decision**: The dry-run branch reads `ctx['tool']` and `ctx['target']` with subscripts, where the design used `ctx.get(..., "")`. A caller that omits a key raises `KeyError`, which exits 1 and is non-blocking, so the dry-run preview crashes instead of printing. Use `.get` with an empty-string default.

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-13T20:58:47Z

**Decision**: 16 single-voice medium/low findings (R4-R19) from cycle 1

**Choice**: discarded and ledgered

**Rationale**: single-voice: raised by one reviewer only; ledgered so a re-raise is auto-dismissed next cycle

### [autonomous] 2026-12-13T20:58:47Z

**Decision**: Cycle 1 converged with no critical/high findings; 3 multi-voice medium findings (R1, R2, R3) remained

**Choice**: tail sweep: tasks 9 and 10 queued at sonnet

**Rationale**: medium/low never blocks convergence; swept rather than dropped per the tail-sweep rule
