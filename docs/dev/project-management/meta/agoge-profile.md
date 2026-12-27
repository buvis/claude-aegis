# Agoge strategy profile: aegis (claude-aegis)

## 1. Surfaces

aegis is a Claude Code plugin: 9 PreToolUse checks behind one dispatcher (`hooks/dispatch.py`), 1 PostToolUse hook (`hooks/nag_sweep_fix.py`), 1 skill (`gateguard`), rule files under `rules/`. It has no server, UI, database or package manifest. The hooks import only the standard library.

Below, `$S` is the lane's own scratch root, **written out as a literal path** in every command. Run from a copy, never in the target:

```bash
mkdir $S/head $S/v050
git -C /Users/bob/git/src/github.com/buvis/claude-aegis archive HEAD | tar -x -C $S/head
git -C /Users/bob/git/src/github.com/buvis/claude-aegis archive v0.5.0 | tar -x -C $S/v050
cd $S/head
```

### Test suites (run 2026-12-27 at HEAD, macOS arm64)

| Command (from `$S/head`) | Result |
|---|---|
| CI form: `uv run --no-project --managed-python --python 3.13 --with pytest --with pytest-cov python -m pytest hooks/tests/ -q --cov=hooks --cov-report=term --cov-fail-under=80` | **fails: 5 collection errors, no test runs** |
| same without coverage | same 5 collection errors |
| `PYTHONPATH=hooks/tests uv run --no-project --managed-python --python 3.13 --with pytest python -B -m pytest hooks/tests/ -q -p no:cacheprovider` | 1438 passed, 7026 subtests passed (50 s) |
| same, `--python 3.10` | 1438 passed, 7026 subtests passed (103 s) |
| CI form plus `PYTHONPATH=hooks/tests`, 3.13 | 1 subtest failed in 2 of 2 runs, the rest passed, coverage 97.09% |
| `bash dev/bin/release-checks` (unittest, Python 3.15.3) | 1438 ran, OK (57 s) |
| `/usr/bin/python3 -B -m unittest discover -s hooks/tests -p "test_dispatch.py"` (3.9.6) | 56 ran, OK |
| `/usr/bin/python3 -B -c` import of `dispatch`, `nag_sweep_fix` and each routed check (the CI `python-3-9` step) | OK |

**New in this recon, recorded nowhere else: the CI test command is broken at HEAD.**

- Cause: `hooks/tests/__init__.py` exists, so pytest puts `hooks/` on `sys.path`, not `hooks/tests/`. Five modules import a sibling test module without adding their own folder: `test_block_force_push_regressions.py`, `test_block_invisible_unicode_more.py`, `test_block_suppression_markers_codes.py`, `_codes_find.py`, `_rework.py`. The error is `ModuleNotFoundError: No module named 'test_block_force_push'` (and two similar names). Later modules work only because `test_gateguard_commands.py` adds the folder first.
- The first such import came with `519633f` (2026-12-25). `release-checks` runs unittest inside the folder, so it stays green and the loop did not see it. Nothing is pushed, so GitHub did not see it either. The next push (plan step 15) should fail in all four `test` cells. That is inferred from the local run; no run on GitHub or Linux was made.
- Second risk, behind the first: with coverage on, `test_shell_read.py::TestReadCommands::test_many_eval_words_are_read_in_time` (row `words`) took 1.18 s against its limit of 1.0 s. Without coverage it passes.

Other notes: `uv` cannot install 3.9 (seen 2026-12-25), so use `/usr/bin/python3`. Plain `python3` is mise 3.15.3; use `uv` for pytest.

### CLI entry points

Each script reads one JSON object on stdin. There is no `--help`. `hooks/hooks.json` registers `dispatch.py` for PreToolUse (Edit|Write|MultiEdit, Bash, Monitor; `onFailure: block`) and `nag_sweep_fix.py` for PostToolUse (Bash). Timeout is 5 s; the dispatcher blocks at 4 s. The script paths are quoted. `dispatch.ROUTES`: Bash 6 checks, Edit 4, Monitor 4 (redirects, poll loops, force push, gateguard).

Probed through `dispatch.py` with `subprocess.run`, HEAD beside v0.5.0. J means a gateguard deny JSON on stdout.

