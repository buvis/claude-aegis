# Prefer Tools Over Bash

The `prefer_tools.py` hook blocks Bash commands that invoke `grep`, `find`, `cat`, `head`, or `tail` when a dedicated tool would be cleaner.

## Rule

Any segment of a Bash command that starts with one of these binaries is denied. This applies whether the binary is standalone, inside a pipe, inside a chain (`&&`, `;`), after a newline, in a group (`{ cat f; }`) or a subshell (`(cat f)`), in a compound statement (`if`, `for`, `while`), behind `xargs` or another wrapper and its flags (`sudo -u root cat f`), or inside `$(...)` / backticks. A substitution inside double quotes is allowed, because it hands text to another command (`gh pr create --body "$(cat notes.md)"`) and no tool does that. A denied word inside a quoted string (e.g. in a commit message describing `a | grep b`) is data, not a command, and is allowed.

The exception is a command that the hook cannot read exactly, such as one with an array (`a=(1 2)`), an `f() {...}` function or quotes inside `${...}`. There it reads quoted text as commands too, so `rg "x; cat y"` is denied, and so is a reader in a substitution inside double quotes (`a=(1 2); echo "$(cat f)"`).

| Bash command | Use instead | Why |
|---|---|---|
| `cat file` | `Read` (or pass the filename directly: `jq '...' file`) | Returns line-numbered output, respects size limits |
| `cat > file` / `cat <<X` | `Write` (to append, `Edit`) | Writes the file without shell quoting |
| `head -n file` / `tail -n file` | `Read` with `offset` / `limit` | Same |
| `grep -r pattern path` | `rg -n pattern path` (or the `Explore` agent for broad sweeps) | Faster, respects ignores |
| `find path -name "*.x"` | `rg --files path -g '*.x'` | Same speed and ignore behavior for filename patterns |

Pipe patterns have first-class replacements:

- `grep ... | head` → `rg -m <N> pattern path` (caps matches per file)
- `cat file | jq '...'` → `jq '...' file`
- `find ... | xargs y` → `rg --files -g '<glob>'`, then call `y` per file
- `cmd | head` / `cmd | tail` (trimming command output) → **allowed** only with direct pipe input, count and output-format flags (`-n`, `-c`, `-q`, `-v`, `-z`), no file operand, no input redirect, no `xargs` and no follow mode - Read/Grep only read files, not a process's stdout, so no dedicated-tool replacement exists. `cmd | head -n file` / `cmd | tail -n file` (a file argument present) stay denied; `Read` replaces those. A `head` or `tail` that opens a piped group or subshell (`cmd | (head -5)`) is denied too.

`rg` for ad-hoc shell recon is allowed (faster than grep, respects `.gitignore`). The native Grep/Glob tools are unregistered in some builds; `rg` works everywhere.

# Don't Hand-Roll Task-Completion Poll Loops

The `block_poll_loops.py` hook denies `Bash` and `Monitor` commands that poll a background task's output file in a shell loop.

## Rule

A command is denied when it combines all of:

- a `while` or `until` loop, and
- a `sleep`, and
- EITHER a process-liveness check (`kill -0`, `pgrep`, `ps -p` or `ps --pid` - the loop waits for a process to die), OR a file poll (a size check `wc -c` / `stat` / `du`, or a `*.output` / `tasks/` path) that carries a completion exit (a `break`, an `until` condition, or a conditional `while` header, as in `while [ ! -s job.output ]; do sleep 3; done`).

The completion-exit requirement keeps the scope tight. A loop that merely emits a metric every N seconds and never breaks on the polled value (`while true; do du -sh /var; sleep 60; done`) is a live monitor, not a task wait, so it is allowed. Process-liveness loops are inherently completion waits and need no separate exit signal.

That shape is a hand-rolled wait for a background task to finish. It is wrong twice over:

- **Fragile.** A slow stream that pauses mid-output looks "stable", so the loop declares completion early and a truncated result gets read.
- **Stalls autopilot.** The shell control flow cannot be statically analyzed, so it forces a permission prompt - which blocks an unattended run.

## Use instead

Background tasks notify on completion; wait for the task-notification, then `Read` the task's output file.

The scope is deliberately tight: it catches task-completion polling, not every loop. A legitimate `Monitor` poll loop (`while true` polling a remote API, or emitting a metric with no completion `break`) is not affected.

# Checks on Monitor Commands

A command run through the `Monitor` tool gets four of the Bash checks:

- `block_working_document_redirects.py`: no redirect or `tee` into `docs/dev/project-management/` or `docs/dev/tmp/`.
- `block_poll_loops.py`: the rule above.
- `block_force_push.py`: no forced push (see `development-workflow.md`).
- `gateguard_fact_force.py`: a destructive command asks for facts first.

`prefer_tools.py` and `validate_commit_msg.py` do not run on `Monitor`, so `tail -f a.log | grep --line-buffered x` is allowed there.
