# Design: Exempt working docs from the suppression-marker scan

## Architecture fit

Both hooks involved are `PreToolUse` guards that inspect `Edit`/`Write`/`MultiEdit` payloads before the tool runs, reading `tool_input` via `_common.read_input()` and signaling via `lib.hook_flags.emit()` / `_common.allow()`. `gateguard_fact_force.py` already answers "is this a working doc" with a private `_WORKING_DOC_EXTENSIONS` tuple (line 296) used at its own file-type gate (line 496). `block_suppression_markers.py` has no such gate today — it scans every target regardless of extension. This PRD hoists that single existing answer into the shared `hooks/_common.py` module (imported by both hooks already) and adds one gate to `block_suppression_markers.main()`.

## Module placement

- **Edit** `hooks/_common.py`: add `WORKING_DOC_EXTENSIONS = (".md", ".markdown", ".txt", ".rst")` as a new public module-level constant.
- **Edit** `hooks/gateguard_fact_force.py`: replace the line-296 literal assignment with an import-aliased re-export so its existing private name keeps working unchanged: `from _common import WORKING_DOC_EXTENSIONS as _WORKING_DOC_EXTENSIONS`. Delete the old literal assignment at line 296. No other line in that file changes (line 496's `.endswith(_WORKING_DOC_EXTENSIONS)` call site is untouched).
- **Edit** `hooks/block_suppression_markers.py`: import the constant and add one gate in `main()`.
- **Edit** `hooks/tests/test_block_suppression_markers.py`: add the regression test and the matrix tests.
- **Edit** `README.md`: update the hook table row.
- **Edit** `CHANGELOG.md`: add a `### Fixed` entry.

## Interfaces & contracts

- `hooks/_common.py` exports a new constant:
  ```python
  WORKING_DOC_EXTENSIONS = (".md", ".markdown", ".txt", ".rst")
  ```
- `hooks/gateguard_fact_force.py` line 296 changes from
  ```python
  _WORKING_DOC_EXTENSIONS = (".md", ".markdown", ".txt", ".rst")
  ```
  to an import added to the file's existing `from _common import read_input` line (gateguard_fact_force.py:39), widened to also import `WORKING_DOC_EXTENSIONS`:
  ```python
  from _common import WORKING_DOC_EXTENSIONS as _WORKING_DOC_EXTENSIONS
  ```
  Every other reference to `_WORKING_DOC_EXTENSIONS` in that file (including line 496 and the line-484 docstring) is unchanged — the name still exists, it is just imported instead of literal.
- `hooks/block_suppression_markers.py` `main()` gains one check, placed immediately after `ctx = {"tool": tool, "target": target}` (current line 65 — after `target` AND `ctx` both exist, since the gate's `emit()` call needs `ctx`) and before the per-tool `if tool == "Edit":` dispatch (current line 69):
  ```python
  from _common import WORKING_DOC_EXTENSIONS

  if isinstance(target, str) and target and target.lower().endswith(WORKING_DOC_EXTENSIONS):
      emit("allow", "", hook_id=_HOOK_ID, ctx=ctx)
  ```
  (The `from _common import` line is added once at the top of the file alongside the existing `from _common import allow, read_input`, not inline in `main()` — shown inline above only to anchor exactly where the check's logic sits relative to existing lines.) A missing, empty, or non-string `target` falls through to the unchanged scan (conservative default, per PRD Error case). `count_markers()` and `diff_added()` are untouched — their signatures stay `count_markers(text: str) -> dict[str, int]` and `diff_added(old_text: str, new_text: str) -> list[tuple[str, int]]`.
- `emit("allow", "", hook_id=_HOOK_ID, ctx=ctx)` is the exact existing call shape already used at current line 88 and line 91 — the new gate reuses it verbatim, no new signature.

## Data flow

Unchanged shape: `read_input()` → payload dict → `tool`/`inp`/`target` extracted → per-tool diff-based marker scan → `emit("allow"|"block", ...)`. The new gate is a short-circuit inserted between `target` extraction and the per-tool dispatch: when `target` ends in a working-doc extension, call `emit("allow", ...)` and return before any `diff_added()` call runs — the scan itself never executes for a working-doc target, matching the PRD's "the unchanged scan otherwise" framing (features apply only when the gate does NOT allow early).

## Reuse inventory

- `hooks/gateguard_fact_force.py:296` constant and `:496` call site (docstring bullet at `:484`) — the existing extension tuple and its exact use pattern (`str.lower().endswith(tuple)`), reused verbatim as the new shared constant and the new gate's test.
- `hooks/_common.py` — already imported by both hooks (`from _common import allow, read_input`), so adding one constant there requires no new import wiring beyond one more name on the existing `from _common import ...` line.
- `hooks/tests/test_block_suppression_markers.py:21`'s `marker()` helper — reused by the new regression/matrix tests per the PRD's own Risk mitigation (fixture strings must be built via concatenation so the test file's own Write doesn't trip this hook during implementation).
- Greps tried, nothing else found: `rg -n "endswith.*\.md|is_working_doc|WORKING_DOC" hooks/` (only the gateguard hits above); `rg -n "file_path.*endswith|extension" hooks/*.py` (same).

## Alternatives considered

1. **(Chosen) Hoist the tuple into `_common.py`, import-alias it in gateguard, add one gate line in `block_suppression_markers.main()`.** Smallest diff that satisfies "exactly one definition" (PRD Success Metrics). Zero behavior change to gateguard (pure re-export), one new early-return branch in the other hook.
2. **Smallest-diff variant: duplicate the tuple as a new private constant inside `block_suppression_markers.py`, skip the `_common.py` hoist entirely.** Fewer files touched (2 vs 4), but violates the PRD's explicit Success Metric ("exactly one definition, in `_common.py`, imported by both") and would let the two tuples drift in a future edit. Rejected — the PRD pins this contract.
3. **Anchor `SUPPRESSION_PATTERNS` to line starts instead of adding an extension gate.** Explicitly rejected in the PRD body itself (Overview, "Alternative considered and rejected") because real suppressions are mid-line trailing comments; anchoring would miss genuine additions in code while still blocking fenced doc examples that happen to start a line with a marker. Not reconsidered here.

## Risks & edge cases

- **Markers inside doc code fences are never flagged** (PRD Risk, accepted) — a fenced code example inside a `.md` file that itself contains a real suppression-looking string is allowed, same as any other doc prose. No linter runs on `.md`, so nothing is actually suppressed; documented in the README row per Phase 2.
- **gateguard file collision**: PRDs 00004/00007 (done, merged), 00010, and 00011 also touch `gateguard_fact_force.py`. This design's gateguard change is a one-line import-alias swap (delete line 296's literal, add one import line) — the smallest possible collision surface; whichever lands first, the other rebases mechanically.
- **Writing the new tests trips this very hook**: any fixture string containing a literal marker inside the test file itself would block the implementing session's own `Edit`/`Write` to `test_block_suppression_markers.py` (that file is `.py`, not a working doc, so it stays fully scanned). Mitigation (per PRD Risk): build every new fixture via the existing `marker()` concatenation helper, never a literal marker substring.
- **Likely next changes after this PRD**: (1) extending `WORKING_DOC_EXTENSIONS` to cover more prose formats (e.g. `.adoc`) — the single shared constant makes that a one-line change; (2) a similar extension-based exemption for other code-scanning hooks that currently scan unconditionally — this design's pattern (shared constant + early gate before the scan) is directly reusable there. Nothing in this design boxes in either change: the constant is a plain tuple, and the gate is a simple early-return, not a specialized dispatch table.

## Test strategy outline

- **Regression (fail-first)**: an `Edit` payload targeting `notes.md` whose `new_string` names a marker built via `marker()` — run once against pre-fix code to confirm it blocks (exit path = `block`), then again after the fix to confirm it allows.
- **Matrix** (post-fix, all must pass): identical marker-adding content targeting `app.py` still blocks; `NOTES.TXT` (uppercase extension) allows; a `MultiEdit` on `README.markdown` with a marker-naming edit allows; a `Write` payload with no `file_path` key but marker-bearing content still blocks (conservative default).
- **Reuse-pin test**: one new test asserts `gateguard_fact_force._WORKING_DOC_EXTENSIONS is _common.WORKING_DOC_EXTENSIONS` (identity, not just equality) to lock the import-alias reuse rather than a parallel literal drifting back in later.
- **Full suite**: `python -m pytest hooks/tests/ -q` green with zero edits to tests outside `test_block_suppression_markers.py`.

## Review log

- Non-blocker: stale `gateguard_fact_force.py:141` citation in the PRD's own Overview (unrelated line, inside `_is_destructive()`); correct citations (`:296`/`:496`/`:484`) are what the design actually used. No action needed.
- Non-blocker: PRD's `count_markers (:33-41)` / `main (:55-93)` line ranges are stale by ~3 lines vs. the live file (`:36-44` / `:58-100`); the design doc itself cites the live file correctly. No action needed.
- Question: the reuse-pin identity test's home file isn't named, and the `sys.path.insert` it needs isn't mentioned. `test_block_suppression_markers.py` currently only drives the hook via subprocess; the identity test should live there (or a new file) with its own `sys.path.insert(0, hooks_dir)` before `import gateguard_fact_force, _common`, mirroring `test__common.py:7-8`'s existing direct-import pattern.
- Non-blocker: the "no other line in that file changes" claim in Interfaces & contracts is scoped to the gateguard edit (lines 39/296 touched, 496/484 unmodified) but could be misread as a whole-file claim. No rewording required before planning.
dispatch 1 (claude): cardinal-sin 0, blocker 1, non-blocker 2, question 1
dispatch 2: codex unavailable, Claude fallback
dispatch 2 (claude-fallback): cardinal-sin 0, blocker 0, non-blocker 1, question 1
