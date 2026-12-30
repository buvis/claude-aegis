# Worktree plan: claude-aegis, master

Scope: all work on aegis that runs on master

Follow-ups of the backlog review of 2026-12-10. Report: `docs/dev/project-management/audit-results/backlog-review-2026-12-10.md`.

1. Run the batch: the 12 PRDs in `prds/backlog/` DONE 2026-12-14.
   Ran 2026-12-13 13:47 to 23:54 (batch 202612131348). Report: `autopilot/reports/202612131348-report.md`.
   Result: 00001, 00004, 00005, 00009 and 00015 are done. 00003 and 00006 stalled at the rework cap with their code on master. 00008, 00010, 00011, 00012 and 00013 stalled at the plan gate and were not built.
   Triage on 2026-12-14, by hand: `reviews/202612131348-triage.md`. 00003 and 00006 are in `prds/done/`. The five PRDs that were not built are back in `prds/backlog/` with a repo-relative tree.
2. Do the checks after the batch DONE 2026-12-24.
   Master was pushed on 2026-12-16 22:45 (not by the session that wrote this plan), before the three decisions of step 4. Origin had `b860d27` then.
   - [x] PRD 00005: push master with `.github/workflows/test.yml`. Done on 2026-12-16.
   - [x] PRD 00005: a `test` run is green in all four matrix cells: run 49998268154 (`7b44150`, 2026-12-17), with the coverage threshold. The first run 49912585784 (`b860d27`) had three green cells; `macos-latest, 3.13` was cancelled after 15 minutes with no step, so it had no runner.
   - [x] The first run of the lint workflow: not applicable. `.github/workflows/` holds `test.yml` only.
   - [x] Coverage, measured 2026-12-17 on Python 3.13: the total in the log is 94%, so `--cov-fail-under=80` is in the workflow. The total includes the test files. The hook code alone is at 77%: `gateguard_fact_force.py` 61%, `nag_sweep_fix.py` 68%, `block_working_document_redirects.py` 75%, `protect_config.py` 78%. Part of the gap is code that only a subprocess test runs, which the measure does not see.
   - [x] README badge: it is there and it shows the `test` workflow.
   - [x] PRD 00006: GitHub issue #1 is closed (2026-12-17) with a link to `80603bf`.
   - [x] The person: a new session, then one live `fix:` commit to see the nag line (PRD 00015). If each call is blocked in the new session, disable the plugin with `/plugin`.
     Seen on 2026-12-24 at 12:05 UTC in a live session with 0.5.0, in another repo: after a `fix:` commit the agent got "Commit <sha> looks like a fix. Consider running /sweep-fix <sha>." The calls of that session were not blocked.
     0.5.0 is installed at user scope since 2026-12-22 21:50 CET (`installed_plugins.json`). A session that started before the update still runs 0.4.1.
     `installed_plugins.json` also holds project-scope records for `~/git/src/github.com/buvis/home`: aegis 0.4.1 and strunk 0.2.0 (user scope: 0.5.0 and 0.3.0; read 2026-12-22 22:27 CET). Not checked: which version a session in that project loads. To update a record, run `claude plugin update aegis@buvis-plugins --scope project` in that folder, and the same for `strunk@buvis-plugins`.
   - [x] PRD 00006: align `~/.claude/rules/tools.md` with the stream rule. Done on 2026-12-23.
     One sentence says that a stream trim (`cmd | head`, `cmd | tail` with no file argument, `cmd | rg`) passes aegis 0.5.0, and that the "never pipe" rule stays. A probe of the installed 0.5.0 showed the same.
     The owner approved the two warrant requests. Dotfiles commit `864433f8` holds that file only; the remote `master` is at that commit (read 2026-12-23).
   - [x] The newest `test` run on master is green in all four cells. Done on 2026-12-24 with an Intel macOS runner.
     Each of the six `test` runs of 2026-12-22, and the run of 2026-12-23 08:52 CET, lost a macOS cell on its first attempt: the job got no runner and no step, and GitHub cancelled it after 15 to 22 minutes. No test failed. The run then shows as failed in the badge.
     Cause, read 2026-12-23 from the annotations of one cancelled job (158406244617, run 51280356802): `The job was not acquired by Runner of type hosted even after multiple attempts`, with the GitHub notice `Due to capacity constraints, jobs targeting macOS arm64 runners may experience longer queue times.` The cause is runner capacity at GitHub, not this repo. In that run the other macOS job waited 4 minutes for a runner and then passed in 72 seconds.
     The owner started run 51280356802 (`562029e`) again on 2026-12-23 12:21 CET. GitHub cancelled its `macos-latest, 3.10` job after 15 minutes again, with the same annotation.
     GitHub tracks the problem in issue 15291 of `actions/runner-images` (open since 2026-11-10, read 2026-12-24). The maintainer says there: an arm64 macOS machine is assigned but does not come online, a rerun does not reliably help, and there is no date for a fix.
     Change of 2026-12-24 (`04b50b1`, chosen by a Claude session; the owner can reverse it): the macOS cells run on `macos-26-intel`. That is the macOS version of `macos-latest`, on Intel hardware.
     Options compared: (1) the Intel runner; (2) a second workflow that starts a cancelled job again, up to a limit; (3) more reruns by hand. Option 1 was chosen: it got a runner at once. Option 2 adds a workflow with write access to Actions, and the maintainer says that a rerun does not reliably help. Option 3 keeps the badge red.
     Run 51560281936 on that commit is green in all four cells, in 6 minutes. It holds the gateguard fix `e7a39e6`. The plan commits after it have `[skip ci]` in their message, so that run stays the newest.
     Cost: CI no longer tests on arm64 macOS, which is the hardware of the owner. The release checks run there before each release. Go back to `macos-latest` when issue 15291 is closed; a comment in `.github/workflows/test.yml` says so.
