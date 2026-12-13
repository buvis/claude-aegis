---
prd: 00006-fix-prefer-tools-stream-false-positives-v1.md
cycle: 2
date: 2026-12-13
head_sha: 76bbd46bf7a67af4a175896d80ce25bf9b971726
codex_thread_id: 01a270ba-a6c4-7d82-b06a-f902e458f053
reviewers: alice,blake,bob,carl
scope: incremental
---

# Review: 00006-fix-prefer-tools-stream-false-positives-v1 (cycle 2)

Diff range: `ac08cc956b7d15fcd981440980eee83d31f585cd..76bbd46bf7a67af4a175896d80ce25bf9b971726`
(incremental — cycle 1 reviewed the full `8c7b596..ac08cc9` range)

codex_rung_guard: not fired

pack: ok

Tasks: 4/4 completed. Cycle-1 rework landed as task 4 (`[D1] hooks/prefer_tools.py`).

## Consolidated Findings

| Ref | Consensus | Severity | Issue | File | Task | Found By |
|-----|-----------|----------|-------|------|------|----------|
| R1 | [2/4] | 🟡 | `-n+2` (glued) still denies after a pipe, and so do `--lines=+2` and `-c+5`. `_HEAD_TAIL_FLAG_RE` accepts only `\d*` after `-n`/`-c` and `=\d+` after `--lines`/`--bytes`, so the optional `+` was added only to the separate-token `_COUNT_RE`. `tail -n+2` is a common idiom, and it is the same false-positive class as the prior R2 finding. The forms the prior finding listed (`-n +2`, `-c +5`, `--lines +2`) are fixed and tested. | hooks/prefer_tools.py:73 | 4 | ALICE, BOB |
| R2 | [1/4] | 🟠 | The output-redirect matcher consumes an adjacent input redirect in the same token. Bash applies both redirects, so `head` or `tail` can read from a file while the hook classifies it as reading the pipe. | hooks/prefer_tools.py:185 | 4 | BOB |
| R3 | [1/4] | 🟡 | The redirect skip in `_is_stream_consumer` is tested only on the allow side. Nothing pins that a file operand after a redirect still denies. I ran `cmd \| tail -5 > out.txt file.log` and `cmd \| tail -5 2>/dev/null file.log`; both deny (exit 2), but a refactor could silently open a launder route. Add one or two deny cases next to `test_allows_stdout_redirect_token_after_count_flag`. | hooks/tests/test_prefer_tools.py:426 | 4 | ALICE |
| R4 | [1/4] | 🟡 | The head/tail deny text still tells the agent to run `cmd \| head` / `cmd \| tail` bare or redirect it to a file, but those exact forms are now allowed. A denied `cmd \| tail -n 5 file` therefore gets partly contradictory advice. This conflicts with the Phase 1 exit criterion "No message or rule text contradicts the implemented verdicts". | hooks/prefer_tools.py:41 | Phase 1 | BLAKE |
| R5 | [1/4] | 🟡 | Wrapper peeling assumes every option can consume a following quoted word. In `sudo -n "printf" cat`, `-n` takes no value. The hook skips `printf`, treats its `cat` argument as the command, and wrongly denies it. | hooks/prefer_tools.py:141 | 4 | BOB |
| R6 | [1/4] | 🟡 | The redirect fix still denies a stream trim followed by a shell redirect after `--`. Bash removes redirects before passing arguments to `tail`, so `cmd \| tail -5 -- > out.txt` has no file operand. | hooks/prefer_tools.py:182 | 4 | BOB |
| R7 | [1/4] | 🟡 | `_wrapped_by_xargs` repeats the same `_peel` call used for command lookup. Both results come from the same raw segment. | hooks/prefer_tools.py:166 | 4 | BOB |
| R8 | [1/4] | 🟡 | The new `sudo` allow test repeats the exact command and assertions already covered by `test_allows_wrapper_between_pipe_and_tail`. It passes before the rework. | hooks/tests/test_prefer_tools.py:523 | 4 | BOB, mech-check |
| R9 | [1/4] | ⚪ | The implementation goes beyond the PRD's flag list: `+N` counts, quoted counts, redirect-token skipping, an xargs-wrapper exclusion, and a deny when a `$(`/backtick segment follows. All of it is hardening of the same feature, supported by tests, and I judge it within the intent. I'm flagging it only as scope surface the PRD did not enumerate. | hooks/prefer_tools.py:166 | general | BLAKE |
| R10 | [1/4] | ⚪ | The dispatch log records two terminal events each for the same Bob and Carl dispatch IDs, with different elapsed times. The mirror contains the same duplicate events. | docs/dev/project-management/autopilot/dispatch-metrics.jsonl:187 | general | BOB |
| R11 | [1/4] | 🟡 | [MECH] 3 touched test(s) pass against the pre-change code: test_allows_plus_offset_count_forms_after_pipe, test_allows_stdout_redirect_token_after_count_flag, test_allows_rg_behind_quoted_env_assignment_without_space (the fourth, test_allows_sudo_wrapped_tail_after_pipe_unlike_xargs, is folded into R8). | hooks/tests/test_prefer_tools.py | general | mech-check |

### Auto-dismissed (ledger)

- [BLAKE] 🟡 `cmd |& tail f` is allowed (probed, exit 0, loop mode unset). `SEGMENT_RE` splits on `|` and leaves `& tail f`, whose first token is `&`, not `tail`. It's a way to read a file past the hook. It predates this change (the same hole exists for `|& cat/grep`), but the PRD names creative laundering as a risk and has no test for it. | File: hooks/prefer_tools.py:65 — single-voice
- [BLAKE] ⚪ rules/tools.md still says "Any segment ... that starts with one of these binaries is denied". The stream exception appears only later, in the pipe-patterns list. The rule text is truthful overall, but its headline sentence contradicts the exception. | File: rules/tools.md:7 — single-voice
- [BLAKE] ⚪ `cmd | tail -5 &` (backgrounded) is denied (probed, exit 2). The trailing `&` token is not a flag, so it counts as a file operand. This is a false positive of the kind the PRD set out to remove, but a rare one. | File: hooks/prefer_tools.py:177 — single-voice

