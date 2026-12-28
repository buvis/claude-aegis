# Agoge strategy profile: aegis (claude-aegis)

## 1. Surfaces

aegis is a Claude Code plugin: 9 PreToolUse checks behind one dispatcher (`hooks/dispatch.py`), 1 PostToolUse hook (`hooks/nag_sweep_fix.py`), 1 skill (`gateguard`), rule files under `rules/`. It has no server, UI, database or package manifest. The hooks import only the standard library.

**The product under test is the released v0.6.0** (tag at `2ef304d`). `git diff v0.6.0 HEAD` touches five test files and the plan, no hook code. Below, `$S` is the lane's own scratch root, **written out as a literal path** in every command. Run from a copy, never in the target:

```bash
mkdir $S/v060 $S/v050 $S/old $S/head
git -C /Users/bob/git/src/github.com/buvis/claude-aegis archive v0.6.0 | tar -x -C $S/v060
git -C /Users/bob/git/src/github.com/buvis/claude-aegis archive v0.5.0 | tar -x -C $S/v050
git -C /Users/bob/git/src/github.com/buvis/claude-aegis archive 7c24371 | tar -x -C $S/old
git -C /Users/bob/git/src/github.com/buvis/claude-aegis archive HEAD | tar -x -C $S/head
```

`v050` is the control. `old` is the HEAD of the last recon, before the repairs of the QA report of 2026-12-27. `head` is only for the test suites.

### Test suites (run 2026-12-27 19:08 to 19:16, macOS arm64)

| Command | Result |
|---|---|
| CI form, from `$S/head`: `uv run --no-project --managed-python --python 3.13 --with pytest --with pytest-cov python -m pytest hooks/tests/ -q --cov=hooks --cov-report=term --cov-fail-under=80` | exit 0, 1490 passed, 7306 subtests, coverage 97.16% (110 s) |
| same, `--python 3.10` | exit 0, the same numbers (191 s), started at a load of 60 |
| same as the first, from `$S/v060` | exit 0, 1489 passed, 7304 subtests |
| `bash dev/bin/release-checks` (unittest, Python 3.15.3) | 1490 ran, OK (73 s) |
| `/usr/bin/python3 -B -m unittest discover -s hooks/tests -p "test_dispatch.py"` (3.9.6) | 56 ran, OK |
| `/usr/bin/python3 -B -c "..."`, the import line of the CI job `python-3-9` | OK |

- No run gave a warning about a small time margin. Both layers of the old CI fault are repaired.
- GitHub: run 52141781938 (`75b6a7d`, 2026-12-27) is green in all five jobs: Ubuntu and Intel macOS on 3.10 and 3.13, and `python-3-9` on `ubuntu-24.04`. HEAD adds one plan commit.
- The run of the release commit itself (52126024623 on `2ef304d`) is **red**, by timed tests only (plan step 22). The release has no green run on its own commit.
- `uv` cannot install 3.9 (seen 2026-12-25), so use `/usr/bin/python3`. Plain `python3` is mise 3.15.3; use `uv` for pytest.
- The timed tests now judge growth, not seconds (`test_scan_growth.py`). They do not see a scan that is slower but still linear. No independent review read `f089b62`, `74a52de` and `5135187`.

### CLI entry points

Each script reads one JSON object on stdin. There is no `--help`. `hooks/hooks.json` registers `dispatch.py` for PreToolUse (Edit|Write|MultiEdit, Bash, Monitor; `onFailure: block`) and `nag_sweep_fix.py` for PostToolUse (Bash). Timeout is 5 s; the dispatcher blocks at 4 s. `dispatch.ROUTES`: Bash 6 checks, Edit 4, Monitor 4 (redirects, poll loops, force push, gateguard).

Probed 2026-12-28 through `dispatch.py` with `subprocess.run`, one new session id for each call. J means a gateguard deny JSON on stdout. Bash unless the row names another tool.

