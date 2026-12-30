# Aegis

[![GitHub license](https://img.shields.io/github/license/buvis/claude-aegis)](https://github.com/buvis/claude-aegis/blob/master/LICENSE)
[![tests](https://github.com/buvis/claude-aegis/actions/workflows/test.yml/badge.svg)](https://github.com/buvis/claude-aegis/actions/workflows/test.yml)

> "What [Athena] holds is the aegis, terror of mortal men." — *Iliad*, V.738

Defensive PreToolUse hooks for [Claude Code](https://claude.ai/code). Nine small Python scripts that catch the most common ways an agent quietly degrades a codebase: reaching for bash text utilities instead of dedicated tools, writing into `docs/dev/project-management/` with shell redirects, slipping in a lint-suppression comment to make a warning vanish, smuggling invisible Unicode into a file where no reviewer can see it, editing the linter config to weaken a rule, attaching generated-by boilerplate to a commit, hand-rolling a poll loop to wait for a background task, force-pushing over remote history without a second look, or charging into the first edit of a file or a destructive command without investigating what it touches.

## What's inside

| Hook | Tool matcher | What it blocks |
|------|--------------|----------------|
| `prefer_tools.py` | Bash | `grep`, `find`, `cat`, `head`, `tail` — points to `rg`, the Explore agent or the Read tool, and sends a `cat` that writes a file to the Write tool; allows `cmd \| head` and `cmd \| tail` only as direct pipe input, with count and output-format flags (`-n`, `-c`, `-q`, `-v`, `-z`), no file operand, no input redirect, no `xargs` and no follow mode |
| `block_working_document_redirects.py` | Bash, Monitor | shell redirects into `docs/dev/project-management/` or `docs/dev/tmp/` — use Write |
| `block_suppression_markers.py` | Edit, Write, MultiEdit | newly added lint or type-checker suppression comments in Rust, Python, JavaScript, TypeScript, CSS (Biome and ESLint comments), Java, Kotlin, Go, C and C++, in code files only (working documents `.md`, `.markdown`, `.txt`, `.rst` are exempt, so markers inside doc code fences are never flagged, and so are throwaway files below a `docs/dev/tmp/` or `scratchpad/` folder) |
| `protect_config.py` | Edit, Write, MultiEdit | edits to well-known linter and formatter config files |
| `block_invisible_unicode.py` | Edit, Write, MultiEdit | invisible and format Unicode in written content - Tag block, bidi controls, zero-width and filler code points |
| `validate_commit_msg.py` | Bash | non-conventional commit messages, trailing periods, generated-by trailers |
| `block_poll_loops.py` | Bash, Monitor | hand-rolled task-completion poll loops — wait for the completion notification |
| `block_force_push.py` | Bash, Monitor | `git push --force` / `-f` / `--force-with-lease` / `--mirror` / `+refspec`, also in shortened forms (`--force-w`, `--m`) and in nested commands (`bash -c`, `eval`, `ssh`, substitutions, pipes into a shell) — force pushes never run automatically |
| `gateguard_fact_force.py` | Edit, Write, MultiEdit, Bash, Monitor | first edit/write/destructive-bash per target — returns a fact list to gather before retry |

Most hooks read a single JSON object from stdin and signal via exit code (0 = allow, 2 = block with a human-readable reason on stderr). `gateguard_fact_force.py` is the exception: it returns a structured JSON envelope on stdout (`hookSpecificOutput.permissionDecision = "deny"` carrying the fact list) and exits 0. These nine run as PreToolUse hooks.

`block_invisible_unicode.py` denies content that carries invisible or format Unicode. The main groups are the Tag block, bidi controls and marks, zero-width characters and joiners, filler characters and invisible math operators; [`BLOCKED_RANGES`](hooks/block_invisible_unicode.py) holds the full list. It deliberately does NOT block U+200D (zero width joiner) or the variation selectors U+FE00-U+FE0F and U+E0100-U+E01EF, because both are legitimate inside emoji sequences and blocking them would false-positive on ordinary documents. One exemption: a U+FEFF as the very first character of a `Write`'s content is allowed, as a legitimate UTF-8 byte-order mark. The same code point anywhere else, and in any `Edit` or `MultiEdit` `new_string` regardless of position, is blocked. Accepted v1 false positive: U+200C is meaningful in Persian and Arabic typography and is blocked anyway; `BLOCKED_RANGES` is the single constant to narrow if that bites. This hook does not honor the debug flags below.

A tenth script, `nag_sweep_fix.py`, is the one PostToolUse hook (Bash). It blocks nothing: after a `fix` commit it reminds the agent to look for the same bug pattern elsewhere. A quiet commit (`git commit -q`) gets no reminder, because git prints no summary.

A check that fails blocks the call. A check fails when it crashes, cannot be imported or exits with an unknown code; that includes an internal error of `gateguard_fact_force.py`, for example a state directory that it cannot read or write, or a `GATEGUARD_BASH_EXTRA_DESTRUCTIVE` value that is not a valid Python `re` pattern for the `python3` that runs the hooks (each Bash and Monitor call is then blocked until the value is corrected or removed). The message names the check, and `BUVIS_DISABLED_HOOKS=<check>` switches a failed check off, for each of the nine checks. For the five checks that honor the debug flags below, the same value also switches the working check off, so remove it after the repair. When the checks do not finish in 4 seconds (a very large command, or a machine under heavy load), a watchdog process stops them and the call is blocked with a message that names the check that ran at that moment. The time limit has no switch. The call is also blocked when the dispatcher itself fails. The hook entries set `onFailure: block`, so Claude Code 2.1.295 or later also blocks each Bash, Edit, Write, MultiEdit and Monitor call when the dispatcher cannot start, for example when `python3` is missing; an older Claude Code runs the call in that case. To get out of that state, repair `python3` or disable the plugin. On Windows there is no watchdog, and only that host setting covers a slow check. One thing does not block: a hook payload that is empty or is not a JSON object runs no check.

`block_force_push.py` does not make force pushing impossible — its block message points at the `!` prefix, which runs a command outside the agent tool layer. The effect is that a force push always takes a deliberate human action and never happens silently.

`gateguard_fact_force.py` does not gate file edits and writes in temporary directories (`/tmp/`, `/private/tmp/`, `/var/folders/`, `/private/var/folders/`, and a safe `$TMPDIR`: an absolute path that is not `/`, the home directory, the project directory or a parent of the project), below a `docs/dev/tmp/` or `scratchpad/` folder, or to documents (`.md`, `.markdown`, `.txt`, `.rst`).

The `rules/` directory documents the policy each hook enforces. Hooks cite these paths in their error messages so you can look up the "why" without leaving the terminal.

### Debug flags

Two environment variables help you experiment with the hooks safely:

- **`BUVIS_HOOK_DRY_RUN`** — **any non-empty value** (including `"0"` and `"false"`, not just `"1"`) makes an adopting hook show what it would do on stderr and exit 0 instead of applying its real effect. A check prints a `[DryRun] <hook_id> would <decision>: <reason> (tool=..., target=...)` preview with the first line of the reason and at most 200 characters of the target, then `... (<n> characters)` if the target is longer. `nag_sweep_fix` prints the reminder it would give. This is not a shell boolean: `BUVIS_HOOK_DRY_RUN=0` still turns dry-run mode on. Unset the variable, or set it to the empty string, to turn it off.
- **`BUVIS_DISABLED_HOOKS`** — a comma-separated list of hook ids (script stems, e.g. `protect_config,prefer_tools`) that pass through (exit 0) without running their logic. A disabled hook only warns on stderr that it is disabled, every time it fires.

Five checks and the reminder hook honor these flags: `block_suppression_markers`, `protect_config`, `prefer_tools`, `block_working_document_redirects`, `validate_commit_msg`, and `nag_sweep_fix`. When no check blocks the call, their output shows up only in the hook events of the host (for example `claude -p --output-format stream-json --include-hook-events`), not in the session. Coverage is partial: `gateguard_fact_force.py`, `block_force_push.py`, `block_poll_loops.py`, and `block_invisible_unicode.py` do NOT honor them. These are not global dry-run or disable switches. One exception: `BUVIS_DISABLED_HOOKS` switches off any check that fails (see "A check that fails blocks the call" above).

Both are debug-only, per-invocation flags. Do not export them in your shell profile — a lingering `BUVIS_HOOK_DRY_RUN` disables blocking everywhere for every adopting hook.

## Operator skill

aegis bundles one skill, `skills/gateguard/SKILL.md`. When `gateguard_fact_force.py` denies a tool call with a `[Fact-Forcing Gate]` message, the denial names this skill. The skill explains how to respond: run the requested investigation (`rg` for importers and duplicates, Read for schemas), present the facts, then retry the original call. The retry is allowed once the same target is hit again in the session. A retry clears the gateguard objection only; the other checks still apply.

## Install

Aegis requires Python 3.11 or later. Make sure `python3 --version` reports a supported version in the environment that runs Claude Code.

```
/plugin marketplace add buvis/claude-plugins
/plugin install aegis@buvis-plugins
```

Restart Claude Code. Hooks register automatically; nothing to invoke by name.

### Update

```
/plugin update aegis@buvis-plugins
```

### Alternative: install directly from this repo

```
/plugin marketplace add buvis/claude-aegis
/plugin install aegis@claude-aegis
```

## Why "aegis"

The aegis is the shield of Zeus, lent to Athena and Apollo. Single piece of defensive equipment, mythological, distinctive. It fits a plugin whose whole job is to deflect the cheap shots before they hit your codebase: the silent suppression comment, the shell redirect that bypasses your audit trail, the `cat | grep | head` that wastes tokens.

Like the original, it's prophylactic. You won't see it work — you'll just notice the bad patterns never land.

## Releasing

`dev/bin/release [patch|minor|major]` is a thin shim. The shared release
script lives in the central marketplace repo,
[buvis/claude-plugins](https://github.com/buvis/claude-plugins), and every
release also bumps this plugin's entry there. Developing this plugin
therefore needs that repo cloned beside this one:

```bash
git clone git@github.com:buvis/claude-plugins.git ../claude-plugins
```

Repo-specific pre-release checks live in `dev/bin/release-checks`.

## License

MIT — see [LICENSE](LICENSE).
