# Assumption ledger

Assumptions recorded by `/autopilot:work` dispatches, newest plan last.

## PRD 00008 (batch 202612141530)

### Task 1 - blocked-set constants and find_violations

Tess (test author):

- `find_violations` returns a plain `list` that compares equal to a list of `Violation` tuples.
- `_line_number("a\nb", 1)` is 1, because the newline at offset 1 has no newline before it.
- Offset 0 is line 1, including for empty text.
- A second U+FEFF at offset 1 is reported even with `bom_exempt=True`.
- Offsets are code point indexes (Python string indexes), not UTF-8 bytes.
- U+0000 to U+FFFF and U+10000 and above are all scanned by code point, with no surrogate handling.

Ivan (qwen):

- pytest is unavailable in the active python; ran via `python3 -m unittest` instead, same test file.
- `find_violations` does not truncate at `MAX_REPORTED_VIOLATIONS`; truncation belongs in `main()`.
- BOM exemption applies only to the Write tool's leading `content` BOM; Edit/MultiEdit strings are not exempt.
- Hook `main()` is untested by the task-1 spec; it followed the sibling hook's structure. (Out of task-1 scope; task 2 owns `main()` and replaces it against the design contract.)

### Task 2 - main dispatch and per-violation report

Tess (test author):

- `U+E0000` is unassigned, so `unicodedata.name` gives no name; `<unnamed>` is tested with it.
- The asserted names come from `unicodedata`: `ZERO WIDTH SPACE`, `WORD JOINER`, `HANGUL FILLER`, `MONGOLIAN VOWEL SEPARATOR`, `TAG LATIN CAPITAL LETTER A`.
- `_format_report` takes violation offsets that are valid for the `text` it is given.
- The stderr from `block()` ends with a single `\n` (`print`), so the test `rstrip("\n")`s before the exact-equality check.
- In the Write-with-`new_string` and Edit-with-`content` tests, the stray field is ignored, since the contract names one field per tool.

Ivan (qwen): none.

### Task 3 - fail-open guards and report cap

Tess (test author):

- Non-string fields holding ZWSP inside a list or dict (for example `content: [ZWSP]`) must exit 0, as the brief states for non-string payloads.
- The edits-as-dict case includes a ZWSP and expects exit 0, following the brief's "every case must exit 0" rule.
- The violation line format `  U+XXXX NAME at line N` and the `_format_report(text, violations)` signature come from the existing tests in the file, not from reading the implementation.
- Violation lines are identified by the prefix `  U+`.

No implementor was dispatched: the guards and the cap were already present from task 2's verbatim contract copy, and the new tests were green on first run.

### Task 4 - register the hook in hooks.json

Ivan (qwen): none recorded.

### Task 5 - document the hook in README and CHANGELOG

Ivan (Claude Sonnet):

- The brief's "after `block_suppression_markers.py` and before `gateguard_fact_force.py`" left room for several row positions. The README inventory row went after `protect_config.py`, because reading `hooks/hooks.json` to check the exact registration order was outside the allowlist.
- A closing sentence saying the hook does not honor the debug flags was added to the new paragraph. The brief did not ask for it.
- The CHANGELOG entry was placed first in `### Added` (the brief did not specify a position).

### Planning

- The PRD sequences the CHANGELOG entry as its own Phase 2 task, so the feature commits (tasks 1-4) land before any changelog line. Followed the PRD sequence; the changelog lands in task 5 with the README. The hook is not registered until task 4, so nothing is user-visible before then.
- The hook does not adopt the `BUVIS_HOOK_DRY_RUN` / `BUVIS_DISABLED_HOOKS` flag harness that five other hooks carry. Neither the PRD nor the design doc asks for it.
