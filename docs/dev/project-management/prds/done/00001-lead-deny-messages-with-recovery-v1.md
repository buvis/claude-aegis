# Lead deny messages with the recovery step

Source: `~/.claude/docs/dev/project-management/audit-results/2026-07-19-authoring-efficiency-audit.md` (F4 omitted-edges, aegis).

## Overview

### Problem Statement

In unattended sessions every hook denial costs a full model turn: the agent reads the deny, reasons, retries. The 2026-07-19 authoring audit found that aegis deny texts explain policy well but do not always LEAD with the recovery step. v0.3.1 fixed the dead-tool wording; this PRD finishes the unattended ergonomics.

Each message below keeps its words. The recovery step it already carries moves to line 1, and the policy text follows. Line 1 is a fixed text per hook (for prefer_tools, per blocked binary), not a command rebuilt from the blocked command's arguments.

R2 (block_suppression_markers: allow a moved or reformatted marker, name the fix-it path on a new one) is dropped, because the current code already does it. `diff_added` in `hooks/block_suppression_markers.py` counts each marker label in the old and the new text of one Edit, one MultiEdit edit, or a Write against the file on disk, and blocks only when a count rises. A marker carried through a move or a reformat inside one edit is allowed (tests `test_allows_marker_carried_through_edit` and `test_allows_write_preserving_existing_marker`). The deny already names the fix-it path ("Policy: fix the root cause, don't silence warnings." and "See aegis/rules/coding-style.md (Warnings section)."), and that section tells the agent to surface pre-existing markers. An allow exits 0 and shows no text to the model, so "say so" has no channel.

### Target Users

Agents in unattended autopilot sessions, which pay one model turn per denial, and the operator who reads their transcripts.

### Success Metrics

- For every row of the fixture list (Test Strategy), line 1 of the hook's deny text equals the pinned line 1 for that hook: `test_deny_line_one_is_recovery_step` passes.
- Every gateguard deny reason starts with `[Fact-Forcing Gate]` and ends with the unattended closing line.
- The existing tests of the five hooks pass unmodified: the moved text stays in each message, so their substring assertions still hold.

## Functional Decomposition

### Capability: R1 - Recovery-first deny messages
Line 1 of each deny message of prefer_tools, block_poll_loops, block_working_document_redirects and block_force_push is the recovery step that the message carries today. The other lines keep their text and order, minus the moved part.

#### Feature: prefer_tools recovery line
- **Description**: Line 1 is the `DENY` entry of the blocked binary.
- **Inputs**: The blocked binary (`grep`, `find`, `cat`, `head`, `tail`) and its `DENY` entry in `hooks/prefer_tools.py`.
- **Outputs**: A two-line message instead of one line. Current message (one line, f-string):

```text
Blocked bash `{first}`. {DENY[first]} This applies inside pipes, chains, and subshells too (e.g. `{first} ... | other`). Policy: aegis/rules/tools.md.
```

New message (two lines, f-string):

```text
{DENY[first]}
Blocked bash `{first}`. This applies inside pipes, chains, and subshells too (e.g. `{first} ... | other`). Policy: aegis/rules/tools.md.
```

- **Behavior**: Verdicts do not change. Line 1 for each binary today (the `DENY` texts):
  - grep: "Use `rg` for a targeted search, or the `Explore` agent for a broad fan-out across many files. The native Grep tool is unavailable in this build."
  - find: "Use `rg --files` (add `-g <glob>` to filter) to locate files, or the `Explore` agent for a broad search. The native Glob tool is unavailable in this build."
  - cat: "Use the Read tool, or pass the filename straight to the next tool (e.g. `jq '...' file`)."
  - head and tail: "On a file, use the Read tool with offset/limit. On command output (`cmd | head`), run the command bare (the Bash tool already truncates long output), or redirect to a file and Read that." (with `tail` in place of `head` for tail)
  - Premise: these texts match `hooks/prefer_tools.py` at execution time. If a PRD that ran earlier (00006) changed one, line 1 is the text in the file; report the difference.

#### Feature: block_poll_loops recovery line
- **Description**: Line 1 is the TaskOutput instruction.
- **Inputs**: `MSG` in `hooks/block_poll_loops.py`.
- **Outputs**: Current line 1, then the current recovery lines that move up:

```text
BLOCKED: hand-rolled task-completion poll loop detected.
```

```text
Use the TaskOutput tool instead:
  TaskOutput(task_id, block=true, timeout=600000)
It blocks until the task completes or the deadline (600000 ms = 10 min, the max
per call) and returns status. Then Read the task's output file.
```

