# Design: Nag for a Portfolio Sweep After a Fix Commit

## Architecture fit

aegis's hooks today are all `PreToolUse` (`Edit|Write|MultiEdit`, `Bash`, `Monitor`), each a single self-contained script under `hooks/` with a `main()` that reads one JSON payload via `_common.read_input()` (stdin) and signals exit code via `_common.allow()`/`_common.block()` or `lib.hook_flags.emit()`. This PRD adds the plugin's first `PostToolUse` hook, `hooks/nag_sweep_fix.py`, registered on matcher `Bash`. Unlike every existing hook, it never blocks: it always exits 0, and on a qualifying `fix:` commit it writes one JSON object to stdout using the `hookSpecificOutput.additionalContext` advisory shape `prefer_tools.py`'s `allow_with_advisory()` already uses for its loop-mode advisory path (`hooks/prefer_tools.py:213-224`) — the same envelope shape, a different `hookEventName` (`"PostToolUse"` instead of `"PreToolUse"`) and no `permissionDecision` key (a `PostToolUse` hook has nothing left to permission-decide; the tool call already ran). This is a read-only observer bolted onto the existing hook architecture, not a new signaling convention.

## Module placement

- **New file** `hooks/nag_sweep_fix.py`: `is_fix_commit()`, `main()`.
- **New file** `hooks/tests/test_nag_sweep_fix.py`: `main()` end-to-end tests run subprocess-based, same convention as every other hook test (project capsule § Architecture Decisions); `is_fix_commit()` tests import the module in-process to assert its return value directly — `hooks/tests/test_deny_first_line.py` already does this for a helper function, so it is an existing, not a new, convention.
- **Edit** `hooks/hooks.json`: inside the file's existing top-level `"hooks"` object, add a `PostToolUse` key (sibling of `"PreToolUse"` at that nesting level — NOT a new key at the file's own root) with one matcher block, `Bash`, registering `nag_sweep_fix.py`.
- **Edit** `CHANGELOG.md`: one `[Unreleased]` / `### Added` entry, `**aegis**:` prefix.

## Interfaces & contracts

**`hooks/nag_sweep_fix.py`:**

```python
import re

# Mirrors validate_commit_msg.py:52's GIT_COMMIT_RE (same tolerance for
# env-var and `git -c key=val` prefixes): gates on "was this call a git
# commit invocation" before any output is trusted as a commit summary.
GIT_COMMIT_RE = re.compile(r"\bgit\b[^|;&]*\bcommit\b")
COMMIT_SUMMARY_RE = re.compile(r"^\[[^\]\n]*? ([0-9a-f]{4,40})\] (.+)$", re.MULTILINE)
CONVENTIONAL_FIX_RE = re.compile(r"^fix(\([a-zA-Z0-9_./-]+\))?!?: ")


def is_fix_commit(command: str, output: str) -> str | None:
    """Return the short sha if `command` (tool_input.command) is a `git
    commit` invocation AND `output` (tool_response.stdout) shows a
    successful commit whose subject is conventional type `fix` (`fix:`,
    `fix(scope):`, `fix!:`, `fix(scope)!:`); None otherwise.

    `command` is checked only for "is this a git commit call" (so an
    unrelated Bash call whose stdout happens to contain a bracketed
    `[branch sha] subject`-shaped line is never mistaken for one). The
    conventional type itself is read from git's own summary line in
    `output`, never from `command` — this is what makes `-F`, `-m`, and
    editor commits behave identically (PRD's Wrong-shape-detection risk).
    """
    if not GIT_COMMIT_RE.search(command or ""):
        return None
    matches = list(COMMIT_SUMMARY_RE.finditer(output or ""))
    if not matches:
        return None
    short_sha, subject = matches[-1].group(1), matches[-1].group(2)
    if not CONVENTIONAL_FIX_RE.match(subject):
        return None
    return short_sha


def main() -> None:
    """PostToolUse/Bash hook entry point. Always exits 0 — this handler can
    never interfere with a commit. On a qualifying fix: commit, writes one
    hookSpecificOutput/additionalContext JSON object to stdout; otherwise
    writes nothing. Any exception is caught and swallowed (exit 0, no
    output) — the PRD's Error case: "the handler itself raises -> exit 0
    with no output".
    """
```

