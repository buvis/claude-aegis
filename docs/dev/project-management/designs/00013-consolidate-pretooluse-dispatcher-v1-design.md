# Design: Consolidate aegis PreToolUse hooks into one dispatcher

## Architecture fit

All nine registered checks are standalone `python3` scripts under `hooks/`, each with a `main()` that reads one JSON payload via `_common.read_input()` (stdin) and signals its decision by raising `SystemExit` — either directly (`_common.allow()`/`_common.block()`, both `NoReturn`, call `sys.exit(0)`/`sys.exit(2)`), via `lib.hook_flags.emit()` (also `NoReturn`, additionally honors `BUVIS_HOOK_DRY_RUN`), `gateguard_fact_force.py`'s `main()` is a third variant that returns `int` but, unlike the name suggests, always `return 0` (`gateguard_fact_force.py:750-756`) — it never signals deny through its return value or an exit code. It signals deny exclusively through the JSON envelope it writes to stdout at exit 0 (`deny()`, `gateguard_fact_force.py:658-665`), which `__main__`'s `sys.exit(main())` then exits as `0` regardless. This third variant is why `_aggregate()`'s JSON-envelope merge (below) carries real decision weight, not just advisory text — a check can "deny" purely through stdout content while exiting 0, so the merge logic's `permissionDecision` handling is load-bearing, not cosmetic. `hooks.json` currently registers each script as its own `command`, so Claude spawns one `python3` process per check per gated tool call (6 on `Bash`, 3 on `Edit|Write|MultiEdit`, 1 already-singular on `Monitor`). This PRD adds one new module, `hooks/dispatch.py`, that becomes the sole command every matcher invokes; it reads the payload once, runs every check registered for that tool in-process, and aggregates their exit codes and output. The individual check scripts keep their existing `main()` bodies and standalone `__main__` entry points completely unchanged — the PRD's own Non-Goal ("mechanical consolidation") and the Checks feature's "keeping its standalone `__main__`" both exclude any behavior-affecting refactor to the 750-line `gateguard_fact_force.main()` or any other check's internals.

## Module placement

- **New file** `hooks/dispatch.py`: the dispatcher — `main()`, `ROUTES`, aggregation/isolation logic, and the generic `run()`-via-capture helper described below.
- **New file** `hooks/tests/test_dispatch.py`: dispatcher unit tests against stub checks (Phase 0) plus parity tests against the real checks (Phase 1).
- **Edit** `hooks/_common.py`: add one new exported helper, `capture_main()` (below) — the mechanism every check's thin `run()` delegates to.
- **Edit** (one line each, additive) `hooks/validate_commit_msg.py`, `hooks/block_working_document_redirects.py`, `hooks/prefer_tools.py`, `hooks/block_poll_loops.py`, `hooks/block_force_push.py`, `hooks/protect_config.py`, `hooks/block_suppression_markers.py`, `hooks/gateguard_fact_force.py`: each gains one `run(payload: dict) -> tuple[int, str, str]` function (see Interfaces below) and its `__main__` guard is rewritten to call it. No other line in any of these eight files changes — `main()`'s body, `SUPPRESSION_PATTERNS`, `_is_destructive()`, every existing helper function, is untouched.
- **Edit** `hooks/hooks.json`: replace the 9 `command` entries across the 3 matchers with 1 `dispatch.py` command per matcher (3 total).
- **Edit** `hooks/tests/test_hooks_json.py`: move its completeness assertion (added by PRD 00005 — every hook script registered in `hooks.json`) onto `dispatch.ROUTES` instead, since after rewiring `hooks.json` only names `dispatch.py`. `dispatch.py` itself must join the test's existing `EXCLUDED_SCRIPTS` set (today just `{"_common.py"}`, `test_hooks_json.py:7`) — the relocated assertion still globs `hooks/*.py` for "every hook script," and `dispatch.py` is not one of its own routed check names, so without the exclusion it would fail its own completeness check.
- **Edit** `CHANGELOG.md`: one `[Unreleased]` `### Changed` entry.

