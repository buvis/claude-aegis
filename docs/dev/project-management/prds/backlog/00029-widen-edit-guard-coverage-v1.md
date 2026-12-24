---
catchup: force
default_model: opus
model_tier_rationale: the pairing of old and new marker codes is a new rule where a wrong pair lets a wider suppression pass
---

# Widen the coverage of the edit guards

Source: `docs/dev/project-management/intake/processed/00023-qa-round-2026-12-14/discovery.md` (P7)
Scope: repo

## Overview

### Problem Statement

The guards on Edit, Write and MultiEdit compare exact spellings (QA findings B11, B14, B15, B16, A22, A24). `Biome.json`, `.flake8` and an upper-case `# NOQA` pass. An edit that turns a marker with a code into a marker for all codes passes. A plugin path with a space blocks each call, because `hooks.json` does not quote it.

### Target Users

People who rely on the linter rules of their project, and users with a space in the plugin path.

### Success Metrics

- Each row of the table is a named test with the wanted verdict.
- Each present test of the three check modules passes without a change, except the tests that hold the list of blocked code points (Phase 0 names them).

### Edits and verdicts

| Edit | Today | Wanted |
|---|---|---|
| Write of `Biome.json`, the same name in capitals, `.ESLintrc.json`, or through a link to `biome.json` | pass | deny |
| Write of `.flake8`, `.mypy.ini`, `.golangci.yml`, `stylelint.config.js`, `.markdownlint.jsonc`, `.prettierrc.toml` | pass | deny |
| New `ruff.toml` with only a version pin, or empty, below a `pyproject.toml` with `[tool.ruff]` | pass | deny |
| New `ruff.toml` with only a version pin, no such section | pass | pass |
| New `# NOQA`, `/* @ts-ignore */`, `/* biome-ignore lint: x */`, `#[expect(dead_code)]`, `@Suppress("X")` | pass | deny |
| `# noqa: E501` to `# noqa`, or to `# noqa: E501, F401` | pass | deny |
| `# noqa: E501, F401` to `# noqa: E501` | pass | pass |
| New text with U+200E, U+200F, U+061C, U+00AD, U+034F, U+206A, U+FFA0 or U+FFF9 | pass | deny |
| Any call with the plugin in `plug in root` | block | verdict of the checks |

## Functional Decomposition

### Capability: Start from any path

#### Feature: Quote the hook commands
- **Description**: The hooks work from a path with a space.
- **Inputs**: `hooks/hooks.json`.
- **Outputs**: `python3 "${CLAUDE_PLUGIN_ROOT}/hooks/dispatch.py"` in three entries, and the same form for `nag_sweep_fix.py`.
- **Behavior**: a test copies `hooks/` to a directory with a space in its name, replaces the placeholder, runs each command with `sh -c` and a harmless payload, and expects exit code 0.

### Capability: Linter configuration

#### Feature: Compare the given and the real name
- **Description**: Another letter case and a link do not pass.
- **Inputs**: `file_path`.
- **Outputs**: a denial when one of the two names is protected.
- **Behavior**: compare the lower-case last part of the given path and of its real path, with each link resolved. A link to a protected file is denied, and so is a protected name that is itself a link. The message names the given file.

#### Feature: Know the names that each tool reads
- **Description**: `PROTECTED_BASENAMES` gets the names that are missing.
- **Inputs**: the lower-case name.
- **Outputs**: protected or not.
- **Behavior**: add these names. They come from the documentation of each tool (read 2026-12-24). ESLint does not read `.eslintrc.mjs`, so it is not in the list.
  - Stylelint: `.stylelintrc` with `.js .mjs .cjs .yaml`; `stylelint.config` with `.js .mjs .cjs .ts`
  - Prettier: `.prettierrc` with `.json5 .ts .mjs .mts .cts .toml`; `prettier.config` with `.ts .mts .cts`
  - Markdownlint: `.markdownlint` with `.jsonc .yml .cjs .mjs`; `.markdownlint-cli2` with `.jsonc .yaml .cjs .mjs`
  - Biome: `.biome.json`, `.biome.jsonc`. ShellCheck: `shellcheckrc`. flake8: `.flake8`. mypy: `mypy.ini .mypy.ini`
  - golangci-lint: `.golangci` with `.yml .yaml .toml .json`. pylint: `pylintrc .pylintrc pylintrc.toml .pylintrc.toml`
  - pyright: `pyrightconfig.json`. oxlint: `.oxlintrc.json .oxlintrc.jsonc oxlint.config.ts oxlint.config.mts`

