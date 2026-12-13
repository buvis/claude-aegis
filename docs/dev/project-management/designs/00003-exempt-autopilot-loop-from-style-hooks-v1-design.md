## Architecture fit

`hooks/prefer_tools.py` is a single-file PreToolUse Bash hook, registered declaratively in `hooks/hooks.json`, importing shared `allow`/`block`/`read_input` from `hooks/_common.py` (see capsule "Key Invariants": seven hooks signal via exit code, gateguard alone uses the JSON envelope). This PRD adds the loop exemption inside `prefer_tools.py` only — no change to `hooks/_common.py`, `hooks/hooks.json`, or any other hook. The capsule already anticipates this as the third signaling shape ("allow + `additionalContext` advisory (loop mode)"). gateguard (`hooks/gateguard_fact_force.py`) is untouched: it keeps denying in loop mode per the PRD's explicit scope ("gateguard remains fully active").

## Module placement

- **Edit**: `hooks/prefer_tools.py` — add the env check and the JSON-envelope allow path in `main()`.
- **New**: `hooks/tests/test_loop_fixtures.py` — the 14-row fixture matrix (`LOOP_FIXTURES`, `test_loop_fixtures_verdicts`).
- **Edit**: `hooks/tests/test_prefer_tools.py` — existing subprocess env must drop `_AUTOPILOT_LOOP` so pre-existing deny assertions keep testing interactive mode even when a loop session runs the suite.
- **Edit**: `CHANGELOG.md` — one `[Unreleased]` → `### Changed` entry, prefixed `**aegis**:`. The project's own Changelog policy exempts changes invisible to an end user (refactor/chore/CI-only), and this change's only observable surface is an unattended `_AUTOPILOT_LOOP` session's own transcript — but the PRD's Phase 0 task explicitly requires the entry ("loop advisory mode is a user-visible behavior change"), so this design follows the PRD's acceptance criteria as written rather than re-litigating that classification; a verdict change belongs to the PRD, not this design doc.

## Interfaces & contracts

`hooks/prefer_tools.py`:

```python
import os

_AUTOPILOT_LOOP_ENV = "_AUTOPILOT_LOOP"


def _loop_advisory(first: str) -> str:
    """One-line advisory text for the additionalContext envelope."""
    target = DENY[first]
    return (
        f"Loop mode: allowed bash `{first}` (would be blocked interactively). "
        f"{target}"
    )


def allow_with_advisory(advisory: str) -> NoReturn:
    print(
        json.dumps(
            {
                "hookSpecificOutput": {
                    "hookEventName": "PreToolUse",
                    "permissionDecision": "allow",
                    "additionalContext": advisory,
                }
            }
        )
    )
    sys.exit(0)
```

`allow_with_advisory` is a new local helper in `prefer_tools.py` (not added to `hooks/_common.py` — it is JSON-envelope output in the gateguard style, and `_common.py`'s documented contract stays "exit code only"; adding this shape there would change a shared module every other hook imports for a single caller's need). It needs `import json` and `import sys` already present via the `allow`/`block` import boundary — `prefer_tools.py` currently imports only `allow, block, read_input` from `_common`; add direct `import json` and `import sys` at module level (both stdlib, consistent with "Stdlib only, Python 3.10+").

`main()` changes from:

```python
    for segment in SEGMENT_RE.split(scan):
        first = first_meaningful_token(segment)
        target = DENY.get(first)
        if target:
            block(...)
    allow()
```

to:

```python
    loop_mode = _AUTOPILOT_LOOP_ENV in os.environ
    for segment in SEGMENT_RE.split(scan):
        first = first_meaningful_token(segment)
        target = DENY.get(first)
        if target:
            if loop_mode:
                allow_with_advisory(_loop_advisory(first))
            block(
                f"{target}\n"
                f"Blocked bash `{first}`. "
                f"This applies inside pipes, chains, and subshells too "
                f"(e.g. `{first} ... | other`). Policy: aegis/rules/tools.md."
            )
    allow()
```

The match/deny logic (`QUOTED_RE`, `SEGMENT_RE`, `SUBSHELL_OPEN_RE`, `WRAPPERS`, `first_meaningful_token`, `DENY`) is untouched — only the verdict branch at the point of a match changes. `_AUTOPILOT_LOOP_ENV in os.environ` is true for an empty string too (membership test, not a truthiness check), matching the PRD's explicit requirement.

