# Worktree plan: claude-aegis, master

Follow-ups of the backlog review of 2026-12-10. Report: `docs/dev/project-management/audit-results/backlog-review-2026-12-10.md`.

1. Run the batch: the 12 PRDs in `prds/backlog/` DONE 2026-12-14.
   Ran 2026-12-13 13:47 to 23:54 (batch 202612131348). Report: `autopilot/reports/202612131348-report.md`.
   Result: 00001, 00004, 00005, 00009 and 00015 are done. 00003 and 00006 stalled at the rework cap with their code on master. 00008, 00010, 00011, 00012 and 00013 stalled at the plan gate and were not built.
   Triage on 2026-12-14, by hand: `reviews/202612131348-triage.md`. 00003 and 00006 are in `prds/done/`. The five PRDs that were not built are back in `prds/backlog/` with a repo-relative tree.
2. Do the checks after the batch
   Master was pushed on 2026-12-16 22:45 (not by the session that wrote this plan), before the three decisions of step 4. Origin had `b860d27` then.
   - [x] PRD 00005: push master with `.github/workflows/test.yml`. Done on 2026-12-16.
   - [x] PRD 00005: a `test` run is green in all four matrix cells: run 49998268154 (`7b44150`, 2026-12-17), with the coverage threshold. The first run 49912585784 (`b860d27`) had three green cells; `macos-latest, 3.13` was cancelled after 15 minutes with no step, so it had no runner.
   - [x] The first run of the lint workflow: not applicable. `.github/workflows/` holds `test.yml` only.
   - [x] Coverage, measured 2026-12-17 on Python 3.13: the total in the log is 94%, so `--cov-fail-under=80` is in the workflow. The total includes the test files. The hook code alone is at 77%: `gateguard_fact_force.py` 61%, `nag_sweep_fix.py` 68%, `block_working_document_redirects.py` 75%, `protect_config.py` 78%. Part of the gap is code that only a subprocess test runs, which the measure does not see.
   - [x] README badge: it is there and it shows the `test` workflow.
   - [x] PRD 00006: GitHub issue #1 is closed (2026-12-17) with a link to `80603bf`.
   - [ ] The person: a new session, then one live `fix:` commit to see the nag line (PRD 00015). If each call is blocked in the new session, disable the plugin with `/plugin`.
     Expected result of the commit: a line that tells the agent to look for the same bug elsewhere. This is the last open check of step 2 (state on 2026-12-24). Step 8a waits for it; step 7 does not.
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
>>> 7. Make PRDs from intake 00023 (eight groups of QA findings), with intake 00021 and 00022
   Build order: the table in `intake/new/00023-qa-round-2026-12-14/idea.md`. Candidate 3 is closed by decision A2, so seven candidates stay.
   - [x] Discovery document for the three intake items: `intake/new/00023-qa-round-2026-12-14/discovery.md` (2026-12-24). It plans eight PRDs, P1 to P8, because candidate 7 is split in two.
   - [x] The person: review it with `/review-discovery-doc 00023`. Done on 2026-12-24: 13 findings, 5 of them blocking, all resolved in the document (log entry Q8).
   - [ ] Write the eight PRDs with `/create-prd 00023`. The first PRD takes the number 00023, the others take new numbers. Then move the three intake items to `intake/processed/`.
8b. Build the eight PRDs of step 7 as a batch, in number order (waiting for step 7)
8a. Release aegis with the B29 change (waiting for step 8b and the live check of 0.5.0)
   `[Unreleased]` holds one breaking change since 2026-12-22 (`e7a39e6`): a `GATEGUARD_BASH_EXTRA_DESTRUCTIVE` value that is not a valid pattern blocks each Bash call. Before, gateguard ignored the value.
   A Claude session chose the block, not the owner. The owner can reverse it before the release. Record: `reviews/agoge-2026-12-14-triage.md`, paragraph "B29", with the review of the change (7 items).
   The release is public. Do it only after 0.5.0 worked in a live session (step 2).
8. Run /run-agoge on aegis after the PRDs of step 7 are built (waiting for step 7)
   The release script recommends this run after each release. A run before step 7 would report the open findings of intake 00023 again.
9. Go back to `macos-latest` in the test workflow (waiting for GitHub: runner-images issue 15291)
   Since 2026-12-24 (`04b50b1`) the macOS cells run on `macos-26-intel`, because GitHub gives an arm64 macOS job no machine in most runs. Record: step 2, last check.
   Check: `gh issue view 15291 --repo actions/runner-images --json state,closedAt`. The state was `OPEN` on 2026-12-24.
   When the issue is closed: in `.github/workflows/test.yml`, change `macos-26-intel` to `macos-latest` and delete the comment above that line. Commit type: `ops(ci)`.
   Then one `test` run must be green in all four cells. If a macOS cell gets no runner again, revert that commit.