3. Release aegis DONE 2026-12-22.
   Released v0.5.0 on 2026-12-22: release commit `04eedde`, tag `v0.5.0`, central marketplace `6cdf6f6`, GitHub Release published. The `test` workflow was green in all four cells on `f5f8e38` (run 50752790800).
   After the release GitHub cancelled macOS cells that got no runner in 15 minutes: `macos-latest, 3.10` on `04eedde` (run 51162370542) and the two macOS cells on `dbd04b9` (run 51162575916). No test failed, and the other cells were green. Such a run shows as failed in the badge. The agent token cannot rerun a job: the person reruns the cancelled jobs, or the next push starts a new run.
   Run 51165976070 (`4b4c74c`, which holds the release commit) lost its `macos-latest, 3.10` cell the same way. The person started it again on 2026-12-22: the second attempt is green in all four cells.
   Precondition: steps 2 and 4 are done.
   The plugin manifests and the aegis entry in the central marketplace name nine checks since 2026-12-21 (`c8cb279`, claude-plugins `976da14`).
4. Decide the three QA findings that are against PRD text: A2, B1 and B5 DONE 2026-12-21.
   The owner decided the three on 2026-12-20. Record: `reviews/agoge-2026-12-14-triage.md`, section "Decisions of the owner".
   A2: `prefer_tools.py` denies a bash reader in a loop session too (`9e8819c`). B1: a watchdog process blocks the call at 4 s, and the hook entries set `onFailure: block`. B5: a failed check blocks the call and names itself (B1 and B5: `4bd1f11`).
   Two independent reviews read the work. Their findings and the dispositions are in the same record.
5. Run the second batch: PRDs 00008, 00010, 00011, 00012 and 00013 DONE 2026-12-14.
   00013 depends on 00011 and runs last. Do not commit in this checkout while the loop runs.
   Ran 2026-12-14 09:57 to 16:14 (batch 202612141530). Report: `autopilot/reports/202612141530-report.md`.
   Result: 00008, 00010, 00012 and 00013 are done. 00011 stalled at the rework cap with its code on master.
