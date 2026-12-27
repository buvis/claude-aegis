# Project Capsule: claude-aegis

Generated: 2026-06-09 (refreshed 2026-12-25 for batch 202612251012, PRD 00023 catchup)

## Current state (2026-12-25, supersedes older lines below)

- Batch 202612251012: PRD 00023 (harden gateguard state) done; 00024-00030 in backlog/ (shell scanner, force-push and destructive guards by words, scan time bound, bash/edit guard coverage, messages and docs).
- PreToolUse checks run through `hooks/dispatch.py`; an internal hook error (also an `OSError` from state IO) blocks the call and names the check (since 0.5.0), it does not fail open.
- 00023 replaces the "unlocked state write" accepted limitation with an flock.
- Gates: `dev/bin/release-checks`; tests are `python3 -m unittest discover -s hooks/tests`.
- GitHub: release v0.5.0 (2026-12-22), 22 unreleased commits, no open issues or PRs. CI `test` green on the latest run (2026-12-24, Intel macOS runner); CodeQL green.
- Related context (topic "harden the gateguard state"): only self-hits and `prds/done/00010-guard-gateguard-transcript-parse-v1.md:1-2` (0.0159); portfolio gives nothing relevant. `engram status --scope portfolio` reports stale/dead rows (memory 20/1, prd 8/426, code 129/690). Three triage files fail harvest (missing frontmatter).

## Catchup for PRD 00025 (2026-12-25, latest)

- 00025 build: tasks 1-6 of 9 done (head 97ca1e4 plus loop-state commits); 7 (`git_calls`), 8 (guard rewrite), 9 (rule + changelog) pending. The pre-00025 blockers noted below (body after `))`/`]]`, `shell_scan.py` size) were tasks of this PRD.
- GitHub: v0.5.0 latest, 22 commits on origin since; no open issues or PRs; CodeQL green. Older `test` runs failed on 2026-12-22/23.
- Related context (topic "guard force push by words"): `prds/backlog/00026-...:1-7 — 0.0325` next consumer of the word parser; `prds/wip/00025-...:77-90 — 0.0164` the contract; portfolio: `claude-autopilot` hold PRD 00371 push guard — 0.0164 (unrelated mechanism). `engram status --scope portfolio`: stale/dead rows (prd 9/853, code 129/690).

## Catchup for PRD 00026 (2026-12-26, batch 202612261116, latest)

- 00023, 00024, 00025 and 00029 are in done/ or hold/ per the lifecycle dirs; backlog holds 00027, 00028, 00030. 00026 is in wip/ (design, plan, work to do).
- 00025 delivered `read_commands`, `invocations`, `git_calls`, `GitCall`, `is_forced_push`, `truncated`, `coarse` for 00026 to reuse. Its open mediums are review 9 R1-R15 (triage step 9 of the worktree plan).
- HEAD d24c534; no open issues or PRs; CodeQL green; latest release v0.5.0, 22 unreleased commits on origin.
- Related context (topic "Gate destructive commands by their words"): only self-hits in `prds/wip/00026-...:8-12` (0.0328); portfolio gives nothing relevant. `engram status --scope portfolio`: stale/dead rows (prd 12/535, code 188/690).

## Catchup for PRD 00027 (2026-12-26, batch 202612262039, latest)

- 00027 in wip/ (bound Bash scan time; design, plan, work to do). 00028 and 00030 in backlog/ wait on it. 00029 is in backlog/ with an approved design (non-blockers N1-N5 open).
- HEAD 80f47b2; no open issues or PRs; CodeQL green; latest release v0.5.0, 22 unreleased commits. `test` not checked on HEAD (`[skip ci]`, push is plan step 14).
- `read_commands`, `git_calls`, `invocations` live in the shell scanner modules (`shell_scan.py`, `shell_records.py`, `shell_parse.py`); gateguard already reads commands through them.
- Hooks fail closed on internal errors through `dispatch.py` (since 0.5.0); the "fail-open" invariant below covers only empty or malformed stdin.
- Related context (topic "Bound the scan time of a large command"): `prds/done/00024-...:34-35` 0.0161 (scanner contract); `hooks/tests/test_shell_scan_linear.py:1-27` 0.0159 (existing linear-time tests); portfolio `claude-warden/prds/done/00105-bound-script-scanner-regex-time-v1.md:44-50` 0.0159. `engram status --scope portfolio`: stale/dead rows (prd 13/567, code 166/690).

