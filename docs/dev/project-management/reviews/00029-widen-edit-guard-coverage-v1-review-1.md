---
prd: docs/dev/project-management/prds/wip/00029-widen-edit-guard-coverage-v1.md
review: 1
date: 2026-12-27
head_sha: 50a48a806377e42f94e0a45f29d3b0861f3fe48b
codex_thread_id: 01a2b4b8-65d3-7b10-91e0-4e7df01661d9
reviewers: alice,blake,bob
agents:
  alice: available
  blake: available
  bob: available
  carl: unavailable
dispatch_rows:
  bob: f0337ad9
  carl: 1ba72bbe
---

# Review: 00029-widen-edit-guard-coverage-v1

Diff range: `067838eae13f6917404fa5d026fd769ab446bc79..50a48a806377e42f94e0a45f29d3b0861f3fe48b`

codex_rung_guard: not fired

Carl: unavailable. The copilot backend refused model `gemini-3.8-flash` ("is not available") with exit 1, on the first run and on the one retry. The runner did not class it as permanent (exit 4), so he is not latched for the batch. This diff has no UI.

Context pack: ok. Consolidation: `consolidate_findings.py`, with these corrections by hand:

- The script folded Alice's adjacent-code finding (hooks/block_suppression_markers.py:167) into R6, which is a different defect. It is the same defect as Bob's R13, so R13 now names both.
- The script folded Bob's finding on the unused name extraction (hooks/block_suppression_markers.py:172) into R1, which is a different defect. It is R32 now. Bob still stands behind R1, because his R30 names the same limitation.
- R26 and R28 are the same finding, so R26 names both reviewers. R17 is the second half of R3.
- `mech-check` is added as finder to R4, R22, R23 and R29, which name the same tests as the four replay lines.

## Review Summary

Reviewed: 7 completed tasks
PRDs checked: 00029-widen-edit-guard-coverage-v1

### Checks run by the coordinator

- R4, R22, R23: resolved. The HEAD tests run with `unittest` against the base code fail there: 9 failures in `test_hooks_json.py` (both `TestPluginPathWithASpace` tests fail for each command), and many subtest failures in the marker, configuration and Unicode modules. The replay runs them with pytest, which counts a test as passed when only its subtests fail.
- R5: resolved. The configuration module (68 tests) and the three marker modules (97 tests) pass on Python 3.10 and on 3.13, run through `uv run --no-project --python`.
- R6: confirmed with ruff. `ruff check --select F401` honors `ignore [F401]`, `file-ignore [F401]` and `disable [F401]` with the space; the control file without a marker is reported.
- R13: confirmed with ruff and the hook. Ruff suppresses F401 for `E501F401` (with a warning), and `added_markers` returns nothing for that widening.
- R2, R12, R14, R15: reproduced. R15 raises the same TypeError at the base, and the dispatcher then blocks the call.
- R24: measured. 10,000 markers with code `a` against 10,000 with code `b` on one line take 2.36 s in `added_markers`; 5,000 take 0.61 s. The limit is 5 s, and a timeout blocks the call.

## Consolidated Findings

