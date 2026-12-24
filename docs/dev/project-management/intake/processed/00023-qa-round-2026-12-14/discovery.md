# Discovery: close the open findings of the QA round of 2026-12-14

## Classification

Depth: comprehensive | Date: 2026-12-24

Source: `idea.md` beside this file. This document also covers intake 00021 (`gateguard-destructive-flag-forms`) and intake 00022 (`first-binary-wrapper-value-flags`), because their work is part of candidates 5 and 7. Findings are named by report and number (A12, B9), as in `docs/dev/project-management/reviews/agoge-2026-12-14-triage.md`.

## Problem

The QA round of 2026-12-14 left seven groups of open findings. Three kinds of harm stay in aegis 0.5.0:

- A guard misses the usual spelling of the thing that it guards. `git clean -fd`, `rm -fr x`, `git restore .` and `echo a;git push -f` all pass.
- A guard stops harmless work. `git push origin master` followed by `rm -f build.log` on the next line is denied as a force push, and a script that only quotes a bad commit command is denied.
- One wrong setting can delete files of the user: an empty `GATEGUARD_STATE_DIR` makes gateguard prune `state-*.json` in the current directory (A12).

Most of these faults have one cause: six checks read a shell command with their own regular expressions or with `shlex`, and each one models a different part of the shell.

## State at `39de284`, measured 2026-12-24

A probe ran 218 calls in process against the hooks. The baseline suite passes: 755 tests on Python 3.13.

| Finding | Result |
|---|---|
| B3, A30 | Reproduced. 8 force-push forms pass (glued `;`, `( )`, `$( )`, `bash -c`, `eval`, `#` in a branch name, `--mirror`, `--force-with`). New: `echo git push -f` and `git stash push -f` are denied although they push nothing. |
| B4, 00021 | Reproduced: `rm -fr`, `rm -rfv`, `rm -r -f`, `rm --recursive --force`, `git clean -fd`, `-fdx`, `-xfd`, `-d -f`, `--force`, `git -C . reset --hard`, `git restore .`, `find . -exec true {} \; -delete`. New: `rg truncate src` and `echo rm -rf x` are denied although they change nothing. |
| B6 | Reproduced: an apostrophe in a comment, `"$(rm -rf build)"`, SQL and `ssh` text in quotes. |
| B25, A26 | Reproduced on HEAD: `-m wip`, `--trailer`, `$'...'`, `--signoff`, `-c 'a=b;c'`. |
| A18 | Reproduced on HEAD for commit messages and poll loops: text in quotes or in a here-document is denied. |
| A41 | Reproduced on HEAD: `//`, `/./`, another letter case, a quoted path with a space, `ps -p` loops. |
| A16 | Confirmed in a live session: Claude Code runs the aegis hook on a `Monitor` call and obeys the block. Only `block_poll_loops` is routed there. |
| A17 | Partly fixed: `true & cat f` is denied now. Newline, `( )`, `{ }` and `if ...; then` still hide the command. |
| A27 | `ls \| head -5 & wait` passes now. The newline and comment forms are still denied. |
| 00022 | Reproduced: all five forms of the intake item. |
| B14, A22, A24, B15, B16, B28 | Reproduced. |
| B9 | Cause found. `shlex` is quadratic on one large argument: 75, 150 and 300 KB take 0.05, 0.22 and 0.71 s. A one-pass regular expression takes less than 0.001 s for each. A cache around `shlex` would only move the limit. |
| B7, B8, B10, A11 | Reproduced: 40 KB of `git` 1.3 s; 20 KB of `>` 1.4 s; 60 `eval` words before 100 KB 3.1 s; 200 KB of `find` 26.6 s. |
| B20, B21 | Small: 0.4 s for 400 KB of `&`, 0.4 s for a write of 1 MB. |
| Test isolation (B29 review, item 6) | Reproduced: 14 failures, in `test_deny_first_line.py`, `test_dispatch.py`, `test_gateguard_fact_force.py` (`TestRunParity`) and `test_loop_fixtures.py`. |

## Requirements

Eight PRDs, in build order. Candidate 7 of `idea.md` becomes two PRDs (P6 and P7), because one PRD would be too large. Candidate 3 is closed.

### Must have

