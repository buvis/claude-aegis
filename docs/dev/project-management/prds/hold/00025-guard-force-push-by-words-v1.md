---
catchup: force
eligibility: test -f docs/dev/project-management/prds/done/00024-add-linear-shell-scanner-v1.md
default_model: opus
model_tier_rationale: a shared reading contract that three later PRDs consume, and a guard against lost remote history
---

# Read a force push from the words of the command

Source: `docs/dev/project-management/intake/processed/00023-qa-round-2026-12-14/discovery.md` (P3)
Scope: repo

## Overview

### Problem Statement

`block_force_push` splits a command with `shlex`, which does not see a separator that touches a word (QA findings B3 and A30). So a force push passes in usual one-liners, and a harmless `rm -f` after a push is denied. The table "Commands and verdicts" lists the measured cases.

PRD 00024 gives the scanner. This PRD adds the layer that the guards share: which commands a text runs, also through a nested shell, and which git subcommand a command calls.

### Target Users

Everybody whose agent can push: a force push must always take a deliberate action of a person.

### Success Metrics

- Each row of the table is a named test with the wanted verdict.
- Each present test of `test_block_force_push.py` passes without a change.

### Commands and verdicts

| Command | Today | Wanted |
|---|---|---|
| `echo a;git push -f`, `git push --force;echo done` | pass | deny |
| `(git push -f)`, `$(git push -f)`, `x=$(git push -f)` | pass | deny |
| `bash -c "git push -f"`, `eval "git push -f"` | pass | deny |
| `git push origin fix#12 --force` | pass | deny |
| `git push --mirror origin`, `git push --force-with` | pass | deny |
| `docker exec c git push -f`, `sudo -u bob git push -f` | deny | deny |
| `git push origin master`, then `rm -f build.log` on the next line or after `;` | deny | pass |
| `echo git push -f`, `git stash push -f` | deny | pass |
| `git push --force-if-includes` | pass | pass |

## Functional Decomposition

### Capability: Read what a command runs

#### Feature: Find the command word
- **Description**: One function gives the position of the command word behind assignments and wrappers.
- **Inputs**: `peel_words(words)`, with the words of a `Command`.
- **Outputs**: `(index, wrappers)`: the index of the command word (`len(words)` when there is none) and the skipped wrapper names.
- **Behavior**: the same rules and the same tables as `peel_command` has today, on words. One rule cannot move: `peel_command` skips a quoted word after a wrapper flag, and `words` holds no quotes. A wrapper is known by the last part of its path. PRD 00028 adds the flags with a separate value, which replaces that rule.

#### Feature: Find the calls of a program
- **Description**: One function returns each call of a named program.
- **Inputs**: `invocations(commands, *names)`.
- **Outputs**: a tuple of `Invocation`, a `NamedTuple` of `name: str`, `args: tuple[str, ...]` and `command: int` (the index of the command).
- **Behavior**: a word is a call when the last part of its path, in lower case, is one of the names, and it is the command word or it is not quoted. The names are in lower case, because the file system of macOS runs `RM` as `rm`. One `Command` gives at most its first 64 calls, so that `args` stays linear for a long line; the number of commands has no limit. So a push behind a program that runs commands is found (`docker exec c git push -f`). `args` are the words after it. There is one exception: when the command word is `echo`, `printf`, `rg` or `grep` (`TEXT_COMMANDS`) and the command is not `coarse`, only the command word itself can be a call.

