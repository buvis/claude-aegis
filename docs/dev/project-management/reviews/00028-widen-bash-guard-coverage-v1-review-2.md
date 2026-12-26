---
prd: docs/dev/project-management/prds/wip/00028-widen-bash-guard-coverage-v1.md
review: 2
date: 2026-12-26
head_sha: c36d516bad5d0affcefaf1def7ccf9697d27f05a
codex_thread_id: 01a2b46e-af0c-7882-bcb5-1dcc7ee9b88f
reviewers: alice,blake,bob
agents:
  alice: available
  blake: available
  bob: available
  carl: unavailable
dispatch_rows:
  bob: a1aedda6
  carl: 187b3732
---

# Review: 00028-widen-bash-guard-coverage-v1

Diff range: `c25897e315030b99d5ffd1861715300d4635596d..c36d516bad5d0affcefaf1def7ccf9697d27f05a`

codex_rung_guard: not fired

Carl: unavailable. The copilot backend refused model `gemini-3.8-flash` ("is not available") with exit 1, on the first run and on the one retry. The runner did not class it as permanent (exit 4), so he is not latched for the batch. This diff has no UI.

Context pack: ok. Consolidation: `consolidate_findings.py`, with one edit: the script folded Alice's here-document finding into R1 and lost its text, so the coordinator lists it again as R14.

## Review Summary

Reviewed: the 4 rework tasks of cycle 1 (9-12), incremental; Blake read the whole feature.
PRDs checked: 00028-widen-bash-guard-coverage-v1

Prior findings: R2, R3, R4, R6, R7, R8 and R19 of cycle 1 are resolved. R1 (loop tests) and R5 (coarse sign-off and trailer) are only partly resolved.

### Checks run by the coordinator

The commands were run through `hooks/validate_commit_msg.py` of the PRD base (4791a3b) and of HEAD.

- R1 confirmed: a coarse `bash -c` payload with `-s` or a forbidden `--trailer`, and a `(` in the message, passes at HEAD. It passed at the base too.
- R3 confirmed: `a=(1); git commit -m "fix(core): a" 2>&1 -s` passes at HEAD. It passed at the base too. Without the `(` in the message, or without the array, it is denied at HEAD.
- R5 confirmed, and wider than written: `a=(1); git commit -m "fix: a"; echo git commit -s` is denied at HEAD and passed at the base. This is a new false denial from the rework.
- R8 resolved: 20000 distinct coarse commits (929 KB) take 0.85 s, and the time grows linearly (500: 0.02 s, 2000: 0.09 s).
- The PRD error case (open quote with a forbidden trailer) is denied at HEAD.

R14 was not run by the coordinator; Alice ran it. R9 and R11 come from Blake's reading of the code.

## Consolidated Findings

