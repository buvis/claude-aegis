# Agoge strategy profile: aegis (claude-aegis)

## 1. Surfaces

aegis is a Claude Code plugin: 9 PreToolUse checks behind one dispatcher (`hooks/dispatch.py`), 1 PostToolUse hook (`hooks/nag_sweep_fix.py`), 1 skill (`gateguard`), rule files under `rules/`. It has no server, UI, database or package manifest. The hooks import only the standard library.

Below, `$S` is the lane's own scratch root, **written out as a literal path** in every command (the session's write-scope fence refuses a shell variable as a write target). Run from a copy, never in the target:

```bash
mkdir $S/head
git -C /Users/bob/git/src/github.com/buvis/claude-aegis archive HEAD | tar -x -C $S/head
cd $S/head
```

### Test suites (run 2026-12-25 at HEAD)

| Command (from `$S/head`) | Result |
|---|---|
| `uv run --no-project --managed-python --python 3.13 --with pytest python -B -m pytest hooks/tests/ -q -p no:cacheprovider` | 1178 passed, 3640 subtests passed (31 s) |
| same, `--python 3.10` | 1178 passed, 3640 subtests passed (68 s) |
| same, `--python 3.15` | 1178 passed, 3640 subtests passed (32 s) |
| `bash dev/bin/release-checks` (unittest) | 1178 ran, OK |
| `/usr/bin/python3 -B -m unittest discover -s hooks/tests -p "test_dispatch.py"` (3.9.6) | 56 ran, OK |
| `/usr/bin/python3 -B -c` import of `dispatch`, `nag_sweep_fix` and each routed check (the CI `python-3-9` step) | OK |

- CI (`.github/workflows/test.yml`) runs 3.10 and 3.13 on ubuntu and macos-26-intel with `--cov-fail-under=80`, plus the two 3.9 steps. Coverage and Linux were not run in this recon.
- `uv` cannot install 3.9 here (write to `~/.local/share/uv` denied). Use `/usr/bin/python3` for 3.9.
- Plain `python3` is mise 3.15.3; use `uv` for pytest.

### CLI entry points

Each script reads one JSON object on stdin. There is no `--help`. `hooks/hooks.json` registers `dispatch.py` for PreToolUse (Edit|Write|MultiEdit, Bash, Monitor; `onFailure: block`) and `nag_sweep_fix.py` for PostToolUse (Bash). Timeout is 5 s. The dispatcher runs the checks in a watched child and blocks at 4 s. `dispatch.ROUTES` lists the checks: Bash 6, Edit 4, Monitor 1.

Probed through `$S/head/hooks/dispatch.py` from a Python `subprocess.run` harness:

| Payload | Result |
|---|---|
| Bash `git push --force origin master` | rc=2, reason on stderr, deny JSON also on stdout |
| Bash `true;git push -f` | rc=2 |
| Bash `git push` newline `rm -f x` | rc=0 |
| Bash `cat /etc/hosts`, with and without `_AUTOPILOT_LOOP=1` | rc=2 both |
| Bash `rm -rf build` | rc=0, gateguard deny JSON on stdout |
| Bash `ls`, non-JSON stdin | rc=0, silent |
| Write of `ruff.toml` adding an ignore | rc=2 |
| Monitor `while true; do sleep 5; done` | rc=0 |
| `BUVIS_DISABLED_HOOKS=prefer_tools` + `cat` | rc=0, `[HookDisabled]` warning |
| `BUVIS_HOOK_DRY_RUN=1` + `ls` | rc=0, `[DryRun]` lines |
| `GATEGUARD_BASH_EXTRA_DESTRUCTIVE=(` + `ls` | rc=2, names the failed check |
| Bash `echo` + 100 KB | rc=0, 324 ms |
| `nag_sweep_fix.py`, bare `git commit -m 'fix: x'` without a tool response | rc=0, silent |

- A normal dispatcher call took 24 to 38 ms.
- The harness must drop `_AUTOPILOT*`, `BUVIS_*`, `GATEGUARD*` and `CLAUDE_*` from the environment, then set what it wants. Always set `GATEGUARD_STATE_DIR=$S/gg`.

