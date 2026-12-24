---
catchup: force
eligibility: test -f docs/dev/project-management/prds/done/00026-gate-destructive-commands-by-words-v1.md
default_model: opus
model_tier_rationale: moves two blocking guards to another reading; equivalence of the verdicts decides correctness
---

# Bound the scan time of a large command

Source: `docs/dev/project-management/intake/processed/00023-qa-round-2026-12-14/discovery.md` (P5)
Scope: repo

## Overview

### Problem Statement

A watchdog blocks a call when its checks need more than 4 s. Large but harmless commands reach that limit, because some patterns are quadratic (QA findings B7, B8, B10, B21, A11). Measured on 2026-12-24 with 60 KB of text, one check alone:

| Check | Shape | Time |
|---|---|---|
| `validate_commit_msg` | `git ` repeated | more than 3 s |
| `block_working_document_redirects` | `>` repeated | more than 3 s |
| `block_working_document_redirects` | `tee ` repeated | 1.3 s |
| `gateguard_fact_force` | `find ` repeated | 2.7 s |
| `gateguard_fact_force` | 60 `eval` words before the text | more than 3 s |

`prefer_tools` and `block_poll_loops` need less than 0.5 s for 300 KB of each shape. PRDs 00025 and 00026 replace the two scans of gateguard. This PRD moves the other two checks to the scanner, makes the Unicode scan fast, and adds one test for the whole call.

### Target Users

Agents that send a large here-document or a large inline payload, and get a block for it.

### Success Metrics

- One Bash call through `hooks/dispatch.py`, with all its checks, needs less than 2 s for 300 KB of each shape in `TestLargeCommandsFinish`.
- Each present test of the changed modules passes without a change, except the four `_is_blocked` calls of `TestIsBlocked`, which use `BLOCKED_RE`.

## Functional Decomposition

### Capability: Find a commit by its words

#### Feature: Commit check
- **Description**: `validate_commit_msg` looks at a message only when the command runs `git commit`.
- **Inputs**: the Bash command.
- **Outputs**: the present verdicts and messages.
- **Behavior**: replace the search with `GIT_COMMIT_RE` by: one record of `git_calls(read_commands(command).commands)` has the subcommand `commit`. The message is still taken from the text with `MSG_FLAG_RE` and `HEREDOC_TRIGGER_RE`; PRD 00028 changes that part.
- **Verdict that becomes an allow**: a command that only names a commit command in quotes or in a here-document that no shell reads (finding A18).

#### Feature: Reminder after a fix commit
- **Description**: `nag_sweep_fix` finds the commit in the same way.
- **Inputs**: the command and its output.
- **Outputs**: the short hash or `None`, as today.
- **Behavior**: `is_fix_commit` uses the same rule and keeps the check of the output. The catch-all of `main` stays: this hook never blocks.

### Capability: Read redirect targets from the scanner

#### Feature: Working-document redirects
- **Description**: The guard looks at the real targets and not at the text.
- **Inputs**: the Bash command.
- **Outputs**: the present verdicts and messages.
- **Behavior**: for each command of `read_commands(command).commands`: a redirect with one of the operators `> >> >| &> &>> <> >&` whose target matches `WORKING_DIR_RE` gives `REDIRECT_MSG`; a call of `tee` (`invocations`) with an argument that matches gives `TEE_MSG`. A redirect is reported before a `tee`. A text that was not parsed goes through the coarse reading.
- **Notes**: `REDIRECT_RE`, `TEE_RE`, `_SHELLS`, `_SHELL_RUNNERS`, `_ESCAPED_QUOTE_RE`, `_COMMENT_OR_HEREDOC_RE`, `_in_spans`, `_spans_untrusted` and `_is_nested_shell_payload` go away.
- **Verdicts that become an allow**: the text of a redirect in a here-document that no shell reads, in a comment, and in quotes also when the command has an escaped quote, a comment or a here-document elsewhere.

### Capability: Scan written text fast

#### Feature: One character class
- **Description**: `block_invisible_unicode` finds the characters with one compiled pattern.
- **Inputs**: the written text.
- **Outputs**: the same violations, with the same offsets.
- **Behavior**: build the pattern from `BLOCKED_RANGES` at import and use it in `find_violations`. `BLOCKED_RANGES` stays the one constant to change. `_is_blocked` goes away; only the class `TestIsBlocked` still calls it, and that class matches `BLOCKED_RE` instead.

### Capability: Prove the limit

#### Feature: One time limit for the whole call
- **Description**: A test measures the call that the host makes.
- **Inputs**: 300 KB of each shape: one quoted argument, one word, one here-document body, 60 `eval` words before the text, and each of these repeated: `git `, `find `, `>`, `tee `, `& `, `;`, `'a' `, `$(a) `, `# x` lines, `-m ` after `git commit `, `while `.
- **Outputs**: less than 2 s for each call.
- **Behavior**: the test runs `hooks/dispatch.py` as a script, with no `GATEGUARD_*` variable of the caller and a new state directory. It asserts the time and that stderr does not hold the message of the watchdog. The verdict may be a block of another check (`prefer_tools` denies `find`). The payload limits of `read_commands` (64 payloads, 1,000,000 characters) bound the `eval` shape.

## Structural Decomposition

### Repository Structure

