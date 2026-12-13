# Design: Block invisible Unicode in written content

## Architecture fit

This lands in the existing `hooks/` layer, same pattern as every other
`block_*` hook (capsule § Component Boundaries, § Key Invariants "Two
signaling styles"): a single self-contained script registered in
`hooks/hooks.json`, importing only `_common.read_input`/`allow`/`block`,
signaling via exit code (0 allow, 2 block + stderr reason). It joins the
`Edit|Write|MultiEdit` matcher block alongside `protect_config.py` and
`block_suppression_markers.py` — both cheap, regex/text-only, exit-code
hooks that run before the expensive JSON-envelope `gateguard_fact_force.py`
(capsule invariant: "hooks.json ordering matters — cheap exit-code denies
fire before the expensive JSON-envelope gate; gateguard is LAST"). No new
architectural layer; no shared state; no interaction with gateguard's own
bidi-stripping (that code sanitizes *path strings in gateguard's own
messages*, a disjoint concern from scanning tool-call *content*).

## Module placement

- **New file**: `hooks/block_invisible_unicode.py` — the hook. New module,
  same shape as `hooks/block_suppression_markers.py` (closest existing
  analog: same matcher, same per-tool-input dispatch, same text-scan-then-
  report structure).
- **New file**: `hooks/tests/test_block_invisible_unicode.py` — subprocess-based
  tests, same harness convention as every other hook test file in
  `hooks/tests/` (capsule: "Tests live in `hooks/tests/`, subprocess-based —
  no in-process import of the hook").
- **Edit**: `hooks/hooks.json` — add one entry to the `Edit|Write|MultiEdit`
  matcher block, positioned after `block_suppression_markers.py` and before
  `gateguard_fact_force.py` (cheap exit-code hooks first, JSON-envelope gate
  last).
- **Edit**: `README.md` — hook inventory entry.
- **Edit**: `CHANGELOG.md` — `### Added` entry prefixed `**aegis**:`.

No edits to `hooks/_common.py` — it already exports everything this hook
needs (`read_input`, `allow`, `block`).

## Interfaces & contracts

### `hooks/block_invisible_unicode.py`

```python
#!/usr/bin/env python3
"""PreToolUse hook: block Edit/Write/MultiEdit that writes invisible or
format Unicode code points capable of smuggling instructions or content
past human review (ASCII smuggling, bidi/homograph attacks, zero-width
hidden text).

Excluded in v1: U+200D (ZWJ) and variation selectors U+FE00-U+FE0F /
U+E0100-U+E01EF. Both are legitimate inside emoji sequences and blocking
them would false-positive on ordinary docs. Revisit only if a real
smuggling case using them appears.

Exit 0 = allow, Exit 2 = block."""

import unicodedata

from _common import allow, block, read_input

# (start, end) inclusive code point ranges, plus single code points as
# (cp, cp) pairs, for uniform range-membership checks.
BLOCKED_RANGES: list[tuple[int, int]] = [
    (0xE0000, 0xE007F),  # Tag block (deprecated; injection vector)
    (0x202A, 0x202E),    # bidi embedding/override controls
    (0x2066, 0x2069),    # bidi isolate controls
    (0x200B, 0x200B),    # zero-width space
    (0x200C, 0x200C),    # zero-width non-joiner
    (0x2060, 0x2060),    # word joiner
    (0xFEFF, 0xFEFF),    # zero-width no-break space / BOM
    (0x180E, 0x180E),    # Mongolian vowel separator
    (0x115F, 0x115F),    # Hangul choseong filler
    (0x1160, 0x1160),    # Hangul jungseong filler
    (0x3164, 0x3164),    # Hangul filler
    (0x2061, 0x2064),    # invisible math operators (FUNCTION APPLICATION .. INVISIBLE PLUS)
]

# Code point exempt from the block ONLY at offset 0 of Write.tool_input.content
# (legitimate UTF-8 BOM). Same code point mid-string, or in any Edit/MultiEdit
# new_string regardless of offset, is still blocked.
BOM_CODEPOINT = 0xFEFF

MAX_REPORTED_VIOLATIONS = 10


class Violation(NamedTuple):
    codepoint: int
    offset: int


def _is_blocked(cp: int) -> bool:
    return any(lo <= cp <= hi for lo, hi in BLOCKED_RANGES)


def find_violations(text: str, bom_exempt: bool) -> list[Violation]:
    """Scan text for blocked code points. bom_exempt=True skips a single
    U+FEFF at offset 0 (the Write-content BOM exemption); every other
    blocked code point at any offset is reported, including a non-exempt
    U+FEFF."""
    violations: list[Violation] = []
    for i, ch in enumerate(text):
        cp = ord(ch)
        if not _is_blocked(cp):
            continue
        if bom_exempt and i == 0 and cp == BOM_CODEPOINT:
            continue
        violations.append(Violation(cp, i))
    return violations


def _line_number(text: str, offset: int) -> int:
    """1-based line number of offset, counting newlines up to it."""
    return text.count("\n", 0, offset) + 1


def _format_report(text: str, violations: list[Violation]) -> str:
    lines = ["BLOCKED: content contains invisible/format Unicode code points.", ""]
    shown = violations[:MAX_REPORTED_VIOLATIONS]
    for v in shown:
        name = unicodedata.name(chr(v.codepoint), "<unnamed>")
        line_no = _line_number(text, v.offset)
        lines.append(f"  U+{v.codepoint:04X} {name} at line {line_no}")
    remaining = len(violations) - len(shown)
    if remaining > 0:
        lines.append(f"  ... and {remaining} more")
    lines += ["", "Remove the invisible characters and retry."]
    return "\n".join(lines)


def _scan_field(text: object, bom_exempt: bool) -> list[Violation]:
    if not isinstance(text, str):
        return []
    return find_violations(text, bom_exempt)


def main() -> None:
    payload = read_input()
    tool = payload.get("tool_name", "")
    inp = payload.get("tool_input", {})
    if not isinstance(inp, dict):
        allow()

    all_violations: list[tuple[list[Violation], str]] = []  # (violations, source_text)

    if tool == "Write":
        content = inp.get("content", "")
        vs = _scan_field(content, bom_exempt=True)
        if vs:
            all_violations.append((vs, content if isinstance(content, str) else ""))
    elif tool == "Edit":
        new_string = inp.get("new_string", "")
        vs = _scan_field(new_string, bom_exempt=False)
        if vs:
            all_violations.append((vs, new_string if isinstance(new_string, str) else ""))
    elif tool == "MultiEdit":
        edits = inp.get("edits", [])
        if isinstance(edits, list):
            for edit in edits:
                if not isinstance(edit, dict):
                    continue
                new_string = edit.get("new_string", "")
                vs = _scan_field(new_string, bom_exempt=False)
                if vs:
                    all_violations.append((vs, new_string if isinstance(new_string, str) else ""))
    else:
        allow()

    if not all_violations:
        allow()

    # Report against the first offending field only (matches the existing
    # block_suppression_markers.py convention of a single consolidated
    # report; MultiEdit with violations in multiple edits reports the first
    # and still blocks the whole call).
    violations, text = all_violations[0]
    block(_format_report(text, violations))


if __name__ == "__main__":
    main()
```

Note: `NamedTuple` needs `from typing import NamedTuple` — included in the
real file's imports; omitted above only because the snippet already names
`unicodedata` and `_common` explicitly as the two things worth calling out.
The planner copies this block verbatim and adds the missing stdlib import.

### Contract summary (for `plan-tasks` / tests)

- `find_violations(text: str, bom_exempt: bool) -> list[Violation]` where
  `Violation` is a `NamedTuple(codepoint: int, offset: int)`. Pure function,
  the unit-test surface named by the PRD.
- `main()` — entrypoint, reads stdin via `_common.read_input()`, dispatches
  on `tool_name` (`Write`/`Edit`/`MultiEdit`), calls `_common.allow()` or
  `_common.block(message)`.
- `BLOCKED_RANGES` — the single list constant holding every blocked range,
  matching the PRD's blocked-set enumeration exactly (12 entries above).
- `BOM_CODEPOINT = 0xFEFF` — the one code point with the offset-0-of-Write
  exemption.
- `MAX_REPORTED_VIOLATIONS = 10` — report cap; message appends
  `... and N more` when violations exceed it.
- Block message format: one line per violation,
  `  U+XXXX <UNICODE NAME> at line N` (4-hex-digit-minimum uppercase hex via
  `{cp:04X}`; code points above `0xFFFF` such as the Tag block naturally
  print 5 hex digits), capped at 10, trailing `... and N more` when capped,
  ending with `Remove the invisible characters and retry.`

## Data flow

1. Claude Code's PreToolUse dispatcher invokes the hook as a subprocess for
   every `Edit`/`Write`/`MultiEdit` call, piping the tool-call JSON payload
   to stdin.
2. `_common.read_input()` parses stdin to a dict (or `{}` on TTY/empty/bad
   JSON — fail-open per capsule invariant).
3. `main()` reads `tool_name` and `tool_input`, extracts the one or more
   content strings relevant to that tool (`content` for Write, `new_string`
   for Edit, each `edits[].new_string` for MultiEdit).
4. Each string is scanned once, left to right, by `find_violations` — a
   single O(n) pass with no backtracking (PRD risk: "Hook latency on large
   writes" — mitigated by construction, no regex).
5. Zero violations across every scanned field → `allow()` (exit 0); the
   downstream `gateguard_fact_force.py` hook in the same matcher block still
   runs independently.
6. Any violation → `block()` (exit 2) with the formatted report; the tool
   call never reaches the file system.

## Reuse inventory

- `hooks/_common.py` (`read_input`, `allow`, `block`) — reused as-is, no
  changes. Every existing `block_*` hook already imports this trio; this
  hook does too.
- `hooks/block_suppression_markers.py` — not reused as code (no shared
  function), but its `main()` shape (tool-name dispatch → per-tool-input
  extraction → accumulate findings → single formatted `block()` call) is the
  structural template this design follows, since it is the closest existing
  analog of "scan Edit/Write/MultiEdit content and report findings".
- `hooks/gateguard_fact_force.py`'s `_BIDI_RANGES` / bidi-stripping logic
  (`sanitize_path`, lines ~460-469) — **considered, not reused**. It
  operates on file-path strings embedded in gateguard's own deny messages,
  a different input and different purpose (display sanitization, not
  content-smuggling detection), and its bidi range set is a strip-and-
  replace with a single space, not a report-with-code-point-name. Sharing a
  constant across the two would couple an unrelated display concern to this
  hook's detection concern for no benefit — the PRD's "Blocked set drifts
  from upstream ECC additions" risk is mitigated by this file owning one
  constant, not by cross-referencing gateguard's.
- Greps tried (synonym sweep — `~/.claude/rules-library/rationalizations.md`
  was read but has no unicode/invisible/smuggling-specific synonym set, so
  this sweep used domain terms directly):
  - `rg -n "unicodedata|zero-width|bidi|invisible|U\+202|codepoint|code point" hooks/`
    → only hit was `gateguard_fact_force.py`'s path-sanitizer (see above).
  - `rg -n "sanitiz|bidi" hooks/gateguard_fact_force.py` → confirmed that
    function's scope (path display only).
  - Confirmed search-works-at-all by re-running the first grep for a term
    known present (`bidi`, which did hit) — pattern syntax is sound, the
    negative results for `unicodedata`/`zero-width`/etc. are genuine absence.
  - No existing `find_violations`-shaped pure scanner, and no existing
    constant list of Unicode code-point ranges outside gateguard's bidi-only
    set, exists anywhere else in `hooks/`.

## Alternatives considered

1. **Reuse/extend gateguard's `_BIDI_RANGES` + `sanitize_path`-style
   strip-and-replace, generalized to all tool content.** Smallest-diff
   option — no new file, extend an existing one. Rejected: gateguard's
   sanitizer *silently rewrites* the string (replaces with a space) rather
   than *blocking and reporting*; repurposing it would change its contract
   for its existing callers (its own deny-message path display) and would
   not give the PRD's required actionable per-violation report (code point,
   name, line number). It also only covers bidi controls, not the Tag block
   or zero-width/filler code points the PRD requires — extending its range
   set is fine, but reusing its *strip* behavior for a *block* feature is
   the wrong contract, not a smaller diff.
2. **Chosen: new standalone `hooks/block_invisible_unicode.py`**, exit-code
   signaling, following `block_suppression_markers.py`'s shape. Matches
   every existing precedent in this repo (one hook = one file = one
   capability), keeps the blocked-set constant and its detection logic in
   one place the PRD explicitly wants easy to update, and produces the
   exact report format the PRD's acceptance criteria specify. The extra
   size over option 1 buys: correct contract (block+report, not
   silent-rewrite), full blocked-set coverage (12 ranges vs. gateguard's
   bidi-only 5), and zero risk of regressing gateguard's own path-display
   behavior.
3. **Single shared "Unicode policy" module imported by both
   `block_invisible_unicode.py` and `gateguard_fact_force.py`.** Rejected
   for v1: the two consumers want different range sets (block-on-any-offset
   vs. bidi-only-for-display) and different actions (block+report vs.
   strip+replace); forcing a shared module today is speculative unification
   with no second use case yet. Revisit only if a third consumer needs
   Unicode-range logic.

## Risks & edge cases

- **False positives on legitimate non-Latin text** (PRD risk): U+200C
  (ZWNJ) is meaningful in Persian/Arabic typography; this design blocks it
  unconditionally per the PRD's explicit blocked set. Accepted for v1 per
  the PRD; `BLOCKED_RANGES` is the one constant to narrow if this surfaces.
- **Blocked-set drift from upstream ECC** (PRD risk): mitigated structurally
  — `BLOCKED_RANGES` is one list, reviewed by `/catchup-ecc`.
- **MultiEdit with violations in multiple `edits[]` entries**: this design
  reports only the first offending edit's violations and blocks the whole
  call. An agent fixing the reported edit and retrying will then see the
  next edit's violations on the next attempt (same pattern as any
  multi-violation Write: the cap at `MAX_REPORTED_VIOLATIONS` already means
  not every violation is shown in one pass). Not a correctness gap — the
  call is blocked either way — only a report-completeness tradeoff,
  consistent with `block_suppression_markers.py`'s own report shape.
- **Likely next changes after this PRD**:
  1. Extending `BLOCKED_RANGES` as ECC's upstream set grows (design already
     isolates this to one constant).
  2. A loop-mode advisory variant (allow + `additionalContext`) mirroring
     PRD 00003's third signaling shape for `prefer_tools.py`, if an
     unattended batch needs to flag-but-not-block invisible Unicode in some
     context. This design's exit-code-only `main()` would need a loop-mode
     branch added the same way PRD 00003 adds one to `prefer_tools.py` —
     nothing here forecloses that; `find_violations` is already separated
     from the allow/block decision, so the advisory variant reuses it
     directly.
  3. Allowing ZWJ/variation selectors conditionally (e.g. only inside a
     detected emoji sequence) if excluding them unconditionally proves too
     permissive for some future smuggling technique. The current exclusion
     is a documented module-docstring decision, not a structural one, so
     this is a constant-set change, not a rewrite.
- **Nothing in this design boxes in those three changes**: the blocked set,
  the exemption rule, and the allow/block decision are three separately
  editable points (`BLOCKED_RANGES`, `BOM_CODEPOINT`/`bom_exempt` param,
  `main()`'s final `allow()`/`block()` call).

## Test strategy outline

Mirrors the PRD's own Test Strategy section; `hooks/tests/test_block_invisible_unicode.py`,
subprocess-based (pipe JSON to `python3 hooks/block_invisible_unicode.py`,
check exit code + stderr), same harness convention as the rest of
`hooks/tests/`:

- **Phase 0 (`find_violations` unit-style, still via subprocess per repo
  convention, or direct import if the test file chooses — repo convention
  per capsule is subprocess-only, so drive these through `main()` too)**:
  one parametrized case per blocked range/point → denies; ZWJ emoji
  sequence (e.g. family emoji 👨‍👩‍👧) → allows; VS16 emoji (❤️) → allows;
  plain ASCII → allows; BOM at offset 0 of Write content with
  `bom_exempt=True` behavior (i.e. a real `Write` payload with
  content starting `﻿...`) → allows; U+FEFF mid-string → denies.
- **Phase 1 (`main()` dispatch)**: Write content with a Tag-block char
  (U+E0041) → exit 2, message contains `U+E0041` and a line number;
  MultiEdit with a violation in one of several `edits[].new_string` entries
  → exit 2; clean Write/Edit/MultiEdit payloads → exit 0.
- **Fail-open guards**: `tool_input` as a string, `edits` as a dict,
  `new_string`/`content` as an int, each → exit 0, no traceback (verified by
  subprocess exit code — a traceback would be a non-0/2 exit or stderr
  noise the test asserts absent).
- **Message cap**: a payload with 50 distinct violations → report shows 10
  lines plus `... and 40 more`.
- **Manual registration check**: after `hooks.json` is edited, one pipe
  test (`echo '<payload>' | python3 hooks/block_invisible_unicode.py`)
  confirming block and allow paths, per the PRD's Phase 2 acceptance
  criterion — this is a manual verification step, not a pytest case.

Exit criteria: `python -m pytest hooks/tests/ -q` green (full suite, not
just the new file — matches the PRD's own Success Metrics).

## Review log

- non-blocker: "Alternatives considered" item 2 miscounts gateguard's `_BIDI_RANGES` as "bidi-only 5" when it is 3 tuples (11 code points); fix the number or drop the specific count.
- non-blocker: gateguard's `_BIDI_RANGES` also covers U+200E/U+200F (LRM/RLM), which this hook's `BLOCKED_RANGES` omits — faithful to the PRD's own enumerated set, just noted since the design's gateguard comparison implied broader bidi coverage than it has.
- non-blocker: the code snippet's own note defers adding `from typing import NamedTuple` to "the planner" rather than including it — flagged explicitly, not hand-waved, but inconsistent with the doc's otherwise byte-copyable intent.
- question: `## Module placement`'s `hooks.json` edit describes the insertion point in prose but doesn't show the literal JSON block (command/timeout) to insert, unlike the fully-reproduced hook snippet.
- dispatch 1 (claude): cardinal-sin 0, blocker 0, non-blocker 3, question 1
- question: the block message's "line N" is relative to the scanned `new_string`/`content` field, not the file being edited (for Edit/MultiEdit this can differ from the file's actual line number) — not stated explicitly in the design or PRD.
- non-blocker: `## Interfaces & contracts` calls `find_violations` "the unit-test surface" (implying direct pytest import) while `## Test strategy outline` leaves it undecided whether tests drive it directly or only through `main()`'s subprocess convention — pick one before planning tests.
- non-blocker: in `main()`, the `content if isinstance(content, str) else ""` ternary guards a branch that can never fire (reached only when `vs` is non-empty, which already proves the field was a str) — cosmetic dead code, flag for the implementor.
- dispatch 2 (claude-fallback): cardinal-sin 0, blocker 0, non-blocker 2, question 1 (codex unavailable: sandbox_apply denied local file reads, repo URL unreachable — Claude fallback used)
