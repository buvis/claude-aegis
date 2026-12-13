---
prd: docs/dev/project-management/prds/wip/00006-fix-prefer-tools-stream-false-positives-v1.md
review: 1
date: 2026-12-13
head_sha: ac08cc956b7d15fcd981440980eee83d31f585cd
codex_thread_id: 01a270ba-a6c4-7d82-b06a-f902e458f053
reviewers: alice,blake,bob,carl
agents:
  alice: available
  blake: available
  bob: available
  carl: available
dispatch_rows:
  bob: 4c3d5c55
  carl: 5157e10b
---

# Review: 00006-fix-prefer-tools-stream-false-positives-v1

Diff range: `8c7b596f4fd7a32f18c4e3069dc99d40f1365d22..ac08cc956b7d15fcd981440980eee83d31f585cd`

codex_rung_guard: not fired

Consensus engine: legacy. Pack: ok. Consolidation: `consolidate_findings.py` (no ledger — cycle 1).
Note: R7 and R9 are the same finding (the grep-in-pipe message naming the Grep tool, `hooks/prefer_tools.py:53`), raised independently by Blake and Bob. `consolidate_findings.py` did not merge them (wording differs too much), so the decision gate merged them by hand: R7 carries the two-reviewer consensus and the fix task, R9 is discarded as its duplicate.
Note: the consolidator merged R2's citations after suffix stripping (`hooks/prefer_tools.py:79 ~ hooks/prefer_tools.py:150`).
Note: Carl ran on copilot but his sandbox denied every read of `hooks/prefer_tools.py` and every test run; his all-clear rests on the inlined context and diff only, so weight his single consensus vote accordingly.
Verification-check queue: Bob's single VERIFY item is **not queued: command shape** (it asks for a replay of two named tests against revision `8c7b596f4fd7`, which is not one runnable project command). `00006-...-checks-1.json` is therefore empty.

## Consolidated Findings

| Ref | Consensus | Severity | Issue | File | Task | Found By |
|-----|-----------|----------|-------|------|------|----------|
| R1 | [2/4] | 🟠 | Regression: the walker now gives `first_meaningful_token` the RAW segment, so a quoted value with a space hides the denied binary. `FOO="a b" cat f` and `sudo -u "a b" cat f` now exit 0. The base hook (8c7b596) denied both, because `scan = QUOTED_RE.sub("", cmd)` stripped the quotes first. I ran both versions. The design said `scan`-style stripping must stay for command-word lookup and that only the new stream checks need raw text. The code dropped that, and the design review log wrongly calls the quoted-env limitation "pre-existing". Fix: in `main()` call `first_meaningful_token(QUOTED_RE.sub("", segment))` and keep the raw segment only for `_tokens_after_first`. Add deny tests for the quoted-env and wrapper-flag cases. | hooks/prefer_tools.py:198 | 1 | ALICE, BOB |
| R2 | [2/4] | 🟡 | False positives remain for common stream-trim forms. `cmd | tail -n +2` (also `-c +N`, `--lines +N`) is denied because `+2` fails `_HEAD_TAIL_FLAG_RE` and `_COUNT_RE`. `cmd | tail -5 2>/dev/null` is denied because a redirect token counts as an operand. Both are the false positive issue #1 describes. Allow an optional `+` in `_COUNT_RE` and ignore `N>`/`N>&M`/`>file` redirect tokens. Or state the limits in the tools.md bullet and pin them with tests. | hooks/prefer_tools.py:79 | 1 | ALICE, BLAKE |
| R3 | [2/4] | 🟡 | Fail-first replay (MECH) reports 16 touched tests passing at base. The deny-lock tests pass by design. I ran the base hook on the allow cases (`ls | xargs tail -5`, `FOO="a b" cat f`) and they denied there, so the allow-test entries look like a replay artifact. Tests that lock unchanged behavior are fine. | hooks/tests/test_prefer_tools.py:288 | 1 | ALICE, BOB, mech-check |
| R4 | [1/4] | 🟠 | Loophole: a file read can be laundered through `xargs`. `ls | xargs tail -5` and `find . -name x | xargs head -3` are allowed. `_peel` skips the `xargs` wrapper, `first` becomes tail/head, the separator is `|`, and the rest tokens are flags only. xargs feeds the piped names to tail/head as file operands. Base denied both. `cmd | sudo tail -n 20` is fine, since sudo does not turn stdin into operands. Fix: deny when the peeled wrappers include `xargs` (for example have `_peel` expose the wrapper tokens), and add a test. | hooks/prefer_tools.py:204 | 1 | ALICE |
| R5 | [1/4] | 🟠 | The stream exception treats `xargs` as a transparent wrapper. `xargs` reads arguments from the pipe and can pass filenames to `head` or `tail`, so a flag-only segment can still read files. | hooks/prefer_tools.py:204 | 1 | BOB |
| R6 | [1/4] | 🟡 | Simplification: the same helper chain is split across `_peel` / `_tokens_after_first`, and `_tokens_after_first` hides a `.rstrip(")")` that only exists to serve `x=$(cmd | tail -5)`. Move that stripping into `_is_stream_consumer`'s caller, or document the trade-off in the docstring. Behavior is unchanged either way. | hooks/prefer_tools.py:146 | 1 | ALICE |
| R7 | [2/4] | 🟡 | The grep-in-pipe deny message names the Grep tool ("The native Grep tool is unavailable in this build"), but the Phase 1 acceptance says it must not name the Grep tool. It does name `rg <pattern> <path>` and `cmd | rg <pattern>`, so it is followable, and the wording is only a literal violation. No test asserts the Grep tool is absent from the message. | hooks/prefer_tools.py:53 | 4 | BLAKE, BOB |
| R8 | [1/4] | 🟡 | rules/tools.md:7 still says any segment starting with grep/find/cat/head/tail "inside a pipe" is denied. The stream exception only appears later in a bullet at rules/tools.md:21, so the rule text contradicts itself. The grep-to-`rg` stream replacement (`cmd | rg <pattern>`) is also not documented there. | rules/tools.md:7 | 5 | BLAKE |
| R9 | [1/4] | 🟡 | The piped `grep` message names the native Grep tool despite the PRD criterion to omit it. The design template includes that sentence, and the test checks only for the two `rg` forms. | hooks/prefer_tools.py:53 | 1 | BOB |
| R10 | [1/4] | 🟡 | The count-flag matrix omits the required `--lines 20` case and leaves `-c100`, `--bytes=100`, and `--bytes 100` untested. | hooks/tests/test_prefer_tools.py:304 | 1 | BOB |
| R11 | [1/4] | 🟡 | The rewritten stderr-redirect allow test still sits in `TestBlocks` under a deny-message name and duplicates the assertions in the new redirect allow test. | hooks/tests/test_prefer_tools.py:64 | 1 | BOB |
| R12 | [1/4] | 🟡 | The new policy and changelog examples put `file` in the `-n` count slot. The examples describe invalid counts instead of showing the file-reading form that Read replaces. | rules/tools.md:21 | general | BOB |
| R13 | [1/4] | ⚪ | Duplicate deny fixtures: `cargo test && tail f.log` and `cargo test && tail out.log` in the same list cover the same case. Drop one. | hooks/tests/test_prefer_tools.py:413 | 1 | ALICE |
| R14 | [1/4] | ⚪ | The `|&` pipe form is not parsed: `cmd |& tail f` yields the segment `& tail f` with first token `&`, so it is allowed with a file operand. I did not check the pre-change code, but nothing in the diff history I read suggests it was handled before. `cmd | (tail f)` and `cmd | { tail f; }` are likewise not caught. These are launder routes the PRD's risk section anticipates, and I found no adversarial test for them. | hooks/prefer_tools.py:66 | 1 | BLAKE |
| R15 | [1/4] | ⚪ | The implementation goes slightly beyond the PRD's listed flag forms. It adds `-q`/`-v`/`-z` and their long forms, `--bytes`, `--` handling, and wrapper peeling. The additions are defensive, all carry tests, and they sit in the named constant `_HEAD_TAIL_FLAG_RE`, so I count them as acceptable. | hooks/prefer_tools.py:73 | 2 | BLAKE |

