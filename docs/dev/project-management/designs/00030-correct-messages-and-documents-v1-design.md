# Design: correct the messages and the documents (PRD 00030)

## Architecture fit

Text changes in the existing checks under `hooks/`, one small behavior change in `hooks/nag_sweep_fix.py`, `hooks/prefer_tools.py` and `hooks/lib/hook_flags.py`, and documents. No verdict changes: every call that is allowed or denied today stays so. No new module. `hooks/dispatch.py` is not changed.

## Module placement

Edits: `hooks/{validate_commit_msg,protect_config,block_suppression_markers,block_invisible_unicode,block_poll_loops,gateguard_fact_force,prefer_tools,nag_sweep_fix}.py`, `hooks/lib/hook_flags.py`, `README.md`, `rules/coding-style.md`, `rules/tools.md`, `skills/gateguard/SKILL.md`, `CHANGELOG.md`, and the tests named below. New file: `hooks/tests/test_readme.py`.

## Interfaces & contracts

### Denial messages

Line 1 is the recovery step. The present `BLOCKED:` line and its details follow from line 2. The message names the rule file (and section when it has one). Constants keep their names; only their text changes.

| Check / constant | Line 1 (exact) | Policy text in the message |
|---|---|---|
| `validate_commit_msg.NOT_CONVENTIONAL_TEMPLATE` | ``Rewrite the subject as `<type>(<scope>): <lowercase description>` and commit again.`` | last line `Policy: aegis/rules/development-workflow.md (Commit Messages section).` |
| `validate_commit_msg.TRAILING_PERIOD_TEMPLATE` | `Remove the period at the end of the subject and commit again.` | same last line |
| `validate_commit_msg.BOILERPLATE_MSG` | `Remove the trailer or the generated-by text and commit again.` | same last line; keep `Policy: do not include generated-by or co-authored-by trailers.` inside line 2 |
| `validate_commit_msg.HEREDOC_MSG` | ``Commit again with a single-line `git commit -m "<message>"`.`` | the line 2 text already ends with the policy line; keep it |
| `protect_config` block call | `Fix the source code and leave <name> as it is.` where `<name>` is `basename` | last line `Policy: aegis/rules/coding-style.md (Linter Configs section).` |
| `block_suppression_markers` report | `Fix the cause of the warning and remove the marker, then retry.` | existing last line `See aegis/rules/coding-style.md (Warnings section).` stays |
| `block_invisible_unicode._format_report` | `Remove the invisible characters and retry.` (moved from the end to line 1, not repeated) | last line `Policy: aegis/rules/coding-style.md (Invisible Unicode section).` |
| `block_poll_loops.MSG` | `Wait for the completion notification of the background task, then Read its output file.` | last line `Policy: aegis/rules/tools.md.` |

`block_poll_loops.MSG` and the module docstring lose every mention of `TaskOutput`. The paragraph "TaskOutput blocks until ..." becomes: `A background task sends a notification when it completes; no loop is needed.` After the change `rg TaskOutput hooks README.md rules skills` finds nothing, so the tests must not hold that literal either (old expected strings and `assertIn` calls in `test_deny_first_line.py` and `test_block_poll_loops.py` change).

`block_force_push`, `block_working_document_redirects`, `prefer_tools` (except the case below) and gateguard keep their line 1.

### gateguard messages (`hooks/gateguard_fact_force.py`)

Every message of `edit_gate_msg`, `multiedit_gate_msg`, `write_gate_msg` and `destructive_bash_msg` ends with two lines, in this order: the `Unattended:` line, then ``How to answer: the `aegis:gateguard` skill.``

- Edit and MultiEdit keep: `Unattended: gather the facts from the file itself, present them, retry once; if still denied, skip and record the denial`
- `write_gate_msg` (both branches) and `destructive_bash_msg` use: `Unattended: gather the facts, present them, retry once; if still denied, skip and record the denial`

`TestLineOneAndClosingLine` expects the skill line last and the `Unattended:` line directly before it, with the short text for Bash and new files.

### prefer_tools: `cat` that writes

