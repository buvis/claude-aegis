# Exempt the Autopilot Loop from Style Hooks

> Done on 2026-12-14. The loop stalled this PRD at the rework cap (`cap_regression`, batch 202612131348) with its code on master. The open findings were fixed by hand: `docs/dev/project-management/reviews/202612131348-triage.md`. Open question for the owner: QA finding 2 (the `allow` verdict covers the whole command line).
>
> Reversed on 2026-12-20, before a release: the owner decided QA finding 2 ("it must do what is safest and in all cases"). `prefer_tools.py` has no loop exception now, and `_AUTOPILOT_LOOP` changes no verdict (commit `9e8819c`). The text below is history. Record: `docs/dev/project-management/reviews/agoge-2026-12-14-triage.md`.

## Overview

### Problem Statement
On 2026-06-09, inside autopilot sessions alone, aegis hooks blocked the agent ~1,000 times: 619 `prefer_tools.py` denials (bash `grep`/`find`/`cat` and pipe patterns) and 374 gateguard fact-gates. Each denial wastes a full model turn (the blocked call, the apology, the retry) at roughly 100K+ cache-read tokens per turn, and 7% of all autopilot tool calls returned errors. These hooks earn their keep in interactive sessions by training better tool habits — but an unattended loop has no habits to train; it just pays.

Two aggravations from the audit already shipped as fixes: the gateguard scratch-path exemption (v0.2.2) and the `rg` routing in prefer_tools deny messages (v0.3.1). This PRD covers only the loop exemption.

### Target Users
The solo developer whose autopilot quota and wall-clock are spent on style-enforcement retries inside `autoclaude` loops, while keeping full hook protection in interactive sessions.

### Success Metrics
- With `_AUTOPILOT_LOOP` set, every prefer_tools row of `LOOP_FIXTURES` is allowed with one advisory, and every gateguard row is still denied (`test_loop_fixtures_verdicts` passes).
- Interactive behavior (env unset) is byte-identical: same denials, same messages.

## Functional Decomposition

### Capability: Loop-Aware prefer_tools
The hook keeps teaching interactively and stops taxing the loop.

#### Feature: Loop Exemption
- **Description**: When `_AUTOPILOT_LOOP` is set in the hook's environment, `prefer_tools.py` allows the command and surfaces a one-line advisory instead of denying. An empty string counts as set: the test is `"_AUTOPILOT_LOOP" in os.environ`.
- **Inputs**: `os.environ["_AUTOPILOT_LOOP"]` (exported by `autoclaude`, inherited by the claude process and its hooks); the existing match/deny logic.
- **Outputs**: In loop mode, exit 0 with a JSON envelope on stdout: `{"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "allow", "additionalContext": "<one-line advisory>"}}` — plain stdout on exit 0 is NOT shown to the model for PreToolUse, so the advisory must ride `additionalContext`. This envelope is final: implement it as written, with no re-check against hook docs. Interactive mode keeps the unchanged exit-2 denial via `_common.block`.
- **Behavior**: The advisory keeps the nudge visible in transcripts without costing a retry turn. All pattern matching stays identical; only the verdict changes. Note `prefer_tools.py` currently signals only via `_common.allow`/`block` exit codes; loop mode adds the JSON-envelope path alongside.

## Structural Decomposition

### Repository Structure

```
hooks/
├── prefer_tools.py                          # Maps to: Loop Exemption (EDIT)
└── tests/
    ├── test_prefer_tools.py                 # Maps to: Loop Exemption (EDIT/NEW cases)
    └── test_loop_fixtures.py                # Maps to: Loop Exemption, fixture list (NEW)
```

### Module: loop-aware-style
- **Maps to capability**: Loop-Aware prefer_tools
- **Responsibility**: Same matching, mode-dependent verdict.
- **Exports**:
  - `prefer_tools.py` with env-gated verdict
- New symbols: `LOOP_FIXTURES`, `test_loop_fixtures_verdicts`, `_AUTOPILOT_LOOP`, `additionalContext`

## Dependency Graph

### Foundation Layer (Phase 0)
- **loop-aware-style**: No dependencies. A single-file edit, built first.

### Core Layer (Phase 1)
- No core modules; Phase 1 is verification against the in-repo fixture list.

### Integration Layer (Phase 2)
- No integration modules.