## Interfaces & contracts

**`hooks/_common.py` gains:**

```python
def capture_main(main_func: Callable[[], object], payload: dict[str, Any]) -> tuple[int, str, str]:
    """Run main_func() with stdin fed from payload (JSON-encoded) and stdout/
    stderr captured, returning (exit_code, stdout_text, stderr_text).

    main_func may signal its result either by raising SystemExit (directly,
    via allow()/block(), or via lib.hook_flags.emit()) or by returning an int
    (gateguard_fact_force's pattern). Either path is captured uniformly:
    SystemExit.code wins when raised; main_func's return value is used only
    when it returns an int and no SystemExit was raised; anything else
    (None, no exit) is treated as exit code 0.
    """
```

Implementation shape (for the planner — not verbatim-pinned beyond the signature and the two paragraphs above, since this is new code with no existing contract to preserve):
```python
import contextlib
import io
import json
import sys


def capture_main(main_func, payload: dict) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    old_stdin = sys.stdin
    sys.stdin = io.StringIO(json.dumps(payload))
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                result = main_func()
            except SystemExit as e:
                code = e.code if isinstance(e.code, int) else 0
            else:
                code = result if isinstance(result, int) else 0
    finally:
        sys.stdin = old_stdin
    return code, out.getvalue(), err.getvalue()
```

**Every check script gains, verbatim shape (only the imported `main` reference and module name differ per file):**

```python
def run(payload: dict) -> tuple[int, str, str]:
    return capture_main(main, payload)


if __name__ == "__main__":
    _code, _out, _err = run(read_input())
    if _out:
        sys.stdout.write(_out)
    if _err:
        sys.stderr.write(_err)
    sys.exit(_code)
```

This requires `from _common import capture_main` added to each of the eight scripts' existing `from _common import ...` line (widen it, same pattern as PRD 00012's gateguard import widening), and `import sys` added to any of the eight that does not already import `sys` (`block_suppression_markers.py`, `block_working_document_redirects.py`, `block_poll_loops.py`, `block_force_push.py`, `protect_config.py`, `validate_commit_msg.py` currently lack a top-level `import sys`; `prefer_tools.py` and `gateguard_fact_force.py` already have it).

**`hooks/dispatch.py`:**

```python
ROUTES: dict[str, list[str]] = {
    "Bash": [
        "validate_commit_msg",
        "block_working_document_redirects",
        "prefer_tools",
        "block_poll_loops",
        "block_force_push",
        "gateguard_fact_force",
    ],
    "Edit|Write|MultiEdit": [
        "protect_config",
        "block_suppression_markers",
        "gateguard_fact_force",
    ],
    "Monitor": ["block_poll_loops"],
}


def main() -> int:
    payload = read_input()  # from _common
    tool = payload.get("tool_name", "")
    matcher = _matcher_for_tool(tool)  # maps tool_name -> one of ROUTES' 3 keys, or None
    if matcher is None:
        return 0  # no registered check for this tool: allow
    checks = [importlib.import_module(name) for name in ROUTES[matcher]]
    results = []
    for module in checks:
        try:
            if hasattr(module, "run"):
                results.append(module.run(payload))
            else:
                results.append(_run_subprocess_fallback(module, payload))
        except Exception:
            traceback.print_exc(file=sys.stderr)
            results.append((0, "", ""))  # crash isolation: contributes allow
    return _aggregate(results)
```

`_matcher_for_tool(tool_name)`: `tool_name in {"Edit", "Write", "MultiEdit"}` → `"Edit|Write|MultiEdit"`; `tool_name == "Bash"` → `"Bash"`; `tool_name == "Monitor"` → `"Monitor"`; anything else → `None`. This mirrors today's `hooks.json` matcher strings exactly — the PRD's "routing table... mirrors today's matchers" contract (line 63).