- New module constant `CAT_WRITE_ADVICE = "Use the Write tool to create the file."`
- It replaces line 1 (`target`) when `first == "cat"` and any `r` in `command.redirects` satisfies: `r.operator in ("<<", "<<-")`, or `r.operator in (">", ">>", ">|", "&>", "&>>")` and `not r.target.startswith("/dev/")`.
- `>&` also counts when its target is not a descriptor: `not re.fullmatch(r"\d+-?|-", r.target)` and `not r.target.startswith("/dev/")`. So `cat a >& out` gets the Write advice; `cat a 2>&1` and `cat a >& /dev/null` do not (both in `TestCatThatWrites`).
- `<<<` (here-string) and a redirect to `/dev/null` do not count. The scanner drops the descriptor digit, so `cat a 2>err.log` also gets the Write advice (accepted: advice only).
- When one of the matching redirects appends (`>>` or `&>>`), line 1 stays `CAT_WRITE_ADVICE` and a new line 2 is `To append, use Edit and keep the present content.` (constant `CAT_APPEND_ADVICE`), so an agent is less likely to overwrite a file. This line is a deliberate addition to the PRD (which changes line 1 only). `TestCatThatWrites` adds `cat a >> b` and `cat <<X >> f`.
- The ``Blocked bash `cat`. ...`` line is unchanged.

### nag_sweep_fix

- `_HOOK_ID = "nag_sweep_fix"`; import `is_disabled`, `is_dry_run` from `lib.hook_flags`.
- First statement of `main()`: `if is_disabled(_HOOK_ID): sys.exit(0)` (prints the usual `[HookDisabled]` warning).
- Reminder text: `Commit {sha} looks like a fix. Search the codebase for the same bug pattern. If the /sweep-fix skill is installed, you can run /sweep-fix {sha}.`
- When `sha` is not None and `is_dry_run()`: print `[DryRun] nag_sweep_fix would remind: {text}` to stderr, print nothing on stdout. Exit 0 in all cases. The module docstring is updated to match.

### hook_flags preview

- `PREVIEW_LIMIT = 200`
- New function `shorten(text: str) -> str` in `hooks/lib/hook_flags.py`: `text` if `len(text) <= PREVIEW_LIMIT`, else `f"{text[:PREVIEW_LIMIT]}... ({len(text)} characters)"` (the number is the full length).
- In `emit`, dry-run branch only: `target=shorten(str(ctx.get("target", "")))`, and the preview prints only the first line of `reason` (`reason.split("\n", 1)[0]`). Line 1 of every reason is a recovery step with no command text, while later lines can echo it (the `Got: "<subject>"` line of `validate_commit_msg`). So the only command text in a preview is the first 200 characters of the target. Normal (not dry-run) messages are unchanged, and `validate_commit_msg` needs no change for this. `shorten` has no other caller.
- The documents state the new preview: README Debug flags (the format line) and the `emit` docstring say "the first line of the reason and at most 200 characters of the target, then `... (<n> characters)`"; the CHANGELOG preview line says the same.
- The 200-character limit covers the target text. A file basename in the `protect_config` line 1 is part of a path, not command text, and stays.
- Accepted loss: a `block_suppression_markers` preview no longer lists the marker labels. The preview shows that the hook would block, and a real run lists them.
- Test in `test_validate_commit_msg.py`: a dry run of a commit whose subject holds a unique marker just after command character 200 has no marker anywhere on stderr. A test that pins a later reason line in a dry-run preview changes to pin line 1.

### rules

Task order: the `## Invisible Unicode section` heading and its content land in the same task as the `block_invisible_unicode` message (PRD Phase 1), not in the documents task (Phase 2), because `TestEachDenialNamesItsPolicy` in Phase 1 reads that heading.

- `rules/coding-style.md`: header sentence names three hooks. New heading exactly `## Invisible Unicode section` with: the rule (no invisible or format code points in written content), the reason (a reviewer cannot see them; they can hide instructions or reorder code), the exceptions (U+200D, variation selectors, a leading byte order mark in a `Write`), and the place of the list (`BLOCKED_RANGES` in `hooks/block_invisible_unicode.py`).
- `rules/tools.md`: delete the sentence "(`TaskOutput` still exists but is deprecated in current builds.)".

### README.md

