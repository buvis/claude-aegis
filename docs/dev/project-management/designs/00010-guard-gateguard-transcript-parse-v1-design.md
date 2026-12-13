# Design: Guard gateguard transcript parsing

## Architecture fit

`hooks/gateguard_fact_force.py` is a single self-contained PreToolUse hook
script (no package, no imports from other hooks) registered in
`hooks/hooks.json`. It is the one hook in the repo that signals via a
structured JSON envelope on stdout instead of exit-code allow/deny, and it is
documented as fail-open everywhere (`docs/dev/project-management/meta/project-capsule.md` §
Key Invariants: "Hooks are fail-open... gateguard additionally fails open on
malformed-but-valid-JSON payloads and state-dir IO errors"). This PRD closes
the one place that invariant is violated: `transcript_has_read_of()`'s
per-line scan, and the total absence of a last-resort guard around `main()`.
Both changes are edits inside this one file; no new module, no new hook, no
change to `hooks.json` registration.

## Module placement

- **Edit**: `hooks/gateguard_fact_force.py`
  - `transcript_has_read_of()` (current `json.loads` call at line 548 inside
    the `for raw_line in f:` loop, lines 523-565) — add one `isinstance`
    guard immediately after the `json.loads` call.
  - `main()` (lines 750-756) — wrap the existing body in `try/except
    Exception`.
- **Edit**: `hooks/tests/test_gateguard_fact_force.py` — new test methods on
  the existing `GateGuardTestCase` (no new test file, no new fixture
  infrastructure; the class already provides `run_hook`/`run_hook_raw` and
  per-test state-dir isolation via `setUp`).
- **Edit**: `CHANGELOG.md` — one `### Fixed` entry under `[Unreleased]`.

No new files.

## Interfaces & contracts

### 1. `transcript_has_read_of()` — non-dict JSON line guard

Current code (`hooks/gateguard_fact_force.py:547-551`):

```python
                try:
                    entry = json.loads(raw_line)
                except json.JSONDecodeError:
                    continue
                msg = entry.get("message") or {}
```

New code — insert the guard between the `try/except` and the first use of
`entry`:

```python
                try:
                    entry = json.loads(raw_line)
                except json.JSONDecodeError:
                    continue
                if not isinstance(entry, dict):
                    continue
                msg = entry.get("message") or {}
```

- No signature change to `transcript_has_read_of(transcript_path: str,
  file_path: str, max_bytes: int = 200_000) -> bool`.
- The `continue` targets the same `for raw_line in f:` loop the
  `JSONDecodeError` branch already targets — skip this line, keep scanning
  later lines in the same file handle. This is what makes the "malformed
  line followed by a genuine Read" test case pass: the guard must not
  `return False` or `break`.
- Only `dict` is excluded from continuing; every other non-dict JSON value
  (`list`, `str`, `int`, `float`, `bool`, `None`) is caught by the same
  `isinstance` check, since `entry.get` only exists on `dict`. The PRD names
  list and string as the reproduction shapes; the guard is not shape-specific
  and needs no per-shape branch.

### 2. `main()` — top-level fail-open guard

Current code (`hooks/gateguard_fact_force.py:750-756`):

```python
def main() -> int:
    prune_stale_state_files()
    data = read_input()
    deny_json = evaluate(data)
    if deny_json is not None:
        sys.stdout.write(deny_json)
    return 0
```

New code:

```python
def main() -> int:
    try:
        prune_stale_state_files()
        data = read_input()
        deny_json = evaluate(data)
        if deny_json is not None:
            sys.stdout.write(deny_json)
        return 0
    except Exception as exc:
        print(f"gateguard: internal error ({type(exc).__name__}), failing open", file=sys.stderr)
        return 0
```

- Catches `Exception`, never `BaseException` — `KeyboardInterrupt` and
  `SystemExit` propagate unchanged, per the PRD's explicit requirement.
- The diagnostic line is written to `sys.stderr` (module already imports
  `sys` at top; no new import needed) in the exact format the PRD's
  Success Metrics specify: `gateguard: internal error (<ExceptionName>),
  failing open`, with `<ExceptionName>` = `type(exc).__name__` (e.g.
  `AttributeError`, `RuntimeError`).
- Return value is `0` on both the normal path and the exception path — no
  behavior change to the deny path (`evaluate` returning a JSON string is
  still written to stdout before `return 0`; an exception raised *while
  writing* that string, if it ever happened, is now also caught, but this is
  not a new intentional path, just a consequence of wrapping the whole body).
- `sys.exit(main())` at the bottom of the file (line 760) is untouched —
  `main()` always returns `0` now, so `sys.exit(0)` always.

## Data flow

1. `__main__` calls `main()`.
2. `main()`'s body runs inside `try`: `prune_stale_state_files()` (state-dir
   cleanup, already has its own internal `try/except OSError`) →
   `read_input()` (stdin JSON parse) → `evaluate(data)`.
