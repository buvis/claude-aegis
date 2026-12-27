# Agoge strategy profile: aegis (claude-aegis)

## 1. Surfaces

aegis is a Claude Code plugin: 9 PreToolUse checks behind one dispatcher (`hooks/dispatch.py`), 1 PostToolUse hook (`hooks/nag_sweep_fix.py`), 1 skill (`gateguard`), rule files under `rules/`. It has no server, UI, database or package manifest. The hooks import only the standard library.

Below, `$S` is the lane's own scratch root, **written out as a literal path** in every command. Run from a copy, never in the target:

```bash
mkdir $S/head $S/v050 $S/old
git -C /Users/bob/git/src/github.com/buvis/claude-aegis archive HEAD | tar -x -C $S/head
git -C /Users/bob/git/src/github.com/buvis/claude-aegis archive v0.5.0 | tar -x -C $S/v050
git -C /Users/bob/git/src/github.com/buvis/claude-aegis archive 6e447e5 | tar -x -C $S/old
cd $S/head
```

`v050` is the released control. `old` is the HEAD of the last recon, before the triage fixes and PRD 00030.

### Test suites (run 2026-12-27 at HEAD, macOS arm64, load average 9 to 20 on 18 cores)

| Command (from `$S/head`) | Result |
|---|---|
| CI form: `uv run --no-project --managed-python --python 3.13 --with pytest --with pytest-cov python -m pytest hooks/tests/ -q --cov=hooks --cov-report=term --cov-fail-under=80` | **fails: exit 2, 4 collection errors, no test runs** |
| same, `--python 3.10` | **the same 4 collection errors** |
| `PYTHONPATH=hooks/tests uv run --no-project --managed-python --python 3.13 --with pytest python -B -m pytest hooks/tests/ -q -p no:cacheprovider` | 1472 passed, 7211 subtests passed (62 s) |
| same, `--python 3.10` | 1472 passed, 7211 subtests passed (134 s) |
| CI form plus `PYTHONPATH=hooks/tests`, 3.13 | **exit 1**: 1 timed subtest fails, the rest passes, coverage 97.09% |
| same, `--python 3.10` | **exit 1**: 2 timed subtests fail, the rest passes, coverage 97.09% |
| `bash dev/bin/release-checks` (unittest, Python 3.15.3) | 1472 ran, OK (61 s) |
| `/usr/bin/python3 -B -m unittest discover -s hooks/tests -p "test_dispatch.py"` (3.9.6) | 56 ran, OK |
| `/usr/bin/python3 -B -c "..."`, the import line of the CI job `python-3-9` | OK |

**The CI test command is still broken at HEAD, in two layers.** This profile is the only record that names it (searched in `docs/`). Plan step 17 (push master) is the current step, and it needs green cells.

1. **Collection.** `hooks/tests/__init__.py` exists, so pytest puts `hooks/` on `sys.path`, not `hooks/tests/`. Four modules import a sibling test module without adding their own folder: `test_block_force_push_regressions.py`, `test_block_invisible_unicode_more.py`, `test_block_suppression_markers_codes.py`, `test_block_suppression_markers_codes_find.py`. Error: `ModuleNotFoundError: No module named 'test_block_force_push'` (and two similar names). The fifth module of the last recon (`..._rework.py`) is deleted. The first such import is `519633f` (2026-12-25). Control: at `origin/master` the same command collects 755 tests without an error.
2. **Time limits under coverage.** With collection repaired, tests with a wall-time limit fail when coverage is on. The three timed modules (`test_shell_read.py`, `test_shell_scan_linear.py`, `test_scan_time.py`) ran 3 times in each cell:

| Python | No coverage | With `--cov=hooks` |
|---|---|---|
| 3.13 | 3 of 3 pass | 3 of 3 fail: `test_many_eval_words_are_read_in_time` row `words`, 1.16 to 1.38 s, limit 1.0 |
| 3.10 | 3 of 3 pass | 3 of 3 fail: the same row 2.39 to 2.48 s; `test_reads_300_kb_of_each_shape_within_the_limit` row `$(a) ` 1.10 to 1.12 s, limit 1.0; one time also `test_scan_time` row `tee ` 2.07 s, limit 2.0 |