`LOOP_FIXTURES` (`hooks/tests/test_loop_fixtures.py`): a list of 14 `(hook_script: str, tool: str, command_or_path: str, denies_in_loop: bool)` tuples, one per PRD Test Strategy table row — rows 1-11 (`prefer_tools.py`) carry `denies_in_loop=False`, rows 12-14 (`gateguard_fact_force.py`) carry `denies_in_loop=True`. `test_loop_fixtures_verdicts` runs each row's hook twice as a subprocess (once with `_AUTOPILOT_LOOP=1` injected into a copy of `os.environ`, once with it removed from that copy) and asserts:

- loop env present, `denies_in_loop=False` rows → exit 0, stdout parses as JSON with `json["hookSpecificOutput"]["hookEventName"] == "PreToolUse"`, `json["hookSpecificOutput"]["permissionDecision"] == "allow"`, and a non-empty `json["hookSpecificOutput"]["additionalContext"]` (assert all three keys explicitly, not just `permissionDecision` and non-emptiness — a wrong `hookEventName` or an envelope missing a required key must fail the test, not slip through on a partial check).
- loop env present, `denies_in_loop=True` rows → gateguard's existing deny shape (`permissionDecision == "deny"`, exit 0 per gateguard's own exit-0-always convention — confirmed in `hooks/gateguard_fact_force.py`'s `deny()` helper, which only builds the JSON body; the exit code is set by gateguard's caller, already covered by `test_gateguard_fact_force.py`).
- loop env absent, all rows → byte-identical to today: capture each row's exit code, stdout, and stderr from the CURRENT (pre-change) `prefer_tools.py`/`gateguard_fact_force.py` once, as fixed expected values in the test, and assert the post-change run with `_AUTOPILOT_LOOP` absent matches exactly — not "looks unchanged," an exact comparison, so a change to the interactive denial bytes fails the test instead of passing on a loose match.

For the gateguard rows (12-14), give each subprocess run its own temp `GATEGUARD_STATE_DIR` (`tempfile.mkdtemp()`) and a unique `session_id` in the hook's stdin payload, so repeated runs in the same test process don't collide on gateguard's fact-tracking state (per the PRD's Phase 1 task wording). `GATEGUARD_STATE_DIR` is a real, already-read override — confirmed in the project capsule's Key Invariants ("gateguard's state dir resolves via `Path.home()/.claude/cache/gateguard` (or `GATEGUARD_STATE_DIR`)") and exercised today by the existing `hooks/tests/test_gateguard_fact_force.py` suite, so this is reuse of an established test-isolation mechanism, not a new one.

## Data flow

Unchanged shape: Claude Code's PreToolUse hook dispatch invokes `hooks/prefer_tools.py` as a subprocess with the tool-call payload on stdin and the hook's own process environment (inherited from the `claude` process, which inherits `_AUTOPILOT_LOOP` from `autoclaude`'s export — this chain is already relied on by the SKILL's own loop-detection check, confirmed in `references/phase-build.md`/SKILL.md Loop Detection section). `prefer_tools.py` reads stdin, decides interactively vs. loop via `os.environ`, and now either writes stderr+exit 2 (interactive, unchanged) or writes the JSON envelope to stdout+exit 0 (loop mode, new). No new data enters or leaves the hook; the only new output channel is stdout in the loop branch (previously stdout was unused on the deny path).

## Reuse inventory

- `hooks/gateguard_fact_force.py`'s `deny()` function (line ~503) is the existing precedent for the `hookSpecificOutput` JSON-envelope shape — reused as the structural model for the new `allow_with_advisory` helper, but not imported directly: gateguard's `deny()` returns a `permissionDecision: "deny"` string for `print()`-by-caller, built for a different call shape (it's composed into gateguard's own larger JSON, not printed standalone), so `prefer_tools.py` gets its own small helper rather than cross-importing from gateguard.
- `hooks/_common.py`'s `read_input`/`allow`/`block` stay as the import surface; no new shared helper added there (see Interfaces & contracts rationale above).
- `hooks/tests/test_deny_first_line.py` already strips `_AUTOPILOT_LOOP` from its subprocess env (line 113, confirmed in the reuse sweep) — same pattern `test_loop_fixtures.py` and the edited `test_prefer_tools.py` follow for their own interactive-mode assertions.
- Greps tried (verb/noun synonyms per the PRD's own vocabulary): `_AUTOPILOT_LOOP` (hit: only the existing test-env-stripping line above — no existing loop-gating logic in any hook yet, confirming this is genuinely new); `additionalContext|hookSpecificOutput` (hits: gateguard's existing envelope and its own tests only — confirms no other hook already emits an advisory-shaped envelope to copy); `allow|block|read_input` definitions in `_common.py` (confirms the exact signatures `prefer_tools.py` already imports, unchanged by this PRD).