**P1. Gateguard state** (candidate 1: A12, B12, B23, A32, test isolation). Depends on nothing. Build it first: it can delete files.
- An empty or blank `GATEGUARD_STATE_DIR` counts as unset. A leading `~` is expanded.
- The pruner deletes an old `state-*.json` only when its content is gateguard state: a JSON object with a `checked` list and a numeric `last_active`. Any other file stays.
- The pruner also deletes an old temporary file of an interrupted write, only when its name has the exact form that gateguard gives it (`state-<key>.json.tmp.<8 characters>`).
- Parallel calls of one session lose no mark: the read, change and write of the state happen under a file lock. Where Python has no `fcntl` (Windows), the present behaviour stays.
- When the state cannot be saved, the block names the directory. It does so today through the error text; a test must pin it.
- No test takes a `GATEGUARD_*` value from the shell that runs it.

**P2. One linear shell scanner** (candidate 2: B9, B20). Depends on nothing. P3 to P6 depend on it.
- `hooks/shell_parse.py` gets one function that reads a command once and returns its simple commands: words with quotes removed, the operator before each command, and the redirect targets.
- It models: unquoted `;`, `&`, `|`, `&&`, `||`, `|&` and newline as separators; `( )`, `{ }` and shell keywords (`if`, `then`, `do`, `while` and the others) before a command word; backslash escapes and line continuation; `'...'`, `"..."` and `$'...'`; comments (`#` only at the start of a word); here-document bodies as data; `$( )` and backticks as nested commands, also inside double quotes and in a here-document with an unquoted delimiter; here-strings (`<<<`) and `<<-`; arithmetic (`$(( ))`, `(( ))`), where `<<` is not a here-document; process substitution (`<( )`, `>( )`) as nested commands; `case` patterns.
- Syntax that is not in this list gives "not parsed", never a guess.
- A table test compares the scanner with the commands that real `bash` runs, for operators, comments, here-documents and the forms above. It runs only harmless commands.
- Its time grows linearly with the size of the command. This PRD measures it for 300 KB of each shape in the table above.
- The result is cached for the process, so the checks of one call share it.
- Text that it cannot parse gives a clear "not parsed" result and a coarse word list, also in linear time: the text split on whitespace and separators, with quotes ignored. From P3 on, each check applies its rules to that list, and the old parsing code of the check goes away. A verdict on such text may only become stricter.
- A CI job on Python 3.9 imports each hook and runs the dispatcher tests.
- This PRD changes no verdict. It adds the function, its tests, the CI job, and the one-character fix for B20.

**P3. Force-push guard** (candidate 4: B3, A30). Depends on P2.
- A push is read from the words of a real `git push` command: behind wrappers, after git global options (`-C`, `-c`, `--git-dir` and the others), in a nested command, in a `<shell> -c` payload and in `eval`.
- `git` counts at any unquoted word position of a simple command, not only as its first word, so a push behind a program that runs commands is still found. The one exception is the arguments of a command that only prints or searches text: `echo`, `printf`, `rg`, `grep`. P4 uses the same rule and the same list.
- These commands are denied today and stay denied, each in a named test: `docker exec c git push -f`, `sudo -u bob git push -f`.
- `--mirror` and the shortened forms of `--mirror` and `--force-with-lease` that git accepts are denied. `--force-if-includes` alone is not a force push.
- `git push origin master` with `rm -f x` on the next line or after `;` passes. `echo git push -f` and `git stash push -f` pass.
- The helper that finds the git subcommand is shared: P4 and P6 use it.

**P4. Destructive commands in gateguard** (candidate 5: B4, B6, B28, intake 00021). Depends on P2 and P3.
- Commands are found by the rule of P3: at any unquoted word position, except in the arguments of `echo`, `printf`, `rg` and `grep`. These commands gate today and stay gated, each in a named test: `docker exec c rm -rf /data`, `kubectl exec p -- rm -rf /data`, `find . -exec rm -rf {} \;`, `sudo -u root rm -rf /data`.
- `rm` gates when it is recursive and forced, in any spelling. `rm -r` and `rm -f` alone pass, as today.
- A force push gates by the function of P3. The own pattern of gateguard for it goes away, so `git push --force-if-includes` alone passes in both checks.
- `git clean` gates when it is forced and is not a dry run (`-n`, `--dry-run`).
- `git reset --hard`, `git checkout` and `git switch` keep their present rules, and also gate after git global options.
- `git restore` gates when it writes the working tree, so `--staged` alone passes. `git stash drop` and `git stash clear` gate. The rule: gate a git command that can destroy work that was never committed.
- `find` gates with `-delete`, also after `-exec ... \;`.
- SQL (`drop table`, `delete from`, `truncate`) gates in all input of an SQL client: its arguments (also inside quotes), a here-document (quoted or not), a here-string, and the text of an `echo` or `printf` that is piped to it. The clients: `psql`, `mysql`, `mariadb`, `sqlite3`, `duckdb`, `sqlcmd`, `clickhouse-client`, also behind a program that runs commands (`docker exec -i db psql`).
- A bare SQL statement as the command (`drop table users`) still gates, as today. `truncate` and `dd if=` gate as commands. `rg truncate src` passes.
- The remote command of `ssh` is read as a command.
- A comment cannot hide the next line, and a nested command inside double quotes is read. Text in a quoted here-document gates only when a shell or an SQL client reads it.
- The path exemptions use the normalized path. A temporary directory counts only at its real place (`/tmp`, `/private/tmp`, `/var/folders`, `/private/var/folders`, `$TMPDIR`). `$TMPDIR` counts only when it is an absolute path that is not `/`, the home directory or a parent of the current project; any other value is ignored. A folder named `tmp` inside a repository is gated. `docs/dev/tmp/` and `scratchpad/` stay exempt.