6. Triage the deferred findings of the second batch DONE 2026-12-14.
   Done by hand on 2026-12-14: `reviews/202612141530-triage.md`. 00011 is in `prds/done/`. `prds/hold/` is empty. An independent reviewer read the fixes; its nine findings are in the record.
   Master is 283 commits ahead of origin (measured 2026-12-14 17:39 CET). Nothing is pushed.
7. Make PRDs from intake 00023 (eight groups of QA findings), with intake 00021 and 00022 DONE 2026-12-24.
   Build order: the table in `intake/processed/00023-qa-round-2026-12-14/idea.md`. Candidate 3 is closed by decision A2, so seven candidates stay.
   - [x] Discovery document for the three intake items: `intake/new/00023-qa-round-2026-12-14/discovery.md` (2026-12-24). It plans eight PRDs, P1 to P8, because candidate 7 is split in two.
   - [x] The person: review it with `/review-discovery-doc 00023`. Done on 2026-12-24: 13 findings, 5 of them blocking, all resolved in the document (log entry Q8).
   - [x] Write the eight PRDs with `/create-prd 00023`. The first PRD takes the number 00023, the others take new numbers. Then move the three intake items to `intake/processed/`.
     Done on 2026-12-24 (`62348db`): PRDs 00023 to 00030 are P1 to P8 in this order. The three intake items are in `intake/processed/`. The grounding gate passes on all eight. The choices made while writing are in log entry Q9 of the discovery document.
8. Run PRDs 00023 to 00030 as one batch DONE 2026-12-25.
   Why: they close the open findings of the QA round of 2026-12-14. No PRD needs a person.
   The backlog review of 2026-12-25 gives GO: `audit-results/backlog-review-2026-12-25.md`.
   An agent made some choices in these PRDs, not the owner: log entries Q2 to Q7 and Q9 in `intake/processed/00023-qa-round-2026-12-14/discovery.md`. To reverse one, change its PRD before the start.
   Do: start `autoclaude` in this checkout. Do not commit here while the loop runs.
   Check: the loop has ended, and `prds/backlog/` is empty or the report names why a PRD stayed. Step 10 handles a stalled PRD, step 19 checks CI.
   Order: the PRDs run in number order. 00025 to 00028 each wait for the PRD before them, and 00030 waits for 00028 and 00029 (frontmatter `eligibility`). If 00024 stalls, only 00023 and 00029 can run.
9. Run the rest of the batch: PRDs 00026, 00027 and 00028 DONE 2026-12-26.
   Why: they waited for PRD 00025, which is done since 2026-12-26 (`7b7d4fb`). Step 8 ended without them.
   Do: start `autoclaude` in this checkout. Do not commit here while the loop runs.
   Check: the loop has ended, and the three PRDs are in `prds/done/` or the report names why one stayed.
   Order: 00030 cannot run in this batch. It also waits for 00029, which is in `prds/hold/`: step 10 decides on it.
   Ran as batch 202612261116. Report: `autopilot/reports/202612261116-report.md`.
   Result: 00026 stalled at the rework cap with its code on master. 00027, 00028 and 00030 did not run, because they wait for it.
10. Triage the batch of step 9 and its QA report DONE 2026-12-26.
   Why: the two earlier batches each needed this by hand (steps 1 and 6), and a stalled PRD left its code on master each time. The loop also runs agoge when the backlog is empty (`autopilot/wrapper.log`, end of the second batch).
   Do: read the batch report in `autopilot/reports/`, the new file in `autopilot/deferred/` and the new report in `audit-results/`. Give each deferred item and each finding a disposition in `reviews/<batch>-triage.md`. Fix, or write an intake item.
   Check: `prds/hold/` and `prds/wip/` are empty. The new QA report repeats no finding of intake 00023, or the triage says why.
   Record: `reviews/202612261116-triage.md`. The batch made no QA report, so the record covers `audit-results/agoge-2026-12-25.md`.
   Result: the stubs 00031 to 00042 are closed with evidence. `prds/hold/` keeps 00026 and 00029 until step 12.
