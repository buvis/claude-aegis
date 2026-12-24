---
catchup: force
eligibility: test -f docs/dev/project-management/prds/done/00025-guard-force-push-by-words-v1.md
default_model: opus
model_tier_rationale: replaces the predicate of a guard on data loss; a wrong rule passes a destructive command
---

# Gate destructive commands by their words

Source: `docs/dev/project-management/intake/processed/00023-qa-round-2026-12-14/discovery.md` (P4) and `docs/dev/project-management/intake/processed/00021-gateguard-destructive-flag-forms/idea.md`
Scope: repo

## Overview

### Problem Statement

Gateguard asks for facts before a destructive command. It finds the command with one regular expression over the text, `DESTRUCTIVE_BASH`, which knows one spelling of each (QA findings B4, B6, B28). The usual `git clean -fd` passes. A quote or an apostrophe hides a command, and text that runs nothing is gated. A path is compared as written, so a `..` path and a repository folder named `tmp` skip the edit gate.

### Target Users

People whose agent can run shell commands, and agents that lose time on a false question.

### Success Metrics

- Each row of the table is a named test with the wanted verdict.
- Each present test of the gateguard modules keeps its verdict, except two that this PRD turns around: `test_relative_tmp_dir_exempt` and `test_eval_multi_arg_search_pattern_denies`.

### Commands and verdicts

| Command or path | Today | Wanted |
|---|---|---|
| `rm -fr x`, `rm -rfv x`, `rm -r -f x`, `rm --recursive --force x` | pass | gate |
| `git clean -fd`, `-fdx`, `-xfd`, `-d -f`, `--force` | pass | gate |
| `git -C . reset --hard`, `git -C /repo checkout .` | pass | gate |
| `git restore .`, `git stash drop`, `git stash clear` | pass | gate |
| `find . -exec true {} \; -delete` | pass | gate |
| `rm -rf build` on a line between `# don't keep it` and `# it's old` | pass | gate |
| `echo "$(rm -rf build)"`, `ssh host "rm -rf build"` | pass | gate |
| `psql -c "DROP TABLE users"`, `docker exec -i db psql -c "drop table x"` | pass | gate |
| `mysql <<< "truncate t"`, `echo "drop table x" \| sqlite3 a.db` | pass | gate |
| `psql <<'EOF'` with `delete from t` | gate | gate |
| `docker exec c rm -rf /data`, `kubectl exec p -- rm -rf /data`, `find . -exec rm -rf {} \;`, `sudo -u root rm -rf /data` | gate | gate |
| `drop table users`, `DROP TABLE users`, `RM -rf x`, `truncate logs`, `dd if=a of=b` | gate | gate |
| `rm -r x`, `rm -f x`, `git clean -nfd`, `git clean --dry-run -f`, `git restore --staged a`, `git branch -D x` | pass | pass |
| `rg truncate src`, `echo rm -rf x`, `eval grep "rm -rf" x`, `cat > a.sh <<'EOF'` with `rm -rf x`, `# rm -rf x` | gate | pass |
| `git push --force-if-includes` | gate | pass |
| Edit of `/repo/tmp/a.py`, `/repo/tmp/../src/a.py`, `/tmp/../repo/src/a.py` | pass | gate |

## Functional Decomposition

### Capability: Destructive commands

#### Feature: Gate file removal and disk commands
- **Description**: `rm`, `find`, `truncate` and `dd` are read by their arguments.
- **Inputs**: the calls from `invocations`.
- **Outputs**: destructive or not.
- **Behavior**: `rm` is destructive when the arguments before `--` hold a recursive flag and a force flag. Recursive: a short group with `r` or `R`, or a prefix of `--recursive` with at least three characters. Force: a short group with `f`, or a prefix of `--force` with at least three characters. A short group starts with one `-`. `find` is destructive with the argument `-delete`. `truncate` is destructive. `dd` is destructive when an argument starts with `if=`.

#### Feature: Gate git commands that destroy uncommitted work
- **Description**: The rule: gate a git command that can destroy work that was never committed.
- **Inputs**: the `GitCall` records of `git_calls`.
- **Outputs**: destructive or not.
- **Behavior**:
  - `clean`: a short group with `f`, or a prefix of `--force` with at least three characters; not with a short group with `n` or a prefix of `--dry-run` with at least four characters. In a short group, the letters after an `e` are the value of `-e`.
  - `reset`: `--hard` or a shorter form that git accepts, with at least three characters.
  - `checkout`, `switch`: the rules of `_has_discard_checkout_or_switch`, unchanged.
  - `git restore`: always, except when it writes the index only: `--staged` (or a prefix from `--st`) or a short group with `S`, and neither `--worktree` (or a prefix from `--w`) nor a short group with `W`.
  - `git stash`: the first argument is `drop` or `clear`.
  - `push`: `is_forced_push` of `hooks/block_force_push.py`. The own pattern of gateguard goes away.