| Ref | Consensus | Severity | Issue | File | Task | Found By |
|-----|-----------|----------|-------|------|------|----------|
| R1 | [2/3] | 🟠 | A `# nosec` that covers more than before passes. When an ID is present, `_read_line` drops the test names (`return ids or names`), and bandit names without `_` are never read. Probed, all return `[]`: `# nosec B101` to `# nosec B101, hardcoded_password_string`, `# nosec B602` to `# nosec B602, pickle`, `B101` to `B101,exec_used`, `# nosec pickle` to bare `# nosec`, `# nosec pickle` to `# nosec B602`. Fix: keep IDs and names together as codes, including names without `_`. | hooks/block_suppression_markers.py:175 | 6 | BLAKE, BOB |
| R2 | [2/3] | 🟡 | Regression against base: `# mypy: ignore-errors=False, strict-equality, disable-error-code=misc` and `ignore-errors=False, warn-unused-ignores, ignore-errors=True` were denied by the old pattern and now exit 0, because only `OFF` items may precede the marker word. This is design non-blocker N2, still open; skip any option without a marker word after an `OFF` item | hooks/block_suppression_markers.py:30 | 5 | ALICE, BOB |
| R3 | [2/3] | 🟡 | The `verdict()` helper repeats `TestFormsOfEachLinter.verdict` line for line, and `java()` is defined twice (also at hooks/tests/test_block_suppression_markers_codes_find.py:42); define each once at module level in test_block_suppression_markers.py and import it, as the other helpers are | hooks/tests/test_block_suppression_markers_codes.py:55 | 6 | ALICE, BOB |
| R4 | [2/3] | 🟡 | Note for the gate, no code change: the fail-first replay block overstates the tests that pass at base, because its pytest run loses `subTest` failures. With unittest against base code, both `TestPluginPathWithASpace` tests fail (the acceptance criterion holds), only 6 `TestFormsOfEachLinter` tests pass (block says 14), and in test_protect_config.py the `TestVersionPinException` tests plus one version-pin test pass, which pin behavior the PRD keeps | hooks/tests/test_hooks_json.py:184 | general | ALICE, BOB, mech-check |
| R5 | [2/3] | ⚪ | Not verified: the PRD Phase 1 exit criterion (hook tests on Python 3.10). warden blocked my `python3.10` calls (and `uvx`), and I did not work around it | N/A | general | ALICE, BOB |
| R6 | [1/3] | 🟠 | New ruff suppressions with a space before the bracket pass the hook: `# ruff: ignore [F401]`, `# ruff: disable [F401]` and `# ruff: file-ignore [F401]` exit 0, while ruff 0.17.8 honors all three. The `(?=\[)` lookahead copies the design table but misses the PRD goal of matching what ruff accepts; use `(?=[ \t]*\[)` (the square reader already allows the gap) and add test rows | hooks/block_suppression_markers.py:38 | 5 | ALICE |
| R7 | [1/3] | 🟡 | A widened mypy marker passes in the underscore spelling: `# mypy: disable_error_code=misc` to `disable_error_code=misc,arg-type` exits 0, because both sides read as blanket. mypy turns `-` into `_` (`mypy_comments_to_config_map`), so both spellings are the same option; accept `[-_]` in the marker pattern, the `_MYPY_OFF` pattern and the `-error-code` sign match | hooks/block_suppression_markers.py:31 | 6 | ALICE |
| R8 | [1/3] | 🟡 | A new ruff file below a `[tool.ruff]` project is allowed when a directory on the given path is a link. `has_ruff_section` walks only the parents of the real path. Probed: `repo/pyproject.toml` has the section, `repo/sub` links outside the repo, Write of an empty `repo/sub/ruff.toml` exits 0. Fix: search the parents of both the given path and the real path. | hooks/protect_config.py:157 | 4 | BLAKE |
| R9 | [1/3] | 🟡 | A marker whose range grows but whose codes stay the same passes, against "A marker that covers more than before counts as new". Probed, all return `[]`: `eslint-disable-next-line x` to `eslint-disable x` in a block comment, `biome-ignore` to `biome-ignore-all` or `-start`, `pylint: disable-next=` to `disable=`, `#[allow(..)]` to `#![allow(..)]`, `@Suppress` to `@file:Suppress`, `NOLINTNEXTLINE(a)` to `NOLINTBEGIN(a)`. The PRD's pairing algorithm compares codes only, so this is also a gap in the PRD. | hooks/block_suppression_markers.py:46 | 6 | BLAKE |
| R10 | [1/3] | 🟡 | An unchanged marker with an unreadable list counts as added when only code behind it changes, because the equality key is the next 2000 characters of text, not the list. Probed: a multi-line Java `@SuppressWarnings({... // why ...})`, or Rust `#[allow(dead_code /* why */)]`, with only a later line changed, is reported as 1 added marker. Such files then block ordinary Write and Edit calls. | hooks/block_suppression_markers.py:149 | 6 | BLAKE |
| R11 | [1/3] | 🟡 | A partial Edit still turns a coded marker into an all-codes marker, because only the two fragments are compared. `old_string` `: E501` with an empty `new_string` returns `[]`. Extending `E501` to `E501, F401` inside an existing marker has no marker in either fragment and also passes. This is the failure in the PRD's problem statement; only Write compares against the file on disk. | hooks/block_suppression_markers.py:281 | 6 | BLAKE |
| R12 | [1/3] | 🟡 | A Ruff header split across the 4096-character read boundary is missed. Preserve the partial header after leading whitespace and test a header preceded by 4090 spaces. | hooks/protect_config.py:166 | 4 | BOB |
| R13 | [2/3] | 🟡 | The noqa parser ignores a second adjacent code, so changing `E501` to `E501F401` passes. Parse adjacent codes individually and add the regression identified in design N5. | hooks/block_suppression_markers.py:165 | 6 | ALICE, BOB |
| R14 | [1/3] | 🟡 | `_read_line` drops `ignore-errors=False` from every assigned and ESLint list. Restrict this exclusion to mypy markers, as the extraction contract requires. | hooks/block_suppression_markers.py:186 | 6 | BOB |
| R15 | [1/3] | 🟡 | Truthy non-string marker input reaches `re.finditer` and raises TypeError. Validate text fields before scanning and test malformed Edit and MultiEdit payloads. | hooks/block_suppression_markers.py:208 | 6 | BOB |
| R16 | [1/3] | 🟡 | `_read_codes` constructs two sets from the same items. Build one frozenset and reuse it for the blanket check and return value. | hooks/block_suppression_markers.py:198 | 6 | BOB |
| R17 | [1/3] | 🟡 | Both new marker test modules define the same `java` helper. Export one helper from the existing marker test module. | hooks/tests/test_block_suppression_markers_codes_find.py:42 | 6 | BOB |
| R18 | [1/3] | 🟡 | `main` reaches 50 lines, exceeding the project's under-50 rule. Extract the Write branch's existing-file read and fallback into a named helper. | hooks/block_suppression_markers.py:266 | 6 | BOB |
| R19 | [1/3] | 🟡 | The test substitutes the temporary path directly into shell source. Supply `CLAUDE_PLUGIN_ROOT` through the subprocess environment and execute the registered command unchanged. | hooks/tests/test_hooks_json.py:169 | 1 | BOB |
| R20 | [1/3] | 🟡 | The configuration tests use Edit for the protected-name table and omit the PRD's named Write cases. Add Write coverage for `Biome.json`, `BIOME.JSON`, `.ESLintrc.json` and a link to `biome.json`. | hooks/tests/test_protect_config.py:339 | 3 | BOB |
| R21 | [1/3] | 🟡 | The task-specific discovery patterns exclude the three new sibling test modules. Include them in the task verification patterns so the required suites run at each gate. | hooks/tests/test_block_suppression_markers_codes.py:1 | general | BOB |
| R22 | [1/3] | 🟡 | The replay reports 14 marker tests passing against the base despite missing patterns. Repeat the isolated base replay with `python3 -m unittest discover -s hooks/tests -p "test_block_suppression_markers.py" -k TestFormsOfEachLinter -v` and inspect individual subtest failures. | hooks/tests/test_block_suppression_markers.py:393 | 5 | BOB, mech-check |
| R23 | [1/3] | 🟡 | The replay reports 21 configuration tests passing against the base. Repeat the isolated base replay with `python3 -m unittest discover -s hooks/tests -p "test_protect_config.py" -v` and separate existing pin behavior from new name and section checks. | hooks/tests/test_protect_config.py:251 | 3 | BOB, mech-check |
| R24 | [1/3] | 🟡 | Pairing scans every remaining old marker for each uncovered new marker. Time `run_hook` with 10,000 same-label readable old markers containing `a` and 10,000 new markers containing `b` on one line against the five-second deadline. Existing timing rows largely cancel equal markers. | hooks/block_suppression_markers.py:243 | 6 | BOB |
| R25 | [1/3] | ⚪ | `test_every_entry_has_type_and_numeric_timeout` now pins `timeout == 5`, which the task did not ask for and the test name does not say; restore the type check or rename the test | hooks/tests/test_hooks_json.py:128 | 1 | ALICE |
| R26 | [2/3] | ⚪ | The task asks for one Fixed line for each of the four capabilities, but suppression markers have two lines; merge them | CHANGELOG.md:12 | 7 | ALICE, BOB |
| R27 | [1/3] | ⚪ | Some narrowing is denied as new, because codes are compared as exact strings. For example, biome `lint/suspicious` to `lint/suspicious/noDoubleEquals` is reported as added (probed). By the same subset test, a NOLINT glob narrowed to one check is denied. | hooks/block_suppression_markers.py:244 | 6 | BLAKE |
| R28 | [1/3] | ⚪ | The changelog adds five Fixed entries where the contract requires four. Combine the two suppression-marker entries. | CHANGELOG.md:21 | 7 | BOB |
| R29 | [1/3] | ⚪ | The changed allowed-neighbour test passes against the base because U+2070 was already allowed. This is an intentional compatibility assertion required by Task 2. | hooks/tests/test_block_invisible_unicode.py:122 | 2 | BOB, mech-check |
| R30 | [1/3] | ⚪ | Bandit names added behind an ID and names without underscores remain undetected. The approved design explicitly accepts this limitation and excludes a Bandit name registry. | hooks/block_suppression_markers.py:170 | 6 | BOB |
| R31 | [1/3] | ⚪ | Fragment-only edits and changes of suppression scope with equal codes remain undetected. The approved design limits comparison to complete markers and their code sets. | hooks/block_suppression_markers.py:280 | 6 | BOB |
| R32 | [1/3] | 🟡 | The Bandit branch extracts and sorts names even when IDs determine the result. Return immediately when `ids` is nonempty. | hooks/block_suppression_markers.py:172 | 6 | BOB |

## Alice

Nine findings: R2, R3, R4, R5, R6 (raised as high), R7, R13, R25, R26. Full text: `docs/dev/tmp/alice-output-00029c1.txt`.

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

Six findings: R1 (raised as high), R8, R9, R10, R11, R27. Full text: `docs/dev/tmp/blake-output-00029c1.txt`.

B1: fail
B2: pass
B3: fail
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

Codex, doubt and de-slop lens. FIX: R2, R3, R12 to R21, R28, R32. VERIFY: R4, R5, R22, R23, R24 (all run above, none queued as a check). KNOWN: R29, R30, R31. Full text: `docs/dev/tmp/bob-output-00029c1.txt`.

R1: fail
R2: fail
R3: pass
R4: pass
R6: pass
R7: fail
R8: fail
R9: fail
R10: fail
R11: pass
R12: fail
R13: pass
D1: pass
D2: pass
D3: pass
D4: pass
D5: pass

Verdict: 32 findings
Tests: 1422 passed, 0 failed, 0 skipped (suite run this cycle with dev/bin/release-checks, exit 0; count read from the unittest summary in the gate log)
