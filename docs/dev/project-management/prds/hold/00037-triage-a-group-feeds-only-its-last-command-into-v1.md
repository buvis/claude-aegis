---
catchup: skip
design: skip
ledger: deferred/202612251012-deferred.json
ledger_key: 72cf5d772dd8
source_prd: 00025-guard-force-push-by-words-v1.md
severity: high
---

# Triage: A `( )` group feeds only its last command into the pipe walk. With PIPE for t...

## Problem

Deferred finding with no PRD owner when this stub was minted: batch `202612251012`, ledger `deferred/202612251012-deferred.json`, type `cap-overflow`, cycle `2`, consensus `1/3`, op_id `6df0a50f8f45-dd4`, raised against `00025-guard-force-push-by-words-v1.md`.

Issue: A `( )` group feeds only its last command into the pipe walk. With PIPE for the pipe sign, `(echo git push -f; true) PIPE bash` and `(echo git push -f; echo ls) PIPE sh` are allowed, although the pre-PRD guard denied both. Fix: walk the whole subshell group, as for `{ }` (hooks/shell_parse.py:446)

## Solution

Attended triage. A human promotes this finding into a backlog PRD through normal PRD authoring and review, or closes it. Autopilot never drains `docs/dev/project-management/prds/hold/`, and this stub is never auto-promoted.

## Requirements

### Must have
- A triage decision for ledger key `72cf5d772dd8`: a backlog PRD, or closed.

### Nice to have
- None until triage.

## Implementation

### Module: triage
- **Location**: `docs/dev/project-management/prds/hold/`
- **Responsibility**: hold ledger key `72cf5d772dd8` from `00025-guard-force-push-by-words-v1.md` until a human triages it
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
