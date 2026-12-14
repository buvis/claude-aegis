# Decision Audit Log: 00012-exempt-docs-from-suppression-scan-v1

PRD: `00012-exempt-docs-from-suppression-scan-v1.md`
Started: 2026-12-14T13:19:56Z
Completed: 2026-12-14T13:19:56Z
Autonomous: 14  |  Deferred: 0  |  Doubts: 0

### [autonomous] 2026-12-14T13:19:56Z

**Decision**: The PRD pins its verify command as python -m pytest hooks/tests/ -q, but pytest is not installed in this environment

**Choice**: Planned every task to verify with dev/bin/release-checks instead

**Rationale**: dev/bin/release-checks is the project suite that actually runs here (609 tests); acceptance criteria are unchanged, only the runner differs

### [autonomous] 2026-12-14T13:19:56Z

**Decision**: The design doc pins the gateguard change as the single aliased import `from _common import WORKING_DOC_EXTENSIONS as _WORKING_DOC_EXTENSIONS`; the implementor instead imported the public name and rebound it in place as `_WORKING_DOC_EXTENSIONS = WORKING_DOC_EXTENSIONS`

**Choice**: Accepted the rebinding form without a corrective edit

**Rationale**: Both forms bind the same object, so the identity test that pins the reuse passes either way, and the rebinding keeps the name inside its sibling _WORKING_DOC_* constant block that the docstring and call site read; a second edit through the fact-forcing gate would buy no behavior

### [autonomous] 2026-12-14T13:19:56Z

**Decision**: The changelog rule requires CHANGELOG.md to be staged in the same commit as a fix; the PRD sequences the CHANGELOG entry as its own task (task 5), so the fix commit for task 3 landed without it

**Choice**: Followed the PRD task split and let task 5 add the entry two commits later

**Rationale**: The PRD and its reviewed design both pin the CHANGELOG as a separate Phase 2 task; rewriting history to merge the two commits would break the per-task commit provenance the review phase reads. The PRD-level diff carries the entry

### [autonomous] 2026-12-14T13:19:56Z

**Decision**: assumptions.md was overwritten wholesale again. It now holds only PRD 00012 tasks 1-2, so the PRD 00008, 00010 and 00011 sections (about 250 lines of history) are gone. Tasks 3-5 of this PRD have no entry either. Earlier review cycles already restored this file once for PRD 00010 and again for PRD 00011. Fix: restore the prior sections from `git show fdfd7c8:docs/dev/project-management/meta/assumptions.md`, then append the PRD 00012 section under its own heading and add tasks 3-5.

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-14T13:19:56Z

**Decision**: gateguard keeps a second private alias line, `_WORKING_DOC_EXTENSIONS = WORKING_DOC_EXTENSIONS`, and imports the public name. The PRD and design contract say `from _common import WORKING_DOC_EXTENSIONS as _WORKING_DOC_EXTENSIONS`, which does the same job with one statement and no extra line. Identity holds and nothing changes in behavior, but the code differs from the written contract. Ivan recorded the deviation in the ledger.

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-14T13:19:56Z

**Decision**: R3 fail-first replay flags test_allows_marker_added_to_markdown_notes as passing against the pre-change code (hooks/tests/test_block_suppression_markers.py:198)

**Choice**: discarded

**Rationale**: Cycle 1: verified false positive. Alice measured the pre-gate hook extracted at fdfd7c8 against an Edit payload for notes.md carrying the marker; it exits 2 and prints BLOCKED, so the regression test does fail at base. The other two replay rows are deliberate characterization tests of unchanged behavior.

### [autonomous] 2026-12-14T13:19:56Z

**Decision**: R4 uppercase TXT test deletes any existing file at a shared temporary path (hooks/tests/test_block_suppression_markers.py:208)

**Choice**: discarded

**Rationale**: Cycle 1: single-voice medium [1/3].

### [autonomous] 2026-12-14T13:19:56Z

**Decision**: R5 hook tests never exercise the .rst exemption through a tool payload (hooks/tests/test_block_suppression_markers.py:198)

**Choice**: discarded

**Rationale**: Cycle 1: single-voice medium [1/3].

### [autonomous] 2026-12-14T13:19:56Z

**Decision**: R6 gateguard_fact_force.py exceeds the 800-line limit (hooks/gateguard_fact_force.py:803)

**Choice**: discarded

**Rationale**: Cycle 1: single-voice medium [1/3]; pre-existing at the review base and the project capsule already records the file split as deferred.

### [autonomous] 2026-12-14T13:19:56Z

**Decision**: R7 no test for a non-string file_path through the isinstance guard (hooks/tests/test_block_suppression_markers.py:223)

**Choice**: discarded

**Rationale**: Cycle 1: single-voice low [1/3].

### [autonomous] 2026-12-14T13:19:56Z

**Decision**: R8 README says the scan covers code files only (README.md:16)

**Choice**: discarded

**Rationale**: Cycle 1: single-voice low [1/3].

### [autonomous] 2026-12-14T13:19:56Z

**Decision**: R9 project capsule states hold/ is empty and PRDs 00011-00013 are in backlog (docs/dev/project-management/meta/project-capsule.md:39)

**Choice**: discarded

**Rationale**: Cycle 1: single-voice low [1/3].

### [autonomous] 2026-12-14T13:19:56Z

**Decision**: R1 assumptions.md overwritten wholesale, losing the PRD 00008/00010/00011 history (docs/dev/project-management/meta/assumptions.md:1)

**Choice**: tail-sweep fix task queued

**Rationale**: Cycle 1 converged with no critical or high finding; consensus [2/3] medium swept into tail-sweep task 6/7.

### [autonomous] 2026-12-14T13:19:56Z

**Decision**: R2 gateguard keeps a redundant private alias line instead of the contracted aliased import (hooks/gateguard_fact_force.py:39)

**Choice**: tail-sweep fix task queued

**Rationale**: Cycle 1 converged with no critical or high finding; consensus [2/3] medium swept into tail-sweep task 6/7.