| Payload | 0.6.0 | 0.5.0 | Old |
|---|---|---|---|
| `git push --force origin master` | 2 | 2 J | 2 |
| `true;git push -f`; `bash -c 'git push -f'` | 2 | 0 | 2 |
| `cat /etc/hosts`; `echo $(cat f)` | 2 | 2 | 2 |
| `ls`, `ls \| head -5`, `echo "$(cat f)"` | 0 | 0 | 0 |
| `a=(1); echo "$(cat f)"` | 2 | 0 | 2 |
| `rm -rf build` / `git clean -fd` | 0 J / 0 J | 0 J / 0 | 0 J / 0 J |
| `git commit -m wip`; `git commit -s -m "fix: a"` | 2 | 0 | 2 |
| **Repaired:** `a=(1); git -C "$(pwd)" reset --hard`, also with backticks, `sudo`, `/usr/bin/git`, a nested `$(...)`, `--work-tree=`, a second option | 0 J | 0 | 0 |
| **Repaired:** array, then `git -C "$(pwd)" commit -s -m "fix: a"`; the same with `--trailer "Co-Authored-By: x"` | 2 | 0 | 0 |
| **Repaired:** `a=(1); git -C "$(pwd)" commit -m "Bad"` | 2 | 2 | 0 |
| `a=(1); git -C "$(pwd)"` with `status`, `log`, `push origin master`, `add .` | 0 | 0 | 0 |
| **Repaired:** `a=(1 2); rg x docs/dev/tmp/ > /tmp/out.txt`; `a=(1); diff <(ls docs/dev/tmp/) b > /tmp/d` | 0 | 0 | 2 |
| `> docs/dev/tmp/y` with other capitals, `//`, `/./`, `x/../`, or behind `$(git rev-parse --show-toplevel)` | 2 | 0 | 2 |
| `> docs/dev/tmp/../y` | 0 | 2 | 0 |
| `a=(1);` with `>`, `>\|`, `&>`, `2>` or `tee -a` into `docs/dev/tmp/` | 2 | 2 | 2 |
| Loops with `sleep` and `kill -0`, `pgrep`, or a `*.output` file with an exit (Bash and Monitor) | 2 | 2 | 2 |
| the same with `ps -p` | 2 | 0 | 2 |
| Loops on `curl .../health`, on a flag file, `for i in 1 2 3` | 0 | 0 | 0 |
| `a=(1); git commit -m "fix: a" --trailer "Co-Authored-By: x"`, `--trailer="Signed-off-by: x"`, `'Generated-By: x'` | 2 | 0 | 2 |
| the same with `--trailer "Refs: 12"` | 0 | 0 | 0 |
| `gh pr create --body "$(cat <<'EOF' ... EOF)"`, also with an apostrophe, backticks, parentheses and a generated-by line in the body | 0 | 0 | 0 |
| `git commit -m "$(cat <<'EOF' ... EOF)"` | 2 | 2 | 2 |
| `git commit -m $'fix: a\n\nbody'`; `-m "fix: a\tb"`; `-F - <<'EOF'` with a bad subject | 0 | 0 | 0 |
| `git commit -m $'fix: \x1b[31ma'` | 2 | 0 | 2 |
| Write of a new `mypy.ini`; a new `ruff.toml` pin beside `[tool.ruff]` | 2, "Continue without mypy.ini..."; 2, "Set target-version in..." | not run | not run |
| `GATEGUARD_BASH_EXTRA_DESTRUCTIVE=(` + `ls` | 2, names the check | not run | not run |
| empty, not JSON, `[]`, no `tool_input` on stdin | 0, silent | 0 | 0 |

- **All five gaps of the last "Coverage limits" list are now open to hand probes.** The session guard refused those payloads with 0.5.0; with 0.6.0 they pass as text in `python3 -B - <<'PYEOF'`. The rows above are single samples, not coverage.
- When a check blocks and gateguard also asks, both texts arrive on stderr. For a new `mypy.ini` that gives "Continue without mypy.ini" and then "Present the facts below, then retry the same operation". Nobody followed that pair.
- The commit denial repeats the subject raw behind `Got:`: ESC, BEL and U+202E reach stderr. 0.5.0 does the same for a raw ESC. New is only the `$'\x1b...'` spelling, which 0.5.0 passed.
- **State works across versions.** A mark that 0.5.0 wrote is valid in 0.6.0 and the reverse (Bash and Write, one session id, one state directory).
- `nag_sweep_fix.py` reminds when `tool_response` is an object with `stdout`; silent for a string or none.
- **`$S` hides the gateguard edit gate**, because it is below `/var/folders/`. Use a payload path such as `/nonexistent-agoge/pkg/a.py`. The hook does not create the file.
- The harness must drop `_AUTOPILOT*`, `BUVIS_*`, `GATEGUARD*` and `CLAUDE*` from the environment, then set what it wants. Always set `GATEGUARD_STATE_DIR=$S/gg`.
- Times on 2026-12-28 at a load of 4 to 6, Python 3.15. Warm bytecode, best/median of 15 calls: Bash `ls` 34/37 ms (0.5.0: 31/34); Monitor `ls` 34/37 (25/27); 300 KB of words 156/167 (215/227). With `-B`, best of 7: `a=(1);` + 50 KB of `git $(a) ` 343 ms (0.5.0 949, old 206); + 50 KB of `tee $(a) ` 175 (395, 166). **`-B` on a fresh copy adds about 12 ms, because Python compiles on each call. The installed plugin has a warm cache: measure without `-B`.**

