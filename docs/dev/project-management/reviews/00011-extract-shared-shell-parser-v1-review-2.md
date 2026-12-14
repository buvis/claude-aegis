---
prd: docs/dev/project-management/prds/wip/00011-extract-shared-shell-parser-v1.md
review: 2
date: 2026-12-14
head_sha: cfff1796929e3d531a4a3d6ef6e80bb73886f909
codex_thread_id: 01a27474-d1b4-7dc0-8cb7-3650b1e16af1
reviewers: alice,blake,bob
agents:
  alice: available
  blake: available
  bob: available
  carl: unavailable
dispatch_rows:
  bob: adea1bd2
  carl: e59cb3e6
---

# Review: 00011-extract-shared-shell-parser-v1

Diff range: `7ba9378b4ac6d886fe57df8482f851d856c91380..cfff1796929e3d531a4a3d6ef6e80bb73886f909` (incremental - the cycle-1 rework commits only)

codex_rung_guard: not fired

## Review Summary

Reviewed: 10 completed tasks (cycle-1 rework: tasks 8, 9, 10)
PRDs checked: 00011-extract-shared-shell-parser-v1.md

### Agent Status
- Alice: available (native Claude subagent, consensus lens)
- Blake: available (native Claude subagent, blind/PRD-only lens)
- Bob: available (codex, doubt rubric D1-D5 + de-slop; codex thread resumed from cycle 1)
- Carl: unavailable: the copilot backend returned "You have exceeded your monthly quota" (exit 1) on the first dispatch and on its one retry; native `gemini` does not resolve, so there is no alternative route. Not latched for the batch (exit 1 is a runtime failure, not exit 4), so a later batch tries him again.

Consensus is scored over the 3 reviewers that ran.
Engram pack: ok. Mechanical checks: 36 test functions scanned in 1 test file, no tautological shapes found; fail-first replay skipped (no pytest available for a per-file replay).
No verification-check queue was written: Bob's VERIFY bucket is empty this cycle.
No carry-forward: cycle 1 wrote no checks queue.

## Consolidated Findings

| Ref | Consensus | Severity | Issue | File | Task | Found By |
|-----|-----------|----------|-------|------|------|----------|
| R1 | [2/3] | 🟡 | The new `$(` / backtick check in `_is_nested_shell_payload` also scans single-quoted spans. Substitution never runs inside single quotes, so this is a false positive that reopens the A7 fix for ordinary commit messages. I ran `_is_nested_shell_payload` on a single-quoted message with a markdown-backtick redirect example. The input was `git commit -m 'block `> docs/dev/tmp/` redirects'`, and it returned True (strict), so the hook blocks. Backticks in commit messages are common in this repo. Fix: apply the `$(`/backtick test only to spans that start with `"` (`cmd[start] == '"'`), and add an allow test for the single-quoted case. The double-quoted cases stay strict, which is correct. | hooks/block_working_document_redirects.py:58 | 8 | ALICE, BOB |
| R2 | [2/3] | 🟡 | The span loop slices `cmd[start:end]` twice and calls `quoted_spans(cmd)` again in `main()` (line 82). Behavior-preserving cleanup: `any(("$(" in s or "`" in s) for s in spans if ...)`, or compute the spans once and pass them in. | hooks/block_working_document_redirects.py:58 | 8 | ALICE, BOB |
| R3 | [1/3] | 🟠 | `first_binary` can be fooled by wrapper value-flags, so the A6 `timeout` hole is only partly closed. I ran these: `timeout -k 1 5 grep x` gives `5`, `xargs -n 1 cat` gives `1`, `sudo -u root cat f` gives `root`, `env -u FOO cat f` gives `FOO`. Each hides a denied reader (grep or cat) and prefer_tools fails open. Spec: "Wrappers whose flags ... take separate-token operands are handled per wrapper". Only `nice -n` and the bare `timeout DURATION` positional are handled. | hooks/shell_parse.py:163 | 1 | BLAKE |
| R4 | [1/3] | 🟠 | Task 8 closes the two tested substitution cases, but escaped quote delimiters can still make `quoted_spans` hide an active redirect. Both tokenization passes can succeed, so the strict fallback never runs. Use escape-aware quote boundaries for the redirect exemption and add a regression test with balanced escaped delimiters. | hooks/block_working_document_redirects.py:82 | 8 | BOB |
| R5 | [1/3] | 🟠 | The nested-payload fix still misses the `fish -c` and shell-executing `watch` cases recorded in cycle 1. Neither reaches the new strict branches. Recognize those execution forms and add regression tests for both. | hooks/block_working_document_redirects.py:65 | 8 | BOB |
| R6 | [1/3] | 🟡 | The regex quote model lets an apostrophe in prose swallow a redirect. For `echo it's > docs/dev/tmp/x; echo 'y'`, the span `'s > docs/dev/tmp/x; echo '` contains the operator, so the redirect is skipped and allowed. This follows the spec's regex-only design and is not caught by the nested-shell guard, but it is a new fail-open path (read from the code; I could not run it because aegis blocked my probe command). | hooks/block_working_document_redirects.py:82 | 4 | BLAKE |
| R7 | [1/3] | 🟡 | Both dispatch logs record two terminal events each for the same Bob and Carl dispatch IDs, with conflicting elapsed times. Emit one terminal event per dispatch ID and keep retries under their own IDs. | docs/dev/project-management/autopilot/dispatch-metrics.jsonl:444 | general | BOB |
| R8 | [1/3] | ⚪ | The last pipe subcase leaves a space before `bash`, so the cycle-1 tokenizer already sees `bash` as a separate token and blocks. Keep the two cases with `bash` glued to the pipe in the regression test. | hooks/tests/test_block_working_document_redirects.py:129 | 8 | BOB |