- Resume 2026-12-26 (batch 202612262039): HEAD 3e8afb5, task 1 done (compiled class in `block_invisible_unicode`), tasks 2-4 pending. No open issues or PRs; latest CodeQL green; v0.5.0 latest, 22 unreleased commits on origin. Related: `prds/backlog/00028-...:1-7` (0.033) depends on this; `engram status --scope portfolio`: stale/dead rows (prd 13/567, code 166/690).

## Catchup for PRD 00030 (2026-12-27, batch 202612271015, latest)

- 00027, 00028 and 00029 are in done/; 00030 (messages and documents) is the only PRD in wip/ or backlog/.
- HEAD 76e781b; no open issues or PRs; latest CodeQL green; v0.5.0 latest, 22 unreleased commits on origin, local master further ahead (push is plan step 17).
- Messages are pinned by `hooks/tests/test_deny_first_line.py`; hooks now fail closed via `dispatch.py` (the "fail-open" invariant below covers only empty or malformed stdin).
- Related context: engram index refreshed; no query beyond the PRD's own text was needed (P8 builds on 00023-00029).

- Resume 2026-12-27: task 1 of 7 done (187bf5f, nag_sweep_fix text and flags); tasks 2-7 pending. No open issues or PRs; latest CodeQL green; v0.5.0 latest.

## Key Invariants

- **Hooks are fail-open.** Every hook returns `{}`/allow on empty or malformed stdin (see `_common.read_input`, which now also returns `{}` on a TTY). A bad payload must never block a valid tool call; gateguard additionally fails open on malformed-but-valid-JSON payloads and state-dir IO errors.
- **Two signaling styles.** Seven hooks signal via exit code (0 = allow, 2 = block with reason on stderr, via `_common.block`/`allow`). gateguard uses the structured JSON envelope (`hookSpecificOutput.permissionDecision = deny`) and always exits 0. PRD 00003 will add a third shape: allow + `additionalContext` advisory (loop mode).
- **Stdlib only, Python 3.10+.** No third-party imports in any hook.
- **`${CLAUDE_PLUGIN_ROOT}` for hook paths in `hooks.json`; `Path.home()` for runtime state.** gateguard's state dir resolves via `Path.home()/.claude/cache/gateguard` (or `GATEGUARD_STATE_DIR`).
- **hooks.json ordering matters.** Cheap exit-code denies fire before the expensive JSON-envelope gate; gateguard is LAST in both the `Edit|Write|MultiEdit` and `Bash` matcher blocks.
- **gateguard is a speed bump, not a sandbox.** It forces facts before destructive actions; Warden owns command safety. Bypass-closing PRDs (00004) scope to verified shell-level forms only — no interpreter-payload (`python -c`) enumeration.
- **State-write concurrency is an accepted limitation** (documented in the gateguard module docstring): unlocked read-modify-write, atomic `os.replace`, lost marks self-heal.

## Architecture Decisions

- Each hook is a single self-contained script in `hooks/`, registered declaratively in `hooks/hooks.json`, with policy docs in `rules/` cited by error messages. Tests live in `hooks/tests/`, subprocess-based (no in-process import of the hook).
- `dev/bin/release` does SemVer bumps across `plugin.json`, `marketplace.json`, and the central marketplace. Version/tag/push are operator-manual; agents never release.
- `prefer_tools.py` splits commands on ALL separators (`|`, `;`, `&&`, `||`, `$(`, backtick) and judges each segment identically — it has no notion of "stream-fed segment", which is the root of issue #1 (PRD 00006 fixes this).
- gateguard's `_is_destructive` recurses into `<shell> -c` payloads via `_find_shell_c_payload`; quote-stripping happens only at the regex stage so `grep 'rm -rf'` stays allowed.

## Component Boundaries

