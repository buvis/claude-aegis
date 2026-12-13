# Extend gateguard destructive detection (git-discard, eval, find -delete, operator knob)

## Architecture fit

All changes land in the existing gateguard PreToolUse-hook module, `hooks/gateguard_fact_force.py`
(the fact-forcing gate layer). Nothing moves across layers: the classifier
function `_is_destructive()` and the module-level regex `DESTRUCTIVE_BASH`
already own every destructive-command decision this PRD extends; `_eval_bash()`
(the hook-dispatch entry point) and `evaluate()` are untouched — they already
call `_is_destructive()` and need no new branching. The operator-knob pattern
mirrors the module's existing `GATEGUARD_EXEMPT_GLOBS` env-var convention
(`is_exempt_path()`, line 352), so the new knob fits architecture already in
place rather than introducing a new configuration mechanism.

## Module placement

All edits are to two existing files; no new files.

- `hooks/gateguard_fact_force.py` — edit `_is_destructive()` to add the
  checkout/switch token check and the `eval` recursion branch; add one fragment
  to `DESTRUCTIVE_BASH` for `find ... -delete`; add a new module-level function
  `_extra_destructive_pattern()` plus its call site in `_is_destructive()` for
  the `GATEGUARD_BASH_EXTRA_DESTRUCTIVE` knob.
- `hooks/tests/test_gateguard_fact_force.py` — edit: add test cases for all four
  capabilities (deny/allow pairs, nesting, fail-open).
- `CHANGELOG.md` — edit: `[Unreleased]` entries (Phase 2, no code).

## Interfaces & contracts

### `_is_destructive(command: str) -> bool` (existing signature, unchanged)

New internal order of checks inside the function body (all before the final
`DESTRUCTIVE_BASH.search` fallback, which stays last):

```python
def _is_destructive(command: str) -> bool:
    try:
        tokens = shlex.split(command)
    except ValueError:
        tokens = []
    for i, tok in enumerate(tokens):
        base = os.path.basename(tok)
        if base in _SHELL_C_NAMES:
            payload = _find_shell_c_payload(tokens, i)
            if payload is not None and _is_destructive(payload):
                return True
        if base == "eval":
            payload = " ".join(tokens[i + 1 :])
            if payload and _is_destructive(payload):
                return True
    if _has_discard_checkout_or_switch(command):
        return True
    extra = _extra_destructive_pattern()
    if extra is not None and extra.search(_strip_quoted(command)):
        return True
    return bool(DESTRUCTIVE_BASH.search(_strip_quoted(command)))
```

The `eval` branch sits in the same token loop as the existing `_SHELL_C_NAMES`
branch (not a new loop) — same bounded recursion shape, same stack-depth limit
as today's nested `bash -c` recursion (Python's default recursion limit; no new
explicit bound is added, matching the existing `_find_shell_c_payload`
recursion's implicit bound).

**Deliberate scoping decision (review finding: cycle 1, non-blocker).**
`" ".join(tokens[i + 1 :])` joins every token to the end of the command, not
just `eval`'s own argument — unlike `_find_shell_c_payload`, which precisely
bounds the `-c` argument. For `eval "echo hi" && git checkout -b wip` the
recursed-on payload is `echo hi && git checkout -b wip`, folding in the
trailing statement. This is accepted as-is: the over-inclusion is safe-side
only (it can make `_is_destructive` return `True` on a command that is
already evaluated fully at the top level regardless, never `False` on a
command that should deny), and gateguard is a speed bump, not a sandbox —
precise argument boundary-detection for `eval` is not worth the added parsing
complexity this PRD's scope philosophy argues against. Not fixed.

### `_has_discard_checkout_or_switch(command: str) -> bool` (new, private)

