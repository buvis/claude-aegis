---
catchup: skip
design: skip
ledger: deferred/202612251012-deferred.json
ledger_key: 30c8aecbd1c3
source_prd: 00025-guard-force-push-by-words-v1.md
severity: 🟠
---

# Triage: Grouped parentheses inside `[[ ... ]]` give a coarse reading, although the de...

## Problem

Deferred finding with no PRD owner when this stub was minted: batch `202612251012`, ledger `deferred/202612251012-deferred.json`, type `deferred_decision`, cycle `1`, op_id `6df0a50f8f45-dd1`, raised against `00025-guard-force-push-by-words-v1.md`.

Issue: Grouped parentheses inside `[[ ... ]]` give a coarse reading, although the design of prerequisite B asks for the exact reading also when the test holds parentheses. Handle grouping in the test scanner and move the grouped row from the refused rows to the parsed rows

## Solution

Attended triage. A human promotes this finding into a backlog PRD through normal PRD authoring and review, or closes it. Autopilot never drains `docs/dev/project-management/prds/hold/`, and this stub is never auto-promoted.

## Requirements

### Must have
- A triage decision for ledger key `30c8aecbd1c3`: a backlog PRD, or closed.

### Nice to have
- None until triage.

## Implementation

### Module: triage
- **Location**: `docs/dev/project-management/prds/hold/`
- **Responsibility**: hold ledger key `30c8aecbd1c3` from `00025-guard-force-push-by-words-v1.md` until a human triages it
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
