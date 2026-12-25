# Design: harden the gateguard state (PRD 00023)

## Architecture fit

All behavior lives in `hooks/gateguard_fact_force.py`, the one owner of gateguard state. The hook runs through `hooks/dispatch.py`, which turns any exception of a check into exit 2 with the traceback and the check name. No new module, no new dependency, stdlib only, Python 3.10+. Tests are subprocess-based under `hooks/tests/`.

## Module placement

| File | Change |
|------|--------|
| `hooks/gateguard_fact_force.py` | edit: `resolve_state_dir`, `is_gateguard_state`, `state_lock`, pruner, `mark_checked`, `is_checked`, `load_state`, module docstring |
| `hooks/tests/test_gateguard_state.py` | new |
| `hooks/tests/test_gateguard_fact_force.py`, `test_deny_first_line.py`, `test_dispatch.py`, `test_loop_fixtures.py` | edit: drop `GATEGUARD_*` from the environment |
| `CHANGELOG.md` | edit: three lines under `[Unreleased]`, `### Fixed` |

## Interfaces & contracts

```python
try:
    import fcntl
except ImportError:  # Windows: no lock
    fcntl = None

LOCK_FILE_NAME = "gateguard.lock"
MAX_STATE_BYTES = 1024 * 1024
TMP_STATE_NAME = re.compile(r"state-[A-Za-z0-9_-]{1,64}\.json\.tmp\.[a-z0-9_]{8}")

def resolve_state_dir() -> Path: ...
def is_gateguard_state(path: Path) -> bool: ...
@contextlib.contextmanager
def state_lock() -> Iterator[None]: ...

STATE_DIR = resolve_state_dir()
```

- `resolve_state_dir`: `raw = os.environ.get("GATEGUARD_STATE_DIR", "").strip()`. Empty: `Path.home() / ".claude" / "cache" / "gateguard"`. Else `Path(os.path.expanduser(raw))` (an unknown `~user` stays as text; `Path.expanduser` would raise). A relative value stays relative.
- `is_gateguard_state`: True only when `path.lstat()` is a regular file (`stat.S_ISREG`) of at most `MAX_STATE_BYTES`, its bytes decode as UTF-8 and parse as a JSON object with `isinstance(checked, list)` and `last_active` an `int` or `float` that is not a `bool`. `NaN`, `Infinity` and `-Infinity` are not JSON: pass a `parse_constant` to `json.loads` that raises `ValueError`, and give False for a `float` `last_active` that is not `math.isfinite` (`1e999` parses to infinity). `OSError`, `ValueError` (covers UTF-8 and JSON errors) and `RecursionError` give False. Read at most `MAX_STATE_BYTES + 1` bytes and give False when more than `MAX_STATE_BYTES` come back.
- `state_lock`: when `fcntl is None`, yield. Else `STATE_DIR.mkdir(parents=True, exist_ok=True)`, open `STATE_DIR / LOCK_FILE_NAME` in mode `"a"`, call `fcntl.flock(handle, fcntl.LOCK_EX)` and ignore an `OSError` of that call only, yield, close (which releases the lock). An `OSError` of `mkdir` or `open` propagates. The lock file is never deleted. `state_lock` is not reentrant: never nest it.
- `mark_checked(state_file, key)`: the whole load, add, save runs inside `state_lock()`.
- `is_checked(state_file, key)`: first `load_state` without the lock. Only when the key is found and the heartbeat is due: inside `state_lock()`, `load_state` again and `save_state` only if the key is still there. The return value is the first lookup.
- `load_state`: an expired state still returns a fresh state, but no longer unlinks the file. An unlocked unlink can remove a state that another process wrote a moment before. The next `save_state` overwrites the file, and the pruner removes abandoned ones. `load_state` also catches `RecursionError` next to `OSError` and `ValueError` (`except (OSError, ValueError, RecursionError)`): deeply nested JSON is a damaged state, not an error that blocks every later call of the session. A regression test writes such a file and sees the next edit record its mark.
- `prune_stale_state_files()`: age limit unchanged (`SESSION_TIMEOUT_SEC * 2`, modification time, taken with `lstat`). For each entry, inside a per-entry `try/except OSError: continue`:
  - name `state-*.json` and old: inside `state_lock()`, do all of it again on the file as it is now: `lstat` it, and `unlink` only if it is still old and `is_gateguard_state(f)` is true. Validation and `unlink` share one lock hold, so a gateguard writer cannot replace the file between them. A program that ignores the lock still can; that window is accepted.
  - name matches `TMP_STATE_NAME.fullmatch`, `S_ISREG`, old: `unlink` without reading and without the lock.
  - anything else stays.
- `save_state` is unchanged.

## Data flow

Hook call: `prune_stale_state_files` → `read_input` → `evaluate` → `is_checked` (unlocked read; locked heartbeat) → `mark_checked` (locked read-modify-write) → deny JSON. `os.replace` stays, so an unlocked reader always sees a whole file.

## Reuse inventory

- `save_state` (`hooks/gateguard_fact_force.py`): the atomic `mkstemp` + `os.replace` write; its prefix `state_file.name + ".tmp."` defines the leftover name form.
- `_sanitize_session_key` / `_hash_key` (same file): define the key alphabet used in `TMP_STATE_NAME`.
- `dispatch.py` `_failed`: already names the check and prints the traceback, which holds the path of an `OSError`. No new message code.
- Lock, content check, directory resolution: nothing found, greps tried: `rg "fcntl|flock|expanduser|def .*lock|contextmanager|S_ISREG|lstat|scandir" hooks`.