11. Review 66c101a, then move PRD 00025 to done DONE 2026-12-26.
   Why: the review of 2026-12-26 ended with one fix that no reviewer read. Record: `reviews/00025-guard-force-push-by-words-v1-review-7.md`.
   Do: run `/autopilot:review-work-completion` on PRD 00025 with `--since 8d034d9`. No critical or high: `git mv` the PRD to `prds/done/`.
   Open mediums for the triage of step 10: review 7, R2 to R13. R2 and R13 allow a push that the guard before the PRD denied.
   Reviewed on 2026-12-26: `reviews/00025-guard-force-push-by-words-v1-review-8.md`. The fix `66c101a` works, but one high finding stays (R1), so the PRD stays in `prds/hold/` and this step stays open.
   R1 is older than the PRD: every version of the guard allows these commands. It was not fixed, by instruction of the owner.
   Design 1 of that record is built (2026-12-26): a coarse text is not cut into segments. An agent chose it, not the owner; the owner can reverse it. See "Decision" in the record.
   Reviewed on 2026-12-26: `reviews/00025-guard-force-push-by-words-v1-review-9.md`. No critical or high finding, so the PRD is in `prds/done/`.
   For the triage of step 10: review 9, R1 to R15. R2, R3 and R4 allow a contrived force push that `a19a696` denied. R1 is new false denials.
12. Review the triage fixes, then release PRDs 00026 and 00029 from hold DONE 2026-12-26.
   Why: the session of step 10 wrote these changes and did not review them. Use a fresh session.
   Do: run `/autopilot:review-work-completion` on PRD 00026 with `--since 21581c6`. Code to read: `e820a7a` (gateguard), `ceac3f6` (dispatcher) and `c45b469` (`eval`).
   No critical or high: `git mv` PRD 00026 to `prds/done/`.
   Do: review `deac2ac`, the design change of PRD 00029. No blocker: `git mv` PRD 00029 to `prds/backlog/`.
   - [x] Part 1, 2026-12-26: `reviews/00026-gate-destructive-commands-by-words-v1-review-3.md`. No critical or high finding, so PRD 00026 is in `prds/done/`.
   - [x] Part 2, 2026-12-26: the design of PRD 00029 is approved, so the PRD is in `prds/backlog/`. Record: the review log of `designs/00029-widen-edit-guard-coverage-v1-design.md`, dispatches 4 and 5.
     Dispatch 4 found two blockers. An agent, not the owner, adopted the rule that closes them. Dispatch 5 found no blocker and five non-blockers, which are open in the log (N1 to N5).
13. Run the rest of the batch: PRDs 00027, 00028, 00029 and 00030 DONE 2026-12-27.
   Why: 00027 waits for 00026 in `prds/done/`, 00028 for 00027, and 00030 for 00028 and 00029.
   Do: start `autoclaude` in this checkout. Do not commit here while the loop runs.
   Check: the loop has ended, and the four PRDs are in `prds/done/` or the report names why one stayed. Then triage the batch as in step 10.
14. Triage batch 202612262039: PRDs 00028 and 00029 in hold, 00030 not run, stubs 00031-00037 DONE 2026-12-27.
   Ran as batch 202612262039. Report: `autopilot/reports/202612262039-report.md`.
   Result: 00027 is done. 00028 and 00029 stalled at the rework cap with their code on local master.
   00030 did not run: it waits for 00028 and 00029 in `prds/done/`.
   Do: as step 10. Read `autopilot/deferred/202612262039-deferred.json`. Use a fresh session.
   Record: `reviews/202612262039-triage.md`. The QA run of the batch was stopped (rc 143, empty log) and not repeated: batch 202612271015 made the next QA report.
   Result: the stubs 00031 to 00037 are closed. The fixes are `2787f63`, `4091e1b`, `d59a122` and `790a7f3`. `prds/hold/` keeps 00028 and 00029 until step 15.
