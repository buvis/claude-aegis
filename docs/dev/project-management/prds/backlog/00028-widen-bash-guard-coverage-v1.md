---
catchup: force
eligibility: test -f docs/dev/project-management/prds/done/00027-bound-bash-scan-time-v1.md
default_model: opus
model_tier_rationale: git flag parsing with no reference parser, and a routing change that puts three guards on one more tool
---

# Widen the coverage of the Bash guards

Source: `docs/dev/project-management/intake/processed/00023-qa-round-2026-12-14/discovery.md` (P6) and `docs/dev/project-management/intake/processed/00022-first-binary-wrapper-value-flags/idea.md`
Scope: repo

## Overview

### Problem Statement

Four Bash guards miss usual spellings, and three of them do not see commands that run through the Monitor tool (QA findings B25, B26, B27, A27, A16, A18 and intake 00022). A newline hides a reader from `prefer_tools`, `-m wip` passes the commit check, and `docs//dev/tmp/a` passes the redirect guard. Harmless text is denied too: a poll loop in quotes, or `ls | head -5` before a comment.

### Target Users

People who rely on the guards, and agents that lose a turn on a false denial.

### Success Metrics

- Each row of the table is a named test with the wanted verdict.
- `TestLargeCommandsFinish` of PRD 00027 stays green.

### Commands and verdicts

| Check | Command | Today | Wanted |
|---|---|---|---|
| tools | `echo a`, newline, `cat /etc/hosts` | pass | deny |
| tools | `(cat /etc/hosts)`, `{ cat f; }`, `if true; then cat f; fi` | pass | deny |
| tools | `sudo -u root cat f`, `xargs -n 1 cat`, `env -u FOO cat f`, `timeout -k 1 5 grep x`, `timeout -s KILL 5 grep x` | pass | deny |
| tools | `ls \| head -5`, then a newline and `echo done`, or `# first five` | deny | pass |
| commit | `git commit -m wip`, `git commit -m $'Bad subject'`, `git -c 'a=b;c' commit -m "Bad"` | pass | deny |
| commit | `git commit -m "fix: a" --trailer "Co-Authored-By: x"`, `--signoff`, `-s`, `-sm "fix: a"` | pass | deny |
| commit | `git commit -S -m "fix: a"`, `git commit -m fix: ok`, `git commit -F msg.txt` | pass | pass |
| redirect | `echo x > docs//dev/tmp/a`, `docs/dev/./tmp/a`, `Docs/Dev/Tmp/a`, `"my dir/docs/dev/tmp/a"` | pass | deny |
| loop | `while ps -p 1; do sleep 1; done` | pass | deny |
| loop | `echo "while pgrep x; do sleep 1; done"`, the same text in a quoted here-document for `cat > a.sh` | deny | pass |
| Monitor | `git push -f`, `rm -rf build`, `echo x > docs/dev/tmp/a` | pass | deny or gate |
| Monitor | `tail -f a.log \| grep --line-buffered x` | pass | pass |

## Functional Decomposition

### Capability: Tool preference

#### Feature: Skip wrapper flags with a separate value
- **Description**: `peel_words` skips a flag together with its value.
- **Inputs**: the words of a command.
- **Outputs**: the index of the real command word, and the wrapper names, as in PRD 00025.
- **Behavior**: one table, `WRAPPER_VALUE_FLAGS`, holds these flags (checked against the manual pages on 2026-12-24). A flag with a glued value or with `=` is one word.

  | Wrapper | Flags with a separate value |
  |---|---|
  | `sudo` | `-C -D -R -T -U -g -h -p -r -t -u --chdir --chroot --close-from --command-timeout --group --host --other-user --prompt --role --type --user` |
  | `doas` | `-C -u` |
  | `xargs` | `-E -I -J -L -P -R -S -a -d -n -s --arg-file --delimiter --max-args --max-chars --max-procs --process-slot-var` |
  | `env` | `-C -P -a -u --argv0 --chdir --unset` |
  | `timeout` | `-k -s --kill-after --signal` |
  | `stdbuf` | `-e -i -o --error --input --output` |
  | `nice` | `-n --adjustment` |
  | `time` | `-f -o --format --output` |

#### Feature: See a reader at each command position
- **Description**: `prefer_tools` reads the commands of the scanner.
- **Inputs**: `scan_commands(command)`.
- **Outputs**: the present messages.
- **Behavior**: for each command, the last part of the command word after `peel_words` is looked up in `DENY`. The stream rule stays: `head` and `tail` pass when the operator is `|`, no `xargs` is among the wrappers, no redirect with `<`, `<<` or `<<<` exists, and `_is_stream_consumer` accepts the words after the command word. Payloads of `bash -c` are not read, as today.

### Capability: Commit messages