| Ref | Consensus | Severity | Issue | File | Task | Found By |
|-----|-----------|----------|-------|------|------|----------|
| R1 | [2/3] | 🟠 | Prior R5 is only partly fixed. `_coarse_refusal` passes the outer `command` to `_text_commit_args`, so a coarsely read `bash -c` or `eval` payload is one quoted word and its commit is never seen. The repo row "-s after an array, parenthesis in the message" (also the `;` and `--trailer` rows) wrapped in `bash -c` or `eval` is allowed at HEAD. This contradicts CHANGELOG.md:20 and rules/development-workflow.md:26. Fix: run the text walk over each of `read_commands(command).coarse_texts` and add a payload row. I tried this in a /tmp copy: the payload cases were denied and test_bash_guard_forms.py, test_validate_commit_msg.py and test_scan_time.py stayed green | hooks/validate_commit_msg.py:248 | 9 | ALICE, BOB |
| R2 | [2/3] | 🟡 | No test covers line-continuation joining in the new text reader. With the `token.replace` join removed, test_bash_guard_forms.py and test_validate_commit_msg.py stay green, but the parenthesis `-s` row with a backslash-newline before `commit` changes from deny to allow. The same two files also stay green with `\x` unquoting removed, and with `$"..."` handling removed. Add a continuation row and a row for each of the other two | hooks/validate_commit_msg.py:223 | 9 | ALICE, BOB |
| R3 | [1/3] | 🟠 | `_TEXT_TOKEN_RE` treats the ampersand in descriptor duplication as a command separator. In `a=(1); git commit -m "fix(core): a" 2>&1 -s`, both readings lose the sign-off. Preserve descriptor duplication during tokenization and add a regression test. | hooks/validate_commit_msg.py:71 | 9 | BOB |
| R4 | [1/3] | 🟡 | Prior R1 is only partly fixed. The row "coarsely read loop" does not depend on the coarse branch: with `command.coarse or` deleted, test_bash_guard_forms.py and test_block_poll_loops.py stay green. They also stay green with the `("function",)` alternative deleted. Only the `time` row pins the branch. Add rows that turn red when each of these is removed, or drop a clause that no input can reach | hooks/tests/test_bash_guard_forms.py:514 | 11 | ALICE |
| R5 | [1/3] | 🟡 | `_git_commit_args` discards every word before the first Git basename, including text-producing commands. With a coarse commit inside `bash -c`, an unrelated outer `echo git commit -s` becomes a sign-off denial. Restrict recovery to coarse source texts and preserve command context when identifying Git calls. | hooks/validate_commit_msg.py:204 | 9 | BOB |
| R6 | [1/3] | 🟡 | `_coarse_refusal` materializes every argument sequence before checking the first one. Use `itertools.chain` to combine the existing calls and recovered arguments lazily, preserving order and allowing `any` to stop immediately. | hooks/validate_commit_msg.py:248 | 9 | BOB |
| R7 | [1/3] | 🟡 | `_text_commit_args` creates a complete token list and copies it to append a synthetic separator. Iterate with `finditer` and flush the remaining words after the loop. | hooks/validate_commit_msg.py:217 | 9 | BOB |
| R8 | [1/3] | 🟡 | The existing large coarse-command fixture repeats identical text, allowing cached reparses. Run `TestLargeCommandsFinish` with equally sized coarse commits containing distinct subjects and confirm the dispatcher meets its existing deadline. | hooks/validate_commit_msg.py:206 | 9 | BOB |
| R9 | [1/3] | ⚪ | In a coarsely read command, `f=(a); echo x > "my dir/docs//dev/tmp/a"` passes. The coarse redirect target is cut to `my`, and the fallback searches the raw text with no lower-case or normpath step, so only the unaltered spelling is caught. The truncated-reading fallback has the same limit. Found by reading the code, not executed. | hooks/block_working_document_redirects.py:60 | 4 | BLAKE |
| R10 | [1/3] | ⚪ | A reader in a `function f { ... }` body or a `time { ...; }` group is not at a command position. Executed: `function f { cat /etc/hosts; }; f` and `time { cat /etc/hosts; }` pass, while `f() { cat /etc/hosts; }` is denied. rules/tools.md and the changelog say readers in groups are denied. | hooks/shell_scan.py:739 | 2 | BLAKE |
| R11 | [1/3] | ⚪ | The redirect guard is stricter than "match after `..`, `.` and `//` are resolved". A path with `$`, a backtick or `{` is also matched unresolved, so `docs/dev/tmp/$x/../../a` is denied although it resolves outside. This is deliberate, tested and in the changelog. | hooks/block_working_document_redirects.py:47 | 4 | BLAKE |
| R12 | [1/3] | ⚪ | The revised documentation says unquoted messages are unchecked, but `_COARSE_MSG_RE` captures unquoted values after `=`. Specify that space-separated unquoted values are ignored and update the changelog and module docstring consistently. | rules/development-workflow.md:26 | 12 | BOB |
| R13 | [1/3] | ⚪ | Dispatch IDs `ffa85ba3` and `2c247431` each have two completion records with different elapsed times. The metrics producer belongs to Autopilot and falls outside this guard PRD. | docs/dev/project-management/autopilot/dispatch-metrics.jsonl:1147 | general | BOB |
| R14 | [1/3] | 🟡 | Prior R5, second gap: the text walk does not know here-documents, so an apostrophe in a here-document body ahead of the commit (`don't`) opens a quote that runs to the end and hides the commit. The same three rows after such a here-document are allowed at HEAD, and denied when the body has no apostrophe. Fix: skip here-document bodies before tokenizing, and add a row | hooks/validate_commit_msg.py:217 | 9 | ALICE |