15. Review the triage fixes, then move PRDs 00028 and 00029 to done DONE 2026-12-27.
   Why: the session of step 14 wrote these changes and did not review them. Use a fresh session.
   Do: run `/autopilot:review-work-completion` on PRD 00028 with `--since bff46edb32336e91c072b1e2f37a02965695649a`. Code to read: `2787f63` (prefer-tools and the scanner), `4091e1b` (commit check) and `790a7f3` (poll loops).
   Do: run the same command on PRD 00029, with the same base. Code to read: `d59a122` (marker check).
   Read first: `reviews/202612262039-triage.md`. It names what each new rule gives up.
   Judge this point: `2787f63` lets a reader in a double-quoted substitution pass, against the literal words "for each command" of PRD 00028.
   No critical or high: `git mv` the PRD to `prds/done/`. A high in a pattern that failed before: do not add a case to it, report it.
   Run the time tests when the load of the machine is low. At a load of 60 they fail by wall time only.
   Result: no critical or high finding; both PRDs are in `prds/done/`. Small fixes: `826851b` and `3f6b4fa`. Records: review 3 of both PRDs in `reviews/`. Gate: 1433 tests pass, with the time tests.
16. Run PRD 00030 DONE 2026-12-27.
   Why: it waits for 00028 and 00029 in `prds/done/` (step 15).
   Do: start `autoclaude` in this checkout. Do not commit here while the loop runs.
   Check: the loop has ended, and the PRD is in `prds/done/` or the report names why it stayed. Then triage the batch as in step 10.
   Result: done in one review cycle, no critical or high finding, no deferred file (batch 202612271015). There is nothing to triage. The QA report of the batch is the work of step 17.
17. Repair the QA findings of 2026-12-27, first the CI test command DONE 2026-12-27.
   Why: the QA run of batch 202612271015 ran the exact pytest command of `.github/workflows/test.yml`. It stops with 4 import errors on Python 3.10 and 3.13. Report: `audit-results/agoge-2026-12-27.md`, 10 findings (1 high, 4 medium, 5 low).
   Do: run `/run-agoge --resume docs/dev/project-management/audit-results/agoge-2026-12-27.md` in a fresh session. The agent decides each finding with the autonomy gates and records it in the minutes of the report.
   Do: repair finding 1, the regressions against 0.5.0 (finding 3, and the third evidence row of finding 2) and the false release notes (findings 8, 9 and 10). Put the others through gate 3.
   The review of the code changes is step 18. The session that wrote them does not review them.
   Check: the exact pytest command of the workflow gives exit 0 on Python 3.10 and 3.13, at a low machine load, and `dev/bin/release-checks` is green.
   Order: step 19 pushes, and the `test` cells are red without finding 1.
   Result: findings 1, 2, 3, 5, 8, 9 and 10 are repaired in `cbbd391..a71c56f` (7 commits). Findings 4, 6 and 7 are dropped. The minutes of the report hold each reason.
   Checked at `a71c56f`, load 4 to 5: the exact pytest command gives 1485 passed on 3.10 and on 3.13, `dev/bin/release-checks` is green, and both commands of the job `python-3-9` pass with a local 3.9.
18. Review the repairs of step 17 in a fresh session DONE 2026-12-27.
   Do: read the minutes of `audit-results/agoge-2026-12-27.md`, then review `git diff cbbd391..a71c56f`. The session that wrote the repairs does not review them.
   Look first at `6ccfdb3`: it changes the coarse reader in `shell_scan.py` and `shell_records.py`, which each Bash guard uses. Then `0ef5ab7`: it lets commands pass that HEAD denied before.
   Check: each supported finding is repaired with a test, and the pytest command of step 17 is green again on 3.10 and 3.13.
   Order: before the push of step 19.
   Record: `reviews/agoge-2026-12-27-review-1.md`. No critical or high finding, three medium.
   Result: two findings are repaired with tests (`a9e8095`, `bd5f5b9`). The third is older than the repairs and is documented as a limit (`332d73e`).
   Checked at `332d73e`, load about 10: the exact pytest command gives 1485 passed on 3.10 and on 3.13, `dev/bin/release-checks` is green, and both commands of the job `python-3-9` pass with a local 3.9.
