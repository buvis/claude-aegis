---
catchup: skip
design: skip
ledger: deferred/202612141530-deferred.json
ledger_key: 652f534d82b6
source_prd: 00011-extract-shared-shell-parser-v1.md
severity: high
---

# Triage: Task 8 closes the two tested substitution cases, but escaped quote delimiters...

## Problem

Deferred finding with no PRD owner when this stub was minted: batch `202612141530`, ledger `deferred/202612141530-deferred.json`, type `cap-overflow`, cycle `2`, consensus `1/3`, op_id `14c7599dc786-dd1`, raised against `00011-extract-shared-shell-parser-v1.md`.

Issue: Task 8 closes the two tested substitution cases, but escaped quote delimiters can still make `quoted_spans` hide an active redirect. Both tokenization passes succeed, so the strict fallback never runs. Use escape-aware quote boundaries for the redirect exemption and add a regression test with balanced escaped delimiters. (hooks/block_working_document_redirects.py:82)

## Solution

Attended triage. A human promotes this finding into a backlog PRD through normal PRD authoring and review, or closes it. Autopilot never drains `docs/dev/project-management/prds/hold/`, and this stub is never auto-promoted.

## Requirements

### Must have
- A triage decision for ledger key `652f534d82b6`: a backlog PRD, or closed.

### Nice to have
- None until triage.

## Implementation

### Module: triage
- **Location**: `docs/dev/project-management/prds/hold/`
- **Responsibility**: hold ledger key `652f534d82b6` from `00011-extract-shared-shell-parser-v1.md` until a human triages it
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
