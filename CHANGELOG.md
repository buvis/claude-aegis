# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Changed

- **python**: set Python 3.11 as the minimum supported version.

### Fixed

- **block-suppression-markers**: a lint-suppression marker in a throwaway file below a `docs/dev/tmp/` or `scratchpad/` folder is no longer blocked. Other temporary folders are still checked.

## [0.6.0] - 2026-12-27

### Changed

- **aegis**: a `GATEGUARD_BASH_EXTRA_DESTRUCTIVE` value that is not a valid Python `re` pattern now blocks each Bash and Monitor call with a message that names the variable, until the value is corrected or removed; before, gateguard ignored the value with a warning that the host does not show.
- **gateguard**: `git clean -fd`, `git restore` (also of one file, but not with only `--staged`), `git stash drop`, `git stash clear` and edits in a repository folder `tmp` now ask for facts; the system temporary directories and a safe `$TMPDIR` stay free. A Bash command costs one fact request for each distinct command text.
- **block-invisible-unicode**: a large Edit or Write is now scanned much faster.
- **aegis**: a command run through the Monitor tool now gets the redirect, force-push and gateguard checks, not only the poll-loop check.
- **aegis**: the reminder after a fix commit has new text and now honors `BUVIS_DISABLED_HOOKS` (hook id `nag_sweep_fix`) and `BUVIS_HOOK_DRY_RUN`.
- **aegis**: a `BUVIS_HOOK_DRY_RUN` preview now shows the first line of the reason and at most 200 characters of the target, then `... (<n> characters)`.
- **aegis**: each denial now starts with the recovery step and names its policy; the poll-loop denial names the completion notification instead of a retired tool; a denied `cat` that writes a file now says to use Write; each gateguard message ends with a line that names the `aegis:gateguard` skill.

### Fixed

