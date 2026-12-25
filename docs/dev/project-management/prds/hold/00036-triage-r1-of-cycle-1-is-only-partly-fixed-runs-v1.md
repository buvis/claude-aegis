---
catchup: skip
design: skip
ledger: deferred/202612251012-deferred.json
ledger_key: 784e16b754da
source_prd: 00025-guard-force-push-by-words-v1.md
severity: high
---

# Triage: R1 of cycle 1 is only partly fixed: `_runs_stdin` misses common readers of pi...

## Problem

Deferred finding with no PRD owner when this stub was minted: batch `202612251012`, ledger `deferred/202612251012-deferred.json`, type `cap-overflow`, cycle `2`, consensus `3/3`, op_id `6df0a50f8f45-dd3`, raised against `00025-guard-force-push-by-words-v1.md`.

Issue: R1 of cycle 1 is only partly fixed: `_runs_stdin` misses common readers of piped text. With PIPE for the pipe sign, `echo git push -f PIPE su`, `PIPE sudo su`, `PIPE sudo -u bob -s`, `PIPE at now`, `PIPE source /dev/stdin`, `PIPE . /dev/stdin`, `PIPE tee >(bash)` and `echo git push -f > >(bash)` are allowed, and the pre-PRD guard denied them. `git push origin $(echo -f)` is lost too. Fix: treat `su`, `at` and `source` or `.` of `/dev/stdin` as stdin readers, find `-s` and `-i` behind `sudo -u NAME`, read the text of a writer for a `>(shell)`, and add test rows (hooks/shell_parse.py:404)

## Solution

Attended triage. A human promotes this finding into a backlog PRD through normal PRD authoring and review, or closes it. Autopilot never drains `docs/dev/project-management/prds/hold/`, and this stub is never auto-promoted.

## Requirements

### Must have
- A triage decision for ledger key `784e16b754da`: a backlog PRD, or closed.

### Nice to have
- None until triage.

## Implementation

### Module: triage
- **Location**: `docs/dev/project-management/prds/hold/`
- **Responsibility**: hold ledger key `784e16b754da` from `00025-guard-force-push-by-words-v1.md` until a human triages it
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