#### Feature: Protect the ruff section of a project file
- **Description**: A new ruff file replaces the `[tool.ruff]` section of `pyproject.toml`, and with it the rules.
- **Inputs**: a call that creates `ruff.toml` or `.ruff.toml`.
- **Outputs**: a denial, also for an empty file or one with only a version pin.
- **Behavior**: when the file does not exist, look for `pyproject.toml` in its directory and in each parent directory. Deny when one of them has a line that matches `^\s*\[tool\.ruff[\].]`. Skip a file that cannot be read. An existing file with only a pin keeps the present rule. Standard library only: Python 3.10 has no TOML parser.

### Capability: Suppression markers

#### Feature: Match what each linter accepts
- **Description**: The patterns follow the forms of the tools.
- **Inputs**: the old and the new text.
- **Outputs**: the markers of each text.
- **Behavior**: change `SUPPRESSION_PATTERNS` so. Letter case is ignored only for `noqa`: flake8 and ruff accept `# NOQA`, and bandit and mypy do not accept other cases of their markers.
  - `noqa` in each letter case, also behind `ruff:` and `flake8:`; ruff also `# ruff: ignore[`, `# ruff: file-ignore[` and `# ruff: disable[`; pylint also `disable-next`
  - `eslint-disable`, `eslint-disable-line` and `eslint-disable-next-line` behind `//` or `/*`
  - `biome-ignore`, `biome-ignore-all` and `biome-ignore-start` behind `//` or `/*`
  - `@ts-ignore` and `@ts-expect-error` behind `//`, `///` or `/*`, and at the start of a line of a block comment (TypeScript 5.9 accepts these); `@ts-nocheck` behind `//` or `///`
  - Rust `#[expect(` and `#![expect(`; Kotlin `@Suppress(`; clang-tidy `NOLINT NOLINTNEXTLINE NOLINTBEGIN` behind `//` or `/*`

#### Feature: Compare the codes of a marker
- **Description**: A marker that covers more than before counts as new. A marker that covers less does not.
- **Inputs**: for each label, the markers of the old and the new text, each with its set of codes. An empty set means all codes.
- **Outputs**: the added markers, with their label.
- **Behavior**: the codes are the names after the marker: in brackets or parentheses, after `:` or `=`, or as a list after an `eslint-disable` form. Text after `--`, a second `#` or a reason is not a code. For each label: first remove pairs with equal sets. Then give each remaining new marker, the widest first, one remaining old marker that covers it: the old set is empty, or the new set is not empty and is a subset of the old one. A new marker without such a partner is added. The rule applies to Edit, to each edit of MultiEdit, and to Write against the file on disk.

### Capability: Invisible characters

#### Feature: Add the missing code points
- **Description**: More characters that nobody can see are denied.
- **Inputs**: the written text.
- **Outputs**: the present report.
- **Behavior**: add to `BLOCKED_RANGES`: U+00AD, U+034F, U+061C, U+17B4 to U+17B5, U+200E to U+200F, U+2065, U+206A to U+206F, U+FFA0, U+FFF9 to U+FFFB, U+1D173 to U+1D17A. U+200D and the variation selectors stay allowed.

## Structural Decomposition

### Repository Structure

```
CHANGELOG.md                                    # user-visible entries
rules/
└── coding-style.md                             # tools and languages that the hooks know
hooks/
├── hooks.json                                  # Maps to: Start from any path
├── protect_config.py                           # Maps to: Linter configuration
├── block_suppression_markers.py                # Maps to: Suppression markers
├── block_invisible_unicode.py                  # Maps to: Invisible characters
└── tests/
    ├── test_hooks_json.py                      # quoted commands, path with a space
    ├── test_protect_config.py                  # rows of the table
    ├── test_block_suppression_markers.py       # rows of the table
    └── test_block_invisible_unicode.py         # rows of the table
```

### Module: linter configuration
- **Maps to capability**: Linter configuration
- **Location**: `hooks/protect_config.py`
- **Responsibility**: keep the rules of a project as they are.
- New symbols: `protected_name`, `has_ruff_section`, `TestOtherSpellingsOfAName`, `TestNamesOfEachTool`, `TestRuffSectionOfAProject`

### Module: suppression markers
- **Maps to capability**: Suppression markers
- **Location**: `hooks/block_suppression_markers.py`
- **Responsibility**: find a marker that covers more than before.
- New symbols: `find_markers`, `added_markers`, `TestFormsOfEachLinter`, `TestCodesOfAMarker`
- **Exports**: `added_markers(old_text, new_text)` - label and count, the result shape of `diff_added`, which it replaces together with `count_markers`

