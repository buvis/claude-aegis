---
catchup: force
eligibility: test -f docs/dev/project-management/prds/done/00028-widen-bash-guard-coverage-v1.md && test -f docs/dev/project-management/prds/done/00029-widen-edit-guard-coverage-v1.md
default_model: sonnet
model_tier_rationale: message text and documents with exact wording given here; the tests pin each line
---

# Correct the messages and the documents

Source: `docs/dev/project-management/intake/processed/00023-qa-round-2026-12-14/discovery.md` (P8)
Scope: repo

## Overview

### Problem Statement

Some messages tell the agent to do a thing that it cannot do, and some documents say what the code does not do (QA findings B17, B18, B19, B30, B31, B32, B34, B36 to B41, A34, A36, A38, A39, A44). The poll-loop denial names the retired `TaskOutput` tool. The reminder names `/sweep-fix`, which the plugin does not ship. Four denials start with `BLOCKED:`, although the changelog says that denials start with the recovery step. This PRD runs last, so that the documents describe the final behavior.

### Target Users

Agents that read a denial and must act on it, and people who read the README before they install the plugin.

### Success Metrics

- Line 1 of each denial is the recovery step, pinned in `test_deny_first_line.py` for each of the nine checks.
- `rg TaskOutput hooks README.md rules skills` finds nothing.
- `TestReadmeListsEachCheck` fails when a routed check has no row in the README.

## Functional Decomposition

### Capability: Denials

#### Feature: Start with the recovery step and name the policy
- **Description**: The first line says what to do. The last line says where the rule is.
- **Inputs**: a denied call.
- **Outputs**: the message.
- **Behavior**: use these first lines. The `BLOCKED:` line comes next, with its present details.

  | Check | Line 1 | Policy line |
  |---|---|---|
  | `validate_commit_msg`, format | ``Rewrite the subject as `<type>(<scope>): <lowercase description>` and commit again.`` | `aegis/rules/development-workflow.md (Commit Messages section)` |
  | `validate_commit_msg`, period | `Remove the period at the end of the subject and commit again.` | same |
  | `validate_commit_msg`, boilerplate | `Remove the trailer or the generated-by text and commit again.` | same |
  | `validate_commit_msg`, here-document | ``Commit again with a single-line `git commit -m "<message>"`.`` | same |
  | `protect_config` | `Fix the source code and leave <name> as it is.` | `aegis/rules/coding-style.md (Linter Configs section)` |
  | `block_suppression_markers` | `Fix the cause of the warning and remove the marker, then retry.` | `aegis/rules/coding-style.md (Warnings section)` |
  | `block_invisible_unicode` | `Remove the invisible characters and retry.` | `aegis/rules/coding-style.md (Invisible Unicode section)` |
  | `block_poll_loops` | `Wait for the completion notification of the background task, then Read its output file.` | `aegis/rules/tools.md` |

  `gateguard_fact_force` keeps its first line. Each of its messages ends with ``How to answer: the `aegis:gateguard` skill.`` Its closing line for a Bash command and for a new file does not say "from the file itself": `Unattended: gather the facts, present them, retry once; if still denied, skip and record the denial`.

#### Feature: Fit the advice to a `cat` that writes
- **Description**: `cat > file` and a `cat` with a here-document write a file, so Read is the wrong advice (B31).
- **Inputs**: a denied `cat` with a write redirect or with `<<`.
- **Outputs**: line 1: `Use the Write tool to create the file.`
- **Behavior**: only the first line changes. A `cat` with a file argument and no write keeps the present advice.

### Capability: Reminder and preview

#### Feature: Give advice that works for everybody
- **Description**: The reminder after a fix commit does not depend on a skill.
- **Inputs**: a fix commit.
- **Outputs**: `Commit <sha> looks like a fix. Search the codebase for the same bug pattern. If the /sweep-fix skill is installed, you can run /sweep-fix <sha>.`
- **Behavior**: `nag_sweep_fix` honors both flags. With its name in `BUVIS_DISABLED_HOOKS` it prints the usual warning and no reminder. With `BUVIS_HOOK_DRY_RUN` it prints `[DryRun] nag_sweep_fix would remind: <text>` on stderr and no reminder.