```python
_GIT_DISCARD_BUNDLE_CHARS = frozenset({"f"})
_SHELL_PUNCTUATION_CHARS = ";&|"


def _punctuation_aware_tokens(command: str) -> list[str]:
    """Tokenize command, respecting quotes, with ;, &, |, &&, || always their
    own tokens regardless of surrounding whitespace.

    Plain `shlex.split` only splits a shell metacharacter into its own token
    when it is whitespace-delimited from its neighbors — `git checkout
    feature;ls -f` comes back as one token `'feature;ls'`, not three. That
    broke the discard-form scan two ways at once (review finding: cycle 2,
    blocker): `git checkout feature;ls -f` false-denied (the scan never saw
    a `;` to stop at, so it walked into `ls`'s own `-f` and matched the
    bundle check), and `echo hi;git checkout -f` false-allowed (`hi;git`
    is one glued token, so `os.path.basename(tok) == "git"` never matched —
    a live bypass of exactly the class this PRD exists to close). Passing
    `punctuation_chars` to `shlex.shlex` fixes both: it keeps posix quote
    handling (a quoted `'git checkout -f'` still comes back as one token)
    while forcing `;`/`&`/`|` (and their doubled forms `&&`/`||`, since shlex
    groups adjacent punctuation characters into one token) to split off even
    with no surrounding whitespace.
    """
    lexer = shlex.shlex(command, posix=True, punctuation_chars=_SHELL_PUNCTUATION_CHARS)
    lexer.whitespace_split = True
    try:
        return list(lexer)
    except ValueError:
        return []


def _is_shell_separator(token: str) -> bool:
    return bool(token) and all(c in _SHELL_PUNCTUATION_CHARS for c in token)


def _has_discard_checkout_or_switch(command: str) -> bool:
    """True when command contains a `git checkout`/`git switch` discard form.

    Walks every `git` occurrence (not just tokens[0], so `foo && git checkout -f`
    and `bash -c 'git checkout -f'` payloads are covered alike — the latter
    reaches this function via recursion into `_is_destructive(payload)`, same
    as every other check). For each `git <checkout|switch>` pair, scans the
    remaining tokens up to the next shell-separator token (`;`, `&`, `|`,
    `&&`, `||` — now always split off as their own token by
    `_punctuation_aware_tokens`, regardless of spacing) for a discard marker:
    a bare `--`, a bare `.`, the long flag `--force`, the long flag
    `--discard-changes` (switch only, but accepted for both — harmless since
    checkout has no such flag to collide with), or a short-flag bundle (token
    starts with exactly one `-`, not `--`) containing `f`.
    """
    tokens = _punctuation_aware_tokens(command)
    n = len(tokens)
    for i, tok in enumerate(tokens):
        if os.path.basename(tok) != "git" or i + 1 >= n:
            continue
        sub = tokens[i + 1]
        if sub not in ("checkout", "switch"):
            continue
        for later in tokens[i + 2 :]:
            if _is_shell_separator(later):
                break
            if later in ("--", "."):
                return True
            if later in ("--force", "--discard-changes"):
                return True
            if later.startswith("-") and not later.startswith("--"):
                if any(c in _GIT_DISCARD_BUNDLE_CHARS for c in later[1:]):
                    return True
    return False
```

Deny set this produces: `git checkout -f`, `git checkout .`, `git checkout
--force`, `git checkout -qf`, `git checkout HEAD -- src/x.py` (the bare `--`
token), `git switch -f main`, `git switch --force main`, `git switch
--discard-changes main`, and now also the glued-separator forms that the
plain-`shlex.split` version missed: `echo hi;git checkout -f`, `foo&&git
switch -f main`.