- **protect-config**: a linter config is now protected also in another letter case or through a link, and more config names of the tools are protected. A new `ruff.toml` below a `pyproject.toml` with a `[tool.ruff]` section is denied.
- **protect-config**: the denial of a config file that does not exist yet now says to continue without it or to ask the user; before, it said to fix the source code.
- **block-invisible-unicode**: more invisible characters are now denied, among them U+00AD, U+061C, U+200E, U+200F and U+FFF9 to U+FFFB.
- **block-suppression-markers**: more forms that the linters accept are now blocked, among them `NOQA` in any letter case, `ruff: ignore[...]` (also with a space before the bracket), adjacent `noqa` codes (`E501F401`), a block-comment `biome-ignore`, `@ts-ignore` inside a block comment, Rust `expect(...)` and Kotlin `@Suppress`. A marker that now covers more codes than before is blocked too, also when the number of markers stays the same (for example `noqa: E501` widened to a bare `noqa`).
- **aegis**: the hooks now start when the plugin path holds a space; before, each edit, Bash and Monitor call was blocked.
- **shell-parse**: guards that read the command word now find it behind a wrapper flag with a separate value (`sudo -u root cat f`, `xargs -n 1 cat`); before, they took the value for the command.
- **aegis**: more Bash commands are now denied. prefer-tools: `grep`, `find`, `cat`, `head` and `tail` after a newline, in a group, subshell, compound statement or `<(...)`, and `head` or `tail` that opens a piped group (`a | (head -5)`); a reader in a substitution inside double quotes (`--body "$(cat notes.md)"`) stays allowed. validate-commit-msg: the message is read as git reads it, for each commit of the command and inside `bash -c`, so `-m wip`, `$'...'` subjects, `--trailer "Co-Authored-By: ..."`, `--signoff` and `-s` are denied. block-working-document-redirects: a redirect or `tee` into `docs/dev/project-management/` or `docs/dev/tmp/` with other capitals, `//`, `/./` or `..` in the path, and a redirect behind a substitution that holds a blank or nested substitutions (`> "$(git rev-parse --show-toplevel)/docs/dev/tmp/y"`). block-poll-loops: a loop that checks with `ps -p` or `ps --pid`. An array (`a=(1 2)`), an `f() {...}` function, quotes inside `${...}` or an open quote make a command unreadable for these guards. There quoted text such as `rg "x; cat y"` or `-m "docs: move a -> docs/dev/tmp/a"`, a reader in a substitution inside double quotes or a `-s` in a commit message is denied too, but commit messages are checked less: an unquoted message is checked only behind `=` (`-m wip` is not), and only the first subject that the check can read is checked. A boilerplate `--trailer` anywhere in the command is still denied there, and a sign-off too, unless the message before it holds `(`, `)`, `;`, `&`, a pipe, a backtick or a newline.
- **aegis**: some harmless text is no longer denied. prefer-tools: `ls | head -5` before a newline or a comment, and a reader named in a comment or a here-document. validate-commit-msg: the `-m` text of another command beside a commit (`git tag -m "Release 1"; git commit -m "fix: a"`). block-working-document-redirects: a path without `$`, a backtick or `{` that leaves the two folders through `..`. block-poll-loops: loop words in quotes or here-documents. block-suppression-markers: a mypy comment that starts with `ignore-errors=False`; only the first option of a mypy comment decides whether it is a marker, so a `disable-error-code` behind it passes too.
- **aegis**: an empty or blank `GATEGUARD_STATE_DIR` now counts as unset, so gateguard uses its default state directory; before, it pruned old state files in the current directory. A leading `~` in the value now expands to the home directory.
- **aegis**: gateguard now prunes an old `state-*.json` file only if it holds gateguard state; before, it deleted any old file with such a name. It also removes the old temporary files that interrupted writes left in the state directory.
- **aegis**: when one check blocks a call and gateguard asks for facts on the same call, the agent now sees both messages; before, Claude Code showed only the fact request, so the agent retried a call that stayed blocked.
- **aegis**: parallel tool calls of one session no longer lose marks, so gateguard does not ask again for facts that the agent already gave.
- **aegis**: gateguard now treats a state file with a timestamp that is not a finite number as expired; before, its marks never expired or the check failed.
- **shell-parse**: in a command that the hooks cannot read exactly, a git call with a substitution before its subcommand (`a=(1); git -C "$(pwd)" reset ...`) now gets the same gateguard and commit checks as one without the substitution; before, a hard reset or a sign-off passed there. A git option value that is quoted in part or holds a quoted blank (`git -c user.name="A B" commit`) can still hide the subcommand there.
- **shell-parse**: hooks no longer slow down badly on a very long command that contains many `&` characters.
- **block-force-push**: a forced push is now denied when it is glued to another command, grouped, inside a substitution or a nested shell command, written by `echo` or `printf` and then run by a shell, after a `#` inside a word, with `push` split by quotes, backslashes or `$'...'`, or written as `--mirror` or a shortened flag. Text holding a forced push is also denied when it is piped into any command that is not a known plain reader.
- **block-force-push**: a plain push followed by `rm -f`, `echo git push -f` and `git stash push -f` are no longer denied, also after a `[[ ... ]]` test that holds parentheses.
- **block-force-push**: in a command that the hook cannot read exactly, such as one with an array or a function, a forced push is now denied also when an unquoted substitution that holds a pipe or `&&`, or an apostrophe in a here-document, stands before the force flag. In such a command, a flag with an `f` or a word with a leading `+` anywhere after a plain `git push` is denied too.
- **gateguard**: destructive text behind a subcommand named `eval` of another program (`yq eval`, `warden eval "rm -rf x"`) is no longer gated, because only the shell runs `eval`.
- **gateguard**: destructive text in quotes (`git commit -m "say \"rm -rf x\" now"`), in a comment (`ls # rm -rf x`), in a plain text argument (`echo rm -rf x`) or in a here-document that no shell, job runner or SQL client reads (`cat > a.sh <<'EOF'`) is no longer gated, and neither is `git push --force-if-includes` alone. Other flag spellings (`rm -fr`, `rm -r -f`, `git push -f`, `git -C dir reset --hard`), quoted SQL for an SQL client (`psql -c "drop table x"`) and paths that leave an exempt folder through `..` no longer pass without a fact request. Text that `echo`, `printf` or a here-document hands to a shell or a job runner (`su`, `at`, `batch`, `parallel`, `crontab`), SQL attached to any group of flags (`psql -ec'...'`, `sqlcmd -Q"..."`) and a `git` or other command that `find -exec` runs, whatever `find` options follow it, ask for facts too. Accepted losses, no longer gated: words that only contain `truncate` (`cat truncate.log`), a command-word default (`${X:-rm -rf build}`), an escaped `\truncate` behind a runner (`docker exec c \truncate -s 0 f`) and a here-document that `$BASH` reads.
- **validate-commit-msg**: a command that only names a commit, in quotes or in a here-document that no shell reads, is no longer blocked.
- **block-working-document-redirects**: the text of a redirect in a comment, in quotes, or in a here-document that no shell reads is no longer blocked.
- **aegis**: accepted loss: validate-commit-msg and block-working-document-redirects no longer check a here-document that a shell reads through `$BASH`, `su`, a group (`(bash) <<EOF`, `{ bash; } <<EOF`) or `source /dev/stdin`. They still check one that `bash` or `sudo bash` reads.
- **aegis**: a large harmless Bash command is no longer blocked because the checks ran out of time.

