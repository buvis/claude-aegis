# Design: Add a dry-run and selective-disable harness for Python hooks

## Architecture fit

New shared-helper layer under `hooks/lib/`, sibling to the existing flat
`hooks/_common.py`. Every hook already imports `_common` the same way
(`from _common import allow, block, read_input`), relying on Python
auto-adding the invoked script's own directory (`hooks/`) to `sys.path[0]`
(confirmed from `hooks/tests/test_protect_config.py`: hooks are invoked as
`subprocess.run([sys.executable, str(HOOK)], ...)` with no `cwd=`/`PYTHONPATH`
override, and `hooks.json` registers each as `python3
${CLAUDE_PLUGIN_ROOT}/hooks/<script>.py`). `hooks/lib/hook_flags.py` is
reachable from any hook script as `from lib.hook_flags import ...` because
`hooks/` is already on `sys.path[0]` and `hooks/lib/` is a valid Python 3
implicit namespace package (no `__init__.py` needed, stdlib-only per the
Key Invariants). This is additive: no existing hook's signaling convention
(exit 0 allow / exit 2 block) changes; `emit()` wraps that same convention
behind a env-var gate, matching capsule invariant "Two signaling styles" —
this hook family stays squarely in the exit-code camp, not the JSON-envelope
one gateguard uses.

## Module placement

- **New file**: `hooks/lib/hook_flags.py` — `is_dry_run`, `disabled_hooks`,
  `is_disabled`, `emit`.