- Without coverage the row `words` takes up to 0.85 s on 3.10 and 0.51 s on 3.13, so the margin on 3.10 is small.
- A copy without `hooks/tests/__init__.py` collects all 1472 tests with the exact CI arguments on 3.13. Layer 2 then still gives exit 1.
- The last green `test` run on GitHub (`04b50b1`) is older than these four modules and the three timed ones, so GitHub never ran any of them.
- `release-checks` runs unittest inside the folder and without coverage. So it stays green, and the loop does not see either layer.
- That the four GitHub cells fail is inferred from the local runs. Linux and Intel macOS were not run.

Other notes: `uv` cannot install 3.9 (seen 2026-12-25), so use `/usr/bin/python3`. Plain `python3` is mise 3.15.3; use `uv` for pytest. At a load of about 60 the timed tests fail without a defect (triage 202612262039): read `uptime` before a timing claim.

### CLI entry points

Each script reads one JSON object on stdin. There is no `--help`. `hooks/hooks.json` registers `dispatch.py` for PreToolUse (Edit|Write|MultiEdit, Bash, Monitor; `onFailure: block`) and `nag_sweep_fix.py` for PostToolUse (Bash). Timeout is 5 s; the dispatcher blocks at 4 s. `dispatch.ROUTES`: Bash 6 checks, Edit 4, Monitor 4 (redirects, poll loops, force push, gateguard).

Probed through `dispatch.py` with `subprocess.run`, one new session id for each call. J means a gateguard deny JSON on stdout. "Old" is `6e447e5`.

| Payload | HEAD | 0.5.0 | Old |
|---|---|---|---|
| Bash `git push --force origin master` | 2, both messages on stderr | 2 J | 2 |
| Bash `true;git push -f` | 2 | 0 | 2 |
| Bash `git push` newline `rm -f x` | 0 | 2 | 0 |
| Bash `cat /etc/hosts`; `cat f` with `_AUTOPILOT_LOOP=1` | 2 | 2 | 2; not run |
| Bash `sudo -u root cat f` | 2 | 0 | 2 |
| Bash `ls`, `ls \| head -5` | 0 | 0 | 0 |
| Bash `ls \| head -5` newline `pwd` | 0 | 2 | 0 |
| Bash `echo "$(cat f)"`; `gh pr create --body "$(cat notes.md)"` | 0 | 0 | **2** |
| Bash `echo $(cat f)` | 2 | 2 | 2 |
| Bash `a=(1); echo "$(cat f)"` | 2 | 0 | 2 |
| Bash `rm -rf build` | 0 J | 0 J | 0 J |
| Bash `git clean -fd` | 0 J | 0 | 0 J |
| Bash `git commit -m wip`; `git commit -s -m "fix: a"` | 2 | 0 | 2 |
| Bash `git commit -m "feat: add x"` | 0 | 0 | 0 |
| Bash `git tag -m "Release 1"; git commit -m "fix: a"` | 0 | 2 | 0 |
| Bash `a=(1); git commit -m "fix: a" --trailer "Co-Authored-By: x"` | 2 | 0 | 2 |
| Bash `a=(1); git commit -m "fix(core): a" -s` | 0 | 0 | **2** |
| Bash `cat > f.txt <<'EOF'`; `cat a >> f.txt` | 2, Write advice | 2 | 2 |
| Monitor `while true; do sleep 5; done`; Monitor `cat f` | 0 | 0 | 0 |
| Monitor `while ps -p 12; do sleep 5; done`; Monitor `git push -f` | 2 | 0 | 2 |
| Monitor `rm -rf build` | 0 J | 0 | 0 J |
| Write `ruff.toml` with an ignore | 2 | 2 | 2 |
| Write `RUFF.TOML` with an ignore; Write with U+00AD | 2 | 0 | 2 |
| Write `.py` with a new `noqa: F401` | 2 | 2 | 2 |
| Write `.py` with `# mypy: ignore-errors=False` | 0 | 2 | 0 |
| `GATEGUARD_BASH_EXTRA_DESTRUCTIVE=(` + `ls` | 2, names the failed check | 0 | not run |
| `BUVIS_DISABLED_HOOKS=prefer_tools` + `cat`; `BUVIS_HOOK_DRY_RUN=1` + `cat` | 0 with a warning; 0 with `[DryRun]` | 0 | not run |
| not JSON, empty, `[]` on stdin | 0, silent | 0 | 0 |