Allow set preserved: `git checkout -b feature` (bundle `b` has no `f`), `git
checkout feature-branch` (no flag token at all), `git switch main`, `git
switch -c new` (bundle `c` has no `f`), the quoted forms `grep 'git checkout
-f'` / `rg "git switch --discard-changes"` (posix-mode quote handling in
`_punctuation_aware_tokens` keeps the quoted string one token, same as plain
`shlex.split` did, so `grep`/`rg` is `tokens[i]` and the quoted string is
never split into `git`, `checkout`, `-f`), and now also the glued-separator
allow form `git checkout feature;ls -f` (the `;` now splits off as its own
token and the scan breaks there, never reaching `ls`'s own `-f`). No
`_strip_quoted` interaction is needed for this function specifically because
`_punctuation_aware_tokens`'s own posix quote handling already keeps the
quoted string atomic; `_strip_quoted` still governs the final
`DESTRUCTIVE_BASH.search` call as before.

### `DESTRUCTIVE_BASH` (existing compiled pattern, one fragment added)

```python
DESTRUCTIVE_BASH = re.compile(
    r"\b(rm\s+-rf|git\s+reset\s+--hard|git\s+checkout\s+--|git\s+clean\s+-f|"
    r"drop\s+table|delete\s+from|truncate|git\s+push\s+--force|"
    r"find\s[^|;&]*\s-delete)\b"
    r"|dd\s+if=\S",
    re.IGNORECASE,
)
```

Added fragment: `find\s[^|;&]*\s-delete` — requires `find`, then any run of
characters excluding the three segment separators `|`, `;`, `&`, then
whitespace, then `-delete`, all as one `\b`-delimited alternative. This keeps
`find . ; rm -delete-log` from matching (the `;` breaks the `[^|;&]*` run
before `-delete` is reached — `-delete` on the far side of the semicolon is in
a different capture attempt entirely, since the alternative is anchored at
`find`, not `-delete`). `git checkout --` stays untouched; the new
`_has_discard_checkout_or_switch` function is additive, not a replacement
— the old literal-prefix branch in `DESTRUCTIVE_BASH` keeps firing for
anything the new function's `git`-token walk might theoretically miss (defense
in depth, zero behavior change to existing matches since the new deny set is a
superset).

### `GATEGUARD_BASH_EXTRA_DESTRUCTIVE` env var + `_extra_destructive_pattern()` (new)

```python
_EXTRA_PATTERN_CACHE: dict[str, re.Pattern[str] | None] = {}


def _extra_destructive_pattern() -> re.Pattern[str] | None:
    """Compile GATEGUARD_BASH_EXTRA_DESTRUCTIVE, or None if unset/empty/invalid.

    Memoized in `_EXTRA_PATTERN_CACHE`, keyed on the raw env string, for the
    lifetime of the process. `_is_destructive` recurses once per `<shell> -c`
    or `eval` payload layer (an 8-layer nested command recurses 8 times), and
    without memoization an invalid regex would print its stderr warning once
    per recursion level — violating the PRD's "exactly one `[gateguard]`
    stderr warning" requirement (review finding: cycle 1, blocker). The cache
    is per-process, not per-invocation-of-this-function: the hook process
    itself is one-shot per tool call, so "once per process" and "once per
    hook invocation" coincide here; this still diverges from upstream ECC's
    memoized compile, which exists for a long-running process instead. An
    invalid regex is caught and logged exactly once to stderr as
    `[gateguard] invalid GATEGUARD_BASH_EXTRA_DESTRUCTIVE: <error>`, cached as
    `None`, then treated as unset (fail-open) on every subsequent call in this
    process — a malformed operator regex must never crash the gate or block
    Bash, and must never spam stderr once discovered invalid.
    """
    raw = os.environ.get("GATEGUARD_BASH_EXTRA_DESTRUCTIVE", "")
    if not raw:
        return None
    if raw in _EXTRA_PATTERN_CACHE:
        return _EXTRA_PATTERN_CACHE[raw]
    try:
        pattern = re.compile(raw, re.IGNORECASE)
    except re.error as exc:
        print(f"[gateguard] invalid GATEGUARD_BASH_EXTRA_DESTRUCTIVE: {exc}", file=sys.stderr)
        pattern = None
    _EXTRA_PATTERN_CACHE[raw] = pattern
    return pattern
```

Call site: inside `_is_destructive()`, after the discard-checkout/switch check
and before the final `DESTRUCTIVE_BASH` fallback (shown in the `_is_destructive`
listing above). Matched against `_strip_quoted(command)` — the same
quote-stripped text the built-in patterns see, so the quoted-search exemption
(`grep 'terraform destroy'`) holds for operator patterns too. Because
`_find_shell_c_payload` recursion re-enters `_is_destructive` on every
`<shell> -c` payload, and the `eval` branch does likewise, `bash -c
"terraform destroy"` is covered with no extra plumbing — `_extra_destructive_pattern()`
is called again on the recursive `_is_destructive(payload)` invocation, same
as every other check in the function, but the cache makes every call after
the first on a given raw value a dict lookup, not a recompile, and the
stderr warning for an invalid pattern fires only on the first such call in
the process.

