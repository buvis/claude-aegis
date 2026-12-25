---
catchup: skip
design: skip
ledger: deferred/202612251012-deferred.json
ledger_key: 03c587c61701
source_prd: 00025-guard-force-push-by-words-v1.md
severity: high
---

# Triage: The `push` shortcut of `main` still disagrees with the scanner for ANSI-C quo...

## Problem

Deferred finding with no PRD owner when this stub was minted: batch `202612251012`, ledger `deferred/202612251012-deferred.json`, type `cap-overflow`, cycle `2`, consensus `3/3`, op_id `6df0a50f8f45-dd5`, raised against `00025-guard-force-push-by-words-v1.md`.

Issue: The `push` shortcut of `main` still disagrees with the scanner for ANSI-C quoting: `git pu$'sh' -f`, `git p$'u'sh --force` and `git $'\x70ush' -f` exit 0 from the hook, while `is_force_push` returns True. The earlier versions allow them too. Fix: remove the shortcut, or send any text with `$'` to the reader, and add hook tests (hooks/block_force_push.py:133)

## Solution

Attended triage. A human promotes this finding into a backlog PRD through normal PRD authoring and review, or closes it. Autopilot never drains `docs/dev/project-management/prds/hold/`, and this stub is never auto-promoted.

## Requirements

### Must have
- A triage decision for ledger key `03c587c61701`: a backlog PRD, or closed.

### Nice to have
- None until triage.

## Implementation

### Module: triage
- **Location**: `docs/dev/project-management/prds/hold/`
- **Responsibility**: hold ledger key `03c587c61701` from `00025-guard-force-push-by-words-v1.md` until a human triages it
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