- **New messages (PRD 00030), seen at HEAD.** The first stderr line of each denial is the recovery step, and a policy file is named. A gateguard message names the `aegis:gateguard` skill in its last line, not a rule file. A dry-run preview shows the first reason line and cuts a 404-character target with `... (404 characters)`.
- `nag_sweep_fix.py` gives the new reminder when `tool_response` is an object with `stdout`. It is silent for a plain string or no response. `BUVIS_DISABLED_HOOKS=nag_sweep_fix` gives a warning only; dry run gives the reminder on stderr only.
- **`$S` hides the gateguard edit gate.** `$S` is below `/var/folders/`, which gateguard exempts. A Write payload below `$S` passes at once; the path `/nonexistent-agoge/pkg/a.py` is denied one time, then allowed. Use such a path in the payload for edit-gate probes. The hook does not create the file.
- Best and worst of 7 calls on Python 3.15, HEAD beside 0.5.0: `ls` 52/64 ms beside 56/68; `echo` + 100 KB 59/79 beside 392/419; `echo` + 300 KB of words 261/291 beside 274/308; Monitor `ls` 40/49 beside 30/38; Write of 300 KB Python 62/70 beside 168/183.
- The harness must drop `_AUTOPILOT*`, `BUVIS_*`, `GATEGUARD*` and `CLAUDE*` from the environment, then set what it wants. Always set `GATEGUARD_STATE_DIR=$S/gg`.
- Not probed by hand: redirects into the guarded folders (a session guard refuses the payload, see below). Their tests pass: `test_block_working_document_redirects.py`.

### Real host (Claude Code 2.1.358): not probed

- `claude plugin validate $S/head` passes with 1 directory warning (no icon).
- No model turn was tried. The user's environment notes say that a nested `claude -p` falls back to the shared Keychain login and fails when that login is revoked. Treat host behaviour as `mocked`.
- The lane's own session runs the installed 0.5.0, not HEAD. A denial that a lane gets there says nothing about HEAD.
- Not seen on a host: that the agent sees both messages when a check blocks while gateguard asks for facts (`ceac3f6`). Plan step 18 checks it after the release.

### Changes since the last recon (6e447e5 to HEAD), all local and unreleased

| Commit | Change |
|---|---|
| `2787f63` | prefer-tools allows a reader in a double-quoted substitution. New `in_quotes` field through `shell_scan.py` and `shell_records.py` |
| `4091e1b`, `826851b` | Commit check: one text search for a boilerplate `--trailer` in an unreadable command; the text walker is deleted; only the short forms `--tr` to `--trailer` count |
| `d59a122` | Marker check: an unread list is its text up to the first closing bracket, an over-long list equals itself, the first mypy option decides |
| `790a7f3` | Poll-loop check: one clause for `function` deleted |
| PRD 00030 (`187bf5f` to `b3ff1f4`) | Denial texts, short dry-run preview, `cat` that writes gets Write advice, `nag_sweep_fix` text and flags, README, rules, gateguard skill, `test_readme.py`, changelog |

PRDs 00025 to 00030 are in `prds/done/`. `prds/backlog/`, `prds/wip/` and `prds/hold/` are empty.

### Known items (do not report as new; report only a worse effect)

Paths are below `docs/dev/project-management/`. Full text: `reviews/202612262039-triage.md`, `reviews/202612261116-triage.md`, `reviews/00028-*-review-3.md`, `reviews/00029-*-review-3.md`, `reviews/00030-*-review-1.md`. "Unreadable" means a command with an array, a function, quotes inside `${...}` or an open quote. Rows marked * were seen again in this recon.

