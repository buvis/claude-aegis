---
name: gateguard
description: Use when the gateguard PreToolUse hook denies a tool call with a "[Fact-Forcing Gate]" message - explains the fact list to present before retrying. Triggers on "fact-forcing gate", "gateguard", "why was my edit blocked".
---

# GateGuard — Fact-Forcing Pre-Action Gate

A PreToolUse hook that forces investigation before editing. Instead of self-evaluation ("are you sure?"), it demands concrete facts. The act of investigation creates context that changes the output.

The hook lives at `${CLAUDE_PLUGIN_ROOT}/hooks/gateguard_fact_force.py` and is registered via this plugin's `hooks/hooks.json` for `Edit|Write|MultiEdit|Bash|Monitor`.

## Three-Stage Behavior

```
1. DENY  — block the first Edit/Write/destructive-Bash attempt for a given target
2. FORCE — return the fact list the model must gather
3. ALLOW — permit retry once the same target is hit again in the session
```

State persists per session under `~/.claude/cache/gateguard/state-<session>.json` (override the directory with `GATEGUARD_STATE_DIR`). Marks expire after 30 minutes idle. State files are pruned after 1 hour.

Operator exemptions: set `GATEGUARD_EXEMPT_GLOBS` to comma-separated fnmatch patterns (e.g. `*/generated/*,*/vendor/*`) to skip the Edit/Write/MultiEdit gate for matching paths. `*` crosses directory separators; unset means no exemptions.

## Gate Types

### Edit Gate (first edit per file)

Code files (`.py`, `.ts`, `.rs`, `.go`, `.svelte`, …):

```
1. List ALL files that import/require this file (use `rg -n`)
2. List the public functions/classes affected by this change
3. If this file reads/writes data files, show field names, structure,
   and date format (use redacted or synthetic values, not raw production data)
```

Config / data files (`.yaml`, `.json`, `.toml`, `.css`, `.sql`, …):

```
1. List ALL code or tooling that consumes this file (use `rg -n`)
2. Show the expected fields/structure (or schema reference)
```

### MultiEdit Gate (first MultiEdit per file)

A MultiEdit call is gated on its one `file_path`: one denial, then the retry passes.

### Write Gate (first Write per file)

A Write that overwrites an existing file is gated too, not only one that creates a file. Same code-vs-config split as Edit, with creation-specific framing ("name the file(s) that will call this new file" / "confirm no existing file serves the same purpose").

### Destructive Bash Gate (every distinct destructive command)

Triggers on these commands, in any order and spelling of their flags (`rm -fr`, `rm -r --force`, `git clean -fd`):

- files: `rm` with both a recursive and a force flag, `find ... -delete`, `truncate`, `dd if=` (also `gdd`)
- git: `git reset --hard`, a forced `git push`, `git clean -f` (not with `-n`/`--dry-run`), `git restore` (not with only `--staged`), `git stash drop`, `git stash clear`, `git checkout` with `--`, `.`, `-f` or a long option that is not known to be safe (`--ours`), `git switch` with `-f` or `--discard-changes`
- SQL: `drop table`, `delete from` or `truncate` in text that an SQL client can read (`psql`, `mysql`, `mariadb`, `sqlite3`, `duckdb`, `sqlcmd`, `clickhouse-client`), and a command that itself starts with `drop table` or `delete from`
- a match of the operator pattern `GATEGUARD_BASH_EXTRA_DESTRUCTIVE`, and a command too large or too nested to read in full

A command also counts behind a runner (`sudo`, `docker exec`) after `find -exec`, and in text that a shell runs (`bash -c`, `eval`, `ssh`, a here-document). When a command has a pipe and also runs a shell or a job runner (`su`, `at`, `batch`, `parallel`, `crontab`), text that `echo` or `printf` prints counts too, except text that a redirect sends to a file. A comment, quoted text that nothing runs, and the other arguments of a text command (`echo`, `rg`) do not count. Each distinct command text costs one fact request per session.

```
1. List all files/data this command will modify or delete
2. Write a one-line rollback procedure
```

Non-destructive Bash is no longer gated. Run `ls`, `pwd`, test runners, etc. without ceremony.

## Exemptions and Skips

The hook silently allows:

- edits to `.claude/settings.json` and `.claude/settings.<suffix>.json`, in any letter case (avoid recursion when configuring hooks)
- working-doc paths: `docs/dev/project-management/`, `.claude/plans|projects|scratch|sessions|cache/` (at any place in the path), `prds/backlog|wip|done/`, plus `.md`, `.markdown`, `.txt`, `.rst`, `.gitignore`, `.env.example`
- temporary directories: paths below `/tmp/`, `/private/tmp/`, `/var/folders/`, `/private/var/folders/` or `$TMPDIR`, and paths with a `scratchpad/` or `docs/dev/tmp/` folder at any depth. `$TMPDIR` counts only if it is an absolute path and is not `/`, the home directory, the project directory or a parent of the project. A repository's own `tmp/` folder is gated.
- **Edit or MultiEdit on a file already Read in this conversation**: if the last 200,000 bytes of the transcript show a `Read` tool_use against the same `file_path`, the gate skips. The investigation already happened.

Path exemptions, `GATEGUARD_EXEMPT_GLOBS` included, judge the path after `..` is resolved: `docs/dev/tmp/../../../src/a.py` is gated as `src/a.py`. Symlinks are not followed.

## How to Respond When Gated

1. Do not attempt the action again immediately.
2. Run the requested investigation (`rg -n` for importers/consumers, `rg --files` for duplicates, Read for schemas).
3. Present the facts as a brief list in your reply.
4. Then retry the original tool call. The second attempt is allowed. A retry clears the gateguard objection only; the other checks still apply.

## Anti-Patterns

- **Don't pre-answer the gate questions.** The investigation itself is what improves quality - guessing the answers without running rg/Read defeats the mechanism.
- **Don't try to bypass the gate** by editing settings to disable the hook. If the gate is consistently wrong for a workflow, surface it and tune the rules.

## Related

- `protect_config.py` hook - existing PreToolUse guard for config files
