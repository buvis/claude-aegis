---
catchup: skip
design: skip
ledger: deferred/202612262039-deferred.json
ledger_key: ce7373d867a9
source_prd: 00027-bound-bash-scan-time-v1.md
severity: high
---

# Triage: Here-documents that a shell runs through a group, a subshell, su or $BASH are...

## Problem

Deferred finding with no PRD owner when this stub was minted: batch `202612262039`, ledger `deferred/202612262039-deferred.json`, type `deferred_decision`, cycle `2`, consensus `1/3`, raised against `00027-bound-bash-scan-time-v1.md`.

Issue: Here-documents that a shell runs through a group, a subshell, su or $BASH are no longer read, so a guarded redirect or a bad commit message in the body passes (denied at the PRD base for the redirect guard)

## Solution

Attended triage. A human promotes this finding into a backlog PRD through normal PRD authoring and review, or closes it. Autopilot never drains `docs/dev/project-management/prds/hold/`, and this stub is never auto-promoted.

## Requirements

### Must have
- A triage decision for ledger key `ce7373d867a9`: a backlog PRD, or closed.

### Nice to have
- None until triage.

## Implementation

### Module: triage
- **Location**: `docs/dev/project-management/prds/hold/`
- **Responsibility**: hold ledger key `ce7373d867a9` from `00027-bound-bash-scan-time-v1.md` until a human triages it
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