## Alternatives considered

1. **Smallest diff: one `flock` in `mark_checked`, a `.strip() or default` for the directory, content check inline in the pruner.** Leaves the heartbeat and the expiry unlink able to drop a mark.
2. **One state file per mark (directory per session, `open(..., "x")`)**: no lock needed, but changes the state format, the pruner and the entry cap, and the PRD asks for a lock.
3. **Chosen: PRD design (one lock file for the directory) plus two closes of the same race**: no unlink in `load_state`, and a re-check under the lock in the pruner. The extra size is about five lines and removes the two other writers that can delete a fresh mark.

## Risks & edge cases

- The lock serializes all sessions that share a directory; it is held for one small write, or for the read (at most 1 MB) and unlink of one old state file, and the dispatcher deadline (4 s) covers a hung holder.
- `flock` errors (network file system) fall back to unlocked behavior; the loss is one mark.
- Two parallel calls for the same target can both deny. That is today's behavior and costs one retry.
- A foreign file in a misconfigured directory is read on each call once it is old; reads are capped at 1 MB.
- State files of earlier releases hold the same two keys and are still pruned.
- A damaged old state file is no longer deleted; the next save of its session overwrites it.
- Rollback: revert the commits. The state format does not change; `gateguard.lock` is ignored by earlier releases.
- Likely next changes: more state keys (the content rule checks only `checked` and `last_active`, so added keys pass); PRD 00027 bounds scan time and does not touch state.

## Test strategy outline

- `hooks/tests/test_gateguard_state.py`: `TestResolveStateDir` (unset, empty, blank, `~/x`, relative, absolute; subprocess with empty value leaves an old `state-foo.json` in its working directory), `TestPruneDeletesOnlyGateguardState` (cases of the PRD, ages set with `os.utime`), `TestParallelMarks` (20 `Popen` hook processes, one session id, 10 rounds with a new directory each, 20 marks each; a test with `fcntl` set to `None`), a test that an expired state file is not unlinked by `load_state`, `TestUnwritableStateDirectory` (through `hooks/dispatch.py`, exit 2, path and `gateguard_fact_force` on stderr; skip for root).
- Test isolation: build each environment without any `GATEGUARD_*` name before the test values; add `GATEGUARD_BASH_EXTRA_DESTRUCTIVE` to `_RUN_ENV_KEYS`. Proof: run the four modules with `GATEGUARD_BASH_EXTRA_DESTRUCTIVE='('`.
- Gate: `dev/bin/release-checks`.

## Review log

- non-blocker: TestParallelMarks must start all 20 hooks and write and close every stdin before any wait, and be seen failing on the old `mark_checked`.
- non-blocker: the empty-value subprocess test needs a valid old state file and a temporary `HOME`.
- non-blocker: `TestMainErrorsPropagate.setUp` executes the module before it sets `GATEGUARD_STATE_DIR`, so it prunes the outer state directory; clear `GATEGUARD_*` and set the directory before `exec_module`.
- non-blocker: a lock file that cannot be opened for writing blocks gated calls (remedy: delete `gateguard.lock`).
- non-blocker: the 1 MB read cap is per file; many foreign old files are re-read on each call.
- non-blocker: test the unwritable directory with and without an existing lock file, with `BUVIS_DISABLED_HOOKS` removed.
- non-blocker: CHANGELOG should also name that foreign files now stay and that a leading `~` now expands.
- non-blocker: add tests for a file over 1 MB, a directory named `state-x.json`, non-JSON, a non-object, and the locked heartbeat.
- question: 500 long non-ASCII paths can exceed `MAX_STATE_BYTES` (accepted: such a file only stays).
- question: `TMP_STATE_NAME` also matches user suffixes of 8 characters (fixed by the PRD, accepted).
- question: the outer `OSError` guard of the pruner stays.
dispatch 1 (claude): cardinal-sin 0, blocker 0, non-blocker 8, question 3
- non-blocker: `strip()` changes a directory name with surrounding spaces (the PRD prescribes the strip).
- non-blocker: add tests that inject an `OSError` from `flock` (mark persists) and from `mkdir`/`open` (propagates); add preservation cases for `NaN`, `Infinity`, `-Infinity`.
- non-blocker: without a working lock, parallel writers can lose more than one mark; the 20-mark guarantee holds only with a lock.
- question: a cached mark with a recent heartbeat passes in a read-only directory without a write (today's behavior; exit 2 applies when a write is needed).
dispatch 2 (codex): cardinal-sin 0, blocker 2, non-blocker 3, question 1
- non-blocker: `load_state` reads a state file without a size bound, also under the lock.
- non-blocker: `load_state` turns a transient read `OSError` into empty state, so a save can drop marks (today's behavior).
- non-blocker: add a test for the re-check under the lock in the pruner (replace the candidate between the two checks).
- non-blocker: run the isolation proof also with `GATEGUARD_EXEMPT_GLOBS='*'`.
dispatch 3 (codex): cardinal-sin 0, blocker 1, non-blocker 4, question 0
- the dispatch 3 blocker (`RecursionError` in `load_state`) is fixed in "Interfaces & contracts"; no reviewer saw the fix.