- `hooks/_common.py` — shared `read_input` (TTY-aware) /`allow`/`block`. All eight hooks import it; gateguard imports only `read_input`.
- `hooks/hooks.json` — single registration source. Three matcher blocks: `Edit|Write|MultiEdit` (protect_config, block_suppression_markers, gateguard), `Bash` (validate_commit_msg, block_devlocal_redirects, prefer_tools, block_poll_loops, block_force_push, gateguard), `Monitor` (block_poll_loops). No test guards this file's integrity yet (PRD 00005 adds one — the 0.1.2 loader bug class).
- `skills/gateguard/SKILL.md` — aegis's first bundled skill; explains how to answer a `[Fact-Forcing Gate]` deny.
- gateguard exemptions: `_WORKING_DOC_DIR_SEGMENTS` (dev/local, ~/.claude/{plans,projects,scratch,sessions,cache}, prds/{backlog,wip,done}) via `is_working_doc_path()` — segment-substring based, does NOT resolve paths. No tmp coverage yet (PRD 00003 adds prefix-based tmp exemption).

## Active Work

### Batch 202612271015 (current)

- [x] 00030-correct-messages-and-documents-v1 (1 cycle)

Observations: 00028 and 00029 moved to done/ before this batch (their lines below are old). `backlog/`, `wip/` and `hold/` are empty. Push of master is plan step 17.

### Batch 202612262039

Triaged 2026-12-27: `reviews/202612262039-triage.md`. The stubs 00031-00037 are closed.

- [x] 00027-bound-bash-scan-time-v1 (2 cycles)
- [ ] 00028-widen-bash-guard-coverage-v1 (hold/; code on master; the triage fixes wait for a review)
- [ ] 00029-widen-edit-guard-coverage-v1 (hold/; code on master; the triage fixes wait for a review)
- [ ] 00030-correct-messages-and-documents-v1 (backlog/; waits for 00028 and 00029 in done/)

Observations: `autopilot verify` cannot parse unittest counts (exit 3 on a green suite).

### Batch 202612251012

- [x] 00023-harden-gateguard-state-v1 (2 cycles)
- [x] 00024-add-linear-shell-scanner-v1 (2 cycles; 1 high, 1 medium, 1 low deferred at the rework cap; hold stub 00031)
- [ ] 00025-guard-force-push-by-words-v1 (stalled cap_regression, hold/; code on master)
- [ ] 00026-gate-destructive-commands-by-words-v1 (skipped: eligibility needs 00025 in done/)
- [ ] 00027-bound-bash-scan-time-v1 (skipped: eligibility)
- [ ] 00028-widen-bash-guard-coverage-v1 (skipped: eligibility)
- [ ] 00029-widen-edit-guard-coverage-v1 (wip)
- [ ] 00030-correct-messages-and-documents-v1

Observations: the Python 3.10 test fixes of 00023 did not run on 3.10 locally (3.10 `Path.unlink` bypasses a patched `os.unlink`; patch `Path.unlink`), so CI is the check. `gateguard_fact_force.py` is over the 800-line limit (deferred). Carl is unavailable this batch (gemini-3.8-flash rejected). Before PRD 00025 moves a check to `scan_commands`: fix the deferred high finding (`then`/`do` right after `))` or `]]` hides the body, stub 00031) and split `hooks/shell_scan.py` (798 of 800 lines).

### Batch 202612141530

- [x] 00008-block-invisible-unicode-v1 (1 cycle)
- [x] 00010-guard-gateguard-transcript-parse-v1 (1 cycle)
- [x] 00012-exempt-docs-from-suppression-scan-v1 (1 cycle)
- [x] 00013-consolidate-pretooluse-dispatcher-v1 (1 cycle)
- [ ] 00011-extract-shared-shell-parser-v1 (stalled, cap_regression at rework cap cycle 2; moved to hold/ — minted triage stubs 00016/00017/00018)

