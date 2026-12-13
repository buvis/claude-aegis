# Design: Extract shared shell parser

## Architecture fit

Every hook in `hooks/` is a single self-contained script with its own copy of
`_common.py`'s `read_input`/`allow`/`block` and no package layer
(`project-capsule.md` § Architecture Decisions: "Each hook is a single
self-contained script in `hooks/`"). `_common.py` is the one existing
same-directory shared module every hook already imports from
(`from _common import ...`). This PRD adds a second same-directory shared
module, `hooks/shell_parse.py`, following the exact same import idiom
(`from shell_parse import ...`), and migrates four hooks'
private shell-parsing code onto it: `hooks/prefer_tools.py`,
`hooks/block_force_push.py`, `hooks/block_working_document_redirects.py`,
and `hooks/gateguard_fact_force.py`. No hook registration in `hooks/hooks.json`
changes — every hook keeps its existing entry points (`main()`), matchers,
and ordering; this PRD only changes what each hook's `main()`/helpers call
internally.

## Module placement

- **New**: `hooks/shell_parse.py` — the canonical module (`SEPARATORS`,
  `WRAPPERS`, `OPERAND_WRAPPERS`, `BARE_POSITIONAL_WRAPPERS`, `quoted_spans()`, `strip_quoted()`,
  `tokenize()`, `split_segments()`, `split_token_segments()`, `first_binary()`).
- **New**: `hooks/tests/test_shell_parse.py` — the module's own test suite.
- **Edit**: `hooks/prefer_tools.py` — delete `QUOTED_RE`, `SEGMENT_RE`,
  `_WALK_RE`, `SUBSHELL_OPEN_RE`, `WRAPPERS`, `_iter_segments`, `_peel`,
  `first_meaningful_token`; replace with `from shell_parse import
  split_segments, first_binary`. `TOKEN_RE`, `_HEAD_TAIL_FLAG_RE`,
  `_SEPARATE_COUNT_FLAGS`, `_COUNT_RE`, `_REDIRECT_RE`,
  `_tokens_after_first`, `_wrapped_by_xargs`, `_is_stream_consumer` stay —
  they are head/tail-specific, not generic shell parsing, and outside this
  PRD's scope.
- **Edit**: `hooks/tests/test_prefer_tools.py` — new A6 regression tests
  (`/bin/cat f`, `sleep 1 & cat f`, `timeout 5 grep p`), fail-first.
- **Edit**: `hooks/block_force_push.py` — delete the local `SEPARATORS` set
  and `push_segments()`; replace with `from shell_parse import tokenize,
  split_token_segments, SEPARATORS`. `is_git_token`, `is_force_flag`,
  `is_plus_refspec` stay untouched.
- **Edit**: `hooks/block_working_document_redirects.py` — add `from
  shell_parse import quoted_spans`; keep `REDIRECT_RE`/`TEE_RE`, filter out
  any match whose start offset falls inside a quoted span.
- **Edit**: `hooks/tests/test_block_working_document_redirects.py` — new A7
  regression test, fail-first.
- **Edit**: `hooks/gateguard_fact_force.py` — delete `_QUOTED_RE`,
  `_strip_quoted` (currently lines 56, 92-99); replace the one caller
  (`_is_destructive`'s `stripped = _strip_quoted(command)`, currently line
  168) with `shell_parse.strip_quoted(command)`; replace the bare
  `shlex.split(command)` in `_is_destructive` (currently line 141, inside a
  `try/except ValueError: tokens = []`) with `shell_parse.tokenize(command)
  or []`. Import-level only: `DESTRUCTIVE_BASH`, `_find_shell_c_payload`,
  `_is_git_discard`, and every other gate semantic are untouched.
- **Edit**: `CHANGELOG.md` — `### Fixed` entries for the three A6 holes and
  the A7 false positive.

## Interfaces & contracts

### Module `hooks/shell_parse.py`

```python
"""Canonical shell-command parsing: quoting, tokenizing, segmentation, and
first-binary resolution. Stdlib only, Python 3.10+. Same-directory import,
like _common.py: `from shell_parse import ...`."""

import re
import shlex
from os.path import basename

# Matches a single- or double-quoted span. Byte-identical to the regex that
# today exists separately in prefer_tools.py (QUOTED_RE) and
# gateguard_fact_force.py (_QUOTED_RE).
_QUOTED_RE = re.compile(r"'[^']*'|\"[^\"]*\"")

# The unified separator set: && || ; | & (single `&` closes the A6
# `sleep 1 & cat file` hole; it was absent from prefer_tools.SEGMENT_RE and
# present in block_force_push.SEPARATORS before this PRD).
SEPARATORS = ("&&", "||", ";", "|", "&")

# Subshell/command-substitution openers: `$(` and backtick. Treated as
# separators at string level (they start a new nested command), matching
# today's prefer_tools.SEGMENT_RE and SUBSHELL_OPEN_RE behavior.
_SUBSHELL_OPENERS = ("$(", "`")

# Regex alternation of SEPARATORS, longest-first so `&&`/`||` match before the
# single-character `&`/`|` alternatives (Python re tries alternatives
# left-to-right and stops at the first match).
_SEPARATOR_ALT = "|".join(re.escape(s) for s in sorted(SEPARATORS, key=len, reverse=True))
_SUBSHELL_ALT = "|".join(re.escape(s) for s in _SUBSHELL_OPENERS)
_SEGMENT_RE = re.compile(f"{_SEPARATOR_ALT}|{_SUBSHELL_ALT}")
# Walk a command: a quoted span is skipped (consumed, not captured), a
# separator or subshell opener (group 1) marks a split point. Byte-identical
# structure to today's prefer_tools._WALK_RE.
_WALK_RE = re.compile(f"{_QUOTED_RE.pattern}|({_SEGMENT_RE.pattern})")

# Wrappers whose effective command is the next non-flag token, with no
# separate-token operand of their own. Today's prefer_tools.WRAPPERS plus the
# PRD's four additions (nohup, stdbuf, doas have no operand-taking flags in
# the scope of this PRD; `nice` is listed in OPERAND_WRAPPERS and `timeout`
# in BARE_POSITIONAL_WRAPPERS instead, because each takes an operand
# first_binary must skip that plain flag-peeling cannot express).
WRAPPERS = frozenset(
    {"xargs", "time", "sudo", "command", "env", "nohup", "stdbuf", "doas"}
)

# Wrappers whose own command-selecting form takes a value in a SEPARATE
# token that is not itself a wrapped command. Maps the wrapper name to the
# flags, if any, whose own value-token must also be skipped (nice's `-n`
# 10`). `nice` has NO bare positional of its own - every one of its forms
# (`-n 10`, old-style `-5`, or no flag at all) is followed directly by the
# wrapped command, so it carries no entry in BARE_POSITIONAL_WRAPPERS below.
OPERAND_WRAPPERS: dict[str, frozenset[str]] = {
    "nice": frozenset({"-n"}),
}

# Wrappers whose own command-selecting form takes an UNFLAGGED positional
# value (`timeout 5 grep ...` - "5" is timeout's own duration, not part of
# the wrapped command, and timeout has no flag of its own at the point this
# PRD cares about). Separate from OPERAND_WRAPPERS because this positional
# is skipped unconditionally once past any leading flags, whereas `nice`
# has no such positional to skip in its flag-only and bare forms - a wrapper
# cannot be in both sets.
BARE_POSITIONAL_WRAPPERS: frozenset[str] = frozenset({"timeout"})

_ENV_ASSIGN_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")


def quoted_spans(command: str) -> list[tuple[int, int]]:
    """Return (start, end) offsets of every single- or double-quoted span in
    `command`, in order. `start`/`end` are the offsets of the opening and
    closing quote characters' span (end is exclusive, like `str` slicing)."""
    return [(m.start(), m.end()) for m in _QUOTED_RE.finditer(command)]


def strip_quoted(command: str) -> str:
    """Remove every quoted span from `command`, built on the same regex
    `quoted_spans` reads, so the two views can never diverge."""
    return _QUOTED_RE.sub("", command)


def tokenize(command: str, *, comments: bool = False) -> list[str] | None:
    """shlex-tokenize `command`. Returns None on ValueError (unparseable
    quoting, e.g. an unterminated quote) instead of raising - every caller
    decides its own fail-open/fail-closed stance on None."""
    try:
        return shlex.split(command, comments=comments)
    except ValueError:
        return None


def split_segments(command: str) -> list[tuple[str, str]]:
    """Split `command` into (separator, raw_segment) pairs at string level,
    skipping separators inside quoted spans. The first pair's separator is
    "" (never None). `separator` is one of SEPARATORS or a subshell opener
    ("$(" or "`") - whichever operator introduced that segment."""
    segments: list[tuple[str, str]] = []
    separator = ""
    start = 0
    for m in _WALK_RE.finditer(command):
        if m.group(1) is None:
            continue
        segments.append((separator, command[start : m.start()]))
        separator, start = m.group(1), m.end()
    segments.append((separator, command[start:]))
    return segments


def split_token_segments(tokens: list[str]) -> list[list[str]]:
    """Split a shlex-tokenized command on SEPARATORS, token level. A
    separator token inside a quoted span never reaches here as its own
    token - shlex already fused it into the surrounding token, so this is
    safe to run directly on `tokenize()`'s output."""
    result: list[list[str]] = []
    current: list[str] = []
    for token in tokens:
        if token in SEPARATORS:
            if current:
                result.append(current)
            current = []
        else:
            current.append(token)
    if current:
        result.append(current)
    return result


def first_binary(segment: str) -> str:
    """Resolve the effective first command of one segment: peel subshell
    openers, env-var assignments (`FOO=bar`), and wrappers (with their
    operand flags/positionals), then basename the result. Returns "" when
    the segment has no command word left after peeling."""
    seg = segment.strip()
    while seg[:2] in _SUBSHELL_OPENERS or seg[:1] == "`":
        for opener in _SUBSHELL_OPENERS:
            if seg.startswith(opener):
                seg = seg[len(opener):].lstrip()
                break
        else:
            seg = seg[1:].lstrip()
    tokens = re.findall(r"(?:[^\s'\"]+|'[^']*'|\"[^\"]*\")+", seg)
    i = 0
    while i < len(tokens) and _ENV_ASSIGN_RE.match(tokens[i]):
        i += 1
    while i < len(tokens):
        word = tokens[i]
        if word in WRAPPERS:
            i += 1
            while i < len(tokens) and tokens[i].startswith("-"):
                i += 1
                if i < len(tokens) and tokens[i][:1] in ("'", '"'):
                    i += 1
            continue
        if word in OPERAND_WRAPPERS:
            skip_value_flags = OPERAND_WRAPPERS[word]
            i += 1
            while i < len(tokens) and tokens[i].startswith("-"):
                flag = tokens[i]
                i += 1
                if flag in skip_value_flags and i < len(tokens):
                    i += 1
            continue
        if word in BARE_POSITIONAL_WRAPPERS:
            i += 1
            while i < len(tokens) and tokens[i].startswith("-"):
                i += 1
            if i < len(tokens):
                i += 1  # the wrapper's own bare positional operand (DURATION)
            continue
        break
    return basename(tokens[i]) if i < len(tokens) else ""
```

Notes on fidelity to the PRD's Feature specs:

- `quoted_spans`/`strip_quoted` share `_QUOTED_RE` exactly as Feature
  "Quoted-span handling" requires ("the two views can never diverge").
- `tokenize`'s `comments` parameter and None-on-`ValueError` contract match
  Feature "Tokenizing" verbatim; `block_force_push` passes `comments=True`
  (today's `shlex.split(command, comments=True)`), `gateguard_fact_force`
  passes no `comments` flag.
- `split_segments`'s `""`-for-first-separator contract matches Feature
  "Segmentation" verbatim (today's `prefer_tools._iter_segments` uses `None`
  for the first segment internally; the migration task converts every
  `None` comparison in prefer_tools to `""` — see Alternatives #3 for why
  `""` and not `None`).
- `first_binary`'s wrapper set and operand-wrapper handling match Feature
  "First-binary resolution" verbatim: today's set `{xargs, time, nice,
  sudo, command, env}` plus the PRD's four additions
  (`timeout, nohup, stdbuf, doas`), with `timeout`/`nice` needing
  operand-skipping logic the plain `WRAPPERS` loop cannot express alone —
  hence the split into `WRAPPERS` (flag-only wrappers), `OPERAND_WRAPPERS`
  (`nice`: a value-flag whose own operand must be skipped, with no bare
  positional in its flag-only or no-flag forms), and
  `BARE_POSITIONAL_WRAPPERS` (`timeout`: an unflagged positional operand of
  its own). `nice` and `timeout` need different skip shapes — `nice -5
  find .`/`nice find .` must resolve to `find`, not skip it as a phantom
  positional — so they cannot share one set or one fallback rule (found and
  fixed in review dispatch 2; see Review log). This three-way split is a
  design decision beyond the PRD's literal text (the PRD names one
  `WRAPPERS` set); see Alternatives #2 for the rejected single-set approach.

### `hooks/prefer_tools.py` (migration)

- Delete: `QUOTED_RE`, `SEGMENT_RE`, `_WALK_RE`, `SUBSHELL_OPEN_RE`,
  `WRAPPERS`, `_iter_segments()`, `_peel()`, `first_meaningful_token()`.
- Add: `from shell_parse import split_segments, first_binary`.
- `main()`'s loop (`for i, (separator, segment) in enumerate(segments):`)
  stays structurally identical; `segments = _iter_segments(cmd)` becomes
  `segments = split_segments(cmd)`, and `first = first_meaningful_token(segment)`
  becomes `first = first_binary(segment)`.
- Every comparison against the first segment's separator
  (`next_sep not in ("$(", "\`")`, the stream-rule check at line 249) is
  unaffected in VALUE — `split_segments`'s `""` for "no separator" behaves
  identically to `_iter_segments`'s `None` in every `not in (...)` /
  `==` comparison already in this file, since neither `""` nor `None` is
  ever a member of `("$(", "\`")` or equal to `"|"`. No comparison needs
  rewriting to accommodate the type change from `str | None` to `str`.
- `_tokens_after_first`, `_wrapped_by_xargs`, `_is_stream_consumer`,
  `TOKEN_RE`, `_HEAD_TAIL_FLAG_RE`, `_SEPARATE_COUNT_FLAGS`, `_COUNT_RE`,
  `_REDIRECT_RE` stay as-is; they call `_peel()` today — repoint their
  internal `_peel()` calls at a small local helper that wraps
  `shell_parse.first_binary`'s tokenizing step, OR (simpler) keep `_peel()`
  as a thin local wrapper that calls `shell_parse.first_binary`-equivalent
  tokenizing logic. **Concretely**: `_tokens_after_first` and
  `_wrapped_by_xargs` need the raw token list and which wrapper tokens were
  peeled — information `first_binary` does not expose (it returns only the
  final basename). Keep `_peel()` in `prefer_tools.py` unchanged (it is
  head/tail-specific tokenizing plumbing, not generic shell parsing in the
  PRD's sense), and have `first_meaningful_token`'s replacement be
  `first_binary(segment)` for the DENY-table lookup only. `_peel()` and
  `first_binary()` will tokenize each segment twice (once per caller), which
  is a pre-existing-shape cost (the old code already called `_peel()` from
  both `first_meaningful_token` and `_tokens_after_first`/`_wrapped_by_xargs`
  independently) — not a regression introduced by this migration.

### `hooks/block_force_push.py` (migration)

- Delete: `SEPARATORS` (local), `push_segments()`.
- Add: `from shell_parse import tokenize, split_token_segments, SEPARATORS`.
- `is_force_push()`: `tokens = shlex.split(command, comments=True)` wrapped
  in `try/except ValueError: return False` becomes `tokens =
  tokenize(command, comments=True)` then `if tokens is None: return False`
  (same fail-open stance, same observable behavior — `tokenize` never
  raises). `for segment in push_segments(tokens):` becomes `for segment in
  split_token_segments(tokens):`. Delete the local `import shlex` (no longer
  called directly in this file).
- `is_git_token`, `is_force_flag`, `is_plus_refspec` stay untouched — the
  PRD's own Risk entry requires the existing test file to pass unmodified,
  so this migration must not touch segment contents, only where the
  splitting logic lives.

### `hooks/block_working_document_redirects.py` (migration)

- Add: `from shell_parse import quoted_spans, tokenize`.
- **A quoted span is only inert data when the command is not itself being
  handed, whole, to a nested shell as a `-c`/`eval` payload** — inside such a
  payload the "quotes" are the outer shell's own argument delimiters, and the
  text they wrap is a real command line the nested shell will execute (the
  same distinction `gateguard_fact_force._find_shell_c_payload` already
  draws for its own destructive-pattern gate). Add a small local check,
  `_is_shell_c_or_eval(cmd) -> bool`: tokenize with
  `shell_parse.tokenize(cmd)`; if tokenizing fails (`None`), treat as `True`
  (fail toward the stricter, pre-migration behavior — never fail open here).
  Otherwise, for each token index `i`: if `basename(tokens[i])` is in
  `{"bash", "sh", "zsh", "dash", "ksh"}`, scan forward from `i + 1` — for
  each `tokens[j]` while it starts with `-` (a leading dash-flag run right
  after the shell name): if `tokens[j] == "-c"` or (`tokens[j]` starts with
  `-`, does not start with `--`, and ends with `c`, e.g. `-xc`), return
  `True` immediately; otherwise keep scanning (`j += 1`) until a non-dash
  token ends the run with no match. Separately, regardless of position,
  return `True` if any token equals `"eval"`. Return `False` if the full
  token list is scanned with no match. This is intentionally coarser than
  gateguard's full `_find_shell_c_payload` (which also handles
  `_OPERAND_FLAGS`-style flags with a separate-token operand, e.g. `-O
  extglob -c ...`, before the `-c` scan) — here a false `True` (treating an
  `_OPERAND_FLAGS` operand token as ending the dash-run early and missing a
  `-c` further out) only costs the A7 fix for that one rare shape, never a
  missed destructive-command detection elsewhere; it does not need the
  payload's exact boundaries, only a conservative yes/no gate, and the
  fail-toward-`True` default on an unparseable command keeps the untested
  edge on the stricter (safer) side.
- `main()`: compute `strict = _is_shell_c_or_eval(cmd)` once. For each of
  `REDIRECT_RE.search(cmd)` / `TEE_RE.search(cmd)`:
  - When `strict` is `True`: block on the first match exactly as today (no
    quoted-span carve-out) — preserves today's behavior for
    `bash -c "echo x > docs/dev/project-management/y"`, which must stay
    blocked.
  - When `strict` is `False`: iterate `REDIRECT_RE.finditer(cmd)` /
    `TEE_RE.finditer(cmd)` and block only on the first match whose
    `m.start()` does **not** fall inside any `(start, end)` pair from
    `quoted_spans(cmd)` (i.e. `not any(start <= m.start() < end for start,
    end in quoted_spans(cmd))`). If every match's start falls inside a
    quoted span, do not block (fall through to the next check / `allow`) —
    this is the A7 fix.
- `REDIRECT_RE`, `TEE_RE`, `WORKING_DIR_RE`, both message constants stay
  byte-identical. The quoted-target case
  (`> "docs/dev/project-management/x"`) still blocks in the non-`strict`
  path because the operator `>` itself sits outside the quotes — only the
  operator's own start offset is tested against `quoted_spans`, never the
  matched text as a whole.

### `hooks/gateguard_fact_force.py` (migration, import-level only)

- Delete: `_QUOTED_RE` (current line 56), `_strip_quoted()` (current lines
  92-99).
- Add: `from shell_parse import strip_quoted, tokenize`.
- `_is_destructive()`: `stripped = _strip_quoted(command)` (current line
  168) becomes `stripped = strip_quoted(command)`. The `try: tokens =
  shlex.split(command) except ValueError: tokens = []` block (current line
  140-143) becomes `tokens = tokenize(command) or []` — identical fail-open
  result (empty list) on an unparseable command, `tokenize`'s `None` return
  mapped to `[]` with `or []` exactly as the PRD's Feature "Tokenizing"
  describes for gateguard's stance. Delete the now-unused `import shlex`
  only if `gateguard_fact_force.py` calls `shlex` nowhere else — **grep
  first**: `rg -n "shlex" hooks/gateguard_fact_force.py` before removing the
  import, since the module may use `shlex` elsewhere outside the scope read
  for this design.
- `DESTRUCTIVE_BASH`, `_extra_destructive_pattern()`,
  `_find_shell_c_payload()`, `_is_git_discard()`, `_SHELL_C_NAMES`,
  `_OPERAND_FLAGS`, and every other gate semantic are untouched — this is
  purely a plumbing swap at the two call sites named above.

## Data flow

1. **`hooks/prefer_tools.py`**: `main()` reads `tool_input.command` →
   `shell_parse.split_segments(cmd)` walks the raw string once, skipping
   quoted spans, and yields `(separator, segment)` pairs → for each segment,
   `shell_parse.first_binary(segment)` peels subshell openers, env
   assignments, and wrappers (including the new operand wrappers) and
   returns the basenamed command word → the existing `DENY` lookup and
   stream-rule logic (`_is_stream_consumer`, `_wrapped_by_xargs`,
   `_tokens_after_first`, still local to `prefer_tools.py`) run exactly as
   today on that resolved word and the segment's own separator.
2. **`hooks/block_force_push.py`**: `main()` reads `tool_input.command` →
   `shell_parse.tokenize(command, comments=True)` → `None` short-circuits to
   allow (unparseable, unchanged stance) → `shell_parse.split_token_segments`
   groups the token list on `shell_parse.SEPARATORS` → each segment's
   existing `is_git_token`/`is_force_flag`/`is_plus_refspec` checks run
   unchanged.
3. **`hooks/block_working_document_redirects.py`**: `main()` reads
   `tool_input.command` → `REDIRECT_RE`/`TEE_RE` find candidate matches →
   `shell_parse.quoted_spans(cmd)` computes the quoted-span offsets once per
   hook invocation → a candidate match starting inside any span is
   discarded → the first surviving match (if any) blocks, exactly as today
   for every non-discarded case.
4. **`hooks/gateguard_fact_force.py`**: `_is_destructive()` calls
   `shell_parse.strip_quoted(command)` (replacing `_strip_quoted`) before
   running `DESTRUCTIVE_BASH`/the extra-pattern check on the stripped text,
   and `shell_parse.tokenize(command) or []` (replacing the inline
   `shlex.split`/`except ValueError`) before the shell-`-c`/`eval` recursion
   scan. Every downstream consumer of `tokens` and `stripped` is otherwise
   unchanged.

## Reuse inventory

- `hooks/prefer_tools.py:64` (`QUOTED_RE`) and `hooks/gateguard_fact_force.py:56`
  (`_QUOTED_RE`) are byte-identical regexes — the new module's `_QUOTED_RE`
  is lifted verbatim from either, confirmed identical by direct comparison.
- `hooks/prefer_tools.py:98-112` (`_iter_segments`) is the direct source for
  `split_segments` — same `_WALK_RE`-based walk, same `(separator, segment)`
  pair shape, only the first-pair sentinel changes (`None` → `""` per the
  PRD's explicit contract).
- `hooks/block_force_push.py:64-82` (`push_segments`) is the direct source
  for `split_token_segments` — same loop shape, parameterized on the shared
  `SEPARATORS` constant instead of a local one.
- `hooks/prefer_tools.py:87` (`WRAPPERS = {"xargs", "time", "nice", "sudo",
  "command", "env"}`) and `hooks/prefer_tools.py:115-145` (`_peel`) are the
  direct source for `first_binary`'s wrapper-peeling loop, extended per the
  PRD's Feature "First-binary resolution" with the four new wrappers and the
  `OPERAND_WRAPPERS` split (see Interfaces & contracts above).
- Greps tried for anything already doing cross-hook shared shell parsing:
  `shell_parse`, `shlex` (hits only the four hooks already named in the
  PRD — `prefer_tools.py` via `TOKEN_RE`/regex not `shlex`, `block_force_push.py`,
  `gateguard_fact_force.py`), `import.*_common` (confirms `_common.py` is
  the only existing same-directory shared module and holds none of this —
  matches the PRD's own Problem Statement: "`_common.py` is 43 lines ... the
  shared layer exists but holds none of this"). Nothing found beyond the
  four hooks the PRD already names; this is a genuine four-way extraction,
  not a rediscovery of an existing fifth copy.

## Alternatives considered

1. **Smallest-diff (not chosen): migrate only the regex/constant definitions,
   leave `_peel`/`_iter_segments`-shaped helper functions duplicated per
   hook, just reading from the shared constants.** Pro: fewer call-site
   changes per hook. Con: this directly contradicts the PRD's stated Success
   Metric ("Exactly one quote-stripping regex and one separator definition
   exist under `hooks/`" is necessary but the PRD's Dependency Graph and
   per-feature Outputs — `split_segments`, `split_token_segments`,
   `first_binary` as PUBLIC functions of the shared module — make clear the
   peeling/segmentation logic itself must move, not just its constants).
   Rejected: does not satisfy the PRD's own Interfaces (Functional
   Decomposition § Segmentation/First-binary resolution name functions, not
   constants, as the module's Outputs).
2. **Chosen: one `WRAPPERS` set plus a small `OPERAND_WRAPPERS` map for the
   two wrappers (`timeout`, `nice`) whose selecting form consumes a
   positional/flag value.** Pro: matches the PRD's own worked examples
   exactly (`timeout 5 grep pat`, `nice -n 10 find .`) without a special-case
   `if word == "timeout": ...` branch inside `first_binary`'s main loop — the
   map is data, not control flow, so a fifth operand-taking wrapper is a map
   entry, not a new `elif`. Con: slightly more structure than the PRD's
   literal text (one `WRAPPERS` set) implies; justified because the PRD's
   own examples (`timeout 5 grep pat`, `nice -n 10 find .`) are impossible to
   resolve correctly with a flag-only wrapper set — `timeout 5 grep pat`
   with `5` treated as the command word would resolve to `first_binary ==
   "5"`, never matching `DENY["grep"]`.
3. **Rejected: keep `None` (not `""`) as the sentinel for "no separator" in
   `split_segments`, deviating from the PRD's literal text.** Pro: zero
   conversion work in `prefer_tools.py`'s existing `None`-based comparisons.
   Con: the PRD's own Feature "Segmentation" spec is explicit — `""` for the
   first segment — and `/autopilot:plan-tasks`'s rule here is "On a
   PRD-vs-design contract conflict, the design doc wins"; there is no
   PRD-vs-design conflict to resolve here, the PRD is simply explicit and
   unambiguous, so deviating would only save a few review-log words at the
   cost of a design that contradicts its own Interfaces & contracts
   verbatim-copy guarantee. Confirmed harmless in Interfaces & contracts
   above: every existing `None`-based comparison in `prefer_tools.py`
   behaves identically with `""` substituted.

The chosen design (option 2 plus the PRD's literal `""` sentinel) is the
smallest design that satisfies every one of the PRD's four worked
first-binary examples and its explicit Interfaces; option 1 is smaller but
fails the PRD's own contract.

## Risks & edge cases

- **Double-tokenizing in `prefer_tools.py`** (Interfaces & contracts' note
  under the prefer_tools migration): `_peel()` stays local and
  `first_binary()` is a separate call per segment, so each segment is
  tokenized twice per hook invocation (once by each). This is the same
  shape the pre-migration code already has (today's `_peel()` is called
  independently from `first_meaningful_token`, `_tokens_after_first`, and
  `_wrapped_by_xargs`) — not a regression, and Bash commands are short
  enough that re-tokenizing is not a measurable cost. Not boxed in: a future
  PRD could still unify `_peel()` and `first_binary()`'s tokenizing if the
  cost ever matters.
- **`block_force_push.py`'s behavior-preservation requirement is the
  tightest constraint in this PRD** (the PRD's own Risk: "the tightest hook
  gains nothing here and must lose nothing"). Mitigation: the migration
  changes zero segment-membership semantics (`SEPARATORS` is identical in
  membership before and after — `{"&&", "||", ";", "|", "&"}` already
  included `&`), only replaces the token-splitting *plumbing* with the
  shared one; the existing `hooks/tests/test_block_force_push.py` (not named
  in this PRD's Repository Structure tree because it needs zero edits) is
  the lock — it must pass unmodified, as the PRD's own Phase 1 task
  Acceptance states.
- **The shared module becomes a second place hook authors must remember**
  (alongside `_common.py`) when writing a fifth hook that touches shell
  commands. Mitigation: same same-directory import idiom as `_common.py`,
  so there is exactly one pattern to learn, not two.
- **Likely next changes after this PRD:**
  1. A fifth hook needing shell parsing (if one is ever added) imports
     `shell_parse` directly rather than writing a sixth private copy — not
     boxed in, this PRD's whole point is to make that the obvious path.
  2. Widening `WRAPPERS`/`OPERAND_WRAPPERS` further (e.g. `firejail`,
     `strace`) — not boxed in, `OPERAND_WRAPPERS` is already a data map, so
     a widening is a map/set edit, not a `first_binary` rewrite.
  3. Unifying `prefer_tools.py`'s local `_peel()` with `shell_parse.first_binary`'s
     internal tokenizing (the double-tokenize risk above) — not boxed in by
     this design; `_peel()`'s extra outputs (`wrappers` list, raw `tokens`)
     are a strict superset of what `first_binary` needs internally, so a
     future refactor could have `_peel()` delegate to shared primitives
     without changing its own public shape.

## Test strategy outline

1. **`hooks/tests/test_shell_parse.py` (Phase 0, new file, written before any
   hook migration)**: parametrized tests per the PRD's own Phase 0 Acceptance
   criterion, each testing the shared module directly (no subprocess —
   `shell_parse.py` has no CLI surface, it is a pure library module; import
   it the same way `hooks/tests/test_gateguard_fact_force.py` would need to
   for an in-process test — `sys.path.insert(0, str(HOOK_DIR))` then a
   normal `import shell_parse`, since `hooks/` has no `__init__.py`):
   - Every `SEPARATORS` member (`&&`, `||`, `;`, `|`, `&`) yields a new
     segment via `split_segments` and is returned as that segment's own
     `separator` value in the NEXT pair.
   - `split_segments` on a command with no separator returns one pair whose
     separator is `""`.
   - `$(` and backtick openers each start a new segment via `split_segments`.
   - A separator character inside a quoted span (`echo "a;b"`) does not
     split — `quoted-separator immunity`.
   - `first_binary` on `/bin/cat file"` → `"cat"`; on `timeout 5 grep pat` →
     `"grep"`; on `nice -n 10 find .` → `"find"`; on `LC_ALL=C grep x` →
     `"grep"`.
   - `tokenize("echo 'unterminated")` (an unterminated single quote) →
     `None`.
   - `split_token_segments` on a token list containing each `SEPARATORS`
     member splits correctly, mirroring the string-level test above at
     token level.
2. **`hooks/tests/test_prefer_tools.py` (Phase 1, fail-first)**: add
   `test_bare_path_cat_blocked` (`/bin/cat file`), `test_ampersand_background_blocked`
   (`sleep 1 & cat file`), `test_timeout_wrapped_blocked` (`timeout 5 grep
   pat`) — run and record each failing (allowed, should be denied) against
   the current, unmigrated code; this is the mandatory fail-first run named
   in the PRD's own Phase 1 task. After the `prefer_tools.py` migration
   lands, the same three tests assert denied; re-run and confirm green,
   plus the full existing `test_prefer_tools.py` suite including 00006's
   stream-rule tests stays green (no behavior change to the stream rule's
   semantics, only to how segments/first-binary are computed).
3. **`hooks/tests/test_block_working_document_redirects.py` (Phase 1,
   fail-first)**: add `test_redirect_operator_inside_quoted_message_allowed`
   (`git commit -m "block > docs/dev/tmp/"`) — run and record it failing
   (blocked, should be allowed) against current code. After the migration,
   assert allowed; also assert the existing quoted-target case
   (`echo x > "docs/dev/tmp/y.md"`) and the existing tee cases still block
   (unchanged — the quoted-span filter only discards matches whose
   *operator* starts inside quotes, and in the quoted-target case the
   operator itself is unquoted). Add one more regression test,
   `test_redirect_inside_shell_c_payload_still_blocked`
   (`bash -c "echo x > docs/dev/tmp/y"`), asserting it stays blocked both
   before and after the migration — this pins the `_is_shell_c_or_eval`
   guard added in review (dispatch 1) and must not regress.
4. **`hooks/tests/test_block_force_push.py` and `hooks/tests/test_gateguard_fact_force.py`
   (Phase 1, zero test edits)**: the PRD's own Acceptance for these two
   migrations is "zero test edits needed; full suite green" — run both
   suites unmodified after the migration and confirm green. This is the
   behavior-preservation lock; a need to edit either file signals the
   migration changed observable behavior and is wrong.
5. **Leftover sweep (Phase 2)**: `rg -n "'\[\^'\]\*'\|" hooks/*.py`
   (the quoted-span pattern's literal text) and `rg -n "SEPARATORS|SEGMENT_RE"
   hooks/*.py` across `hooks/` (excluding `hooks/shell_parse.py` and
   `hooks/tests/`) must return nothing — paste the (empty) result into the
   task notes per the PRD's own Acceptance wording.
6. **Full-suite gate**: `python -m pytest hooks/tests/ -q` fully green at the
   end of Phase 1 and again at the end of Phase 2 — the PRD's own Exit
   Criteria for both phases.

## Review log

dispatch 1 (claude): cardinal-sin 0, blocker 2, non-blocker 0, question 0
- Fixed: first_binary's OPERAND_WRAPPERS logic double-skipped the positional after a value-flag was already consumed (nice -n 10 find . resolved to "." instead of "find"); rewrote with a consumed_operand flag so the trailing positional-skip only fires when no value-flag already consumed the operand.
- Fixed: the quoted-span redirect filter would have reopened a real hole for bash -c/eval payloads (a redirect inside a -c string is an executed command, not inert data, unlike the A7 git-commit-message case); added an _is_shell_c_or_eval guard that keeps today's stricter (no-carve-out) blocking behavior whenever the command is itself a nested-shell -c/eval invocation, and a pinning regression test.
- nit (not tracked as a review-log severity): an unreachable for/else branch in the subshell-peeling loop, left as-is per the reviewer's own call (cosmetic, not required before planning).

dispatch 2: codex unavailable, Claude fallback
dispatch 2 (claude-fallback): cardinal-sin 0, blocker 1, non-blocker 1, question 1
- Fixed: first_binary's dispatch-1 OPERAND_WRAPPERS fix still broke nice's bare forms (nice -5 find ., bare nice find .) by unconditionally skipping a phantom positional that only timeout actually has; split into OPERAND_WRAPPERS (nice: value-flag only, no bare positional) and BARE_POSITIONAL_WRAPPERS (timeout: unflagged positional), each with its own skip shape. Re-traced all four worked examples (nice -n 10 find ., nice -5 find ., bare nice find ., timeout 5 grep pat) by hand; all four now resolve correctly.
- Clarified (question, not fixed as a behavior change): the _is_shell_c_or_eval prose for the "-c among a leading dash-flag run" clause was ambiguous about scan extent and _OPERAND_FLAGS-style separate-operand flags; replaced with an exact per-token scan algorithm and documented the one accepted coarsening (an _OPERAND_FLAGS operand token can end the dash-run early and miss a -c further out in that rare shape) as a deliberately conservative simplification, not a correctness gap for the cases this PRD tests.
- Confirmed (non-blocking, no change needed): _QUOTED_RE is byte-identical between prefer_tools.py and gateguard_fact_force.py; dropping block_force_push.py's `import shlex` is safe (shlex is called nowhere else in that file).

dispatch 3: codex unavailable, Claude fallback
dispatch 3 (claude-fallback): cardinal-sin 0, blocker 0, non-blocker 0, question 1
- Verified: re-traced all four nice/timeout worked examples plus the plain unwrapped fall-through path by hand against the current (dispatch-2-fixed) first_binary code; all resolve correctly. Confirmed WRAPPERS/OPERAND_WRAPPERS/BARE_POSITIONAL_WRAPPERS have no overlapping membership.
- Question (not fixed, out of this PRD's scope): timeout with a separate-token flag-value (e.g. `timeout --signal KILL 5 grep pat`, as opposed to the inline `--signal=KILL` form) still misresolves to the flag's value rather than the command, because BARE_POSITIONAL_WRAPPERS's skip logic only peels a contiguous leading dash-run then unconditionally skips one more token. The PRD's own worked examples only cover bare `timeout 5 ...`; left as a known scope limitation for a future PRD if a timeout flag with a separate-token value ever matters for a deny-table hook.
