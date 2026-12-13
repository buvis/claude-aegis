# Agoge strategy profile: aegis (claude-aegis)

## 1. Surfaces

aegis is a Claude Code plugin: 9 Python hook scripts, 1 skill (`gateguard`), 4 rule files. It has no server, UI, database or package manifest. Stdlib only.

Below, `$S` is the lane's own scratch root, written out as a literal path (the session write fence rejects shell variables). Run from a copy, never in the target:

```bash
mkdir -p $S/head
git -C /Users/bob/git/src/github.com/buvis/claude-aegis archive HEAD | tar -x -C $S/head
cd $S/head
```

### Test suites (run 2026-12-13 at HEAD)

| Command (from `$S/head`) | Result |
|---|---|
| `uv run --no-project --managed-python --python 3.13 --with pytest --with pytest-cov python -B -m pytest hooks/tests/ -q -p no:cacheprovider --cov=hooks` | 394 passed, 181 subtests passed |
| same, `--python 3.15` | 394 passed, 181 subtests passed |
| same, `--python 3.10` | **3 subtests FAILED**, 394 passed, 178 subtests passed |
| `bash dev/bin/release-checks` (unittest) | 390 ran, OK (4 fewer than pytest) |

- The 3.10 failure: `hooks/tests/test_loop_fixtures.py:120` calls `enterContext`, which needs Python 3.11. `.github/workflows/test.yml` has 3.10 in its matrix.
- Plain `python3 -m pytest` fails here: mise Python 3.15 has no pytest. Use `uv`.
- Coverage shows 0% for most hooks because tests run them as subprocesses. It is not a gap signal.

### CLI entry points

Each hook reads one JSON object on stdin. There is no `--help`.

```bash
printf '{"tool_name":"Bash","tool_input":{"command":"git push --force origin master"}}' | python3 -B hooks/block_force_push.py   # rc=2, reason on stderr
printf '{"tool_name":"Bash","tool_input":{"command":"rm -rf build"},"session_id":"x"}' | GATEGUARD_STATE_DIR=$S/gg python3 -B hooks/gateguard_fact_force.py   # rc=0, JSON deny on stdout
printf '{"tool_name":"Bash","tool_input":{"command":"cat /etc/hosts"}}' | python3 -B hooks/prefer_tools.py
```

- Registration is in `hooks/hooks.json`: PreToolUse (Edit/Write/MultiEdit, Bash, Monitor) and PostToolUse (Bash, `nag_sweep_fix.py`). Bash runs 6 PreToolUse hooks. Timeout is 5 s each.
- **The recon shell had `_AUTOPILOT_LOOP` set.** `prefer_tools.py` then allows with an advisory instead of denying. Run `unset _AUTOPILOT_LOOP` for interactive behaviour, `export _AUTOPILOT_LOOP=1` for loop mode.
- Always set `GATEGUARD_STATE_DIR=$S/gg`. The default is `~/.claude/cache/gateguard`.

### Real host (Claude Code 2.1.346): works end to end

Probed with model haiku. Only `aegis@inline` (HEAD) loaded, and HEAD `prefer_tools.py` blocked `cat`.

```bash
mkdir -p $S/e2e && cd $S/e2e
unset _AUTOPILOT_LOOP
export GATEGUARD_STATE_DIR=$S/gg
claude -p "<prompt>" --model haiku --setting-sources project --plugin-dir $S/head --allowedTools "Bash(cat:*)" --output-format stream-json --verbose --max-turns 6 </dev/null
```

- Each run spends subscription quota (7-day window was at 67% during recon). It also leaves a session record under `~/.claude/projects/`. Keep runs few.
- Reads outside `$S/e2e` are denied in headless mode. Put fixture files inside it.
- Keep `--setting-sources project`. Without it the installed aegis 0.4.1 from user settings may also load and confound results.
- `claude plugin validate $S/head`: passes, 11 warnings (unquoted `${CLAUDE_PLUGIN_ROOT}` in all hook commands) and 1 directory warning (no icon).

### Release and repo state

- `dev/bin/release` needs `../claude-plugins` (present). **Do not run it**: it pulls that repo and runs the release. `dev/bin/release-checks` is safe on a copy.
- Tags `v0.1.0` to `v0.4.1`. Manifests say 0.4.1; `CHANGELOG.md` has a filled `[Unreleased]` section.
- Local `master` is 156 commits ahead of `origin/master` (dba9490). Origin has no `.github/workflows/` and no `nag_sweep_fix.py`, so the test CI has never run there (`gh run list` shows CodeQL only).
- Seen in passing, not investigated: README says "Eight" hooks and "nothing fires after the fact"; there are nine, one PostToolUse.

