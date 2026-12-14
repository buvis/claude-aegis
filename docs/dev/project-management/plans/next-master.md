# Worktree plan: claude-aegis, master

Follow-ups of the backlog review of 2026-12-10. Report: `docs/dev/project-management/audit-results/backlog-review-2026-12-10.md`.

1. Run the batch: the 12 PRDs in `prds/backlog/` DONE 2026-12-14.
   Ran 2026-12-13 13:47 to 23:54 (batch 202612131348). Report: `autopilot/reports/202612131348-report.md`.
   Result: 00001, 00004, 00005, 00009 and 00015 are done. 00003 and 00006 stalled at the rework cap with their code on master. 00008, 00010, 00011, 00012 and 00013 stalled at the plan gate and were not built.
   Triage on 2026-12-14, by hand: `reviews/202612131348-triage.md`. 00003 and 00006 are in `prds/done/`. The five PRDs that were not built are back in `prds/backlog/` with a repo-relative tree.
2. Do the checks after the batch
   Precondition: steps 4, 5 and 6 are done. The walk (step 4) comes before the push.
   - [ ] PRD 00005: push master with `.github/workflows/test.yml`. The token needs the `workflow` scope.
   - [ ] PRD 00005: the first `test` run is green in all four matrix cells.
   - [ ] The first run of the lint workflow on master is green.
   - [ ] Read the `hooks/` coverage. At 80% or more, add `--cov-fail-under=80`. Below 80%, record the number and the gaps per file in a PRD or an issue.
   - [ ] Check the README badge.
   - [ ] PRD 00006: close GitHub issue #1 with a link to the fix commit.
   - [ ] PRD 00006: align `~/.claude/rules/tools.md` with the stream rule. Commit it in the dotfiles repo (warrant).
3. Release aegis
   Then: `/plugin update aegis@buvis-plugins`, a new session, and one live `fix:` commit to see the nag line (PRD 00015).
   Precondition: the person decides QA finding 2 (in loop mode `prefer_tools.py` answers `allow` for the whole command line; PRD 00003 pins that answer).
   The release must also correct the aegis entry in the central marketplace: it says "five hooks".
4. Walk the 45 agoge findings before the push: /run-agoge --resume docs/dev/project-management/audit-results/agoge-2026-12-14.md
   The person does this step. Closed by hand on 2026-12-14: findings 4, 5, 7, 21, 28, and 44 in part (`reviews/202612131348-triage.md`).
   The second batch adds a second QA report. Walk the two reports together.
>>> 5. Run the second batch: PRDs 00008, 00010, 00011, 00012 and 00013
   00013 depends on 00011 and runs last. Do not commit in this checkout while the loop runs.
   In work since 2026-12-14 09:57: herdr space `claude-aegis`, tab `aegis-batch-2`, terminal `t22z`. Loop registry: `~/.claude/autopilot-loops/56799.json`.
   After it ends: read the batch report in `autopilot/reports/` and the stubs in `prds/hold/`, then do step 6.
6. Triage the deferred findings of the second batch
7. Make a PRD from intake 00021 (flag forms that gateguard does not gate, for example git clean -fd) after PRD 00011 is done