**P5. Scan time** (candidate 6: B7, B8, B10, B21, A11). Depends on P3 and P4.
- `validate_commit_msg` and `nag_sweep_fix` find the commit through the scanner, not through a repeated regular expression.
- `block_working_document_redirects` reads the redirect targets from the scanner.
- Gateguard limits the total size of the nested payloads that it reads. Past the limit the command counts as destructive, so gateguard asks for facts and the retry passes.
- `block_invisible_unicode` uses one compiled character class.
- One Bash call through the dispatcher, with all its checks, finishes a 300 KB command of each shape in the table above in less than 2 s on the CI machines. The watchdog stops all checks together at 4 s.

**P6. Coverage of the Bash guards** (candidate 7, first half: B25, B26, B27, A27, A16, A18, intake 00022). Depends on P5.
- `prefer_tools` sees a reader after a newline, in `( )`, in `{ }` and after a shell keyword. `ls | head -5` passes also before a newline or a comment.
- Wrapper flags that take a separate value are skipped with their value: the table of intake 00022, each flag checked against the manual page.
- `validate_commit_msg` reads `-m wip`, `$'...'` and `-c 'a=b;c'`, and denies a forbidden trailer that comes through `--trailer`, `--signoff` or `-s`, also in a group such as `-sm`. `-S` (sign with a key) stays allowed.
- `validate_commit_msg` and `block_poll_loops` ignore text in quotes and in here-documents, except when a shell or `eval` reads it.
- `block_poll_loops` also knows `ps -p`.
- `block_working_document_redirects` compares the normalized target without regard to letter case, also for a quoted target with a space.
- `Monitor` commands also go through `block_force_push`, `gateguard_fact_force` and `block_working_document_redirects`. They do not go through `prefer_tools`: `tail -f log | grep --line-buffered` is the documented use of Monitor.
- The time test of P5 stays green.

**P7. Coverage of the edit guards** (candidate 7, second half: B11, B14, A22, A24, B15, B16). Depends on nothing.
- The hook commands work from a plugin path with a space. A test runs them from such a path.
- `protect_config` denies when the lower-case name of the given path or of the real path is protected, so another letter case and a symbolic link do not pass. A test covers each direction: a link to a protected file, and a protected name that is itself a link.
- `protect_config` knows the other names that each tool of its list reads (Stylelint, Markdownlint, Prettier) and the config files of flake8, mypy, golangci-lint, pylint, pyright and oxlint. Each name is checked against the documentation of the tool.
- A new `ruff.toml` or `.ruff.toml`, also an empty one or one with only a version pin, is denied when a `pyproject.toml` in the same or a parent directory has a `[tool.ruff]` section.
- `block_suppression_markers` matches the letter case and the comment forms that each linter accepts, and also `#[expect(` and `@Suppress(`. An edit that removes all codes from a marker, or adds a code to one, counts as a new marker. An edit that only removes some of the codes passes.
- `block_invisible_unicode` also denies U+200E, U+200F, U+061C, U+00AD, U+034F, U+2065, U+206A to U+206F, U+FFA0, U+FFF9 to U+FFFB, U+17B4, U+17B5 and U+1D173 to U+1D17A.

