# Backlog review - claude-aegis - 2026-12-25

Verdict: GO (0 Blocking open; 7 Blocking and 3 Non-blocking applied 2026-12-25, 1 Non-blocking accepted)

Mode: review with fixes. State at review: `master` at `0491c15`, equal to `origin/master`, no loop state, `wip/` and `hold/` empty. The reviewer is the session that wrote the PRDs, so this is not an independent read.

Method: each rule of the PRDs was compared with the present hooks and with the present tests that the PRDs promise to keep. The grounding script reports 0 blocking rows. The verdicts "today" of the added rows were measured on the present hook.

## Map

| # | PRD | template | lines | subsystems | depends on | verdict |
|---|-----|----------|-------|------------|------------|---------|
| 00023 | harden-gateguard-state | standard | 164 | gateguard state, test isolation | none | READY |
| 00024 | add-linear-shell-scanner | standard | 180 | `hooks/shell_parse.py`, test workflow | none | READY |
| 00025 | guard-force-push-by-words | standard | 177 | `hooks/shell_parse.py`, force-push guard | 00024 | READY |
| 00026 | gate-destructive-commands-by-words | standard | 176 | gateguard rules and path exemptions | 00025 | READY |
| 00027 | bound-bash-scan-time | standard | 177 | commit check, reminder, redirect guard, Unicode scan | 00026 | READY |
| 00028 | widen-bash-guard-coverage | standard | 202 | four Bash guards, Monitor routes | 00027 | READY |
| 00029 | widen-edit-guard-coverage | standard | 197 | config, marker and Unicode guards, `hooks/hooks.json` | none | READY |
| 00030 | correct-messages-and-documents | standard | 202 | messages, README, rules, skill | 00028, 00029 | READY |

The dependencies are `eligibility` checks in the frontmatter. The loop evaluates them again at each pick, so the chain runs in one batch.

## Findings

### Blocking (all applied)

- [00025] B: `args` holds the rest of the words for each call. 300 KB of `git ` gives about 75,000 calls with a copy each: quadratic, against the 2 s limit of 00027. -> fails as: rework thrash. Fix: at most 64 calls for each `Command`, no payload is built past the limit, two time checks in the acceptance.
- [00025] B: `TestPeelWords` had to agree with `peel_command` for `sudo -u "a b" cat f`. That result rests on the quotes, and the words of the scanner have none. -> fails as: rework thrash. Fix: the row moves to 00028, which adds the flag table that gives the result.
- [00025, 00028] E: `TestPeelWords` compared with `peel_command`, which 00028 deletes. -> fails as: rework thrash. Fix: literal values.
- [00026] B/D: `test_eval_multi_arg_search_pattern_denies` had to pass without a change, but the new rule lets `eval grep "rm -rf" x` pass, because it runs only `grep`. -> fails as: wrong-TDD lock-in. Fix: the PRD names the test as the second one that turns around.
- [00027] D: `_is_blocked` goes away, but four assertions of `TestIsBlocked` call it, and the present tests had to pass without a change. -> fails as: rework thrash. Fix: the class matches `BLOCKED_RE`.
- [00029] D: the new ranges hold U+2065 and U+206A. `test_allows_neighbours_outside_each_range` allows both, and another test pins twelve ranges. -> fails as: rework thrash. Fix: Phase 0 names the three changes in the test module.
- [00030] D: each gateguard message gets a new last line, but `TestLineOneAndClosingLine` pins the old one, and its module was not in the tree. -> fails as: rework thrash. Fix: the module is in the tree, and the acceptance gives the new order of the lines.

### Non-blocking

- [00025, 00026] C: `DROP TABLE users` and `RM -rf x` are gated today, and the new rules did not say that letter case is ignored. Applied, with rows in the table.
- [00026, 00027, 00028] C: the new test modules run gateguard, and a `GATEGUARD_*` variable of the caller can change their result. Applied: they remove these variables.
- [00028] C: the wrapper table had no test for a quoted value. Applied: `sudo -u "a b" cat f`.
- [00028] C: in a text that the scanner does not parse (arrays, functions), `git commit -m "fix(scope): a"` splits at `(` and is denied. Accepted: the discovery document allows a stricter verdict on such text.

### Questions

None.

## Reshapes

None. Each PRD has one subject and about 200 lines or less.

## Gaps

None found in the scope of the discovery document. No PRD needs a person, a push or a GitHub result to finish. The job `python-3-9` of 00024 proves itself only after the push.

## End state after this batch

One scanner reads each Bash command, and all Bash guards use it. The Bash guards that protect data also run on Monitor. The edit guards know the names, the marker forms and the invisible characters of the discovery document. Each denial starts with the recovery step, and a test ties the README to the routes.

## Frontmatter tuning

No change: 00023 to 00029 keep `default_model: opus`, and 00030 keeps `sonnet`.

## Decisions applied

- Cut the calls at 64 for each command and not for the whole text: a limit on the text would let the 65th `git push -f` pass.
- Delete `_is_blocked` and change its test class, and do not keep a function that only a test calls.
