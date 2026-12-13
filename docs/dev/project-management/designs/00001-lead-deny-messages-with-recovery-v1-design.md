## Architecture fit

aegis is a flat collection of single-purpose PreToolUse hook scripts under
`hooks/`, each importing shared `allow`/`block`/`read_input` from
`hooks/_common.py` and registered declaratively in `hooks/hooks.json`. This
PRD touches only message-text constants inside five existing hooks
(`prefer_tools.py`, `block_poll_loops.py`, `block_working_document_redirects.py`,
`block_force_push.py`, `gateguard_fact_force.py`) plus their test suites under
`hooks/tests/`. No new hook, no `hooks.json` change, no new module boundary -
this is a leaf-level edit inside the existing "one script, one policy" layer.

## Module placement

All edits are to existing files; one new test file.

- `hooks/prefer_tools.py` - edit `main()`'s `block()` call (line ~97-101).
- `hooks/block_poll_loops.py` - edit the `MSG` constant (line ~50-63).
- `hooks/block_working_document_redirects.py` - edit `REDIRECT_MSG` and
  `TEE_MSG` constants (line ~19-29).
- `hooks/block_force_push.py` - edit the `BLOCK_MSG` constant (line ~23-30).
- `hooks/gateguard_fact_force.py` - edit the four message builders
  (`edit_gate_msg`, `multiedit_gate_msg`, `write_gate_msg`,
  `destructive_bash_msg`, line ~419-500): six message bodies in total (two
  branches each of `edit_gate_msg` and `write_gate_msg`, plus
  `multiedit_gate_msg` and `destructive_bash_msg`).
- `hooks/tests/test_deny_first_line.py` - **new** file: the 14-row fixture
  test (PRD Phase 0).
- `hooks/tests/test_gateguard_fact_force.py` - edit: add one new test
  asserting the closing line on all six gateguard messages.
- `CHANGELOG.md` - edit: one `### Changed` entry under `[Unreleased]`.

## Interfaces & contracts

All five hooks keep their existing exported names, signatures, and exit/JSON
semantics unchanged. Only the string *content* of the named constants/builders
changes, per the PRD's "Outputs" blocks verbatim. Restating the exact byte
contracts here (copied from the PRD, not reinterpreted) so planning tasks can
copy them directly:

### `hooks/prefer_tools.py`

`main()`'s `block()` call becomes (an f-string, two lines joined by `\n`):

```python
block(
    f"{DENY[first]}\n"
    f"Blocked bash `{first}`. "
    f"This applies inside pipes, chains, and subshells too "
    f"(e.g. `{first} ... | other`). Policy: aegis/rules/tools.md."
)
```

`DENY` dict is unchanged (its values become line 1 verbatim, no edit to the
dict itself).

### `hooks/block_poll_loops.py`

`MSG` becomes:

```python
MSG = """\
Use the TaskOutput tool instead: TaskOutput(task_id, block=true, timeout=600000), then Read the task's output file.
BLOCKED: hand-rolled task-completion poll loop detected.

Polling a background task in a shell loop (`while`/`until` + `sleep`, with a
`wc`/`stat` size check or `*.output` / `tasks/` path plus a completion `break`,
or a `kill -0` / `pgrep` process-liveness check) is fragile - a slow stream
looks "stable" and you read a truncated result - and its shell control flow
forces a permission prompt that stalls unattended runs.

TaskOutput blocks until the task completes or the deadline (600000 ms = 10 min,
the max per call) and returns status.
Policy: aegis/rules/tools.md."""
```

### `hooks/block_working_document_redirects.py`

```python
REDIRECT_MSG = """\
Use the Write tool for development artifacts instead.
BLOCKED: shell redirects into `docs/dev/project-management/` or `docs/dev/tmp/` are not allowed.
Policy: aegis/rules/working-documents.md."""

TEE_MSG = """\
Use the Write tool for development artifacts instead.
BLOCKED: `tee` writes into `docs/dev/project-management/` or `docs/dev/tmp/` are not allowed.
Policy: aegis/rules/working-documents.md."""
```

### `hooks/block_force_push.py`