1. Table rows: `prefer_tools.py` adds "(allows `cmd | head` and `cmd | tail` with no file argument)". `block_suppression_markers.py` names Rust, Python, JavaScript, TypeScript, CSS, Java, Kotlin, Go, C, C++ and no number. `protect_config.py` has no number. `block_poll_loops.py` ends with "wait for the completion notification". Each row keeps every tool `ROUTES` gives the check (Monitor on redirects, poll loops, force push, gateguard).
2. A gateguard exemptions paragraph: temporary directories (`/tmp/`, `/private/tmp/`, `/var/folders/`, `/private/var/folders/`, a safe `$TMPDIR`), `docs/dev/tmp/`, `scratchpad/`, documents.
3. Debug flags: the five checks and `nag_sweep_fix` honor both flags; a disabled hook only warns that it is disabled; a dry run shows what a hook would do; this output shows up only in the hook events of the host (for example `claude --include-hook-events`), not in the session.
4. Reminder paragraph: a quiet commit (`git commit -q`) gets no reminder, because git prints no summary.
5. Operator skill: denials name the skill; the investigation uses `rg` and Read (no Grep or Glob).
6. Unicode paragraph: the enumerated code points become a sentence with the main groups and a link to `BLOCKED_RANGES` in `hooks/block_invisible_unicode.py`. The exceptions and the U+200C note stay. "This hook does not honor the debug flags" stays.

### skills/gateguard/SKILL.md

Triggers already match the code. Changes: registration names `Edit|Write|MultiEdit|Bash|Monitor`; the working-doc bullet adds `.markdown` and says that the `.claude/...` folders match at any place; the "read-only git introspection" bullet goes (no such list exists in the code; non-destructive Bash is not gated); the already-Read skip applies to Edit and MultiEdit; "How to Respond" keeps `rg` and Read.

### CHANGELOG.md

Under `[Unreleased]`, `### Changed`: one line for the messages (recovery step first, policy named, no retired tool, Write advice for a writing `cat`), one for the reminder (new text, honors both flags), one for the preview (200 characters). In `[0.5.0]`: "starts 1 instead of 4" becomes "starts 1 instead of 3".

### Tests

- `test_deny_first_line.py`: rows for each line of the table (four commit cases, `protect_config` on `/proj/biome.json`, a suppression marker Edit, an invisible character Write, both poll-loop rows, a `cat > a` row) plus the existing rows. New class `TestEachDenialNamesItsPolicy`: for each row, extract `aegis/rules/<file>.md` with optional ` (<X> section)`; assert `rules/<file>.md` exists and, with a section, holds the heading `## <X> section`. For gateguard rows assert the skill line and that `skills/gateguard/SKILL.md` exists.
- `test_prefer_tools.py`: `TestCatThatWrites` (`cat > a <<'X'`, `cat <<X`, `cat a > b` give Write; `cat a` gives Read).
- `test_nag_sweep_fix.py`: `TestReminderHonorsTheFlags` (none, disabled, dry run).
- `test_hook_flags.py`: `TestPreviewIsShort` (200 and 201 characters).
- `test_readme.py`: `TestReadmeListsEachCheck`. A helper `missing_from_table(readme_text) -> list[str]` reads the "What's inside" table; for each check in `dispatch.ROUTES` it needs a row whose first cell is `` `<check>.py` `` and whose second cell names each tool of the matchers that list the check. The test asserts an empty list for the README, and a non-empty list for a copy with one row removed and for a copy with one tool name removed.

Two more files pin replaced text and change with their checks:

- `hooks/tests/test_gateguard_fact_force_destructive.py`: `TestDestructiveBash._assert_each` asserts `lines[-1] == base.TestLineOneAndClosingLine._CLOSING`. It must assert the skill line at `[-1]` and the short `Unattended:` line at `[-2]`. `TestLineOneAndClosingLine` holds three constants: `_CLOSING` (long, Edit and MultiEdit), `_CLOSING_SHORT` (Bash and new file) and `_SKILL_LINE`.
- `hooks/tests/test_block_invisible_unicode.py`: the report layout moves (`TestFormatReport`, including the `split("\n")[2]` index, `TestMainWrite.test_stderr_carries_the_full_report`, `TestReportCapFormatter`, `TestReportCapHook`). New layout: line 1 step, line 2 `BLOCKED:`, empty line, violation lines, empty line, policy line.

## Data flow

Unchanged. Each check builds its message and returns it through `emit`, `block` or the gateguard JSON envelope; the dispatcher joins them. `nag_sweep_fix` is a separate PostToolUse process.

## Reuse inventory

- `lib.hook_flags.is_disabled` / `is_dry_run`: used as is by `nag_sweep_fix`.
- `command.redirects` (`shell_records.Redirect`): already read by `prefer_tools`; no new parsing.
- `dispatch.ROUTES`: imported by `test_readme.py` (tests add `hooks/` to `sys.path`).
- `test_deny_first_line.FIXTURES`: extended, not duplicated.
- A README-against-routes check: nothing found, greps tried: `rg -l README hooks/tests`, `rg -n ROUTES hooks`.

## Alternatives considered