Observations: PRD 00010's line references were stale after the 00004 gateguard merge - `transcript_has_read_of` sits at `hooks/gateguard_fact_force.py:584-626` (PRD said :339-381) and `main()` at :811-817 (PRD said :556-562). 00010 converged in cycle 1 (zero CRITICAL/HIGH); the cycle-1 tail sweep (tasks 5-7) auto-fixed three medium findings: a residual non-dict `message`/`input` crash path in `transcript_has_read_of`, duplicated `TestMainFailOpen` test helpers, and a wholesale overwrite of `assumptions.md` that had dropped PRD 00008's history (restored, PRD 00010 appended under its own heading). One 🟡 deferred: `gateguard_fact_force.py` is now ~824 lines, over the 800-line file limit, split out of scope for this PRD. Carl (Gemini reviewer) was unavailable this cycle (copilot monthly quota exceeded) but not latched (not exit 4). 00008 converged in 1 cycle (7/7 tasks); rework tasks 6-7 were a tail sweep after cycle-1 review. A pre-existing deferred-JSON `assumed-ambiguity` record for 00008 lacked a `resolved` block, which made `autopilot render report`'s reconciliation guard fail loud (exit 12) even though the assumption was already acted on and mirrored in `state.autonomous_decisions`; fixed by adding a `resolved` reason to that record. 00012 converged in cycle 1 (zero CRITICAL/HIGH); the cycle-1 tail sweep (tasks 6-7) auto-fixed two medium findings: gateguard's redundant private-alias line (replaced with the contracted aliased import) and another wholesale overwrite of `assumptions.md` (restored and the PRD 00012 section appended). Carl was out on monthly quota again (one-off, not batch-latched); Eve did not run. 00013 (consolidate-pretooluse-dispatcher) converged in cycle 1 after a tail sweep (tasks 16-19) fixed findings on the micro lane; one 🟡 deferred (`hooks/dispatch.py:47` subprocess fallback has no per-check timeout — PRD and task-2 contract disagree, code follows the PRD, no behavior change made). During task 3 an unidentified foreign rewrite of `hooks/dispatch.py` appeared mid-build and was reverted via `git checkout` before continuing. A pre-existing deferred-JSON `micro-lane-overrun-kept` record for task 18 lacked a `resolved` block, tripping the same `render report` reconciliation guard as 00008's — fixed by adding a `resolved` reason (the kept 41-line overrun was already verified and committed). Hand triage of batch 202612141530 on 2026-12-14 (`reviews/202612141530-triage.md`): 00011 is in `done/`, the triage stubs 00016-00018 are removed, `hold/` is empty; new intake item 00022 (wrapper value flags in `shell_parse.py`). The two QA reports of 2026-12-14 have a disposition for each finding in `reviews/agoge-2026-12-14-triage.md`: eight groups of work in intake item 00023, and three decisions that wait for the owner (A2, B1, B5).

### Batch 202612131348 (closed)
- [x] 00001-lead-deny-messages-with-recovery-v1 (1 cycle)
- [x] 00004-close-gateguard-bash-bypasses-v1 (4 cycles)
- [x] 00005-add-ci-test-workflow-v1 (1 cycle)
- [x] 00009-add-hook-dry-run-disable-harness-v1 (1 cycle — shared `hooks/lib/hook_flags.py` dry-run/disable harness for Python hooks, adopted by 5 existing hooks; tail swept 2 medium findings into tasks 9/10)
- [ ] 00003-exempt-autopilot-loop-from-style-hooks-v1 (stalled, cap_regression; moved to hold/ for attended resume — see deferred JSON)
- [ ] 00006-fix-prefer-tools-stream-false-positives-v1 (stalled, cap_regression on cycle-2 rework; moved to hold/ — redirect-token regression needs a human fix; minted 00019 + 00020 triage stubs)
- [ ] 00008-block-invisible-unicode-v1 (stalled, plan_expansion module_drift 3 > 1 — README.md/CHANGELOG.md root-level edits don't map to the PRD's Repository Structure tree groupings; moved to hold/, design doc already written and reviewed, split note at autopilot/split-notes/)
- [ ] 00010-guard-gateguard-transcript-parse-v1 (stalled, plan_expansion module_drift 3 > 1 — PRD's Repository Structure tree wraps every path in a leading `claude-aegis/` segment, so task files' repo-relative paths read as unlisted modules; moved to hold/, design doc already written and reviewed)
- [ ] 00011-extract-shared-shell-parser-v1 (stalled, plan_expansion module_drift 3 > 1 — PRD's Repository Structure tree wraps every path in a leading `claude-aegis/` segment, so task files' repo-relative paths read as unlisted modules; moved to hold/, design doc already written and reviewed)
- [ ] 00012-exempt-docs-from-suppression-scan-v1 (stalled, plan_expansion module_drift 3 > 1 — PRD's Repository Structure tree wraps every path in a leading `claude-aegis/` segment, so task files' repo-relative paths read as unlisted modules; moved to hold/, design doc already written and reviewed)
- [ ] 00013-consolidate-pretooluse-dispatcher-v1 (backlog)
- [x] 00015-nag-sweep-fix-after-fix-commits-v1 (2 cycles)
- [ ] 00016-triage-r1-4b4b188-v1 (hold, triage stub)
- [ ] 00017-triage-r1-self-entercontext-needs-python-3-11-o-v1 (hold, triage stub)
- [ ] 00018-triage-a-quoted-operand-containing-only-a-newli-v1 (hold, triage stub)
- [ ] 00019-triage-r2-d4c0054-v1 (hold, triage stub)
- [ ] 00020-triage-r2-the-output-redirect-skip-in-is-stream-v1 (hold, triage stub)