## [0.5.0] - 2026-12-22

### Added

- **aegis**: `block_invisible_unicode` denies an Edit/Write/MultiEdit whose content carries invisible or format Unicode (Tag block, bidi controls, zero-width and filler code points), naming each code point, its Unicode name and its line; emoji joiners, variation selectors and a leading UTF-8 BOM stay allowed.
- **aegis**: gateguard denies a destructive Bash command matching an operator-supplied `GATEGUARD_BASH_EXTRA_DESTRUCTIVE` regex, in addition to its built-in checks.
- **aegis**: `BUVIS_HOOK_DRY_RUN` previews a hook's allow/block decision on stderr without enforcing it, and `BUVIS_DISABLED_HOOKS` (comma-separated hook ids) makes a listed hook pass through with a warning; `block_suppression_markers`, `protect_config`, `prefer_tools`, `block_working_document_redirects`, and `validate_commit_msg` are the first hooks to honor both.
- **aegis**: after a `fix` commit through Bash, `nag_sweep_fix` reminds the agent to sweep the codebase for the same bug pattern elsewhere.

### Changed

- **aegis**: hook deny messages lead with the recovery step; gateguard denials end with an unattended closing line.
- **aegis**: a single `hooks/dispatch.py` command per matcher now runs the nine PreToolUse checks in-process, so a gated Bash call starts 1 hook process instead of 6 and an Edit/Write/MultiEdit call starts 1 instead of 3; the strictest decision across the checks still wins. When one check blocks a call and gateguard asks for facts on the same call, the agent gets the two messages together.
- **aegis**: a check that crashes, cannot be imported or exits with an unknown code now blocks the call and names itself, instead of letting the call pass with no visible sign; this includes an internal error of gateguard. `BUVIS_DISABLED_HOOKS=<check>` switches a failed check off until it is repaired.
- **aegis**: when the checks do not finish in 4 seconds (a very large command), the call is blocked with a message that names the check that ran at that moment; before, Claude Code ran the call with no verdict after the 5 second limit of the hook. The call is also blocked when the dispatcher itself fails. The hook entries also set `onFailure: block`, so Claude Code 2.1.295 or later blocks a call when the hook cannot start, for example without `python3`. On Windows only that host setting covers a slow check.

### Fixed