#### Feature: Read nested payloads
- **Description**: One function returns the commands of a text and of each text that it hands to a shell.
- **Inputs**: `read_commands(text: str)`.
- **Outputs**: `Reading`, a `NamedTuple` of `commands: tuple[Command, ...]` (all texts, with `parent` and `previous` corrected to positions in this tuple), `texts: tuple[str, ...]` (the text and each payload) and `truncated: bool`.
- **Behavior**: a worklist that reads each distinct payload once. The payloads:
  - for each call of a shell (`SHELL_NAMES`: `bash sh zsh dash ksh ash mksh fish csh tcsh`): the argument of `-c`, with the flag rules of `_find_shell_c_payload`; the body of its here-document or here-string; and, when the command on the left of its pipe (`previous`) is `echo` or `printf`, the arguments of that command joined with spaces, or when it is `cat`, the body of its here-document or here-string
  - for each call of `eval`: its arguments joined with spaces
  - for each call of ssh: the words after the host, joined with spaces. The host is the first argument that is not a flag. The flags with a separate value are `-B -b -c -D -E -e -F -I -i -J -L -l -m -O -o -P -p -Q -R -S -W -w`
  - when the command word is `watch`: its arguments joined with spaces; `trap`: its first argument; `su`: the argument of `-c` or `--command`
  - Limits: 64 distinct payloads, and 1,000,000 characters of payloads together. Past a limit, reading stops and `truncated` is true. The length of a payload is added up before its text is joined, so a payload past the limit is never built. The result is cached like the result of the scanner.

#### Feature: Find the git subcommand
- **Description**: One function returns the subcommand and arguments of each git call.
- **Inputs**: `git_calls(commands)`.
- **Outputs**: a tuple of `GitCall`, a `NamedTuple` of `subcommand: str`, `args: tuple[str, ...]` and `command: int`.
- **Behavior**: for each call of `git`, skip the global options. These take a separate value: `-C -c --git-dir --work-tree --namespace --config-env --attr-source` (checked with git 2.56.1). Each other word that starts with `-` is one word. The next word is the subcommand.

### Capability: Force-push guard

#### Feature: Decide from the arguments of a real push
- **Description**: The guard denies each form that git accepts as a force push.
- **Inputs**: `is_forced_push(call: GitCall)`.
- **Outputs**: true or false; the hook gives the present block message and exit code 2.
- **Behavior**: true when the subcommand is `push` and one argument is:
  - `--force`, or `--force-with-lease` or a shorter form of it: the name before `=` starts with `--force-w` and is a prefix of the full name
  - `--mirror` or a shorter form: a prefix of `--mirror` with at least three characters
  - a group of short flags with an `f` (`-f`, `-fu`), as today
  - a refspec that starts with `+`, as today

  Git accepts these shorter forms (checked with git 2.56.1). `--force-if-includes` alone does not force. A reading with `truncated` is not a force push by itself; gateguard gates it.

## Structural Decomposition

### Repository Structure

```
CHANGELOG.md                            # user-visible entries
rules/
└── development-workflow.md             # list of the force-push forms
hooks/
├── shell_parse.py                      # Maps to: Read what a command runs
├── block_force_push.py                 # Maps to: Force-push guard
└── tests/
    ├── test_shell_read.py              # new tests of the reading layer
    └── test_block_force_push.py        # one test for each row of the table
```

### Module: command reading
- **Maps to capability**: Read what a command runs
- **Location**: `hooks/shell_parse.py`
- **Responsibility**: say which programs a text runs, and with which words.
- New symbols: `peel_words`, `TEXT_COMMANDS`, `Invocation`, `invocations`, `SHELL_NAMES`, `Reading`, `read_commands`, `truncated`, `GitCall`, `git_calls`, `test_shell_read`, `TestPeelWords`, `TestInvocations`, `TestReadCommands`, `TestGitCalls`, `Command`, `scan_commands`, `coarse`
- **Exports**: the functions and types of that list. `Command`, `scan_commands` and `coarse` come from PRD 00024.
- **Notes**: `peel_command`, `first_binary`, `split_segments` and `tokenize` stay: other checks use them until PRD 00028.

### Module: force-push guard
- **Maps to capability**: Force-push guard
- **Location**: `hooks/block_force_push.py`
- **Responsibility**: deny a force push.
- New symbols: `is_forced_push`, `TestGluedAndNestedPushes`, `TestHarmlessCommandsNearAPush`, `TestShortenedFlags`
- **Exports**:
  - `is_force_push(command)` - unchanged signature
  - `is_forced_push(call)` - one git call; PRD 00026 uses it too

## Dependency Graph

### Foundation Layer (Phase 0)
PRD 00024 is done - the frontmatter check waits for it.

- **command words and calls**

