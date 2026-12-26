---
catchup: skip
design: skip
ledger: deferred/202612262039-deferred.json
ledger_key: 01e09cd4734f
source_prd: 00028-widen-bash-guard-coverage-v1.md
severity: high
---

# Triage: Prior R5 is only partly fixed. `_coarse_refusal` passes the outer `command` t...

## Problem

Deferred finding with no PRD owner when this stub was minted: batch `202612262039`, ledger `deferred/202612262039-deferred.json`, type `cap-overflow`, cycle `2`, consensus `2/3`, op_id `5b28e1a0fd63-dd0`, raised against `00028-widen-bash-guard-coverage-v1.md`.

Issue: Prior R5 is only partly fixed. `_coarse_refusal` passes the outer `command` to `_text_commit_args`, so a coarsely read `bash -c` or `eval` payload is one quoted word and its commit is never seen. The repo row "-s after an array, parenthesis in the message" (also the `;` and `--trailer` rows) wrapped in `bash -c` or `eval` is allowed at HEAD. This contradicts CHANGELOG.md:20 and rules/development-workflow.md:26. Fix: run the text walk over each of `read_commands(command).coarse_texts` and add a payload row. I tried this in a /tmp copy: the payload cases were denied and test_bash_guard_forms.py, test_validate_commit_msg.py and test_scan_time.py stayed green

## Solution

Attended triage. A human promotes this finding into a backlog PRD through normal PRD authoring and review, or closes it. Autopilot never drains `docs/dev/project-management/prds/hold/`, and this stub is never auto-promoted.

## Requirements

### Must have
- A triage decision for ledger key `01e09cd4734f`: a backlog PRD, or closed.

### Nice to have
- None until triage.

## Implementation

### Module: triage
- **Location**: `docs/dev/project-management/prds/hold/`
- **Responsibility**: hold ledger key `01e09cd4734f` from `00028-widen-bash-guard-coverage-v1.md` until a human triages it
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
