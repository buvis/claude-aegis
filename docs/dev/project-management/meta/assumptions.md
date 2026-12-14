# Assumption ledger

Per-plan. Current plan: PRD 00011 (extract shared shell parser), batch 202612141530.

## 1: TDD hooks/shell_parse.py: the canonical shell-parsing module

Test author (Tess), initial draft:

- `split_segments` segment whitespace is unspecified ("raw_segment"), so segment text is asserted after `.strip()`; separators are asserted exactly.
- Whether a `$(`/backtick segment keeps its closing `)` or backtick is unspecified, so those assertions `.rstrip(")")` / ``.rstrip("`")`` the text instead of pinning either form.
- `split_token_segments` output for an empty token list and for consecutive separators (whether empty inner lists appear) is unspecified, so those two tests assert only on the non-empty segments.
- `comments=` is assumed to carry shlex's meaning (comment text dropped when True, kept as tokens when False); only keyword-only-ness was pinned by the contract.
- `first_binary("timeout 5")` and `first_binary("sudo")` are assumed to return `""` (wrapper peeled, no command word left), per the "no command word left after peeling" rule.
- Multiple leading env-var assignments (`LC_ALL=C LANG=C awk prog`) are assumed all peeled, from the plural wording in the docstring.
- `self.subTest` used instead of `pytest.mark.parametrize` per the dispatch, overriding the strunk python-testing hook guidance shown at write time.

Test author (Tess), adversarial strengthen pass:

- `tokenize` has no isinstance guard, so a non-string argument escapes as `AttributeError` (shlex calling `.read`) or `TypeError`; the test accepts either.
- `split_token_segments` may or may not emit empty segments for trailing/consecutive separators, so those two tests filter empties; the three-command tests assert exact lists, where no empties can arise.
- `timeout -k`-style separate-token flags are out of contract, so only the inline `--signal=9` form is pinned.
- The quoted command word case (`'"/bin/cat" file'` -> `cat"`) was deliberately NOT pinned: nothing in the requirements says whether `first_binary` unquotes its command word, and inventing that would be a made-up contract. Flagged for the module spec instead.

Implementor (Ivan), initial pass:

- The closing backtick of a pair is not a separator, and an unpaired backtick still is - the test pins the paired case only; the fail-closed reading was chosen for the unpaired one (an unpaired backtick still splits, so `` echo `rm -rf / `` cannot hide `rm`).
- Reformatting two vetted design lines to black's wrapping is acceptable (behavior identical).

Implementor (Ivan), review-fix pass:

- Removing the now-redundant pre-loop assignment peel counts as "remove what your change orphaned" rather than a contract change; behavior is identical either way.
- The three new test names and their placement (inside the existing `TestFirstBinary` and `TestSplitTokenSegments` classes) were free choices; the dispatch named only the assertions.
- `first_binary`'s own docstring was left as-is: it already says assignments are peeled and never claimed they must precede wrappers.

## 2: Write the three A6 regression tests in test_prefer_tools.py (fail-first)

Implementor (Ivan): none.

Orchestrator:

- The task's `Verify:` line names `python -m pytest`, but pytest is not installed in this environment. The equivalent `python3 -m unittest discover -s hooks/tests -p 'test_prefer_tools.py'` was run instead. Same for task 3.

## 3: Migrate prefer_tools.py onto split_segments + first_binary

Implementor (Ivan):

- A `&` right after a segment ending in `>` or `<` is a redirect fd-dup, not a background separator. (Accepted, and moved from his local workaround into `shell_parse.split_segments` itself.)

Orchestrator:

- `_peel()` keeps peeling wrappers locally, but now imports `WRAPPERS`, `OPERAND_WRAPPERS` and `BARE_POSITIONAL_WRAPPERS` from `shell_parse` and peels all three kinds, because `nice` moved out of `WRAPPERS` in the shared module and a `WRAPPERS`-only peel would wrongly deny `ls | nice tail -5`.
- The subshell-opener strip inside `_peel()` was deleted as dead code: `split_segments` splits AT `$(` and at the opening backtick, so a segment it yields never starts with one.
- `shell_parse.py` belongs in `test_hooks_json.EXCLUDED_SCRIPTS`: it is an imported library, not a registered hook.
- `&>` stays read as the `&` separator plus `> file` (pinned by an existing task-1 test); only the reverse order (`2>&1`) was changed.
- Pat's LOW on `_peel` duplicating `first_binary`'s peel was accepted and deferred to task 7, the sweep task, rather than fixed in task 3.

## 4: A7 fix: quoted-span filtering in block_working_document_redirects.py

Test author (Tess), initial draft:

- Assumed the `bash -c` block message carries the same `"shell redirect"` fragment as the plain `>` block message; verified by running the test.
- Assumed class placement by behavior (allow case in `TestAllows`, block case in `TestBlocks`); the dispatch named no class.
- Rule 3 (operator outside the quotes, target path quoted, still blocks) was deliberately NOT given a new test: `test_blocks_double_quoted_redirect_target` and `test_blocks_single_quoted_redirect_target` already pin it, and the dispatch asked for exactly two tests.

Test author (Tess), adversarial strengthen pass:

- `docs/dev/project-management-notes.md` (sibling file name, no directory slash) treated as in-contract to ALLOW, because the shipped match requires the trailing directory slash.
- `/tmp` and `build/` redirect targets treated as out of this hook's scope (it fences only the two working-document trees), so they must allow here even though a separate write-scope fence may govern them.

Implementor (Ivan):

- `from os.path import basename` was needed but not named in the contract's ADD list; shell_parse.py's import style was matched rather than pathlib, because these are shell tokens and not filesystem paths.
- `_SHELLS` placed as a module-level `frozenset`; the contract named the set without saying where to put it.
- The two checks were folded into one `(pattern, message)` loop rather than duplicating the span test; the contract described per-check behavior, not the code shape.
- "No carve-out under strict" expressed as an EMPTY `spans` list rather than a separate `search()` branch; equivalent because `any()` over an empty list is False.

Orchestrator:

- **Deliberate deviation from the design doc's contract.** The contract specified a dash-flag scan in `_is_shell_c_or_eval`, which only turned strict on `bash -c`. Pat found, and a probe confirmed, that this carved out and ALLOWED `echo "..." | bash`, `bash <<< "..."` and `sh -s <<< "..."`, all of which the pre-migration `search()` blocked. The flag scan was removed and the predicate (renamed `_is_nested_shell_payload`) now turns strict on any `eval` token or any token basenaming to a known shell. It can only over-block relative to both the pre-fix and the pre-migration behavior. Taken without asking because the contract as written reopened a hole in a security hook, which the PRD's own goal forbids.
- A non-shell interpreter payload (`python3 -c "...os.system(...)..."`) stays carved out by design; that is the gateguard hook's territory.
- The five LOW findings were applied by the orchestrator directly rather than by another Ivan dispatch, since Pat had specified each fix exactly.

## Task 7 - Sweep for leftover duplicated parsing and add the CHANGELOG entries

Orchestrator:

- **Waiver, one hit.** Sweep 1 matches `hooks/validate_commit_msg.py:47`, verbatim:
  `    r"(?:=\s*(\"[^\"]*\"|'[^']*'|[^\s]+)"`. That regex extracts the value of a
  git `-m` flag from a commit-message argument; it parses no shell command, has no
  separator, wrapper or subshell handling, and `shell_parse` exposes nothing it
  could call. It is therefore not a shadow copy of the shared parser, and the
  acceptance criterion's "no hits outside shell_parse.py" is waived for this one
  line rather than met by migrating or by narrowing the sweep pattern (narrowing
  would weaken the sweep for future tasks). Raised by Pat as a LOW on task 7.
- `prefer_tools.py`'s `TOKEN_RE` plus local `_peel()` was judged a genuine shadow copy of `first_binary`'s peel (also task 3's deferred Pat LOW) and fixed at the root: `peel_command()` extracted into `shell_parse.py`, `first_binary` reduced to a wrapper over it.
- The sweep was run and adjudicated by the orchestrator rather than dispatched to an implementor: the whole task is a read-only sweep plus one CHANGELOG edit and one deferred-LOW fix, all specified exactly.
- `peel_command`'s docstring was trimmed to bring the function to the 50-line style limit; no logic was changed to satisfy the gate.
- The CHANGELOG bullets describe the deny/allow effects as a hook user sees them; the parser extraction itself got no entry, per the task's own exemption.

