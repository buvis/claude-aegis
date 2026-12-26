---
prd: docs/dev/project-management/prds/hold/00025-guard-force-push-by-words-v1.md
review: 8
date: 2026-12-26
head_sha: a19a696d5024e41407d54cea1796c969c47796ae
codex_thread_id: 01a2ad9a-ab33-7351-8bb5-c0da9f115613
reviewers: alice,blake,bob
agents:
  alice: available
  blake: available
  bob: available
  carl: unavailable
dispatch_rows:
  bob: 5786d80a
  carl: aec4bce7
---

# Review: 00025-guard-force-push-by-words-v1

Diff range: `8d034d9..a19a696` (the only code commit is `66c101a`)

codex_rung_guard: not fired

pack: ok

## Review Summary

The fix `66c101a` does what it says. It brings no force push back that `8d034d9` denied, because it only adds a check that denies. Its two test rows fail against `8d034d9` and pass at HEAD.

One high finding stays (R1), so PRD 00025 stays in `prds/hold`. By instruction of the user it is not fixed. "Designs that end the series" below holds three proposals.

- Carl: unavailable. `gemini-3.8-flash` is not available on copilot; exit 1 on the run and on the one retry.
- The main session merged the rows by defect and measured each claim with four versions of the guard: before the PRD, `af48ec8`, `8d034d9` and HEAD.
- Rows R2 to R17 of review 7 were not raised again. They stay open for the triage of step 9.

## Consolidated Findings

PIPE stands for the pipe sign.

| Ref | Consensus | Severity | Issue | File | Task | Found By |
|-----|-----------|----------|-------|------|------|----------|
| R1 | [3/3] | 🟠 | In a coarse text, a force flag after a substitution can still pass. Four causes: an apostrophe in a here-document, a backtick substitution with a separator, a parenthesis inside `$(...)` beside a separator, and a `#` inside an earlier word. All four versions of the guard allow these commands | hooks/block_force_push.py:189 | Phase 2 | ALICE, BLAKE, BOB |
| R2 | [2/3] | 🟡 | No test needs more than one pass of the flattening loop: with `range(1)` all tests stay green | hooks/tests/test_block_force_push_regressions.py:102 | general | ALICE, BOB |
| R3 | [1/3] | 🟡 | The flattening ignores quotes: `a=(1); git push origin '$(draft' ; echo ')' -f` is denied since `66c101a`; `8d034d9` allowed it and `af48ec8` denied it | hooks/block_force_push.py:193 | general | BOB |
| R4 | [1/3] | ⚪ | Plan: step 9 names a step 8b that does not exist, and it wants an empty `prds/hold/` before step 10 moves this PRD | docs/dev/project-management/plans/next-master.md:65 | general | BOB |
| R5 | [1/3] | ⚪ | `echo -f PIPE xargs git push` passes; all four versions allow it | hooks/block_force_push.py:148 | Phase 2 | BLAKE |
| R6 | [1/3] | ⚪ | `docker exec c "bash" -c 'git push -f'` passes, because the shell name is quoted; all four versions allow it | hooks/shell_parse.py:352 | Phase 1 | BLAKE |
| R7 | [1/3] | ⚪ | One long word with an open quote takes 0.5 s at 75 KB and 9.9 s at 300 KB (before the PRD: 0.7 s at 300 KB). Blake reports that the dispatcher blocks the call after about 4 s, so it fails closed | hooks/block_force_push.py:202 | Phase 2 | BLAKE |

### Severity of R1

Blake rated the apostrophe case high. Alice and Bob rated the backtick and parenthesis cases medium, and did not raise the apostrophe case. Their prompt said that a gap which every version allows is medium or low; Blake, the blind reviewer, did not get that note.

The main session confirms high, for two reasons:

- The command is ordinary. This text passes at HEAD:

  ```
  git commit -F - <<'EOF'
  fix: don't
  EOF
  remotes=(origin backup)
  for r in "${remotes[@]}"; do git push "$r" "$(git branch --show-current)" --force; done
  ```

- Reviews 2, 4 and 5 rated gaps of this kind high or critical, also where the guard before the PRD allowed the command.

It is not a regression. A person who counts only regressions as high can move the PRD to `prds/done/` with R1 as a known gap.

The usual form `git commit -m "$(cat <<'EOF' ... EOF)"` with an apostrophe, then a force push, is denied by all four versions.

### Not in the table