New message:

```text
Use the TaskOutput tool instead: TaskOutput(task_id, block=true, timeout=600000), then Read the task's output file.
BLOCKED: hand-rolled task-completion poll loop detected.

Polling a background task in a shell loop (`while`/`until` + `sleep`, with a
`wc`/`stat` size check or `*.output` / `tasks/` path plus a completion `break`,
or a `kill -0` / `pgrep` process-liveness check) is fragile - a slow stream
looks "stable" and you read a truncated result - and its shell control flow
forces a permission prompt that stalls unattended runs.

TaskOutput blocks until the task completes or the deadline (600000 ms = 10 min,
the max per call) and returns status.
Policy: aegis/rules/tools.md.
```

- **Behavior**: One message for the Bash and the Monitor matcher, as today.

#### Feature: block_working_document_redirects recovery line
- **Description**: Line 1 is the Write-tool instruction, in both messages.
- **Inputs**: `REDIRECT_MSG` and `TEE_MSG` in `hooks/block_working_document_redirects.py`.
- **Outputs**: Current `REDIRECT_MSG`, then new `REDIRECT_MSG`:

```text
BLOCKED: shell redirects into `docs/dev/project-management/` or `docs/dev/tmp/` are not allowed.

Use the Write tool for development artifacts instead.
Policy: aegis/rules/working-documents.md.
```

```text
Use the Write tool for development artifacts instead.
BLOCKED: shell redirects into `docs/dev/project-management/` or `docs/dev/tmp/` are not allowed.
Policy: aegis/rules/working-documents.md.
```

Current `TEE_MSG`, then new `TEE_MSG`:

```text
BLOCKED: `tee` writes into `docs/dev/project-management/` or `docs/dev/tmp/` are not allowed.

Use the Write tool for development artifacts instead.
Policy: aegis/rules/working-documents.md.
```

```text
Use the Write tool for development artifacts instead.
BLOCKED: `tee` writes into `docs/dev/project-management/` or `docs/dev/tmp/` are not allowed.
Policy: aegis/rules/working-documents.md.
```

- **Behavior**: Match rules do not change.

#### Feature: block_force_push recovery line
- **Description**: Line 1 is the `!`-prefix instruction.
- **Inputs**: `BLOCK_MSG` in `hooks/block_force_push.py`.
- **Outputs**: Current message (one line):

```text
BLOCKED: force push is not run automatically. `git push` with --force, -f, --force-with-lease, or a +refspec rewrites remote history. If this force push is genuinely needed, ask the user to run it themselves with the `!` prefix (e.g. `! git push --force-with-lease origin master`), which bypasses this hook. Policy: aegis/rules/development-workflow.md (Force Push section).
```

New message (two lines):

```text
If this force push is genuinely needed, ask the user to run it themselves with the `!` prefix (e.g. `! git push --force-with-lease origin master`), which bypasses this hook.
BLOCKED: force push is not run automatically. `git push` with --force, -f, --force-with-lease, or a +refspec rewrites remote history. Policy: aegis/rules/development-workflow.md (Force Push section).
```

- **Behavior**: Detection does not change.

### Capability: R3 - Unattended closing line for gateguard
gateguard's six deny texts lead with the retry instruction and end with one line for unattended sessions, consistent with the buvis unattended contract.

#### Feature: gateguard first and closing lines
- **Description**: Move the retry instruction to line 1 and add the unattended closing line.
- **Inputs**: The six message texts in `hooks/gateguard_fact_force.py`: two in `edit_gate_msg` (code and non-code), one in `multiedit_gate_msg`, two in `write_gate_msg` (code and non-code), one in `destructive_bash_msg`.
- **Outputs**: Current first line and current last line of all six:

```text
[Fact-Forcing Gate]
```

```text
Present the facts, then retry the same operation.
```

New first line and new last line of all six (the old last line is removed; it now lives in line 1):

```text
[Fact-Forcing Gate] Present the facts below, then retry the same operation.
```

```text
Unattended: gather the facts from the file itself, present them, retry once; if still denied, skip and record the denial
```

- **Behavior**: The lines between keep their text. Line 1 keeps the `[Fact-Forcing Gate]` tag at its start, because `skills/gateguard/SKILL.md` and the existing test in `hooks/tests/test_gateguard_fact_force.py` key on it. The deny JSON envelope does not change.

## Structural Decomposition

### Repository Structure