### Real host (Claude Code 2.1.357): not probed this run

- `claude plugin validate $S/head` passes with 4 warnings (unquoted `${CLAUDE_PLUGIN_ROOT}` in the 4 hook commands) and 1 directory warning (no icon).
- A model turn was not attempted. On 2026-12-14 `claude -p` failed on a Keychain token refresh; the PRD batch of 2026-12-25 records the same for nested `claude` runs (`sonnet-run.sh`). Repeated tries can revoke the shared login. Treat host behaviour as `mocked`.

### Changes since the last recon (882c81e to HEAD)

- Released as v0.5.0 and pushed: dispatcher watchdog and fail-closed on a failed check; loop mode no longer allows bash readers.
- Unreleased, local only: gateguard state hardening (PRD 00023: lock, content-checked pruning, empty or `~` state dir, bad timestamps); new linear shell scanner `hooks/shell_scan.py`, `shell_records.py` and readers in `shell_parse.py` (PRD 00024); `block_force_push.py` rewritten to decide from scanned words (PRD 00025).
- Only `block_force_push` uses the new scanner. `prefer_tools`, `block_working_document_redirects` and gateguard still use the old `split_segments` / `tokenize` / `strip_quoted`.

### Known open items (do not report as new; report only a worse effect)

- `reviews/agoge-2026-12-14-triage.md` groups 1, 4, 5, 7, 8, now PRDs in `prds/backlog/` (00026 to 00028, 00030) and `prds/hold/00029` (edit guards, stalled in design review, no code changed).
- `prds/hold/00025` (force push: code is on master, the PRD is not accepted) with its review stubs `prds/hold/00031` to `00039`. Read them before probing force push.
- `autopilot/reports/202612251012-report.md`, "Deferred to Batch End".

### Release and repo state

- `dev/bin/release` needs `../claude-plugins` (present). **Do not run it**: it pulls that repo and releases. `dev/bin/release-checks` is safe on a copy.
- Latest tag and GitHub release: v0.5.0. Manifests say 0.5.0. `CHANGELOG.md` has a filled `[Unreleased]` section.
- Local `master` is 124 commits ahead of `origin/master` (5dc08a5). Origin serves 0.5.0 and has no `shell_scan.py`.
- `gh run list` showed only CodeQL runs in its last 5.

### Browser, database, externals

- Browser: `git ls-files` has no HTML, JS or `package.json`, and there is no server. Nothing to drive.
- Database: none. The only persisted state is gateguard's per-session JSON plus its lock file.
- Externals: Claude Code (binary present, model turns not probed), GitHub through `gh` (reachable, read only), the `claude-plugins` sibling (present), the package index through `uv`. No hook makes a network call.
- `hyperfine` is not installed.

### Session guards that affect probing

The specialist's own session runs installed aegis 0.5.0, plus other hooks and an autopilot write-scope fence. Seen during this recon: `head` denied; a Write of a `.py` file denied because it held a lint suppression comment; a redirect to a `$SCRATCH/...` variable denied (literal paths work). If a guard denies a probe, record it. Do not work around it.

## 2. Per-specialist strategy

