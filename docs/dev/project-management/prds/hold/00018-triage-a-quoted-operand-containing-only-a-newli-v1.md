---
catchup: skip
design: skip
ledger: deferred/202612131348-deferred.json
ledger_key: dbd34d1aa8e9
source_prd: 00004-close-gateguard-bash-bypasses-v1.md
severity: high
---

# Triage: A quoted operand containing only a newline still ends the git segment, so a d...

## Problem

Deferred finding with no PRD owner when this stub was minted: batch `202612131348`, ledger `deferred/202612131348-deferred.json`, type `cap-overflow`, cycle `4`, consensus `1/4`, raised against `00004-close-gateguard-bash-bypasses-v1.md`.

Issue: A quoted operand containing only a newline still ends the git segment, so a discard flag after it is missed: `git checkout "<newline>" -f` returns not-destructive while bash runs a forced checkout. Verified at head c4472dd.

## Solution

Attended triage. A human promotes this finding into a backlog PRD through normal PRD authoring and review, or closes it. Autopilot never drains `docs/dev/project-management/prds/hold/`, and this stub is never auto-promoted.

## Requirements

### Must have
- A triage decision for ledger key `dbd34d1aa8e9`: a backlog PRD, or closed.

### Nice to have
- None until triage.

## Implementation

### Module: triage
- **Location**: `docs/dev/project-management/prds/hold/`
- **Responsibility**: hold ledger key `dbd34d1aa8e9` from `00004-close-gateguard-bash-bypasses-v1.md` until a human triages it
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