## Alternatives considered

1. **Add a generic `advise()` helper to `hooks/_common.py`, shared by any future hook wanting the advisory shape.** Rejected for now: only one hook needs this shape today, and `_common.py`'s module docstring documents its contract as "allow/block via exit code" for all seven exit-code hooks — widening that contract for a single caller is speculative generality the PRD doesn't ask for. Revisit if a second hook needs the same shape.
2. **Smallest-diff version: inline the JSON envelope construction directly at the `if loop_mode:` call site, no `allow_with_advisory`/`_loop_advisory` helpers.** Valid and slightly smaller (saves ~10 lines), but splits the loop branch across two near-duplicate JSON-building blocks if a second deny site is ever added (there is only one today, inside the `for` loop, so duplication risk is low) and makes the 14-fixture test harder to reason about without a single named function to point at. The chosen design is a few lines larger for readability and testability; the extra size buys an obvious place to look (`allow_with_advisory`) when the test fixtures ask "did loop mode produce the envelope."
3. **Chosen: small local helpers (`_loop_advisory`, `allow_with_advisory`) inside `prefer_tools.py`, env check via plain `os.environ` membership at the top of `main()`.** Matches the PRD's own sketched symbol list (`LOOP_FIXTURES`, `test_loop_fixtures_verdicts`, `_AUTOPILOT_LOOP`, `additionalContext`) almost verbatim, keeps the diff inside one file, and needs no change to `_common.py`, `hooks.json`, or gateguard.

## Risks & edge cases

- **Env var not visible to hook process**: already listed as a PRD risk; mitigated by the same inheritance chain the SKILL's own loop-detection relies on (verified mechanism, not a new assumption).
- **Quoted literal `_AUTOPILOT_LOOP=` inside a command string** (e.g. `echo '$_AUTOPILOT_LOOP'`) cannot trigger a false exemption: the check reads the hook's own `os.environ`, never the command text, so this is a non-issue by construction — noted here only because quoted-span stripping is a pattern already present in this file (`QUOTED_RE`) that a reader might otherwise wonder about.
- **Next likely change 1**: issue #1 (prefer_tools false-positives on piped `tail`/`head` reading a stream, not a file) is explicitly out of scope for this PRD but touches the same `DENY`/`SEGMENT_RE` logic this PRD's diff sits beside — a future fix there should re-check that the loop-mode branch (now living inside the same `for` loop) still fires correctly for stream-fed segments once that false-positive is narrowed.
- **Next likely change 2**: if a second hook ever needs the advisory shape (Alternative 1 above), the `allow_with_advisory`/`_loop_advisory` pair here is the thing to generalize into `_common.py` at that point — this design deliberately does not pre-build that generalization.
- **Next likely change 3**: `doubt_reviewer`/audit tooling aside, a loop session that silently relies on the advisory text in `additionalContext` (rather than reading transcripts) would miss the signal entirely, since `additionalContext` is not surfaced to the user by default in every harness surface — this PRD's Success Metrics only assert the hook's own behavior, not that a human notices the advisory; out of scope here but worth flagging if "drift into sloppy shell habits" (the PRD's own stated risk) is revisited.
- This design boxes in nothing from the above three directions: `loop_mode` is computed once per invocation from `os.environ`, so narrowing `DENY`/`SEGMENT_RE` later (next likely change 1) or generalizing the envelope helper (next likely change 2) are both additive to this diff, not blocked by it.

## Test strategy outline

- **TDD for the env-gated verdict** (PRD Phase 0 task): extend `hooks/tests/test_prefer_tools.py` with loop-mode cases (env set with a non-empty value, env set to `""`, env absent) proving the three-way dispatch (`allow_with_advisory` JSON on stdout + exit 0; same for both a non-empty and an empty string value; unchanged exit 2 + stderr text when absent). Update every existing deny-assertion test in that file to explicitly strip `_AUTOPILOT_LOOP` from the subprocess env (so the suite is correct whether or not it itself runs inside a loop session).
- **Fixture matrix** (PRD Phase 1 task): `hooks/tests/test_loop_fixtures.py`, the 14-row table above, subprocess-based (matching the repo convention: "Tests live in `hooks/tests/`, subprocess-based" per the capsule), asserting the loop-present / loop-absent verdict pairs for both `prefer_tools.py` and `gateguard_fact_force.py` rows.
- **Regression guard**: run the full `hooks/tests/` suite after both tasks — the PRD's Phase 1 Exit Criteria ("Fixture test green; full `hooks/tests/` suite green") already names this as the gate; no additional test infra needed beyond what's listed.
- No test changes needed in `hooks/tests/test_gateguard_fact_force.py` itself — gateguard's behavior is unchanged by this PRD; `test_loop_fixtures.py` exercises it only to prove the *absence* of an exemption, which is new coverage, not a change to gateguard's own test file.
- **Real-chain verification (not just the subprocess fixture matrix)**: the fixture suite injects `_AUTOPILOT_LOOP` directly into a copied `os.environ` before spawning the hook subprocess — it proves the hook's own branch logic, but never exercises the real propagation path (`autoclaude` export → `claude` process env → PreToolUse hook subprocess env → Claude Code's own handling of the `additionalContext` envelope). This check needs no separately-launched session: the implementing task's own work session, dispatched by `/autopilot:work` inside this same build gate, is itself an `_AUTOPILOT_LOOP` session (confirmed by this very design-solution run's own launch context), and it already runs `prefer_tools.py` as its live PreToolUse hook on every Bash call — no manual relaunch, no separate session ID to record. The acceptance note for the implementing task is: after committing the `prefer_tools.py` change, run one DENY-matched Bash command (e.g. `grep foo .`) in that same session and confirm, from this turn's own output, (1) the command is allowed (no `[2]`-exit block, no apology/retry) and (2) a `<system-reminder>`-delivered advisory appears alongside the tool result for that call — per Claude Code's hooks reference, PreToolUse `additionalContext` is injected as a system reminder next to the tool result, not merged into the result text itself, so the check must look at the reminder stream, not the Bash tool's own stdout/stderr. The interactive (env-unset) side needs no live session check at all: `hooks/tests/test_prefer_tools.py`'s byte-exact assertions (see Interfaces & contracts) already pin that behavior deterministically, so a second manual interactive run would only duplicate coverage the automated suite already owns.
- **Advisory scope note**: the advisory text names only the first `DENY`-matched token per invocation (the loop reports on the first match and exits immediately, same as the interactive deny path reports only the first match today) — a chained command like `grep ... | cat ...` surfaces only the `grep` advisory, never `cat`. This matches today's interactive behavior exactly (first match wins there too) so it is not a regression, but implementors should not read the advisory as a full enumeration of every exempted token in the line.

