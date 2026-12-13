# Design: Fix prefer_tools stream false positives

## Architecture fit

Single-hook change inside the existing `hooks/prefer_tools.py` PreToolUse Bash
hook (Component Boundaries: `hooks/hooks.json` registers it in the `Bash`
matcher block, after the cheap exit-code denies and before `gateguard`). No new
module, no new hook registration, no change to `hooks/_common.py`'s
`allow`/`block`/`read_input` contract. The capsule's noted root cause —
`SEGMENT_RE.split` treats every segment identically with no notion of a
"stream-fed segment" — is exactly what this design closes. `_AUTOPILOT_LOOP`
loop-mode advisory behavior (PRD 00003, already shipped) is orthogonal and
untouched: the loop-mode branch fires only when `target = DENY.get(first)` is
truthy, so segments this design reclassifies as allowed never reach it.

## Module placement

- **Edit** `hooks/prefer_tools.py` — replace the bare `SEGMENT_RE.split(scan)`
  iteration with a separator-aware segment iterator; add the no-file-operand
  check for `head`/`tail`; change the `grep` pipe-position deny message.
  New/changed symbols: `_iter_segments`, `_tokens_after_first`,
  `_is_stream_consumer`, `_HEAD_TAIL_FLAG_RE`, `DENY_GREP_PIPE`, plus
  `main()`'s loop body and `first_meaningful_token` refactored to share a
  common `_peel()` helper with `_tokens_after_first` (see Interfaces &
  contracts).
- **Edit** `hooks/tests/test_prefer_tools.py` — update
  `test_piped_tail_message_offers_applicable_fix` (its fixture now allows, see
  Risks) and `test_blocks_grep_piped_to_head`'s assumption is unaffected
  (first segment is `grep`, not pipe-introduced); add new test cases for the
  matrix in the PRD's Test Strategy.
- **Edit** `rules/tools.md` — rewrite the `cmd | head` / `cmd | tail` bullet
  (lines 21) from "run bare / redirect" to "allowed, no replacement exists".
- **Edit** `CHANGELOG.md` — `[Unreleased]` → `### Fixed` entry.

No new files.

## Interfaces & contracts