## Implementation Phases

### Phase 0: Foundation
**Goal**: prefer_tools behaves per the new contract under test.

**Tasks**:
- [ ] TDD `prefer_tools.py`: env set (an empty string counts as set) -> allow + the `additionalContext` envelope; env unset -> deny unchanged (no deps) - Acceptance: test matrix green; existing tests keep their assertions, and their subprocess env drops `_AUTOPILOT_LOOP` (the loop exports it to the test run too).
- [ ] Add CHANGELOG `[Unreleased]` entry (loop advisory mode is a user-visible behavior change: `### Changed`) (depends on: the TDD task) - Acceptance: entry present, prefixed `**aegis**:`, describing the user-visible effect.

**Exit Criteria**: prefer_tools suite green; all hooks remain Python-only per the cross-platform rule; CHANGELOG updated.

### Phase 1: Core
**Goal**: Proven against the in-repo fixture list.

**Tasks**:
- [ ] Add `hooks/tests/test_loop_fixtures.py` with `LOOP_FIXTURES` (the 14 rows in Test Strategy, built from the hooks' current deny rules) and `test_loop_fixtures_verdicts`. Run each row's hook as a subprocess twice: with `_AUTOPILOT_LOOP=1`, and with `_AUTOPILOT_LOOP` removed from the env. Give gateguard a fresh temp `GATEGUARD_STATE_DIR` and a unique `session_id` per run (depends on: Phase 0) - Acceptance: with the env set, rows 1-11 exit 0 with the `additionalContext` envelope on stdout, and rows 12-14 still return the gateguard deny JSON; with the env removed, rows 1-11 exit 2 and rows 12-14 deny as today.

**Exit Criteria**: Fixture test green; full `hooks/tests/` suite green.

## Test Strategy

### Critical Scenarios
- **Happy path**: loop session runs `grep -r foo src/` -> Expected: allowed, one advisory line, no retry turn.
- **Edge case**: interactive session, same command -> Expected: denied with the same message as today.
- **Edge case**: loop session writes a new repo source file -> Expected: gateguard still gates (no loop exemption for fact-forcing).
- **Error case**: `_AUTOPILOT_LOOP` set to an empty string -> Expected: treated as set; allowed with the advisory, like any other value.

**Fixture list** (`LOOP_FIXTURES`). Rows 1-11 come from prefer_tools' `DENY` table and its pipe, chain, subshell, wrapper and env-assignment rules; rows 12-14 are gateguard denials that stay in loop mode.

| # | Hook script | Tool | Command or file |
|---|-------------|------|-----------------|
| 1 | `hooks/prefer_tools.py` | Bash | `grep -r foo src/` |
| 2 | `hooks/prefer_tools.py` | Bash | `find . -name '*.py'` |
| 3 | `hooks/prefer_tools.py` | Bash | `cat README.md` |
| 4 | `hooks/prefer_tools.py` | Bash | `head -n 5 notes.log` |
| 5 | `hooks/prefer_tools.py` | Bash | `tail -n 5 notes.log` |
| 6 | `hooks/prefer_tools.py` | Bash | `grep foo f \| head` |
| 7 | `hooks/prefer_tools.py` | Bash | `ls && cat f` |
| 8 | `hooks/prefer_tools.py` | Bash | `x=$(cat f)` |
| 9 | `hooks/prefer_tools.py` | Bash | `xargs grep foo` |
| 10 | `hooks/prefer_tools.py` | Bash | `LC_ALL=C grep foo file` |
| 11 | `hooks/prefer_tools.py` | Bash | `sudo cat /etc/hosts` |
| 12 | `hooks/gateguard_fact_force.py` | Bash | `rm -rf build` |
| 13 | `hooks/gateguard_fact_force.py` | Bash | `git reset --hard HEAD~1` |
| 14 | `hooks/gateguard_fact_force.py` | Write | `/proj/new_mod.py` |

## Risks

- **Loop sessions drift into sloppy shell habits**: Mitigation: advisory line keeps the signal in transcripts; gateguard and warden remain fully active; revisit if transcript advisories trend up.
- **Env var not visible to hook process**: Mitigation: verified mechanism — autoclaude exports it and hooks inherit the claude process env (the SKILL's loop-detection check relies on the same fact); Phase 0 test runs the real hook in a subprocess with the env set.