Observations: moved the existing recovery-step text to line 1 of the deny message in `prefer_tools.py`, `block_poll_loops.py`, `block_working_document_redirects.py`, `block_force_push.py`, and added an unattended closing line to gateguard's (now `gateguard_fact_force.py`) six deny texts. Message-text-only change; no verdict logic changes. New test file `hooks/tests/test_deny_first_line.py` pins line 1 via 14 subprocess fixtures. Review converged cycle 1 with no CRITICAL/HIGH findings.
- Issue #1 (prefer_tools false-positives on piped tail/head) is still open upstream, out of scope.
- PRD 00003: add a third hook-signaling shape (allow + `additionalContext` advisory) to `prefer_tools.py`, gated on `_AUTOPILOT_LOOP` presence (empty string counts as set). gateguard stays fully active in loop mode — no exemption there. New `hooks/tests/test_loop_fixtures.py` with 14 subprocess fixtures (11 prefer_tools rows expected to flip to allow+advisory under the env, 3 gateguard rows expected to keep denying).
- PRD 00004 (close-gateguard-bash-bypasses, 4 cycles): closed git-checkout/switch, eval-recursion, and quote/newline-splitting bash bypasses in `gateguard_fact_force.py`'s `_is_destructive`. Rework cap (4) reached cycle 4 with one unresolved HIGH (a quoted-newline-only operand still ends the git segment early, missing a trailing discard flag) plus 2 MEDIUM findings deferred to batch end (backslash-escape handling in `_split_newlines_quote_aware`; design doc staleness). All 3 cap-overflow findings plus 3 earlier review-close deferrals (eval recursion bound, checkout/switch denial inconsistency, duplicate test collection) are recorded in the batch deferred JSON and minted a hold-triage stub (`00018-triage-a-quoted-operand-containing-only-a-newli-v1.md`) for the HIGH.

## Related context

Topic queried: "Consolidate PreToolUse hooks into a single dispatcher" (2026-12-14, after `engram index`).

Repo scope (all self-referential — no prior art to reuse):
- `prds/wip/00013-...:5-15` — 0.0164 — the PRD's own summary.
- `prds/wip/00013-...:55-64` — 0.0161 — its "Feature: PreToolUse dispatcher" section.
- `hooks/dispatch.py:1-34` — 0.0159 — the module this PRD itself created (task 1).
- `hooks/tests/test_dispatch.py:1-34` — 0.0156 — its test file (task 1).

Portfolio scope: identical five hits, all inside this repo. No prior-work signal elsewhere in the portfolio for the dispatcher pattern.

Review files harvested this run: 26 upserted; `202612131348-triage.md` still `parse_failed` (missing frontmatter, pre-existing).

## GitHub State

- Repo `buvis/claude-aegis`, branch `master`. Latest release v0.4.1. CodeQL green on master (2026-12-13, 2026-12-11). No open PRs.
- 1 open issue: **#1** prefer_tools piped tail/head false positive (unrelated to PRD 00008).

## Project Health

- CI (CodeQL) green on master. No stale PRs. Hook test suite is subprocess-based under `hooks/tests/`.

## Project Memories

(none on file)
