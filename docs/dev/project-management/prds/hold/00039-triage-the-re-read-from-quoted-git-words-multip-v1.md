---
catchup: skip
design: skip
ledger: deferred/202612251012-deferred.json
ledger_key: 3d5a208e49ed
source_prd: 00025-guard-force-push-by-words-v1.md
severity: high
---

# Triage: The re-read from quoted `git` words multiplies the cap on calls: up to 64 re-...

## Problem

Deferred finding with no PRD owner when this stub was minted: batch `202612251012`, ledger `deferred/202612251012-deferred.json`, type `cap-overflow`, cycle `2`, consensus `2/3`, op_id `6df0a50f8f45-dd6`, raised against `00025-guard-force-push-by-words-v1.md`.

Issue: The re-read from quoted `git` words multiplies the cap on calls: up to 64 re-reads each give up to 64 calls, and each call copies the rest of the line. 64 words `"git"` after `env`, then 20,000 words `git` and `push` (80 KB) take 1347 MB of memory at HEAD and 44 MB before the rework. A hook killed for memory does not deny. Fix: in each re-read mark all words after the first as quoted, so that it gives one call, and add a mixed quoted and unquoted performance test (hooks/block_force_push.py:104)

## Solution

Attended triage. A human promotes this finding into a backlog PRD through normal PRD authoring and review, or closes it. Autopilot never drains `docs/dev/project-management/prds/hold/`, and this stub is never auto-promoted.

## Requirements

### Must have
- A triage decision for ledger key `3d5a208e49ed`: a backlog PRD, or closed.

### Nice to have
- None until triage.

## Implementation

### Module: triage
- **Location**: `docs/dev/project-management/prds/hold/`
- **Responsibility**: hold ledger key `3d5a208e49ed` from `00025-guard-force-push-by-words-v1.md` until a human triages it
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