### Auto-dismissed (ledger)

- [BLAKE] 🟡 Commits in a coarsely read command (array, `f(){}`, quoted `${x:-"b"}`) never have their arguments checked (`if not cmd.coarse`), although the spec says each `commit` GitCall is read and the whole-text search is an addition ("too"). Executed, all pass: `a=(1); git commit -m wip`, `a=(1); git commit -am Bad`, `files=(a b); git commit -m $'Bad subject'`, `x=${A:-"b"}; git commit -m wip`, `a=(1); git commit -m "fix: a" && git commit -m "Bad"`. The old `extract_messages`/`MSG_FLAG_RE` path survives as `_coarse_messages`/`_COARSE_MSG_RE`. The module docstring and rules file call this "by design"; the PRD does not. | File: hooks/validate_commit_msg.py:289 — accepted by the approved design (a coarse reading blanks quotes, so its words cannot give the message; no weaker than the base); the false document claim is fixed under R6
- [BLAKE] 🟡 A grouped short flag that ends in a value flag still hides the reader, because `peel_words` matches only the exact token and takes the value as the command word. Executed, all pass: `sudo -nu root cat f`, `sudo -Eu root cat f`, `xargs -0n 1 cat`, `xargs -0I {} cat {}`, `timeout -vk 1 5 grep x`. The PRD table and its "glued value" sentence do not cover groups, so this is a gap against the PRD's goal, not against a listed row. | File: hooks/shell_parse.py:250 — single-voice; confirmed by execution, but the PRD fixes the rule to whole words of the flag table; no verdict got weaker
- [BLAKE] ⚪ `ps` with a grouped `-p` (`while ps -fp 1; do sleep 1; done`, also `-ep`, `-Ap`) is not seen as a process check, because only arguments that start with `-p` or `--pid` match. Found by reading the code, not executed. | File: hooks/block_poll_loops.py:87 — single-voice

## Alice

Four findings. Full text: `docs/dev/tmp/alice-output-00028c2.txt`. She tested the missing coverage by mutation in a copy.

R1: fail
R2: fail
R3: pass
R4: pass
R6: pass
R7: pass
R8: pass
R9: fail
R10: pass
R11: pass
R12: pass
R13: pass

## Blake

Six findings, three of them auto-dismissed by the ledger. Full text: `docs/dev/tmp/blake-output-00028c2.txt`. He did not run the tests on Python 3.10 and 3.13.

B1: fail
B2: pass
B3: pass
B4: pass
B5: pass
B6: pass
B7: pass
B8: pass
B9: pass
B10: pass
B11: pass
B12: pass
B13: pass
B14: pass
B15: pass
B16: pass
B17: pass
B18: pass
B19: pass

## Bob

Codex, doubt and de-slop lens, resumed thread. FIX: 7, VERIFY: 1 (run above, not queued), KNOWN: 1.

R1: fail
R2: pass
R3: pass
R4: fail
R6: pass
R7: pass
R8: pass
R9: fail
R10: pass
R11: pass
R12: pass
R13: pass
D1: pass
D2: pass
D3: pass
D4: pass
D5: pass

Verdict: 14 findings
Tests: 1305 passed, 0 failed, 0 skipped (suite run this cycle with dev/bin/release-checks, exit 0; count read from the unittest summary in the gate log)