**P8. Messages and documents** (candidate 8: B17, B18, B19, B30, B31, B32, B34, B36 to B41, A34, A36, A38, A44). Depends on all others, so that the documents describe the final behaviour.
- Each denial starts with the recovery step (B19) and names its policy file or skill (B40, A36). `rules/coding-style.md` gets a short section for invisible Unicode, which has no policy text today.
- The poll-loop message names the completion notification and Read, not `TaskOutput` (B18).
- The reminder after a fix commit says "search the codebase for the same bug pattern" and names `/sweep-fix` only as an option for a person who has that skill (B17).
- `cat > file` and a `cat` here-document get the advice to use Write (B31).
- The dry-run preview shows at most 200 characters of the command (B30).
- `nag_sweep_fix` honors `BUVIS_DISABLED_HOOKS` and `BUVIS_HOOK_DRY_RUN` (B38).
- README, SKILL and CHANGELOG match the code: exemptions (B32), number of hooks (B34), 3 hook processes and not 4 before 0.5.0 (B36; `v0.4.1` registers three edit hooks), disabled hooks (B37), languages (B39), tool names (B41, A44), where a dry-run preview appears (A38), and no reminder for `git commit -q` (A34).
- A test fails when README does not list a check that the dispatcher routes, so that the list cannot drift again.

### Nice to have

- None. An item that is not in a list above is out of scope.

### Out of scope

- A sandbox. Gateguard stays a speed bump (scope rule of PRD 00004). Interpreter payloads (`python -c`) and scripts on disk are not read.
- `git branch -D` and `git worktree remove --force`: committed work stays in the reflog. An operator can add them with `GATEGUARD_BASH_EXTRA_DESTRUCTIVE`.
- `git push --delete` and `--prune`, and a remote that is configured as a mirror.
- `pyproject.toml`, `setup.cfg`, `tox.ini`, `tsconfig.json` and `package.json`: they hold other settings too.
- `cd docs/dev/tmp && echo x > a`: it needs a model of the working directory. The guard is a convenience rule.
- Shell suppressions of languages that the table does not name (Ruby, shellcheck).
- U+2028 and U+2029 (line separators), and the Mongolian variation selectors, for the same reason as the other variation selectors.
- A switch for the time limit, and a watchdog on Windows.

## Constraints

- Standard library only. The tested floor is Python 3.10; the hooks must also import and run on 3.9.
- The decisions of the owner of 2026-12-20 stay: no loop exception (A2), a late or failed check blocks (B1, B5).
- New shell parsing goes only into `hooks/shell_parse.py`.
- A verdict may become an allow only where this document names the case.
- Each PRD must be buildable with no person in the loop.
- The repository is public: no personal names or paths in committed text.

## Codebase Context

- **Relevant code**: `hooks/shell_parse.py` (`tokenize`, `split_segments`, `peel_command`), `hooks/gateguard_fact_force.py` (`_is_destructive`, `_nested_payloads`, `_punctuation_aware_tokens`, `prune_stale_state_files`, `is_working_doc_path`), `hooks/block_force_push.py`, `hooks/validate_commit_msg.py`, `hooks/block_working_document_redirects.py`, `hooks/block_poll_loops.py`, `hooks/prefer_tools.py`, `hooks/protect_config.py`, `hooks/block_suppression_markers.py`, `hooks/block_invisible_unicode.py`, `hooks/nag_sweep_fix.py`.
- **Integration points**: `ROUTES` in `hooks/dispatch.py` and `TOOL_MAP` in gateguard for Monitor; `hooks/hooks.json` for the quoted path; `emit` in `hooks/lib/hook_flags.py` for the preview.
- **Conventions**: each check exposes `run(payload)`; tests are `unittest` classes, because `dev/bin/release-checks` runs `unittest discover` and would skip a bare test function.
- **Similar implementations**: gateguard has its own second splitter (`_punctuation_aware_tokens`, `_split_newlines_quote_aware`). P2 replaces both; P4 deletes them.
- **Tests that pin message text**: `test_deny_first_line.py`, `test_block_poll_loops.py`, `test_nag_sweep_fix.py`, `test_block_invisible_unicode.py`, `test_loop_fixtures.py`.

## Approach

- **Chosen**: one linear scanner first (P2), then one PRD for each guard that uses it.
- **Why**: the misses, the false denials and the slow scans have the same cause. With the scanner, P3 to P6 become rules on words, not new patterns.
- **Rejected alternatives**:
  - Cache the `shlex` tokens and keep the checks as they are. It is the smallest change and it answers B9 as written. But `shlex` stays quadratic, and it does not see glued separators, so P3, P4 and P6 would each need their own parser again.
  - Add a pattern for each missed spelling. It is quick and changes few tests. But the next spelling passes, and more patterns make the scan-time findings worse.
  - Deny each command above a size limit. It is simple and safe. But it stops legitimate large here-documents, and it fixes no spelling.