Consolidation note: `consolidate_findings.py` merged row 2's citations after suffix stripping (`hooks/block_working_document_redirects.py:58 ~ :82`); both reviewers describe the same duplicate `quoted_spans(cmd)` call.

### Auto-dismissed (ledger)

- [BLAKE] 🟠 Success metric "one separator definition under hooks/" is not met. gateguard still defines its own separator set (`_SHELL_PUNCTUATION_CHARS = ";&|\n"`) and its own shlex.shlex splitter in `_punctuation_aware_tokens`, and it keeps `import shlex`. It is not on `SEPARATORS`, and the Phase 2 rg sweep would find it. The spec only named the bare `shlex.split` at gateguard's old :107 for replacement. The success metric and the Phase 1 exit criterion ("no hook defines its own ... separator") still read as violated. | File: hooks/gateguard_fact_force.py:217 — single-voice [1/3] medium/low finding, no second reviewer raised it
- [BLAKE] 🟡 The redirect hook adds an unspecified nested-shell carve-out guard, `_is_nested_shell_payload`. The spec says to discard any match whose start offset falls inside a quoted span, nothing more. The guard disables the carve-out for any command with a shell or `eval` token, or with `$(` or a backtick inside a quoted span. Two cases follow. `bash scripts/a.sh -m "x > docs/dev/tmp/"` is still blocked. `echo "$(date) > docs/dev/tmp/x"` is also still blocked. Both are the A7-style false positive the spec wanted closed. It is a deliberate security hardening, but it is scope creep beyond the PRD (the CHANGELOG documents it), and it also pulls `tokenize` and `split_segments` into that hook. | File: hooks/block_working_document_redirects.py:37 — single-voice [1/3] medium/low finding, no second reviewer raised it
- [BLAKE] ⚪ Extra API beyond the spec's Exports list: `peel_command`, `OPERAND_WRAPPERS`, `BARE_POSITIONAL_WRAPPERS`. Extra behavior beyond the spec: a `|&` operator folded into `|`, `&` after `>` or `<` treated as fd-duplication (`2>&1`, not a separator), and backtick open/close pairing. All of it is tested, and some of it is needed to keep the stream rule correct, but none of it is in the PRD. | File: hooks/shell_parse.py:45 — single-voice [1/3] medium/low finding, no second reviewer raised it