```python
BLOCK_MSG = (
    "If this force push is genuinely needed, ask the user to run it "
    "themselves with the `!` prefix (e.g. `! git push --force-with-lease "
    "origin master`), which bypasses this hook.\n"
    "BLOCKED: force push is not run automatically. `git push` with --force, "
    "-f, --force-with-lease, or a +refspec rewrites remote history. "
    "Policy: aegis/rules/development-workflow.md (Force Push section)."
)
```

### `hooks/gateguard_fact_force.py`

Every one of the six message bodies (`edit_gate_msg` code branch, `edit_gate_msg`
non-code branch, `multiedit_gate_msg`, `write_gate_msg` code branch,
`write_gate_msg` non-code branch, `destructive_bash_msg`) changes its first
`_msg(...)` argument from the two lines:

```python
"[Fact-Forcing Gate]",
"",
```

to one line:

```python
"[Fact-Forcing Gate] Present the facts below, then retry the same operation.",
```

and its last `_msg(...)` argument from:

```python
"",
"Present the facts, then retry the same operation.",
```

to:

```python
"",
"Unattended: gather the facts from the file itself, present them, retry once; if still denied, skip and record the denial",
```

All numbered fact lists and in-between content are untouched. Example,
`edit_gate_msg`'s code branch becomes:

```python
def edit_gate_msg(file_path: str) -> str:
    safe = sanitize_path(file_path)
    if is_code_file(file_path):
        return _msg(
            "[Fact-Forcing Gate] Present the facts below, then retry the same operation.",
            "",
            f"Before editing {safe}, present these facts:",
            "",
            "1. List ALL files that import/require this file (use `rg -n`)",
            "2. List the public functions/classes affected by this change",
            "3. If this file reads/writes data files, show field names, structure, and date format (use redacted or synthetic values, not raw production data)",
            "",
            "Unattended: gather the facts from the file itself, present them, retry once; if still denied, skip and record the denial",
        )
    ...
```

The same substitution applies to the other five builder branches, each
keeping its own middle numbered-fact lines unchanged.

### `hooks/tests/test_deny_first_line.py` (new)

```python
FIXTURES = [
    # (id, hook_script_relpath, tool_name, tool_input, expect_exit, expect_line1)
]
```

- One row per Test Strategy fixture table entry (14 rows: `# 1`-`# 14`).
- `hook_script_relpath` is relative to the `hooks/` dir, e.g. `"prefer_tools.py"`.
- `tool_name` is one of `"Bash"`, `"Monitor"`, `"Edit"`, `"Write"`.
- `tool_input` is the payload dict: `{"command": "..."}` for Bash/Monitor,
  `{"file_path": "..."}` for Edit/Write.
- `expect_exit` is `2` for rows 1-11, `0` for rows 12-14 (gateguard always
  exits 0; its verdict is read from the JSON envelope, not the exit code).
- `expect_line1` is the exact string literal of line 1 as specified under
  "Interfaces & contracts" above (the `DENY[first]` text for rows 1-5, the
  fixed recovery lines for rows 6-11, and the fixed `[Fact-Forcing Gate]
  Present the facts below...` line for rows 12-14).
- `test_deny_line_one_is_recovery_step` runs each fixture row as a subprocess:
  `subprocess.run([sys.executable, str(hooks_dir / hook_script_relpath)],
  input=json.dumps({"tool_name": tool_name, "tool_input": tool_input, ...}),
  capture_output=True, text=True, env=env)` with `env` = `os.environ` copy
  minus `_AUTOPILOT_LOOP`. For gateguard rows, additionally set
  `GATEGUARD_STATE_DIR` to a fresh `tempfile.mkdtemp()` per subtest and a
  unique `session_id` (e.g. `uuid4().hex`) in the payload, so no row's state
  bleeds into another's "already checked" path.
- For rows 1-11: assert `result.returncode == expect_exit` and
  `result.stderr.splitlines()[0] == expect_line1`.
- For rows 12-14: assert `result.returncode == 0`, parse
  `json.loads(result.stdout)`, and assert
  `parsed["hookSpecificOutput"]["permissionDecisionReason"].splitlines()[0]
  == expect_line1`.
- Each row runs as its own `with self.subTest(id=row_id):` block so one
  failing row does not hide the others.

### `hooks/tests/test_gateguard_fact_force.py` (edit)

This file is **subprocess-based** (its own docstring: "Subprocess-based"; it
never imports `gateguard_fact_force` and drives everything through its
existing `run_hook()` helper) - the new test must follow that style, not an
in-process call.

