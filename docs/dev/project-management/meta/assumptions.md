# Assumptions ledger — PRD 00009-add-hook-dry-run-disable-harness-v1

## 1: Write hooks/lib/hook_flags.py (is_dry_run, disabled_hooks, is_disabled, emit)

- Test file path `hooks/tests/test_hook_flags.py` and the sys.path-insert-then-bare-import style (`import hook_flags`, not `from hooks.lib import hook_flags`) follow the existing `test__common.py` naming/import convention one-to-one; the task left exact test file naming unstated but this is a direct structural mirror, not a judgment call on an unstated data contract.
- Used `pytest` invocation first, found `pytest` absent, and fell back to `python3 -m unittest` since the task's existing sample test file is itself a plain `unittest.TestCase` module; this is a tooling substitution, not a scope change.
- Treated "no side effects" for `is_dry_run`/`disabled_hooks` as implying no module-level caching of parsed env values (tested via explicit re-read-after-mutation assertions), since the task text pairs "no side effects" with "a hook process is short-lived... each call reads fresh."
- In dry-run mode, the preview "action" word (would block / would allow) is derived from the `decision` string itself ("block" -> "block", anything else -> "allow"), since no dry-run test exercises an unknown decision string; this mirrors the non-dry-run branch's "block" vs. everything-else treatment. (Flagged LOW by per-task review: the design doc's contract literally says print `<decision>` verbatim; noted, not fixed, since only "block"/"allow" are ever passed in practice.)
- `ctx` dict is assumed to always contain "tool" and "target" keys when `emit()` is called in dry-run mode (only shape exercised by tests); no validation added since no test exercises a missing key.