### Browser, database, externals

- Browser: Playwright browsers are in the system cache, but the repo has no web page, HTML or JS. Nothing to drive.
- Database: none. The only persisted state is gateguard's per-session JSON.
- Externals: Claude Code (reachable), GitHub through `gh` (reachable, read only), the `claude-plugins` sibling (present), the package index through `uv` (works). Hooks make no network calls.

### Session guards that affect probing

The specialist's own session runs installed aegis 0.4.1, warden and autopilot hooks. Seen during recon: `cat` denied, `env` listing blocked, shell variables in write paths refused, the word `done` in a loop read as a PRD folder. If a guard denies a probe, record it. Do not work around it.

## 2. Per-specialist strategy

| Specialist | Verdict | Tactics or reason |
|---|---|---|
| walter (journeys) | **armed** | In the real host (section 1 `claude -p` recipe): (a) blocked command, then recovery by following the deny text; (b) gateguard first Write denied, facts given, retry allowed, and the `aegis:gateguard` skill named in `skills/gateguard/SKILL.md`; (c) a `fix:` commit in a scratch repo under `$S/e2e` triggers the `nag_sweep_fix` reminder (needs `--allowedTools "Bash(git:*)"` and the scratch git rules); (d) `BUVIS_HOOK_DRY_RUN=1` and `BUVIS_DISABLED_HOOKS=prefer_tools` behave as README says. |
| heidi (integration, db) | **armed** | No db. Integration: feed one payload through every `hooks.json` command for its matcher, with `CLAUDE_PLUGIN_ROOT` set to `$S/head`, also from a path containing a space. Check conflicting or duplicate verdicts across the 6 Bash hooks. Gateguard state: parallel processes on one `session_id`, corrupt or read-only state dir, pruning, transcript reading. Payload shapes for Edit, MultiEdit, Monitor and PostToolUse `tool_response`. |
| judy (UX, browser) | **unarmed** | No browser surface: `git ls-files` has no HTML, JS or `package.json`, and no server. Deny-message usability is covered by walter. |
| wendy (release truth) | **armed** | Check each `CHANGELOG.md` `[Unreleased]` line and README claim against behaviour and `git log v0.4.1..HEAD`. Check hook counts in README, `plugin.json`, `marketplace.json`. Check which hooks honor the debug flags. Run the 3.10 and 3.13 suites and `release-checks`; compare the 390 and 394 counts. `git ls-tree origin/master` for what users of the GitHub marketplace get today. Never run `dev/bin/release`. |
| peggy (performance) | **armed** | Time each hook from `$S/head` with a Python loop over `subprocess.run` (no hyperfine installed). Measure the summed cost of the 6 Bash hooks; one `prefer_tools` call was about 0.01 s. Stress with 10 KB to 1 MB commands and file contents, nested quotes and heredocs (regex and tokenizer backtracking), a large `transcript_path` for gateguard, and a state dir with thousands of files. Budget: 5 s timeout per hook. |
| trudy (runtime security) | **armed** | The hooks are guardrails over untrusted command and file text. Write a Python harness in `$S` that pipes JSON to `$S/head/hooks/*.py`; payloads are data and are never executed. Probe bypasses of force-push, gateguard destructive detection, redirect, poll-loop, suppression-marker, protect-config (paths, case, symlinks) and commit-message checks. Probe fail-open: malformed JSON, wrong types, null fields, exceptions, timeouts. Probe `GATEGUARD_BASH_EXTRA_DESTRUCTIVE`, `GATEGUARD_EXEMPT_GLOBS`, state-file path from `session_id`. Confirm any serious bypass once in the real host against throwaway files under `$S`. |

## 3. Mocking strategy

No external is unreachable, so nothing needs a mock.

- A JSON-on-stdin probe verifies the script contract only. Claims about Claude Code dispatch or how it treats a verdict need the real host run; otherwise report them as simulated, not `verified`.
- Never push to a real remote. For force-push or git journeys use a bare repo under `$S`.
- The `Monitor` matcher was not probed in the real host.

## 4. Authoring assignments

- Surface: `hooks/tests/`. Runner: pytest through `uv`, on 3.10 and 3.13 (commands in section 1).
- Worth a durable test: any confirmed hook bypass, crash or fail-open, as a subprocess test in the matching `test_<hook>.py`.
- The master authors on a branch after the lanes report. Specialists put the test in the finding's `fix` field only.

## 5. Pins and vetoes

Authorization: not asserted

## 6. Freshness stamp

- Recon date: 2026-12-13
- HEAD: 3e86f4b2a133ab4ae57c40e86503c61c4182722f