19. Push master and check the test run DONE 2026-12-27.
   Why: the loop did not push after the second batch (step 6). The job `python-3-9` of PRD 00024 runs only on GitHub.
   Do: `git push origin master`. The last commit of the push must not hold `[skip ci]`, or GitHub starts no run.
   Check: the four `test` cells and the job `python-3-9` are green on that commit. If `TestLargeCommandsFinish` is too slow in a cell, see the first risk of PRD 00027.
   Pushed 2026-12-27 at `d91297d`. Run 52112331800 failed: only `ubuntu-latest, 3.13` is green. No functional test failed (1485 passed in each cell).
   - [x] Make the job `python-3-9` find its Python: `ubuntu-latest` is now Ubuntu 26.04, and setup-python has no 3.9 for it.
     Do: pin that job to an Ubuntu image that has 3.9 in the manifest of `actions/python-versions`.
     Done in `8672829`: the job runs on `ubuntu-24.04`.
   - [x] Make the timed tests independent of the machine speed.
     Why: 1 timed row fails on `ubuntu-latest, 3.10` (3.61 s, limit 3.5), 14 on `macos-26-intel, 3.13` and 20 on `macos-26-intel, 3.10` (up to 17.8 s, limit 5.0). On the Intel cells the dispatcher itself reaches its 4 s limit and blocks the call, so a higher limit in the test does not repair them.
     Files: `hooks/tests/test_scan_time.py`, `test_shell_read.py` and `test_shell_scan_linear.py`.
     Do: judge how the work grows with the size (option 2 of finding 1 in `audit-results/agoge-2026-12-27.md`), or compare with a reference measured on the same machine. Keep each shape, and keep a real check that a scan is not quadratic.
     Check: the new test fails on a scan that is made quadratic on purpose. Keep the 4 s limit of the dispatcher as it is.
     Done in `f089b62`: `test_scan_growth.py` compares the CPU time of one character at a quarter of the size and at the full size. All 60 timed rows are kept, and each one failed on a quadratic scan (checked on 3.13).
     The whole-call tests run the dispatcher with a deadline of 60 s, in the test only.
     Given up: these tests do not see a scan that is slower by a constant factor and still linear. The old limits in seconds did.
   Result: run 52120486427 on `74a52de` is green in all five jobs (2026-12-27), after two pushes.
   The first push (`f089b62`, run 52118008268) failed in one test on `macos-26-intel, 3.13`: a chain of 3000 `eval` words took more than the 5 s timeout of `test_gateguard_fact_force_eval.py`. `74a52de` judges its growth too, and that of the test of many substitutions in `test_block_force_push_regressions.py`.
   Checked at `74a52de`, load 7 to 8: the exact pytest command gives 1489 passed on 3.10 and on 3.13, and `dev/bin/release-checks` is green.
   No independent review read `f089b62` and `74a52de`. They change tests only.
20. Release aegis with the B29 change DONE 2026-12-27.
   `[Unreleased]` holds one breaking change since 2026-12-22 (`e7a39e6`): a `GATEGUARD_BASH_EXTRA_DESTRUCTIVE` value that is not a valid pattern blocks each Bash and Monitor call. Before, gateguard ignored the value.
   A Claude session chose the block, not the owner. The owner can reverse it before the release. Record: `reviews/agoge-2026-12-14-triage.md`, paragraph "B29", with the review of the change (7 items).
   The release also publishes the changes of steps 8, 10, 13, 14, 16 and 17, with the agent choices that step 8 and the two triage records name.
   The release is public. 0.5.0 worked in a live session on 2026-12-24 (step 2).
   Result: the owner approved it, and v0.6.0 is public since 2026-12-27 (`2ef304d`, marketplace `686611d`). The live check is step 21.