#### Feature: Shorten the preview
- **Description**: A dry run shows at most 200 characters of the command, so a long command with a secret does not reach the log as a whole (B30).
- **Inputs**: `ctx["target"]` in `emit`.
- **Outputs**: the first 200 characters; when text was cut, `... (<n> characters)` follows.
- **Behavior**: `emit` in `hooks/lib/hook_flags.py`. Shorter targets stay as they are.

### Capability: Documents

#### Feature: Make the README, the skill, the rules and the changelog true
- **Description**: Each statement matches the code after PRDs 00023 to 00029.
- **Inputs**: the files of the tree.
- **Outputs**: corrected text.
- **Behavior**:
  - README table: `prefer_tools` names the exception for `cmd | head` and `cmd | tail`; the suppression row names the languages (Rust, Python, JavaScript, TypeScript, CSS, Java, Kotlin, Go, C, C++) and no number; `protect_config` has no number; the Monitor tool is in each row that `ROUTES` gives it; the poll-loop row names the notification (B39, B41, A44)
  - README exemptions of gateguard: the temporary directories, `docs/dev/tmp/`, `scratchpad/`, documents (B32)
  - README flags: `nag_sweep_fix` honors both flags; a disabled hook only warns, and a dry run shows what a hook would do (B37, B38); a preview shows up only in the hook events of the host, for example with `claude --include-hook-events`, and not in the session (A38)
  - README reminder: a quiet commit (`git commit -q`) gets no reminder, because git prints no summary (A34)
  - README skill: denials name the skill; the investigation uses `rg` and Read, not Grep and Glob (B41, A36)
  - README Unicode paragraph: the code points of PRD 00029, or a link to `BLOCKED_RANGES`
  - `rules/coding-style.md`: a new section "Invisible Unicode section" with the rule, the reason, the exceptions (U+200D, variation selectors, a leading byte order mark) and the place of the list
  - `rules/tools.md`: no `TaskOutput`
  - `skills/gateguard/SKILL.md`: the same triggers and exemptions as the code
  - `CHANGELOG.md`: in the section 0.5.0, "starts 1 instead of 4" becomes "starts 1 instead of 3" (B36)

#### Feature: Stop the drift of the hook table
- **Description**: A test ties the README to the routes (B34).
- **Inputs**: `ROUTES` in `hooks/dispatch.py` and the table in `README.md`.
- **Outputs**: a failed test for a missing check or a missing tool name.
- **Behavior**: for each check, the README has one table row with its file name, and the row names each tool of its routes.

## Structural Decomposition

### Repository Structure

```
CHANGELOG.md                                    # user-visible entries, one corrected number
README.md                                       # Maps to: Documents
rules/
├── coding-style.md                             # Maps to: Documents
└── tools.md                                    # Maps to: Documents
skills/
└── gateguard/
    └── SKILL.md                                # Maps to: Documents
hooks/
├── validate_commit_msg.py                      # Maps to: Denials
├── protect_config.py                           # Maps to: Denials
├── block_suppression_markers.py                # Maps to: Denials
├── block_invisible_unicode.py                  # Maps to: Denials
├── block_poll_loops.py                         # Maps to: Denials
├── gateguard_fact_force.py                     # Maps to: Denials
├── prefer_tools.py                             # Maps to: Denials
├── nag_sweep_fix.py                            # Maps to: Reminder and preview
├── lib/
│   └── hook_flags.py                           # Maps to: Reminder and preview
└── tests/
    ├── test_deny_first_line.py                 # line 1 and policy of each denial
    ├── test_gateguard_fact_force.py            # closing lines of the gateguard messages
    ├── test_block_poll_loops.py                # new message text
    ├── test_block_invisible_unicode.py         # new message text
    ├── test_prefer_tools.py                    # advice for a cat that writes
    ├── test_nag_sweep_fix.py                   # new text, both flags
    ├── test_hook_flags.py                      # short preview
    └── test_readme.py                          # new: README against ROUTES
```

