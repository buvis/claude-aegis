---
prd: docs/dev/project-management/prds/wip/00009-add-hook-dry-run-disable-harness-v1.md
review: 1
date: 2026-12-13
head_sha: df54edc7224d963cebcbda888be275c0a5ec8863
codex_thread_id: 01a27123-976e-7c60-b05c-b4b8a98b262e
reviewers: alice,blake,bob,carl
agents:
  alice: available
  blake: available
  bob: available
  carl: available
dispatch_rows:
  bob: fab3ac1d
  carl: 921db0e9
---

# Review: 00009-add-hook-dry-run-disable-harness-v1

Diff range: `b2abd024af578e85cc371c36fb7b569cf3339024..df54edc7224d963cebcbda888be275c0a5ec8863`

codex_rung_guard: not fired

## Review Summary

Reviewed: 8 completed tasks
PRDs checked: 00009-add-hook-dry-run-disable-harness-v1

### Agent Status

- Alice: ✅ Available (Claude subagent, consensus lens)
- Blake: ✅ Available (Claude subagent, blind lens, PRD-only)
- Bob: ✅ Available (codex, doubt lens D1-D5 + de-slop, inlined prompt, exit 0)
- Carl: ✅ Available (gemini-run.sh on copilot backend, exit 0)

Staging notes: engram pack ok. The fail-first replay was skipped (`--replay-cmd`
not passed: this project's suite is `unittest`, not per-file pytest). The
tautological-test scan checked 178 test functions in 6 files and emitted no
`[MECH]` lines. No settled-decisions ledger exists yet (cycle 1), so no
ledger dismissal ran.

## Consolidated Findings

| Ref | Consensus | Severity | Issue | File | Task | Found By |
|-----|-----------|----------|-------|------|------|----------|
| R1 | [3/4] | 🟡 | All five hooks import `from lib.hook_flags import ...`, but `hooks/lib/` has no `__init__.py`, so it is only an implicit namespace package. A regular `lib` package elsewhere on `sys.path` shadows the namespace portion: with `PYTHONPATH` pointing at a directory holding `lib/__init__.py`, `python3 hooks/protect_config.py` dies with `ModuleNotFoundError` and exits 1, a non-blocking hook error, so every protection silently turns off. Fix: add an empty `hooks/lib/__init__.py`, or rename the package. | hooks/lib/hook_flags.py:1 | 1 | ALICE, BLAKE, BOB |
| R2 | [2/4] | 🟡 | Only the disable path is tested in the five hook test files. No test runs a hook under `BUVIS_HOOK_DRY_RUN` and checks that it exits 0 with a `[DryRun]` line. The `ctx` values (`tool`, `target`) each hook builds are also untested, including the new `target = inp.get("file_path", "")` in `hooks/block_suppression_markers.py:64`. A hook that skipped `emit()` at one block site would still pass the suite. Fix: add one subprocess dry-run test per hook on an existing blocking fixture, asserting exit 0 and `[DryRun] <stem> would block:` plus the expected `tool=`/`target=`. | hooks/tests/test_block_suppression_markers.py:101 | 3 | ALICE, BOB |
| R3 | [2/4] | 🟡 | The dry-run branch reads `ctx['tool']` and `ctx['target']` with subscripts, where the design used `ctx.get(..., "")`. A caller that omits a key raises `KeyError`, which exits 1 and is non-blocking, so the dry-run preview crashes instead of printing. Use `.get` with an empty-string default. | hooks/lib/hook_flags.py:49 | 1 | ALICE, CARL |
| R4 | [1/4] | 🟡 | `hooks/tests/test_hook_flags.py` imports the module as top-level `hook_flags` through `sys.path.insert(.../lib)`. The hooks import it as `lib.hook_flags`. So the unit tests never exercise the real import path, and the namespace-package fragility above goes unnoticed. Import it as `from lib.hook_flags import ...` after inserting `hooks/` on `sys.path`, as `test__common.py` does. | hooks/tests/test_hook_flags.py | 2 | ALICE |
| R5 | [1/4] | 🟡 | All three Bash hooks hardcode `tool=Bash` instead of reading the payload's `tool_name`. `prefer_tools` also strips the command before reporting it, so the preview can differ from the original payload. | hooks/prefer_tools.py:232 | general | BOB |
| R6 | [1/4] | 🟡 | The subprocess tests exercise each hook's disable flag in isolation. They do not prove that the other four still block, that a disabled hook exits before reading stdin, or that a real hook emits a dry-run preview. | hooks/tests/test_hook_flags.py:166 | general | BOB |
| R7 | [1/4] | 🟡 | The README promises a preview for every dry-run decision, but `prefer_tools` still emits its JSON advisory for a would-block call in loop mode. It also says the disable warning shows what the hook would have done, although that hook exits before evaluating the call. | README.md:33 | 8 | BOB |
| R8 | [1/4] | 🟡 | Dry-run prints full Bash commands even for allowed calls, exposing any inline credentials and copying raw control characters into stderr. | hooks/lib/hook_flags.py:48 | 1 | BOB |
| R9 | [1/4] | 🟡 | The assumptions ledger replaces prior PRDs' recorded decisions with five entries for PRD 00009. Preserve the prior entries and append the new section. | docs/dev/project-management/meta/assumptions.md:1 | general | BOB |
| R10 | [1/4] | 🟡 | The redirect and config disable tests duplicate their existing subprocess setup. Add an environment argument to each existing `run_hook` helper and use it in the new test. | hooks/tests/test_block_working_document_redirects.py:120 | general | BOB |
| R11 | [1/4] | ⚪ | The task required the module docstring to document both env vars and the adoption pattern (`is_disabled` guard plus `emit`). The shipped docstring is two lines and documents neither. | hooks/lib/hook_flags.py:1 | 1 | ALICE |
| R12 | [1/4] | ⚪ | `ctx["tool"]` is hardcoded to "Bash" in three hooks. The spec says it is the payload `tool_name`. Equivalent in practice for Bash-only hooks, but a literal deviation. | hooks/prefer_tools.py:233 | 1 | BLAKE |
| R13 | [1/4] | ⚪ | The same hardcoded "Bash" appears in two more hooks. | hooks/validate_commit_msg.py:94 | 1 | BLAKE |
| R14 | [1/4] | ⚪ | In loop mode, `prefer_tools` calls `allow_with_advisory`, which exits without going through `emit`. Under `BUVIS_HOOK_DRY_RUN=1` in loop mode, no `[DryRun]` preview is printed for that would-be block. | hooks/prefer_tools.py:253 | 1 | BLAKE |
| R15 | [1/4] | ⚪ | `emit` does not validate `decision`. Any value other than "block" fails open to allow (exit 0), so a typo such as "Block" silently allows. A test pins this behaviour. | hooks/lib/hook_flags.py:42 | 0 | BLAKE |
| R16 | [1/4] | ⚪ | The tests do not cover dry-run through any adopting hook. Dry-run is tested only on `emit` itself. | hooks/tests/test_hook_flags.py | 1 | BLAKE |
| R17 | [1/4] | ⚪ | Dry-run treats any non-empty value, including "0", as on. Documented at README.md:33 and consistent with the spec's "empty/absent -> falsey", but a footgun. | hooks/lib/hook_flags.py:17 | 0 | BLAKE |
| R18 | [1/4] | ⚪ | The project capsule lists PRD 00009 as both in progress and in the backlog. | docs/dev/project-management/meta/project-capsule.md:39 | general | BOB |
| R19 | [1/4] | ⚪ | A truthy non-object `tool_input` still raises `AttributeError` before the hook reaches its decision. This is inherited payload handling. | hooks/protect_config.py:93 | 4 | BOB |

No 🔴 Critical and no 🟠 High finding was raised by any lens.

## Alice

Consensus lens, implementation-aware. Ran the full hooks suite with
`python3 -m unittest discover`: 353 tests pass. pytest is not installed in this
environment, so the `pytest` commands named in the task descriptions were not
run. The five hooks match the design; the `allow_with_advisory` path in
`hooks/prefer_tools.py` is untouched as required.

Findings: R1, R2, R4, R11, R3 (see the table).

R1: fail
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

Note: Alice left a temporary directory `/tmp/alice-shadow` from her
namespace-shadowing reproduction; warden blocked her `rm -r`.

## Blake

Blind lens, PRD-only. Ran `hooks/tests/test_hook_flags.py` alone: 24 tests, all
OK. Verified against the spec that `hooks/lib/hook_flags.py` exports
`is_dry_run`, `disabled_hooks`, `is_disabled`, `emit`, `BUVIS_HOOK_DRY_RUN` and
`BUVIS_DISABLED_HOOKS`; that all five adopting hooks guard `main()` with
`is_disabled(_HOOK_ID)` before `read_input()` and route block/allow exits
through `emit`; that none of the five calls `sys.exit(2)` directly; and that
`README.md:29-38` documents both variables, the five adopters and the three
non-adopters. No profile system and no `ask` support were added, as specified.
No Critical or High issues.

Findings: R12, R13, R14, R15, R16, R1, R17.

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

Doubt lens (D1-D5 rubric plus de-slop), codex, inlined prompt, exit 0.

Findings: R5, R1, R6, R7 (under Bob's wording), R8, R9, R10, R18, R19.

FIX:
- Preview context drift. Read `tool_name` from the payload in all three Bash hooks. Keep the original command for `prefer_tools` previews and trim only for classification. `hooks/prefer_tools.py:232`
- Import shadowing. Add `hooks/lib/__init__.py` and import `lib.hook_flags` in the unit test using the same path as the hooks. `hooks/lib/hook_flags.py:1`
- Missing integration coverage. Test one blockable payload per adopter under dry-run. Test each disable ID against all five adopters. Assert the disabled path exits before `read_input` runs. `hooks/tests/test_hook_flags.py:166`
- Ambient flag leakage. Remove both debug variables from the default subprocess environment and set them explicitly in flag tests. `hooks/tests/test_block_suppression_markers.py:26`
- Misleading documentation. Document the loop advisory exception and describe the disable warning as identifying the skipped hook. Clarify that whitespace-only values leave dry-run off and that previews include full command text. `README.md:33`
- Lost assumption history. Restore the earlier entries and append the PRD 00009 section. `docs/dev/project-management/meta/assumptions.md:1`
- Duplicate test setup. Reuse each file's `run_hook` helper with an explicit environment argument. `hooks/tests/test_block_working_document_redirects.py:120`
- Conflicting PRD status. Remove the duplicate backlog row. `docs/dev/project-management/meta/project-capsule.md:39`

VERIFY:
- (none)

KNOWN:
- Raw command text in previews can disclose credentials or carry control characters. Redacting or escaping that text changes the PRD's verbatim preview contract. `hooks/lib/hook_flags.py:48`
- Malformed `tool_input` can raise before a decision. Payload validation is outside this PRD's requirement to preserve existing classification behavior. `hooks/protect_config.py:93`

R1: fail
R2: pass
R3: pass
R4: fail
R6: pass
R7: fail
R8: pass
R9: fail
R10: fail
R11: pass
R12: pass
R13: pass

D1: pass
D2: pass
D3: pass
D4: pass
D5: pass

## Carl

Gemini lane on the copilot backend, exit 0. Both large staged files exceeded his
read limit, so he read the context and diff in ranges; `pytest` and his
repo-root test attempts were refused by his own approval gate, so he reviewed
statically. One finding.

Findings: R3.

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

Verdict: 19 findings
Tests: 353 passed, 0 failed, 0 skipped (suite run this cycle, exit 0, counts read from the unittest "Ran 353 tests" / OK lines in docs/dev/tmp/gate-df54edc.log; autopilot verify exits 3 because its parser does not read unittest summaries)