#### Feature: Read the message as git does
- **Description**: The check reads the arguments of a real commit.
- **Inputs**: each `GitCall` with the subcommand `commit`; the arguments before `--`.
- **Outputs**: the present verdicts and messages.
- **Behavior**:
  - A message is the value of `-m` (next word, or glued: `-mx`), of `-m` in a short group (`-am x`), and of `--message` or a prefix that git accepts (from `--me`), with `=` or as the next word. Git takes `-m=x` as the message `=x`.
  - In a short group, one of the letters `C c F t u S` takes the rest of the group as its value.
  - Several messages are joined with a blank line, as git does. The present rules then apply: boilerplate, conventional format, no period at the end.
  - An unquoted message that is only a conventional prefix (`fix:`, `feat(x):`) passes: a quote is missing, and git rejects the command.
  - `--trailer` (value with `=` or as the next word) is denied when the value matches `BOILERPLATE_RE`. `--signoff`, a prefix of it from `--si`, and `s` in a short group are denied with the same message. `-S` stays allowed.
  - A message argument that matches `HEREDOC_TRIGGER_RE` is denied, as today.
  - In a `coarse` command, `BOILERPLATE_RE` and `HEREDOC_TRIGGER_RE` are searched in the whole text too, so that no verdict gets weaker.

### Capability: Redirects and poll loops

#### Feature: Compare the normalized target
- **Description**: Another spelling of the same path does not pass.
- **Inputs**: the targets and `tee` arguments of PRD 00027.
- **Outputs**: the present messages.
- **Behavior**: match `WORKING_DIR_RE` on the target in lower case, after `..`, `.` and `//` are resolved by text (normpath of the posixpath module).

#### Feature: Read a poll loop from its commands
- **Description**: `block_poll_loops` looks at commands and not at text.
- **Inputs**: `read_commands(command)`.
- **Outputs**: the present message.
- **Behavior**: the rule of the module docstring stays. Its parts are read so: a loop is a command with the keyword `while` or `until`; `sleep` is a call; a process check is a call of `pgrep`, of `kill` with `-0`, or of `ps` with `-p` or `--pid`; a size check is a call of `wc` with a flag, `stat` or `du`; a task path is a word or a redirect target that matches `TASK_OUTPUT_RE`; an exit is a call of `break`, the keyword `until`, or a `while` header that `EXIT_RE` accepts on the keyword and the words of that command.

### Capability: Monitor

#### Feature: Route Monitor to the guards that protect data
- **Description**: Monitor runs shell commands too. Claude Code runs the hook on a Monitor call and obeys the block (seen in a live session, finding A16).
- **Inputs**: a payload with `tool_name` `Monitor`.
- **Outputs**: the same verdicts as for Bash.
- **Behavior**: `ROUTES["Monitor"]` in `hooks/dispatch.py` becomes `block_working_document_redirects`, `block_poll_loops`, `block_force_push`, `gateguard_fact_force`. In gateguard, `TOOL_MAP` maps `monitor` to `Bash`. `prefer_tools` stays away: `tail -f log | grep --line-buffered` is the documented use of Monitor.

## Structural Decomposition

### Repository Structure

```
CHANGELOG.md                                        # user-visible entries
rules/
├── development-workflow.md                         # commit forms that the hook reads
└── tools.md                                        # command positions, ps -p, Monitor
hooks/
├── shell_parse.py                                  # Maps to: Tool preference (wrapper flags)
├── prefer_tools.py                                 # Maps to: Tool preference
├── validate_commit_msg.py                          # Maps to: Commit messages
├── block_working_document_redirects.py             # Maps to: Redirects and poll loops
├── block_poll_loops.py                             # Maps to: Redirects and poll loops
├── dispatch.py                                     # Maps to: Monitor
├── gateguard_fact_force.py                         # Maps to: Monitor
└── tests/
    ├── test_bash_guard_forms.py                    # new: one test for each row of the table
    ├── test_shell_read.py                          # wrapper flags
    ├── test_shell_parse.py                         # tests of removed functions go away
    └── test_dispatch.py                            # routes of Monitor
```

### Module: wrapper flags
- **Maps to capability**: Tool preference
- **Location**: `hooks/shell_parse.py`
- **Responsibility**: find the command word behind a wrapper.
- New symbols: `WRAPPER_VALUE_FLAGS`, `peel_words`, `scan_commands`, `read_commands`, `GitCall`, `coarse`, `TestPeelWords`
- **Notes**: after the move, `rg` shows which of `tokenize`, `quoted_spans`, `split_segments`, `split_token_segments`, `peel_command` and `first_binary` have no caller in `hooks/` outside the tests. Delete those, with their tests. All names of the list except `WRAPPER_VALUE_FLAGS` come from PRDs 00024 and 00025.