## Review log

- non-blocker: advisory text names only the first `DENY`-matched token in a multi-match command — not a regression (matches today's first-match-wins deny behavior), noted in Test strategy outline.
- question: does `gateguard_fact_force.py` honor a `GATEGUARD_STATE_DIR` override? Resolved — confirmed via project capsule Key Invariants; cited in Interfaces & contracts.
- question: does an internal, loop-only behavior change need a CHANGELOG entry under this project's policy? Resolved — PRD Phase 0 task explicitly requires it; design follows the PRD's acceptance criteria as written.
dispatch 1 (claude): cardinal-sin 0, blocker 1, non-blocker 1, question 2
- blocker: the cycle-1 "real-chain" manual check only re-runs the subprocess the fixture matrix already covers, never the real `autoclaude → claude → hook subprocess → envelope` dispatch chain. Resolved — Test strategy outline's real-chain bullet now requires dogfooding through this session's own loop dispatch plus a separate interactive-session confirmation.
- non-blocker: fixture assertions omitted `hookEventName` and used a loose "unchanged" comparison for the env-absent case instead of an exact one. Resolved — both assertions tightened in Interfaces & contracts' fixture bullets.
dispatch 2 (codex): cardinal-sin 0, blocker 1, non-blocker 1, question 0
- blocker: real-chain check had no launch path for a one-shot manual PRD and no check that the active hook matched the modified revision. Resolved — the implementing task's own `/autopilot:work` session already is the loop-dispatch chain; no separate launch needed, and "modified revision" is trivially true because the check runs after the task's own commit of the hook change.
- blocker: the advisory assertion looked for the advisory inside the Bash tool's own result, but Claude Code delivers PreToolUse `additionalContext` as a system reminder alongside the tool result, not merged into it. Resolved — the real-chain-verification bullet now points at the system-reminder stream explicitly and drops the redundant separate interactive-session check in favor of the already-byte-exact unit test coverage.
dispatch 3 (codex): cardinal-sin 0, blocker 2, non-blocker 0, question 0
