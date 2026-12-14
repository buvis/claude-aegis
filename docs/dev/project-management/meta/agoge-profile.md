# Agoge strategy profile: aegis (claude-aegis)

## 1. Surfaces

aegis is a Claude Code plugin: 9 PreToolUse checks behind one dispatcher (`hooks/dispatch.py`), 1 PostToolUse hook (`hooks/nag_sweep_fix.py`), 1 skill (`gateguard`), 4 rule files. It has no server, UI, database or package manifest. The hooks import only the standard library.

Below, `$S` is the lane's own scratch root, written out as a literal path. Run from a copy, never in the target:

```bash
mkdir -p $S/head
git -C /Users/bob/git/src/github.com/buvis/claude-aegis archive HEAD | tar -x -C $S/head
cd $S/head
```

### Test suites (run 2026-12-14 at HEAD)

| Command (from `$S/head`) | Result |
|---|---|
| `uv run --no-project --managed-python --python 3.13 --with pytest python -B -m pytest hooks/tests/ -q -p no:cacheprovider` | 723 passed, 672 subtests passed |
| same, `--python 3.10` | 723 passed, 672 subtests passed |
| same, `--python 3.15` | 723 passed, 672 subtests passed |
| `bash dev/bin/release-checks` (unittest) | 723 ran, OK |

- CI (`.github/workflows/test.yml`, 3.10 and 3.13, ubuntu and macos) also passes `--cov=hooks`; coverage was not run in this recon. Tests run most hooks as subprocesses, so low coverage is not a gap signal.
- Plain `python3` is mise 3.15; use `uv` for pytest.

### CLI entry points

Each script reads one JSON object on stdin. There is no `--help`. `hooks/hooks.json` registers `dispatch.py` for PreToolUse (Edit|Write|MultiEdit, Bash, Monitor) and `nag_sweep_fix.py` for PostToolUse (Bash). Timeout is 5 s per command, so **all checks of one matcher now share one 5 s budget**. `dispatch.ROUTES` lists the checks: Bash 6, Edit 4, Monitor 1. Each check also still runs alone as a script.

Probed through `$S/head/hooks/dispatch.py`, from a Python `subprocess.run` harness:

| Payload | Result |
|---|---|
| Bash `git push --force origin master` | rc=2, reason on stderr, gateguard deny JSON also on stdout |
| Bash `cat /etc/hosts` | rc=2; with `_AUTOPILOT_LOOP=1` rc=0 and an allow envelope |
| Bash `rm -rf build` | rc=0, gateguard deny JSON on stdout |
| Bash `ls`, Read, non-JSON stdin | rc=0, silent |
| Edit of `ruff.toml` adding an ignore | rc=2 |
| Monitor `while true; do sleep 5; done` | rc=0 |
| `BUVIS_DISABLED_HOOKS=prefer_tools` + `cat` | rc=0, `[HookDisabled]` warning |
| `BUVIS_HOOK_DRY_RUN=1` + `ls` | rc=0, `[DryRun]` lines |
| `nag_sweep_fix.py`, bare `git commit -m 'fix: x'` command without a tool response | rc=0, silent |

- One dispatcher call took 22 to 31 ms.
- The harness must drop `_AUTOPILOT*`, `BUVIS_*` and `GATEGUARD*` from the environment, then set what it wants. Always set `GATEGUARD_STATE_DIR=$S/gg`; the default is `~/.claude/cache/gateguard`.

### Real host (Claude Code 2.1.346): NOT reachable from this recon

- `claude plugin validate $S/head` passes with 4 warnings (unquoted `${CLAUDE_PLUGIN_ROOT}` in the 4 hook commands) and 1 directory warning (no icon).
- `claude -p ... --model haiku --setting-sources project --plugin-dir $S/head` listed `aegis@inline` from `$S/head` as loaded, then failed before any model turn: "Failed to refresh OAuth token: can't save to the Keychain". No hook fired in a real session. The same recipe worked on 2026-12-13.
- Cause is the recon environment, not aegis. Do not retry in a loop (concurrent refreshes can revoke the shared login) and do not look for a token.

### Release and repo state

- `dev/bin/release` needs `../claude-plugins` (present). **Do not run it**: it pulls that repo and releases. `dev/bin/release-checks` is safe on a copy.
- Tags `v0.1.0` to `v0.4.1`. Manifests say 0.4.1; `CHANGELOG.md` has a filled `[Unreleased]` section.
- Local `master` is 280 commits ahead of `origin/master` (dba9490). Origin has no `.github/`, no `dispatch.py`, no `nag_sweep_fix.py`. `gh run list` shows CodeQL runs only.
- Seen in passing, not investigated:
  - `plugin.json` and `marketplace.json` still say "eight" hooks; README says nine plus one PostToolUse.
  - The force-push probe shows gateguard still runs when another check already denies with rc=2. The host ignores stdout JSON on rc=2, so check whether gateguard marks the command as seen and lets a retry pass without showing its facts request.
  - `_run_subprocess_fallback` in `dispatch.py` has no timeout, and `_run_check` catches `Exception` only.

### Browser, database, externals