No new state, no new file I/O, no new CLI surface. Nothing above touches
`_eval_bash`, `evaluate`, or any other dispatch path.

## Data flow

Unchanged shape: `evaluate(data)` → `_eval_bash(tool_input, state_file)` →
`_is_destructive(command)` → `bool`. The new checks are additional predicates
evaluated inside `_is_destructive` before it falls through to the existing
`DESTRUCTIVE_BASH.search` call; none of them change the function's return type,
its caller's contract, or the deny/allow envelope shape in `_eval_bash`. The
`GATEGUARD_BASH_EXTRA_DESTRUCTIVE` env read happens on every `_is_destructive`
call (including recursive ones) — this is intentional per-invocation
compile-once-per-call-stack, not a background watcher; os.environ reads are
cheap and the hook process is short-lived.

## Reuse inventory

- `hooks/gateguard_fact_force.py:58` `_strip_quoted()` — reused verbatim for
  the new `DESTRUCTIVE_BASH` fragment and the extra-pattern check; no change
  needed, it already strips quoted substrings before any regex runs.
- `hooks/gateguard_fact_force.py:68,77-101` `_SHELL_C_NAMES` /
  `_find_shell_c_payload()` / the existing recursive-`_is_destructive` call —
  reused as the exact shape for the new `eval` branch (same token loop, same
  recursive call, same implicit bound).
- `hooks/gateguard_fact_force.py:348-349` `GATEGUARD_EXEMPT_GLOBS` env-knob
  pattern (`os.environ.get(..., "")`, empty-string-means-unset, comma/pattern
  parsing) — reused as the precedent for `GATEGUARD_BASH_EXTRA_DESTRUCTIVE`'s
  shape (single regex string here rather than a comma list, since the PRD asks
  for one regex, not a glob set).
- Searches run (verb/noun synonyms): `rg "destructive|DESTRUCTIVE"`,
  `rg "checkout|switch"` scoped to `hooks/`, `rg "eval"` scoped to
  `hooks/gateguard_fact_force.py`, `rg "find.*-delete|-delete"`, `rg
  "EXTRA_DESTRUCTIVE|getenv|environ.get"` — all run directly above in the
  reuse sweep; no existing checkout/switch/eval/find-delete handling or env
  knob beyond `GATEGUARD_EXEMPT_GLOBS` was found elsewhere in the repo.
  `nothing found` for: any existing git-discard token walker, any existing
  `eval`-payload handling, any existing `find -delete` detection, any existing
  "extra destructive pattern" env var.

## Alternatives considered

1. **Pure-regex extension (smallest diff).** Extend `DESTRUCTIVE_BASH` with
   regex alternatives for `git checkout -f`, `git checkout \.`, `git checkout
   --force`, `git checkout -qf`, `git switch -f`, etc., rather than a token
   walker. Smaller diff (one regex edit, no new function). Rejected as the sole
   mechanism because the PRD's own acceptance criteria require a *bundle*
   check (`-qf` denies, `-b` allows) that a finite enumeration of short-flag
   combinations cannot express without combinatorial regex alternatives
   (`-f`, `-fq`, `-qf`, `-xf`, `-fx`, ... for every letter `x` that can precede
   or follow `f` in a bundle) — and it still could not express "any bundle
   containing `f`" correctly without either false-negatives (an unlisted
   bundle order) or false-positives (matching `-b` by accident via a loose
   `.*f.*` pattern that would also match a literal branch name containing `f`
   if not token-bounded). The PRD's own acceptance criteria explicitly specify
   token-based bundle semantics ("mirror upstream `0cb8907` token semantics"),
   which is a token walk, not a regex.
