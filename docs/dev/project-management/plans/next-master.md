# Worktree plan: claude-aegis, master

Follow-ups of the backlog review of 2026-12-10. Report: `docs/dev/project-management/audit-results/backlog-review-2026-12-10.md`.

1. Run the batch: the 12 PRDs in `prds/backlog/` DONE 2026-12-14.
   Ran 2026-12-13 13:47 to 23:54 (batch 202612131348). Report: `autopilot/reports/202612131348-report.md`.
   Result: 00001, 00004, 00005, 00009 and 00015 are done. 00003 and 00006 stalled at the rework cap with their code on master. 00008, 00010, 00011, 00012 and 00013 stalled at the plan gate and were not built.
   Triage on 2026-12-14, by hand: `reviews/202612131348-triage.md`. 00003 and 00006 are in `prds/done/`. The five PRDs that were not built are back in `prds/backlog/` with a repo-relative tree.
2. Do the checks after the batch
   Master was pushed on 2026-12-16 22:45 (not by the session that wrote this plan), before the three decisions of step 4. Origin had `b860d27` then.
   - [x] PRD 00005: push master with `.github/workflows/test.yml`. Done on 2026-12-16.
   - [ ] PRD 00005: the first `test` run is green in all four matrix cells. Run 49912585784 (`b860d27`): three cells are green; `macos-latest, 3.13` was cancelled after 15 minutes with no step, so it had no runner. Rerun that job on GitHub, or read the run of the next push. The agent token cannot rerun a job.
   - [x] The first run of the lint workflow: not applicable. `.github/workflows/` holds `test.yml` only.
   - [x] Coverage, measured 2026-12-17 on Python 3.13: the total in the log is 94%, so `--cov-fail-under=80` is in the workflow. The total includes the test files. The hook code alone is at 77%: `gateguard_fact_force.py` 61%, `nag_sweep_fix.py` 68%, `block_working_document_redirects.py` 75%, `protect_config.py` 78%. Part of the gap is code that only a subprocess test runs, which the measure does not see.
   - [x] README badge: it is there and it shows the `test` workflow.
   - [x] PRD 00006: GitHub issue #1 is closed (2026-12-17) with a link to `80603bf`.
   - [ ] PRD 00006: align `~/.claude/rules/tools.md` with the stream rule. Do it after the release is installed (step 3): 0.4.1 still denies a piped `tail`. Commit it in the dotfiles repo (warrant).
3. Release aegis
   Then: `/plugin update aegis@buvis-plugins`, a new session, and one live `fix:` commit to see the nag line (PRD 00015).
   Precondition: steps 2 and 4 are done.
   The release must also correct the plugin manifests ("eight hooks") and the aegis entry in the central marketplace ("five hooks").
>>> 4. Decide the three QA findings that are against PRD text: A2, B1 and B5
   The person decides. The question for each is in `reviews/agoge-2026-12-14-triage.md`, section "Decisions of the owner".
   A2: in loop mode `prefer_tools.py` answers `allow` for the whole command line (PRD 00003 pins that answer). B1: one slow check makes the dispatcher lose the denial of a fast check (PRD 00013: never short-circuits). B5: a failed check is not visible (PRD 00013: treated as an allow).
   Master is public since 2026-12-16 and the marketplace entry has no `ref`, so a new install takes master: it gets the hooks of the two batches under the version 0.4.1.
   A Claude session gave each of the 86 findings of the two QA reports a disposition on 2026-12-14. No walk of the packets is necessary. The line `AGOGE-WALKTHROUGH-PENDING` stays in the two reports until the three decisions are recorded.
5. Run the second batch: PRDs 00008, 00010, 00011, 00012 and 00013 DONE 2026-12-14.
   00013 depends on 00011 and runs last. Do not commit in this checkout while the loop runs.
   Ran 2026-12-14 09:57 to 16:14 (batch 202612141530). Report: `autopilot/reports/202612141530-report.md`.
   Result: 00008, 00010, 00012 and 00013 are done. 00011 stalled at the rework cap with its code on master.
6. Triage the deferred findings of the second batch DONE 2026-12-14.
   Done by hand on 2026-12-14: `reviews/202612141530-triage.md`. 00011 is in `prds/done/`. `prds/hold/` is empty. An independent reviewer read the fixes; its nine findings are in the record.
   Master is 283 commits ahead of origin (measured 2026-12-14 17:39 CET). Nothing is pushed.
7. Make PRDs from intake 00023 (eight groups of QA findings), with intake 00021 and 00022
   Build order: the table in `intake/new/00023-qa-round-2026-12-14/idea.md`. Groups 2 and 3 wait for step 4.
