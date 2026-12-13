# Add A Dry-Run And Selective-Disable Harness For Python Hooks

> Source: ECC catchup 2026-06-19. Adapts ECC's `scripts/lib/hook-flags.js` (`ECC_DRY_RUN`, `ECC_DISABLED_HOOKS`, profiles) to the Python-hook rule.
> Target repo: **aegis** plugin (owns most of the user's Python hooks); the shared helper is usable by any `~/.claude` Python hook.

## Overview

### Problem Statement
The user runs many Python hooks across plugins (aegis: `block_suppression_markers`, `protect_config`, `prefer_tools`, `block_working_document_redirects`, `validate_commit_msg`; plus global `~/.claude/hooks`). There is no way to (a) see what a hook **would** decide for a given tool call without it actually blocking, or (b) temporarily disable one misbehaving hook without editing `settings.json` and reloading. `/warden:yolo` bypasses warden only. Debugging a hook today means editing it or `settings.json`, triggering it live, and reverting - slow and error-prone for a hook-heavy setup.

ECC solved this with a JS dispatcher; the Python equivalent is a tiny shared module each hook imports, gating the existing exit-2-block convention behind two env vars.

### Target Users
The maintainer debugging or iterating on hooks. (Hooks must be Python per the global rule - see `~/.claude/CLAUDE.md` and `feedback_hooks_python_only`.)

### Success Metrics
- `BUVIS_HOOK_DRY_RUN=1` makes any adopting hook print `[DryRun] <hook_id> would <decision>: <reason> (tool=…, target=…)` to stderr and exit 0 - no block, no side effects.
- `BUVIS_DISABLED_HOOKS=prefer_tools,protect_config` makes the named hooks pass through (exit 0) without running their logic. A hook id is the script stem.
- One shared `hook_flags.py`; each aegis hook adopts it with an import, an `is_disabled(hook_id)` guard at the top of `main()`, and `emit()` at its block point; behavior is unchanged when neither env var is set.
- A self-check covers the dry-run, disabled, and normal paths.

### Non-Goals
- Third-party hooks (`context-mode`) and the TypeScript `warden` binary will not adopt this helper. Warden keeps its own `/warden:yolo`. Coverage = the set of hooks that adopt `emit()`.
- A profile system (`minimal`/`standard`/`strict`). YAGNI for one user; add later only if hook tiers become real.

## Functional Decomposition

### Capability: Hook execution control
Intercept a hook's decision before it takes effect.

#### Feature: Flag reader
- **Description**: Shared helpers for the two env vars.
- **Inputs**: env (`BUVIS_HOOK_DRY_RUN`, `BUVIS_DISABLED_HOOKS`).
- **Outputs**: `is_dry_run() -> bool`, `disabled_hooks() -> set[str]`, `is_disabled(hook_id) -> bool`.
- **Behavior**: env reads; empty/absent → falsey. `is_disabled(hook_id)` also writes one stderr warning naming the `hook_id` each time it returns True; `is_dry_run` and `disabled_hooks` have no side effects.

#### Feature: Decision gate
- **Description**: `emit(decision, reason, *, hook_id, ctx)` - the single exit point hooks call instead of exiting 2 directly.
- **Inputs**: decision `block` or `allow` (no hook emits `ask` today, so `ask` is not supported); reason; `hook_id` = the script stem (for example `prefer_tools`); `ctx = {"tool": str, "target": str}`, where `tool` is the payload `tool_name` and `target` is `tool_input.file_path` for Edit/Write/MultiEdit or `tool_input.command` for Bash (empty string when absent).
- **Outputs**: under dry-run → stderr preview + `exit 0`; else → the real effect (`block`: reason on stderr + `exit 2`; `allow`: `exit 0`).
- **Behavior**: centralizes the exit-2-block convention (consistent with `reference_hook_permission_decision`: prefer exit-2 block) so dry-run can intercept one place. The disabled check is not in `emit()`: each hook calls `is_disabled(hook_id)` at the top of `main()`, before it reads stdin or runs its logic.

#### Feature: Hook adoption
- **Description**: Each aegis hook guards `main()` with `is_disabled(hook_id)`, computes its decision, then routes the block through `emit(...)` with `hook_id` = its script stem.
- **Inputs**: existing per-hook logic.
- **Outputs**: identical blocking behavior with neither env var set.
- **Behavior**: per hook: import; `if is_disabled("<stem>"): allow()` as the first statement of `main()`; derive `ctx`; call `emit`.

## Structural Decomposition

### Repository Structure (aegis repo)

```
hooks/
├── lib/
│   └── hook_flags.py         # NEW: readers + emit()
├── block_suppression_markers.py   # adopt emit()
├── protect_config.py              # adopt emit()
├── prefer_tools.py                # adopt emit()
├── block_working_document_redirects.py  # adopt emit()
├── validate_commit_msg.py         # adopt emit()
└── tests/
    └── test_hook_flags.py    # dry-run / disabled / normal
```

### Module: hook_flags
- **Maps to capability**: Hook execution control.
- **Responsibility**: Read flags; gate the block decision; format the dry-run preview.
- **Exports**: `is_dry_run`, `disabled_hooks`, `is_disabled`, `emit`.
- New symbols: `emit`, `is_dry_run`, `disabled_hooks`, `is_disabled`, `BUVIS_HOOK_DRY_RUN`, `BUVIS_DISABLED_HOOKS`, `hooks/lib/hook_flags.py`, `hook_flags`, `hook_id`, `ctx`

## Dependency Graph

### Foundation Layer (Phase 0)
- **hook_flags + tests**: No dependencies. Helper + self-check.

### Core Layer (Phase 1)
- **aegis hooks**: Depend on [hook_flags]. Adopt `emit()` at each block point.

### Integration Layer (Phase 2)
- **docs**: Depend on [aegis hooks]. README documents the two env vars and which hooks honor them.

## Implementation Phases

### Phase 0: Foundation
**Goal**: The helper exists and is proven.

**Tasks**:
- [ ] Write `hooks/lib/hook_flags.py` with `is_dry_run`, `disabled_hooks`, `is_disabled`, `emit` (no deps) - Acceptance: `emit('block', …)` exits 2 normally; exits 0 with a preview under `BUVIS_HOOK_DRY_RUN=1`; `is_disabled('prefer_tools')` returns True and writes one stderr warning naming `prefer_tools` under `BUVIS_DISABLED_HOOKS=prefer_tools`, and returns False with no output otherwise.
- [ ] `test_hook_flags.py` covering all three paths (depends on: helper) - Acceptance: tests green (no framework beyond the repo's existing test runner).

**Exit Criteria**: Helper + self-check green.

### Phase 1: Core
**Goal**: aegis hooks route blocks through `emit()`.

**Tasks**:
- [ ] Adopt `hook_flags` in each of the five aegis hooks: `hook_id` = the script stem, an `is_disabled(hook_id)` guard as the first statement of `main()`, and `emit()` at each block point (depends on: Phase 0) - Acceptance: with neither env var set, each hook blocks exactly as before (existing hook behavior tests green); `BUVIS_DISABLED_HOOKS=<stem>` makes that one exit 0 with the warning on a payload it would block, and the other four still block.

**Exit Criteria**: All aegis hooks honor both flags; zero behavior change in the default (no-flag) case.

### Phase 2: Integration
**Goal**: Make the controls discoverable.

**Tasks**:
- [ ] Document `BUVIS_HOOK_DRY_RUN` and `BUVIS_DISABLED_HOOKS` in the aegis README, listing the hook ids that honor them (depends on: Phase 1) - Acceptance: README lists every adopting hook id.

**Exit Criteria**: Env vars documented with the authoritative hook-id list.

## Test Strategy

### Critical Scenarios
- **Dry-run**: a hook that would block → with `BUVIS_HOOK_DRY_RUN=1` exits 0, prints `[DryRun] … would block: …`, the tool call is not blocked.
- **Disabled**: `BUVIS_DISABLED_HOOKS=<stem>` → the `is_disabled` guard at the top of that hook's `main()` returns True, so the hook exits 0 before it reads stdin or runs its logic, and warns on stderr.
- **Normal**: neither var set → blocks as before (exit 2).
- **Preview content**: includes `hook_id` (the script stem), decision, `ctx["tool"]`, and `ctx["target"]`.
- **Unknown id in disabled list**: ignored; other hooks unaffected.

## Risks

- **Partial coverage reads as full**: only adopting hooks honor the flags; a non-adopting hook still fires under dry-run. Mitigation: `emit()` adoption is the coverage unit; README lists adopters; never claim global dry-run.
- **Disable footgun**: disabling `protect_config` or `prefer_tools` silently weakens safety. Mitigation: `is_disabled()` prints a stderr warning on **every** disabled-hook run.
- **Stray flag leaks enforcement off**: a lingering `BUVIS_HOOK_DRY_RUN=1` disables blocking everywhere. Mitigation: loud per-run stderr warning; document as a debug-only, per-invocation flag (do not export in a shell profile).