### Module: denials
- **Maps to capability**: Denials
- **Location**: the seven check modules of the tree
- **Responsibility**: say first what to do.
- New symbols: `CAT_WRITE_ADVICE`, `TestEachDenialNamesItsPolicy`, `TestCatThatWrites`

### Module: reminder and preview
- **Maps to capability**: Reminder and preview
- **Location**: `hooks/nag_sweep_fix.py`, `hooks/lib/hook_flags.py`
- **Responsibility**: remind, and preview without a flood of text.
- New symbols: `PREVIEW_LIMIT`, `TestReminderHonorsTheFlags`, `TestPreviewIsShort`

### Module: documents
- **Maps to capability**: Documents
- **Location**: `README.md`, `rules/coding-style.md`, `rules/tools.md`, `skills/gateguard/SKILL.md`, `CHANGELOG.md`, `hooks/tests/test_readme.py`
- **Responsibility**: describe the code as it is.
- New symbols: `test_readme`, `TestReadmeListsEachCheck`

## Dependency Graph

### Foundation Layer (Phase 0)
PRDs 00028 and 00029 are done - the frontmatter check waits for them.

- **reminder and preview**

### Core Layer (Phase 1)
- **denials**: no dependency on Phase 0

### Integration Layer (Phase 2)
- **documents**: Depends on [reminder and preview, denials]

## Implementation Phases

### Phase 0: Foundation
**Goal**: the reminder and the preview are right.

**Tasks**:
- [ ] Change the text of `hooks/nag_sweep_fix.py` and honor both flags (no deps) - Acceptance: `TestReminderHonorsTheFlags` covers each flag alone and none; the tests that pin the old text pin the new one.
- [ ] Limit the preview in `hooks/lib/hook_flags.py` (no deps) - Acceptance: `TestPreviewIsShort` covers 200 and 201 characters.

**Exit Criteria**: `python3 -m unittest discover -s hooks/tests -p "test_hook_flags.py"` passes.

### Phase 1: Core
**Goal**: each denial starts with the recovery step.

**Tasks**:
- [ ] Change the messages of the table, each with its policy line (no deps) - Acceptance: `test_deny_first_line.py` has one row for each line of the table and for the four checks that keep their first line; `TestEachDenialNamesItsPolicy` finds a `rules/` path, or the skill for gateguard, in each denial, and checks that the named file and section exist. In `hooks/tests/test_gateguard_fact_force.py`, the class `TestLineOneAndClosingLine` expects the skill line as the last line and the `Unattended:` line directly before it, with the short text for a Bash command and for a new file.
- [ ] Give the Write advice in `hooks/prefer_tools.py` (no deps) - Acceptance: `TestCatThatWrites` covers `cat > a <<'X'`, `cat <<X`, `cat a > b` (Write), and `cat a` (Read); `test_loop_fixtures.py` passes without a change.

**Exit Criteria**: `python3 -m unittest discover -s hooks/tests -p "test_deny_first_line.py"` passes.

### Phase 2: Integration
**Goal**: the documents describe the code.

**Tasks**:
- [ ] Add `hooks/tests/test_readme.py` (no deps) - Acceptance: `TestReadmeListsEachCheck` fails when one row or one tool name is removed from a copy of the README.
- [ ] Correct the documents of the feature (depends on: Phase 0, Phase 1) - Acceptance: each point of the list is in the named file, and the two `rg` checks of the Success Metrics and of the README test hold.
- [ ] Add the entries to `CHANGELOG.md` under `[Unreleased]` and correct the number in 0.5.0 (depends on: the tasks above) - Acceptance: one Changed line for the messages, one for the reminder and one for the preview.

**Exit Criteria**: `dev/bin/release-checks` passes.

## Test Strategy

### Critical Scenarios
- **Happy path**: `git commit -m "wip"` → Expected: line 1 tells how to write the subject.
- **Edge case**: `cat > notes.cfg <<'X'` → Expected: the advice names Write.
- **Error case**: `BUVIS_DISABLED_HOOKS=nag_sweep_fix` → Expected: a warning on stderr, no reminder, exit code 0.

## Risks

- **A test pins an old text that this PRD does not name**: change the test only when the old line is one of the lines above.
- **A preview hides the part that the reader wants**: the whole command is in the transcript of the session.