2. **Full shell-grammar parser (largest diff).** Replace `shlex.split` +
   token-walk with a proper POSIX shell AST (e.g. via a parser library) to
   handle every pipeline/subshell/redirection shape exactly. Rejected: gateguard
   is explicitly scoped as "a fact-forcing speed bump, not a sandbox — Warden
   owns command safety" (PRD's own scope philosophy); a full shell grammar is
   a new dependency and a maintenance burden disproportionate to a speed bump,
   and the PRD's test matrix (8-layer nesting, cross-segment `find`/`-delete`)
   is already satisfiable by the token-walk + bounded-regex approach below.
3. **Chosen: token walk for checkout/switch + eval, regex fragment for
   find-delete, regex-knob for the operator extension (this design).** Mixed
   approach matching each sub-problem's natural shape: checkout/switch
   bundling needs token semantics (alternative 1 cannot express it safely);
   `eval` needs the existing recursive-payload shape (already proven for
   shell `-c`); `find -delete` is adequately bounded by a same-segment regex
   fragment (no bundling ambiguity exists for it); the operator knob is
   explicitly specified as "an env var holding a regex" by the PRD itself.
   This is larger than alternative 1 (one new function, ~25 lines) but closes
   the acceptance criteria alternative 1 cannot, and far smaller than
   alternative 2's new-parser-dependency cost.

## Risks & edge cases

- **Short-flag bundle over-triggers long options or branch names** (PRD's own
  risk). Mitigation already in the interface above: the bundle check only
  applies to tokens starting with exactly one `-` (`later.startswith("-") and
  not later.startswith("--")`), so `--force`-style long options are matched by
  their own explicit branch and never by the bundle-char scan, and a bare
  branch name token (no leading `-` at all) never reaches the bundle check.
- **`HEAD -- path` stricter-than-before surprises muscle memory** (PRD's own
  risk, accepted as intended per the PRD's "gate working as designed"
  rationale) — no code mitigation needed beyond the CHANGELOG note the PRD's
  Phase 2 task already covers.
- **`eval`/knob recursion depth** — bounded only by Python's default recursion
  limit, same as today's `bash -c` nesting; the PRD's test matrix requires
  8-layer nesting to exit 0 without a traceback, which is well within the
  default limit (~1000 frames), so no explicit depth counter is added. A
  pathological operator-supplied payload nesting in the tens of thousands of
  layers could in principle hit `RecursionError` — out of scope per the PRD's
  "cap the chase" philosophy; this is the same accepted limitation the
  existing shell-`-c` recursion already carries.
- **`find` fragment false positive across segments** — mitigated by excluding
  `|`, `;`, `&` from the fragment's middle run, per the PRD's own cross-segment
  allow test (`find . ; rm -delete-log`).
- **Likely next changes after this PRD:**
  1. A future PRD could ask for `git branch -D` / `git branch -f` (force
     branch deletion/move) gating — this design's `_has_discard_checkout_or_switch`
     function is scoped to `checkout`/`switch` subcommands only and would need
     a sibling function or a generalized "git subcommand + discard-flag" table;
     nothing here blocks that, but nothing here generalizes it either (the PRD's
     own cap-the-chase philosophy argues against speculative generalization now).
  2. A future PRD could ask the `GATEGUARD_BASH_EXTRA_DESTRUCTIVE` knob to accept
     multiple patterns (comma-separated, matching `GATEGUARD_EXEMPT_GLOBS`'s
     shape) instead of one regex — the PRD explicitly scopes this knob to "a
     regex" (singular), so this design keeps it a single `re.compile` call;
     widening to a list later is a backward-compatible superset (an operator's
     existing single-pattern value still works unchanged if the future PRD
     treats an unsplit string as a one-element list).
  3. A future PRD could extend coverage to interpreter payloads (`python -c`,
     `perl -e`) — explicitly out of scope per this PRD's own scope philosophy;
     this design adds no `eval`-style recursion hook for other interpreters, so
     that work starts from a clean slate rather than retrofitting an
     accidental partial implementation.
- Nothing in this design introduces new state, new files, or new external
  dependencies that would need migration if any of the above land later.

## Test strategy outline

