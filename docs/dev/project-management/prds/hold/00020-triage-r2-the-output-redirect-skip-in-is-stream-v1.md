---
catchup: skip
design: skip
ledger: deferred/202612131348-deferred.json
ledger_key: 66a52e49f531
source_prd: 00006-fix-prefer-tools-stream-false-positives-v1.md
severity: high
---

# Triage: R2: the output-redirect skip in `_is_stream_consumer` consumes an adjacent in...

## Problem

Deferred finding with no PRD owner when this stub was minted: batch `202612131348`, ledger `deferred/202612131348-deferred.json`, type `cap-overflow`, cycle `2`, consensus `1/4`, op_id `87146e25f854-dd0`, raised against `00006-fix-prefer-tools-stream-false-positives-v1.md`.

Issue: R2: the output-redirect skip in `_is_stream_consumer` consumes an adjacent input redirect inside the same whitespace token, so `echo hi | tail -5 2>/dev/null<FILE` is ALLOWED (verified exit 0) while the equivalent `| tail -5 <FILE` denies (exit 2). `_REDIRECT_RE` is `^\d*>{1,2}.*$`, whose trailing `.*` swallows the `<FILE` part. This is a live file-read bypass of the hook, and `autopilot cap-check` classified it as a regression introduced by this PRD's own cycle-1 rework (commit d4c0054). Fix: split a token at redirect-operator boundaries and refuse any input redirect (`<`, `N<`, `<<`, `<<<`) before skipping an output target; add deny tests for the adjacent-redirect forms plus an output-only control.

## Solution

Attended triage. A human promotes this finding into a backlog PRD through normal PRD authoring and review, or closes it. Autopilot never drains `docs/dev/project-management/prds/hold/`, and this stub is never auto-promoted.

## Requirements

### Must have
- A triage decision for ledger key `66a52e49f531`: a backlog PRD, or closed.

### Nice to have
- None until triage.

## Implementation

### Module: triage
- **Location**: `docs/dev/project-management/prds/hold/`
- **Responsibility**: hold ledger key `66a52e49f531` from `00006-fix-prefer-tools-stream-false-positives-v1.md` until a human triages it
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
