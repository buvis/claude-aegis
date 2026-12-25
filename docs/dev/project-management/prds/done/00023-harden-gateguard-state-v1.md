---
catchup: force
default_model: opus
model_tier_rationale: a pruner that deletes files and a lock whose interleaving decides correctness
---

# Harden the gateguard state

Source: `docs/dev/project-management/intake/processed/00023-qa-round-2026-12-14/discovery.md` (P1)
Scope: repo

## Overview

### Problem Statement

Gateguard keeps one state file for each session and deletes old ones. Four faults stay in release 0.5.0 (QA findings A12, B12, B23, A32), and one fault is in the tests:

- `GATEGUARD_STATE_DIR` set to an empty value becomes the path `.`. The pruner then deletes each `state-*.json` that is older than one hour in the current directory, also files of the user.
- The pruner trusts the file name only.
- A write that was interrupted leaves a file `state-<key>.json.tmp.<random>` that nothing removes.
- Parallel calls of one session read, change and write the state without a lock, so a mark can get lost. The first QA round lost up to 2 of 20 marks. The agent then has to give the same facts twice.
- Fourteen tests fail when the shell that runs them has `GATEGUARD_BASH_EXTRA_DESTRUCTIVE` set.

### Target Users

People who run aegis with a changed or empty state directory, agents that send parallel edits, and contributors who run the tests in a shell with gateguard settings.

### Success Metrics

- No file that is not gateguard state is deleted, in each case of `TestPruneDeletesOnlyGateguardState`.
- 20 parallel first edits of one session leave 20 marks, in 10 repeated rounds.
- The four test modules of the capability "Test isolation" pass with `GATEGUARD_BASH_EXTRA_DESTRUCTIVE` set to `(` in the shell.

## Functional Decomposition

### Capability: State directory

#### Feature: Resolve the directory
- **Description**: An empty or blank setting counts as unset.
- **Inputs**: the environment variable `GATEGUARD_STATE_DIR`.
- **Outputs**: an absolute or operator-given `Path`.
- **Behavior**: strip the value. When it is empty, use the present default (`~/.claude/cache/gateguard`). Otherwise use the value with a leading `~` expanded to the home directory. A relative value stays relative to the working directory, as today. The module constant `STATE_DIR` stays, because tests and `save_state` read it; it is computed with the new function.

### Capability: Pruning

#### Feature: Delete only gateguard state
- **Description**: The pruner looks at the content before it deletes a state file.
- **Inputs**: the files of the state directory; the age limit that exists today (`SESSION_TIMEOUT_SEC * 2`, from the modification time).
- **Outputs**: deleted files; no message.
- **Behavior**: for a name that starts with `state-` and ends with `.json` and is older than the limit: read it, and delete it only when it is a JSON object with a `checked` list and a `last_active` number (a boolean is not a number). A file that is larger than 1 MB, unreadable, not UTF-8 or not JSON stays. Symbolic links and directories stay. An `OSError` on one file skips that file.

#### Feature: Delete leftover temporary files
- **Description**: The pruner removes the temporary files of interrupted writes.
- **Inputs**: the same directory and the same age limit.
- **Outputs**: deleted files.
- **Behavior**: delete a regular file that is older than the limit when its whole name matches `state-[A-Za-z0-9_-]{1,64}\.json\.tmp\.[a-z0-9_]{8}`. The first part is the form that `_sanitize_session_key` and `_hash_key` give a key. The last part is the form that `tempfile.mkstemp` gives a name. The content is not read, because an interrupted write can leave half a file.

### Capability: Marks

#### Feature: Lock the read, change and write
- **Description**: Parallel processes of one session do not lose marks.
- **Inputs**: the state file path and the key to mark.
- **Outputs**: a state file that holds the marks of all processes.
- **Behavior**: hold an exclusive `fcntl.flock` on the file `gateguard.lock` in the state directory during `mark_checked` (load, add, save) and during the heartbeat write of `is_checked` (load again under the lock, then save). There is one lock file for the directory, it is never deleted, and its name does not start with `state-`, so the pruner ignores it. The lock is held for one small write; the time limit of the dispatcher (4 s) covers a process that hangs. Where the module `fcntl` does not exist (Windows), or `flock` raises an `OSError` (a file system without locks), the present unlocked behavior stays. An `OSError` from creating the directory or the lock file propagates, as an error of `save_state` does today.

#### Feature: Name the directory when the state cannot be saved
- **Description**: The block names the directory that cannot be written.
- **Inputs**: a state directory without write permission.
- **Outputs**: exit code 2 from the dispatcher, with the path of the directory in the message.
- **Behavior**: the text of the `OSError` holds the path today. A test through `hooks/dispatch.py` pins it, for the lock file too.

### Capability: Test isolation

#### Feature: No test reads gateguard settings of the outer shell
- **Description**: Each test that starts a hook removes the settings first.
- **Inputs**: `os.environ` of the test runner.
- **Outputs**: an environment without any `GATEGUARD_*` variable, except the ones that the test sets.
- **Behavior**: in the four modules below, build the environment without each `GATEGUARD_*` name, then add the values of the test. `TestRunParity` in `test_gateguard_fact_force.py` runs the hook in process: its list `_RUN_ENV_KEYS` also gets `GATEGUARD_BASH_EXTRA_DESTRUCTIVE`.

## Structural Decomposition

### Repository Structure