#### Feature: Gate SQL where it runs
- **Description**: SQL that deletes data is gated in all input of an SQL client.
- **Inputs**: the calls of the clients in `SQL_CLIENTS`: `psql mysql mariadb sqlite3 duckdb sqlcmd clickhouse-client`.
- **Outputs**: destructive or not.
- **Behavior**: the pattern `\b(drop\s+table|delete\s+from|truncate)\b`, without regard to letter case, is searched in: the arguments joined with spaces; the body of the here-document (quoted or not) and the here-string of the command; the arguments of an `echo` or `printf` on the left of its pipe. A command whose own first words are `drop table` or `delete from`, in any letter case, is destructive too. In a `coarse` command the pattern is searched in all its words.

#### Feature: Read what runs and nothing else
- **Description**: Comments, quoted text and nested commands are read as the shell reads them.
- **Inputs**: the Bash command.
- **Outputs**: destructive or not.
- **Behavior**: `_is_destructive` applies the rules to `read_commands`. A reading with `truncated` is destructive. The operator pattern `GATEGUARD_BASH_EXTRA_DESTRUCTIVE` keeps its present input: each text of the reading, with the quoted parts removed by `strip_quoted`.
- **Verdicts that become an allow**, and no others: the text of a destructive command in the arguments of `echo`, `printf`, `rg` or `grep`; in a comment; in a here-document that no shell and no SQL client reads; SQL text in the arguments of a program that is not an SQL client; `git push --force-if-includes` alone.

### Capability: Path exemptions

#### Feature: Compare the real place of a path
- **Description**: An exemption counts for the place that the path names.
- **Inputs**: `file_path` of an Edit, Write or MultiEdit call.
- **Outputs**: exempt or gated.
- **Behavior**: `is_working_doc_path`, `is_exempt_path` and `is_claude_settings_path` normalize the path first: `\` becomes `/`, then `..`, `.` and `//` are resolved by text (normpath of the posixpath module). The entries `/tmp/` and `/var/folders/` leave `_WORKING_DOC_DIR_SEGMENTS`. A temporary path starts with `/tmp/`, `/private/tmp/`, `/var/folders/`, `/private/var/folders/`, or the value of `$TMPDIR`. `$TMPDIR` counts only when its normalized value is an absolute path that is not `/`, the home directory, or the current project directory or a parent of it (`CLAUDE_PROJECT_DIR`, else the working directory); any other value is ignored. The other entries, with `/docs/dev/tmp/` and `/scratchpad/`, stay valid at each depth. State keys and messages keep the path as given.

## Structural Decomposition

### Repository Structure

```
CHANGELOG.md                                        # user-visible entries
skills/
└── gateguard/
    └── SKILL.md                                    # triggers and exemptions
hooks/
├── gateguard_fact_force.py                         # Maps to: Destructive commands, Path exemptions
└── tests/
    ├── test_gateguard_commands.py                  # new tests: the command rows of the table
    ├── test_gateguard_paths.py                     # new tests: the path rows of the table
    ├── test_gateguard_fact_force.py                # one exemption test turns around
    └── test_gateguard_fact_force_eval.py           # one search test turns around
```

### Module: destructive commands
- **Maps to capability**: Destructive commands
- **Location**: `hooks/gateguard_fact_force.py`
- **Responsibility**: say if a command can destroy data.
- New symbols: `is_destructive_call`, `is_destructive_git`, `is_destructive_sql`, `SQL_CLIENTS`, `test_gateguard_commands`, `TestFlagSpellings`, `TestGitDestroysUncommittedWork`, `TestSqlRunsInAClient`, `TestQuotesAndComments`, `TestCommandsBehindARunner`, `TestTextIsNotACommand`, `test_eval_multi_arg_search_pattern_allows`, `read_commands`, `invocations`, `git_calls`, `GitCall`, `is_forced_push`, `truncated`, `coarse`
- **Exports**: `_is_destructive(command)` keeps its signature. `read_commands`, `invocations`, `git_calls`, `GitCall`, `is_forced_push`, `truncated` and `coarse` come from PRDs 00024 and 00025.
- **Notes**: the reading replaces these parts, so delete them: `DESTRUCTIVE_BASH`, `_find_shell_c_payload`, `_nested_payloads`, `_is_flat_destructive`, `_split_newlines_quote_aware`, `_punctuation_aware_tokens`, `_is_git_discard`, `_MAX_NESTED_PAYLOADS`, `_SHELL_C_NAMES`, `_OPERAND_FLAGS`, `_SHELL_PUNCTUATION_CHARS`, and the imports that only they use. The two new test modules remove each `GATEGUARD_*` variable from the environment and set `GATEGUARD_STATE_DIR` to a new directory, as PRD 00023 wants.