### Core Layer (Phase 1)
- **payloads and git subcommands**: Depends on [command words and calls]

### Integration Layer (Phase 2)
- **force-push guard**: Depends on [payloads and git subcommands]

## Implementation Phases

### Phase 0: Foundation
**Goal**: a guard can ask for the calls of a program.

**Tasks**:
- [ ] Add `peel_words` in `hooks/shell_parse.py` (no deps) - Acceptance: `TestPeelWords` holds each command of the `TestPeelCommand` class in `hooks/tests/test_shell_parse.py`, except `sudo -u "a b" cat f`, with the command word and the wrappers as literal values. It does not call `peel_command`, which PRD 00028 deletes.
- [ ] Add `TEXT_COMMANDS`, `Invocation` and `invocations` (depends on: the task above) - Acceptance: `TestInvocations` finds `rm` in `/bin/rm x`, `RM x`, `"rm" x`, `sudo -u root rm x`, `docker exec c rm x`, `find . -exec rm x {} +`, and in the coarse reading of `echo "rm x`. It does not find it in `echo rm x`, `rg rm src` or `gh issue list --label "rm"`. After 100 commands `git status;`, it finds the `git` of the next command too. 300 KB of `git ` and of `find ` take less than 1 s each, without the time of the scanner.

**Exit Criteria**: `python3 -m unittest discover -s hooks/tests -p "test_shell_read.py"` passes.

### Phase 1: Core
**Goal**: a text gives all commands that it runs.

**Tasks**:
- [ ] Add `Reading` and `read_commands` (depends on: Phase 0) - Acceptance: `TestReadCommands` finds `rm` through each payload kind of the feature, and through `bash -xc`, `bash -O extglob -c`, `docker exec c bash -c`, `ssh -p 22 host "rm x"`, `ssh host rm x`, eight nested levels of `bash -c`, and `cat <<'EOF' | bash`. It does not find it in the body of `cat > f <<'EOF'`. 65 distinct payloads set `truncated`, 64 do not. 60 `eval` words before 100 KB of text take less than 1 s. 300 KB of `eval ` take less than 1.5 s and set `truncated`.
- [ ] Add `GitCall` and `git_calls` (depends on: Phase 0) - Acceptance: `TestGitCalls` gets `push` behind each global option of the feature, for `/usr/bin/git push` and for `GIT_DIR=x git push`; for `git stash push -f` it does not.

**Exit Criteria**: the module test passes on Python 3.10 and 3.13.

### Phase 2: Integration
**Goal**: the guard uses the reading.

**Tasks**:
- [ ] Rewrite `is_force_push` in `hooks/block_force_push.py` with `read_commands`, `git_calls` and `is_forced_push`; keep `BLOCK_MSG`; remove `is_force_flag`, `is_plus_refspec` and the imports that are not used any more (depends on: Phase 1) - Acceptance: `TestGluedAndNestedPushes` and `TestHarmlessCommandsNearAPush` hold one named test for each command of the table; `TestShortenedFlags` pins `--m`, `--force-w`, `--force-with-lease=a` and `--force-i`. The present classes pass without a change.
- [ ] Update the list of forms in `rules/development-workflow.md`, section "Force Push section", and add the entries to `CHANGELOG.md` under `[Unreleased]`, category Fixed (depends on: the task above) - Acceptance: the rule names `--mirror`, the shortened forms and nested commands; the changelog has one line for the new denials and one for the commands that pass now.

**Exit Criteria**: `dev/bin/release-checks` passes.

## Test Strategy

### Critical Scenarios
- **Happy path**: `git add -A;git push -f` → Expected: denied, with the present message.
- **Edge case**: a plain push, then `rm -f build.log` on the next line → Expected: allowed.
- **Error case**: `echo "x; git push -f` with an open quote → Expected: denied through the coarse reading, no exception.

## Risks

- **A push that was denied now passes**: only the rows of the table with "deny, pass" may do so. A word `git` after an unknown program still counts.
- **`echo git push -f | bash`**: the arguments of `echo` are a payload when a shell is on the right of the pipe.
- **A false denial stays** (`man git push -f`): such a command is denied today too.