| Payload | HEAD | 0.5.0 |
|---|---|---|
| Bash `git push --force origin master` | 2, no stdout, both messages on stderr | 2 J |
| Bash `true;git push -f` | 2 | 0 |
| Bash `git push` newline `rm -f x` | 0 | 2 |
| Bash `cat /etc/hosts`, with and without `_AUTOPILOT_LOOP=1` | 2 | 2 |
| Bash `sudo -u root cat f` | 2 | 0 |
| Bash `ls`, `ls \| head -5` | 0 | 0 |
| Bash `rm -rf build` | 0 J | 0 J |
| Bash `git clean -fd` | 0 J | 0 |
| Bash `git commit -m wip`; `git commit -s -m "fix: a"` | 2 | 0 |
| Bash `git commit -m "feat: add x"` | 0 | 0 |
| Bash `git tag -m "Release 1"; git commit -m "fix: a"` | 0 | 2 |
| Monitor `while true; do sleep 5; done`; Monitor `cat f` | 0 | 0 |
| Monitor `while ps -p 12; do sleep 5; done`; Monitor `git push -f` | 2 | 0 |
| Monitor `rm -rf build` | 0 J | 0 |
| Write `ruff.toml` with an ignore | 2 | 2 |
| Write `RUFF.TOML` with an ignore; Write with U+00AD | 2 | 0 |
| Write `.py` with a new `noqa: F401` | 2 | 2 |
| `GATEGUARD_BASH_EXTRA_DESTRUCTIVE=(` + `ls` | 2, names the failed check | 0 |
| `BUVIS_DISABLED_HOOKS=prefer_tools` + `cat`; `BUVIS_HOOK_DRY_RUN=1` + `cat` | 0 with a warning; 0 with `[DryRun]` | 0 |
| not JSON, empty, `[]` on stdin | 0, silent | not run |

- `nag_sweep_fix.py` gives the reminder when `tool_response` is an object with `stdout`; it is silent for a plain string or no response.
- One call took 43 to 53 ms, `echo` + 100 KB 51 ms, `echo` + 300 KB of words 235 ms (single runs, Python 3.15).
- A plugin path with a space works: `TestPluginPathWithASpace` in `test_hooks_json.py` passes.
- The harness must drop `_AUTOPILOT*`, `BUVIS_*`, `GATEGUARD*` and `CLAUDE*` from the environment, then set what it wants. Always set `GATEGUARD_STATE_DIR=$S/gg`.
- Not probed by hand: redirects into the guarded folders (a session guard refused the payload, see below). Their tests pass: `test_block_working_document_redirects.py`.

### Real host (Claude Code 2.1.358): not probed

- `claude plugin validate $S/head` passes with 1 directory warning (no icon). The 4 old warnings about unquoted paths are gone.
- No model turn was tried. The user's environment notes say that a nested `claude -p` falls back to the shared Keychain login and fails when that login is revoked. Treat host behaviour as `mocked`.
- Not seen on a host: that the agent sees both messages when a check blocks while gateguard asks for facts (`ceac3f6`). Plan step 16 checks it after the release.

### Changes since the last recon (35bcf2d to HEAD), all local and unreleased

- PRD 00025: force-push guard repaired after the QA report of 2026-12-25.
- PRD 00026: gateguard judges Bash commands by words. PRD 00027: scan time bounded; commit and redirect guards act on real commands only.
- PRD 00028 (held, code on master): `prefer_tools`, `validate_commit_msg`, `block_poll_loops` and the redirect guard read words through `shell_parse.py`; Monitor gets the data guards.
- PRD 00029 (held, code on master): more config names and spellings, more invisible code points, more suppression markers and a comparison of their codes.
- All Bash guards now share `shell_scan.py` and `shell_parse.py`, so one reader fault reaches each of them.

### Known open items (do not report as new; report only a worse effect)

Paths are below `docs/dev/project-management/`. Full text: `autopilot/deferred/202612262039-deferred.json`, `prds/hold/`, `reviews/00028-*-review-2.md`, `reviews/00029-*-review-2.md`. Plan step 14 (triage) is open. Rows marked * were seen again in this recon.