- Browser: `git ls-files` has no HTML, JS or `package.json`, and there is no server. Nothing to drive.
- Database: none. The only persisted state is gateguard's per-session JSON.
- Externals: Claude Code (binary present, model turns not reachable, see above), GitHub through `gh` (reachable, read only), the `claude-plugins` sibling (present), the package index through `uv` (works). No hook makes a network call.
- `hyperfine` is not installed.

### Session guards that affect probing

The specialist's own session runs installed aegis 0.4.1, warden, autopilot and Echo hooks. Seen during this recon: `grep`, `tail` and `cat` denied; a shell heredoc writing a `.py` file denied (use the Write tool); the loop-closing word `done` read as a PRD folder. If a guard denies a probe, record it. Do not work around it.

## 2. Per-specialist strategy

| Specialist | Verdict | Tactics or reason |
|---|---|---|
| walter (journeys) | **armed** | Multi-call journeys through `$S/head/hooks/dispatch.py` with one `session_id`, a transcript file and `GATEGUARD_STATE_DIR=$S/gg`; report them `mocked`. (a) blocked command, then recovery by following the deny text, including when two checks deny at once and the merged output is what the agent reads; (b) gateguard first Write denied, facts given, retry allowed, against `skills/gateguard/SKILL.md`; (c) destructive Bash command that another check also denies, then retried; (d) a `fix:` commit in a scratch repo, then a PostToolUse payload to `nag_sweep_fix.py`; (e) the two debug flags and loop mode behave as README says. |
| heidi (integration, db) | **armed** | No db. The dispatcher is the new integration seam (PRD 00013). Compare `dispatch.py` with each check run alone as a script for the same payload (exit code, stdout, stderr), and with the old per-hook registration at `git archive 3e86f4b`. Check verdict and envelope merging (deny over allow, dropped keys, mixed plain and JSON stdout, rc=2 with an allow or deny envelope), crash and import-failure isolation, shared env flags, `sys.path` when run from another cwd and from a path with a space (`CLAUDE_PLUGIN_ROOT`), and odd `tool_name` types. Gateguard state: parallel processes on one `session_id`, corrupt or read-only state dir, pruning. |
| judy (UX, browser) | **unarmed** | No browser surface: `git ls-files` has no HTML, JS or `package.json`, and no server. Deny-message usability is covered by walter. |
| wendy (release truth) | **armed** | Check each `CHANGELOG.md` `[Unreleased]` line and README claim against behaviour and `git log v0.4.1..HEAD`, above all the dispatcher line (process counts 6 to 1 and 4 to 1, isolation, strictest decision wins) and the list of hooks that honor the debug flags. Check hook counts in README, `plugin.json`, `marketplace.json`. `git ls-tree origin/master` for what users of the GitHub marketplace get today. Never run `dev/bin/release`. |
| peggy (performance) | **armed** | Time `dispatch.py` per matcher with a Python loop over `subprocess.run`, and compare with the summed separate hooks at 3e86f4b. Stress 10 KB to 1 MB commands and file contents, nested quotes, heredocs, many `eval` or `sh -c` payloads (regex and `shell_parse.py` backtracking), a large `transcript_path`, a state dir with thousands of files. Budget: the single 5 s timeout shared by all checks of a matcher. |
| trudy (runtime security) | **armed** | The hooks are guardrails over untrusted command and file text. Write a Python harness in `$S` that pipes JSON to `$S/head/hooks/dispatch.py`; payloads are data and are never executed. Probe bypasses of force-push, gateguard destructive detection, redirect, poll-loop, suppression-marker, invisible-Unicode, protect-config (paths, case, symlinks) and commit-message checks, and of the shared `shell_parse.py`. Probe fail-open of the whole gate: a slow check that exhausts the shared 5 s and drops the others' denials, `SystemExit` or `RecursionError` inside one `run()`, malformed JSON, wrong types, null fields, lone surrogates. Probe `GATEGUARD_BASH_EXTRA_DESTRUCTIVE`, `GATEGUARD_EXEMPT_GLOBS`, the state-file path from `session_id`. No real-host confirmation is available; report `mocked`. |

## 3. Mocking strategy

- Claude Code host (model turns not reachable): mock it by piping hook-event JSON to `dispatch.py` and `nag_sweep_fix.py`, with a hand-written JSONL transcript in `$S` where gateguard needs one. Anything about host dispatch, matcher selection, timeout behaviour or how a verdict is treated is `mocked`, never `verified`.
- Never push to a real remote. For force-push or git journeys use a bare repo under `$S`.
- Nothing else needs a mock.

## 4. Authoring assignments

- Surface: `hooks/tests/`. Runner: pytest through `uv`, on 3.10 and 3.13 (commands in section 1).
- Worth a durable test: any confirmed hook bypass, crash or fail-open, as a subprocess test in the matching `test_<hook>.py`; dispatcher faults in `test_dispatch.py`.
- The master authors on a branch after the lanes report. Specialists put the test in the finding's `fix` field only.

## 5. Pins and vetoes

Authorization: not asserted

## 6. Freshness stamp

- Recon date: 2026-12-14
- HEAD: 882c81ec928c66082d725cb2d1924eceb6d7bddf