- **aegis**: prefer_tools now denies a path-qualified reader such as `/bin/cat file`, which previously slipped through.
- **aegis**: prefer_tools now denies a reader hidden behind a background separator, such as `sleep 1 & cat file`.
- **aegis**: prefer_tools now denies a reader behind a wrapper command, such as `timeout 5 grep pat .`.
- **aegis**: the working-document redirect guard no longer denies a redirect that appears only inside quoted text, such as `git commit -m "block > docs/dev/tmp/"`; a redirect in a payload handed to `eval`, to `trap`, or to a nested shell that the guard knows (the POSIX shells, `fish`, `csh`, `tcsh`, `su -c`, `watch`) is still denied, and so is one in a command that has a backslash-escaped quote, a comment or a here-document, where the guard cannot tell quoted text from a command.
- **aegis**: prefer_tools no longer denies `cmd | head` / `cmd | tail` when trimming a command's stdout (closes GitHub issue #1); a file-reading form (`cmd | tail -n file`) still denies.
- **aegis**: gateguard now denies `git checkout`/`git switch` discard forms (including the stricter `git checkout HEAD -- path`, working as designed, a path-qualified git such as `/usr/bin/git checkout -f`, and an individually-quoted operand such as `git checkout "-f"`), destructive commands hidden inside an `eval` payload, and `find ... -delete` - closing several bypasses of its destructive-command check. A command that holds more than 64 distinct `eval` or `<shell> -c` payloads is gated without more parsing.
- **aegis**: gateguard no longer denies `git checkout` with a long option that discards nothing (`--track`, `--no-track`, `--quiet`, `--detach`, `--orphan`, `--guess`, `--no-guess`, `--progress`, `--no-progress`). Every other long option still denies, also after one of these, and so does the `--` separator.
- **aegis**: gateguard's command tokenizer no longer misses a destructive `git checkout`/`git switch` discard form split across a shell line continuation or hidden behind a quoted operand containing a literal newline.
- **aegis**: gateguard no longer crashes on a malformed transcript line (valid JSON but not an object).
- **aegis**: gateguard keeps its gate when its state file is damaged, or when a destructive command or a long session id holds a lone surrogate; before, the call passed with no fact request.
- **aegis**: gateguard no longer denies each retry of the same edit with no end when it cannot save its state; the call is blocked with a message that names the check and tells how to switch it off.
- **aegis**: `block_suppression_markers` now checks a Write over a file that is not UTF-8 or that it cannot open; before, the check failed and the call passed.
- **aegis**: documents (`.md`, `.markdown`, `.txt`, `.rst`) that merely name a lint-suppression marker are no longer blocked; code files are scanned as before.

## [0.4.1] - 2026-10-11

### Fixed

- **protect-config**: allow writing a `ruff.toml` that only pins `target-version`, so ruff stops applying fixes the supported Python cannot run; any other ruff config change stays blocked.

## [0.4.0] - 2026-10-03

### Changed

- **working documents**: enforce tracked durable artifacts in
  `docs/dev/project-management/` and disposable assets in `docs/dev/tmp/`;
  rename the redirect hook accordingly.

## [0.3.2] - 2026-08-26

### Changed

- **aegis**: `rules/working-documents.md` now describes the layout that is actually enforced. `dev/local/meta/` is named as the keepers' canonical home (root holds compat symlinks that retire with `~/.claude` PRD 00139), `agoge-profile.md` joins the keeper list, the write-time enforcement by `enforce_prd_location.py` is stated, `prds/` lifecycle subdirs and the `hold/` state are covered, and the GC horizons are corrected (tmp 7d in flight / 3d idle, unrecognized top-level dirs 7d). Drops the false claim that a new top-level dir is "kept-but-unclassified forever".

## [0.3.1] - 2026-07-19

### Fixed

- **aegis**: gateguard deny messages, the gateguard recovery skill, and `rules/tools.md` now point at tools that exist everywhere (`rg -n`, `rg --files`, Explore agent) instead of the native Grep/Glob tools, which are unregistered in some builds - and whose Bash fallback (`grep`) aegis itself denies. Also retires the deprecated `TaskOutput` recommendation in favor of task-notification + Read.

## [0.3.0] - 2026-07-12

### Added