```python
# hooks/prefer_tools.py

# A segment paired with the separator that introduced it. The first segment
# has separator None. Unlike dispatch-1's draft, there is no separate
# quote-stripped `segment` vs. raw `raw_segment` pair here — see the
# dispatch-2 (codex) rewrite below: offset-mapping between a stripped and an
# unstripped string was itself the bug (codex findings 1-2), so this design
# now splits the ORIGINAL `cmd` directly and does all tokenizing on raw text.
_Segment = tuple[str | None, str]  # (separator, segment_text) — segment_text is RAW, never quote-stripped

def _iter_segments(cmd: str) -> list[_Segment]:
    """Split the ORIGINAL `cmd` (not a quote-stripped copy) into
    (separator, segment) pairs, splitting on SEGMENT_RE only where a match
    falls OUTSIDE a quoted span.

    Implementation: walk `cmd` once with a single regex alternation that
    tries `QUOTED_RE` first and `_SEGMENT_SPLIT_RE` second
    (`_WALK_RE = re.compile(f"(?:{QUOTED_RE.pattern})|({_SEGMENT_SPLIT_RE.pattern})")`,
    via `re.finditer`); a quoted-span match is skipped over verbatim (its
    characters stay in the current segment, never becomes a split point — this
    is what makes `grep foo "a|b"` keep `"a|b"` as literal data), and a
    separator-match (group 1 non-None) ends the current segment and starts a
    new one, recording which separator token introduced it. `||` is matched as
    one token by `\|\|?` already (existing behavior, unchanged) so a lone `|`
    is never misread as half of `||`. There is exactly one string in play
    throughout (`cmd`), so no index ever needs to be translated between two
    different strings — this is the structural fix for codex findings 1 and 2
    below, not an added correction layer on top of the old two-string
    approach.

    Each returned `segment` is fed to `first_meaningful_token` and to the new
    tokenizers below AS-IS (quotes and all) — the existing
    `QUOTED_RE.sub("", cmd)` pass (`scan`) is used ONLY for `first_meaningful_token`
    lookups that were already quote-blind before this PRD (unchanged), and is
    NOT used for the new stream-consumer / command-substitution checks, which
    must see real quoting to work correctly (see Interfaces below).
    """

# Flag-operand forms this PRD must recognize for head/tail, enumerated so the
# "every token is a flag or its operand" check has a closed, testable set:
#   -n, -n20, -n 20, --lines, --lines=20, --lines 20   (head/tail line count)
#   -c, -c100, -c 100, --bytes, --bytes=100, --bytes 100 (byte count)
#   -<digits>                                            (legacy `-20` form)
#   -q/--quiet/-v/--verbose/--silent (head), -f/--follow/-F (tail)           -- NOTE: see Risks, -f/-F/--follow excluded from the "consumes stdin" allow
# `--` (end-of-flags) is handled SEPARATELY in `_is_stream_consumer` below,
# NOT folded into this regex — codex (dispatch 2) BLOCKER 3: a prior draft let
# `--` match this regex as "just another flag", so anything after it (which
# POSIX semantics mark as a literal operand regardless of its shape, e.g.
# `tail -- -20` meaning a file literally named `-20`) was still fed back
# through this same regex and could wrongly match as a flag too. `--` is
# therefore matched as its own token check, and ends flag scanning: every
# token after it is an operand by definition and fails the check outright.
_HEAD_TAIL_FLAG_RE = re.compile(
    r"^(-[nc]\d*|--lines(=\d+)?|--bytes(=\d+)?|-\d+|-[qvz]+|--quiet|--silent|--verbose|--zero-terminated)$"
)
# tail-only follow flags are NOT in this set — `tail -f log` keeps today's
# deny (file-reading follow mode is explicitly out of scope, PRD line 31).

def _tokens_after_first(segment: str) -> list[str]:
    """Tokenize RAW `segment` (quotes and all - see `_iter_segments`'s
    docstring; `segment` is never quote-stripped) the same way
    `first_meaningful_token` does (peel subshell openers, env-var
    assignments, and WRAPPERS), then return every token AFTER the command
    word by splitting the remainder on `\\s+` — so `sudo tail -n 20` yields
    `["-n", "20"]`. Refactored to share `first_meaningful_token`'s peeling
    loop (both now call a common `_peel(segment) -> (command_index, tokens)`
    helper) so the two can never drift on what counts as the command word.

    Operating on the RAW segment (unlike dispatch-1's draft, which tokenized
    the quote-stripped `segment`) is what fixes codex BLOCKER 1: a quoted
    filename like `tail -n 20 "file.log"` must tokenize to `["-n", "20",
    "\\"file.log\\""]`, not to `["-n", "20"]` with the quoted operand
    silently erased - the quote-stripped form was indistinguishable from the
    pure-flag form and would have wrongly allowed a real file read.
    """

def _is_stream_consumer(rest_tokens: list[str]) -> bool:
    """True when every token in `rest_tokens` (from `_tokens_after_first`,
    RAW - quotes intact) is consumed as one of:
    - a token matching `_HEAD_TAIL_FLAG_RE`, or
    - a bare digit-only token immediately following a flag that takes a
      separate argument (`-n 20`, `--lines 20`, `-c 100`, `--bytes 100`), or
    - nothing at all (empty `rest_tokens` - bare `head`/`tail` after a pipe,
      e.g. `cmd | tail`, which reads the whole stream - allow).

    The caller (`main()`) gates this function's result behind an additional
    check that `_is_stream_consumer` itself cannot see: whether the NEXT
    segment in the whole command is `$(`- or backtick-introduced. That check,
    not this function, is what denies `foo | tail $(echo /etc/passwd)` — see
    Risks & edge cases, "command substitution supplying the operand"
    (dispatch-3 codex BLOCKER).

    Scanning stops and returns False (deny) at the FIRST token that is
    either: not flag-shaped (a quoted or bare file operand - this is what a
    real file argument looks like, quoted or not, since `_tokens_after_first`
    never strips quotes), OR the literal token `--` with anything after it
    in `rest_tokens` (POSIX end-of-flags: everything following is a literal
    operand regardless of its own shape, e.g. `-20` after `--` names a file,
    not a flag - codex BLOCKER 3). A bare trailing `--` with nothing after it
    is still "all flags" (no operand was actually supplied) and does not by
    itself deny.
    """

def main() -> None:
    ...
    segments = _iter_segments(cmd)
    for i, (separator, segment) in enumerate(segments):
        first = first_meaningful_token(segment)
        target = DENY.get(first)
        if not target:
            continue
        next_sep = segments[i + 1][0] if i + 1 < len(segments) else None
        if (
            separator == "|"
            and first in ("head", "tail")
            and next_sep not in ("$(", "`")
        ):
            rest = _tokens_after_first(segment)
            if _is_stream_consumer(rest):
                continue  # allowed: no dedicated-tool replacement for a stream
        if loop_mode:
            allow_with_advisory(_loop_advisory(first))
        reason = _deny_reason(first, separator)  # grep gets the two-path message below
        block(reason)
    allow()
