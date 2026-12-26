---
catchup: skip
design: skip
ledger: deferred/202612262039-deferred.json
ledger_key: c67642c94b0a
source_prd: 00028-widen-bash-guard-coverage-v1.md
severity: high
---

# Triage: `_TEXT_TOKEN_RE` treats the ampersand in descriptor duplication as a command...

## Problem

Deferred finding with no PRD owner when this stub was minted: batch `202612262039`, ledger `deferred/202612262039-deferred.json`, type `cap-overflow`, cycle `2`, consensus `1/3`, op_id `5b28e1a0fd63-dd2`, raised against `00028-widen-bash-guard-coverage-v1.md`.

Issue: `_TEXT_TOKEN_RE` treats the ampersand in descriptor duplication as a command separator. In `a=(1); git commit -m "fix(core): a" 2>&1 -s`, both readings lose the sign-off. Preserve descriptor duplication during tokenization and add a regression test.

## Solution

Attended triage. A human promotes this finding into a backlog PRD through normal PRD authoring and review, or closes it. Autopilot never drains `docs/dev/project-management/prds/hold/`, and this stub is never auto-promoted.

## Requirements

### Must have
- A triage decision for ledger key `c67642c94b0a`: a backlog PRD, or closed.

### Nice to have
- None until triage.

## Implementation

### Module: triage
- **Location**: `docs/dev/project-management/prds/hold/`
- **Responsibility**: hold ledger key `c67642c94b0a` from `00028-widen-bash-guard-coverage-v1.md` until a human triages it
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