### Published release (checked 2026-12-28)

| Fact | Result |
|---|---|
| Tag, both manifests, marketplace entry (`claude-plugins` `686611d`) | v0.6.0, all equal |
| GitHub release v0.6.0 | public, Latest, body equals the 0.6.0 section of `CHANGELOG.md` (`diff -B`) |
| Installed copy `~/.claude/plugins/cache/buvis-plugins/aegis/0.6.0` (user scope, `2ef304d`) | equals the tag; extra only `.in_use` and `__pycache__` |
| New install in a scratch config, both routes of the README | works, version 0.6.0, but **commit `75b6a7d` (master), not the tag** |
| Project-scope record for `buvis/home` | 0.5.0; the hook files in the cache equal the tag v0.5.0 |

- The marketplace entry has no `ref`, and `claude-plugins/scripts/validate-versions.mjs` refuses one. So a new install takes master under the last version number. Today only tests and the plan differ. After 0.5.0 the breaking change `e7a39e6` was on public master before 0.6.0 (GitHub run 51560281936, 2026-12-24), so a new "0.5.0" install could hold it (inferred). No record that names or accepts this was found in either repo.
- Scratch install, safe to repeat, needs the network: `env CLAUDE_CONFIG_DIR=$S/cfg claude plugin marketplace add buvis/claude-plugins`, then `... claude plugin install aegis@buvis-plugins --json`. Read the commit in `$S/cfg/plugins/installed_plugins.json`. **Never run a `claude plugin` command that writes without `CLAUDE_CONFIG_DIR`.**
- Not run: a real update from 0.5.0 to 0.6.0. An old marketplace commit (`6cdf6f6`) does not help, because its entry also installs from master.
- `dev/bin/release` needs `../claude-plugins`. **Do not run it.** `dev/bin/release-checks` is safe on a copy.

### Real host (Claude Code 2.1.358)

- **The lane's own session runs the installed 0.6.0.** A denial or a pass that a lane gets on its own Bash call is real host evidence for the release: `verified`, with the quoted text. Seen here: `cat` on a file is denied, and the host names the 0.6.0 hook path. Use harmless commands only, for example a reader on a file that does not exist.
- Checked by hand after the release (plan step 21): the version, `cat`, `cat > f`, both messages on one call, `git clean -fd` with retry. Not seen live: the fact request for an edit, the Monitor tool, the other checks.
- `claude plugin validate $S/v060` passes with 1 directory warning (no icon).
- No nested `claude -p` was tried: the user's environment notes say that it uses the shared login and can fail.

### Changes since the last recon (7c24371 to HEAD)

| Commit | Change |
|---|---|
| `0ef5ab7`, `a9e8095`, `bd5f5b9` | Redirect guard, unreadable command: only the target of `>` or an argument of `tee` counts. `_WORD_PART` follows up to four nested substitutions and parentheses in a name |
| `6ccfdb3` | Coarse reader: `_CutGitCalls` carries `git -C` over a substitution to its subcommand, up to 10 words. `skip_git_options` moved to `shell_records.py` |
| `ef00da4` | protect-config: another first line for a config file that does not exist |
| `ae61d25`, `3cca2e9`, `332d73e` | Changelog, README and rule texts |
| `091c149`, `f089b62`, `74a52de`, `5135187`, `8672829` | Tests and CI only |

### Known items (do not report as new; report only a worse effect)

Paths are below `docs/dev/project-management/`. Full text: `audit-results/agoge-2026-12-27.md` (Minutes), `reviews/agoge-2026-12-27-review-1.md`, `reviews/202612262039-triage.md`, `reviews/202612261116-triage.md`, the last reviews of PRDs 00028 to 00030. "Unreadable" means a command with an array, a function, quotes inside `${...}` or an open quote. Rows marked * were seen again in this recon.