## Alice

Consensus lens, implementation-aware. Two findings (one 🟡, one ⚪), no regressions.

Prior findings, verified against the code:

- R1 (quoted env or wrapper flag hides the denied binary): fixed. `TOKEN_RE` keeps a quoted span fused to its token, and `_peel` skips a wrapper flag's quoted value. `FOO="a b" cat f` and `sudo -u "a b" cat f` now deny (exit 2). The fix differs from the suggested `QUOTED_RE.sub` on the segment, but behavior is correct. Deny tests added.
- R2 (`+N` and redirect false positives): fixed for `tail -n +2`, `-c +5`, `--lines +2`, `2>/dev/null`, `1>&2` and `> out.txt`. Allow tests added. The glued `-n+2` remains (R1 this cycle).
- R4/R5 (`xargs` launder): fixed. `_peel` returns the wrappers, and `_wrapped_by_xargs` denies. `ls | xargs tail -5`, `ls | xargs head -3` and `ls | env xargs tail -5` all deny. `cmd | sudo -u "a b" tail -5` and `cmd | sudo tail -n 20` still allow.
- R7 (message names the Grep tool): fixed. `DENY_GREP_PIPE` no longer names the Grep tool, and a test asserts it.

Deny edges probed and still denying: `cmd | tail -5 < f`, `cmd | tail -n +2 f`, `cmd | tail -5 >(cat f)`. `x=$(cmd | tail -5)` and `cmd | tail -5 >>log` still allow. The hooks test file ran 62 tests, OK.

R1: pass
R2: pass
R3: pass
R4: pass
R6: pass
R7: pass
R8: pass
R9: pass
R10: pass
R11: pass
R12: pass
R13: pass

## Blake

Blind lens (PRD only, no diff, no history). Five findings, three of them auto-dismissed against the settled-decisions ledger (above).

Verified:

- Separator-aware `_iter_segments` is in place (hooks/prefer_tools.py:96). Only a `|`-introduced head/tail with no file operand is allowed (hooks/prefer_tools.py:240).
- Allowed: `cargo test | tail -20`, `cmd | head -n -5`, `cmd | tail -5 2>&1`.
- Denied, probed with the loop env unset: `tail -f`/`tail -F` after a pipe, `cmd | tail -n5 file`, `cmd | tail -5 -- f`, `cmd | tail -5 <f`, `cmd | tail "f"`, `cmd | tail $(echo f)`, `cmd && tail f`, `cmd | tail -5 | tail f`.
- The grep pipe message names `rg <pattern> <path>` and `cmd | rg <pattern>`, and does not name the Grep tool (hooks/prefer_tools.py:53, :250).
- The flag forms live in a named constant (hooks/prefer_tools.py:72).
- rules/tools.md:21 documents the stream exception and its rationale.
- CHANGELOG.md:21 has an `**aegis**:` entry under `[Unreleased]` / `### Fixed`.
- `python3 -m unittest hooks.tests.test_prefer_tools` ran 62 tests, all OK.

B1: pass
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

Doubt lens (codex, thread resumed from cycle 1). Seven findings: one 🟠, five 🟡, one ⚪.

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

FIX:
- Preserve input redirects next to output redirects — hooks/prefer_tools.py:185 — Recognize redirect operator boundaries and reject input redirects before skipping output targets. Test adjacent redirects and an ordinary output-only control.
- Preserve the command after a valueless wrapper option — hooks/prefer_tools.py:141 — Consume a quoted value only for wrapper options that take one. Keep the `sudo -u` denial test and add the `sudo -n` allow case.
- Handle shell redirects after `--` — hooks/prefer_tools.py:182 — Classify redirects before applying the end-of-options rule to utility arguments. Pair the output redirect allow case with a literal file operand denial.
- Recognize attached `+N` counts — hooks/prefer_tools.py:72 — Extend the supported attached line and byte count forms and add them to the offset test matrix.
- Reuse the command lookup's wrapper list — hooks/prefer_tools.py:166 — Have `main()` use the command index and wrappers from one `_peel` call. Keep the public `first_meaningful_token()` behavior and the existing operand handling.
- Remove the duplicate `sudo` test — hooks/tests/test_prefer_tools.py:523 — Keep the existing `sudo` allow test and both new `xargs` denial tests.

VERIFY:
- (none)

KNOWN:
- Duplicate dispatch completion events — Correcting the Autopilot telemetry writer is outside the `prefer_tools` rework.

D1: pass
D2: pass
D3: pass
D4: pass
D5: pass

## Carl

Backend `copilot`, model `gemini-3.8-flash`. Frontend & design specialist; this PRD has no UI surface, so he reviewed as a generalist.

`[CARL] ✅ No issues found`

He read the diff and `hooks/prefer_tools.py` in full, ran `python3 -m unittest discover -s hooks/tests` (green), and probed `first_meaningful_token` against the base revision for the quoted-wrapper cases.

R1: pass
R2: pass
R3: pass
R4: pass
R6: pass
R7: pass
R8: pass
R9: pass
R10: pass
R11: pass
R12: pass
R13: pass

Verdict: 11 findings
Tests: 324 passed, 0 failed (suite run this cycle; `dev/bin/release-checks` exit 0, unittest reported `Ran 324 tests ... OK`, no machine-parsable summary line)