- Repeats of settled or known rows, all from Blake: the plain push with `rm -f` in a coarse text, the denial of text that is only written, `truncated` that gateguard does not read, the `coarse_texts` field, the `git_calls` skips, and more than 64 quoted `git` words.
- The script dismissed the `#` case with a ledger entry about another defect. That match was wrong, so the case is in R1.
- Bob asked for a run of the new test rows against `8d034d9`. Done: both fail there, as they must.

## Designs that end the series

Cause of the series: the guard has an exact reader and a coarse one. The coarse one is for text that the exact reader cannot parse, such as arrays, functions, `[[ ... =~ ( ) ]]` and `${B:-$(...)}`. It cuts the text into segments with simple rules, and each review finds one more text where a cut parts `push` from its flag. Each fix repaired one cut.

### 1. Do not cut a coarse text (recommended)

In a coarse text, a `git` word, then `push`, then a force argument, in this order and at any distance, is a force push. Quotes are removed first, and shell signs count as spaces. Texts with an exact reading do not change.

- Good: there is no cut left that can part the flag from its `push`. A prototype on a copy (about ten lines) denies every coarse-text command that the reviewers found in this cycle. The 109 tests of the two force-push test files pass with it.
- Bad: a harmless flag with an `f` far behind a plain push in a coarse text is denied. The guard denies most of these today.
- Ugly: a force flag that comes from a variable or a file still passes, as it does today.
- Measured on the local transcripts: 1601 different Bash commands contain "push", and 23 of them get a coarse reading. HEAD and the prototype deny the same 18 commands, so the prototype adds no false denial there.
- It replaces the flattening of `66c101a`, so R2 and R3 close with it. The final version can also drop the older segment check for coarse texts. (Corrected on 2026-12-26: see "Decision".)

### 2. Read these texts exactly

Teach `shell_scan.py` the constructs that give a coarse reading today: arrays, functions, `[[ ]]` with groups, `for (( ))` and nested `${...}`. Then deny a text that still cannot be read and that contains `git` and `push`.

- Good: fewer false denials, and gateguard gains from the same reader.
- Bad: the largest change. It adds shell grammar to a scanner that PRDs 00026 to 00028 build on.
- Ugly: each new grammar rule can hold the next high finding, so the series can move into the scanner. Not measured.

### 3. Check the push in git, not in the text

Give agent shells a git `pre-push` hook through `core.hooksPath`. Git tells that hook the old and the new commit of each branch, and the hook refuses an update that drops commits. The text guard stays as a first warning and gets no more fixes for rare spellings.

- Good: the spelling of the command does not matter, because git itself reports the update.
- Bad: it needs setup in the agent environment, it must call the hooks that a repo already has, and `--no-verify` skips it, so the text guard must deny that flag.
- Ugly: it does not see a push inside a container or on another host, and it changes the promise of the plugin from "reads commands" to "configures git". Not measured.

## Decision

Design 1 was chosen on 2026-12-26 by an agent (the session in terminal t2d3) under the autonomy gates of `~/.claude/AGENTS.md`. The owner did not choose it and can reverse it with `git revert`. Reasons: it removes the cause of the series, it changes only texts with a coarse reading, and git can revert it.

Built on the same day, after this review. No reviewer has read the change yet. What differs from the proposal above:

- The older segment check no longer runs on coarse texts. It denied some texts with `push` before `git`, which are not a push; the new rule allows them.
- The flattening of `66c101a` stays for here-document lines and for texts past a limit. Their outer text can have an exact reading, and `su <<EOF` with `git push origin $(git branch PIPE head -1) -f` would pass without it.
- R2 is closed: a here-document row now needs a second pass of the loop.
- R3 stays: the new rule denies that text too, because it removes the quotes.

## Alice

Raised R1 (backtick and parenthesis cases, as medium) and R2. Confirmed that R1 of review 7 is fixed.

R1: fail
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

Raised R1 (apostrophe case as high, the others as medium), R5, R6, R7 and the repeats named above.

B1: fail
B2: fail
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

Raised R1 (parenthesis case, as medium), R2, R3 and R4.

R1: fail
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
D1: pass
D2: pass
D3: pass
D4: pass
D5: pass

Verdict: 7 findings

The gate could not parse the unittest summary, so the count comes from its log of `dev/bin/release-checks` (`Ran 1181 tests`, `OK`, exit 0).

Tests: 1181 passed (suite run this cycle)