| Area | Accepted or dropped behaviour |
|---|---|
| QA 2026-12-27, finding 4 * | The operator pattern does not match a quoted command, a quoted substitution or a command on two lines |
| QA 2026-12-27, finding 6 | A Latin-1 locale with a Python before 3.15 lets invisible characters pass |
| QA 2026-12-27, finding 7 | `git commit -s` is refused with "Remove the trailer" |
| Git options (`332d73e`) * | Unreadable: an option value that is quoted in part or holds a quoted blank hides the subcommand (`git -c user.name="A B" commit -m "Bad"`, `git --git-dir="$ROOT"/.git reset --hard`). 0.5.0 denied both. Documented, and a test pins it |
| Cut git call | Unreadable: more than 10 words before the substitution, `"$(pwd)/my dir"` or a `case` inside it is not read on. Text that only names `git -C $(pwd) reset --hard` in quotes asks for facts * |
| Redirect guard | Unreadable: a quoted blank, `&` or `;` before the folder behind `>`, a folder in a variable, `tee "$(echo ")")/docs/dev/tmp/y"` and `cd docs/dev/tmp && echo x > y` pass. Quoted text with `-> docs/dev/tmp/a` is denied *. `docs/dev/tmp/$x/../../a` is denied |
| Unreadable commands * | A sign-off passes when the message holds a separator or parenthesis. A reader in a double-quoted substitution is denied, also `X="${X:-$(cat VERSION)}"`. Only the first readable subject is checked, `-m wip` is not. `git commit -m "docs: explain ls -s"` counts as a sign-off |
| prefer-tools | `command -v grep` denied. `status="$(grep -q x f && echo yes)"`, `function show { cat f; }; show`, `time { cat x; }` and `x="git $(b)" cat f` pass. `cat a 2>err.log` and a bare `cat <<X` get the Write advice |
| Here-documents | One that a shell runs through a group, a subshell, `su`, `$BASH` or `source /dev/stdin` is not read by the redirect and commit guards (now in the changelog). A very large one with an open quote reaches the 4 s limit |
| Poll loops, commit words | `until curl -sf http://localhost:80/stat; do sleep 1; done` and `ls git commit -s` denied; `git commit -m feat\(x\): y` denied. Loops on `*.output` are denied in Monitor too (`rules/tools.md`) * |
| Force push | Aliases, `remote.x.mirror`, `send-pack`, `env -S`, `git submodule foreach`, `git rebase -x` and script files pass; `git push -ofoo` denied; a plain push with a later `f` flag or `+` word in an unreadable command denied |
| Markers | A widened `nosec` with a bandit test name passes. A code behind an early closing bracket, or behind character 2000, passes. `disable-error-code` behind `ignore-errors=False` passes. Some Rust, Kotlin and Java lists are not read, so a harmless list edit is denied. `noqa: e501` to `E501`, `allow` to `expect`, and a group code narrowed to one rule are denied |
| gateguard | `gateguard_fact_force.py` has 1023 lines (plan step 24). `crontab -l` beside printed destructive text asks. A held lock blames the command size. A relative state directory makes folders |
| Dispatcher, flags | `PYTHONSAFEPATH` breaks the import. An invalid operator pattern blocks each Bash and Monitor call (chosen) *. The dry-run preview prints up to 200 characters of the command, raw, with any token in it |
| Documents (review 00030) | The skill does not name the reading of unreadable commands or `git switch --force`. The README says "non-empty" for the dry-run flag, but a blank value is off *. `head -n file` in the rule examples. "Their output" in the README leaves out the normal reminder |
| protect-config | An empty new `ruff.toml` gets the text about `target-version`. New linter configs are blocked (PRD 00029) |
| Reminder | `nag_sweep_fix.py` hides each unexpected error; no reminder after `git commit -q` (documented) |
| CI | macOS cells run on Intel until runner-images issue 15291 is closed (open on 2026-12-28, plan step 25) |
| QA 2026-12-25 | Findings 1 to 5 and 7 fixed; 6 and 8 to 15 dropped. A regression of a fixed one is new |

### Repo state (2026-12-28 10:07)

Local `master` is 1 commit ahead of `origin/master` (`75b6a7d`). The tree is clean. One open pull request: #2, from Renovate. No open issue. `prds/backlog/`, `prds/wip/` and `prds/hold/` are empty. Plan: step 23 is this run.

### Browser, database, externals

- Browser: `git ls-files` has no HTML, JS, TS, CSS or `package.json`, and there is no server.
- Database: none. The only persisted state is gateguard's per-session JSON plus its lock file.
- Externals: Claude Code (binary present; plugin commands work, model turns not probed), GitHub through `gh` (reachable, read only), `claude-plugins` sibling (present), package index through `uv` (reachable). No hook makes a network call.

