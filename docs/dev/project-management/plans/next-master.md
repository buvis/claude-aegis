# Worktree plan: claude-aegis, master

Follow-ups of the backlog review of 2026-12-10. Report: `docs/dev/project-management/audit-results/backlog-review-2026-12-10.md`.

>>> 1. Run the batch: the 12 PRDs in `prds/backlog/`
   In work since 2026-12-13 13:47: herdr space `claude-aegis`, tab `aegis-batch`, terminal `t20k`. Loop registry: `~/.claude/autopilot-loops/64954.json`.
   Do not commit in this checkout while the loop runs.
   After it ends: read `autopilot/reports/<batch>-report.md` and the stubs in `prds/hold/`, then triage the deferred findings before the release.
2. Do the checks after the batch
   - [ ] PRD 00005: push master with `.github/workflows/test.yml`. The token needs the `workflow` scope.
   - [ ] PRD 00005: the first `test` run is green in all four matrix cells.
   - [ ] The first run of the lint workflow on master is green.
   - [ ] Read the `hooks/` coverage. At 80% or more, add `--cov-fail-under=80`. Below 80%, record the number and the gaps per file in a PRD or an issue.
   - [ ] Check the README badge.
   - [ ] PRD 00006: close GitHub issue #1 with a link to the fix commit.
   - [ ] PRD 00006: align `~/.claude/rules/tools.md` with the stream rule. Commit it in the dotfiles repo (warrant).
3. Release aegis
   Then: `/plugin update aegis@buvis-plugins`, a new session, and one live `fix:` commit to see the nag line (PRD 00015).
4. Walk the 45 agoge findings before the push: /run-agoge --resume docs/dev/project-management/audit-results/agoge-2026-12-14.md