### Module: guards
- **Maps to capability**: Tool preference, Commit messages, Redirects and poll loops
- **Location**: the four check modules of the tree
- **Responsibility**: apply the present rules to commands.
- New symbols: `commit_messages`, `has_forbidden_trailer`, `test_bash_guard_forms`, `TestReaderPositions`, `TestCommitForms`, `TestRedirectSpellings`, `TestPollLoopCommands`, `TestMonitorRoutes`
- **Exports**: `commit_messages(args)` - the messages of one commit; it replaces `extract_messages` and `MSG_FLAG_RE`.

## Dependency Graph

### Foundation Layer (Phase 0)
PRD 00027 is done - the frontmatter check waits for it.

- **wrapper flags**

### Core Layer (Phase 1)
- **guards**: Depends on [wrapper flags]

### Integration Layer (Phase 2)
- **Monitor routes, removal, documents**: Depends on [guards]

## Implementation Phases

### Phase 0: Foundation
**Goal**: the command word is found behind each wrapper of the table.

**Tasks**:
- [ ] Add `WRAPPER_VALUE_FLAGS` and use it in `peel_words` (no deps) - Acceptance: `TestPeelWords` in `hooks/tests/test_shell_read.py` gets the five results that intake 00022 wants, the same result for each flag of the table, `cat` for `sudo -u "a b" cat f`, and the present result for `xargs -n1 cat` and `nice -n 5 cat`.

**Exit Criteria**: `python3 -m unittest discover -s hooks/tests -p "test_shell_read.py"` passes.

### Phase 1: Core
**Goal**: the four guards read commands.

**Tasks**:
- [ ] Move `hooks/prefer_tools.py` to `scan_commands` (depends on: Phase 0) - Acceptance: `TestReaderPositions` holds the `tools` rows; `test_prefer_tools.py` and `test_loop_fixtures.py` pass without a change.
- [ ] Add `commit_messages` and `has_forbidden_trailer` in `hooks/validate_commit_msg.py` (depends on: Phase 0) - Acceptance: `TestCommitForms` holds the `commit` rows, plus `-am "Bad"`, `--mess "Bad"` and `-m=x` (deny); `test_validate_commit_msg.py` passes without a change.
- [ ] Compare the normalized target in `hooks/block_working_document_redirects.py` (depends on: Phase 0) - Acceptance: `TestRedirectSpellings` holds the `redirect` rows, each also for `tee`, and allows `echo x > docs/dev/tmp/../guide.md`.
- [ ] Move `hooks/block_poll_loops.py` to `read_commands` (depends on: Phase 0) - Acceptance: `TestPollLoopCommands` holds the `loop` rows, plus the first loop inside `bash -c` (deny); `test_block_poll_loops.py` passes without a change.

**Exit Criteria**: `python3 -m unittest discover -s hooks/tests -p "test_bash_guard_forms.py"` passes on Python 3.10 and 3.13.

### Phase 2: Integration
**Goal**: Monitor is guarded, and no old parser stays.

**Tasks**:
- [ ] Route Monitor in `hooks/dispatch.py` and `hooks/gateguard_fact_force.py` (depends on: Phase 1) - Acceptance: `TestMonitorRoutes` runs the `Monitor` rows through `hooks/dispatch.py`, with no `GATEGUARD_*` variable of the caller and a new state directory; the route test in `hooks/tests/test_dispatch.py` names the four checks.
- [ ] Delete the functions of `hooks/shell_parse.py` that have no caller (depends on: Phase 1) - Acceptance: each function of the module that the Notes name is used by a hook or is gone.
- [ ] Update `rules/tools.md`, `rules/development-workflow.md` and `CHANGELOG.md` (depends on: the tasks above) - Acceptance: the rules name the newline and group positions, `ps -p`, Monitor, `--trailer` and `--signoff`. The changelog has a Changed line for Monitor, a Fixed line for the new denials and a Fixed line for the text that passes now.

**Exit Criteria**: `dev/bin/release-checks` passes.

## Test Strategy

### Critical Scenarios
- **Happy path**: two lines, the second one `cat /etc/hosts` → Expected: denied with the advice for `cat`.
- **Edge case**: `git commit -m fix: ok` → Expected: allowed, as a present test wants.
- **Error case**: a commit command with an open quote and a forbidden trailer → Expected: denied, no exception.

## Risks

- **More denials for agents**: each one names the tool to use. The changelog names the new forms.
- **A Monitor command gets a fact request**: it costs one retry, as for Bash. The mark is shared when the command text is the same.
- **`-s` is denied where a project asks for a sign-off**: the rule file already forbids `Signed-Off-By`; `BUVIS_DISABLED_HOOKS=validate_commit_msg` switches the check off.