Extend `hooks/tests/test_gateguard_fact_force.py` with subprocess fixtures
(the pattern the existing suite and `test_deny_first_line.py` already use),
one deny/allow pair per PRD acceptance-criteria row:

- Checkout/switch discard forms: parametrized deny list (`-f`, `.`, `--force`,
  `-qf`, `HEAD -- path`, bare `--`, `switch -f`, `switch --force`, `switch
  --discard-changes`) and allow list (`-b feature`, plain branch checkout,
  `switch main`, `switch -c new`, the two quoted-grep forms).
- `eval` branch: deny (`eval "rm -rf /"`, `eval 'git reset --hard'`), allow
  (`eval "echo hi"`), and a nested-eval crash guard (deep `eval eval ...`
  exits 0, no traceback).
- `find -delete` fragment: deny (`find . -delete`, `find /tmp/x -name
  '*.log' -delete`), allow (`find . -name '*.tmp'`, quoted `grep 'find . -delete'`),
  and the cross-segment allow (`find . ; rm -delete-log`).
- `GATEGUARD_BASH_EXTRA_DESTRUCTIVE` knob: unset/empty (no effect), set and
  matching (`terraform destroy`, and the same pattern inside `bash -c
  "terraform destroy"`), invalid regex (`'('`) fails open with exactly one
  `[gateguard]` stderr line and exit 0 — including when the invalid pattern
  is exercised through nested `bash -c "eval 'terraform destroy'"`, which must
  still produce exactly one warning (locks the `_EXTRA_PATTERN_CACHE`
  memoization above).
- `eval` wraps a `git checkout` discard form, e.g. `eval 'git checkout -f'`:
  deny (proves the eval recursion and the checkout/switch token check compose
  correctly, not just each capability in isolation).
- No-space shell-separator tokens around a discard form (pins the
  `_punctuation_aware_tokens` fix, cycle 2 blocker): `git checkout
  feature;ls -f` (no whitespace around `;`) allows — the scan must break at
  `;` before reaching `ls`'s own `-f`; `echo hi;git checkout -f` (no
  whitespace around `;`) denies — `git` must still be recognized as its own
  token despite being glued to the preceding word. Both are asserted as unit
  tests directly against `_has_discard_checkout_or_switch`'s return value
  (not just the end-to-end hook envelope), since the first would also be
  masked end-to-end by the function returning a false deny for the wrong
  reason, and the second's whole point is that nothing else in
  `_is_destructive` would have caught it either.
- Regression guard: the full existing suite (`grep -iE 'rm -rf|git reset
  --hard'`, `grep 'git checkout -f'`, `rg "git switch --discard-changes"`,
  8-layer nested `bash -c`) stays green — run `python -m pytest hooks/tests/ -q`
  after each phase, per the PRD's own exit criteria.

## Review log