### Session guards that affect probing

- Works: `python3 -B - <<'PYEOF'` with payloads as Python strings, all groups of the table above; `open(path, "w").write(...)` in such a script to create files below `$S`; `sed -n`; `cmd | rg`; `cmd | tail -n 3`.
- Denied by aegis 0.6.0 (correct): `cat` on a file, `cat > f <<EOF`.
- Denied by the user's "Echo" hook: an inline Python script that holds the word `tee` and later a `.py` path in an f-string. Not product behaviour. Keep `tee` payloads and `.py` paths in separate scripts.
- `python3 <file>` with a script below `$S` works.

If a guard denies a probe, record it. Do not work around it.

## 2. Per-specialist strategy

| Specialist | Verdict | Tactics or reason |
|---|---|---|
| walter (journeys) | **armed** | Multi-call journeys through `$S/v060/hooks/dispatch.py` with one `session_id`, a transcript file and `GATEGUARD_STATE_DIR=$S/gg` (`mocked`), and harmless calls in the own session (`verified`). First the gaps of the last run: (a) agent work with a pull request or commit body: `gh pr create`, `gh issue create`, `gh release create` with `"$(cat <<'EOF' ... EOF)"`, `--body-file -`, `git commit -F -`, bodies with quotes, code fences, `$`, an open quote, beside a `git push` in one call, and in a command with an array. (b) Waiting for work: loops with `kill -0`, `pgrep`, `wait`, `*.output`, `tasks/`, `gh run watch`, a server health check. Which ordinary wait is denied, and does the text lead to a step that works, also for Monitor? (c) Follow the pair "Continue without mypy.ini" plus "Present the facts, then retry" word by word, for each check that blocks beside gateguard. (d) The repaired reads: scripts with an array or function that search the two folders and write elsewhere. (e) Update journey: a session that starts on 0.5.0 state and goes on with 0.6.0, half-answered facts, expired marks. (f) Commit subjects with `$'...'`, `\t`, `\n`, emoji, non-Latin text. |
| heidi (integration, db) | **armed** | No db. Changed first: (1) `_CutGitCalls` in `shell_records.py` with `_start_draft` and `rest_end` in `shell_scan.py`: do the words it repeats reach another guard wrongly (prefer-tools, force push, poll loops)? Try several cuts in one command, a cut in backticks inside `$(...)`, a stray `)` or backtick, a pipe or redirect behind the cut, a line continuation, exactly 10 and 11 words. (2) `_REDIRECT_TARGET` and `_TEE_ARGUMENTS` against real `bash` with a stub `PATH` in `$S`: generate targets with capitals, `//`, `/./`, `..`, nested substitutions, `~`, braces, `>&`, `<>`, a descriptor number, and compare where bash writes with the verdict. The same for the readable path (`_names_working_dir`). (3) `protect_config.py` `is_new`: broken symlink, directory, unreadable parent, relative path, other letter case. (4) `dispatch.py` merge of two blocks and a fact request, for Bash, Edit and Monitor payloads. (5) State of 0.5.0 and 0.6.0 in parallel in one state directory: many processes, one lock, prune of files of the other version. (6) `hooks.json` command strings through `sh -c` from the scratch install (`$S/cfg/plugins/cache/...`), another cwd and a path with a space. |
| judy (UX, browser) | **unarmed** | No browser surface: `git ls-files` has no HTML, JS, TS, CSS or `package.json`, and there is no server. Deny-message usability is covered by walter. |
| wendy (release truth) | **armed** | The published release, minus the known rows. (1) The release body, the installed copy and the manifests agree with the tag (table above): do not repeat. Judge the fact that a new install takes master without a release: effect, owner (`claude-plugins`), and whether a document says it. (2) Each line of the 0.6.0 section against behaviour, v060 beside v050, first the lines that changed since `7c24371`: Monitor calls, the config text, nested substitutions, the cut git call, the narrowed push lines, the accepted losses. (3) Losses against 0.5.0 that the notes do not name. Candidates: redirects in an unreadable command (`git log --oneline 7c24371..v0.6.0 -- hooks`), and the "Dropped" list of review 1. (4) README, `rules/` and `skills/gateguard/SKILL.md` against 0.6.0, among them the update section: does it say that a running session keeps the old version, and that a project-scope record is not updated? (5) Does the text of the breaking change tell the user what to do? Never run `dev/bin/release`. |
| peggy (performance) | **armed** | Time `dispatch.py` with a Python loop over `subprocess.run`, v060 beside v050 and `old`, one Python, **without `-B`**, versions interleaved; read `uptime` before and after, because a loop of another project runs here. Changed first: (1) `_WORD_PART` with its nested parentheses and `_TEE_ARGUMENTS`: hostile and ordinary text of 10 KB to 1 MB with `>`, `tee`, `$(`, backticks and unclosed parentheses, on 3.10 and 3.13 too (review 1 saw 3.4 to 3.5 s for 300 KB on 3.10; the block is at 4 s). Find a plausible input that hits it. (2) `_CutGitCalls` on many `git $(a)` (343 ms against 206 in `old` at 50 KB: linear up to 1 MB?). (3) The base cost of a call: Monitor `ls` 27 to 37 ms and Bash `ls` 34 to 37 ms against 0.5.0; which import costs it? (4) The growth judge: make one scanner quadratic in a scratch copy, also for the `eval` chain and the many substitutions (not repeated since `5135187`), and check that the test fails. Then make one scanner 5 times slower but linear, and say what still catches it. |
| trudy (runtime security) | **armed** | The hooks are guardrails over untrusted command and file text. Python harness on stdin piping JSON to `$S/v060/hooks/dispatch.py`; payloads are data and are never executed. Changed first: (1) forms that 0.5.0 denied and 0.6.0 passes, by generation, for the redirect and commit guards in unreadable commands, minus the known rows. (2) Hide a target in the two folders from `_REDIRECT_TARGET`: `>` glued to a word, a descriptor, a brace, `${x}`, a fifth nested level, an unclosed `(`, `tee` behind options, a wrapper or a path. (3) `_CutGitCalls`: which short text before the subcommand drops or replaces the cut (stray `)`, comment, redirect, keyword, `git` twice)? (4) Trailers and subjects: a boilerplate `--trailer` in an unreadable command (other case, line break, `-c trailer.*`, quotes inside the name), and `$'...'` escapes (`\x`, `\u`, `\c`, octal, NUL) that change what git gets against what the check reads. (5) `Got:` repeats a subject raw: can the text pose as another message or an instruction in what the agent sees? Then wider: (6) fail-open on `RecursionError`, slow regex, lone surrogates, wrong types, closed streams. (7) gateguard state: symlinked lock or state file, `session_id` path, forged marks. No model turn: report `mocked`, except for harmless calls that her own session shows. |