`_aggregate(results: list[tuple[int, str, str]]) -> int`: any `code == 2` makes the final code `2`; that check's stderr text is written verbatim to the process's real stderr (PRD line 81: "message is preserved verbatim"). For stdout: each check's captured stdout is inspected — if it parses as JSON with a top-level `hookSpecificOutput` key (gateguard's envelope shape, confirmed at `gateguard_fact_force.py:659-660`; also produced at exit 0 by `prefer_tools.py:213-225`'s `allow_with_advisory()` loop-mode path), the merge operates on the **inner keys of each check's `hookSpecificOutput` dict**, never on `hookSpecificOutput` itself as one atomic key — treating it as atomic would let two checks' envelopes (e.g. prefer_tools' allow-with-advisory and gateguard's deny, which both run in the `Bash` route) collide on that single key name and silently drop one entirely, which is exactly the failure the PRD's zero-behavior-change metric forbids. **`permissionDecision: "deny"` always wins over `permissionDecision: "allow"` regardless of `ROUTES` order** — a later deny is never shadowed by an earlier allow/advisory envelope, and an earlier deny is never overwritten by a later allow. Among two envelopes agreeing on `permissionDecision`, inner-key collisions follow "earlier (lower-ROUTES-index) check's value is kept, a stderr line names the losing check and the dropped key" (PRD line 83). Non-JSON stdout from any check is concatenated to the process's real stdout in `ROUTES` order. The merged JSON envelope (if any) is written to stdout after the concatenated plain-text stdout. A parity/integration test must cover the overlap case directly: a Bash payload that is simultaneously a loop-mode advisory candidate for `prefer_tools` and destructive for `gateguard_fact_force` — asserting the final decision is `deny`, not `allow`.

**Subprocess fallback** (PRD line 74, "a check without `run()` falls back to subprocess execution"): `_run_subprocess_fallback(module, payload)` runs `python3 <module file path>` with `json.dumps(payload)` piped to stdin, captures its exit code/stdout/stderr via `subprocess.run(..., input=..., capture_output=True, text=True, timeout=<per-check budget>)`, and returns the same `(code, stdout, stderr)` shape `run()` returns — so `_aggregate()` treats both paths identically. This is the Phase 0 safety net exercised by the "run()-less fixture script" acceptance criterion; no shipped check is expected to lack `run()` after Phase 1.

**`hooks/hooks.json`** — each of the three matcher entries' `hooks` array collapses to exactly one entry:
```json
{"type": "command", "command": "python3 ${CLAUDE_PLUGIN_ROOT}/hooks/dispatch.py", "timeout": 5}
```
`timeout` is the max of the folded entries' timeouts per matcher (today every entry is `5`, so this stays `5` on all three; if a future check sets a higher per-check timeout, the matcher's folded `timeout` must be raised to match it, since the dispatcher process is now the only thing `hooks.json` can bound).

## Data flow

Claude invokes `python3 .../dispatch.py` once per gated tool call, piping the same JSON payload it used to pipe to each of the N checks individually. `dispatch.main()` reads it once (`_common.read_input()`), resolves the matcher, imports each routed check module, and calls `module.run(payload)` (or the subprocess fallback) for each — in `ROUTES` order, never short-circuiting, exactly mirroring today's independent-process semantics where Claude runs every registered hook regardless of an earlier one's result. Each `run()` internally re-serializes `payload` to feed the check's own unchanged `read_input()`-based `main()`, so no check's internal logic needs to know it is running in-process rather than standalone. Results aggregate per `_aggregate()` above; the dispatcher process exits with the merged code, having written the merged stdout/stderr to its own real stdout/stderr — which Claude reads exactly as it would have read a single hook's output today.

## Reuse inventory