- **New file**: `hooks/tests/test_hook_flags.py` — subprocess-free unit tests
  for the four exports (this module has no stdin/payload shape of its own,
  so there is nothing to subprocess against; it is a library, tested the way
  `hooks/tests/test__common.py` already tests `_common.py` — check by reading
  that file's import style before writing this one).
- **Edit** (5 files, Phase 1): `hooks/block_suppression_markers.py`,
  `hooks/protect_config.py`, `hooks/prefer_tools.py`,
  `hooks/block_working_document_redirects.py`, `hooks/validate_commit_msg.py`
  — each adds the `is_disabled` guard as `main()`'s first statement and
  routes every existing `block(...)` call through `emit("block", ..., hook_id=..., ctx=...)`
  instead, and every existing `allow()` exit path through
  `emit("allow", ..., hook_id=..., ctx=...)` (the PRD's Decision gate
  `## Feature: Decision gate` covers both decisions, not only block).
- **Edit**: `README.md` — document `BUVIS_HOOK_DRY_RUN` /
  `BUVIS_DISABLED_HOOKS` and the five adopting hook ids.

Not touched: `hooks/_common.py` (unchanged — `hook_flags.py` is additive,
not a replacement for `allow`/`block`/`read_input`), `hooks/gateguard_fact_force.py`,
`hooks/block_force_push.py`, `hooks/block_poll_loops.py` (PRD Non-Goals: only
the five named hooks adopt this round; gateguard explicitly opts out and
keeps `/warden:yolo`).

## Interfaces & contracts

### `hooks/lib/hook_flags.py`

```python
"""Shared dry-run / selective-disable gate for aegis Python hooks.

Two env vars, read fresh on every call (no caching - a hook process is
short-lived, so there is nothing to invalidate):
  BUVIS_HOOK_DRY_RUN     - any non-empty value means dry-run.
  BUVIS_DISABLED_HOOKS   - comma-separated hook ids (script stems) to
                           pass through without running their logic.

Adoption per hook:
  if is_disabled("<stem>"):
      allow()
  ... existing logic ...
  emit("block", reason, hook_id="<stem>", ctx={"tool": ..., "target": ...})
  # or, at the hook's final allow:
  emit("allow", "", hook_id="<stem>", ctx={"tool": ..., "target": ...})

Stdlib only, Python 3.10+.
"""

import os
import sys
from typing import NoReturn

BUVIS_HOOK_DRY_RUN = "BUVIS_HOOK_DRY_RUN"
BUVIS_DISABLED_HOOKS = "BUVIS_DISABLED_HOOKS"


def is_dry_run() -> bool:
    return bool(os.environ.get(BUVIS_HOOK_DRY_RUN, "").strip())


def disabled_hooks() -> set[str]:
    raw = os.environ.get(BUVIS_DISABLED_HOOKS, "")
    return {h.strip() for h in raw.split(",") if h.strip()}


def is_disabled(hook_id: str) -> bool:
    if hook_id in disabled_hooks():
        print(f"[HookDisabled] {hook_id} is disabled via BUVIS_DISABLED_HOOKS", file=sys.stderr)
        return True
    return False


def emit(decision: str, reason: str, *, hook_id: str, ctx: dict) -> NoReturn:
    tool = ctx.get("tool", "")
    target = ctx.get("target", "")
    if is_dry_run():
        print(
            f"[DryRun] {hook_id} would {decision}: {reason} (tool={tool}, target={target})",
            file=sys.stderr,
        )
        sys.exit(0)
    if decision == "block":
        print(reason, file=sys.stderr)
        sys.exit(2)
    sys.exit(0)


if __name__ == "__main__":  # pragma: no cover - library module
    pass
```

### Contract summary (for `plan-tasks` / tests)

- `is_dry_run() -> bool` — `BUVIS_HOOK_DRY_RUN` truthy (non-empty after
  `.strip()`) means dry-run; absent/empty → `False`. No side effects.
- `disabled_hooks() -> set[str]` — parses `BUVIS_DISABLED_HOOKS` as a
  comma-separated list of hook ids, stripped of surrounding whitespace,
  empty entries dropped. Absent/empty env var → empty set. No side effects.
- `is_disabled(hook_id: str) -> bool` — `hook_id in disabled_hooks()`. When
  `True`, writes exactly one stderr line `[HookDisabled] <hook_id> is
  disabled via BUVIS_DISABLED_HOOKS` **every time it is called and returns
  True** (the PRD's own acceptance: "writes one stderr warning naming the
  `hook_id` each time it returns True"). When `False`, no output.
- `emit(decision: str, reason: str, *, hook_id: str, ctx: dict) -> NoReturn`
  — `decision` is `"block"` or `"allow"` (no `"ask"` support, per the PRD's
  explicit Non-Goal-adjacent scope note: "no hook emits `ask` today"). `ctx`
  is `{"tool": str, "target": str}` where `tool` = payload `tool_name` and
  `target` = `tool_input.file_path` (Edit/Write/MultiEdit) or
  `tool_input.command` (Bash), empty string when absent — **the calling
  hook computes `ctx`, not `emit()`** (each hook already has its own
  `tool_input` extraction).
  - Dry-run (checked first, regardless of `decision`): stderr
    `[DryRun] <hook_id> would <decision>: <reason> (tool=<tool>, target=<target>)`,
    exit 0 — no block, no side effects, even when `decision == "block"`.
  - Not dry-run, `decision == "block"`: `reason` to stderr, exit 2 (same as
    today's `_common.block`).
  - Not dry-run, `decision == "allow"`: exit 0, no stderr (same as today's
    `_common.allow`; `reason` is accepted but unused on this path, kept in
    the signature for symmetry with the dry-run preview, which does print it
    — an allow path typically passes `reason=""`).
- Env var names: `BUVIS_HOOK_DRY_RUN`, `BUVIS_DISABLED_HOOKS` — both
  module-level string constants, exported for tests to reference instead of
  hardcoding the literal.
- **`hook_id` is the script stem** — e.g. `prefer_tools` for
  `hooks/prefer_tools.py` (each hook hardcodes its own id as a string
  literal at its `is_disabled(...)` call site and its `emit(..., hook_id=...)`
  calls; `hook_flags.py` does not derive it from `sys.argv[0]` — the PRD's
  "Hook adoption" feature describes `hook_id` as the capability each hook
  supplies, not one `hook_flags` infers).

### Per-hook adoption shape (identical across all five; verbatim pattern)

```python
from lib.hook_flags import emit, is_disabled

def main() -> None:
    if is_disabled("<stem>"):
        allow()
    data = read_input()
    tool = data.get("tool_name", "")
    ... existing extraction and decision logic, unchanged ...
    # at EVERY existing block(...) call site, not only the last one:
    emit("block", "<same reason text>", hook_id="<stem>", ctx={"tool": tool, "target": target})
    # at EVERY existing allow() exit point, not only the final one:
    emit("allow", "", hook_id="<stem>", ctx={"tool": tool, "target": target})
```

**`tool` is new code in 4 of the 5 hooks, `target` is reused.** Checked
against the real files: only `block_suppression_markers.py` (as `tool`, its
own existing local) already reads `tool_name` from the payload today;
`protect_config.py`, `prefer_tools.py`, `validate_commit_msg.py`, and
`block_working_document_redirects.py` never read `tool_name` — they are
single-purpose hooks (three Bash-command-pattern hooks, one Edit-only hook)
that never branched on it. Adding `tool = data.get("tool_name", "")` (or,
for the three Bash-only hooks, the literal `"Bash"` — **use the live
`data.get("tool_name", "")` read for all five, including the Bash-only
ones, for uniformity and because `hooks.json`'s `Bash` matcher could in
principle route a non-`Bash` tool_name in a future registration**) is new
code added as part of this task, not reuse of something those four hooks
already compute. `target` (`file_path` for Edit/Write/MultiEdit,
`command` for Bash) IS already extracted by every one of the five hooks
today under its own existing variable name; each task maps that existing
variable into `ctx["target"]` without a new extraction.

**Every post-`read_input()` exit point is in scope, not just the hook's
final one.** `protect_config.py` has three `allow()` exits (no `file_path`,
version-pin-only edit, fallthrough) and one `block()`;
`block_suppression_markers.py` has early `allow()`s for an unmatched tool
and for "no additions found" before its one `block()`. Every one of these
routes through `emit(...)` after adoption — the only `allow()` call that
stays a plain `_common.allow()` (not `emit()`) is the pre-`read_input()`
`is_disabled` guard, because at that point stdin has not been read and
there is no `ctx` to compute yet.

`is_disabled` is called **before** `read_input()` — the PRD's Decision gate
section is explicit: "each hook calls `is_disabled(hook_id)` at the top of
`main()`, before it reads stdin or runs its logic" — so that one `allow()`
fires without ever touching stdin. `_common.block` is no longer called
directly by any adopting hook after this task (every block site becomes
`emit("block", ...)`); `_common.allow` is still imported and used for
exactly the one pre-`read_input()` early-return described above.

**`prefer_tools.py`'s `allow_with_advisory()` exit is explicitly OUT of
scope and stays untouched.** `prefer_tools.py` has a third, distinct exit
shape this PRD does not generalize: `allow_with_advisory(advisory: str)`
(called as `allow_with_advisory(_loop_advisory(first))` when
`_AUTOPILOT_LOOP` is set) prints a `hookSpecificOutput`/`additionalContext`
JSON envelope to stdout and exits 0 — PRD 00003's loop-mode advisory
signaling shape, unrelated to the exit-code block/allow convention `emit()`
wraps. `emit()`'s `allow` branch is a bare `sys.exit(0)` with no way to
carry that JSON payload; routing this call site through `emit()` would
silently drop the advisory output, a real regression in an existing
feature that has nothing to do with this PRD's two new env vars, and would
violate this PRD's own "zero behavior change in the default (no-flag)
case" criterion by changing loop-mode behavior in the no-flag case. Only
`prefer_tools.py`'s `block(...)` call site(s) and its plain `allow()`
call site(s) adopt `emit()`; `allow_with_advisory(...)` is left exactly as
it is today.

**`hook_id` is a module-level constant, not a repeated literal.** Each
adopting hook defines `_HOOK_ID = "<stem>"` once near its top (e.g.
`_HOOK_ID = "protect_config"`) and every `is_disabled(_HOOK_ID)` /
`emit(..., hook_id=_HOOK_ID, ...)` call site references that constant —
never a hand-typed string literal repeated at each of a hook's several
exit points (`protect_config.py` alone has 4: 1 block + 3 allow). This
closes the drift risk of one call site's literal diverging from the
others (e.g. a typo making only that one exit point invisible to
`BUVIS_DISABLED_HOOKS`).

## Data flow

1. Claude Code's PreToolUse dispatcher invokes each adopting hook as a
   subprocess, piping the tool-call JSON payload to stdin (unchanged).
2. **Before** stdin is read: `main()` calls `is_disabled(hook_id)`. If true,
   the stderr warning is printed and `allow()` exits 0 immediately — the
   hook's own logic and `read_input()` never run.
3. If not disabled, the hook reads stdin and runs its existing decision
   logic exactly as today, up to its point of calling what used to be
   `block(reason)` or `allow()`.
4. At each such point, the hook now computes `ctx = {"tool": ..., "target": ...}`
   — `target` reused from that hook's existing `file_path`/`command`
   extraction, `tool` newly read as `data.get("tool_name", "")` in 4 of the
   5 hooks (already a local only in `block_suppression_markers.py`) — and
   calls `emit(decision, reason, hook_id=hook_id, ctx=ctx)` instead.
5. `emit()` checks `is_dry_run()` first: if set, it prints the `[DryRun]`
   preview and exits 0 regardless of `decision` — the tool call is never
   blocked under dry-run, by construction.
6. If not dry-run, `emit()` falls through to the real effect: `block`
   reproduces today's `_common.block` behavior (stderr + exit 2); `allow`
   reproduces today's `_common.allow` (exit 0, silent).
7. With neither env var set, steps 2 and 5 are no-ops, so behavior is
   byte-identical to pre-adoption (PRD Exit Criteria: "zero behavior change
   in the default (no-flag) case").

## Reuse inventory

- `hooks/_common.py` (`read_input`, `allow`, `block`) — reused as-is by
  every adopting hook; `hook_flags.py` does not reimplement stdin parsing,
  it only adds the env-var gate around the existing exit-code convention.
  `emit()`'s block/allow branches are a deliberate near-duplicate of
  `_common.block`/`_common.allow` (same two lines each) rather than calling
  them, because `emit()` needs to intercept the decision *before* it reaches
  those functions (dry-run must short-circuit first) — wrapping instead of
  reimplementing would mean `_common.block`/`allow` need a dry-run-aware
  variant too, which would change `_common.py`'s contract for every other
  hook that doesn't adopt `hook_flags` yet.
- `hooks/block_suppression_markers.py`, `hooks/protect_config.py`,
  `hooks/prefer_tools.py`, `hooks/block_working_document_redirects.py`,
  `hooks/validate_commit_msg.py` — each hook's own existing decision logic
  is reused unchanged; only the exit points (`block(...)`/`allow()` calls)
  are rewired to `emit(...)`/kept as `allow()` for the pre-stdin disabled
  check.
- Greps tried (synonym sweep — `~/.claude/rules-library/rationalizations.md`
  has no hook-flag-specific synonym set, so domain terms were used
  directly):
  - `rg -n "hook_id|hook_flags|DRY_RUN|DISABLED_HOOKS|emit\(" hooks/` → no
    hits anywhere in the repo; confirms no prior partial implementation to
    reuse or conflict with.
  - `rg -n "os.environ|getenv" hooks/` → hits in `gateguard_fact_force.py`
    (its own, unrelated env vars: `GATEGUARD_STATE_DIR`,
    `GATEGUARD_BASH_EXTRA_DESTRUCTIVE`, `GATEGUARD_EXEMPT_GLOBS`,
    `CLAUDE_SESSION_ID`, `CLAUDE_TRANSCRIPT_PATH`, `CLAUDE_PROJECT_DIR`) and
    `prefer_tools.py` (`_AUTOPILOT_LOOP_ENV`, its own loop-mode flag,
    unrelated to this PRD's two new vars) plus a few test files excluding
    `_AUTOPILOT_LOOP`/session env vars from subprocess fixtures. Confirmed
    the search syntax works (real hits returned); no existing generic
    env-var-flag helper exists to reuse.
  - Confirmed `hooks/tests/test_protect_config.py`'s subprocess invocation
    pattern (`subprocess.run([sys.executable, str(HOOK)], ...)`, no
    `cwd`/`PYTHONPATH` override) to verify `hooks/lib/hook_flags.py` is
    reachable via `from lib.hook_flags import ...` from any hook script
    without an `__init__.py` (Python 3 implicit namespace packages).

## Alternatives considered

1. **Smallest-diff: per-hook env-var checks, no shared module.** Each of
   the five hooks grows its own `if os.environ.get("BUVIS_DISABLED_HOOKS", "")...`
   and its own dry-run branch inline. Rejected: the PRD explicitly wants
   "One shared `hook_flags.py`" so the two env vars and their semantics live
   in exactly one place (discoverable, testable once); five independent
   copies would drift (already a pattern this repo avoids —
   `BLOCKED_RANGES`-style single-constant centralization is the house
   style per PRD 00008's own design). The extra size of the chosen design
   over this buys: one tested implementation instead of five, and a single
   place to extend if a sixth hook adopts it later.
2. **Chosen: shared `hooks/lib/hook_flags.py`**, adopted via the
   `is_disabled()` guard + `emit()` wrapper pattern above. Matches the PRD's
   explicit module/export list exactly, keeps every adopting hook's own
   decision logic untouched (only the exit points move), and the "disabled"
   check running before `read_input()` gives a real performance/safety
   property (a disabled hook never parses untrusted stdin).
3. **A profile system (`minimal`/`standard`/`strict` tiers).** PRD
   Non-Goal, explicitly YAGNI for one user. Not pursued.
4. **Have `emit()` call into `_common.block`/`_common.allow` internally**
   instead of duplicating their two-line bodies. Considered and rejected
   (see Reuse inventory above): would require `_common.py` to grow
   dry-run-awareness for every caller, including hooks that never adopt
   `hook_flags`, widening `_common.py`'s contract for no benefit to
   non-adopting hooks. Keeping the two tiny duplicated branches in
   `emit()` itself is the smaller, more isolated change.

## Risks & edge cases

- **Partial coverage reads as full** (PRD risk): only the five named hooks
  honor the flags in this round; `gateguard_fact_force.py`,
  `block_force_push.py`, and `block_poll_loops.py` do not. Mitigated as the
  PRD states: `emit()` adoption is the coverage unit, and the README's
  hook-id list is the authoritative "who honors this" answer — Task 4
  (Phase 2) exists specifically to keep that list from drifting silently.
- **Disable footgun** (PRD risk): `is_disabled()`'s unconditional stderr
  warning on every disabled-hook invocation is the mitigation; this design
  adds no further guard (e.g. no "only warn once per session" dedup) because
  the PRD explicitly wants it loud on **every** run, not just the first.
- **Stray flag leaks enforcement off** (PRD risk): mitigated by the loud
  per-run warning plus documentation (Task 4) that these are debug-only,
  per-invocation flags, not shell-profile exports. No code-level guard (e.g.
  a TTL) is added — the PRD's own Risks section accepts stderr-visibility as
  sufficient mitigation for a single-user setup.
- **Likely next changes after this PRD**:
  1. A sixth (or later) hook adopting `hook_flags` — the module placement
     already generalizes (any `~/.claude` Python hook can import it per the
     PRD header note "the shared helper is usable by any `~/.claude` Python
     hook"), so this is a zero-redesign addition.
  2. `gateguard_fact_force.py` adopting dry-run someday despite today's
     Non-Goal — its JSON-envelope signaling style (not exit-code) would need
     `emit()` to grow a third decision shape or gateguard to keep its own
     wrapper; nothing here forecloses either path, but `emit()`'s current
     `block`/`allow`-only contract would need deliberate extension, not a
     silent reuse.
  3. An `ask` decision if some future hook needs one — the PRD explicitly
     scopes `emit()` to `block`/`allow` only ("no hook emits `ask` today, so
     `ask` is not supported"); adding it later is an explicit signature
     change to `emit()`, not something this design's current two-decision
     dispatch (`if decision == "block": ... else: sys.exit(0)`) absorbs for
     free — a future `ask` value today falls through to the `allow` branch,
     which would be silently wrong, so that fall-through is the one thing a
     future change must not leave as-is.
- Nothing in this design boxes in changes 1 or 2; change 3 is flagged above
  as the one sharp edge a future reader must deliberately revisit.

## Test strategy outline

Mirrors the PRD's own Test Strategy; `hooks/tests/test_hook_flags.py`
following the convention of `hooks/tests/test__common.py` (a direct-import
unit-test file for a library module with no stdin/payload shape of its own —
confirm that file's exact import approach before writing this one, since
`hook_flags.py` is reachable as `from lib.hook_flags import ...` once
`hooks/` is on `sys.path`, same as `_common` is):

- **Dry-run**: `emit("block", "would block", hook_id="x", ctx={"tool": "Bash", "target": "rm -rf"})`
  under `BUVIS_HOOK_DRY_RUN=1` → `SystemExit` with code 0; captured stderr
  contains `[DryRun] x would block: would block (tool=Bash, target=rm -rf)`.
- **Disabled**: `is_disabled("prefer_tools")` under
  `BUVIS_DISABLED_HOOKS=prefer_tools` → returns `True`, stderr contains
  exactly one line naming `prefer_tools`; called again in the same test →
  warns again (every call, not just the first).
- **Normal**: neither var set → `emit("block", ...)` raises `SystemExit(2)`
  with `reason` on stderr; `emit("allow", "", ...)` raises `SystemExit(0)`
  with no stderr; `is_disabled(...)` returns `False` with no stderr.
- **Unknown id in disabled list**: `BUVIS_DISABLED_HOOKS=some_other_hook` →
  `is_disabled("prefer_tools")` returns `False`.
- **Preview content**: assert the `[DryRun]` line contains `hook_id`, the
  decision word, `ctx["tool"]`, and `ctx["target"]` verbatim.
- **Per-adopting-hook regression** (existing `hooks/tests/test_*.py` files
  for the five hooks): with neither env var set, every existing test in
  `test_block_suppression_markers.py`, `test_protect_config.py`,
  `test_prefer_tools.py`, `test_block_working_document_redirects.py`,
  `test_validate_commit_msg.py` must stay green unmodified (PRD Phase 1
  Exit Criteria: "zero behavior change in the default (no-flag) case") —
  this is the acceptance test for adoption, not new test code.
- **New per-hook disable test** (one new case per adopting hook, added to
  its existing test file): `BUVIS_DISABLED_HOOKS=<stem>` on a payload that
  hook would otherwise block → exit 0 with the `[HookDisabled]` warning on
  stderr; the other four hooks, same env var set, still block their own
  otherwise-blocked payloads unaffected.

Exit criteria: `python -m pytest hooks/tests/ -q` green (full suite).

## Review log

- blocker (fixed): the verbatim adoption pattern used an undefined `tool_name` local for 4 of 5 hooks and didn't say whether every allow() exit (not just the final one) must route through `emit`; fixed in `## Interfaces & contracts`'s per-hook adoption shape and `## Data flow` step 4.
- non-blocker: the design originally overstated reuse of existing `ctx` extraction (only `target` is reused; `tool` is new code in 4/5 hooks) — corrected in the same edit.
- non-blocker: Bash-only hooks (`validate_commit_msg.py`, `block_working_document_redirects.py`, `prefer_tools.py`) had no stated source for `ctx["tool"]` — resolved: read `data.get("tool_name", "")` live in all five hooks for uniformity.
- question: whether `hooks/lib/` resolves as an implicit namespace package for `hooks/tests/test_hook_flags.py`'s own import (not just for the five adopting hook scripts) is asserted by analogy to `test__common.py`'s `sys.path.insert` idiom, not demonstrated directly — left for the implementor to confirm at Phase 0 (low risk; same mechanism, no reason to expect it differs).
- dispatch 1 (claude): cardinal-sin 0, blocker 1, non-blocker 2, question 2
- blocker (fixed): `prefer_tools.py`'s `allow_with_advisory()` exit (PRD 00003's loop-mode JSON advisory, unrelated to block/allow) was not accounted for; routing it through `emit()` would have silently dropped the advisory payload. Fixed: `## Interfaces & contracts` now says it stays untouched.
- non-blocker: hand-typed `hook_id` string literals repeated at every one of a hook's call sites invite drift (a typo making only that exit point invisible to `BUVIS_DISABLED_HOOKS`). Fixed alongside the blocker above: each hook defines one `_HOOK_ID` module constant.
- question: `BUVIS_HOOK_DRY_RUN=0` / `=false` both enable dry-run (non-empty after `.strip()`), matching the PRD's literal "any non-empty value" wording but a real footgun against shell convention — intentional per the PRD text; the README (Phase 2 task) should warn about it explicitly.
- question: `emit()`'s dry-run preview renders a double space (`would allow:  (tool=...`) when `reason=""` (the allow-path convention this design recommends) — cosmetic, not caught by the planned substring-only preview-content test; left as an implementor judgment call, not worth a contract change.
- dispatch 2 (claude-fallback): cardinal-sin 0, blocker 1, non-blocker 1, question 2 (codex unavailable: sandbox_apply denied local file reads, repo URL unreachable — Claude fallback used)
- non-blocker: the `target` extraction claim ("already extracted by every one of the five hooks") is false for `block_suppression_markers.py`'s Edit/MultiEdit branches, which never read `file_path` today — a one-line new extraction there, not reuse. Narrow reading only; not fixed (non-blocking).
- dispatch 3 (claude-fallback, verification): cardinal-sin 0, blocker 0, non-blocker 1, question 0 — verdict: both blockers closed (codex unavailable: sandbox_apply denied local file reads, repo URL unreachable — Claude fallback used)
