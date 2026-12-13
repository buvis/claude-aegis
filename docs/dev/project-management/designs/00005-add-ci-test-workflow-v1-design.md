# Design: Add CI test workflow

## Architecture fit

Pure CI/config addition — no runtime hook code changes. Two new leaves under
existing trees: a GitHub Actions workflow under `.github/workflows/` (new
top-level dir, standard GitHub location, not part of the plugin's
`${CLAUDE_PLUGIN_ROOT}` surface) and a new stdlib-only pytest module under the
existing `hooks/tests/` tree, following the same subprocess-fixture pattern as
every other test in that directory (per capsule: "Tests live in
`hooks/tests/`, subprocess-based"). `README.md` gets a one-line badge edit.
No hook, no `hooks.json` entry, no plugin manifest change.

## Module placement

- **NEW** `.github/workflows/test.yml` — GitHub Actions workflow, matrix
  ubuntu-latest/macos-latest x Python 3.10/3.13, runs
  `python -m pytest hooks/tests/ -q --cov=hooks --cov-report=term`.
- **NEW** `hooks/tests/test_hooks_json.py` — stdlib-only pytest module,
  validates `hooks/hooks.json` against `hooks/*.py` on disk.
- **EDIT** `README.md` — one badge image+link line under the title, pointing
  at the new workflow's status.

No other files change.

## Interfaces & contracts

### `hooks/tests/test_hooks_json.py`

Pure stdlib (`json`, `pathlib`), no subprocess — this module inspects
`hooks/hooks.json` and the `hooks/` directory listing directly; it does not
invoke the hooks themselves (that is what the other 16 test modules already
do). Resolve paths relative to the repo root via
`Path(__file__).resolve().parent.parent.parent` (this file lives at
`hooks/tests/test_hooks_json.py`, three `.parent` hops to repo root).

Constants:

```python
REPO_ROOT = Path(__file__).resolve().parent.parent.parent
HOOKS_JSON = REPO_ROOT / "hooks" / "hooks.json"
HOOKS_DIR = REPO_ROOT / "hooks"
EXCLUDED_SCRIPTS = {"_common.py"}  # not a hook; tests/ is excluded by directory, not by name
```

Helper:

```python
def _load_hooks_json() -> dict:
    return json.loads(HOOKS_JSON.read_text())


def _registered_commands(data: dict) -> list[dict]:
    """Flatten every {type, command, timeout} dict across every matcher
    block of every event in data["hooks"]."""
```

Four test functions, one per PRD assertion group:

1. `test_top_level_hooks_key_present()` — asserts `"hooks"` is a top-level
   key in the parsed JSON and that it contains `"PreToolUse"` (the 0.1.2
   regression: a malformed file with no wrapper, or wrapping the wrong key,
   must fail here by name).
2. `test_every_registered_script_exists()` — for every command dict from
   `_registered_commands`, the `command` string has the shape
   `python3 ${CLAUDE_PLUGIN_ROOT}/<relative-path>` (e.g.
   `python3 ${CLAUDE_PLUGIN_ROOT}/hooks/protect_config.py`). Extract
   `<relative-path>` by splitting on the literal substring
   `"${CLAUDE_PLUGIN_ROOT}/"` and taking everything after it —
   `entry["command"].partition("${CLAUDE_PLUGIN_ROOT}/")[2]` — NOT a
   leading-prefix strip (the string starts with `python3 `, not with
   `${CLAUDE_PLUGIN_ROOT}/`). The production runtime substitutes that
   placeholder to the plugin install dir, but inside this repo checkout
   `${CLAUDE_PLUGIN_ROOT}` == `REPO_ROOT`. Assert
   `(REPO_ROOT / <relative-path>).is_file()`. Failure message names the
   dangling command string.
3. `test_every_hook_script_is_registered()` — list every `*.py` directly
   under `hooks/` (non-recursive — `hooks/tests/` is a different directory
   and is not walked) excluding `EXCLUDED_SCRIPTS` and `hooks.json`'s own
   non-`.py` siblings; assert each filename appears in at least one
   registered command string from `_registered_commands`. Failure message
   names the unregistered script.
4. `test_every_entry_has_type_and_numeric_timeout()` — for every command
   dict from `_registered_commands`, assert `entry["type"] == "command"` and
   `isinstance(entry["timeout"], int)`. Failure message names the offending
   matcher block and command.

No fixtures, no `conftest.py` changes — this module needs none of the
subprocess/stdin-JSON machinery `hooks/tests/__init__.py` or sibling modules
use.

### `.github/workflows/test.yml`

```yaml
name: test

on:
  push:
    branches: [master]
  pull_request:

jobs:
  test:
    runs-on: ${{ matrix.os }}
    strategy:
      fail-fast: false
      matrix:
        os: [ubuntu-latest, macos-latest]
        python-version: ["3.10", "3.13"]
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: ${{ matrix.python-version }}
      - run: pip install pytest pytest-cov
      - run: python -m pytest hooks/tests/ -q --cov=hooks --cov-report=term
```

Job name is `test` — the PRD's README badge URL
(`.../actions/workflows/test.yml/badge.svg`) names the **workflow file**,
not the job; the job name only needs to exist for the Actions UI. A comment
line above the `jobs:` key documents the Windows-out-of-scope decision from
the PRD ("hooks run where Claude Code runs the user's shell; the plugin
targets POSIX paths today"). `fail-fast: false` is required: GitHub Actions'
default matrix behavior cancels queued/in-progress cells as soon as one
cell fails, which would mask exactly the single-OS/single-version
portability bug the PRD's Post-batch operator step 2 calls out ("A cell
that is red on one OS or one Python version only is a real portability
bug: fix it there") — all four cells must always run to completion and
report independently.

### `README.md`

Insert directly under the existing license badge line (line 3):

```markdown
[![tests](https://github.com/buvis/claude-aegis/actions/workflows/test.yml/badge.svg)](https://github.com/buvis/claude-aegis/actions/workflows/test.yml)
```

## Data flow

No runtime data flow — this is CI configuration and a static-analysis test.
At CI time: GitHub Actions checks out the repo, installs Python +
dependencies per matrix cell, runs pytest against `hooks/tests/`, which in
turn (for the new module) reads `hooks/hooks.json` and lists `hooks/*.py`
from the checked-out worktree. Coverage is computed over `hooks/` via `--cov=hooks`, which measures every
importable module under that package — including `hooks/tests/*` itself,
since pytest-cov has no built-in source-vs-test separation and this design
adds no `--cov-config`/`omit` to exclude it. The PRD asks only for a logged
percentage with no threshold, so the test files inflating the denominator
slightly is acceptable for this PRD; the operator reads the number as-is
when deciding the Post-batch `--cov-fail-under` threshold.

**Known gap (recorded, not fixed by this design):** every existing
`hooks/tests/test_*.py` module invokes its hook via
`subprocess.run([sys.executable, str(HOOK), ...])` (confirmed in
`hooks/tests/test_protect_config.py`), spawning a fresh, uninstrumented
Python interpreter per test. Plain `--cov=hooks` traces only the parent
pytest process, so coverage.py never sees the hook code executing inside
those child processes — the logged percentage will reflect close to none
of the actual hook logic, only module-level import-time code plus the new
`test_hooks_json.py` module (which runs in-process). This PRD does not add
`COVERAGE_PROCESS_START` / `concurrency=multiprocessing` subprocess-coverage
wiring; that is additional scope the PRD never asked for (it specifies
exactly `--cov=hooks --cov-report=term`, nothing about subprocess capture).
Flagged here so the Post-batch operator step 4 (reading the coverage
number before deciding a `--cov-fail-under` threshold) is not misled by an
artificially low figure.

## Reuse inventory

- `hooks/tests/__init__.py` and the 16 existing `test_*.py` modules —
  reused as the directory pytest already discovers (`hooks/tests/` is the
  existing collection root; the new module just adds a 17th file, same
  `pytest hooks/tests/` invocation the PRD and this workflow both use).
  Searched: `rg -l "pytest" hooks/tests/` and `rg -n "conftest"
  hooks/tests/` — no shared fixtures exist to reuse; each existing module
  is self-contained (subprocess-based), which is why the new module needs no
  fixture wiring.
- No existing `.github/` directory, workflow, badge, or CI config anywhere
  in the repo — searched `rg -l "github.com/buvis/claude-aegis/actions"` and
  `ls .github` (absent) — nothing found, this is greenfield.
- No `pyproject.toml`/`setup.cfg`/`tox.ini` exists — searched (`ls` of repo
  root) — pytest runs today only via direct CLI invocation (`python -m
  pytest hooks/tests/ -q`), which both this workflow and the existing dev
  workflow already use; nothing to reuse or disturb there.

## Alternatives considered

1. **Smallest-diff version: workflow only, no `test_hooks_json.py`.** Satisfies
   the "red X on a bad push" success metric with a single new file. Rejected
   as the sole deliverable because it does not close the actual 0.1.2 bug
   class locally — CI would catch a malformed `hooks.json` only by the suite
   crashing opaquely at collection/runtime, not with a named assertion, and
   the PRD's own Phase 0 explicitly wants the registration-integrity test
   to exist and pass *before* CI exists ("valuable even before CI").
2. **A single combined `test.yml` + `test_hooks_json.py`, chosen design.** Both
   PRD capabilities, minimal structure, matches the PRD's own phase order
   (Phase 0 local test, Phase 1 CI wraps it, Phase 2 README badge links it).
   The extra size over option 1 buys the actual regression-closing guarantee
   the PRD's problem statement calls for.
3. **Richer `test_hooks_json.py` validating hook script content** (e.g.
   checking each registered script is independently executable, or
   cross-checking `timeout` values against hook-specific SLAs). Rejected:
   out of scope — the PRD's four assertion groups are exhaustively listed
   and this would add unrequested surface the PRD never asks for.

## Risks & edge cases

- **Matrix flakiness** (PRD-identified): mitigated by not touching any
  existing test's timeout; `test_hooks_json.py` itself spawns no
  subprocesses, so it adds zero flake surface.
- **Coverage gate**: this PRD deliberately adds no `--cov-fail-under`; a
  likely next PRD (named in Post-batch operator steps) sets that threshold
  once a human reads the first green run's number. This design does not box
  that in — the `--cov-report=term` flag and matrix stay unchanged when the
  threshold is added later.
- **Windows support**: out of scope per the PRD; documented as a workflow
  comment, not a matrix row. A likely next change if the plugin ever targets
  Windows paths would add a `windows-latest` matrix entry and adjust any
  POSIX-only test fixtures — this design's `_registered_commands` path
  logic uses `pathlib.Path`, which is already Windows-safe if that happens.
- **`${CLAUDE_PLUGIN_ROOT}/` substring assumption**: `test_every_registered_script_exists`
  assumes every command string contains the literal substring
  `${CLAUDE_PLUGIN_ROOT}/` followed by the relative script path (the
  command itself starts with `python3 `, not with that placeholder — see
  "Interfaces & contracts" above). All 10 current `hooks.json` command
  entries (3 `Edit|Write|MultiEdit` + 6 `Bash` + 1 `Monitor`) follow this
  shape (confirmed by reading the file); a future hook entry that used a
  different invocation form would need this test updated — acceptable, it
  is the same assumption the 0.1.2 bug class implicitly relies on CI to
  catch.

## Test strategy outline

- `test_hooks_json.py`'s own four tests ARE the Phase 0 deliverable; no
  separate test-the-test harness. Mutation checks (PRD acceptance criterion)
  are run manually during implementation, not committed as code: temporarily
  edit a copy of `hooks.json` to (a) drop the `hooks` key, (b) dangle a
  script path, (c) unregister `gateguard_fact_force.py`, confirm each breaks
  exactly the assertion it should, then revert.
- `test.yml` and the README badge are config/doc changes verified by static
  `rg -F` checks per the PRD's own acceptance criteria (matrix strings,
  `--cov=hooks`, badge URL) — no unit test wraps YAML or Markdown content;
  this matches the PRD's Test Strategy section, which specifies exactly
  these `rg`-based checks and nothing executable for the workflow file
  itself (it cannot be run locally without `act` or a push, which is
  correctly deferred to Post-batch operator steps).

## Review log

- non-blocker: unpinned `pytest`/`pytest-cov` in the workflow's `pip install` step could turn the suite red for reasons unrelated to any code change, eroding the "red X" signal. Accepted without a pin — this PRD does not ask for dependency pinning and the existing dev workflow runs unpinned too; revisit if CI ever flakes on an upstream pytest release.
- question: the `pull_request:` trigger has no `branches:` filter (unlike `push:`, which has `branches: [master]`). Deliberate — PRs should run regardless of target branch; only pushes are restricted to `master`.
- non-blocker: the mutation-check proof (dropping the `hooks` key / dangling a path / unregistering a hook) is run manually during implementation and not preserved as a committed test, so a later edit to `test_hooks_json.py` could silently stop catching the three cases with nothing in CI to catch that regression. Accepted as-is — the PRD's own Test Strategy section specifies exactly this manual mutation-check approach and no committed mutation test; adding one is unrequested scope.
- question: the PRD's own "macOS runner cost/slowness" mitigation ("drop macos to a master-only trigger" if the repo stops being public) has no owner or trigger condition. Out of scope for this design — it is an operator-level contingency, not an implementation task; noted here so it isn't lost.
dispatch 1 (claude): cardinal-sin 0, blocker 0, non-blocker 2, question 2
- non-blocker: coverage includes `hooks/tests/*` in the `--cov=hooks` denominator with no `omit` configured. Accepted — the PRD asks only for a logged percentage, no threshold yet; the operator reads the raw number per Post-batch operator step 4.
dispatch 2 (claude-fallback): cardinal-sin 0, blocker 1, non-blocker 2, question 0
- non-blocker: every existing `hooks/tests/test_*.py` module runs its hook via `subprocess.run`, so plain `--cov=hooks` with no subprocess-coverage config never traces code executing inside those child processes; the logged coverage percentage will be misleadingly low. Recorded in "Data flow" as a known gap — out of scope for this PRD, which specifies exactly `--cov=hooks --cov-report=term` with no subprocess-capture wiring; flagged for the Post-batch operator step 4 so the number isn't misread.
dispatch 3 (claude-fallback): cardinal-sin 0, blocker 0, non-blocker 1, question 0
result: ok