- `hooks/_common.py`'s `read_input()`/`allow()`/`block()` — reused unchanged by every check's `main()`; `capture_main()` is additive, built on top of these (it does not alter them).
- `hooks/lib/hook_flags.py`'s `emit()`/`is_disabled()` — reused unchanged; `capture_main()`'s `SystemExit` capture handles `emit()`'s `sys.exit()` calls (including its dry-run `sys.exit(0)` path) with no special-casing needed, since `emit()` always raises via `sys.exit`.
- `gateguard_fact_force.py:659-660`'s `hookSpecificOutput` JSON-envelope shape — reused as the exact shape `_aggregate()`'s JSON-merge branch detects and merges; no new envelope format is invented.
- `hooks/tests/test_hooks_json.py` (PRD 00005's completeness rule) — reused by relocating its assertion target from `hooks.json`'s command list to `dispatch.ROUTES`, per PRD Phase 2's explicit instruction; the assertion's *shape* (every hook script in `hooks/` must appear) is unchanged, only what it reads.
- Greps tried, nothing else found: `rg -n "run\(payload|def run\(" hooks/` (no existing `run()` convention to collide with); `rg -n "class.*Dispatch|dispatch" hooks/` (no prior dispatcher code); `rg -n "subprocess.run" hooks/` (none — the fallback path is genuinely new).

## Alternatives considered

1. **(Chosen) Generic `capture_main()` helper in `_common.py`; each check's `run()` is a one-line delegate.** Smallest-diff path to "every script exposes `run()`" without touching any check's internal control flow — `main()`'s body, including every `emit()`/`allow()`/`block()` call site, is byte-identical before and after. Handles both exit conventions in the codebase (`SystemExit`-raising and `gateguard`'s `return int`) with one mechanism.
2. **Refactor each check's `main()` to return `(code, stdout, stderr)` directly instead of calling `sys.exit`/printing, with a thin `__main__` wrapper that does the printing and exiting.** This is the PRD's Checks feature read most literally ("every script... exposes `run(payload) -> tuple`... `__main__` becomes a thin wrapper"), but achieving it would require rewriting every `allow()`/`block()`/`emit()` call site inside eight files — including the 750-line `gateguard_fact_force.main()`, which calls neither helper but has its own scattered `return`/early-exit logic — into non-exiting equivalents. That is a behavior-risking refactor of mature, individually-tested policy logic for a PRD whose Non-Goals explicitly rule out touching policy and whose Success Metric demands provable zero-behavior-change; Alternative 1 reaches the same observable contract (`run()` exists, returns the tuple, `__main__` is thin) without that risk. Rejected as disproportionate to the stated goal.
3. **Smallest-diff variant: skip in-process `run()` entirely; have `dispatch.py` just shell out to each check via `subprocess.run()` in a loop, still spawning N processes but from one parent.** Does not reduce process count (still 6/3 `python3` spawns per call, just nested under one more), so it fails the PRD's core Success Metric ("Python spawns per gated tool call: 1"). Rejected — this is the "smallest diff" option but it does not solve the stated problem.

## Risks & edge cases

