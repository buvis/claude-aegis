# Development Workflow

The `validate_commit_msg.py` hook enforces the rules in the **Commit Messages** section below.

## Commit Messages section

Format: `<type>(<scope>): <description>`

Types: `fix`, `feat`, `perf`, `refactor`, `style`, `test`, `docs`, `build`, `ops`, `chore`

Rules:

- imperative present tense, lowercase description, no period, one line only
- `!` before `:` for breaking changes
- NEVER add `Co-Authored-By`, `Signed-Off-By`, `Generated-By`, or any trailer/footer
- Use simple `git commit -m "<message>"` — no HEREDOC tricks, no multi-line

The hook checks every message a `git commit` carries - across multiple `-m` flags, `--message=`, no-space `-m"x"`, grouped short flags like `-am`, and through env-var or `git -c key=val` prefixes - and blocks when the message:

- Doesn't match the conventional format above
- Ends with a period
- Contains forbidden boilerplate at the start of a line (`Co-Authored-By`, `Signed-Off-By`, `Generated-By`, `Generated with`)

It also blocks a `git commit` with a `--trailer` that holds this boilerplate (`--trailer "Co-Authored-By: ..."`), or with a sign-off (`--signoff`, `-s`, also grouped as in `-as`), even when the command carries no message. Another trailer (`--trailer "Refs: 12"`) passes the hook.

In a command that the hook cannot read exactly, such as one with an array, an `f() {...}` function, quotes inside `${...}` or an open quote, it reads quoted text as options too: a `-s` inside the message counts as a sign-off, and boilerplate at the start of any line of the command is blocked. A boilerplate `--trailer` anywhere in the command, also in quoted text, is still blocked there. A sign-off is blocked too, unless the message before it holds `(`, `)`, `;`, `&`, `|`, a backtick or a newline: `a=(1); git commit -m "fix(core): a" -s` passes. The message format is checked less: an unquoted message (`-m wip`) is checked only behind `=`, and only the first subject that the hook can read is checked. So `a=(1); git commit -m "fix: a" && git commit -m "Bad"` passes. A commit behind a git option whose value is quoted in part or holds a quoted blank can pass too: `a=(1); git -c user.name="A B" commit -m "Bad"`. This is by design.

Heredoc commit construction (`git commit -m "$(cat <<EOF ... )"`) is blocked outright, in line with the "no HEREDOC tricks" rule above. When no message can be parsed (e.g. `-F file`, an editor commit, a complex construction), the hook allows the commit through rather than blocking on ambiguity.

## Force Push section

The `block_force_push.py` hook enforces the rule in this section, on `Bash` and `Monitor` commands.

Force-pushing rewrites history on the remote and can drop other commits. It must never run automatically as part of an agent's work.

A `git push` is treated as a force push when its arguments include:

- `--force` or `-f` (including bundled short flags such as `-fu`)
- `--force-with-lease`, with or without an `=<arg>` value, and its shortened forms down to `--force-w`
- `--mirror` and its shortened forms down to `--m`
- a `+`-prefixed refspec (`+master`, `+HEAD:master`), which forces that single ref

The same forms count when the push is in a nested command: a subshell, a command substitution, a `bash -c`, `eval` or `ssh` payload, or a here-document that feeds a shell.

When the hook sees one, it blocks the command (exit 2). This does not make force pushing impossible: the block message points at the `!` prefix, which runs a command outside the agent tool layer and so bypasses the hook. A genuine force push therefore always takes a deliberate human action. Plain pushes, `--set-upstream`, and `git fetch --force` are unaffected. A `--force` appearing inside a quoted commit message does not trigger the hook. The exception is text that the hook cannot read exactly, or cannot follow to where it goes (a here-document or a pipe into a program that is not a known plain reader, a command past a reading limit): it then uses a coarser check, which can also deny a mention of a forced push.
