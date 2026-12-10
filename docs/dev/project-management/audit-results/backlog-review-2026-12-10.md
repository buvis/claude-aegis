# Backlog review - claude-aegis - 2026-12-10

Verdict: NO-GO (10 Blocking open; 17 of 27 applied 2026-12-10, see "Decisions applied")

Mode: report-only (steps 1-7). No PRD was edited, moved or renamed. Repo state at review: `master`, 1 commit ahead of `origin/master`, HEAD `201c351`, installed aegis `0.4.1`.

Minimal path to GO: apply the in-place fixes below to 00004, 00008, 00010, 00012 (mechanical, no author input), decide the author questions for 00001, 00005, 00006, 00009, 00011, 00013, 00015, and hold or cut down 00003.

## Map

| # | PRD | template | lines | subsystems | depends on | verdict |
|---|-----|----------|-------|------------|------------|---------|
| 00001 | lead-deny-messages-with-recovery | none (ad hoc: Problem/Goal/Requirements/Acceptance) | 29 | prefer_tools, block_poll_loops, redirect hook, block_force_push, block_suppression_markers, gateguard messages | none stated; overlaps 00003, 00006, 00012 | FIX |
| 00003 | exempt-autopilot-loop-from-style-hooks | standard | 114 | prefer_tools, gateguard exemptions | none stated | HOLD |
| 00004 | close-gateguard-bash-bypasses | standard (frontmatter `rework_cap: 4`) | 157 | gateguard `_is_destructive`, `DESTRUCTIVE_BASH` | none | FIX |
| 00005 | add-ci-test-workflow | standard | 138 | `.github/workflows`, `hooks/tests/test_hooks_json.py`, README | none | FIX |
| 00006 | fix-prefer-tools-stream-false-positives | standard | 155 | prefer_tools, `rules/tools.md`, GitHub issue #1, `~/.claude/rules/tools.md` | 00003 (wording) | FIX |
| 00008 | block-invisible-unicode | standard | 148 | new hook, hooks.json, README | none | FIX |
| 00009 | add-hook-dry-run-disable-harness | standard (+ `### Non-Goals`) | 122 | new `hooks/lib/hook_flags.py`, five hooks, README | none | FIX |
| 00010 | guard-gateguard-transcript-parse | standard | 125 | gateguard `transcript_has_read_of`, `main` | none (mentions 00005) | FIX |
| 00011 | extract-shared-shell-parser | standard | 191 | new `hooks/shell_parse.py`, prefer_tools, block_force_push, redirect hook, gateguard | 00004, 00005 (stated); 00006 (inferred, unstated) | FIX |
| 00012 | exempt-docs-from-suppression-scan | standard | 134 | `_common`, gateguard import, block_suppression_markers, README | none | FIX |
| 00013 | consolidate-pretooluse-dispatcher | standard (+ `### Non-Goals`) | 198 | new `hooks/dispatch.py`, all eight hooks, hooks.json, release | 00009, 00011 (stated); 00005, 00008, 00015 (inferred) | FIX |
| 00015 | nag-sweep-fix-after-fix-commits | standard (RPG-style nested Acceptance) | 190 | new PostToolUse hook, hooks.json, release + install | agent-skills PRD 00002 (done, `/sweep-fix` exists) | FIX |

Inventory: `backlog/` holds 12 PRD files, all `NNNNN-{slug}-v{n}.md`; no stray file. `wip/` is empty. `done/` holds 00002 and 00014. `hold/` and `discovery/` do not exist. Sequence numbers are unique across all directories (gap at 00007 is the merge recorded in 00004).

## Findings

### Blocking