## 3. Mocking strategy

- Claude Code host: mock it by piping hook-event JSON to `dispatch.py` and `nag_sweep_fix.py`, with a hand-written JSONL transcript in `$S` where gateguard needs one. Anything about host dispatch, matcher selection, `timeout`, `onFailure` or how a verdict is shown is `mocked`, never `verified`, unless the lane saw it on its own Bash call in this session. Edit, Write and Monitor on a host stay `mocked`: the lanes do not have these tools.
- GitHub Actions: no mock needed. The five jobs are green for the code of HEAD. A local run stands in only for a changed copy.
- An update from 0.5.0: mock it with 0.5.0 state files and `v060` code, and say so.
- Never push to a real remote. For git journeys use a bare repo under `$S`. For `gh` forms use the payload text only, never the command.

## 4. Authoring assignments

- Surface: `hooks/tests/`. Runner: the CI form through `uv` on 3.10 and 3.13, and `bash dev/bin/release-checks`. A change to `dispatch.py` also needs the 3.9 command.
- First candidates, if a lane finds a fault there: the gap groups that hand probes now reach. Pull request bodies in `test_prefer_tools.py`, redirect targets in `test_block_working_document_redirects.py`, cut git calls in `test_shell_git.py` and `test_shell_scan_coarse.py`.
- Also worth a durable test: a confirmed bypass, false denial, crash or fail-open, as a subprocess test in the matching `test_<hook>.py`; forms across several Bash guards in `test_bash_guard_forms.py`; slow inputs in `test_scan_time.py` with `assert_linear`, not a limit in seconds; state faults in `test_gateguard_state*.py`; dispatcher faults in `test_dispatch.py`; denial texts in `test_deny_first_line.py`; README claims in `test_readme.py`.
- The master authors on a branch after the lanes report. Specialists put the test in the finding's `fix` field only.

## 5. Pins and vetoes

Authorization: not asserted

## 6. Freshness stamp

- Recon date: 2026-12-28
- HEAD: a1ca0c680b4fce0f4a9fa59d6b1ae20ad49a7191
