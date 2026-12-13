# Decision Audit Log: 00005-add-ci-test-workflow-v1

PRD: `00005-add-ci-test-workflow-v1.md`
Started: 2026-12-13T18:05:29Z
Completed: 2026-12-13T18:05:29Z
Autonomous: 19  |  Deferred: 0  |  Doubts: 0

### [autonomous] 2026-12-13T18:05:29Z

**Decision**: design for PRD 00005 (add CI test workflow)

**Choice**: Added GitHub Actions matrix workflow (ubuntu/macos x py3.10/3.13, fail-fast:false, pytest-cov) plus stdlib-only hooks/tests/test_hooks_json.py validating hooks.json against hooks/ on disk, plus README badge. Fixed a dispatch-2 blocker: command-path extraction must partition on the substring after the python3 interpreter token, not strip a leading prefix.

**Rationale**: unattended design-review loop converged after 3 dispatches with no open cardinal sins/blockers; unresolved non-blockers (unpinned pytest/pytest-cov, manual uncommitted mutation-check proof, subprocess-executed hook code untraced by plain --cov=hooks) recorded in the design doc Review log and flagged for Post-batch operator step 4

### [autonomous] 2026-12-13T18:05:29Z

**Decision**: No evidence that the mutation checks were run. The PRD exit criterion says "mutation checks demonstrated in the task notes". Record the results for the dropped `hooks` key, the dangling path and the unregistered gateguard in the PRD notes or the review log.

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-13T18:05:29Z

**Decision**: Registration completeness matches the script name as a substring of `command` (`script in entry["command"]`), so a registered name that contains another script's name can mask an unregistered hook. Compare exact script paths extracted from the commands.

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-13T18:05:29Z

**Decision**: `test_every_entry_has_type_and_numeric_timeout` reads `entry["type"]` and `entry["timeout"]` directly, so a missing key raises a bare KeyError instead of the named assertion message, and `isinstance(True, int)` lets a boolean pass as a numeric timeout. Use `.get()`, exclude bool, and keep the matcher block in the message.

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-13T18:05:29Z

**Decision**: The script existence assertion partitions on `${CLAUDE_PLUGIN_ROOT}/` without validating the command shape or that the target resolves under `hooks/`, and its failure message does not say the placeholder is missing.

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-13T18:05:29Z

**Decision**: The architecture summary says the new test follows the subprocess fixture pattern. The implementation reads the hook manifest and lists the hook scripts; correct the summary to match.

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-13T18:05:29Z

**Decision**: R1 [3/4] mutation-check results for the dropped hooks key, dangling path and unregistered gateguard are not recorded anywhere (hooks/tests/test_hooks_json.py)

**Choice**: swept (tail sweep task 4/5)

**Rationale**: cycle 1 converged with no critical/high; medium/low tail swept into normal work tasks

### [autonomous] 2026-12-13T18:05:29Z

**Decision**: R2 [3/4] registration completeness matches script names as substrings of the command (hooks/tests/test_hooks_json.py:49)

**Choice**: swept (tail sweep task 4/5)

**Rationale**: cycle 1 converged with no critical/high; medium/low tail swept into normal work tasks

### [autonomous] 2026-12-13T18:05:29Z

**Decision**: R3 [2/4] type/timeout read by direct indexing raises bare KeyError, and a boolean passes as a numeric timeout (hooks/tests/test_hooks_json.py)

**Choice**: swept (tail sweep task 4/5)

**Rationale**: cycle 1 converged with no critical/high; medium/low tail swept into normal work tasks

### [autonomous] 2026-12-13T18:05:29Z

**Decision**: R4 [2/4] script existence assertion does not validate the command shape or that the target resolves under hooks/ (hooks/tests/test_hooks_json.py:34)

**Choice**: swept (tail sweep task 4/5)

**Rationale**: cycle 1 converged with no critical/high; medium/low tail swept into normal work tasks

### [autonomous] 2026-12-13T18:05:29Z

**Decision**: R5 [2/4] design architecture summary claims a subprocess fixture pattern the implementation does not use (00005 design doc:8)

**Choice**: swept (tail sweep task 4/5)

**Rationale**: cycle 1 converged with no critical/high; medium/low tail swept into normal work tasks

### [autonomous] 2026-12-13T18:05:29Z

**Decision**: R6 [1/4] script existence check accepts any existing file relative to the repo root (hooks/tests/test_hooks_json.py:34)

**Choice**: discarded

**Rationale**: single-voice; same defect carried at higher consensus by R4

### [autonomous] 2026-12-13T18:05:29Z

**Decision**: R7 [1/4] metadata check accepts JSON booleans as integer timeouts (hooks/tests/test_hooks_json.py:54)

**Choice**: discarded

**Rationale**: single-voice; same defect carried at higher consensus by R3

### [autonomous] 2026-12-13T18:05:29Z

**Decision**: R8 [1/4] registration check is a substring test (hooks/tests/test_hooks_json.py:434)

**Choice**: discarded

**Rationale**: single-voice; duplicate of R2

### [autonomous] 2026-12-13T18:05:29Z

**Decision**: R9 [1/4] Windows-out-of-scope comment sits below jobs: and the file has no trailing newline (.github/workflows/test.yml:15)

**Choice**: discarded

**Rationale**: single-voice

### [autonomous] 2026-12-13T18:05:29Z

**Decision**: R10 [1/4] isinstance(timeout, int) accepts True and rejects 5.0 (hooks/tests/test_hooks_json.py:57)

**Choice**: discarded

**Rationale**: single-voice; duplicate of R3

### [autonomous] 2026-12-13T18:05:29Z

**Decision**: R11 [1/4] mutation-checks exit criterion could not be verified from the repo

**Choice**: discarded

**Rationale**: single-voice; duplicate of R1

### [autonomous] 2026-12-13T18:05:29Z

**Decision**: R12 [1/4] coverage report omits hook execution in child processes (.github/workflows/test.yml:24)

**Choice**: discarded

**Rationale**: single-voice; the reviewer records it as out of scope for this PRD

### [autonomous] 2026-12-13T18:05:29Z

**Decision**: R13 [1/4] workflow file lacks a trailing newline (.github/workflows/test.yml:24)

**Choice**: discarded

**Rationale**: single-voice
