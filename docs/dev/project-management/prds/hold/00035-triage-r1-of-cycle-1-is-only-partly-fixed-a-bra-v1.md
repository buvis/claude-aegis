---
catchup: skip
design: skip
ledger: deferred/202612251012-deferred.json
ledger_key: df093b8c2446
source_prd: 00025-guard-force-push-by-words-v1.md
severity: high
---

# Triage: R1 of cycle 1 is only partly fixed: a brace group or compound command that re...

## Problem

Deferred finding with no PRD owner when this stub was minted: batch `202612251012`, ledger `deferred/202612251012-deferred.json`, type `cap-overflow`, cycle `2`, consensus `2/3`, op_id `6df0a50f8f45-dd2`, raised against `00025-guard-force-push-by-words-v1.md`.

Issue: R1 of cycle 1 is only partly fixed: a brace group or compound command that receives a pipe is not read. With PIPE for the pipe sign, `echo git push -f PIPE { bash; }`, `PIPE { cat; } PIPE bash`, `PIPE if true; then bash; fi` and `PIPE while true; do bash; break; done` are allowed, and the pre-PRD guard denied each one. The scanner gives the inner shell `previous=None`, and only the `(` form has a text fallback. Fix: record the pipe into a compound command in the scanner, or apply the `fed` fallback to it, and add one hook test for each form (hooks/shell_parse.py:497)

## Solution

Attended triage. A human promotes this finding into a backlog PRD through normal PRD authoring and review, or closes it. Autopilot never drains `docs/dev/project-management/prds/hold/`, and this stub is never auto-promoted.

## Requirements

### Must have
- A triage decision for ledger key `df093b8c2446`: a backlog PRD, or closed.

### Nice to have
- None until triage.

## Implementation

### Module: triage
- **Location**: `docs/dev/project-management/prds/hold/`
- **Responsibility**: hold ledger key `df093b8c2446` from `00025-guard-force-push-by-words-v1.md` until a human triages it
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