21. Check aegis 0.6.0 in a live session (waiting for the installed plugin to update) DONE 2026-12-27.
   Wait check: jq -e '.plugins["aegis@buvis-plugins"][0].version == "0.6.0"' ~/.claude/plugins/installed_plugins.json
   Why: no live Claude Code host ran this version before the release.
   Do: in a new session, run a normal Bash call, an edit, and `cat` on a file. The first two follow the normal gate, the third is denied with a recovery step.
   Do: check `ceac3f6`: a call that a check blocks while gateguard asks for facts must show both messages.
   Order: `buvis-plugins` updates by itself at a Claude start. A running autoclaude loop then halts with "plugin version drift" and needs a re-pin to 0.6.0.
   Result, 2026-12-27 16:39 CET, a new session in this checkout (`claude --version`: 2.1.358): each result agrees with the CHANGELOG of 0.6.0.
   - [x] Version: `installed_plugins.json` has 0.6.0 at `2ef304d` (user scope). The host names the hook that ran: `~/.claude/plugins/cache/buvis-plugins/aegis/0.6.0/hooks/dispatch.py`. Its `.py` files are the same as in this repo.
   - [x] Normal Bash call (`wc -l` on a scratch file): it ran, with no message.
   - [x] Two Writes and one Edit in the session scratchpad: they ran with no fact request, because the system temporary directories are free.
   - [x] `cat` on a file: denied. The message starts with "Use the Read tool" and names the policy. `cat > file` with a here-document: denied, starts with "Use the Write tool" (new in 0.6.0), and no file was written.
   - [x] `ceac3f6`: `cat <file>; git -C <scratch repo> clean -fd` was denied with both messages, first the `cat` denial, then the fact request.
   - [x] `git clean -fd` alone in the empty scratch repo: a fact request that ends with the `aegis:gateguard` line. The retry after the facts ran.
   Not seen live: the fact request for an edit, because the scratchpad is free of it. Not run: the Monitor tool and the other checks.
22. Make the timed tests stable: the test run of the release commit failed in three jobs DONE 2026-12-27.
   Why: run 52126024623 on `2ef304d` is red, and the same hook and test code was green in run 52120486427. Only timed tests fail.
   - [x] `test_block_invisible_unicode.py`: the scan of 10 MB of ASCII text took 1.06 s (`macos-26-intel, 3.10`) and 1.02 s (`macos-26-intel, 3.13`), limit 1.0 s.
     Do: judge the growth, as the other timed tests do.
     Done in `5135187`, with the same four texts of 10 MB. A scan that is slower but still linear is not seen any more.
   - [x] `test_shell_read.py`, `test_cost_of_a_long_command_is_linear`: the rows `git ` and `find ` grew 2.11 and 2.08 times on `ubuntu-latest, 3.13`, limit 2.0.
     Do: measure first whether `invocations` is linear (a quadratic scan gives about 4). Then choose a limit with a margin on both sides, and repeat a measurement that fails before the test fails.
     Measured: it is linear. It reads 16 words for each character (row `git `) at each of 8 sizes from 19 KB to 2.4 MB. The probable cause of the 2.11 is memory: the 64 calls copy 38 MB at the full size and 9.6 MB at a quarter of it. The judge already repeated the measurement five times, and a repeat does not help against that.
     Done in `5135187`: the limit is now the square root of (full size / small size), so 2 for sizes 4 times apart. These two rows use sizes 64 times apart: limit 8, and quadratic work gives up to 64.
   - [x] Check all other timed tests for the same small margin.
     Found one more: 10,000 markers on one line (`test_block_suppression_markers_codes.py`) used 3.2 % of its 5 s here, and the Intel cells are up to 13 times slower or more. It is judged by its growth now.
     A row that ends above 75 % of its limit gives a warning, which pytest prints for a green run too. So the log of each run shows a small margin before it fails.
   Check: each changed test fails on a scan that is quadratic on purpose. The run on GitHub is green, and one rerun of it is green too.
   Limits: tests only, no hook code, at most three pushes, no release.
   Result: two runs of the same hook and test code are green in all five jobs, with no warning about a margin (2026-12-27): 52139659840 on `5135187` and 52141781938 on `75b6a7d`.
   The second one is the run of a push that changed only this plan. `gh run rerun` is refused: the token of the agent may not rerun a workflow.
   Checked at `5135187`: the exact pytest command gives 1490 passed three times on 3.10 and three times on 3.13, once each at a load above 40. `dev/bin/release-checks` is green.
   Quadratic on purpose: all 18 rows of the three changed tests fail on 3.10 and 3.13, and the other 54 rows that read a scanner fail on 3.13. The lowest growth is 2.12 (limit 2), in a whole-call row, because the start of Python hides a part of the growth there.
   Not repeated with the new judge: the mutants of the `eval` chain and of the many substitutions (step 19). Their limit is still 2.
   No independent review read `5135187`. It changes tests only.