- [00001] A/B: The PRD follows no create-prd template. It has no `## Tasks` / Implementation Phases, no task line and no `Acceptance:` clause; the contracts are open ("where feasible", "the closest template", "a corpus of representative blocked commands (fixture list)" with no list; R2 "say so and allow" describes what `diff_added` in `hooks/block_suppression_markers.py` already does for an in-edit move). -> fails as: wrong-TDD lock-in. Fix: rewrite onto `assets/standard.md` (four capabilities: R1-R3 plus tests), give the exact line-1 template per hook and the fixture command list, one task line per hook with `Acceptance:`. Needs the author.
- [00001] D: R1 names `block_devlocal_redirects`; the hook was renamed in v0.4.0 (`hooks/block_working_document_redirects.py`), and Notes cite `buvis home dev/local/audit-results/...` (now `~/.claude/docs/dev/project-management/audit-results/2026-07-19-authoring-efficiency-audit.md`). R4 pins "the 227-test suite" (Metric rule). -> fails as: stall. Fix: rename to `block_working_document_redirects`, correct the Notes path, delete "the 227-test suite pins message shapes".
- [00003] D/H: Two of three features shipped. "Tmp Exemption" landed in `10bc962` (v0.2.2): `_WORKING_DOC_DIR_SEGMENTS` now holds `/tmp/`, `/var/folders/`, `/scratchpad/`. "Followable Suggestions" landed in `d82c515` and `514fa6f` (v0.3.1): `DENY` in `hooks/prefer_tools.py` already routes to `rg`. The PRD text "use Grep, or `rg` if Grep is unavailable in this session" puts the Grep tool back first, which v0.3.1 removed on purpose. -> fails as: goal reversal. Fix: hold the PRD, or cut it to the Loop Exemption feature only (delete Capability "Scratch-Aware Gateguard", Feature "Followable Suggestions", Success Metrics 3 and 4, Phase 0 task 2). Needs the author.
- [00003] B: Human or out-of-repo steps. Phase 1 "extract a sample (>=50) of 2026-06-09 in-loop blocked commands from transcripts" reads six-month-old transcripts outside the repo and records to an undefined "PRD audit log"; Feature Loop Exemption says "verify against current hook docs before coding"; Test Strategy says "decide and test explicitly" for the empty-string case; Phase 1 exit says "plugin version bumped per the release flow" (capsule: "agents never release"). -> fails as: unattended hang. Fix: replace the replay task with an in-repo fixture list of blocked commands; pin "empty string counts as set"; pin the `additionalContext` envelope as final; delete the version-bump clause. Needs the author.
- [00004] B: Success Metrics "gateguard statement coverage stays >= 80%" and Phase 2 Exit Criteria "with gateguard coverage >= 80%". The suite is `unittest` run through subprocesses (`hooks/tests/test_gateguard_fact_force.py` imports `subprocess`, never the hook), `pytest` and `pytest_cov` are not importable by `python3`, and `dev/bin/release-checks` runs `python3 -m unittest discover`. The number cannot be measured, so nobody can meet or confirm it. -> fails as: rework thrash. Fix: delete both coverage clauses; keep the named deny and allow tests as the gate.
- [00004] D (grounding script): `GATEGUARD_BASH_EXTRA_DESTRUCTIVE` is `unresolved` (lines 76, 129) and not declared new. -> fails as: wrong-TDD lock-in. Fix: add `- **New symbols**: ` + "`GATEGUARD_BASH_EXTRA_DESTRUCTIVE`" to Module `hooks/gateguard_fact_force.py`. (Rows `ec970f6`, `eval`, `switch` are tool noise: a real commit in `git log`, and two shell words.)
- [00005] B: Acceptance needs GitHub. Phase 1 "pushed branch shows 4 green matrix cells", Exit "First fully green workflow run on master", Phase 2 "badge renders", and Feature "Coverage threshold decision" takes "the coverage number from the first green CI run". The loop must push a workflow file (the agent PAT's `workflow` scope is unverified), wait for Actions and read the result. -> fails as: unattended hang. Fix: make acceptance local (`.github/workflows/test.yml` exists and contains `ubuntu-latest`, `macos-latest`, `"3.10"`, `"3.13"`, `--cov=hooks`; README carries the badge URL), and move "first green run" and the `--cov-fail-under` decision to a post-batch operator note. Needs the author (it takes the threshold feature out of the unattended scope).
- [00006] H: Feature "Followable grep message" Outputs: "Grep tool for file searches, `rg` for filtering a stream", and the Phase 1 acceptance "message test asserts both replacements are named". v0.3.1 (`514fa6f`) removed the Grep tool from every deny message because it is unregistered; `hooks/tests/test_prefer_tools.py:28` asserts that. -> fails as: goal reversal. Fix: change to "`rg <pattern> <path>` for files, `cmd | rg <pattern>` for streams"; acceptance asserts the message names `rg` for both and does not name the Grep tool.
- [00006] B: Phase 2 tasks 2 and 3. "Close GitHub issue #1" is a write to GitHub (issue is OPEN today). "Update the operator's GLOBAL rule `~/.claude/rules/tools.md` ... Commit via `git --git-dir=~/.buvis`" writes outside the repo (the unattended write fence denies it; a commit in the bare repo needs warrant and a human PIN). The quoted sentence "Don't pipe command output to `tail`/`head`/`grep` to trim it" is no longer in that file; its "Never pipe commands" rule now rests on permission matching. -> fails as: unattended hang. Fix: delete both tasks and the matching Exit Criteria and Success Metric; add them to a post-batch hand-off. Needs the author.
- [00008] B: Success Metrics "new hook statement coverage >= 80%" and Phase 1 Exit "new hook coverage >= 80%". Same cause as 00004: no coverage tool is available and the repo's tests run hooks as subprocesses. -> fails as: rework thrash. Fix: delete both clauses.
- [00008] D (grounding script): `find_violations` is `unresolved` (line 108). -> fails as: wrong-TDD lock-in. Fix: add `- **New symbols**: ` + "`find_violations`, `hooks/block_invisible_unicode.py`" to the Module block. (Rows `e3483fd`, `b068069` are ECC commits in another repo: not checkable here, no edit.)
- [00009] B/C: The `emit` contract reads more than one way. `hook_id` values are never given ("a stable `hook_id`"; the Problem Statement writes `block-suppression-markers` with hyphens, the files use underscores); `ctx` has no shape; decision `ask` maps to "the harness JSON / `exit 0`"; "Disabled ... exits 0 without running its logic" contradicts Feature "Decision gate", where the disabled check sits inside `emit()`, which a hook calls after its logic. -> fails as: wrong-TDD lock-in. Fix: pin `hook_id` = script stem (for example `prefer_tools`), `ctx = {"tool": str, "target": str}`, drop `ask`, and state where the disabled check runs (a `is_disabled(hook_id)` guard at the top of `main()`). Needs the author.
- [00009] D: The tree and the Problem Statement name `block_devlocal_redirects.py`; the file is `hooks/block_working_document_redirects.py` since v0.4.0. The grounding script also reports the new symbols `emit`, `is_dry_run`, `disabled_hooks`, `is_disabled`, `BUVIS_HOOK_DRY_RUN`, `BUVIS_DISABLED_HOOKS` as `unresolved`. -> fails as: stall. Fix: rename the file in both places; add a `New symbols:` line with those six names to Module `hook_flags`. (Rows `ECC_DRY_RUN`, `ECC_DISABLED_HOOKS`, `feedback_hooks_python_only`, `reference_hook_permission_decision`, `warden`, `minimal`, `standard`, `strict`, `hook_id`, `ctx` are external names or prose words: no edit.)
- [00010] D: Test Strategy "Happy path (regression)": "transcript contains `[\"Read\", \"/tmp/t.py\"]`; Edit payload targets `/tmp/t.py` -> Expected: exit 0, deny JSON". `/tmp/` is exempt since v0.2.2 (`_WORKING_DOC_DIR_SEGMENTS`), and `_eval_edit_write` returns before `transcript_has_read_of` runs. With that path the test passes on today's code and can never produce a deny, so the mandatory red run cannot happen. -> fails as: rework thrash. Fix: replace `/tmp/t.py` with `/x/y.py` (the path the Problem Statement uses) and add to the Phase 0 task: "the target path must not be under `/tmp/`, `/var/folders/` or a `scratchpad/` directory".
- [00011] D: Feature "block_devlocal_redirects migration", the tree and the Phase 1 task name `block_devlocal_redirects.py` and `test_block_devlocal_redirects.py`; both were renamed (`block_working_document_redirects`). The A7 fixtures `git commit -m "block > dev/local/"` and `echo x > "dev/local/y.md"` no longer match the hook's regex (`docs/dev/(?:project-management|tmp)/`), so "watch it fail red" cannot happen and the "stays blocked" case is already allowed. -> fails as: stall. Fix: rename both files everywhere; change the fixtures to `git commit -m "block > docs/dev/tmp/"` and `echo x > "docs/dev/tmp/y.md"`; change `block_devlocal_redirects.py:14` to `hooks/block_working_document_redirects.py:15`.
- [00011] B/C: Feature "Tokenizing": "`tokenize(command) -> list[str] | None` ... Callers treat None as not-analyzable and allow, matching today's block_force_push (:89-92) and gateguard (:107-108) stances." Two facts differ. `block_force_push` calls `shlex.split(command, comments=True)`; gateguard calls it without `comments`. On `ValueError` gateguard sets `tokens = []` and still runs `DESTRUCTIVE_BASH`; it does not allow. Built as written, `rm -rf "x` stops being gated while the PRD promises "Identical decisions to today". -> fails as: wrong-TDD lock-in. Fix: pin `tokenize(command: str, *, comments: bool = False) -> list[str] | None`; force_push passes `comments=True`; gateguard treats `None` as `[]` and still runs the regex.
- [00011] E: Collision with 00006, which runs first and is never named here. 00006 replaces `SEGMENT_RE.split` with "a private segment iterator yielding (separator, segment) pairs" and keeps `first_meaningful_token()`; 00011 deletes both for `split_segments(command) -> list[str]`, which cannot carry the `|` separator the stream rule needs. "every existing prefer_tools test green" is then unreachable. -> fails as: rework thrash. Fix: add `catchup: force` and change the contract to `split_segments(command) -> list[tuple[str, str]]` (separator, segment), with prefer_tools keeping its stream rule on top; or merge 00006 into 00011. Needs the author.
- [00011] B: Phase 2 Exit Criteria "Suite green in CI on the full matrix" needs a push and a GitHub Actions result. -> fails as: unattended hang. Fix: replace with "full `hooks/tests/` suite green locally".
- [00011] D (grounding script): six citations are `missing` because they are bare filenames with old line numbers, and nine new symbols are `unresolved`. -> fails as: stall. Fix: `gateguard_fact_force.py:54` -> `hooks/gateguard_fact_force.py:55`; `(:103-114)` -> `:104-115`; `(:106)` -> `:107`; `(:107-108)` -> `:108-109`; `(:54-64)` -> `:55-65`; prefix `hooks/` on `prefer_tools.py:48`, `:51`, `:84` and `block_force_push.py:19` (lines are still right); add `New symbols:` to Module `hooks/shell_parse.py` with `quoted_spans`, `strip_quoted`, `tokenize`, `split_segments`, `split_token_segments`, `first_binary`. (Rows `nohup`, `stdbuf`, `doas` are binary names: no edit.)
- [00012] D (grounding script): `gateguard_fact_force.py:133` (lines 7, 29) and `test_block_suppression_markers.py:22` (lines 104, 134) are `missing`; `WORKING_DOC_EXTENSIONS` is `unresolved`. The tuple is now at line 141 and its call site at 341. -> fails as: stall. Fix: `hooks/gateguard_fact_force.py:141`, call site `(:341)`, `hooks/tests/test_block_suppression_markers.py:21`; add `- **New symbols**: ` + "`WORKING_DOC_EXTENSIONS`" to Module `hooks/_common.py`. (Row `NOTES.TXT` is a fixture filename: no edit.)
- [00013] B: Phase 2 task "Release minor via `dev/bin/release minor` ... Acceptance: release published". The release script pulls and writes the sibling `claude-plugins` repo, tags and pushes; the capsule records "agents never release". A release mid-batch would also change the hooks that guard the rest of the batch. -> fails as: unattended hang. Fix: replace the task with "Add CHANGELOG `[Unreleased]` `### Changed` entry" and move the release to the operator after the batch; change Exit Criteria to the suite and the hooks.json assertion.
- [00013] B/C: Three contracts cannot hold as written. (1) hooks.json: Success Metrics say "exactly one command per PreToolUse matcher", the acceptance says `jq '[.hooks.PreToolUse[].hooks[]] | length` "returns 2 (one per matcher)", yet there are three matchers today (`Edit|Write|MultiEdit`, `Bash`, `Monitor`) and "the `Monitor` matcher folds into the dispatcher's routing table" does not say whether a Monitor registration stays. (2) "`__main__` becomes a thin `sys.exit(run(read_input()))` wrapper" with `run() -> tuple[int, str, str]`: `sys.exit` of a tuple prints it and exits 1. (3) "a per-check timeout" for an in-process callable has no mechanism. -> fails as: wrong-TDD lock-in. Fix: keep three matchers with one `dispatch.py` command each and make the jq result 3 (or name the merged matcher `Bash|Monitor` and keep 2); spell the wrapper as "write stdout and stderr, then `sys.exit(code)`"; name the timeout mechanism or drop the per-check timeout. Needs the author.
- [00013] E: Stale by construction when it runs. 00005 adds `hooks/tests/test_hooks_json.py`, whose rule 3 ("every hook script in `hooks/` appears in at least one matcher block") fails once only `dispatch.py` is registered, and that test file is not in this PRD's tree. 00008 adds a ninth check and 00015 a PostToolUse block, but the text says "eight check scripts" and "the nine command entries". The tree names `block_devlocal_redirects.py`. -> fails as: rework thrash. Fix: add `catchup: force`; rename the file; say "every script registered under PreToolUse" for "eight"; add `hooks/tests/test_hooks_json.py` to the tree with a task that moves its completeness rule onto `dispatch.ROUTES`.
- [00013] A (citation script): line 4 "Sibling PRD: home `00071-consolidate-hook-dispatchers-v1`" resolves to no file in this repo. -> fails as: stall. Fix: write it as "`~/.claude` repo PRD 00071 (done)" and append `link-ok:` to the line.
- [00015] B: The nag cannot reach the model as specified. Feature "Print one nag line": "One line on stderr ... exits 0 on every path". For PostToolUse, stderr reaches the model only on exit 2 (the source discovery doc says so at line 85: "exit 2 cannot block; stderr is fed to the model"); on exit 0 it is dropped. The PRD's own sibling 00003 notes the same rule for PreToolUse. The input is also unpinned ("the command string and its result"). Tests written from this text pass while the installed hook is inert. -> fails as: wrong-TDD lock-in. Fix: emit `{"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": "<nag line>"}}` on stdout with exit 0 (the pattern `~/.claude/hooks/check_skill_triggers.py` uses), or exit 2 with the line on stderr; pin the inputs as `tool_input.command` and `tool_response.stdout`. Needs the author (channel choice). The field name `tool_response.stdout` is not verified against live hook docs.
- [00015] B: Phase 2 "Release aegis and install it", with acceptance in `~/.claude/plugins/cache/...` and Exit Criteria "A real `fix:` commit made through the Bash tool prints the nag line once". Release is operator-only (capsule), `/plugin update` is an interactive command, and the cache path is outside the repo. -> fails as: unattended hang. Fix: delete Phase 2 from the PRD and record "release, `/plugin update aegis@buvis-plugins`, one live `fix:` commit" as the operator's post-batch step. Needs the author (the PRD insists a plugin PRD is not done until released).
- [00015] A (citation script): `Source: ~/.claude/dev/local/discovery/00151-sweep-fixes-across-repos.md` does not exist. -> fails as: stall. Fix: `~/.claude/docs/dev/project-management/discovery/00151-sweep-fixes-across-repos.md` (verified present).

### Non-blocking

- [all but 00004] A: No frontmatter, so no `default_model` / `model_tier_rationale` (create-prd step 5.6 decides one for every PRD). See the tuning table.
- [00003] C: Success Metrics "Interactive behavior (env unset) is byte-identical: same denials, same messages" contradicts the template change in the same PRD ("same message as today plus the `rg` fallback wording").
- [00004] C: Feature env knob says "Compile the var at the top of `_is_destructive`" and also "compile-once-per-process"; with the `bash -c` recursion the first form emits the invalid-regex warning twice, against "exactly one `[gateguard]` stderr warning". Fix: pin a module-level compile.
- [00004, 00006, 00008, 00010, 00011, 00012] B: Criteria name `python -m pytest hooks/tests/ -q`. The suite is `unittest`; `python3` cannot import pytest here, and 00015 uses `uv run --with pytest pytest`. Pick one command for all PRDs (`python3 -m unittest discover -s hooks/tests` works with no install).
- [00004, 00006, 00011, 00012] B (Gate rule): per-task or per-phase "full suite green" lines repeat the run the pipeline already makes once at the end.
- [00005] E: Rule 3 of `test_hooks_json.py` excludes only `_common.py` and `tests/`. 00011 adds `hooks/shell_parse.py` (a helper, never registered) and trips it. Fix: define a hook script as a `hooks/*.py` file with an `if __name__ == "__main__"` guard.
- [00005] D: "212 passing subprocess tests" is stale prose (Metric rule); delete the count.
- [00008] C: The registration task does not say where in the `Edit|Write|MultiEdit` block; the capsule invariant is "gateguard is LAST". Add "before `gateguard_fact_force.py`". "a manual pipe test" should read "a subprocess test". README says "Eight small Python scripts"; name the count update in the README task.
- [00009] A: `### Repository Structure (aegis repo)` changes the template heading (`check-plan` reads `### Repository Structure`); `### Non-Goals` is not a template heading (also in 00013). No CHANGELOG task although the env vars are a user-visible `feat`. Only five of eight hooks adopt `emit()`; `block_poll_loops`, `block_force_push` and gateguard keep `_common.block`, which leaves two exit patterns with no PRD to finish the move. `hooks/lib/` needs a `sys.path` change that `_common.py` (same directory) would not.
- [00010] D: Every line citation is stale by about 29 lines (`:339-381` is now `:368-410`, `:364` is `:393`, `main()` `:556-562` is `:595-601`). The text also anchors on code (`entry = json.loads(raw_line)`), so the planner can find it; update the numbers anyway. The bug itself is still present (code read, not executed).
- [00011] F: 191 lines, five hooks, seven task lines: at the edge of the split rule. The split seam is "module + prefer_tools" and "three other migrations".
- [00013] F: 198 lines; the single task "Add `run(payload)` to the eight checks" will plan to eight or more tasks from five task lines. Write one task line per check to stay under the plan-expansion ratio.
- [00015] A/C: Acceptance sits in a nested bullet, not inline `- Acceptance:`; `CHANGELOG.md` is edited by a task but is not in the tree (Path rule); README states "All eight run as PreToolUse hooks; nothing fires after the fact" and no task updates it.
- [meta] `docs/dev/project-management/meta/project-capsule.md` is dated 2026-06-09: it lists 00002 as in backlog, the old redirect hook name, "no tmp coverage yet" and a dirty tree. Catchup reads it and will pass stale facts to every PRD.

### Questions

- [00001 vs 00003] 00001 keeps denials in unattended sessions and makes them cheap ("One denial, one retry"); 00003 removes prefer_tools denials in the loop. The global rule text says aegis blocks these binaries "in every mode". Which stance is current? If 00003's loop exemption is still wanted, 00001 R1 loses most of its prefer_tools value.
- [00009] Should all eight hooks (nine after 00008) adopt `emit()`, or only the five named?
- [00011] Should 00006's stream rule be kept through the parser extraction, or should 00006 be folded into 00011?
- [00015] Which channel for the nag: `additionalContext` with exit 0, or stderr with exit 2?
- [00005] Is the agent allowed to push workflow files and read Actions results, or is CI verification an operator step?

## Reshapes

- 00003: HOLD, or cut to the Loop Exemption feature (two of three features shipped in v0.2.0-v0.3.1).
- Order (optional, no dependency forces it): run the two small safety fixes first (00010, 00012), then 00004, then the prefer_tools chain 00006 -> 00011, then 00008, 00009, 00015, and 00013 last. 00013 must stay last: it rewires every registration the earlier PRDs add.
- 00006 + 00011: merge candidate if the author answers the 00011 question with "fold".
- No split is required. 00011 and 00013 are at the size limit; see the sizing notes.

## Gaps

- No PRD refreshes the project capsule or the README rows that still say "surfaces the Grep/Glob/Read alternative" and "points to the `TaskOutput` tool".
- No owner for the post-batch release. 00003, 00013 and 00015 each ask the loop to release; the capsule makes that operator work. One hand-off step should cover the whole batch.
- Test runner split: `dev/bin/release-checks` runs `unittest`, most PRDs name pytest, and coverage thresholds have no tool. 00005 is the place to settle it (add a dev dependency file or keep unittest).
- 00009 leaves three hooks on the old exit path (half-migration); nothing finishes it.
- Closing GitHub issue #1 and aligning `~/.claude/rules/tools.md` after 00006 have no home once the tasks leave the PRD.
- Strategic: nothing beyond these. `/assess-evolution` is the tool if a roadmap check is wanted.

## End state after this batch

With every PRD fixed and done, aegis has one shell parser, one dispatcher process per gated call, a hooks.json integrity test, CI config, three closed gateguard bypass classes, a crash-proof gateguard entrypoint, a Unicode write guard, a doc exemption for the suppression scan, stream-aware head/tail, and a fix-commit nag. Still lacking: a release (operator), a verified CI run, a single exit pattern across hooks (00009 covers five of them), and current docs (capsule, README table).

## Frontmatter tuning

| PRD | suggestion | why |
|-----|------------|-----|
| 00010 | `default_model: sonnet`, `design: skip` | exact edits and tests given; two guards |
| 00012 | `default_model: sonnet`, `design: skip` | exact constant, exact gate expression |
| 00004 | `default_model: sonnet` | token rules given; additive tests; keep `rework_cap: 4` |
| 00008 | `default_model: sonnet` | blocked set and message format are exact |
| 00005 | `default_model: sonnet` | config plus one test module |
| 00006 | `default_model: opus` | invented predicate (head/tail flag-operand parser) |
| 00011 | `default_model: opus`, `catchup: force` | equivalence obligation across four hooks; follows 00006 |
| 00013 | `default_model: opus`, `catchup: force` | byte-identical parity, timeouts, runs after every other PRD |
| 00009 | `default_model: opus` | invented contract (`emit`) that 00013 builds on |
| 00015 | `default_model: sonnet` | small, once the channel is pinned |
| 00001, 00003 | decide after the rewrite | contracts are not final |

`lane` needs no override: every PRD names a hook path, so the classifier sends each to `full`.

## Checks run and not run

- Ran: `check_links.py` (2 findings, both in backlog), `ground_prd.py` (267 rows: 172 ok, 85 unresolved, 10 missing, 0 unverified), manual `rg` and file reads for lens D, `gh issue view 1` (OPEN), `git log`.
- Lens D ran inline for all 12 PRDs; the skill recommends parallel subagents above about 8 PRDs.
- Not verified: ECC commit hashes cited in 00004, 00008, 00009, 00013 (other repo); the "assessment 2026-07-08" items A1-A7 (no assessment file in this repo; A1, A2, A6 were confirmed by reading code, not by running it); PostToolUse output rules and the `tool_response.stdout` field name against live Claude Code docs; the `workflow` scope of the agent PAT; whether 2026-06-09 transcripts still exist; whether `python` and pytest resolve inside an autopilot session; the test suite was not run.
- Grounding rows judged tool noise are listed inline with each PRD's grounding finding.

## Decisions applied

Apply pass 2026-12-10: the 17 Blocking findings that need no author input. Each claim was checked against the PRD text and the repo before the edit. No PRD was moved, renamed, merged, split or held. 00003 (HOLD) and 00005 were not touched.

- [00001] D: applied. R1 names `block_working_document_redirects`; Notes path corrected (target file verified present); the "227-test suite" clause deleted.
- [00004] B: applied. Both coverage clauses deleted (`pytest_cov` is not importable; `dev/bin/release-checks` runs `unittest`).
- [00004] D: applied. `New symbols:` line added to Module `hooks/gateguard_fact_force.py`. Written as plain `- New symbols:`, not bold: `ground_prd.py` does not match `**New symbols**:` (same for 00008, 00009, 00011, 00012).
- [00006] H: applied. Success Metrics, Feature Outputs, and the Phase 1 task and acceptance now name `rg` for files and streams and do not name the Grep tool.
- [00008] B: applied. Both coverage clauses deleted.
- [00008] D: applied. `New symbols:` line added to Module `hooks/block_invisible_unicode.py`.
- [00009] D: applied. File renamed in the Problem Statement and the tree; `New symbols:` line added to Module `hook_flags`.
- [00010] D: applied. Test Strategy path is `/x/y.py`; the Phase 0 task bars `/tmp/`, `/var/folders/` and `scratchpad/` targets (`_WORKING_DOC_DIR_SEGMENTS` verified at `hooks/gateguard_fact_force.py:125-139`).
- [00011] D (rename and fixtures): applied. Both file names changed; fixtures use `docs/dev/tmp/` (verified against `REDIRECT_RE`, `hooks/block_working_document_redirects.py:15`); the quoted-target example in the feature text changed the same way.
- [00011] B/C: applied. `tokenize(command: str, *, comments: bool = False)` pinned; force_push passes `comments=True`; gateguard treats None as `[]` and still runs the regex (verified at `hooks/block_force_push.py:88` and `hooks/gateguard_fact_force.py:107-109`).
- [00011] B: applied. Phase 2 Exit Criteria is a local suite run.
- [00011] D (grounding script): applied. All citations corrected and `New symbols:` added. Three rows stay `missing` on line 7 (`hooks/prefer_tools.py:51`, `hooks/block_force_push.py:19`, `hooks/block_working_document_redirects.py:15`): the script wants a backticked symbol of that line in each cited line, and the line cites five places. The line numbers are correct (read with `rg`). Tool noise.
- [00012] D: applied. Citations are `hooks/gateguard_fact_force.py:141`, `(:341)`, `hooks/tests/test_block_suppression_markers.py:21`; `New symbols:` added to Module `hooks/_common.py`. Row `_common.WORKING_DOC_EXTENSIONS` (line 95, qualified form) stays `unresolved`: tool noise.
- [00013] B: applied. The release task is now a CHANGELOG task; Exit Criteria is the suite plus the hooks.json assertion; the Phase 2 goal no longer says "released". The label "hooks.json rewiring + release" in the Dependency Graph was left as is.
- [00013] E: applied. Frontmatter `catchup: force` added; file renamed in the Problem Statement and the tree; "eight" replaced in the feature, Phase 1 goal, task and exit criteria; `hooks/tests/test_hooks_json.py` added to the tree with a Phase 2 task that moves its completeness rule onto `dispatch.ROUTES`. Added `New symbols: ROUTES, dispatch.ROUTES` to Module `dispatch` so the new task adds no grounding row. "the nine command entries" and "six Bash checks" were left: they describe today's hooks.json.
- [00013] A: applied. Line now reads "`~/.claude` repo PRD 00071 (done)" with `link-ok:` (target verified present in that repo's `prds/done/`).
- [00015] A: applied. Source path corrected (target verified present).

Rejected: none. Deferred: none. Skipped: none (no fix targeted 00003).

Checks after the edits: `check_links.py` reports no finding under `prds/backlog/` (one finding remains in this report, line 58, which quotes the old 00015 path). `ground_prd.py`: every row named in an applied finding is gone except the three 00011 line-7 rows above. The rows the review judged tool noise remain.

Open Blocking (10, all need the author): 00001 A/B; 00003 D/H; 00003 B; 00005 B; 00006 B; 00009 B/C; 00011 E; 00013 B/C; 00015 B (channel); 00015 B (release phase).
