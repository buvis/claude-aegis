---
catchup: skip
design: skip
ledger: deferred/202612251012-deferred.json
ledger_key: 182ee3563920
source_prd: 00024-add-linear-shell-scanner-v1.md
severity: high
---

# Triage: `if (( 1 )) then abc y; fi` and `if [[ -n 1 ]] then abc y; fi` (also `while`...

## Problem

Deferred finding with no PRD owner when this stub was minted: batch `202612251012`, ledger `deferred/202612251012-deferred.json`, type `cap-overflow`, cycle `2`, consensus `1/3`, raised against `00024-add-linear-shell-scanner-v1.md`.

Issue: `if (( 1 )) then abc y; fi` and `if [[ -n 1 ]] then abc y; fi` (also `while` and `until` with `do`, and `elif`) hide the body command with `coarse` false. `then abc y` becomes words of the `((...))` or `[[` command. Bash 5.3 runs `abc y`; bash 3.2 rejects the text. This is the same class as the `for NAME do` defect of cycle 1: a keyword right after a compound head with no separator. Fix: treat an unquoted `then` or `do` after a `((...))` word or `]]` as the start of the body (or raise `_Unparsed`), and add bash table rows. The coarse reading also needs the split after `]]`, because it has no separator there either. (hooks/shell_scan.py:345)

## Solution

Attended triage. A human promotes this finding into a backlog PRD through normal PRD authoring and review, or closes it. Autopilot never drains `docs/dev/project-management/prds/hold/`, and this stub is never auto-promoted.

## Requirements

### Must have
- A triage decision for ledger key `182ee3563920`: a backlog PRD, or closed.

### Nice to have
- None until triage.

## Implementation

### Module: triage
- **Location**: `docs/dev/project-management/prds/hold/`
- **Responsibility**: hold ledger key `182ee3563920` from `00024-add-linear-shell-scanner-v1.md` until a human triages it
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