- **aegis**: gateguard honors `GATEGUARD_EXEMPT_GLOBS` - comma-separated fnmatch patterns that exempt matching paths from the Edit/Write/MultiEdit fact-forcing gate (generated code, vendored trees, and other targets where the fact list carries no signal). Ported from upstream ECC gateguard.
- **aegis**: `rules/working-documents.md` documents the dev/local layout/GC contract (root keepers, PRD-numbered satellites, tmp/autopilot TTLs, curated flag-dirs) enforced by the buvis `purge-devlocal` skill - the canonical copy, replacing the duplicate in the private global rules.

## [0.2.2] - 2026-07-10

### Fixed

- **aegis**: gateguard no longer gates temp/scratch paths (`/tmp/`, `/var/folders/`, session `scratchpad/` dirs, relative `tmp/`). Throwaway files have no importers or consumers to investigate, and gating them produced consecutive-deny retry storms (observed 14 Write denials in a row in one session) with zero signal.

## [0.2.1] - 2026-07-08

### Fixed

- **aegis**: `prefer_tools.py`'s `head`/`tail` deny message no longer suggests only the Read tool, which cannot read a process's stdout. For `cmd | head/tail` it now routes to running the command bare (Bash truncates long output) or redirecting to a file and Reading that, so a blocked agent recovers in one step instead of guessing.

## [0.2.0] - 2026-06-16

### Added