- **`capture_main()`'s stdin round-trip must preserve `read_input()`'s edge cases**: `read_input()` returns `{}` on `sys.stdin.isatty()`, empty input, or a JSON parse failure (`_common.py:17-32`). Feeding `json.dumps(payload)` via `io.StringIO` is never a TTY (`StringIO.isatty()` is `False`) and is always valid JSON (payload is already a dict), so the round-trip cannot hit the empty/malformed branches that standalone stdin piping could — this is a *narrowing* of possible inputs, not a behavior change, since the dispatcher already parsed the same bytes successfully to get `payload` in the first place.
- **Crash isolation and `SystemExit` are easy to conflate**: Phase 0's isolation acceptance criterion ("raising stub logged, siblings still run") must except `Exception`, never bare `except:` or `except BaseException`, in `dispatch.main()`'s per-check loop — `capture_main()` itself must let `SystemExit` propagate OUT of its own `try/except SystemExit` (it catches `SystemExit` specifically to extract the code, not to suppress it as a crash) so a check's normal exit path is never misreported as a traceback.
- **`gateguard_fact_force.py` is routed from both matchers** (`Bash` and `Edit|Write|MultiEdit` — confirmed in `hooks.json`'s current two entries). `ROUTES` lists it in both lists; this is intentional and must be preserved, not deduplicated — it is the one module that polices two different matcher families today, and the PRD's parity tests must exercise it under both.
- **Likely next changes after this PRD**: (1) `lib.hook_flags.is_dry_run()`/`is_disabled()` are environment-variable gates evaluated inside each check's unchanged `main()`, so they continue working per-check even after consolidation — a later PRD adding a dispatcher-level kill switch would sit beside this design without conflicting; (2) a future check that wants genuinely different timeout behavior than its matcher siblings would need a per-check timeout inside `dispatch.py` itself (the PRD's current design, correctly, only bounds the whole dispatcher process via `hooks.json`'s single `timeout`) — nothing here blocks adding that later, since `_aggregate()` already iterates checks individually and could carry a per-check deadline.

## Test strategy outline

- **Phase 0 (stub checks, no real check logic)**: `dispatch.main()`'s routing (`Bash` payload runs exactly its 6 routed names; `Monitor` runs only `block_poll_loops`; a `Read` payload — no matcher — runs none), aggregation (one stub exits 2 → final exit 2, message verbatim; a JSON-envelope key conflict emits the stderr warning naming the losing check and key), and isolation (a stub that raises → traceback on stderr, siblings still run, decision reflects only survivors) — all against fixture stub modules, not the real eight checks.
- **Phase 0 fallback**: a fixture script with no `run()` attribute still executes via `_run_subprocess_fallback`, identical exit code/stdout to direct invocation.
- **Phase 1 (parity)**: for each of the eight real checks, feed the same set of recorded payloads (reuse each check's existing test fixtures) to both the subprocess path (`python3 <script> <<< payload`) and `run(payload)`; assert exit code, stdout, and stderr are byte-identical. Existing per-check test suites must stay green with zero skips.
- **Phase 2 (integration)**: `jq '[.hooks.PreToolUse[].hooks[]] | length'` on the rewired `hooks.json` returns `3`; a live pipe of a destructive Bash payload through `dispatch.py` still denies with gateguard's fact list; a `head`-piped payload still denies with `prefer_tools`' message; `test_hooks_json.py`'s relocated completeness assertion passes against `dispatch.ROUTES` with only `dispatch.py` registered in `hooks.json`.

## Review log

- Non-blocker: the stdout-concatenation branch of `_aggregate()` has no real producer among the 8 shipped checks today (only `prefer_tools` and `gateguard_fact_force` ever write stdout, and both write the JSON-envelope shape, not plain text) — Phase 1 parity tests against real checks won't exercise it; Phase 0's stub fixtures are the only coverage until a future plain-text-stdout check is added. No design change needed.
- Question: no two of the 8 checks can currently both deny via JSON envelope simultaneously (only gateguard uses the deny-envelope shape), so the merge's "earlier-wins-with-warning" tie-break for a same-decision inner-key collision has zero real-world coverage today — synthetic stub tests only. Consistent with the already-accepted stdout-concatenation non-blocker above.
- Question: not addressed in Risks — a check denying via exit-2/stderr (e.g. `block_force_push`) co-occurring with another check denying via JSON envelope at exit 0 (`gateguard_fact_force`) in the same route leaves the final exit code 2 while the merged stdout still carries a `permissionDecision: deny` envelope. Not a new regression (equally possible today across independent native hook invocations), but worth one sentence in Risks noting the two channels can coexist intentionally.
- Non-blocker: `capture_main()`'s `SystemExit` handling treats any non-int `e.code` as exit 0; none of the 8 checks ever call `sys.exit()` with a non-int argument today, so this is a latent (not live) trap for a future check that might.
- Non-blocker: `test_hooks_json.py`'s glob compares `hooks/*.py` filenames (with `.py` suffix) while `dispatch.ROUTES` values are bare module names (no suffix) — the relocated assertion needs a `.py`-suffix normalization; not called out explicitly in the design's Phase 2 test-strategy bullet.
dispatch 1 (claude): cardinal-sin 0, blocker 1, non-blocker 2, question 1
dispatch 2: codex unavailable, Claude fallback
dispatch 2 (claude-fallback): cardinal-sin 0, blocker 0, non-blocker 2, question 2