Dispatch 1 (claude): one blocker fixed — `GATEGUARD_BASH_EXTRA_DESTRUCTIVE`'s
invalid-regex warning was not deduplicated across `_is_destructive` recursion
levels, violating the PRD's "exactly one stderr warning" requirement; fixed
via `_EXTRA_PATTERN_CACHE` memoization (see `## Interfaces & contracts`).
Non-blockers recorded, not fixed: (1) the `eval` branch joins all remaining
tokens rather than bounding to eval's own argument — accepted as a safe-side
over-inclusion, documented inline; (2) recompiling the operator regex per
recursive call was wasteful — resolved as a side effect of the blocker fix
above (the cache also eliminates the recompile cost); (3) the original test
strategy omitted nested-recursion combinations most likely to expose the
blocker — two tests added (nested invalid-regex, eval-wraps-checkout-discard).
Question flagged (not yet fixed at dispatch 1, see dispatch 2 below):
`_has_discard_checkout_or_switch`'s separator-boundary logic depended on
`shlex.split`'s whitespace-only token boundaries, which dispatch 1 flagged as
merely a heuristic limitation — dispatch 2 found it was a real, exploitable
bug, not just an edge case, and it was fixed (see dispatch 2's entry below).
dispatch 1 (claude): cardinal-sin 0, blocker 1, non-blocker 3, question 1

Dispatch 2 (claude-fallback — codex was unavailable: `codex-run.sh` ran but
its sandbox denied reading the repo's files, `sandbox-exec: sandbox_apply:
Operation not permitted`, so it returned only one unanswerable question and
no cardinal-sin/blocker/non-blocker assessment; degraded to a fresh Claude
reviewer per the Claude-fallback rule). Two blockers found:
1. **Real bypass, not a heuristic edge case.** The separator-boundary check
   dispatch 1 had flagged as a "best-effort heuristic" was actually broken in
   both directions: `git checkout feature;ls -f` (no space around `;`) false-
   denied, because `shlex.split` returns `feature;ls` as one glued token and
   the scan never saw a stop token before reaching `ls`'s own `-f`; worse,
   `echo hi;git checkout -f` (no space around `;`) false-allowed — a live
   bypass — because `hi;git` is one glued token and `os.path.basename(tok) ==
   "git"` never matches it, so the discard scan never even starts. Fixed by
   replacing the plain-`shlex.split` token source with
   `_punctuation_aware_tokens()`, which uses `shlex.shlex(...,
   punctuation_chars=";&|")` so `;`/`&`/`|`/`&&`/`||` always split off as
   their own token — quotes still respected — regardless of surrounding
   whitespace (see `## Interfaces & contracts`, `_has_discard_checkout_or_switch`).
   Two tests pin the fix in `## Test strategy outline`.
2. **`GATEGUARD_BASH_EXTRA_DESTRUCTIVE` warning dedup** — the same blocker
   dispatch 1 already found and fixed in this doc (dispatch 2 reviewed the
   pre-fix draft concurrently with dispatch 1). No further action: the
   `_EXTRA_PATTERN_CACHE` memoization from dispatch 1's fix already resolves
   this independently-arrived-at finding.
Non-blocker recorded, not fixed: the `find ... -delete` fragment's trailing
`\b` is a word-boundary assertion, not an end-of-token assertion, so a
same-segment literal flag named `-delete-log` with no separator present
(`find . -name x -delete-log`) would still match and over-deny. Not required
by the PRD's acceptance criteria (which only requires the cross-segment case,
already handled) and not fixed — accepted as a known, narrow over-deny edge
in the "speed bump, not sandbox" direction (fails safe, not open).
Question recorded, not fixed: the `eval` payload's over-inclusive joining
(already flagged non-blocker by dispatch 1) was independently raised again as
a question about whether a chained command after the `eval` argument
(`eval "echo hi" && rm -rf /tmp/x`) is analyzed as intended — confirmed as
accepted over-inclusion per dispatch 1's rationale; the
`eval` + chained-command case is covered by the `eval`-wraps-checkout-discard
test already in `## Test strategy outline`.
dispatch 2 (claude-fallback): cardinal-sin 0, blocker 2, non-blocker 1, question 1

Dispatch 3 (claude-fallback — codex was retried once for verification and
failed with the identical sandbox file-access error, `sandbox-exec:
sandbox_apply: Operation not permitted`, so this dispatch also degraded to a
fresh Claude reviewer). Verified both dispatch-2 blockers CLOSED: blocker 1
(punctuation-aware tokenizer) traced by hand against both repro cases —
`git checkout feature;ls -f` now allows (scan breaks at the now-standalone
`;` token before reaching `ls -f`) and `echo hi;git checkout -f` now denies
(`git` is now its own token, no longer glued to `hi`); blocker 2 (stderr
dedup) confirmed via the `_EXTRA_PATTERN_CACHE` keyed-dict trace — first call
with an invalid value warns once and caches `None`, every recursive
re-entry hits the cache. No cardinal sins or blockers remain open.
Non-blocker recorded, not fixed: the already-accepted `find ... -delete`
word-boundary gap (dispatch 2) also doesn't exclude a literal newline from
the segment-separator set, a narrower variant of the same already-accepted,
fail-safe (over-deny direction), out-of-acceptance-criteria gap.
dispatch 3 (claude-fallback): cardinal-sin 0, blocker 0, non-blocker 1, question 0