| Area | Accepted or dropped behaviour |
|---|---|
| Unreadable commands * | A sign-off passes when the message holds a separator or parenthesis. A reader in a double-quoted substitution is denied. Only the first readable subject is checked, `-m wip` is not. `git commit -m "docs: explain ls -s"` counts as a sign-off |
| prefer-tools * | `command -v grep` denied. `status="$(grep -q x f && echo yes)"` passes. `function show { cat f; }; show` and `time { cat x; }` pass. `cat a 2>err.log` and a bare `cat <<X` get the Write advice. An appending `cat` gets a second line about Edit |
| Here-documents | A here-document that a shell runs through a group, a subshell, `su`, `$BASH` or `source /dev/stdin` is not read by the redirect and commit guards; 0.5.0 denied it |
| Redirect guard | `docs/dev/tmp/$x/../../a` denied; a quoted target with spaces in an unreadable command passes |
| Poll loops, commit words | `until curl -sf http://localhost:80/stat; do sleep 1; done` and `ls git commit -s` denied; `git commit -m feat\(x\): y` denied |
| Force push | Aliases, `remote.x.mirror`, `send-pack`, `env -S`, `git submodule foreach`, `git rebase -x` and script files pass; `git push -ofoo` denied; a plain push with a later `f` flag or `+` word in an unreadable command denied |
| Markers | A widened `nosec` with a bandit test name passes. A code behind an early closing bracket, or behind character 2000, passes. `disable-error-code` behind `ignore-errors=False` passes. Some Rust, Kotlin and Java lists are not read, so a harmless list edit is denied. `noqa: e501` to `E501`, `allow` to `expect`, and a group code narrowed to one rule are denied |
| gateguard | `gateguard_fact_force.py` has 1023 lines (plan step 20). `crontab -l` beside printed destructive text asks. A held lock blames the command size. A relative state directory makes folders |
| Dispatcher | `PYTHONSAFEPATH` breaks the import. An invalid `GATEGUARD_BASH_EXTRA_DESTRUCTIVE` blocks each Bash call (chosen, breaking) |
| Documents (review 00030, R4, R5, R7, R17) | The skill does not name the reading of unreadable commands or `git switch --force`. The README says "non-empty" for the dry-run flag, but a blank value is off. `head -n file` in the rule examples. "Their output" in the README leaves out the normal reminder |
| Reminder | `nag_sweep_fix.py` hides each unexpected error; no reminder after `git commit -q` (documented) |
| QA report 2026-12-25 | Findings 1 to 5 and 7 fixed; 6 and 8 to 15 dropped with a reason. A regression of a fixed one is new |

### Release and repo state

- `dev/bin/release` needs `../claude-plugins` (present). **Do not run it**: it pulls that repo and releases. `dev/bin/release-checks` is safe on a copy.
- Latest tag and GitHub release: v0.5.0 (2026-12-22). Both manifests and the marketplace entry say 0.5.0. `CHANGELOG.md` has a long `[Unreleased]` section.
- Local `master` is 328 commits ahead of `origin/master` (`5dc08a5`, the same on the remote), 0 behind.
- Last `test` run on GitHub: 51560281936, green, 2026-12-24. The job `python-3-9` has never run there. No open issue or pull request.
- Plan (`plans/next-master.md`): step 17 push and check CI (current), 18 release, 19 this QA run, 20 split gateguard, 21 back to `macos-latest`.
- The working tree holds two changed `loop-metrics.jsonl` files and two untracked files of report 202612271015. They belong to the loop.

### Browser, database, externals

- Browser: `git ls-files` has no HTML, JS or `package.json`, and there is no server. The Playwright cache of the machine holds Chromium, Firefox and WebKit, but this repo has nothing to drive.
- Database: none. The only persisted state is gateguard's per-session JSON plus its lock file.
- Externals: Claude Code (binary present, model turns not probed), GitHub through `gh` (reachable, read only), the `claude-plugins` sibling (present), the package index through `uv` (reachable). No hook makes a network call.

### Session guards that affect probing

The lane's own session runs installed aegis 0.5.0, warden and an unattended write fence. Seen on 2026-12-27:

- Works: `python3 -B - <<'PYEOF'` with payloads as Python strings, including force push, `rm -rf`, commit and `cat > f` payloads; `sed -n`; `cmd | rg`; a redirect to `"$SCRATCH/name.log"` when `SCRATCH=<literal path>` stands in the same call.
- Denied by aegis 0.5.0: `cmd | tail -n 4` with a newline behind it (fixed at HEAD). Redirect to a file and use `rg` or `sed -n`, or put the trim on the last line.
- Denied by the write fence: a redirect target with a loop variable (`$SCRATCH/t-$v.log`). Pipe into `rg` instead of a file.
- Seen earlier, not repeated: `tee` of a script into the scratch root (warden); a here-document whose text holds a redirect into the guarded folders (aegis).

If a guard denies a probe, record it. Do not work around it.

## 2. Per-specialist strategy

| Specialist | Verdict | Tactics or reason |
|---|---|---|
| walter (journeys) | **armed** | Multi-call journeys through `$S/head/hooks/dispatch.py` with one `session_id`, a transcript file and `GATEGUARD_STATE_DIR=$S/gg`; report `mocked`. Changed first: (a) follow each new denial text word by word and retry: does the named step lead to an allowed call? Take `cat > f`, `cat >> f`, `cat <<X \| cmd`, each commit denial, poll loop, `ruff.toml`, marker, invisible character. (b) Command substitution in daily use: `gh pr create --body "$(cat f)"`, `TOKEN="$(cat f)" cmd`, nested quotes, backticks, `$(...)` inside `"${x:-...}"`, beside v0.5.0. (c) Debug flags across all hooks: `BUVIS_HOOK_DRY_RUN` and `BUVIS_DISABLED_HOOKS` with `nag_sweep_fix`, combined, blank and with spaces. (d) `fix:` commit in a scratch repo, then `nag_sweep_fix.py` with an object `tool_response`: amend, `fix!:`, merge, two commits in one call. Then wider: (e) ordinary agent work that must pass (several `-m`, `--amend --no-edit`, `-F`, `git -C dir commit`, Monitor scripts that tail a log or poll a URL). (f) gateguard: denied, facts, retry; use a payload path outside the temporary directories. |
| heidi (integration, db) | **armed** | No db. Changed first: (1) the `in_quotes` flag from `shell_scan.py` through `shell_records.py` to `prefer_tools.py`: nested substitutions, backticks, arithmetic, here-document bodies, `<(...)`; do the other guards still judge the same command (a push or `rm -rf` inside a double-quoted substitution)? (2) `_COARSE_TRAILER_RE` and `_takes_text` in `validate_commit_msg.py` against real `git commit --trailer` forms in a scratch repo. (3) `find_markers` and `added_markers`: Edit, MultiEdit and Write over an existing file with an unchanged unread or over-long list. (4) `hook_flags.emit` with odd targets: newline, non-text, lone surrogate, exactly 200 and 201 characters. Then wider: (5) one command, do all readers agree on where it starts and ends; compare with real `bash` using harmless stand-in names and a stub `PATH` in `$S`. (6) `dispatch.py` merge: two blocks on one call, a block beside a gateguard request, Monitor payloads with odd fields. (7) `protect_config.py` against symlinks, letter case, unreadable files. (8) gateguard state: many processes, killed lock holder, read-only directory. (9) The hooks.json command strings through `sh -c` from another cwd and a path with a space. |
| judy (UX, browser) | **unarmed** | No browser surface: `git ls-files` has no HTML, JS or `package.json`, and there is no server. Cached Playwright browsers have nothing to open here. Deny-message usability is covered by walter. |
| wendy (release truth) | **armed** | (1) Own the broken CI command: confirm both layers with the exact line of `.github/workflows/test.yml` on 3.10 and 3.13, then with `PYTHONPATH=hooks/tests`, and report it as one finding that blocks plan step 17. (2) The new text of PRD 00030 and the triage fixes: `git diff 6e447e5 HEAD -- CHANGELOG.md README.md rules/ skills/` against behaviour, minus the known document rows above. Check "each denial names its policy", the README table, the temporary directories, the marker languages and the skill's trigger list. (3) Each `CHANGELOG.md` `[Unreleased]` line against behaviour, HEAD beside v0.5.0: each "now denied", "no longer denied" and "accepted loss" form. (4) Breaking changes: does `[Unreleased]` say which user action is needed, and does it name losses against 0.5.0 that only the triage records name (here-documents through `su` or a group)? (5) Manifests, marketplace entry and tag agree. Never run `dev/bin/release`. |
| peggy (performance) | **armed** | Time `dispatch.py` for each matcher with a Python loop over `subprocess.run`, HEAD beside v0.5.0 and `old`, on one Python; note `uptime`. Changed first: `_COARSE_TRAILER_RE` on large unreadable text with many `--tr` words; `_read_brackets`, which now splits the window for each marker, on files with thousands of markers; the scanner with the new `in_quotes` field on deep quoted substitutions; Monitor `ls` (40 ms, 30 ms in 0.5.0). Then layer 2 of the CI fault: how near is each timed test to its limit without coverage, on 3.10 and 3.13, and which limits are too small under coverage. Then wider: 10 KB to 1 MB inputs with many `git` words, `eval`, `sh -c`, here-documents, `find -exec`. Find a harmless input that hits the 4 s block. The `git checkout` pair scan and 64 quoted `git` words in 1 MB are known. |
| trudy (runtime security) | **armed** | The hooks are guardrails over untrusted command and file text. Python harness on stdin piping JSON to `$S/head/hooks/dispatch.py`; payloads are data and are never executed. Changed first: (1) the double-quote exemption: does it hide a reader that does more than hand over text, and does it change the verdict of another guard inside `"$(...)"`? (2) The commit check in unreadable commands: which trailer spellings pass (other case, line breaks, `-c trailer.*`, quotes inside the name)? (3) Markers: hide a widened suppression behind an early closing bracket or an over-long list in ordinary-looking code. (4) Denial and preview text: control characters, escape sequences or secrets of the payload that reach stderr or `additionalContext`, now that previews are cut at 200 characters. Then wider: (5) regressions, forms that v0.5.0 denied and HEAD passes, beyond the known rows. (6) Which short text makes a command unreadable or cut off, and which guard then passes it. (7) Fail-open: `RecursionError`, slow regex, lone surrogates, wrong types, NUL, closed streams. (8) gateguard state: symlinked lock or state file, `session_id` path, forged marks. No real host: report `mocked`. |