1. Smallest diff (chosen): edit the strings in place. No shared message builder.
2. A shared `format_denial(step, details, policy)` helper in `lib/`: makes the order structural, but touches every check and gateguard's envelope for eight strings. The test pins the order already.
3. Generate the README table from `ROUTES`: removes drift fully but adds a generator and a release step. One test gives the same protection.

## Risks & edge cases

- A test that pins an old text which the PRD does not name: change it only when the old line is one of the replaced lines.
- A dry-run preview can hide the part the reader wants; the transcript holds the whole command.
- Likely next changes: a new check (the README test forces its row), a new matcher (same), a split of `gateguard_fact_force.py` (the message builders move together).
- The commit check gives the heredoc advice before it judges the subject; unchanged.

## Test strategy outline

Per module tests above, then `dev/bin/release-checks` and `rg TaskOutput hooks README.md rules skills` (must find nothing; `__pycache__` is ignored).

## Review log

- non-blocker N1: in the README table write `cmd \| head` and `cmd \| tail`; a raw `|` breaks the row.
- non-blocker N2: hook flag output does reach the agent when another check blocks the same call; the README must say "when no check blocks the call".
- non-blocker N3: the full example is `claude -p --output-format stream-json --include-hook-events`.
- non-blocker N4: `>&` with a file target (`cat a >& out`) is a write; count it unless the target is digits or `-`. Test `cat a >& b` (Write) and `cat a 2>&1` (Read).
- non-blocker N5: `missing_from_table` must split the matcher cell on commas and compare a set; `Edit` is a substring of `MultiEdit`.
- non-blocker N6: SKILL.md also says wrong things on pruning (files are pruned after 1 hour, marks expire after 30 minutes idle), MultiEdit ("all unchecked files"; the code reads one `file_path`), "new file" Write gate (an overwrite is gated too) and the already-Read skip (last 200,000 bytes of the transcript).
- non-blocker N7: add a `cat > file` / `cat <<X` to Write row in `rules/tools.md` and name Write in the README `prefer_tools` row.
- non-blocker N8: the `protect_config.py` docstring cites the Warnings section, must be Linter Configs; tests build the suppression marker and the invisible character at run time.
- question Q1: CSS is covered only through Biome and ESLint block comments; write "CSS (Biome and ESLint comments)".
- dispatch 1 (claude): cardinal-sin 0, blocker 1, non-blocker 8, question 1
- non-blocker N9: the README and `rules/tools.md` pipe exception must say: direct pipe input, count flags only, no file operand, no input redirect, no `xargs`, no follow mode.
- non-blocker N10: `rules/tools.md` poll-loop rule must also name a conditional `while` header as a completion exit (`while [ ! -s job.output ]; do sleep 3; done`).
- non-blocker N11: SKILL.md settings exemption is `.claude/settings.json` and `.claude/settings.<suffix>.json`, any letter case.
- non-blocker N12: SKILL.md and README: a retry clears the gateguard objection only; the other checks still apply.
- non-blocker N13: tests that run hooks as subprocesses (`test_nag_sweep_fix.run_hook`, `test_deny_first_line._env`) drop `BUVIS_DISABLED_HOOKS` and `BUVIS_HOOK_DRY_RUN` from the inherited environment.
- non-blocker N14: each `test_deny_first_line` row holds its expected policy path and section; assert the last line holds it (gateguard: the skill line).
- non-blocker N15: fixtures store their expected first line as a literal, not read from `prefer_tools.DENY`.
- dispatch 2 (codex): cardinal-sin 0, blocker 1, non-blocker 8, question 0
- dispatch 3 (codex): cardinal-sin 0, blocker 1, non-blocker 1, question 0
- run 1 ended failed (blocker of dispatch 3 open at the ceiling); the design was then changed (preview prints line 1 of the reason), which also closes the dispatch 3 non-blocker. Run 2 reviews the changed design.
- non-blocker N16 (preview contract in documents), N17 (append line), N18 (`>& /dev/null`), question Q2 (lost marker labels), Q3 (basename in a preview): applied to the body above.
- non-blocker N19: the README and rules pipe exception names count and output-format flags (`-q`, `-v`, `-z`), not count flags only.
- dispatch 1 (claude): cardinal-sin 0, blocker 0, non-blocker 2, question 1
- dispatch 2 (codex): cardinal-sin 0, blocker 1, non-blocker 2, question 1
- dispatch 3 (codex): cardinal-sin 0, blocker 0, non-blocker 0, question 0 weak
