# Open findings of the two QA reports of 2026-12-14

Status: processed, specced as PRD 00023, 00024, 00025, 00026, 00027, 00028, 00029 and 00030. Recorded 2026-12-14.

Source: `docs/dev/project-management/audit-results/agoge-2026-12-14.md` (report A) and `docs/dev/project-management/audit-results/agoge-2026-12-14-2.md` (report B). The disposition of each finding is in `docs/dev/project-management/reviews/agoge-2026-12-14-triage.md`. Each report gives the evidence and the options for its findings.

## Idea

Eight groups of findings are accepted as work. Each group is one candidate PRD. Read the findings in the reports when you write the PRD; the numbers below name them.

| Order | Candidate PRD | Findings |
|---|---|---|
| 1 | Gateguard state: never prune outside the state directory, survive a bad or read-only state file | A12, B12, B23, A32, and the 14 tests that take `GATEGUARD_BASH_EXTRA_DESTRUCTIVE` from the shell (B29 review, item 6 in the triage record). B22 and B29 are fixed; state that cannot be saved is a named block since 2026-12-21 |
| 2 | Dispatcher: tokenize once | B9 (B1 and B5 are done) |
| 3 | Loop mode advisory: closed, no loop mode stays | none (A2 is done, B33 has no subject) |
| 4 | Force-push guard: separators, wrappers, `--mirror` | B3, A30 |
| 5 | Destructive commands in gateguard: flag forms, quotes, paths | B4, B6, B28, intake 00021 (B13 is fixed) |
| 6 | Scan time on large commands | B7, B8, B10, B20, B21, A11, and the `find ... -delete` scan of gateguard (review of 2026-12-21, in the triage record) |
| 7 | Coverage of the other guards | B11, B14, A22, A24, B15, B16, B25, B26, B27, A27, A16, A18, intake 00022 (B24 is fixed) |
| 8 | Messages and documents | B17, B18, B19, B30, B31, B32, B34, B36, B37, B38, B39, B40, B41, A34, A36, A38, A44 |

## Notes

- The owner decided A2, B1 and B5 on 2026-12-20, and the work is done. The triage record gives each decision and the review of the work. It also gives the decision of 2026-12-22 on B29: an invalid `GATEGUARD_BASH_EXTRA_DESTRUCTIVE` pattern blocks Bash calls.
- Candidates 4, 5 and 7 change shell parsing. `hooks/shell_parse.py` is the one parser since PRD 00011; put new parsing there.
- Candidate 8 changes message text that tests pin (`hooks/tests/test_deny_first_line.py`).
- Intake 00021 and 00022 stay as separate items until their candidate PRD is written; then move them with it.