## Alice

Consensus lens, implementation-aware. Six findings: two 🟠 (the raw-segment command-lookup regression at `hooks/prefer_tools.py:198`, and the `xargs` launder route), two 🟡 (residual `+N` / redirect false positives; a helper-chain simplification), two ⚪ (replay artifact reading, duplicate deny fixture). She ran both hook revisions to confirm the regression and the loophole.

R1: pass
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

## Blake

Blind lens, PRD-only prompt; he located the implementation himself. Two 🟡 (the grep message still naming the Grep tool against the Phase 1 acceptance; `rules/tools.md:7` contradicting its own later stream-exception bullet) and four ⚪ (`+N` forms, redirect tokens, the `|&` / subshell pipe forms, and scope beyond the PRD's flag list, which he accepts). He verified the separator-aware iteration, the deny-side boundary, the loop-mode advisory suppression and the CHANGELOG entry, and ran `python3 -m unittest` on the hook's test file: 53 tests, OK.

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
B15: fail
B16: pass
B17: pass
B18: pass
B19: pass

## Bob

Doubt lens (D1-D5) plus de-slop, codex, static-only. Seven findings: two 🟠 matching Alice's pair (raw-text command lookup, `xargs` as a transparent wrapper) and five 🟡 on the grep message, the count-flag test matrix, the base-passing replay, a misfiled redirect test, and the invalid `-n file` examples in the policy and changelog.

FIX:
- Preserve command recognition after quoted assignments — hooks/prefer_tools.py:198 — Preserve the previous command lookup semantics while retaining raw operand text for stream checks. Add a deny regression for an assignment with quoted whitespace.
- Exclude argument-building wrappers from the stream exception — hooks/prefer_tools.py:204 — Preserve the deny verdict for `head` and `tail` reached through `xargs`. Add a wrapper regression beside the existing `sudo` allow case.
- Match the piped `grep` acceptance criterion — hooks/prefer_tools.py:53 — Keep both `rg` forms, remove the native Grep sentence, and assert its absence.
- Complete count-flag coverage — hooks/tests/test_prefer_tools.py:304 — Add the four missing forms to the existing `head` and `tail` matrix.
- Consolidate the stderr-redirect tests — hooks/tests/test_prefer_tools.py:64 — Move the `uv sync` case into the stream-allow redirect matrix and remove the duplicate test.
- Use valid file-reading examples — rules/tools.md:21 — Use `tail -n 20 file.log` and the matching `head` form in the policy, changelog, and design.

VERIFY:
- Unexpected base passes for headline stream tests — Replay `test_allows_tail_on_piped_command_output` and `test_allows_head_on_piped_command_output` against hook revision `8c7b596f4fd7` with `NO_LOOP_ENV`. Confirm `run_hook` resolves the base hook and the hook returns exit 2 for both headline commands. (not queued: command shape)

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

Frontend & design specialist on copilot. He read the inlined review context, diff and engram pack, but his sandbox denied every direct read of `hooks/prefer_tools.py` and every attempt to run the tests, so his all-clear is from the staged material only.

[CARL] ✅ No issues found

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

Verdict: 15 findings
Tests: 315 passed, 0 failed (suite run this cycle; `dev/bin/release-checks` exit 0, unittest reported `Ran 315 tests ... OK`, no machine-parsable summary line)