| Specialist | Verdict | Tactics or reason |
|---|---|---|
| walter (journeys) | **armed** | Multi-call journeys through `$S/head/hooks/dispatch.py` with one `session_id`, a transcript file and `GATEGUARD_STATE_DIR=$S/gg`; report `mocked`. (a) force push denied, then follow the deny text; ordinary work that must still pass (`git push`, `git push -u`, `git stash push -f`, `echo git push -f`, a commit message or heredoc that quotes `git push --force`): the new scanner may deny too much. (b) gateguard: first Write denied, facts given, retry allowed, over hours-old, damaged and pruned state (PRD 00023), and with parallel calls. (c) a check fails or times out: can the agent recover by following the message, and does `BUVIS_DISABLED_HOOKS` with the id printed in it work. (d) `fix:` commit in a scratch repo, then a PostToolUse payload to `nag_sweep_fix.py`. |
| heidi (integration, db) | **armed** | No db. Seams: (1) `shell_scan.py` to `shell_parse.py` to `block_force_push.py`: compare the scanner with real `bash` using only harmless stand-in names, run in `$S` with a stub `PATH`; (2) the old and new readers judging the same command differently inside one dispatcher call (merged verdict and messages); (3) gateguard state: many processes on one `session_id`, lock held by a killed or slow process (the watchdog kills at 4 s: is the lock released, is the state file whole), pruner against a live writer, read-only or odd state dir, `~` and relative values; (4) `dispatch.py` fail-closed paths with the new imports, from another cwd and from a plugin path with a space. |
| judy (UX, browser) | **unarmed** | No browser surface: `git ls-files` has no HTML, JS or `package.json`, and there is no server. Deny-message usability is covered by walter. |
| wendy (release truth) | **armed** | Check each `CHANGELOG.md` `[Unreleased]` line against behaviour, `git diff v0.5.0 HEAD -- README.md rules/` and `git log v0.5.0..HEAD`. Above all the `block-force-push` lines (each listed form denied, each "no longer denied" form passes) against the gaps in `prds/hold/00031` to `00039`, since PRD 00025 is on hold while its claims are in the changelog. Also the four gateguard lines, the `&` slowness line, hook counts in README and manifests, and the 0.5.0 lines on fail-closed and the 4 s limit. Never run `dev/bin/release`. |
| peggy (performance) | **armed** | Time `dispatch.py` per matcher with a Python loop over `subprocess.run`, HEAD against v0.5.0 (`git archive v0.5.0`). The scanner is new and `read_commands` re-reads nested payloads: 10 KB to 1 MB commands, deep `$(`, `eval`, `sh -c`, many quoted `git` words (00039), heredocs, many calls past the 64 cap (00033), many `&`. Find inputs where a harmless command now hits the 4 s block. Gateguard: state dir with thousands of files (pruner now reads content), large state file, lock contention. Known quadratic scans of triage group 5 are open: do not re-report. |
| trudy (runtime security) | **armed** | The hooks are guardrails over untrusted command and file text. Python harness in `$S` piping JSON to `$S/head/hooks/dispatch.py`; payloads are data and are never executed. First target the new code: force-push bypasses through `shell_scan.py` / `read_commands` (quoting, heredocs, substitutions, compound heads, coarse fallback, truncation caps) beyond the stubs in `prds/hold/`; fail-open through an exception, `RecursionError` or `lru_cache` effect; gateguard state (lock file or state file as symlink, pruner deleting outside its files, `session_id` path, forged marks). Then fail-closed gaps in `dispatch.py` (closed streams, non-UTF-8, lone surrogates, wrong types). No real host: report `mocked`. |

## 3. Mocking strategy

- Claude Code host (model turns not probed): mock it by piping hook-event JSON to `dispatch.py` and `nag_sweep_fix.py`, with a hand-written JSONL transcript in `$S` where gateguard needs one. Anything about host dispatch, matcher selection, `timeout`, `onFailure` or how a verdict is treated is `mocked`, never `verified`.
- Never push to a real remote. For git journeys use a bare repo under `$S`.
- Nothing else needs a mock.

## 4. Authoring assignments

- Surface: `hooks/tests/`. Runner: pytest through `uv`, on 3.10 and 3.13 (commands in section 1). A change to `dispatch.py` also needs the 3.9 command.
- Worth a durable test: any confirmed hook bypass, false denial, crash or fail-open, as a subprocess test in the matching `test_<hook>.py`; scanner faults in `test_shell_scan*.py` or `test_shell_read.py`; state faults in `test_gateguard_state*.py`; dispatcher faults in `test_dispatch.py`.
- The master authors on a branch after the lanes report. Specialists put the test in the finding's `fix` field only.

## 5. Pins and vetoes

Authorization: not asserted

## 6. Freshness stamp

- Recon date: 2026-12-25
- HEAD: 35bcf2d046b7f9d2a82ee22be5dd272a2fb92064