3. `evaluate()` → for an `Edit`/`Write`/`MultiEdit` tool call on a path not
   already marked checked, it calls `transcript_has_read_of(transcript_path,
   file_path)` to decide whether a prior genuine `Read` tool_use already
   covers the file.
4. `transcript_has_read_of()` opens the transcript JSONL, seeks to the last
   `max_bytes`, and scans lines back-to-front-in-file-order (forward
   iteration from the seek point). Each line: cheap byte pre-filter → `
   json.loads` → **(new)** `isinstance(entry, dict)` guard → message/content
   walk → `tool_use` block match → `file_path` equality check.
5. On a non-dict line, the guard `continue`s to the next `raw_line`; the
   function's eventual return value (`True`/`False`) depends only on the
   well-formed lines, matching today's `JSONDecodeError` skip-and-continue
   behavior one line above it.
6. Any exception anywhere in steps 2-5 that is not already caught internally
   (e.g. a future bug, not just this PRD's known AttributeError) is now
   caught by `main()`'s **(new)** top-level `try/except Exception`, which
   writes the one-line stderr diagnostic and returns `0` — Claude Code reads
   PreToolUse exit 0 with empty stdout as "allow, no gate fired", which is
   the existing, intentional fail-open shape every other code path in this
   hook already uses for crash/IO-error cases.

## Reuse inventory

- `hooks/_common.py` exports `read_input`/`allow`/`block`, but
  `gateguard_fact_force.py` deliberately imports only `read_input` (documented
  in `project-capsule.md` § Component Boundaries) because it signals via its
  own JSON envelope, not `allow`/`block`. Nothing to reuse there for this
  PRD — `main()`'s new guard returns a plain `int`, matching the existing
  `return 0` style, not `_common.allow()`.
- `hooks/tests/test_gateguard_fact_force.py`'s `GateGuardTestCase` already
  provides every fixture this PRD's tests need: `run_hook(payload,
  transcript_path=...)` (writes payload + transcript via the caller, isolated
  temp `GATEGUARD_STATE_DIR` per test), `run_hook_raw(raw)` for feeding a raw
  stdin string, `assertDenied(r, contains=...)`. No new test helper is
  required — new tests are new methods added to this class, using a
  temp-file transcript created inline (the class has no existing
  "write a transcript file" helper; grepped for `NamedTemporaryFile` and
  `transcript_path=` across the test file — every existing call passes a
  path the test body builds itself with `tempfile.TemporaryDirectory()` /
  `Path.write_text`, so this PRD's tests follow that same inline pattern,
  nothing found to extract).
- No existing helper anywhere in the repo already does "skip a non-dict JSON
  line" or "wrap main() in try/except" — greps tried: `isinstance.*dict`
  (hits only in `load_state`'s own unrelated `isinstance(state, dict)` check,
  not reusable here since it operates on a different value), `except
  Exception`, `fail.open`, `failing open`. Nothing found; this is genuinely
  two small net-new guards, as the PRD's own Functional Decomposition says.

## Alternatives considered

1. **Smallest-diff (chosen): two independent one-line-class guards exactly
   where the PRD scopes them** — the `isinstance` check inline in the scan
   loop, and a `try/except Exception` wrapped around `main()`'s existing
   body with no other refactor. Pro: minimal surface, matches the PRD's
   Functional Decomposition verbatim, easy to review against the two listed
   Features. Con: none significant — this is already the smallest version of
   the idea.
2. **Validate the whole transcript line against a schema (e.g. a
   `TypedDict`/`pydantic` check) before any field access.** Pro: would catch
   more shape mismatches uniformly (e.g. `message` present but not a dict,
   `content` present but not a list — both of which the existing code
   already guards individually with `msg.get(...) or {}` and
   `isinstance(content, list)`). Con: no third-party imports are allowed in
   any hook (`project-capsule.md` § Key Invariants: "Stdlib only, Python
   3.10+"); a hand-rolled schema walker is strictly more code than the PRD
   needs to close A1, and the existing `msg.get(...) or {}` /
   `isinstance(content, list)` checks already handle the deeper shape
   mismatches — only the top-level `entry` was unguarded. Rejected: over-engineered
   for the one gap the PRD identifies.
3. **Catch `AttributeError` specifically in `transcript_has_read_of()`
   around the whole per-line body, instead of the targeted `isinstance`
   check.** Pro: slightly fewer lines if some future shape bug also raised
   `AttributeError` there. Con: broad per-line exception handling inside a
   hot scan loop is harder to reason about than a precise, named guard at the
   exact point the PRD's evidence (assessment A1) identifies, and it would
   silently swallow a different future `AttributeError` from somewhere else
   in the same block without the stderr diagnostic the PRD's second Success
   Metric requires at the `main()` level. The chosen design still gets the
   broad-exception safety net — it's just at `main()`, one layer up, where
   the PRD explicitly asks for it as the "last-resort guard", rather than
   duplicated per-function. Rejected: duplicates the safety net the PRD
   already scopes to `main()`.

The chosen design is the smallest-diff option; no alternative is larger, so
there is nothing the extra size buys.

## Risks & edge cases

- **The broad `except Exception` in `main()` hides real future bugs** — the
  PRD's own Risks section already names this and accepts it, mitigated by
  the stderr diagnostic naming the exception type and by the existing
  `test_gateguard_fact_force.py` suite (and CI, once 00005 lands) catching
  regressions before they'd ever reach this fallback in practice. No
  additional mitigation needed beyond what the PRD specifies.
- **Collision with 00004/00007 gateguard merges** — those touch
  `_is_destructive`/`_eval_bash`; this PRD touches only
  `transcript_has_read_of` and `main()`. Disjoint functions in the same file;
  a trivial rebase either order, exactly as the PRD's Risks section states.
- **Likely next changes after this PRD** (boxed in or not):
  1. **00005 (CI test workflow)** — already landed per the capsule's Active
     Work list (marked done). This PRD's new tests run under the existing
     `python -m pytest hooks/tests/ -q` invocation with no new CI wiring
     needed; not boxed in.
  2. **A future hook-wide "fail-open wrapper" extracted into
     `hooks/_common.py`** (if other hooks ever want the same `main()`
     try/except pattern) — this design keeps the guard as a plain inline
     `try/except` in `gateguard_fact_force.py` rather than a shared
     decorator, since gateguard is the only hook using the JSON-envelope
     signaling style and no other hook has this gap today (every other hook
     signals via `_common.allow`/`block`, which only ever returns cleanly).
     Not boxed in: extracting a shared helper later is a pure refactor of
     this same `try/except` shape, nothing about this design prevents it.
  3. **Tightening `transcript_has_read_of`'s cheap pre-filter** (the
     `b'"Read"' not in raw_line` check) if a future transcript format changes
     how tool_use blocks are serialized — this PRD's guard sits strictly
     after the pre-filter and does not change its logic or assumptions; not
     boxed in.

## Test strategy outline

Both new test methods are added to the existing `GateGuardTestCase` class in
`hooks/tests/test_gateguard_fact_force.py`, reusing `run_hook`/`run_hook_raw`
and the class's per-test isolated `GATEGUARD_STATE_DIR`. Fail-first order
matters for the bug-fix discipline (`~/.claude/AGENTS.md` § Testing): write
and run the Phase-0 regression test against the current, unfixed code first,
record the red run, then apply the Phase-1 fix and add the remaining tests.

1. **Phase 0 — regression repro (A1), must fail red first**:
   - Build a transcript JSONL whose one line is the raw text
     `["Read", "<target>"]` (a JSON array, not an object) in a fresh temp
     dir (not under `/tmp/`, `/var/folders/`, or any `scratchpad/` — use
     `tempfile.TemporaryDirectory()` under the test's own `self.state_dir`
     tree or a sibling temp dir created with `tempfile.mkdtemp()` whose
     resolved path is checked not to touch those segments; the PRD excludes
     those because `is_working_doc_path`/`is_exempt_path` carve-outs could
     otherwise make the gate not fire for an unrelated reason).
   - Target file: a path under that same temp dir, e.g.
     `<tmp>/src/target.py` — the file itself need not exist on disk;
     `transcript_has_read_of` only reads the transcript, and `evaluate`'s
     code-file check is extension-based (`is_code_file`), not existence-based.
   - Send an `Edit` tool payload for that exact `file_path`, with
     `transcript_path` pointing at the malformed-line file.
   - **Against current (unfixed) code**: assert the subprocess crashes —
     `r.returncode != 0` and `"AttributeError"` appears in `r.stderr`. Record
     this as the documented red run (per the fail-first testing rule) before
     touching `gateguard_fact_force.py`.
   - **After the Phase 1 fix**: re-run the same test and change its
     assertion to the final contract — `r.returncode == 0` and
     `assertDenied(r)` (the file was never genuinely read, so the gate must
     still deny) — this becomes the permanent regression test.

2. **Phase 1 — isinstance guard, skip-not-abort**:
   - **Companion test**: transcript has the malformed `["Read", "<target>"]`
     line, immediately followed by a second line that is a genuine assistant
     `message` object containing a `tool_use` block with `name: "Read"` and
     `input.file_path` equal to `<target>`. Assert `r.returncode == 0` and
     the response is an **allow** (empty stdout, no deny envelope) — proves
     the malformed line is skipped and scanning continues to find the real
     Read, rather than the scan aborting or `transcript_has_read_of`
     returning early.
   - **Parametrized non-dict shapes**: two more cases, each alone in the
     transcript with no companion genuine Read line. The cheap pre-filter at
     `hooks/gateguard_fact_force.py:545` requires the literal 6-byte sequence
     `"Read"` (the quote characters included) to appear in the raw line, so a
     JSON string value cannot simply *mention* "Read" in plain text — its
     serialized bytes must contain an escaped inner quote around the word to
     produce that literal substring. Use the JSON string value
     `foo \"Read\" <target> bar` (i.e. the Python source
     `json.dumps('foo "Read" ' + target + ' bar')`, which serializes to
     `"foo \"Read\" <target> bar"` — containing the literal bytes `"Read"`)
     for the string-shape case, and a JSON list `["Read", "<target>"]` (the
     PRD's own A1 repro shape) for the list-shape case. Assert
     `r.returncode == 0` and `assertDenied(r)` in each (skipped cleanly, no
     crash, correctly denies since no genuine Read was found).

3. **Phase 1 — `main()` fail-open guard, in-process unit test** (not a
   subprocess test, since it needs `monkeypatch`/mock on `evaluate`):
   - `hooks/` has no `__init__.py` and the repo has no `pytest.ini`,
     `pyproject.toml`, or `conftest.py`, so `import hooks.gateguard_fact_force`
     is not available; `gateguard_fact_force.py` itself does
     `from _common import read_input` (a same-directory import, relying on
     the script's own directory being on `sys.path` when run directly), so
     any import of the module must add `hooks/` itself — not just the repo
     root — to `sys.path` first. Load it with
     `importlib.util.spec_from_file_location("gateguard_fact_force", HOOK)`
     / `importlib.util.module_from_spec(spec)` / `spec.loader.exec_module(module)`,
     after `sys.path.insert(0, str(HOOK.parent))` so the module's own
     `from _common import read_input` resolves. This is the first in-process
     (non-subprocess) test in this file; no existing precedent to follow
     beyond this explicit recipe.
   - Call `gateguard_fact_force.main()` with `evaluate` patched to raise
     `RuntimeError`. Assert the return value is `0`.
   - Capture `stderr` (via `contextlib.redirect_stderr` or
     `capsys`/`capfd` if pytest fixtures are available in this suite —
     check the suite's existing style; it is `unittest`-based per the file's
     imports, so use `contextlib.redirect_stderr` into a `StringIO`) and
     assert it contains exactly `gateguard: internal error (RuntimeError),
     failing open` and contains no traceback (`"Traceback"` not in the
     captured output).

4. **Full-suite gate**: `python -m pytest hooks/tests/ -q` fully green, no
   skips — the PRD's third Success Metric and this PRD's own Phase 1 Exit
   Criteria.

## Review log

dispatch 1 (claude): cardinal-sin 0, blocker 2, non-blocker 0, question 0
- Fixed: the JSON-string non-dict test case did not actually exercise the isinstance guard (the cheap byte pre-filter would have skipped it first for the wrong reason) — now specifies the exact escaped-quote literal needed.
- Fixed: the in-process main() unit test had no working import mechanism specified (hooks/ has no __init__.py, no conftest.py) — now specifies importlib.util.spec_from_file_location with sys.path.insert(0, str(HOOK.parent)).
- nit (not tracked as a review-log severity): a line-number citation off by one line, corrected inline.

dispatch 2: codex unavailable, Claude fallback
dispatch 2 (claude-fallback): cardinal-sin 0, blocker 0, non-blocker 0, question 0
- No findings: independently re-verified all code snippets/line numbers match source exactly, isinstance guard placement is correct, main() wrap preserves semantics, and the test plan (including the importlib recipe and escaped-quote JSON-string case fixed in dispatch 1) is buildable given hooks/ has no __init__.py/conftest.py and the existing test file is subprocess-only.