```
hooks/
├── prefer_tools.py                       # Maps to: prefer_tools recovery line (EDIT)
├── block_poll_loops.py                   # Maps to: block_poll_loops recovery line (EDIT)
├── block_working_document_redirects.py   # Maps to: block_working_document_redirects recovery line (EDIT)
├── block_force_push.py                   # Maps to: block_force_push recovery line (EDIT)
├── gateguard_fact_force.py               # Maps to: gateguard first and closing lines (EDIT)
└── tests/
    ├── test_deny_first_line.py           # Maps to: all features, fixture list (NEW)
    └── test_gateguard_fact_force.py      # Maps to: gateguard first and closing lines (EDIT, one new test)
CHANGELOG.md                              # Maps to: release notes (EDIT)
```

### Module: hooks/tests/test_deny_first_line.py
- **Maps to capability**: R1 - Recovery-first deny messages; R3 - Unattended closing line for gateguard
- **Responsibility**: Run each fixture's hook as a subprocess and pin the verdict and line 1 of its deny text.
- **Exports**:
  - `FIXTURES` - the fixture list in Test Strategy (hook script, payload, expected line 1)
  - `test_deny_line_one_is_recovery_step` - one subtest per fixture row
- New symbols: `FIXTURES`, `test_deny_line_one_is_recovery_step`, `_AUTOPILOT_LOOP`

### Module: deny messages
- **Maps to capability**: R1 - Recovery-first deny messages; R3 - Unattended closing line for gateguard
- **Responsibility**: The message constants and builders in the five hooks. Message text only; no verdict changes.
- **Exports**: `DENY` and the message line in `main()` (prefer_tools), `MSG`, `REDIRECT_MSG`, `TEE_MSG`, `BLOCK_MSG`, and the four gateguard message builders.

## Dependency Graph

### Foundation Layer (Phase 0)
No dependencies - built first.

- **test_deny_first_line.py**: The fixture test, red against today's messages.

### Core Layer (Phase 1)
- **deny messages**: Depends on [test_deny_first_line.py]. The five hook edits are independent of each other.

### Integration Layer (Phase 2)
- **CHANGELOG**: Depends on [deny messages].

## Implementation Phases

### Phase 0: Foundation
**Goal**: The fixture list pins line 1 of every deny message in scope.

**Tasks**:
- [ ] Add `hooks/tests/test_deny_first_line.py` with `FIXTURES` (the 14 rows in Test Strategy) and `test_deny_line_one_is_recovery_step`. Run each row's hook as a subprocess with `_AUTOPILOT_LOOP` removed from the env and, for gateguard, a fresh temp `GATEGUARD_STATE_DIR` and a unique `session_id`. Read the deny text from stderr on exit 2, and from `hookSpecificOutput.permissionDecisionReason` on stdout for gateguard (exit 0). Assert the verdict and that line 1 equals the row's expected line 1 (no deps) - Acceptance: `python3 -m unittest discover -s hooks/tests -p test_deny_first_line.py` runs all 14 rows; every row fails red against today's messages; the red run is recorded in the task notes.

**Exit Criteria**: The fixture test exists and is red for all 14 rows.

### Phase 1: Core
**Goal**: Every deny message in scope leads with its recovery step.

**Tasks**:
- [ ] prefer_tools: build the two-line message of Feature "prefer_tools recovery line" (depends on: Phase 0) - Acceptance: fixture rows 1-5 green; `hooks/tests/test_prefer_tools.py` passes unmodified.
- [ ] block_poll_loops: replace `MSG` with the new message of Feature "block_poll_loops recovery line" (depends on: Phase 0) - Acceptance: fixture rows 6-7 green; `hooks/tests/test_block_poll_loops.py` passes unmodified.
- [ ] block_working_document_redirects: replace `REDIRECT_MSG` and `TEE_MSG` with the new texts of Feature "block_working_document_redirects recovery line" (depends on: Phase 0) - Acceptance: fixture rows 8-9 green; `hooks/tests/test_block_working_document_redirects.py` passes unmodified.
- [ ] block_force_push: replace `BLOCK_MSG` with the two-line text of Feature "block_force_push recovery line" (depends on: Phase 0) - Acceptance: fixture rows 10-11 green; `hooks/tests/test_block_force_push.py` passes unmodified.
- [ ] gateguard: in all six message texts, set the new first line and replace the last line with the unattended closing line of Feature "gateguard first and closing lines" (depends on: Phase 0) - Acceptance: fixture rows 12-14 green; a new test in `hooks/tests/test_gateguard_fact_force.py` asserts that the last line of each of the six texts equals the closing line; the existing tests in that file pass unmodified.