| Where | Item |
|---|---|
| hold/00031 | A here-document that a shell runs through a group, a subshell, `su` or `$BASH` is not read, so a guarded redirect or a bad commit message in it passes |
| hold/00032, 00036 | Stall records of 00028 and 00029, no separate defect |
| hold/00033 * | In an unreadable command, a sign-off or trailer inside `bash -c` or `eval` passes |
| hold/00034 * | `a=(1); git commit -m "fix(core): a" 2>&1 -s` passes |
| hold/00035 * | A `nosec` widened by a bandit test name passes (accepted in the design) |
| hold/00037 | A comma in a quoted mypy option value counts as a separator, so a widened marker passes |
| 00028 review 2, R5 * | `echo git commit -s` beside an unreadable commit is denied |
| 00028 review 2, R14 | An apostrophe in a here-document hides a later unreadable commit |
| 00028 review 2, R2, R4, R8, R10, R11, R12 | Test gaps; no timing test with distinct coarse commits; `function f { cat x; }` and `time { cat x; }` pass; unresolved `$` paths denied; docs on unquoted `-m=` values |
| 00029 review 2, R4, R5, R10, R14 and the deferred file | Duplicate or idle tests; a list that the parser cannot read makes a later edit look like a new marker; one changelog clause too many; `ignore-errors=False` now allowed; mypy marker behind another first option |
| Batch report 202612262039, PRD 00027 | Nested `echo` still denied; quadratic scan of many `git checkout` pairs |
| backlog/00030, not built | Messages and documents: `TaskOutput` and `/sweep-fix` advice, denials that start with `BLOCKED:`, long dry-run preview, `nag_sweep_fix` ignores both flags, README table, README list of code points, Grep and Glob in the README, "1 instead of 4" in the 0.5.0 changelog |
| `reviews/202612261116-triage.md` | Findings 1 to 15 of `audit-results/agoge-2026-12-25.md`: 1 to 5 and 7 fixed; 6 and 8 to 15 dropped with a reason. A regression of a fixed one is new |
| Plan steps 16 and 18 | Invalid `GATEGUARD_BASH_EXTRA_DESTRUCTIVE` blocks each Bash call (chosen); `gateguard_fact_force.py` is over 800 lines (1011 now) |

### Release and repo state

- `dev/bin/release` needs `../claude-plugins` (present). **Do not run it**: it pulls that repo and releases. `dev/bin/release-checks` is safe on a copy.
- Latest tag and GitHub release: v0.5.0 (2026-12-22). Both manifests and the marketplace entry say 0.5.0. `CHANGELOG.md` has a long `[Unreleased]` section.
- Local `master` is 291 commits ahead of `origin/master` (`5dc08a5`), 0 behind.
- Last `test` run on GitHub: 51560281936, green, 2026-12-24. The last 8 runs are CodeQL. The `python-3-9` job has never run there. No open issue or pull request.

### Browser, database, externals

- Browser: `git ls-files` has no HTML, JS or `package.json`, and there is no server. Nothing to drive.
- Database: none. The only persisted state is gateguard's per-session JSON plus its lock file.
- Externals: Claude Code (binary present, model turns not probed), GitHub through `gh` (reachable, read only), the `claude-plugins` sibling (present), the package index through `uv` (reachable). No hook makes a network call.
- `hyperfine` is not installed.

### Session guards that affect probing

The lane's own session runs installed aegis 0.5.0 and warden. Seen on 2026-12-27:

- Works: `python3 -B - <<'PYEOF'` with payloads as Python strings, including force push, `rm -rf` and commit payloads; `sed -n`; `cmd | tail`; `mkdir` and `tar -C` into the scratch root.
- Denied by warden: `tee` of a script into the scratch root ("writes to system directory").
- Denied by aegis: a here-document whose text holds a redirect into the guarded folders.
- Seen on 2026-12-25, not repeated: `head` on a file denied; a redirect to a `$SCRATCH/...` variable denied.

If a guard denies a probe, record it. Do not work around it.

## 2. Per-specialist strategy

