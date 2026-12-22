# Worktree plan: claude-aegis, master

Follow-ups of the backlog review of 2026-12-10. Report: `docs/dev/project-management/audit-results/backlog-review-2026-12-10.md`.

1. Run the batch: the 12 PRDs in `prds/backlog/` DONE 2026-12-14.
   Ran 2026-12-13 13:47 to 23:54 (batch 202612131348). Report: `autopilot/reports/202612131348-report.md`.
   Result: 00001, 00004, 00005, 00009 and 00015 are done. 00003 and 00006 stalled at the rework cap with their code on master. 00008, 00010, 00011, 00012 and 00013 stalled at the plan gate and were not built.
   Triage on 2026-12-14, by hand: `reviews/202612131348-triage.md`. 00003 and 00006 are in `prds/done/`. The five PRDs that were not built are back in `prds/backlog/` with a repo-relative tree.
>>> 2. Do the checks after the batch
   Master was pushed on 2026-12-16 22:45 (not by the session that wrote this plan), before the three decisions of step 4. Origin had `b860d27` then.
   - [x] PRD 00005: push master with `.github/workflows/test.yml`. Done on 2026-12-16.
   - [x] PRD 00005: a `test` run is green in all four matrix cells: run 49998268154 (`7b44150`, 2026-12-17), with the coverage threshold. The first run 49912585784 (`b860d27`) had three green cells; `macos-latest, 3.13` was cancelled after 15 minutes with no step, so it had no runner.
   - [x] The first run of the lint workflow: not applicable. `.github/workflows/` holds `test.yml` only.
   - [x] Coverage, measured 2026-12-17 on Python 3.13: the total in the log is 94%, so `--cov-fail-under=80` is in the workflow. The total includes the test files. The hook code alone is at 77%: `gateguard_fact_force.py` 61%, `nag_sweep_fix.py` 68%, `block_working_document_redirects.py` 75%, `protect_config.py` 78%. Part of the gap is code that only a subprocess test runs, which the measure does not see.
   - [x] README badge: it is there and it shows the `test` workflow.
   - [x] PRD 00006: GitHub issue #1 is closed (2026-12-17) with a link to `80603bf`.
   - [ ] The person: a new session, then one live `fix:` commit to see the nag line (PRD 00015). If each call is blocked in the new session, disable the plugin with `/plugin`.
     0.5.0 is installed at user scope since 2026-12-22 21:50 CET (`installed_plugins.json`). A session that started before the update still runs 0.4.1.
     `installed_plugins.json` also holds project-scope records for `~/git/src/github.com/buvis/home`: aegis 0.4.1 and strunk 0.2.0 (user scope: 0.5.0 and 0.3.0; read 2026-12-22 22:27 CET). Not checked: which version a session in that project loads. To update a record, run `claude plugin update aegis@buvis-plugins --scope project` in that folder, and the same for `strunk@buvis-plugins`.
   - [ ] PRD 00006: align `~/.claude/rules/tools.md` with the stream rule (waiting for the person: two warrant requests)
     The edit is done (2026-12-22): one sentence says that a stream trim (`cmd | head`, `cmd | tail` with no file argument, `cmd | rg`) passes aegis 0.5.0, and that the "never pipe" rule stays. A probe of the installed 0.5.0 showed the same.
     Approve in this order: `~/bin/warrant approve 23b61fec02cc8c27cf8700277ac9142e` (commit in the dotfiles repo), then `~/bin/warrant approve 4665d61d2bd480fb3bc6b787c0f4868f` (push). A request expires after `request_ttl_sec` of the warrant config; the session that sent the two requests cannot read that value. For an expired request, a session sends a new one: the commit command is `git --git-dir=$HOME/.buvis --work-tree=$HOME commit -m 'docs(claude): align tools.md with the aegis stream rule' -- ':(top).claude/rules/tools.md'`, then a normal push of `master`.
   - [ ] The person: rerun the cancelled macOS job of the newest `test` run on master (waiting for the person)
     Each of the five `test` runs of 2026-12-22 lost a macOS cell on its first attempt: the job got no runner and no step, and GitHub cancelled it after 15 to 18 minutes. No test failed. The run then shows as failed in the badge.
     The gateguard fix `e7a39e6` is green in three cells (run 51176783430, on `7dc8980`); its `macos-latest, 3.10` cell was cancelled, and so was that cell of run 51176964769 (`50cf0e7`). The suite passes on macOS with Python 3.10 on the machine of the owner (755 tests, 2026-12-22).
     The agent token cannot rerun a job. Commands: `gh run list --repo buvis/claude-aegis --workflow test --limit 1`, then `gh run rerun <id> --failed --repo buvis/claude-aegis`.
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
7. Make PRDs from intake 00023 (eight groups of QA findings), with intake 00021 and 00022
   Build order: the table in `intake/new/00023-qa-round-2026-12-14/idea.md`. Candidate 3 is closed by decision A2, so seven candidates stay.
8a. Release aegis with the B29 change (waiting for step 7 and the live check of 0.5.0)
   `[Unreleased]` holds one breaking change since 2026-12-22 (`e7a39e6`): a `GATEGUARD_BASH_EXTRA_DESTRUCTIVE` value that is not a valid pattern blocks each Bash call. Before, gateguard ignored the value.
   A Claude session chose the block, not the owner. The owner can reverse it before the release. Record: `reviews/agoge-2026-12-14-triage.md`, paragraph "B29", with the review of the change (7 items).
   The release is public. Do it only after 0.5.0 worked in a live session (step 2).
8. Run /run-agoge on aegis after the PRDs of step 7 are built (waiting for step 7)
   The release script recommends this run after each release. A run before step 7 would report the open findings of intake 00023 again.