**Exit Criteria**: All 14 fixture rows green.

### Phase 2: Integration
**Goal**: Release notes name the change.

**Tasks**:
- [ ] Add a CHANGELOG `[Unreleased]` `### Changed` entry prefixed `**aegis**:`: deny messages lead with the recovery step, and gateguard ends with an unattended closing line (depends on: Phase 1) - Acceptance: the entry is present under `[Unreleased]`.

**Exit Criteria**: CHANGELOG updated; `python3 -m unittest discover -s hooks/tests` green.

## Test Strategy

### Critical Scenarios
- **Happy path**: `grep -r foo src` to prefer_tools → Expected: exit 2; line 1 is the `grep` `DENY` text; line 2 starts with "Blocked bash `grep`.".
- **Edge case**: Monitor payload with an `until` loop on a `.output` file → Expected: exit 2; line 1 is the TaskOutput line (same message as Bash).
- **Edge case**: gateguard Edit of a file never Read → Expected: exit 0, deny JSON; the reason starts with `[Fact-Forcing Gate] Present the facts below` and ends with the unattended closing line.
- **Error case**: the same gateguard Edit retried in the same session → Expected: allowed, as today (the message change does not touch the gate state).

**Fixture list** (`FIXTURES`; at least one row per hook). Payloads carry `tool_name` and `tool_input` (`command` for Bash and Monitor, `file_path` for Edit and Write). "Line 1" names the new line 1 of the hook's Feature above.

| # | Hook script | Tool | Command or file | Verdict | Line 1 |
|---|-------------|------|-----------------|---------|--------|
| 1 | `hooks/prefer_tools.py` | Bash | `grep -r foo src` | exit 2 | grep `DENY` text |
| 2 | `hooks/prefer_tools.py` | Bash | `find . -name '*.py'` | exit 2 | find `DENY` text |
| 3 | `hooks/prefer_tools.py` | Bash | `cat README.md` | exit 2 | cat `DENY` text |
| 4 | `hooks/prefer_tools.py` | Bash | `head -n 5 notes.log` | exit 2 | head `DENY` text |
| 5 | `hooks/prefer_tools.py` | Bash | `tail -n 5 notes.log` | exit 2 | tail `DENY` text |
| 6 | `hooks/block_poll_loops.py` | Bash | `while kill -0 1234; do sleep 5; done` | exit 2 | TaskOutput line |
| 7 | `hooks/block_poll_loops.py` | Monitor | `until [ -s /tmp/x/tasks/job.output ]; do sleep 3; done` | exit 2 | TaskOutput line |
| 8 | `hooks/block_working_document_redirects.py` | Bash | `echo x > docs/dev/tmp/notes.md` | exit 2 | Write-tool line |
| 9 | `hooks/block_working_document_redirects.py` | Bash | `echo x \| tee docs/dev/tmp/log.md` | exit 2 | Write-tool line |
| 10 | `hooks/block_force_push.py` | Bash | `git push --force origin master` | exit 2 | `!`-prefix line |
| 11 | `hooks/block_force_push.py` | Bash | `git push origin +master` | exit 2 | `!`-prefix line |
| 12 | `hooks/gateguard_fact_force.py` | Bash | `rm -rf build` | exit 0, deny JSON | gateguard line 1 |
| 13 | `hooks/gateguard_fact_force.py` | Edit | `/proj/mod.py` | exit 0, deny JSON | gateguard line 1 |
| 14 | `hooks/gateguard_fact_force.py` | Write | `/proj/new_mod.py` | exit 0, deny JSON | gateguard line 1 |

## Risks

- **A sibling PRD changes a message first** (00006 edits prefer_tools wording for pipe positions; 00003 adds a loop advisory): Mitigation: each Phase 1 task moves the recovery text that is in the file at execution time; the fixture rows use bare file commands, which 00006 does not change; the fixture test strips `_AUTOPILOT_LOOP` so 00003's loop mode cannot turn a deny into an allow.
- **An existing assertion breaks**: Mitigation: the moved text stays in each message, so the `assertIn` checks in the five hook test files keep passing; a task that must edit an existing assertion is wrong and stops.
- **gateguard skill trigger**: `skills/gateguard/SKILL.md` keys on `[Fact-Forcing Gate]`. Mitigation: line 1 keeps the tag at its start.

## Out of scope

- New hooks; wording already shipped in v0.3.1.
- Rebuilding line 1 from the blocked command's own arguments (for example `grep -r foo src` to `rg -n "foo" src`): line 1 is the recovery text each hook already has.