## Success Criteria

- Each PRD holds a table of commands and wanted verdicts: the evidence in the two QA reports and the intake items for its findings, and each command that this document names. Each row is a named test. (The probe of 218 calls was not saved.)
- Each command that the present tests allow or deny keeps its verdict, except the cases that this document names.
- The four `test` cells are green after each PRD, and from P2 on also the job on Python 3.9.
- After the last PRD, `/run-agoge` on aegis reports none of these findings again.

## Risks

- **The scanner reads a command differently from the shell**, and a guard gets weaker: P2 changes no verdict, and a parity test compares its words with `shlex` for each command in the present test files that has no operator, comment or here-document. The table test against real `bash` covers those three, and syntax that the scanner does not know gives "not parsed".
- **More denials in daily work** (`git clean -fd`, `git restore`, `git stash drop`, files in a repository folder named `tmp`): a file costs one fact request for each path, and a Bash command costs one for each distinct command text in a session, so `git restore a.py` and `git restore b.py` cost two. The release note names them and this cost.
- **Fewer denials from text matching** (`echo rm -rf x`, quoted here-documents): a payload that a shell or `eval` reads is still read, and text that cannot be parsed is checked as a coarse word list, which may only be stricter.
- **P5 moves limits that tests measure on slow CI machines**: the limit of 2 s for the full call is an estimate, half of the 4 s of the watchdog. P2 measures the scanner; correct the limit in P5 if the measurement asks for it.
- **U+200E and U+200F are legitimate in right-to-left text**: the hook already accepts this cost for U+200C. `BLOCKED_RANGES` is the one constant to narrow.

## Open Questions

- None that stops a PRD. The choices marked "agent" in the log are open for the review of this document.

## Discovery Log

No question went to the owner before the review (Q8): the reports, the triage record and the probe answer them, and each choice below can be reversed before the release.

### Q1: What triggers this need?
**Answer**: the QA round of 2026-12-14 (from `idea.md`). The triage accepted each group as work.

### Q2: One PRD or several?
**Answer**: several in a fixed order (from `idea.md`). Agent: candidate 7 becomes two PRDs, and candidate 2 becomes the scanner, because the measurement shows that `shlex` is the cost.

### Q3: Is A32 (lost marks of parallel calls) worth a lock?
**Answer**: agent: yes. The docstring of gateguard rejects a lock because parallel calls are rare. Hosts now send parallel edits, and the first QA round lost up to 2 of 20 marks.

### Q4: Which git commands join the gate?
**Answer**: agent: those that destroy work that was never committed (`restore`, `stash drop`, `stash clear`). `branch -D` stays out.

### Q5: Is a folder named `tmp` in a repository exempt?
**Answer**: agent: no (B28, recommended option). Release 0.2.2 exempted relative `tmp/` paths; the host sends absolute paths, so the reason for that exemption stays covered by the system directories.

### Q6: Which checks run on Monitor?
**Answer**: agent: the three that protect data and the poll-loop check, not `prefer_tools`.

### Q7: Does the reminder keep `/sweep-fix`?
**Answer**: agent: as an option after the general advice, because the plugin does not ship it and the owner uses it.

### Q8: What did the review of this document change?
**Answer**: the owner decided 13 findings on 2026-12-24 (`/review-discovery-doc`), and the text above holds the results. The decisions: match commands at any unquoted position except after text commands (P3, P4); gate all input of an SQL client (P4); one coarse fallback for text that cannot be parsed, and no guess on unknown syntax (P2); check the given and the real name of a config (P7); one push rule for both checks (P3, P4); validate `$TMPDIR` (P4); one time limit for the full call (P5, P6); `-s` counts as `--signoff` (P6); compare the codes of a marker (P7); a CI job on Python 3.9 (P2); each PRD lists its commands; the true cost of a denial (Risks).

### Q9: Which choices came up while the PRDs were written?
**Answer**: agent, 2026-12-24. P1 to P8 are the PRDs 00023 to 00030, in this order. Each choice can be reversed before the build:
- Text that is not parsed gives commands with a `coarse` mark, so that each guard has one code path (00024). Arrays, functions and extended patterns are such text.
- The text of a redirect in a comment, in quotes, or in a here-document that no shell reads is no longer denied, because the guard reads real targets (00027). The document named this for commit messages and poll loops only.
- `/var/tmp` is not a temporary directory for gateguard, because the list of P4 does not name it (00026).
- `git commit -m fix: ok` stays allowed: a present test wants it, and git rejects the command (00028).