```
CHANGELOG.md                                        # user-visible entries
hooks/
├── validate_commit_msg.py                          # Maps to: Find a commit by its words
├── nag_sweep_fix.py                                # Maps to: Find a commit by its words
├── block_working_document_redirects.py             # Maps to: Read redirect targets
├── block_invisible_unicode.py                      # Maps to: Scan written text fast
└── tests/
    ├── test_scan_time.py                           # new: Maps to: Prove the limit
    ├── test_validate_commit_msg.py                 # rows of finding A18
    ├── test_nag_sweep_fix.py                       # one row in quotes
    ├── test_block_working_document_redirects.py    # rows of finding A18
    └── test_block_invisible_unicode.py             # one timing test, TestIsBlocked uses BLOCKED_RE
```

### Module: commit checks
- **Maps to capability**: Find a commit by its words
- **Location**: `hooks/validate_commit_msg.py`, `hooks/nag_sweep_fix.py`
- **Responsibility**: act on a real commit only.
- New symbols: `TestTextThatOnlyNamesACommit`, `read_commands`, `git_calls`, `invocations`

### Module: redirect guard
- **Maps to capability**: Read redirect targets from the scanner
- **Location**: `hooks/block_working_document_redirects.py`
- **Responsibility**: keep shell writes out of the two document trees.
- New symbols: `WRITE_OPERATORS`, `TestTextThatOnlyNamesARedirect`

### Module: Unicode scan
- **Maps to capability**: Scan written text fast
- **Location**: `hooks/block_invisible_unicode.py`
- **Responsibility**: find blocked characters in linear time.
- New symbols: `BLOCKED_RE`

### Module: time test
- **Maps to capability**: Prove the limit
- **Location**: `hooks/tests/test_scan_time.py`
- **Responsibility**: hold the limit for each later change.
- New symbols: `test_scan_time`, `TestLargeCommandsFinish`

`read_commands`, `git_calls` and `invocations` come from PRD 00025.

## Dependency Graph

### Foundation Layer (Phase 0)
PRDs 00024 to 00026 are done - the frontmatter check waits for them.

- **Unicode scan**: no dependencies

### Core Layer (Phase 1)
- **commit checks**, **redirect guard**: Depends on [`read_commands`]

### Integration Layer (Phase 2)
- **time test**: Depends on [Unicode scan, commit checks, redirect guard]

## Implementation Phases

### Phase 0: Foundation
**Goal**: a large write is scanned fast.

**Tasks**:
- [ ] Use one compiled character class in `hooks/block_invisible_unicode.py` (no deps) - Acceptance: `TestIsBlocked` keeps its code points and its verdicts and matches `BLOCKED_RE`; the other present tests pass without a change; and 10 MB of plain text takes less than 1 s.

**Exit Criteria**: `python3 -m unittest discover -s hooks/tests -p "test_block_invisible_unicode.py"` passes.

### Phase 1: Core
**Goal**: the two guards read commands, not text.

**Tasks**:
- [ ] Find the commit with `git_calls` in `hooks/validate_commit_msg.py` and `hooks/nag_sweep_fix.py` (depends on: Phase 0) - Acceptance: `TestTextThatOnlyNamesACommit` allows `echo 'git commit -m "wip"'`, `rg "git commit -m wip" src`, and `cat > t.py <<'EOF'` with `git commit -m "wip"`; it denies `bash -c 'git commit -m "wip"'` and `git add a;git commit -m "wip"`. The reminder comes after `(git commit -m "fix: a")` and not after `echo "git commit"` with a matching output.
- [ ] Read targets from the scanner in `hooks/block_working_document_redirects.py` (depends on: Phase 0) - Acceptance: `TestTextThatOnlyNamesARedirect` allows `cat > a.sh <<'EOF'` with `echo x > docs/dev/tmp/y`, and `echo a # > docs/dev/tmp/y`; it denies `bash <<'EOF'` with that line. The present classes pass without a change.

**Exit Criteria**: the test modules of the three hooks pass on Python 3.10 and 3.13.

### Phase 2: Integration
**Goal**: the whole call stays below the limit.

**Tasks**:
- [ ] Add `hooks/tests/test_scan_time.py` (depends on: Phase 1) - Acceptance: `TestLargeCommandsFinish` holds one subtest for each shape. When a shape needs more than 2 s because of a check that this PRD does not name, make that scan linear with no change of a verdict.
- [ ] Add one Fixed line for the time and one for the harmless text to `CHANGELOG.md` under `[Unreleased]` (depends on: the task above) - Acceptance: the lines name the effect for the user.

**Exit Criteria**: `dev/bin/release-checks` passes.

## Test Strategy

### Critical Scenarios
- **Happy path**: a here-document of 300 KB → Expected: a verdict in less than 2 s.
- **Edge case**: a script with a commit command in a quoted here-document → Expected: allowed.
- **Error case**: `echo "x > docs/dev/tmp/y` with an open quote → Expected: denied, as today.

## Risks

- **2 s is an estimate for the CI machines**: it is half of the limit of the watchdog. When a CI cell measures more for a linear scan, raise the test limit to 3 s and write the measured value beside it.
- **A guard gets weaker on the way to the scanner**: the present test classes hold the nested shells, the escaped quotes and the open quotes, and they do not change.
