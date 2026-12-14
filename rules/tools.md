# Prefer Tools Over Bash

The `prefer_tools.py` hook blocks Bash commands that invoke `grep`, `find`, `cat`, `head`, or `tail` when a dedicated tool would be cleaner.

## Rule

Any segment of a Bash command that starts with one of these binaries is denied. This applies whether the binary is standalone, inside a pipe, inside a chain (`&&`, `;`), behind `xargs`, or inside `$(...)` / backticks. A denied word inside a quoted string (e.g. in a commit message describing `a | grep b`) is data, not a command, and is allowed.

| Bash command | Use instead | Why |
|---|---|---|
| `cat file` | `Read` (or pass the filename directly: `jq '...' file`) | Returns line-numbered output, respects size limits |
| `head -n file` / `tail -n file` | `Read` with `offset` / `limit` | Same |
| `grep -r pattern path` | `rg -n pattern path` (or the `Explore` agent for broad sweeps) | Faster, respects ignores |
| `find path -name "*.x"` | `rg --files path -g '*.x'` | Same speed and ignore behavior for filename patterns |

Pipe patterns have first-class replacements:

- `grep ... | head` → `rg -m <N> pattern path` (caps matches per file)
- `cat file | jq '...'` → `jq '...' file`
- `find ... | xargs y` → `rg --files -g '<glob>'`, then call `y` per file
- `cmd | head` / `cmd | tail` with no file argument (trimming command output) → **allowed** - Read/Grep only read files, not a process's stdout, so no dedicated-tool replacement exists. `cmd | head -n file` / `cmd | tail -n file` (a file argument present) stay denied; `Read` replaces those.

`rg` for ad-hoc shell recon is allowed (faster than grep, respects `.gitignore`). The native Grep/Glob tools are unregistered in some builds; `rg` works everywhere.

In an autopilot loop session (the variable `_AUTOPILOT_LOOP` is set, even to an empty string), the hook does not block. It allows the command and adds one advisory that names the better tool, so an unattended run does not lose a turn on a style rule.

# Don't Hand-Roll Task-Completion Poll Loops

The `block_poll_loops.py` hook denies `Bash` and `Monitor` commands that poll a background task's output file in a shell loop.

## Rule

A command is denied when it combines all of:

- a `while` or `until` loop, and
- a `sleep`, and
- EITHER a process-liveness check (`kill -0`, `pgrep` - the loop waits for a process to die), OR a file poll (a size check `wc -c` / `stat` / `du`, or a `*.output` / `tasks/` path) that carries a completion exit (a `break`, or an `until` condition).

The completion-exit requirement keeps the scope tight. A loop that merely emits a metric every N seconds and never breaks on the polled value (`while true; do du -sh /var; sleep 60; done`) is a live monitor, not a task wait, so it is allowed. Process-liveness loops are inherently completion waits and need no separate exit signal.

That shape is a hand-rolled wait for a background task to finish. It is wrong twice over:

- **Fragile.** A slow stream that pauses mid-output looks "stable", so the loop declares completion early and a truncated result gets read.
- **Stalls autopilot.** The shell control flow cannot be statically analyzed, so it forces a permission prompt - which blocks an unattended run.

## Use instead

Background tasks notify on completion; wait for the task-notification, then `Read` the task's output file. (`TaskOutput` still exists but is deprecated in current builds.)

The scope is deliberately tight: it catches task-completion polling, not every loop. A legitimate `Monitor` poll loop (`while true` polling a remote API, or emitting a metric with no completion `break`) is not affected.