- `COMMIT_SUMMARY_RE`: anchors on git's own commit summary line shape, `[<branch> <short sha>] <subject>`, exactly as the PRD's Feature description specifies (line 45: "git's summary line in `tool_response.stdout` (`[<branch> <short sha>] <subject>`) carries the sha and the subject"). `re.MULTILINE` + `^`/`$` because `tool_response.stdout` may carry additional lines (pre-commit hook output, `git commit`'s diffstat footer) before or after the summary line. `is_fix_commit` collects every match with `finditer` and reads the **last** one, not the first: git prints its own commit summary as the final action of a successful `commit`, after any pre-commit hook output, so the last bracket-shaped line in `output` is the one git itself produced — any earlier bracket-shaped text (hook output, or a prior commit's summary when the Bash call chained more than one) is superseded, matching the PRD's intent that the handler reports the commit the call actually produced.
- `CONVENTIONAL_FIX_RE` reuses the `fix` branch of `validate_commit_msg.py`'s `CONVENTIONAL_RE` pattern (`hooks/validate_commit_msg.py:23-26`) narrowed to the one type this PRD cares about, including the breaking-change `!` variant (`fix!:`, `fix(scope)!:`) per the PRD's Acceptance criteria.
- Output shape (verbatim from the PRD's Reminder-output Feature, line 56-58):
  ```json
  {"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": "<nag line>"}}
  ```
  `<nag line>` is one line naming the short sha and the sweep command: `f"Fix commit {short_sha} landed — run /sweep-fix {short_sha} to check the portfolio for the same bug pattern."` (exact wording is the implementor's to pick; the PRD only pins that the line names the short sha and `/sweep-fix {sha}` — Critical Scenarios, "Happy path").
- `main()` reads `tool_input.command` and `tool_response.stdout` via `_common.read_input()` (reused unchanged, below), calls `is_fix_commit`, and on a sha writes the JSON object above to stdout via `print(json.dumps(...))`, then `sys.exit(0)` in every case (success, no-match, or any caught exception).

**`hooks/hooks.json`** gains a new `PostToolUse` key **inside the existing top-level `"hooks"` object**, sibling of `"PreToolUse"` at that nesting level (today's file is `{"hooks": {"PreToolUse": [...]}}`; it becomes `{"hooks": {"PreToolUse": [...], "PostToolUse": [...]}}` — `PostToolUse` is NOT a new key at the file's own root, which has only the one `"hooks"` key):

```json
{
  "hooks": {
    "PreToolUse": [ /* ... unchanged ... */ ],
    "PostToolUse": [
      {
        "matcher": "Bash",
        "hooks": [
          {
            "type": "command",
            "command": "python3 ${CLAUDE_PLUGIN_ROOT}/hooks/nag_sweep_fix.py",
            "timeout": 5
          }
        ]
      }
    ]
  }
}
```

`${CLAUDE_PLUGIN_ROOT}` interpolation and the `"timeout": 5` convention match every existing entry (`hooks/hooks.json:1-71`). The Phase 1 acceptance criterion's `json.load` check alone cannot catch a misplaced `PostToolUse` key (valid JSON either way) — the planner's manifest task must assert the entry resolves at `hooks.PostToolUse`, not merely that the file parses.

## Data flow

Claude runs the Bash tool call, then — because the plugin now registers a `PostToolUse`/`Bash` hook — invokes `python3 .../nag_sweep_fix.py` once for every Bash call (not only commits), piping a JSON payload containing (at minimum) `tool_input.command` and `tool_response.stdout`. `main()` reads it via `_common.read_input()`, extracts those two fields, calls `is_fix_commit(command, output)`, which first checks `command` against `GIT_COMMIT_RE` (so a non-commit Bash call is rejected before its stdout is ever inspected — an unrelated command whose stdout happens to contain a bracketed `[x y] z`-shaped line can never be mistaken for a commit summary) and only then reads the summary line out of `output`. A sha means the handler prints the `additionalContext` JSON object to stdout and exits 0; Claude reads that stdout and surfaces `additionalContext` in the model's context (the nag the PRD describes — "the model context," post-batch operator step 3). No sha (not a git-commit call, wrong type, or no commit summary line) means no stdout and exit 0 — a silent no-op, identical in shape to every other hook's allow path but without even an exit-code signal, since `PostToolUse` has nothing to permission-decide.

## Reuse inventory

- `hooks/_common.py`'s `read_input()` — reused unchanged for payload parsing (fail-open: `{}` on TTY/empty/malformed input, per the project capsule's Key Invariants).
- `hooks/prefer_tools.py:213-224`'s `allow_with_advisory()` — reused as the exact `hookSpecificOutput`/`additionalContext` JSON envelope shape; this PRD's output is the same shape minus `permissionDecision` (not applicable to `PostToolUse`) and with `hookEventName: "PostToolUse"` instead of `"PreToolUse"`.
- `hooks/validate_commit_msg.py:23-26`'s `CONVENTIONAL_RE` — reused as the pattern source for the narrower `CONVENTIONAL_FIX_RE` (same `(\(scope\))?!?:` shape, restricted to the `fix` type alone); not imported directly, since importing one hook's module from another would be a new inter-hook coupling the PRD does not ask for and `validate_commit_msg.py`'s regex matches against the committed message's subject text the same way either way.
- `hooks/validate_commit_msg.py:52`'s `GIT_COMMIT_RE` — reused as the pattern source for this design's own `GIT_COMMIT_RE` (identical pattern, same env-var/`-c`-prefix tolerance), gating `is_fix_commit` on "was this Bash call a `git commit` invocation" before its stdout is ever treated as a commit summary.
- Greps tried, nothing else found: `rg -n "additionalContext|hookSpecificOutput|PostToolUse" hooks/` (found `prefer_tools.py`'s advisory shape and `gateguard_fact_force.py`'s deny envelope — no `PostToolUse` registration anywhere yet); `rg -n "git commit|commit.*summary|short.*sha|conventional" hooks/*.py` (only `validate_commit_msg.py`'s message-format checker; nothing that parses git's stdout summary line); `rg -n "sweep.fix|sweep_fix" .` (nothing in this repo — the `/sweep-fix` skill itself lives in the sibling `agent-skills` repo per the PRD header, out of scope here).

## Alternatives considered

1. **(Chosen) New `PostToolUse`/`Bash` handler, `hooks/nag_sweep_fix.py`, reading the git summary line from `tool_response.stdout`.** Matches the PRD's explicit module/registration design (Structural Decomposition), reuses the existing advisory-envelope shape from `prefer_tools.py`, and reads the committed message (not the command line), which is the only approach that behaves identically for `-m`, `-F`, and editor commits — the PRD's Wrong-shape-detection risk rules out a command-line read.
2. **Smallest-diff variant: widen `validate_commit_msg.py` (the existing `PreToolUse`/`Bash` commit hook) to also emit the nag at the same dispatch.** Rejected: `validate_commit_msg.py` is `PreToolUse` — it runs *before* the commit exists, so it has no commit sha or `tool_response.stdout` to read; the commit might still fail after it allows. The nag's own Feature ("Inputs: ... `tool_response.stdout`") requires `PostToolUse` timing. Folding two unrelated event-type hooks into one file would also violate the "each hook is a single self-contained script" architecture decision.
3. **Parse the conventional type from `tool_input.command` instead of `tool_response.stdout`.** Rejected per the PRD's own Risks ("Wrong-shape detection"): a `-F file` or editor-invoked commit carries no message text in the command string at all, so this approach would silently miss exactly the commits the PRD's Critical Scenarios require to be nagged identically to a `-m` commit.

## Risks & edge cases

- **Git's summary line shape is not perfectly regular across git configurations.** `[<branch> <short sha>] <subject>` is git's default `commit` output, but a detached-HEAD commit prints `[detached HEAD <sha>] <subject>` (two tokens before the sha) and a repo's first commit prints `[master (root-commit) <sha>] <subject>`. `COMMIT_SUMMARY_RE`'s bracket segment is a non-greedy `[^\]\n]*?` run up to the last space before the sha, not a single `\S+` token, specifically so both of these (and any other multi-token bracket prefix git emits) match along with the plain `[<branch> <sha>]` case; an unrecognized future git output format still degrades to "no nag" (fail-open), never a block, consistent with the PRD's Error case. One known gap this leaves: git permits a literal `]` inside a branch name, so a branch like `release]next` would print `[release]next <sha>] <subject>` and `[^\]\n]*?`'s exclusion of `]` stops the match at the embedded bracket, missing the commit. Accepted — a branch name containing `]` is exotic enough (not used anywhere in this repo's own branch history) that this design does not special-case it; a future fix would need to locate the summary by the trailing `] <sha-hex>]` pair from the right rather than excluding `]` outright.
- **Multi-line commit messages**: only the summary line's subject (first line of the message) is read, by construction — `COMMIT_SUMMARY_RE`'s capture group 2 stops at end-of-line (`$` under `re.MULTILINE`). A conventional-type body line (not the subject) is correctly never matched; this mirrors `validate_commit_msg.py`'s own subject-only convention (its `subject` is "the first non-blank line").
- **`git commit --quiet` (or `-q`) suppresses the summary line entirely.** A successful `fix:` commit made with `--quiet` leaves `tool_response.stdout` with no `[branch sha] subject` line for `COMMIT_SUMMARY_RE` to find, so `is_fix_commit` returns `None` and no nag fires — a detection gap, not a false positive or a block. Accepted: the PRD's own contract reads the sha from the summary line specifically (Feature description, "git's summary line... carries the sha"), so an absent summary line is an input this design is not asked to recover from; `--quiet` is not part of this repo's or the PRD's documented commit convention (`rules/development-workflow.md`'s Commit Messages section specifies plain `git commit -m "..."`, no flags).
- **Likely next changes after this PRD**: (1) widening the nagged type set beyond `fix` (e.g. also `perf`) would be a one-line change to `CONVENTIONAL_FIX_RE`'s type alternation — nothing here hardcodes "only one type is ever possible"; (2) the PRD's own Risks section already names the response to nag fatigue ("delete the hook rather than tune it") — this design adds no tunable threshold or counter that would need unwinding, since the handler is purely stateless (no state dir, no counters) and a deletion is just removing the `hooks.json` entry and the file.

## Test strategy outline

- `is_fix_commit()` unit-shaped tests, imported in-process (the exact convention `hooks/tests/test_deny_first_line.py:25-43` already uses to assert a function's return value directly, rather than only through a subprocess's stdout): `fix:`, `fix(scope):`, `fix!:`, `fix(scope)!:` subjects in a synthetic git summary line each yield the short sha, including a `[detached HEAD <sha>]` and a `[master (root-commit) <sha>]` prefix; `feat:`, `chore:`, a non-commit `tool_response.stdout` (e.g. a failed commit's error text, which never contains `[branch sha] subject`), and an empty/absent `tool_response.stdout` each yield `None`; a **non-`git commit` command** (e.g. `cat` or `echo` of text shaped like `[branch sha] fix: x`) yields `None` even though its `output` alone would otherwise match, proving the `command` gate is load-bearing; `git commit --quiet` (a successful fix commit whose stdout carries no summary line at all) yields `None`, consistent with the PRD's "no output" error-case shape — this is a detection gap (documented in Risks), not a bug; **multiple bracket-shaped lines in `output`** — a `feat:`-shaped summary line followed by a `fix:`-shaped one yields the `fix:` sha (the last match wins, proving `finditer`, not `search`, is wired up), and the reverse order (`fix:` then `feat:`) yields `None` because the last match is the non-fix one.
- `main()` end-to-end via subprocess (stdin payload in, stdout/exit code out): a `fix:` payload produces exactly one JSON object on stdout whose `additionalContext` contains the short sha and `/sweep-fix`, nothing on stderr, exit 0; a `feat:` payload produces no stdout and no stderr, exit 0; a payload that makes `is_fix_commit` raise (malformed `tool_response.stdout` structure, if ever non-string) still exits 0 with no output, proving the catch-all is in place.
- `hooks/hooks.json` manifest check: `python3 -c "import json; json.load(open('hooks/hooks.json'))"` parses, AND the loaded object's `hooks["PostToolUse"]` (not a root-level `PostToolUse` key) contains exactly one `Bash`-matcher entry naming `nag_sweep_fix.py` — the nesting-level assertion this design's Interfaces section calls out as not covered by the parse check alone.

## Review log

- Non-blocker: even with the `GIT_COMMIT_RE` command gate (added after dispatch 2's blocker), `git cherry-pick`, `git commit --amend`, and `rebase --continue` are NOT `git commit` invocations by that regex's own pattern (`\bcommit\b` requires the literal word adjacent to `git`, and `cherry-pick`/`rebase --continue` lack it) and so are already excluded; `git commit --amend` of a fix commit is still a `git commit` call and DOES re-nag the same logical fix on every amend. Accepted: an amend is, from this hook's observation point, indistinguishable from a fresh fix commit, and a repeated nag for a commit still being actively amended is a mild annoyance, not a correctness defect — consistent with the PRD's own fatigue response ("delete the hook rather than tune it").
- Non-blocker: Phase 0 (adds `nag_sweep_fix.py`) lands before Phase 1 (registers it in `hooks.json`), so `hooks/tests/test_hooks_json.py`'s "every hook script is registered" completeness check is red between the two phases if run as a full-suite gate mid-PRD. Each phase's own Exit Criteria only runs its own suite, so this is visible only to a full-suite CI run between commits; accepted, since the PRD's own Exit Criteria are phase-scoped.
- Non-blocker: `hooks/tests/test_hooks_json.py` already parses `hooks.json` and checks registration/timeouts across all event keys; the Phase 1 acceptance criterion's ad hoc `json.load` check duplicates part of this. Accepted — the PRD's own Acceptance criterion names the ad hoc check; the planner may additionally extend `test_hooks_json.py` to assert the new entry, but the ad hoc check is not wrong.
- Non-blocker: this hook does not adopt the `lib.hook_flags.is_disabled()` kill switch every other Bash-matcher hook uses, so it cannot be silenced per-session without editing the manifest. Accepted — the PRD's own stated fatigue response is "delete the hook rather than tune it" (Risks), which is a manifest edit anyway; a tunable kill switch would cut against that stated non-goal of tuning.
- Non-blocker: the handler's catch-all swallows every exception with no output and no record, so a future payload-shape change (e.g. a renamed `tool_response.stdout` field) would silently stop all nags with nothing to observe. Accepted — the PRD's Error case explicitly requires silent exit 0 on internal error, and the PRD's Post-batch operator step 3 is the one live confirmation point; no logging mechanism is in scope.
- Non-blocker: the example nag line text is illustrative only (the design says wording is the implementor's to pick); not binding.
- Question: whether to extend `hooks/tests/test_hooks_json.py` with a dedicated assertion for the new `PostToolUse`/`Bash` entry, beyond the ad hoc `json.load` check the PRD's Phase 1 acceptance criterion already names. Left to the planner.
dispatch 1 (claude): cardinal-sin 0, blocker 1, non-blocker 6, question 2
- Non-blocker: a commit made with `git commit --quiet`/`-q` suppresses git's summary line, so a qualifying `fix:` commit made that way is silently not nagged. Documented in Risks & edge cases as an accepted detection gap, not a defect — `--quiet` is outside this repo's documented commit convention.
dispatch 2 (codex): cardinal-sin 0, blocker 2, non-blocker 2, question 1
- Non-blocker: `GIT_COMMIT_RE` is an unanchored textual match over the raw command string (reused unchanged from `validate_commit_msg.py:52`), so a deliberately crafted non-git command whose argument text contains the literal substring "git ... commit" (e.g. `printf 'git commit' '[master abc1234] fix: x'`) can still pass the gate. Accepted: this is the identical, pre-existing limitation of `validate_commit_msg.py`'s own `GIT_COMMIT_RE` (used today for a *blocking* decision, higher stakes than this advisory-only hook), not a new weakness this design introduces; anchoring the regex to the command's start would break the common `cd <dir> && git commit ...` chain this repo's own workflow uses, which is a real regression versus a synthetic, deliberately-crafted false positive with no safety consequence (the hook only ever nags, never blocks).
- Non-blocker: a branch name containing a literal `]` (e.g. `release]next`) breaks `COMMIT_SUMMARY_RE`'s bracket-segment match. Documented in Risks & edge cases as an accepted, exotic-input gap.
- Non-blocker: the test strategy covers `is_fix_commit()` and `main()` with synthetic payloads and the manifest with a static parse, but nothing in this PRD's tasks exercises the live Claude Code hook-delivery path end to end. Accepted — the PRD's own Post-batch operator step 3 ("make one live `fix:` commit through the Bash tool") is the documented live-delivery check, run after release/install, outside this PRD's task scope.
dispatch 3 (codex): cardinal-sin 0, blocker 2, non-blocker 3, question 0