### Module: path exemptions
- **Maps to capability**: Path exemptions
- **Location**: `hooks/gateguard_fact_force.py`
- **Responsibility**: say if a path needs no facts.
- New symbols: `temp_roots`, `test_gateguard_paths`, `TestTempPathIsAPlace`, `TestTmpdirValue`, `test_tmp_dir_of_a_repository_is_gated`

## Dependency Graph

### Foundation Layer (Phase 0)
PRDs 00024 and 00025 are done - the frontmatter check waits for them.

- **command rules**: one function for each kind of program

### Core Layer (Phase 1)
- **`_is_destructive`**: Depends on [command rules]

### Integration Layer (Phase 2)
- **path exemptions and documents**: Depends on [`_is_destructive`]

## Implementation Phases

### Phase 0: Foundation
**Goal**: each program has a rule on words.

**Tasks**:
- [ ] Add `is_destructive_call` and `is_destructive_sql` in `hooks/gateguard_fact_force.py` (no deps) - Acceptance: `TestFlagSpellings` holds the `rm` and `find` rows of the table, plus `rm x -rf`, `rm -Rf x`, `rm -- -rf` (pass) and `rm -delete-log` (pass). `TestSqlRunsInAClient` holds the SQL rows, plus `python3 x.py "delete from t"` (pass).
- [ ] Add `is_destructive_git` (no deps) - Acceptance: `TestGitDestroysUncommittedWork` holds the git rows, each also after `git -C . -c a.b=c`, plus `git restore -SW a` (gate), `git restore -S a`, `git stash`, `git stash pop` and `git reset --soft HEAD~1` (pass).

**Exit Criteria**: `python3 -m unittest discover -s hooks/tests -p "test_gateguard_commands.py"` passes.

### Phase 1: Core
**Goal**: the gate reads what runs.

**Tasks**:
- [ ] Rewrite `_is_destructive` with `read_commands` and the rules, and delete the parts of the Notes above (depends on: Phase 0) - Acceptance: `TestQuotesAndComments`, `TestCommandsBehindARunner` and `TestTextIsNotACommand` hold the other command rows of the table, plus `bash <<'EOF'` with `rm -rf x`, `echo "rm -rf x" | sh` and `echo "rm -rf x` with an open quote (gate). These modules pass without a change: `hooks/tests/test_gateguard_fact_force_destructive.py`, `hooks/tests/test_gateguard_fact_force_find.py`, `hooks/tests/test_gateguard_fact_force_extra.py`. In `hooks/tests/test_gateguard_fact_force_eval.py` one test changes: `test_eval_multi_arg_search_pattern_denies` becomes `test_eval_multi_arg_search_pattern_allows` and expects no denial, because `eval grep "rm -rf" x` only runs `grep`.

**Exit Criteria**: `rg shlex hooks/gateguard_fact_force.py` finds nothing.

### Phase 2: Integration
**Goal**: the exemptions name a place, and the documents say so.

**Tasks**:
- [ ] Normalize the path and add `temp_roots` (depends on: Phase 1) - Acceptance: `TestTempPathIsAPlace` holds the path rows of the table, plus `tmp/a.py` and `/repo/docs/dev/tmp/../../../src/a.py` (gate), and `/tmp/a.py`, `/private/var/folders/x/a.py`, `/repo/docs/dev/tmp/a.py` and `/repo/scratchpad/a.py` (pass). `TestTmpdirValue` sets `$TMPDIR` to a valid directory, `/`, the home directory, a parent of the project, a relative path and an empty value; only the first one exempts a path. In `hooks/tests/test_gateguard_fact_force.py`, `test_relative_tmp_dir_exempt` becomes `test_tmp_dir_of_a_repository_is_gated` and expects a denial.
- [ ] Update the trigger list and the exemption list of `skills/gateguard/SKILL.md`, and add the entries to `CHANGELOG.md` under `[Unreleased]` (depends on: the task above) - Acceptance: the skill names each gated command and each temporary directory. The changelog has a Changed line that names `git clean -fd`, `git restore`, `git stash drop`, `git stash clear` and a repository folder `tmp`, and says that a Bash command costs one fact request for each distinct command text; and a Fixed line for the text that is no longer gated.

**Exit Criteria**: `dev/bin/release-checks` passes.

## Test Strategy

### Critical Scenarios
- **Happy path**: `git clean -fd` → Expected: one fact request; the retry passes.
- **Edge case**: `rm -rf build` between two comments with an apostrophe → Expected: gated.
- **Error case**: more than 64 distinct `eval` payloads → Expected: gated with no traceback, as today.

## Risks

- **More questions in daily work**: `git restore a.py` and `git restore b.py` cost two requests. The changelog says so.
- **A destructive command passes that was gated before**: the list "Verdicts that become an allow" is complete, and the present tests stay, except the two that the Success Metrics name.
- **The gate looks like a sandbox**: it is not. Interpreter payloads (`python3 -c`) and scripts on disk are still not read (scope rule of PRD 00004).