- **aegis**: `gateguard_fact_force.py` hook - a fact-forcing PreToolUse gate that denies the first Edit/Write per target (and destructive Bash commands like `rm -rf`, `git reset --hard`, `git push --force`) with a fact list to gather before retrying, then allows the retry once the same target recurs in the session. Registered on the `Edit|Write|MultiEdit` and `Bash` matchers. Ships with a companion `skills/gateguard/SKILL.md` operator skill (aegis's first bundled skill) that explains how to respond to a `[Fact-Forcing Gate]` denial.

### Fixed

- **aegis**: gateguard now gates `MultiEdit` on the real top-level `file_path` payload. It previously read a per-edit `file_path` the tool never sends, so MultiEdit calls were never gated.
- **aegis**: gateguard's destructive-Bash detection now catches `dd if=/absolute/path` and destructive payloads inside `bash -c "..."` / `sh -c "..."` (including path-qualified shells like `/bin/bash`, bundled flags like `-xc`, a `--` before the script, and operand-taking options before `-c` such as `bash -O extglob -c ...` or `bash --rcfile FILE -c ...`), while still allowing quoted search patterns such as `grep -iE 'rm -rf'`.
- **aegis**: gateguard now fails open (allows, exit 0) on malformed-but-valid-JSON payloads (non-string `tool_name`, non-dict `tool_input`, non-string `file_path` or `command`) and on state-directory IO failures, instead of crashing.
- **aegis**: shared `_common.read_input()` returns `{}` on an interactive TTY instead of blocking on stdin, so running any hook by hand in a terminal no longer hangs.
- **aegis**: `prefer_tools.py` now routes blocked `grep`/`find` to `rg` (targeted search) or the `Explore` agent (broad fan-out) instead of the native `Grep`/`Glob` tools, which are unregistered in current native builds; the previous message told agents to use a tool that does not exist.

## [0.1.5] - 2026-05-31

### Added

- **aegis**: `block_suppression_markers.py` now detects more suppression forms - ruff/flake8 file-level disables, pyright and mypy ignores, bandit nosec, and biome-ignore.
- **aegis**: dedicated test suites for `prefer_tools.py` and `block_suppression_markers.py` (closes the 0.1.1 known gap); the suite is now 142 subprocess-based tests.

### Changed

- **aegis**: `block_poll_loops.py` now requires a completion exit (a `break`, or an `until` condition) alongside a file poll. A bare metric/monitor loop with no completion `break` (e.g. `while true; do du -sh /var; sleep 60; done`) is no longer blocked; process-liveness loops still are.
- **aegis**: `prefer_tools.py` ignores matches inside quoted strings, so a denied word merely named in a commit message (`git commit -m 'see a | grep b'`) no longer false-blocks.
- **aegis**: all seven hooks now share `_common` (`read_input`/`allow`/`block`); `prefer_tools.py` and `block_suppression_markers.py` no longer reimplement stdin parsing.

### Fixed

- **aegis**: `block_suppression_markers.py` no longer crashes (exit 1 traceback) on empty or malformed input; it now fails open like the other hooks.
- **aegis**: `validate_commit_msg.py` no longer misses boilerplate or bad format in multiple `-m` flags, `--message=`, no-space `-m"x"`, grouped `-am`, or env-var / `git -c`-prefixed commits; heredoc commit construction is now blocked outright.
- **aegis**: `block_force_push.py` now catches `git` invoked by path (`/usr/bin/git push --force`) and no longer false-blocks a plain push whose trailing shell comment mentions `--force`.
- **aegis**: `block_devlocal_redirects.py` now catches the `>|` noclobber-override redirect and no longer blocks a `tee` that only reads from `dev/local/`.
- **aegis**: the plugin and marketplace manifests advertised "five hooks"; corrected to seven (`block_poll_loops` and `block_force_push` were omitted).

## [0.1.4] - 2026-05-18

### Added

- **aegis**: `block_force_push.py` hook - denies any `git push` carrying a force indicator (`--force`, `-f`, `--force-with-lease`, or a `+`-prefixed refspec). The block message points at the `!` prefix, which runs a command outside the agent tool layer, so a force push always takes a deliberate human action and never runs silently. Tokenizes the command with `shlex` and scans per shell segment, so a `--force` inside a quoted commit message does not false-trigger. Registered under the existing `Bash` PreToolUse matcher.

## [0.1.3] - 2026-05-18

### Added

- **aegis**: `block_poll_loops.py` hook - denies hand-rolled task-completion poll loops (`while`/`until` + `sleep` + a `wc`/`stat`/`du` size check, a `*.output`/`tasks/` path, or a `kill -0`/`pgrep` process-liveness check) in `Bash` and `Monitor` tool calls, pointing to the `TaskOutput` tool instead. Registers a new `Monitor` PreToolUse matcher.

## [0.1.2] - 2026-05-11

### Fixed

- **aegis**: wrap `hooks/hooks.json` event config in a top-level `hooks` object so Claude Code's plugin loader accepts the file (previously failed with "expected record, received undefined" at path `hooks`, leaving all five PreToolUse hooks unregistered).

## [0.1.1] - 2026-05-11

### Known gaps

- `prefer_tools.py` and `block_suppression_markers.py` ship without dedicated tests. Add coverage before the next minor release.

## [0.1.0] - 2026-05-11

### Added

- Initial release with five PreToolUse hooks:
  - `prefer_tools.py` — denies `grep|find|cat|head|tail` in Bash, surfacing Grep/Glob/Read alternatives (including inside pipes, chains, and subshells).
  - `block_devlocal_redirects.py` — denies shell redirects (`>`, `>>`, `&>`, `tee`) into `dev/local/`.
  - `block_suppression_markers.py` — denies Edit/Write/MultiEdit that newly adds lint or type-checker suppression comments across Rust, Python, JS/TS, Java, Go, and C/C++.
  - `protect_config.py` — denies Edit/Write/MultiEdit on ESLint, Prettier, Biome, Ruff, Stylelint, Markdownlint, Clippy, SwiftLint, and ShellCheck config files.
  - `validate_commit_msg.py` — denies `git commit -m` messages that don't match the conventional commit format, end with a period, or contain `Co-Authored-By` / `Signed-Off-By` / `Generated-By` trailers.
- Companion `rules/` directory with `tools.md`, `working-documents.md`, `coding-style.md`, and `development-workflow.md` documenting the enforced policy.
- Test suite covering `block_devlocal_redirects`, `protect_config`, and `validate_commit_msg` (49 tests, subprocess-based).
- `dev/bin/release` script for SemVer-aware version bumps.