## 3. Mocking strategy

- Claude Code host (model turns not probed): mock it by piping hook-event JSON to `dispatch.py` and `nag_sweep_fix.py`, with a hand-written JSONL transcript in `$S` where gateguard needs one. Anything about host dispatch, matcher selection, `timeout`, `onFailure` or how a verdict is shown is `mocked`, never `verified`.
- GitHub Actions (cannot run the local commits): mock it with the exact workflow command through `uv` on 3.10 and 3.13. Report the four cells as `mocked`; the local command result itself is `verified`.
- Never push to a real remote. For git journeys use a bare repo under `$S`.
- Nothing else needs a mock.

## 4. Authoring assignments

- Surface: `hooks/tests/`. Runner: `bash dev/bin/release-checks`, and pytest through `uv` on 3.10 and 3.13 **in the CI form, without `PYTHONPATH`**, once both CI layers are repaired. A change to `dispatch.py` also needs the 3.9 command.
- First candidate: the CI fault. The regression check is the CI command itself, with exit 0 on 3.10 and 3.13. A repair of collection only is not enough, see layer 2.
- Worth a durable test: any confirmed hook bypass, false denial, crash or fail-open, as a subprocess test in the matching `test_<hook>.py`; forms across several Bash guards in `test_bash_guard_forms.py`; scanner faults in `test_shell_scan*.py` or `test_shell_read.py`; slow inputs in `test_scan_time.py`; state faults in `test_gateguard_state*.py`; dispatcher faults in `test_dispatch.py`; denial texts in `test_deny_first_line.py`; preview and flags in `test_hook_flags.py`; README claims in `test_readme.py`.
- The master authors on a branch after the lanes report. Specialists put the test in the finding's `fix` field only.

## 5. Pins and vetoes

Authorization: not asserted

## 6. Freshness stamp

- Recon date: 2026-12-27
- HEAD: 7c24371f4296f9488fb3ac54c1f1b34328e4508a