### Module: start and characters
- **Maps to capability**: Start from any path, Invisible characters
- **Location**: `hooks/hooks.json`, `hooks/block_invisible_unicode.py`
- **Responsibility**: start the hooks, and list the denied characters.
- New symbols: `TestPluginPathWithASpace`, `TestMoreInvisibleCharacters`, `test_blocked_ranges_hold_exactly_the_expected_entries`

## Dependency Graph

### Foundation Layer (Phase 0)
No dependencies - built first.

- **start and characters**

### Core Layer (Phase 1)
- **linter configuration**, **suppression markers**: no dependency on each other

### Integration Layer (Phase 2)
- **rule file and changelog**: Depends on [linter configuration, suppression markers]

## Implementation Phases

### Phase 0: Foundation
**Goal**: the hooks start from any path, and the character list is complete.

**Tasks**:
- [ ] Quote the four commands in `hooks/hooks.json` (no deps) - Acceptance: `TestPluginPathWithASpace` fails on the unquoted form and passes on the quoted one; the present tests of `test_hooks_json.py` pass.
- [ ] Add the code points to `BLOCKED_RANGES` (no deps) - Acceptance: `TestMoreInvisibleCharacters` denies the first and last code point of each new range and allows U+200D, U+FE0F and U+2070. In `hooks/tests/test_block_invisible_unicode.py`, `EXPECTED_RANGES` gets the new ranges, `test_blocked_ranges_hold_exactly_the_twelve_entries` becomes `test_blocked_ranges_hold_exactly_the_expected_entries` and compares the two lists only, and `test_allows_neighbours_outside_each_range` loses U+2065 and U+206A, which are blocked now, and gets U+2070.

**Exit Criteria**: `python3 -m unittest discover -s hooks/tests -p "test_hooks_json.py"` passes.

### Phase 1: Core
**Goal**: names and markers are compared by meaning.

**Tasks**:
- [ ] Add `protected_name` and the names to `hooks/protect_config.py` (no deps) - Acceptance: `TestOtherSpellingsOfAName` covers letter case, a link to a protected file and a protected name that is a link; `TestNamesOfEachTool` holds each name of the list and allows `.eslintrc.mjs` and `pyproject.toml`.
- [ ] Add `has_ruff_section` to `hooks/protect_config.py` (depends on: the task above) - Acceptance: `TestRuffSectionOfAProject` covers `[tool.ruff]` and `[tool.ruff.lint]` in the same and in a parent directory, `[tool.ruffian]` (pass), no project file (pass), and an existing file with only a pin (pass).
- [ ] Change the patterns of `hooks/block_suppression_markers.py` (no deps) - Acceptance: `TestFormsOfEachLinter` holds each form of the feature, and allows `# NoSec` and `# Type: ignore`.
- [ ] Add `find_markers` and `added_markers` (depends on: the task above) - Acceptance: `TestCodesOfAMarker` holds the three `noqa` rows, the same three steps for `type: ignore[...]`, `eslint-disable-line`, `pylint: disable=` and `#[allow(...)]`, a move of a marker to another line (pass), and two markers of which one gets wider (deny, count 1).

**Exit Criteria**: the test modules of the two hooks pass on Python 3.10 and 3.13.

### Phase 2: Integration
**Goal**: the rule file and the changelog match.

**Tasks**:
- [ ] Update `rules/coding-style.md` and `CHANGELOG.md` (depends on: Phase 1) - Acceptance: the rule file names the added tools and Kotlin, and says that `pyproject.toml setup.cfg tox.ini tsconfig.json package.json` are not protected because they hold other settings too. The changelog has one Fixed line for each of the four capabilities.

**Exit Criteria**: `dev/bin/release-checks` passes.

## Test Strategy

### Critical Scenarios
- **Happy path**: an edit that removes the second code from `# noqa: E501, F401` → Expected: allowed.
- **Edge case**: `ruff.toml` is a link to a file with another name → Expected: denied.
- **Error case**: a parent `pyproject.toml` that is not UTF-8 → Expected: no exception; the file is skipped.

## Risks

- **A file on a disk that knows letter case is denied by mistake** (`Biome.json` beside `biome.json`): such pairs are rare, and the denial says what to do.
- **U+200E and U+200F are legitimate in right-to-left text**: the hook accepts this cost for U+200C already. `BLOCKED_RANGES` is the one constant to narrow.
- **A code list is read wrongly**: a wrong reading can cost a false denial, and the message names the marker.