Gate note on the first dismissal: the script's reason line reads "single-voice medium/low", but the matched ledger entry is cycle 1's ⚪ gateguard separator finding (`hooks/gateguard_fact_force.py:217`), discarded there. Blake re-raised the same fact at a higher severity. The decision gate treats it as a **settled deferral** on issue text plus file, not as a single-voiced HIGH, and the dismissal stands for that reason.

## Alice

[ALICE] 🟡 The new `$(` / backtick check in `_is_nested_shell_payload` also scans single-quoted spans. Substitution never runs inside single quotes, so this is a false positive that reopens the A7 fix for ordinary commit messages. I ran `_is_nested_shell_payload` on a single-quoted message with a markdown-backtick redirect example. The input was `git commit -m 'block `> docs/dev/tmp/` redirects'`, and it returned True (strict), so the hook blocks. Backticks in commit messages are common in this repo. Fix: apply the `$(`/backtick test only to spans that start with `"` (`cmd[start] == '"'`), and add an allow test for the single-quoted case. The double-quoted cases stay strict, which is correct. | File: hooks/block_working_document_redirects.py:58 | Task: 8
[ALICE] ⚪ The span loop slices `cmd[start:end]` twice and calls `quoted_spans(cmd)` again in `main()` (line 82). Behavior-preserving cleanup: `any(("$(" in s or "`" in s) for s in spans if ...)`, or compute the spans once and pass them in. | File: hooks/block_working_document_redirects.py:58 | Task: 8

Alice's verification of the cycle-1 findings:
- R1 (command substitution in quotes): resolved. `echo "$(echo x > …)"` and the backtick form are strict. The new test `test_redirect_inside_command_substitution_in_quotes_still_blocked` would have failed on the old code, where both commands exited 0.
- R4 (shell name adjacent to a pipe): resolved. Per-segment tokenizing via `split_segments` detects `"..."|bash`, `&&bash`, `|& bash`, `| /bin/bash`, `| env bash`, `| sudo bash` and `xargs ... sh -c`. `| python3` and `| tee` stay carved out, as designed.
- R2 (assumptions.md): resolved. The PRD 00008 and 00010 sections are restored and PRD 00011 sits under its own heading.
- R3 (timeout value flags): resolved as a deferred-record update. The deferred JSON now names `timeout -k/-s` in the finding and in the proposed next action.
- Tests: `test_block_working_document_redirects.py` runs 36 tests, all OK. Alice ran that file only, not the full suite.
- Settled decisions: none re-raised.

R1: pass
R2: pass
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

[BLAKE] 🟠 Success metric "one separator definition under hooks/" is not met. gateguard still defines its own separator set (`_SHELL_PUNCTUATION_CHARS = ";&|\n"`) and its own shlex.shlex splitter in `_punctuation_aware_tokens`, and it keeps `import shlex`. It is not on `SEPARATORS`, and the Phase 2 rg sweep would find it. | File: hooks/gateguard_fact_force.py:217 | Task: general
[BLAKE] 🟠 `first_binary` can be fooled by wrapper value-flags, so the A6 `timeout` hole is only partly closed. I ran these: `timeout -k 1 5 grep x` gives `5`, `xargs -n 1 cat` gives `1`, `sudo -u root cat f` gives `root`, `env -u FOO cat f` gives `FOO`. Each hides a denied reader (grep or cat) and prefer_tools fails open. | File: hooks/shell_parse.py:163 | Task: 1
[BLAKE] 🟡 The redirect hook adds an unspecified nested-shell carve-out guard, `_is_nested_shell_payload`. The spec says to discard any match whose start offset falls inside a quoted span, nothing more. | File: hooks/block_working_document_redirects.py:37 | Task: 4
[BLAKE] 🟡 The regex quote model lets an apostrophe in prose swallow a redirect. For `echo it's > docs/dev/tmp/x; echo 'y'`, the span `'s > docs/dev/tmp/x; echo '` contains the operator, so the redirect is skipped and allowed. | File: hooks/block_working_document_redirects.py:82 | Task: 4
[BLAKE] ⚪ Extra API beyond the spec's Exports list: `peel_command`, `OPERAND_WRAPPERS`, `BARE_POSITIONAL_WRAPPERS`. Extra behavior beyond the spec: a `|&` operator folded into `|`, `&` after `>` or `<` treated as fd-duplication, and backtick open/close pairing. | File: hooks/shell_parse.py:45 | Task: general