One new test, e.g. `test_all_six_messages_end_with_unattended_closing_line`,
sending six payloads through the existing `run_hook()` helper, each a fresh
session (the existing `_env()` helper already scrubs
`GATEGUARD_EXEMPT_GLOBS`/`CLAUDE_SESSION_ID`/etc. and `run_hook()` already
sets a temp `GATEGUARD_STATE_DIR` per the file's existing pattern), one per
message body:

- Edit `/proj/mod.py` (code branch of `edit_gate_msg`)
- Edit `/proj/config.yaml` (non-code branch of `edit_gate_msg`)
- MultiEdit `/proj/mod.py` (`multiedit_gate_msg`)
- Write `/proj/new_mod.py` (code branch of `write_gate_msg`)
- Write `/proj/new.json` (non-code branch of `write_gate_msg`)
- Bash `rm -rf build` (`destructive_bash_msg`)

For each, parse the JSON envelope from stdout and assert
`hso["permissionDecision"] == "deny"` and
`hso["permissionDecisionReason"].splitlines()[-1] ==
"Unattended: gather the facts from the file itself, present them, retry once; if still denied, skip and record the denial"`.

## Data flow

Unchanged. Each hook still reads one JSON payload from stdin via
`_common.read_input()`, decides allow/block from the same existing predicates,
and emits either nothing + exit 0 (allow), a one-arg `block(text)` call that
prints `text` to stderr and exits 2 (the four non-gateguard hooks), or a JSON
envelope on stdout with exit 0 (gateguard). This PRD changes only the `text`
payload carried through that unchanged path - no new input field, no new
output channel, no new control-flow branch.

## Reuse inventory

- `hooks/_common.py`'s `block(reason)` (prints to stderr, exits 2) and
  `allow()` are reused as-is by the four non-gateguard hooks; no change needed
  there, since both already accept a single, now-reordered, string.
- `gateguard_fact_force.py`'s own `_msg(*lines)` helper (joins with `\n`) is
  reused for the reordering; no new string-building helper is needed since
  `_msg` already takes positional lines in any order.
- `hooks/tests/test_gateguard_fact_force.py`'s existing `run_hook()`/`_env()`
  subprocess helpers are reused as-is for its one new test, consistent with
  the rest of that file (it is subprocess-based throughout, never in-process).
- Searched for an existing shared "deny line order" or "recovery line" helper
  across `hooks/` and `hooks/tests/` (`rg -n "recovery" hooks/`,
  `rg -n "line 1|line_one|first.?line" hooks/ hooks/tests/`,
  `rg -n "def _msg|def block\\(" hooks/`): nothing found beyond `_common.block`
  and `gateguard_fact_force._msg`, both already covered above - no dead
  abstraction exists to reuse or to avoid duplicating.

## Alternatives considered

1. **Smallest-diff: edit only the message constants/builders, as designed
   above.** Pros: zero behavior change, five tiny diffs, every existing
   `assertIn` substring check keeps passing because no text is deleted, only
   reordered. Cons: none identified - this is also the PRD's own literal
   specification, so there is no design freedom to trade away here.
2. **Introduce a shared `format_deny(recovery: str, policy_text: str) ->
   str` helper in `_common.py` and have all five hooks call it.** Pros: would
   centralize the "recovery line first" convention for future hooks. Cons:
   the five hooks have incompatible shapes today (one-arg f-string, multi-line
   triple-quoted constant, JSON-envelope builder with numbered fact lists) -
   forcing them through one helper would itself be the larger, riskier diff
   this PRD explicitly rules out ("Out of scope: new hooks; wording already
   shipped"), and it would touch call sites the PRD's acceptance criteria
   pin as unchanged (the existing hook tests' `assertIn` checks care about
   substrings, not a shared formatter). Rejected: over-engineered relative to
   a five-file text edit.
3. **Rebuild line 1 dynamically from the blocked command's own arguments**
   (e.g. turn `grep -r foo src` into a suggested `rg -n "foo" src`). Pros:
   could be marginally more actionable. Cons: explicitly out of scope per the
   PRD ("Rebuilding line 1 from the blocked command's own arguments ... line 1
   is the recovery text each hook already has"). Rejected: contradicts the
   PRD.

Chosen: option 1, the smallest-diff option, exactly matching the PRD's own
specification - there is no "extra size" to justify here.

## Risks & edge cases

- **PRD 00006 (prefer_tools pipe-position wording) or PRD 00003 (loop-mode
  advisory) land first and change a `DENY`/`MSG` text before this PRD runs.**
  Per the PRD's own Risks section, each task moves whatever text is in the
  file *at execution time*, so this design's literal code blocks above are the
  expected shape only if those PRDs have not yet landed; if they have, the
  task re-reads the current constant and reorders that current text instead
  of reverting to the literal strings quoted here. The fixture test uses bare
  file commands (`cat README.md`, not piped), which 00006 does not touch, so
  rows 1-5's expected line 1 (the `DENY` dict values) stays stable either way.
- **The fixture test's `_AUTOPILOT_LOOP` removal must be real removal, not
  `=""`.** `os.environ.pop("_AUTOPILOT_LOOP", None)` before copying into the
  subprocess `env`, not setting it to an empty string, since a hook checking
  `if os.environ.get("_AUTOPILOT_LOOP")` would already treat `""` as falsy
  here, but other hooks in this plugin check with `"_AUTOPILOT_LOOP" in
  os.environ`, so an explicit pop is the only form that is correct for both.
- **Gateguard session-state bleed between fixture rows 12-14.** Each of the
  three gateguard rows must get a fresh `GATEGUARD_STATE_DIR` and a unique
  `session_id`; reusing one across rows would let row 13's `Edit` see row 12's
  `Bash` destructive-command state as unrelated (different `_state_file` keys
  are not at risk), but reusing a `session_id` AND state dir across two `Edit`
  rows on the same `file_path` would let the second get silently allowed by
  `is_checked`. The fixture rows use different `file_path`s (`/proj/mod.py`
  vs `/proj/new_mod.py`), but a fresh temp dir per row is still the safer,
  PRD-literal choice ("a fresh temp `GATEGUARD_STATE_DIR` and a unique
  `session_id`").
- **Likely next changes after this PRD:** (1) PRD 00003 adding a third
  loop-mode `additionalContext` advisory signaling style, which would need its
  own line-1 convention decision, not covered here; (2) PRD 00006 fixing
  `prefer_tools.py`'s stream-vs-file false positive, which would touch the
  same `DENY` dict values this PRD moves to line 1 - the move is line-position
  only, so 00006's wording fix composes cleanly on top; (3) a future hook
  reusing this "recovery first, policy last" convention would currently have
  to duplicate the pattern by hand in each new hook, since this design
  deliberately does not add the shared-helper abstraction from Alternative 2 -
  that is an accepted, explicit trade-off, not an oversight.

## Test strategy outline

- **New**: `hooks/tests/test_deny_first_line.py` - 14 subprocess-driven
  fixture rows (`FIXTURES`), one `test_deny_line_one_is_recovery_step` with a
  `subTest` per row, asserting both the verdict (exit code, or exit-0 +
  JSON-envelope `permissionDecision == "deny"`) and that line 1 of the deny
  text equals the pinned expected text. Red against pre-PRD code (the PRD's
  own Phase 0 acceptance criterion); green after Phase 1.
- **New**: one test in `hooks/tests/test_gateguard_fact_force.py` asserting
  all six message builders end with the exact unattended closing line.
- **Unmodified, must stay green**: `hooks/tests/test_prefer_tools.py`,
  `hooks/tests/test_block_poll_loops.py`,
  `hooks/tests/test_block_working_document_redirects.py`,
  `hooks/tests/test_block_force_push.py`, and the pre-existing tests in
  `hooks/tests/test_gateguard_fact_force.py` - every edit here only reorders
  text that those files' `assertIn`/substring checks already assert is
  present, never deletes or rewords it.
- **Full suite**: `python3 -m unittest discover -s hooks/tests` run once at
  Phase 2 exit, per the PRD's own Exit Criteria.

## Review log

- non-blocking: the gateguard-substitution rule text could read as dropping the blank line after the new line 1; the worked `edit_gate_msg` example already keeps it - clarify in the plan-tasks writeup that only the `"[Fact-Forcing Gate]"` argument itself is replaced, the following `""` stays.
- non-blocking: `test_deny_first_line.py`'s env-scrub for gateguard rows should also drop `GATEGUARD_EXEMPT_GLOBS` (and ideally mirror `test_gateguard_fact_force.py`'s existing `_env()` scrub list), use `tempfile.TemporaryDirectory` instead of a leaked `mkdtemp()`, and pass `timeout=5` to `subprocess.run`, matching the existing test file's conventions.
- non-blocking: the `_AUTOPILOT_LOOP` removal must build a filtered dict for the subprocess `env` kwarg, not call `os.environ.pop` on the test runner's own process environment (that would leak across later tests in the same run). No hook in this repo currently reads `_AUTOPILOT_LOOP` (`rg -n _AUTOPILOT_LOOP hooks/` is empty today) - stripping it is harmless future-proofing, not a fix for an existing read.
- non-blocking: rows 1, 4, 5's expected line-1 literals (the `grep`/`head`/`tail` `DENY` texts) will go stale if PRD 00006 (backlog) lands first and rewords `prefer_tools.DENY`, since 00006's own task list includes "update the grep deny message for pipe positions". Prefer deriving the expected string via `from prefer_tools import DENY` (with a `sys.path.insert` for the `hooks/` dir) over a hardcoded literal, so the fixture pins the *position* of the recovery text rather than its exact current wording.
- non-blocking: gateguard's new unattended closing line ("gather the facts from the file itself") is awkward verbatim-PRD wording for `write_gate_msg` (file does not exist yet) and `destructive_bash_msg` (no file involved at all) - carried through as specified since the PRD pins this text exactly; flag to the PRD owner as a possible follow-up, not something this design changes unilaterally.
- question: the Test strategy outline's claim that every hook edit "never deletes or rewords" is slightly overstated for `block_poll_loops.py` - the PRD's own new `MSG` text rewords "It blocks" to "TaskOutput blocks" and merges the `TaskOutput(...)` call block into line 1. No existing assertion depends on the deleted wording (`test_block_poll_loops.py` only checks for the substring `"TaskOutput"`), so this is a documentation-accuracy note only.
dispatch 1 (claude): cardinal-sin 0, blocker 1, non-blocker 6, question 1

- non-blocking: the applied gateguard-test fix (Interfaces & contracts > `test_gateguard_fact_force.py (edit)`) says `run_hook()` "already sets a temp `GATEGUARD_STATE_DIR` per the file's existing pattern" - actually `GateGuardTestCase.setUp` makes ONE `TemporaryDirectory` per test *method*, shared by every `run_hook` call inside it via `_env()`. The six payloads listed (Edit `/proj/mod.py`, Edit `/proj/config.yaml`, MultiEdit `/proj/mod.py`, Write `/proj/new_mod.py`, Write `/proj/new.json`, Bash `rm -rf build`) therefore share one gateguard session unless each call passes a distinct `session_id` explicitly - Edit and MultiEdit on the same `/proj/mod.py` path would otherwise collide on the same `is_checked` key and the second call would be silently allowed (empty stdout, `json.loads` raising). Also note: `multiedit()`/`bash()` convenience helpers exist only on `TestMultiEditGate`/`TestDestructiveBash` respectively, not on the base `GateGuardTestCase`, so the new test must use `self.edit(path, session=..., tool="MultiEdit")` (as `test_exempts_write_and_multiedit` does) and an inline Bash payload dict, and must pass a distinct `session=`/`session_id` per payload.
- non-blocking: the new gateguard test (as designed) checks only `splitlines()[-1]` (the closing line), never `splitlines()[0]`, for three of the six bodies (`edit_gate_msg` non-code branch, `multiedit_gate_msg`, `write_gate_msg` non-code branch) - add a line-1 assertion (`== "[Fact-Forcing Gate] Present the facts below, then retry the same operation."`) for all six payloads, not just the three the 14-row fixture already covers (rows 12-14 cover the destructive-Bash body, the Edit code branch, and the Write code branch only), so a planner who leaves the old line 1 on one of the other three bodies cannot pass both tests by accident.
- non-blocking: the Interfaces & contracts bullets for rows 12-14 of `test_deny_first_line.py` assert only `returncode == 0` and the `permissionDecisionReason` line-1 text; they should also assert `hookSpecificOutput.permissionDecision == "deny"` (the Test strategy outline and the PRD's "assert the verdict" criterion already say this - the Interfaces section is the one place it is missing, and a planner reading only Interfaces would skip it, degrading an accidental allow into an unrelated `JSONDecodeError`).
- non-blocking (flagged for the PRD owner, not for this design to change): the new gateguard closing line ("gather the facts from the file itself") does not fit the Edit/MultiEdit/Write/destructive-Bash bodies it is appended to (fact 1 of every edit/write body is "list files that import/require/consume this file", which by definition is not found by reading the file itself; the destructive-Bash body involves no file at all), and it is inconsistent with `skills/gateguard/SKILL.md`'s existing "How to Respond When Gated" guidance (`rg -n`, `rg --files`). The text is pinned verbatim by the PRD, so this design carries it as specified rather than reword it unilaterally - same disposition as review-log item 5 above.
- question: a planner who reads only this design's "Interfaces & contracts" section (never the PRD) cannot fully reconstruct `FIXTURES` without opening the PRD's Test Strategy table, and that table has two traps: its "Hook script" column reads `hooks/prefer_tools.py` while this design's `hook_script_relpath` is relative to `hooks/` (copying the PRD value verbatim would double the prefix to `hooks/hooks/prefer_tools.py`), and row 9's command is markdown-escaped as `echo x \| tee ...` (the literal backslash must be dropped when building the Python string, or the fixture tests an escaped string that no longer contains a real pipe, though `TEE_RE` would still happen to match either way).
dispatch 2 (claude-fallback): cardinal-sin 0, blocker 0, non-blocker 4, question 1
