# Triage of the two QA reports of 2026-12-14

Date: 2026-12-14. Done in an attended Claude session, under the standing authorization of the owner. No person walked the packets. Sources: `audit-results/agoge-2026-12-14.md` (report A, 45 findings, after batch 202612131348) and `audit-results/agoge-2026-12-14-2.md` (report B, 41 findings, after batch 202612141530). 28 findings of report B repeat report A. A finding is named by its report and number: A2, B5.

The owner can change each disposition. No PRD exists yet for the open groups; the groups are in `intake/new/00023-qa-round-2026-12-14/idea.md`.

## Closed

| Finding | Disposition |
|---|---|
| A4, A5, A7, A21, A28, A44 (part) | Fixed in the triage of batch 202612131348 (`reviews/202612131348-triage.md`). B10 is what stays of A7. |
| A33 | Fixed by PRD 00010. |
| B2 | Fixed in the triage of batch 202612141530 (`reviews/202612141530-triage.md`). |
| A17 (the `&` case), A18 (the redirect case) | Fixed by PRD 00011 and its triage. The other cases are in groups 4 and 7. |

## Decisions of the owner (3)

Each one is against the text of a PRD that the owner approved, so Claude did not decide it. The release waits for the three.

| Finding | The question | The PRD text that it is against |
|---|---|---|
| A2 (high) | In loop mode, `prefer_tools.py` answers `permissionDecision: allow` for the whole command line. One `cat` then approves each other command on the line. QA recommends: send `additionalContext` only. | PRD 00003: "This envelope is final". |
| B1 (high) | One slow check makes the dispatcher pass its limit of 5 s. The denial of a fast check (force push) is then lost. QA recommends: fast blocking checks first, stop at the first denial. | PRD 00013: "Runs ALL matching checks ..., never short-circuits". |
| B5 (high) | A check that fails makes the dispatcher exit 0 with the error on stderr only, where the host does not show it. The old separate hooks exited 1. QA recommends: a visible warning. | PRD 00013: a failed check is "isolated and treated as an allow". |

## Open, accepted as work (8 groups)

| Group | Findings |
|---|---|
| 1. Dispatcher | B9 (each command is tokenized five times). B1 and B5 go here after the decision. |
| 2. Loop mode | B33 (dry run gives no preview in loop mode). A2 goes here after the decision. |
| 3. Force-push guard | B3 (high; = A1): separators that touch the command, wrappers, `--mirror`, a `#` in a branch name. A30: `rm -f` on the next line is read as part of the push. |
| 4. Destructive commands in gateguard | B4 (high; = A6; intake 00021): usual flag spellings. B6 (= A8): quotes in comments and `$()` hide a command. B13: a lone surrogate. B28 (= A40): a `..` path and a repo folder named `tmp`. |
| 5. Scan time | B7 (= A10), B8 (= A31), B10, B20, B21, A11: scans that are quadratic on large commands. |
| 6. Gateguard state | A12: an empty `GATEGUARD_STATE_DIR` makes the pruner delete `state-*.json` in the current directory. B12 (= A14), B22 (= A13), B23, B29, A32. |
| 7. Coverage of the other guards | B11 (= A3): a plugin path with a space. B14 (= A23), A22, A24: linter config. B15 (= A25), B24 (= A15): suppression markers. B16: more invisible code points. B25 (= A26): commit message forms. B26 (= A41): path forms of a redirect target. B27 (= A17), A27: newline as a separator. A16: commands through Monitor. A18 (commit and poll-loop cases). Intake 00022: wrapper value flags. |
| 8. Messages and documents | B17 (= A20), B18 (= A19), B19 (= A39), B31: message text. B30: dry run prints the full command. B32 (= A35), B34, B36, B37, B38 (= A43), B39 (= A42), B40 (= A45), B41, A34, A36, A38, A44 (rest): README, changelog and manifests. |

Not in a group: B35 (= A29). The central marketplace entry says "five hooks". The release corrects it (worktree plan, release step).

## Notes

- Group 6 holds the one finding that can delete files outside the plugin (A12). Build it first.
- Groups 3 and 4 hold the two high findings that are older than the two batches (B3, B4). The release of the batch work does not make them worse.
- Group 8 changes message text that tests pin. Do it in one PRD, not by hand.
