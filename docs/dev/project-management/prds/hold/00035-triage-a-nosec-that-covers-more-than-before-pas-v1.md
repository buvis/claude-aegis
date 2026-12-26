---
catchup: skip
design: skip
ledger: deferred/202612262039-deferred.json
ledger_key: 7888a6cfc914
source_prd: 00029-widen-edit-guard-coverage-v1.md
severity: high
---

# Triage: A `# nosec` that covers more than before passes. When an ID is present, `_rea...

## Problem

Deferred finding with no PRD owner when this stub was minted: batch `202612262039`, ledger `deferred/202612262039-deferred.json`, type `design-limit`, raised against `00029-widen-edit-guard-coverage-v1.md`.

Issue: A `# nosec` that covers more than before passes. When an ID is present, `_read_line` drops the test names (`return ids or names`), and bandit names without `_` are never read. Probed, all return `[]`: `# nosec B101` to `# nosec B101, hardcoded_password_string`, `# nosec B602` to `# nosec B602, pickle`, `B101` to `B101,exec_used`, `# nosec pickle` to bare `# nosec`, `# nosec pickle` to `# nosec B602`. Fix: keep IDs and names together as codes, including names without `_`.

## Solution

Attended triage. A human promotes this finding into a backlog PRD through normal PRD authoring and review, or closes it. Autopilot never drains `docs/dev/project-management/prds/hold/`, and this stub is never auto-promoted.

## Requirements

### Must have
- A triage decision for ledger key `7888a6cfc914`: a backlog PRD, or closed.

### Nice to have
- None until triage.

## Implementation

### Module: triage
- **Location**: `docs/dev/project-management/prds/hold/`
- **Responsibility**: hold ledger key `7888a6cfc914` from `00029-widen-edit-guard-coverage-v1.md` until a human triages it
- **Exports**: none

### Dependencies
- triage: No dependencies (foundation)

## Tasks

### Phase 0: Foundation
- [ ] triage: promote to backlog or close - Acceptance: this file is no longer under docs/dev/project-management/prds/hold/

### Phase 1: Core
No implementation tasks until attended triage.

## Success Criteria

- This file is no longer under `docs/dev/project-management/prds/hold/`.