Blake's all-clear notes: `shell_parse.py` exports all specified symbols with the specified signatures. `tokenize` returns None on ValueError. `split_segments` returns (separator, segment) pairs with `""` first. `strip_quoted` and `quoted_spans` share one regex. prefer_tools has no private QUOTED_RE, SEGMENT_RE, WRAPPERS or `first_meaningful_token`, and keeps the stream rule on the pairs. block_force_push uses `tokenize(comments=True)`, `split_token_segments`, and None means allow. The CHANGELOG has the A6 and A7 entries under Fixed with the `**aegis**:` prefix (CHANGELOG.md:24). His probe of `/bin/cat file`, `sleep 1 & cat file` and `timeout 5 grep pat .` showed all three resolving to a denied binary.

B1: fail
B2: pass
B3: pass
B4: pass
B5: pass
B6: fail
B7: pass
B8: pass
B9: pass
B10: pass
B11: pass
B12: pass
B13: pass
B14: pass
B15: pass
B16: fail
B17: pass
B18: pass
B19: pass

## Bob

FIX:
[BOB] 🟠 Task 8 closes the two tested substitution cases, but escaped quote delimiters can still make `quoted_spans` hide an active redirect. Both tokenization passes can succeed, so the strict fallback never runs. Use escape-aware quote boundaries for the redirect exemption and add a regression test with balanced escaped delimiters. | File: hooks/block_working_document_redirects.py:82 | Task: 8
[BOB] 🟠 The nested-payload fix still misses the `fish -c` and shell-executing `watch` cases recorded in cycle 1. Neither reaches the new strict branches. Recognize those execution forms and add regression tests for both. | File: hooks/block_working_document_redirects.py:65 | Task: 8
[BOB] 🟡 The substitution check treats literal `$(` and backticks inside single quotes as executable, so a commit message containing shell documentation can lose the A7 exemption. Check for active substitutions and add a single-quoted allow case. | File: hooks/block_working_document_redirects.py:58 | Task: 8
[BOB] 🟡 Non-strict commands compute `quoted_spans(cmd)` twice. Compute the spans once in `main` and pass them to `_is_nested_shell_payload`. | File: hooks/block_working_document_redirects.py:82 | Task: 8
[BOB] ⚪ The last pipe subcase leaves a space before `bash`, so the cycle-1 tokenizer already sees `bash` as a separate token and blocks. Keep the two cases with `bash` glued to the pipe in the regression test. | File: hooks/tests/test_block_working_document_redirects.py:129 | Task: 8
[BOB] 🟡 Both dispatch logs record two terminal events each for the same Bob and Carl dispatch IDs, with conflicting elapsed times. Emit one terminal event per dispatch ID and keep retries under their own IDs. | File: docs/dev/project-management/autopilot/dispatch-metrics.jsonl:444 | Task: general

VERIFY:
- (none)

KNOWN:
- (none)

R1: fail
R2: fail
R3: pass
R4: fail
R6: pass
R7: fail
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

## Carl

Carl: unavailable (copilot backend `gemini-3.8-flash` returned "You have exceeded your monthly quota", exit 1, on the dispatch and on its one retry; native `gemini` CLI does not resolve). No UI/design lens this cycle. Not latched for the batch.

Verdict: 8 findings
Tests: 609 passed, 0 failed, 0 skipped (suite run this cycle; dev/bin/release-checks exit 0, counts read from its unittest summary "Ran 609 tests ... OK", which the gate parser does not recognize)