```
CHANGELOG.md                                # user-visible entries
hooks/
├── gateguard_fact_force.py                 # Maps to: State directory, Pruning, Marks
└── tests/
    ├── test_gateguard_state.py             # new tests for the three capabilities
    ├── test_gateguard_fact_force.py        # Maps to: Test isolation
    ├── test_deny_first_line.py             # Maps to: Test isolation
    ├── test_dispatch.py                    # Maps to: Test isolation
    └── test_loop_fixtures.py               # Maps to: Test isolation
```

### Module: gateguard state
- **Maps to capability**: State directory, Pruning, Marks
- **Location**: `hooks/gateguard_fact_force.py`
- **Responsibility**: read, write and prune the state of a session.
- New symbols: `resolve_state_dir`, `is_gateguard_state`, `state_lock`, `test_gateguard_state`, `TestResolveStateDir`, `TestPruneDeletesOnlyGateguardState`, `TestParallelMarks`, `TestUnwritableStateDirectory`
- **Exports**:
  - `resolve_state_dir()` - the state directory from the environment
  - `is_gateguard_state(path)` - true when the content is gateguard state
  - `state_lock()` - context manager that holds the lock, or does nothing without `fcntl`

### Module: tests
- **Maps to capability**: Test isolation
- **Location**: `hooks/tests/test_gateguard_state.py` and the four modules of the tree
- **Responsibility**: prove the rules above and keep the outer shell out.

## Dependency Graph

### Foundation Layer (Phase 0)
No dependencies - built first.

- **test isolation**: the other phases run the same test modules.

### Core Layer (Phase 1)
- **gateguard state**: Depends on [test isolation]

### Integration Layer (Phase 2)
- **parallel marks and changelog**: Depends on [gateguard state]

## Implementation Phases

### Phase 0: Foundation
**Goal**: the tests do not depend on the shell that runs them.

**Tasks**:
- [ ] Remove each `GATEGUARD_*` variable from the environment in `hooks/tests/test_deny_first_line.py`, `hooks/tests/test_dispatch.py`, `hooks/tests/test_loop_fixtures.py` and `hooks/tests/test_gateguard_fact_force.py` (no deps) - Acceptance: with `GATEGUARD_BASH_EXTRA_DESTRUCTIVE='('` exported, `python3 -m unittest discover -s hooks/tests -p "<module>.py"` passes for each of the four modules; before the change it fails for each of them.

**Exit Criteria**: the four modules pass with the variable set and with the variable absent.

### Phase 1: Core
**Goal**: the pruner deletes gateguard state only.

**Tasks**:
- [ ] Add `resolve_state_dir` in `hooks/gateguard_fact_force.py` and use it for `STATE_DIR` (depends on: Phase 0) - Acceptance: `TestResolveStateDir` covers unset, empty, blank, `~/x`, relative and absolute values, and a subprocess run with the empty value leaves an old `state-foo.json` in its working directory.
- [ ] Add `is_gateguard_state` and use it in `prune_stale_state_files`; prune leftover temporary files (depends on: the task above) - Acceptance: `TestPruneDeletesOnlyGateguardState` proves that these old files stay: `state-foo.json` with `{"a": 1}`, with a `checked` list but no `last_active`, with `last_active` set to `true`, with bytes that are not UTF-8, a symbolic link to valid state, `state-foo.json.tmp.backup`, `state-foo.json.tmp`. It proves that these old files go: valid state, and a file named by `tempfile.mkstemp` with the prefix of gateguard. A file that is not old stays in each case.

**Exit Criteria**: `python3 -m unittest discover -s hooks/tests -p "test_gateguard_state.py"` passes.

### Phase 2: Integration
**Goal**: no mark is lost, and the changes are recorded.

**Tasks**:
- [ ] Add `state_lock` and hold it in `mark_checked` and in the heartbeat of `is_checked`; replace the paragraph "Concurrency (accepted limitation)" of the module docstring with one that describes the lock (depends on: Phase 1) - Acceptance: `TestParallelMarks` starts 20 hook processes at the same time, each with another file path and the same session id, in 10 rounds with a new state directory each; each round ends with 20 marks. A second test sets the module's `fcntl` to `None` and proves that one call still marks its target.
- [ ] Pin the message for a directory that cannot be written (depends on: the task above) - Acceptance: `TestUnwritableStateDirectory` runs `hooks/dispatch.py` with a read-only state directory, gets exit code 2, and finds the path of the directory and `gateguard_fact_force` on stderr. The test is skipped for the root user.
- [ ] Add the entries to `CHANGELOG.md` under `[Unreleased]`, category Fixed (depends on: the tasks above) - Acceptance: one line each for the empty directory setting, the leftover files and the lost marks.

**Exit Criteria**: `dev/bin/release-checks` passes.

## Test Strategy

### Critical Scenarios
- **Happy path**: 20 parallel first edits of one session → Expected: 20 marks, and each retry passes.
- **Edge case**: `GATEGUARD_STATE_DIR` is a blank → Expected: the default directory is used and no file of the working directory is touched.
- **Error case**: the state directory is read-only → Expected: the call is blocked and the message names the directory.

## Risks

- **The lock blocks a call**: the lock is held for one small write, and the dispatcher blocks a call that takes more than 4 s and names the check.
- **An old state file of an earlier release stays**: earlier releases write the same two keys, so the content rule fits them.
- **`flock` is not reliable on a network file system**: an error falls back to the present behavior, and the only loss is one mark.