```

```python
# Updated DENY-message shape for grep, pipe position only (first-segment grep
# keeps today's single-path message unchanged — a first-segment grep has no
# stdin to read, it IS the file-reading step):
DENY_GREP_PIPE = (
    "Use `rg <pattern> <path>` to search a file, or `cmd | rg <pattern>` to "
    "search a command's output. The native Grep tool is unavailable in this "
    "build."
)
```

`rules/tools.md` line 21 becomes:

```markdown
- `cmd | head` / `cmd | tail` with no file argument (trimming command output) → **allowed** — Read/Grep only read files, not a process's stdout, so no dedicated-tool replacement exists. `cmd | head -n file` / `cmd | tail -n file` (a file argument present) stay denied; `Read` replaces those.
```

## Data flow

Revised shape (codex dispatch-2 fix, see Risks): stdin JSON → `read_input()`
→ `cmd` string → `_iter_segments(cmd)` walks `cmd` directly, skipping quoted
spans as split points → (separator, RAW segment) pairs → per-segment
`first_meaningful_token` → `DENY` lookup → allow or block. There is now only
ONE string (`cmd`) in play end to end — the module-level `QUOTED_RE.sub`
variable `scan` the old code built is removed; `_iter_segments` already does
quote-aware splitting itself (treating a quoted separator as non-splitting,
the same outcome `scan` + `SEGMENT_RE.split` gave before, by a different
mechanism), so nothing downstream needs a second, pre-stripped string.
`first_meaningful_token` and the new `_tokens_after_first` both now receive
the RAW segment and are unaffected in the cases that matter: both only ever
read the FIRST token (or skip to it) to find the command word, which a
leading quote character never obscures in any existing or new test fixture.
The only new data threaded through is the separator token paired with each
segment (previously discarded by `SEGMENT_RE.split`) and, for a
pipe-introduced `head`/`tail` segment, the segment's RAW remaining tokens
after the command word — both computed and consumed within the same loop
iteration, nothing persisted.

## Reuse inventory

- `hooks/prefer_tools.py::first_meaningful_token` — reused as-is for getting
  the command word of each segment; no change to its wrapper/env-assignment
  peeling.
- `hooks/prefer_tools.py::SEGMENT_RE`, `QUOTED_RE`, `SUBSHELL_OPEN_RE` — reused
  as-is; only the *splitting call site* changes (capturing variant), not the
  patterns.
- `hooks/_common.py::allow`/`block`/`read_input` — reused unchanged; this PRD
  changes verdicts and messages, not the signaling primitives.
- nothing found for "tokenize a shell segment into flag vs. operand" greps
  tried: `rg "def.*token" hooks/`, `rg "flag" hooks/`, `rg "operand" hooks/`,
  `rg "shlex" hooks/` — no existing flag/operand parser in the repo; `shlex`
  itself is stdlib and considered in Alternatives but not reused here (see
  below).
- `rg "getopt|argparse" hooks/prefer_tools.py` — none; the hook deliberately
  avoids a general CLI-parsing library (stdlib-only constraint, capsule Key
  Invariant).

## Alternatives considered

1. **Smallest-diff: regex flag-form allowlist on the raw remaining string**
   (chosen for the flag-recognition step, see `_HEAD_TAIL_FLAG_RE` above) vs.
   **a full `shlex.split` + per-token classification**. A single regex that
   requires the *entire* remainder to be `(flag(=val)?\s*)*` is simpler and
   has no shell-metacharacter edge cases to mishandle (no quotes, globs, or
   `=` splitting ambiguity to get wrong) — but it's less precise than
   tokenizing and classifying each token independently. Chosen: tokenize with
   `re.split(r"\s+", ...)` (already the pattern `first_meaningful_token` uses)
   and classify each token against `_HEAD_TAIL_FLAG_RE`, treating a bare
   numeric token as an operand of the *preceding* flag only when that flag
   takes a separate argument (`-n`, `--lines`, `-c`, `--bytes`) — this handles
   `-n 20` correctly without misreading a stray bare `20` as a file named
   `20`. The extra size buys correctness on the `-n 20` two-token form, which
   the PRD's acceptance criteria explicitly requires (`-n20`, `-n 20`,
   `--lines=20` are all listed).
2. **Separator-aware iteration via a capturing regex (`_iter_segments`,
   chosen)** vs. **re-scanning the original `cmd` string for `|` boundaries
   around each `SEGMENT_RE.split` result**. The second avoids changing
   `SEGMENT_RE`'s call site but requires re-deriving each segment's start
   offset in `scan` to know which separator preceded it — fragile once
   `QUOTED_RE.sub("", cmd)` has already shifted offsets. Chosen: pair
   separators with segments in one pass using a capturing variant of the
   existing pattern, which is the standard `re.split` idiom for "split and
   keep delimiters" and needs no offset arithmetic.
3. **Global flag instead of per-segment separator tracking**: scan once for
   whether *any* `|` exists before the `head`/`tail` segment, rather than
   checking that the *immediately preceding* separator is specifically `|`.
   Rejected: `cargo test | tail -5 && echo done` has a `|` earlier in the
   command but the `tail` segment there is still pipe-introduced so this
   distinction doesn't bite on that example — but `echo $(cmd | tail) && tail
   file` would wrongly allow the second `tail` under a "any `|` present"
   rule. Per-segment immediate-separator tracking is the only form that
   satisfies the PRD's `cargo test && tail out.log` (deny) vs. `cargo test |
   tail -20` (allow) pair precisely.

## Risks & edge cases

- **Loophole abuse** (PRD Risk 1): `true | tail file` — `file` is a bare
  non-flag token in RAW `rest_tokens`, `_is_stream_consumer` returns False,
  deny preserved. `cmd | tail -n "$(cat file)"` and the unquoted
  `cmd | tail -n $(cat file)`: both deny. The quoted form denies because
  `_tokens_after_first` now tokenizes the RAW segment (quotes intact, per
  codex BLOCKER 1's fix) — the quoted operand token is neither flag-shaped
  nor a bare digit, so scanning stops at it. The unquoted form denies for the
  pre-existing reason (unchanged): its own `$(` is a live `SEGMENT_RE`
  separator, so `_iter_segments` splits it into a further `cat file` segment
  that denies on `cat` before `tail`'s own check runs. **History**: dispatch
  1 (Claude) first flagged this as a BLOCKER against an earlier draft that
  tokenized the quote-STRIPPED segment (where the quoted operand vanished
  entirely, making `tail -n ` look like bare flags); that draft's fix
  (a separate `_has_command_substitution` raw-text scan layered on top of a
  still-stripped tokenizer) was itself replaced by dispatch 2 (codex)
  BLOCKERs 1-2, which found the two-string offset-mapping approach unsound in
  general, not just for this one case. The current design's structural fix —
  `_iter_segments` splits the ONE original `cmd` string and every downstream
  tokenizer sees raw, unstripped text — closes the quoted-operand case as a
  side effect of fixing the general problem, with no separate substitution
  check needed. `cmd | tail -- file` (GNU `--` end-of-flags marker followed
  by a real file) — codex BLOCKER 3: `--` no longer matches
  `_HEAD_TAIL_FLAG_RE` and is handled by its own rule in
  `_is_stream_consumer` (anything after a `--` token is a literal operand by
  POSIX convention, regardless of shape); `file` after it stops the scan,
  still denies. `tail -- -20` (an option-shaped token appearing AFTER `--`,
  meant as a literal filename) — this is the exact case the old regex-only
  `--` handling got wrong; the token-position rule denies it correctly
  because scanning stops at `--` and everything after is an operand
  unconditionally. Covered by dedicated test cases for both forms.
- **Command substitution supplying the operand** (dispatch-3 codex BLOCKER,
  the one real finding under its fabricated citations): `foo | tail $(echo
  /etc/passwd)` — before this PRD, any `tail` segment denies unconditionally
  regardless of position, so this already denied at the `tail` segment
  itself. Without the fix below, THIS PRD would have introduced a bypass:
  the pipe-introduced `tail` segment ends right before the `$(` (SEGMENT_RE
  already treats `$(` as a separator, consuming it out of the segment text),
  so `rest_tokens` is empty — which the bare-`tail`-after-pipe rule above
  treats as "reads the whole stream, allow." The REAL operand (the
  `/etc/passwd` path) lives entirely in the next, separately-split segment
  (`echo /etc/passwd)`), which is not itself denied (`echo` isn't in `DENY`)
  — so the command would sail through the whole hook while bash actually
  executes `tail /etc/passwd`. Fixed in `main()`: before trusting
  `_is_stream_consumer`'s verdict for a pipe-introduced `head`/`tail`
  segment, check whether the IMMEDIATELY NEXT segment (from the same
  `_iter_segments(cmd)` call) is `$(`- or backtick-introduced; if so, deny
  unconditionally — the operand is being supplied through a substitution
  this hook cannot safely validate, so default-to-deny applies (the same
  posture the hook already takes everywhere else for anything it can't
  positively classify as safe). `foo | tail -n $(cat count_file)` denies by
  the same rule (dynamic count form), even though a human reading it might
  expect an allow — accepted: the PRD's acceptance criteria name only static
  flag-operand forms, and denying the dynamic form is the conservative
  choice when there is no way to validate what the substitution produces.
- **Flag-operand parsing diverges from coreutils reality** (PRD Risk 2):
  `-f`/`-F`/`--follow` (tail's follow mode) are deliberately *excluded* from
  the "consumes stdin, allow" set even in pipe position, because
  `cmd | tail -f` behaves like a live monitor, not a one-shot stream trim, and
  the PRD's edge-case list only commits to non-follow forms. This keeps
  today's `tail -f log` deny intact (PRD line 31, "unchanged") and avoids
  claiming a follow-mode allow the PRD never asked for. **Explicit answer to
  codex's dispatch-2 QUESTION** ("is follow mode an explicit exception for
  piped invocations?"): no — `cmd | tail -f` is denied exactly like standalone
  `tail -f log`, because `-f`/`-F`/`--follow` are simply absent from
  `_HEAD_TAIL_FLAG_RE`, so any `rest_tokens` containing one fails
  `_is_stream_consumer` and falls through to today's deny. No separate
  follow-mode carve-out exists or is needed; this is pinned by a dedicated
  test (`cmd | tail -f log` denies) in Test strategy outline.
- **Existing test regression**: `test_piped_tail_message_offers_applicable_fix`
  (`hooks/tests/test_prefer_tools.py:64`) currently asserts `uv sync 2>&1 |
  tail -20` is **denied** with the bare-command/redirect message. Under this
  design that exact command is now **allowed** (pipe-introduced, `-20` is a
  flag-only operand) — this is the PRD's headline fix, not a regression to
  guard against. The task plan must rewrite this test to assert allow (return
  code 0, no stdout envelope since no `_AUTOPILOT_LOOP`), and its old
  assertion content moves to a new test pinning the deny message for a
  genuine file-operand form, e.g. `cmd | tail -20 file.log`.
- **`2>&1` before the pipe**: `uv sync 2>&1 | tail -20` — `2>&1` is not a
  `SEGMENT_RE` separator (no `;`, `&&`, `||`, `$(`, backtick, or `|` inside
  it), so the whole `uv sync 2>&1` is segment 1 (first-meaningful-token `uv`,
  not denied) and ` tail -20` is segment 2, `|`-introduced. Confirmed correct
  by tracing `SEGMENT_RE` against this exact fixture.
- **Likely next changes**: (1) a dedicated `-f`/follow-mode stream carve-out
  if an agent hits that false positive next (this design's flag set is
  structured as one named constant specifically so adding a case there later
  is a one-line change, not a re-derivation); (2) extending the same
  separator-aware iterator to `grep` for a future `cmd | grep -c` operand
  check, should that ever need distinguishing from `grep pattern file` — the
  iterator is written generically (segment + separator, not head/tail-
  specific) so it does not box this in.
- **Conflict with PRD 00003** (capsule note, same file, already shipped):
  00003's loop-mode advisory branch (`allow_with_advisory`) is reached only
  from inside the `if target:` branch, which this design enters only for
  segments still denied after the new stream-consumer check — no textual
  overlap, both already verified by reading the current file above.

## Test strategy outline

Extend `hooks/tests/test_prefer_tools.py` with a matrix class
`TestStreamConsumerHeadTail`, subprocess-based like the rest of the file:

- Allow: `cargo test | tail -20`, `cmd | head -n5`, `cmd | tail -n 20`,
  `cmd | tail --lines=20`, `cmd | tail --lines 20`, `cmd | head -c 100`,
  `cmd | tail -5` (legacy form), `cmd | tail` (bare, empty `rest_tokens`).
- Deny (file operand in pipe position, each form from codex BLOCKER 1):
  `cmd | tail -20 file.log`, `cmd | tail file`, `cmd | tail -n 20 "file.log"`
  (quoted file operand — pins codex BLOCKER 1's fix directly: with a
  quote-stripping tokenizer this would wrongly allow).
- Deny (`--` end-of-flags, codex BLOCKER 3, each separator form so the fix
  isn't pinned only at the pipe-separator case): `cmd | tail -- file`
  (ordinary file after `--`), `cmd | tail -- -20` (option-shaped token AFTER
  `--`, must still deny because `--` ends flag scanning unconditionally —
  this is the exact case a `--`-as-flag regex gets wrong), `cmd | tail --`
  alone (nothing after `--`, allow — no operand was actually supplied).
- Deny (unchanged, non-`|` separators, one case per separator so the pipe
  requirement is isolated per codex's non-blocker): `cargo test && tail
  out.log`, `echo $(tail f.log)`, `cargo test; tail out.log`, `cargo test ||
  tail out.log`, `` cargo test; `tail out.log` `` (backtick form, previously
  untested).
- Deny (unchanged, first-segment / follow mode): `cat file | tail -5` (denies
  at `cat`), `tail -f log` (follow mode, standalone), `cmd | tail -f log`
  (follow mode in pipe position — answers codex's QUESTION explicitly: still
  denied, no follow-mode carve-out).
- Rewrite `test_piped_tail_message_offers_applicable_fix` to assert allow for
  `uv sync 2>&1 | tail -20`; add a new test pinning the file-operand deny
  message for `cmd | tail -20 file.log`.
- Regression tests for the raw-tokenizing fix's quoted-operand cases (the
  scenario dispatch 1 first raised and dispatch 2 generalized): deny
  `cmd | tail -n "$(cat file)"` and deny `cmd | tail -n $(cat file)` (both
  must stay denied).
- `cmd | sudo tail -n 20` (wrapper between `|` and the command word) allows,
  proving `_tokens_after_first` shares `first_meaningful_token`'s wrapper
  peeling rather than diverging on it.
- Dispatch-3 codex BLOCKER regression: `foo | tail $(echo /etc/passwd)`
  denies (bare pipe-tail immediately followed by a `$(`-introduced segment);
  `foo | tail -n $(cat count_file)` denies (same rule, flag-only
  `rest_tokens` case); `foo | tail -5` (no following segment at all) still
  allows, proving the new next-segment check doesn't regress the ordinary
  last-segment case.
- Existing tests unaffected by the segmentation rewrite (regression guard,
  since `_iter_segments` now walks `cmd` directly instead of a pre-stripped
  `scan`): `test_allows_denied_word_inside_quoted_message` and
  `test_allows_denied_word_inside_double_quotes` must stay green unmodified —
  a quoted `|`/`&&`/etc. inside a string must still never become a split
  point under the new quote-aware walk.
- New `TestGrepPipeMessage` case: `ps aux | grep foo` denies with a message
  containing both `rg <pattern> <path>` and `cmd | rg <pattern>` substrings
  (not the old single-path wording); existing `test_blocks_grep_piped_to_head`
  (first-segment grep) stays green unmodified since its deny path is
  untouched.
- `rules/tools.md` gets no automated test (docs); verified by re-reading it
  against the shipped behavior in Phase 1 review, per the PRD's own exit
  criterion.

Run `python -m pytest hooks/tests/test_prefer_tools.py -q` then the full
`hooks/tests/` suite before closing Phase 0/1/2.

## Review log

- non-blocker: declared exports list was incomplete vs. pseudocode (missing `_is_stream_consumer`, `_tokens_after_first`, `_deny_reason`) — fixed by listing all new/changed symbols explicitly in Module placement.
- question: whether `_tokens_after_first` shares `first_meaningful_token`'s wrapper/env-assignment peeling — resolved: both now share a `_peel()` helper; added a `cmd | sudo tail -n 20` test case to Test strategy outline.
dispatch 1 (claude): cardinal-sin 0, blocker 1, non-blocker 1, question 1
- non-blocker: separator test matrix didn't isolate the pipe requirement (every non-pipe case also happened to carry a file operand, and no backtick-separator case existed) — fixed by adding one deny case per separator form, including a backtick form, to Test strategy outline.
- question: is `tail -f` an explicit exception for piped invocations? — answered explicitly in Risks: no, follow mode is denied identically in and out of pipe position; pinned by a new `cmd | tail -f log` test.
dispatch 2 (codex): cardinal-sin 0, blocker 3, non-blocker 1, question 1
- blocker: a `|`-introduced head/tail segment immediately followed by a `$(`/backtick-introduced segment could be wrongly treated as "bare, reads whole stream" while its real operand is supplied by the unchecked substitution (e.g. `foo | tail $(echo /etc/passwd)`) — fixed by denying unconditionally whenever the next segment is subshell-introduced; see Risks & edge cases and Test strategy outline.
- non-blocker (rejected, pre-existing, not worsened by this PRD): naive `\s+` tokenizing of a quoted env-var assignment (e.g. `FOO="bar baz" tail`) can mis-split the assignment and the command word — this is `first_meaningful_token`'s existing behavior today, unchanged by this design; `_tokens_after_first` deliberately shares the exact same peeling logic so the two never drift, rather than independently "fixing" a limitation out of scope for this PRD.
- non-blocker (rejected, out of scope): flagged `rules/tools.md`'s pre-existing `head -n file` / `tail -n file` example wording (line 12, not touched by this PRD's edit at line 21) as a questionable flag-slot example — pre-existing doc text this PRD doesn't modify; left for a separate docs cleanup, not blocking this PRD's own new line.
dispatch 3 (codex): cardinal-sin 0, blocker 1, non-blocker 2, question 0
