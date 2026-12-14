---
prd: docs/dev/project-management/prds/wip/00011-extract-shared-shell-parser-v1.md
review: 1
date: 2026-12-14
head_sha: 7ba9378b4ac6d886fe57df8482f851d856c91380
codex_thread_id: 01a27474-d1b4-7dc0-8cb7-3650b1e16af1
reviewers: alice,blake,bob
agents:
  alice: available
  blake: available
  bob: available
  carl: unavailable
dispatch_rows:
  bob: 8ae1614e
  carl: 47ea7357
---

# Review: 00011-extract-shared-shell-parser-v1

Diff range: `19ecc9464aa5e86898b44a8efce7bba6b445a363..7ba9378b4ac6d886fe57df8482f851d856c91380` (full - the PRD's whole work range)

codex_rung_guard: not fired

## Review Summary

Reviewed: 7 completed tasks
PRDs checked: 00011-extract-shared-shell-parser-v1.md

### Agent Status
- Alice: available (native Claude subagent, consensus lens)
- Blake: available (native Claude subagent, blind/PRD-only lens)
- Bob: available (codex, doubt rubric D1-D5 + de-slop)
- Carl: unavailable: copilot backend returned "You have exceeded your monthly quota" (exit 1) on the first dispatch and on its one retry; native `gemini` CLI does not resolve, so no alternative route. Not latched for the batch (exit 1 is a runtime failure, not exit 4).

Consensus is scored over the 3 reviewers that ran.
Engram pack: ok. Mechanical checks: 188 test functions scanned in 4 files, no tautological shapes found; fail-first replay skipped (no pytest available for a per-file replay).
No verification-check queue was written: the one VERIFY item (R24) names no exact runnable command (not queued: command shape).

## Consolidated Findings

| Ref | Consensus | Severity | Issue | File | Task | Found By |
|-----|-----------|----------|-------|------|------|----------|
| R1 | [2/3] | 🟠 | Command substitution inside double quotes bypasses the redirect guard. `_is_nested_shell_payload` only turns strict on a shell or `eval` token, so a redirect inside `$(...)` or backticks within a quoted span now counts as quoted text. I ran the hook: `echo "$(echo x > docs/dev/tmp/y)"` and ``echo "`echo x > docs/dev/tmp/y`"`` both exit 0, and both were blocked before the migration. `watch "..."` and `fish -c "..."` also exit 0. This is the same hole the function's docstring says it exists to close. Simpler fix: set `spans` to empty (strict) whenever a double-quoted span holds `$(` or a backtick, and add a test for it. | hooks/block_working_document_redirects.py:37 | 4 | ALICE, BOB |
| R2 | [2/3] | 🟡 | `assumptions.md` was overwritten wholesale again. The diff drops the PRD 00008 and PRD 00010 sections and replaces them with "Per-plan. Current plan: PRD 00011". The PRD 00010 cycle-1 rework restored this exact history after the same defect. Restore the earlier sections and append PRD 00011 under its own heading. | docs/dev/project-management/meta/assumptions.md:1 | general | ALICE, BOB |
| R3 | [2/3] | 🟡 | `first_binary("timeout -k 5 10 grep pat")` returns `10`, and `timeout -s KILL 5 grep` returns `5`. The `BARE_POSITIONAL_WRAPPERS` loop skips flags without their separate-token values, so a deny-table binary behind a `timeout` that uses value flags is missed. It is the same class as the already-deferred `sudo -u root rm` item, but `timeout` is not named there. Add `timeout` to the deferred value-flag-table item. | hooks/shell_parse.py:163 | 1 | ALICE, BLAKE |
| R4 | [1/3] | 🟠 | The nested-shell check misses shell names adjacent to a pipe because `shlex.split` leaves the pipe attached to the shell name. Detect shell commands at operator boundaries and test the existing pipe-to-shell case without spaces around the pipe. | hooks/block_working_document_redirects.py:37 | 4 | BOB |
| R5 | [1/3] | 🟡 | `test_unparseable_quoting_fails_closed_and_blocks` cannot detect the fail-closed branch. `echo "x > docs/dev/tmp/y` has no closing quote, so `quoted_spans` finds no span and the redirect blocks even if `tokenize() is None` returned False. Use input where shlex fails but the regex still finds a span, for example `echo '"x > docs/dev/tmp/y"`. Then mutating the `return True` in `_is_nested_shell_payload` makes the test fail. | hooks/tests/test_block_working_document_redirects.py:115 | 4 | ALICE |
| R6 | [1/3] | 🟡 | Several added redirect tests pass against the pre-change hook and exercise no changed logic, so they do not guard the diff. Examples are `test_unrelated_hook_disabled_still_blocks_redirect` (is_disabled path), `test_dry_run_previews_redirect_block_without_blocking` (substring asserts hold either way), and the `test_blocks_every_write_shape_into_working_trees` cases. Drop them, or keep only the cases that fail if the carve-out is widened, such as a redirect operator that sits outside the quotes. | hooks/tests/test_block_working_document_redirects.py:296 | 4 | ALICE |
| R7 | [1/3] | 🟡 | Contract drift from the design doc, which says the exported surface is "exactly" the listed names. The module exports an extra `peel_command`, and `_peel` was moved out of `prefer_tools.py`. The build ledger records the `peel_command` move as a deliberate fix of the `_peel` duplication, and the reviewed PRD does not authorize it. Record it in the PRD or design doc so the surface is intentional. | hooks/shell_parse.py:163 | general | ALICE |
| R8 | [1/3] | 🟡 | `_is_nested_shell_payload` replaced the `_is_shell_c_or_eval` dash-flag scan that the task contract specified verbatim. The ledger documents the reason: the flag scan allowed `echo "..." | bash`. The extra strictness is justified, but the PRD and design doc still describe the old behavior. Update them, since `eval`/shell-token strictness is now the contract. | hooks/block_working_document_redirects.py:37 | 4 | ALICE |
| R9 | [1/3] | 🟡 | Value-taking flags on generic wrappers are not peeled. `sudo -u root cat f` resolves to `root`, `env -u X cat f` to `X`, and `xargs -I {} cat {}` to `{}`. The result is a bypass of prefer_tools. This is inherited behavior (the peel skips only an adjacent quoted value). Even so, the PRD lists first-binary resolution through wrappers as the point of the module. | hooks/shell_parse.py:187 | 2 | BLAKE |
| R10 | [1/3] | 🟡 | `WRAPPERS` does not match the PRD's definition. The PRD says the wrapper set is today's `xargs, time, nice, sudo, command, env` plus `timeout, nohup, stdbuf, doas`. In the code, `WRAPPERS` omits `nice` and `timeout`, which sit in the new `OPERAND_WRAPPERS` and `BARE_POSITIONAL_WRAPPERS`. `WRAPPERS` is an exported symbol, and a consumer that tests `"timeout" in WRAPPERS`, or the `_wrapped_by_xargs` logic, sees a different set than specified. The test at hooks/tests/test_shell_parse.py:18 pins the divergent set. | hooks/shell_parse.py:57 | 1 | BLAKE |
| R11 | [1/3] | 🟡 | Scope beyond the spec in `block_working_document_redirects`. The PRD says to keep REDIRECT_RE/TEE_RE and discard matches whose start falls inside a quoted span. The code adds `_is_nested_shell_payload`, which imports `basename` and `tokenize` and uses a coarse any-shell-token heuristic to disable the carve-out. Examples are `bash -c "echo x > docs/dev/tmp/y"` and `echo ... | bash`. This is security-positive, but it is unspecified behavior. It also changes the outcome for a quoted redirect in any command that contains a shell token. For example, `git commit -m "a > docs/dev/tmp/"` inside a `bash` invocation is still blocked. | hooks/block_working_document_redirects.py:37 | 3 | BLAKE |
| R12 | [1/3] | 🟡 | A shell name anywhere in the argument list disables the A7 exemption. A commit with the quoted A7 message and a pathspec named `bash` still blocks. Limit the strict check to shell command positions and add a commit-pathspec test. | hooks/block_working_document_redirects.py:37 | 4 | BOB |
| R13 | [1/3] | 🟡 | Keeping the closing backtick in the segment changes an argument-free command word such as `cat` to `cat` plus a backtick. The old splitter handed `cat` to the deny table. End the inner segment at its closing backtick and test an argument-free substitution. | hooks/shell_parse.py:107 | 3 | BOB |
| R14 | [1/3] | 🟡 | `_TOKEN_RE` repeats both quote alternatives from `_QUOTED_RE`, so quote handling can still drift inside the shared parser. Compose the token regex from `_QUOTED_RE.pattern` with the same grouping. | hooks/shell_parse.py:81 | 7 | BOB |
| R15 | [1/3] | 🟡 | The fd-duplication check copies the entire command prefix to inspect one character. Compare the preceding character directly and retain the existing checks for `>&` and `<&`. | hooks/shell_parse.py:107 | 1 | BOB |
| R16 | [1/3] | 🟡 | The backslash test uses only unmatched quotes, so it passes even if the regex mistakes an escaped quote for an opener. Add balanced escaped-quote cases to check whether the parser invents a quoted span. | hooks/tests/test_shell_parse.py:66 | 1 | BOB |
| R17 | [1/3] | ⚪ | The deferred ledger entry "prefer_tools `_peel` duplicates `first_binary`, deferred to task 7" is stale, because task 7 fixed it with `peel_command`. Mark it resolved or remove it, so it does not resurface as an open item. | docs/dev/project-management/autopilot/deferred/202612141530-deferred.json:32 | 7 | ALICE |
| R18 | [1/3] | ⚪ | `split_segments` carries logic the PRD does not name. It treats `|&` as a `|`, and it skips an `&` right after `>` or `<` (fd-dup such as `2>&1`). It also tracks backtick open/close state. These are defensible, but they are extra and they are not in the PRD's SEPARATORS contract. In particular, the PRD's `&>` risk says `cmd &> file` string-splits into a `> file` segment. That still holds (verified `('&', '>f')`), and a test pins it at hooks/tests/test_shell_parse.py:219. | hooks/shell_parse.py:122 | 1 | BLAKE |
| R19 | [1/3] | ⚪ | The module exports extra public symbols beyond the PRD's list `SEPARATORS, WRAPPERS, quoted_spans, strip_quoted, tokenize, split_segments, split_token_segments, first_binary`. The extras are `peel_command`, `OPERAND_WRAPPERS` and `BARE_POSITIONAL_WRAPPERS`. prefer_tools imports `peel_command` for its xargs and tokens-after-command logic. | hooks/shell_parse.py:163 | general | BLAKE |
| R20 | [1/3] | ⚪ | The sweep claim is satisfied only for regexes. gateguard_fact_force.py keeps a private separator notion, `_SHELL_PUNCTUATION_CHARS = ";&|\n"`, used with `shlex.shlex(punctuation_chars=...)`. It is not a quote or separator regex, and it comes from the earlier PRD 00004 destructive-git scan. The PRD's success metric says "one separator definition exist under hooks/", so a strict rg sweep for separator definitions finds a second one. The PRD's gateguard migration scope was only `_QUOTED_RE`/`_strip_quoted` and bare `shlex.split`. | hooks/gateguard_fact_force.py:217 | 6 | BLAKE |
| R21 | [1/3] | ⚪ | block_working_document_redirects.py keeps `REDIRECT_RE` with its embedded `[^\s&|;]` class. The PRD explicitly tells the implementer to keep REDIRECT_RE, so it is in scope. The success metric ("one separator definition") is still not literally met. | hooks/block_working_document_redirects.py:20 | 3 | BLAKE |
| R22 | [1/3] | ⚪ | `split_segments` does not segment a newline, `(`, `{` or `}` and does not handle `then`/`do` keywords. `cat f\ncat g` resolves to one segment and `(cat f)` resolves to `(cat`. `{ cat f; }` resolves to `{` and `}`. `if true; then cat f; fi` resolves to `then`. All of these are readers that escape denial. They are outside the PRD's stated set, but the PRD sells the module as "one separator definition" for everyone. | hooks/shell_parse.py:27 | general | BLAKE |
| R23 | [1/3] | ⚪ | The deferred ledger still lists duplicate wrapper peeling as open after task 7 moved both callers to `peel_command`. Record the finding as resolved. | docs/dev/project-management/autopilot/deferred/202612141530-deferred.json:31 | 7 | BOB |
| R24 | [1/3] | ⚪ | The supplied release result confirms 607 tests passed at HEAD. Check the fail-first records for the three named A6 tests against the unmigrated `prefer_tools` hook and for the A7 allow test against the unmigrated redirect hook. | N/A | general | BOB |
| R25 | [1/3] | ⚪ | GateGuard exceeds 800 lines. PRD 00010 already deferred the split, and task 6 limits this migration to parser imports and call sites. | hooks/gateguard_fact_force.py:803 | 6 | BOB |
| R26 | [1/3] | ⚪ | The required quote-pattern sweep reports a hit in the commit-message validator. Task 7 records a waiver because that regex extracts a commit-message flag value, which the shared shell parser has no API to replace. | hooks/validate_commit_msg.py:47 | 7 | BOB |

## Alice

[ALICE] 🟠 Command substitution inside double quotes bypasses the redirect guard. `_is_nested_shell_payload` only turns strict on a shell or `eval` token, so a redirect inside `$(...)` or backticks within a quoted span now counts as quoted text. I ran the hook: `echo "$(echo x > docs/dev/tmp/y)"` and ``echo "`echo x > docs/dev/tmp/y`"`` both exit 0, and both were blocked before the migration. `watch "..."` and `fish -c "..."` also exit 0. This is the same hole the function's docstring says it exists to close. Simpler fix: set `spans` to empty (strict) whenever a double-quoted span holds `$(` or a backtick, and add a test for it. | File: hooks/block_working_document_redirects.py:37 | Task: 4
[ALICE] 🟡 `test_unparseable_quoting_fails_closed_and_blocks` cannot detect the fail-closed branch. `echo "x > docs/dev/tmp/y` has no closing quote, so `quoted_spans` finds no span and the redirect blocks even if `tokenize() is None` returned False. Use input where shlex fails but the regex still finds a span, for example `echo '"x > docs/dev/tmp/y"`. Then mutating the `return True` in `_is_nested_shell_payload` makes the test fail. | File: hooks/tests/test_block_working_document_redirects.py:115 | Task: 4
[ALICE] 🟡 Several added redirect tests pass against the pre-change hook and exercise no changed logic, so they do not guard the diff. Examples are `test_unrelated_hook_disabled_still_blocks_redirect` (is_disabled path), `test_dry_run_previews_redirect_block_without_blocking` (substring asserts hold either way), and the `test_blocks_every_write_shape_into_working_trees` cases. Drop them, or keep only the cases that fail if the carve-out is widened, such as a redirect operator that sits outside the quotes. | File: hooks/tests/test_block_working_document_redirects.py:296 | Task: 4
[ALICE] 🟡 `assumptions.md` was overwritten wholesale again. The diff drops the PRD 00008 and PRD 00010 sections and replaces them with "Per-plan. Current plan: PRD 00011". The PRD 00010 cycle-1 rework restored this exact history after the same defect. Restore the earlier sections and append PRD 00011 under its own heading. | File: docs/dev/project-management/meta/assumptions.md:1 | Task: general
[ALICE] 🟡 Contract drift from the design doc, which says the exported surface is "exactly" the listed names. The module exports an extra `peel_command`, and `_peel` was moved out of `prefer_tools.py`. The build ledger records the `peel_command` move as a deliberate fix of the `_peel` duplication, and the reviewed PRD does not authorize it. Record it in the PRD or design doc so the surface is intentional. | File: hooks/shell_parse.py:163 | Task: general
[ALICE] 🟡 `_is_nested_shell_payload` replaced the `_is_shell_c_or_eval` dash-flag scan that the task contract specified verbatim. The ledger documents the reason: the flag scan allowed `echo "..." | bash`. The extra strictness is justified, but the PRD and design doc still describe the old behavior. Update them, since `eval`/shell-token strictness is now the contract. | File: hooks/block_working_document_redirects.py:37 | Task: 4
[ALICE] ⚪ `first_binary("timeout -k 5 10 grep pat")` returns `10`, and `timeout -s KILL 5 grep` returns `5`. The `BARE_POSITIONAL_WRAPPERS` loop skips flags without their separate-token values, so a deny-table binary behind a `timeout` that uses value flags is missed. It is the same class as the already-deferred `sudo -u root rm` item, but `timeout` is not named there. Add `timeout` to the deferred value-flag-table item. | File: hooks/shell_parse.py:163 | Task: 1
[ALICE] ⚪ The deferred ledger entry "prefer_tools `_peel` duplicates `first_binary`, deferred to task 7" is stale, because task 7 fixed it with `peel_command`. Mark it resolved or remove it, so it does not resurface as an open item. | File: docs/dev/project-management/autopilot/deferred/202612141530-deferred.json:32 | Task: 7
R1: pass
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

[BLAKE] 🟡 `timeout` peeling skips only leading `-` tokens, then exactly one bare positional. With a flag that takes a value, `timeout -s KILL 5 grep x` resolves to `5` and `timeout -k 5 10 grep x` resolves to `10`. Both let a denied reader through. I confirmed this by running `first_binary`. The PRD says wrappers with separate-token operands are "handled per wrapper", and only `timeout DURATION` and `nice -n N` are covered. The A6 `timeout` hole is only partly closed. | File: hooks/shell_parse.py:204 | Task: 2
[BLAKE] 🟡 Value-taking flags on generic wrappers are not peeled. `sudo -u root cat f` resolves to `root`, `env -u X cat f` to `X`, and `xargs -I {} cat {}` to `{}`. The result is a bypass of prefer_tools. This is inherited behavior (the peel skips only an adjacent quoted value). Even so, the PRD lists first-binary resolution through wrappers as the point of the module. | File: hooks/shell_parse.py:187 | Task: 2
[BLAKE] 🟡 `WRAPPERS` does not match the PRD's definition. The PRD says the wrapper set is today's `xargs, time, nice, sudo, command, env` plus `timeout, nohup, stdbuf, doas`. In the code, `WRAPPERS` omits `nice` and `timeout`, which sit in the new `OPERAND_WRAPPERS` and `BARE_POSITIONAL_WRAPPERS`. `WRAPPERS` is an exported symbol, and a consumer that tests `"timeout" in WRAPPERS`, or the `_wrapped_by_xargs` logic, sees a different set than specified. The test at hooks/tests/test_shell_parse.py:18 pins the divergent set. | File: hooks/shell_parse.py:57 | Task: 1
[BLAKE] 🟡 Scope beyond the spec in `block_working_document_redirects`. The PRD says to keep REDIRECT_RE/TEE_RE and discard matches whose start falls inside a quoted span. The code adds `_is_nested_shell_payload`, which imports `basename` and `tokenize` and uses a coarse any-shell-token heuristic to disable the carve-out. Examples are `bash -c "echo x > docs/dev/tmp/y"` and `echo ... | bash`. This is security-positive, but it is unspecified behavior. It also changes the outcome for a quoted redirect in any command that contains a shell token. For example, `git commit -m "a > docs/dev/tmp/"` inside a `bash` invocation is still blocked. | File: hooks/block_working_document_redirects.py:37 | Task: 3
[BLAKE] ⚪ `split_segments` carries logic the PRD does not name. It treats `|&` as a `|`, and it skips an `&` right after `>` or `<` (fd-dup such as `2>&1`). It also tracks backtick open/close state. These are defensible, but they are extra and they are not in the PRD's SEPARATORS contract. In particular, the PRD's `&>` risk says `cmd &> file` string-splits into a `> file` segment. That still holds (verified `('&', '>f')`), and a test pins it at hooks/tests/test_shell_parse.py:219. | File: hooks/shell_parse.py:122 | Task: 1
[BLAKE] ⚪ The module exports extra public symbols beyond the PRD's list `SEPARATORS, WRAPPERS, quoted_spans, strip_quoted, tokenize, split_segments, split_token_segments, first_binary`. The extras are `peel_command`, `OPERAND_WRAPPERS` and `BARE_POSITIONAL_WRAPPERS`. prefer_tools imports `peel_command` for its xargs and tokens-after-command logic. | File: hooks/shell_parse.py:163 | Task: general
[BLAKE] ⚪ The sweep claim is satisfied only for regexes. gateguard_fact_force.py keeps a private separator notion, `_SHELL_PUNCTUATION_CHARS = ";&|\n"`, used with `shlex.shlex(punctuation_chars=...)`. It is not a quote or separator regex, and it comes from the earlier PRD 00004 destructive-git scan. The PRD's success metric says "one separator definition exist under hooks/", so a strict rg sweep for separator definitions finds a second one. The PRD's gateguard migration scope was only `_QUOTED_RE`/`_strip_quoted` and bare `shlex.split`. | File: hooks/gateguard_fact_force.py:217 | Task: 6
[BLAKE] ⚪ block_working_document_redirects.py keeps `REDIRECT_RE` with its embedded `[^\s&|;]` class. The PRD explicitly tells the implementer to keep REDIRECT_RE, so it is in scope. The success metric ("one separator definition") is still not literally met. | File: hooks/block_working_document_redirects.py:20 | Task: 3
[BLAKE] ⚪ `split_segments` does not segment a newline, `(`, `{` or `}` and does not handle `then`/`do` keywords. `cat f\ncat g` resolves to one segment and `(cat f)` resolves to `(cat`. `{ cat f; }` resolves to `{` and `}`. `if true; then cat f; fi` resolves to `then`. All of these are readers that escape denial. They are outside the PRD's stated set, but the PRD sells the module as "one separator definition" for everyone. | File: hooks/shell_parse.py:27 | Task: general

Verified as met:
- hooks/shell_parse.py exists and exports the specified signatures. `tokenize(command, *, comments=False)` returns None on ValueError.
- `split_segments` returns (separator, segment) pairs with `""` for the first separator. `$(` and backtick openers split. Quoted separators are skipped.
- `strip_quoted` and `quoted_spans` share one regex.
- prefer_tools uses `split_segments` and `first_binary`. The DENY table is unchanged. The stream rule reads the separator from each pair (hooks/prefer_tools.py:172).
- The three A6 regression tests exist (hooks/tests/test_prefer_tools.py:589, :594, :599).
- block_force_push uses `tokenize` and `split_token_segments`. `is_git_token`, `is_force_flag` and `is_plus_refspec` are untouched. The test file's last change was before this work (576e64a).
- The A7 test exists (hooks/tests/test_block_working_document_redirects.py:227). The redirect hook filters matches by quoted-span offset.
- gateguard imports `strip_quoted` and `tokenize`, with `tokenize(command) or []` at hooks/gateguard_fact_force.py:150. The old `_QUOTED_RE` and `_strip_quoted` are gone.
- CHANGELOG.md:24-27 has `**aegis**:` Fixed entries for the three A6 holes and the A7 false positive.
- The rg sweep shows `_QUOTED_RE` and the SEPARATORS regex only in shell_parse.py. `QUOTED_RE`, `SEGMENT_RE` and `WRAPPERS` are gone from prefer_tools.
- I did not run the suite. pytest is not installed for the system python3, so I could not do a narrow run. The test gate reports exit 0 with no counts.

B1: fail
B2: pass
B3: fail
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
B16: pass
B17: pass
B18: pass
B19: pass

## Bob

FIX:
[BOB] 🟠 The redirect hook suppresses real writes when escaped quotes are paired as a quoted span or a redirect runs inside a command substitution within double quotes. The previous scan blocked those matches. Use shell-aware offsets for the redirect exemption and add regression tests for both cases. | File: hooks/block_working_document_redirects.py:68 | Task: 4
[BOB] 🟠 The nested-shell check misses shell names adjacent to a pipe because `shlex.split` leaves the pipe attached to the shell name. Detect shell commands at operator boundaries and test the existing pipe-to-shell case without spaces around the pipe. | File: hooks/block_working_document_redirects.py:37 | Task: 4
[BOB] 🟡 A shell name anywhere in the argument list disables the A7 exemption. A commit with the quoted A7 message and a pathspec named `bash` still blocks. Limit the strict check to shell command positions and add a commit-pathspec test. | File: hooks/block_working_document_redirects.py:37 | Task: 4
[BOB] 🟡 Keeping the closing backtick in the segment changes an argument-free command word such as `cat` to `cat` plus a backtick. The old splitter handed `cat` to the deny table. End the inner segment at its closing backtick and test an argument-free substitution. | File: hooks/shell_parse.py:107 | Task: 3
[BOB] 🟡 `_TOKEN_RE` repeats both quote alternatives from `_QUOTED_RE`, so quote handling can still drift inside the shared parser. Compose the token regex from `_QUOTED_RE.pattern` with the same grouping. | File: hooks/shell_parse.py:81 | Task: 7
[BOB] 🟡 The fd-duplication check copies the entire command prefix to inspect one character. Compare the preceding character directly and retain the existing checks for `>&` and `<&`. | File: hooks/shell_parse.py:107 | Task: 1
[BOB] 🟡 The backslash test uses only unmatched quotes, so it passes even if the regex mistakes an escaped quote for an opener. Add balanced escaped-quote cases to check whether the parser invents a quoted span. | File: hooks/tests/test_shell_parse.py:66 | Task: 1
[BOB] 🟡 The assumptions update deletes the PRD 00008 and 00010 history, including the record of an earlier restoration. Restore both sections and append PRD 00011. | File: docs/dev/project-management/meta/assumptions.md:3 | Task: general
[BOB] ⚪ The deferred ledger still lists duplicate wrapper peeling as open after task 7 moved both callers to `peel_command`. Record the finding as resolved. | File: docs/dev/project-management/autopilot/deferred/202612141530-deferred.json:31 | Task: 7

VERIFY:
[BOB] ⚪ The supplied release result confirms 607 tests passed at HEAD. Check the fail-first records for the three named A6 tests against the unmigrated `prefer_tools` hook and for the A7 allow test against the unmigrated redirect hook. | File: N/A | Task: general

KNOWN:
[BOB] ⚪ GateGuard exceeds 800 lines. PRD 00010 already deferred the split, and task 6 limits this migration to parser imports and call sites. | File: hooks/gateguard_fact_force.py:803 | Task: 6
[BOB] ⚪ The required quote-pattern sweep reports a hit in the commit-message validator. Task 7 records a waiver because that regex extracts a commit-message flag value, which the shared shell parser has no API to replace. | File: hooks/validate_commit_msg.py:47 | Task: 7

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
R13: fail

D1: pass
D2: pass
D3: pass
D4: pass
D5: pass

Verdict: 26 findings
Tests: 607 passed, 0 failed, 0 skipped (suite run this cycle; dev/bin/release-checks exit 0, counts read from its unittest summary "Ran 607 tests ... OK", which the gate parser does not recognize)