| Specialist | Verdict | Tactics or reason |
|---|---|---|
| walter (journeys) | **armed** | Multi-call journeys through `$S/head/hooks/dispatch.py` with one `session_id`, a transcript file and `GATEGUARD_STATE_DIR=$S/gg`; report `mocked`. (a) Ordinary agent work that must still pass after the wider guards: commits with several `-m`, a body, `--amend --no-edit`, `-F`, `git -C dir commit`; `cmd \| head`; scripts with functions and arrays; Monitor scripts that tail a log or poll a URL. Compare with v0.5.0 and look for new false denials. (b) Denied, follow the deny text, retry: each check on Bash, Edit and Monitor. (c) gateguard: first Write denied, facts, retry allowed; `git restore`, `git clean`, `git stash drop` ask one time for each command text; parallel calls. (d) One call that a check blocks while gateguard asks: are both messages clear. (e) `fix:` commit in a scratch repo, then `nag_sweep_fix.py` with an object `tool_response`. |
| heidi (integration, db) | **armed** | No db. Seams: (1) `shell_scan.py` to `shell_parse.py` to the five Bash guards and gateguard: one command, do all readers agree on where it starts and ends; exact against coarse reading of the same text; compare with real `bash` using only harmless stand-in names and a stub `PATH` in `$S`. (2) `dispatch.py` merge: exit 2 beside a gateguard request (no stdout), two blocks on one call, Monitor payloads with odd fields. (3) `protect_config.py` against the file system: symlinks, letter case, a `pyproject.toml` with a ruff section above the file, unreadable or BOM files. (4) `block_suppression_markers.py`: Edit, MultiEdit and Write over an existing file. (5) gateguard state: many processes, killed lock holder, read-only state dir. (6) The hooks.json command strings through `sh -c` from another cwd and a path with a space. |
| judy (UX, browser) | **unarmed** | No browser surface: `git ls-files` has no HTML, JS or `package.json`, and there is no server. Deny-message usability is covered by walter. |
| wendy (release truth) | **armed** | Own the broken CI command above: confirm it with the exact line of `.github/workflows/test.yml`, on 3.10 and 3.13, and report it one time. Then check each `CHANGELOG.md` `[Unreleased]` line against behaviour, HEAD beside v0.5.0: each "now denied" form, each "no longer denied" form, each "accepted loss". Give most time to the long lines on Bash guards, unreadable commands, suppression markers, protect-config and gateguard. `git diff v0.5.0 HEAD -- README.md rules/ skills/` against the code, minus the list of PRD 00030. Breaking changes: does `[Unreleased]` say which user action is needed. Never run `dev/bin/release`. |
| peggy (performance) | **armed** | Time `dispatch.py` for each matcher with a Python loop over `subprocess.run`, HEAD beside v0.5.0, on one Python. All Bash guards now use the scanner, and Monitor runs 4 checks. Inputs: 10 KB to 1 MB; many commits with distinct subjects in an unreadable text (review 00028 R8, `lru_cache` does not help there); `_git_commit_args` re-reads each `git` word; many `git` words, `eval`, `sh -c`, here-documents, `find -exec` actions; for Edit, large files with many markers, long code lists and near-miss mypy lines (nested quantifier in `_MYPY` patterns). Find a harmless input that hits the 4 s block. Also the coverage-only timing failure above: how near is the limit without coverage, on 3.10 too. The `git checkout` pair scan is known. |
| trudy (runtime security) | **armed** | The hooks are guardrails over untrusted command and file text. Python harness on stdin piping JSON to `$S/head/hooks/dispatch.py`; payloads are data and are never executed. (1) Bypass by reading mode: which short text makes a command coarse or truncated, and which guard then passes what it denies in an exact reading. (2) Regressions: forms that v0.5.0 denied and HEAD passes, for each Bash guard and gateguard, beyond the accepted losses in the changelog. (3) Edit guards: marker spellings, code comparison, config names and links, code points outside `BLOCKED_RANGES`. (4) Fail-open: `RecursionError`, catastrophic regex, lone surrogates, wrong types, NUL, closed streams. (5) gateguard state: symlinked lock or state file, `session_id` path, forged marks. No real host: report `mocked`. |

## 3. Mocking strategy

- Claude Code host (model turns not probed): mock it by piping hook-event JSON to `dispatch.py` and `nag_sweep_fix.py`, with a hand-written JSONL transcript in `$S` where gateguard needs one. Anything about host dispatch, matcher selection, `timeout`, `onFailure` or how a verdict is shown is `mocked`, never `verified`.
- GitHub Actions (cannot run the local commits): mock it with the exact workflow command through `uv` on 3.10 and 3.13. Report the four cells as `mocked`; the local command result itself is `verified`.
- Never push to a real remote. For git journeys use a bare repo under `$S`.
- Nothing else needs a mock.

## 4. Authoring assignments

- Surface: `hooks/tests/`. Runner: `bash dev/bin/release-checks`, and pytest through `uv` on 3.10 and 3.13 **in the CI form, without `PYTHONPATH`**, once the collection error is repaired. A change to `dispatch.py` also needs the 3.9 command.
- First candidate: the CI collection error. The regression check is the CI command itself.
- Worth a durable test: any confirmed hook bypass, false denial, crash or fail-open, as a subprocess test in the matching `test_<hook>.py`; forms across several Bash guards in `test_bash_guard_forms.py`; scanner faults in `test_shell_scan*.py` or `test_shell_read.py`; slow inputs in `test_scan_time.py`; state faults in `test_gateguard_state*.py`; dispatcher faults in `test_dispatch.py`.
- The master authors on a branch after the lanes report. Specialists put the test in the finding's `fix` field only.

## 5. Pins and vetoes

Authorization: not asserted

## 6. Freshness stamp

- Recon date: 2026-12-27
- HEAD: 6e447e518229a0590825e9fa6f6984bdd4d02746
