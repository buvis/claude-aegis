---
catchup: skip
design: skip
ledger: deferred/202612261116-deferred.json
ledger_key: e6393781074e
source_prd: 00026-gate-destructive-commands-by-words-v1.md
severity: high
---

# Triage: R4 of cycle 1 is only partly fixed. `_SQL_FLAG_RE` cuts a flag group at its f...

## Problem

Deferred finding with no PRD owner when this stub was minted: batch `202612261116`, ledger `deferred/202612261116-deferred.json`, type `cap-overflow`, cycle `2`, consensus `3/3`, op_id `ab3885e71bba-dd1`, raised against `00026-gate-destructive-commands-by-words-v1.md`.

Issue: R4 of cycle 1 is only partly fixed. `_SQL_FLAG_RE` cuts a flag group at its first `c`, `e` or `Q`, so `psql -ec'DROP TABLE users'`, `psql -Xec"drop table users"` and `sqlcmd -eQ"drop table users"` leave `cDROP` and pass. `sqlcmd -q"drop table x"` passes too, because `q` is not in the class. The changelog says that SQL attached to a grouped flag asks for facts. Cut up to the SQL word instead, and add a test row for each form

## Solution

Attended triage. A human promotes this finding into a backlog PRD through normal PRD authoring and review, or closes it. Autopilot never drains `docs/dev/project-management/prds/hold/`, and this stub is never auto-promoted.

## Requirements

### Must have
- A triage decision for ledger key `e6393781074e`: a backlog PRD, or closed.

### Nice to have
- None until triage.

## Implementation

### Module: triage
- **Location**: `docs/dev/project-management/prds/hold/`
- **Responsibility**: hold ledger key `e6393781074e` from `00026-gate-destructive-commands-by-words-v1.md` until a human triages it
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