23. Run /run-agoge on aegis DONE 2026-12-28.
   The release script recommends this run after each release. A run before step 8 would report the open findings of intake 00023 again.
   Result: 0.6.0 holds. 5 findings, all low. Report with the decisions: `audit-results/agoge-2026-12-28.md`.
   Repaired: a lint marker in a throwaway file below `docs/dev/tmp/` or `scratchpad/` passes now (`0ffb831`), and the search of the redirect guard has timed tests (`f37bb2f`).
   Dropped: a quote that closes before the last slash of a guarded folder, SQL clients outside the list of seven, and installations from master between two releases. No PRD was needed.
   Not run: the security lane (trudy). The profile says `Authorization: not asserted`, and the run got no `--authorized <source>`. Its last run was on 2026-12-27.
   The target check failed once, during recon: a bulk `git pull` added the ref `origin/renovate/configure` (pull request #2 of Renovate). The run then started again on a new snapshot, which stayed unchanged.
   Closes a gap of step 22: the mutants of the `eval` chain and of the many substitutions fail with the new judge too (3.77 and 3.59 times, limit 2, Python 3.15).
   Checked at `f37bb2f`: the exact pytest command gives 1494 passed on 3.10 and on 3.13, `dev/bin/release-checks` is green, and both commands of the job `python-3-9` pass with a local 3.9.
   Not pushed and not released, by instruction of the owner: an autoclaude loop runs in claude-checkup, and a new plugin version stops it. The commits go out with the next push.
>>> 24. Split gateguard_fact_force.py if it is over 800 lines
   Why: the file has 993 lines (measured 2026-12-26 at `c45b469`), and the limit is 800. The triage of the second batch left the split open (`reviews/202612141530-triage.md`, PRD 00010), and only the project capsule recorded it.
   Do: run `wc -l hooks/gateguard_fact_force.py`. Over 800: write a PRD for the split. At 800 or below: finish this step with the number.
   Order: PRD 00026 deletes the old parser of this file, and PRD 00023 adds to it, so a number from before the batch decides nothing.
25. Go back to `macos-latest` in the test workflow (waiting for GitHub: runner-images issue 15291)
   Wait check: `gh issue view 15291 --repo actions/runner-images --json state --jq .state | grep -q CLOSED`
   Since 2026-12-24 (`04b50b1`) the macOS cells run on `macos-26-intel`, because GitHub gives an arm64 macOS job no machine in most runs. Record: step 2, last check.
   Check: `gh issue view 15291 --repo actions/runner-images --json state,closedAt`. The state was `OPEN` on 2026-12-24.
   When the issue is closed: in `.github/workflows/test.yml`, change `macos-26-intel` to `macos-latest` and delete the comment above that line. Commit type: `ops(ci)`.
   Then one `test` run must be green in all four cells. If a macOS cell gets no runner again, revert that commit.
26. Push step 23 and check CI (waiting for owner to lift the push restriction)
   Wait check: ask: Confirm that master may be pushed. This step does not publish a release.
   Push the audit commits and the local merge to origin/master. Verify CI on the pushed commit.
