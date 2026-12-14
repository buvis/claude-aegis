# Decision Audit Log: 00010-guard-gateguard-transcript-parse-v1

PRD: `00010-guard-gateguard-transcript-parse-v1.md`
Started: 2026-12-14T10:42:20Z
Completed: 2026-12-14T10:42:20Z
Autonomous: 3  |  Deferred: 1  |  Doubts: 0

### [autonomous] 2026-12-14T10:42:20Z

**Decision**: transcript_has_read_of still raises AttributeError for a JSON object whose "message" is a truthy non-dict (e.g. {"message":"Read /x/y.py"}), or whose Read block has a truthy non-dict "input". The PRD's isinstance guard covers only the top-level entry, so these are caught only by the main() fail-open. That still exits 0 and the Edit proceeds ungated, which is the same silent skip the PRD calls out.

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-14T10:42:20Z

**Decision**: `TestMainFailOpen` has duplicated helpers. `_run_main` (:411) and `_run_main_patched` (:459) differ only in how they patch, and `_raiser` (:419) and `_raising` (:469) both build a raising stub. Fold them into one runner that accepts `**patches` and one raise-factory.

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-14T10:42:20Z

**Decision**: `assumptions.md` was overwritten wholesale (63 lines removed, 64 added). The PRD 00008 ledger entries for tasks 1-5 and Planning are gone, although the header says "newest plan last". The PRD 00010 section should be appended under a new `## PRD 00010` heading instead.

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [deferred] 2026-12-14T10:42:20Z

**Decision**: `hooks/gateguard_fact_force.py` was already over the 800-line file limit before this diff (about 821 lines). The diff adds 7 more (`main()` ends at line 824). Splitting it is out of scope for this PRD, so record it as a follow-up.

**Choice**: deferred

**Rationale**: deferred by review-close
