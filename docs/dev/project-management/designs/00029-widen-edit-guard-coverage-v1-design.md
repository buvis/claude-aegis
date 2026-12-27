# Design: widen the coverage of the edit guards (PRD 00029)

## Architecture fit

Three PreToolUse checks behind `hooks/dispatch.py` (`protect_config`, `block_suppression_markers`, `block_invisible_unicode`) and the registration file `hooks/hooks.json`. Each check stays a self-contained stdlib script with `run(payload)`. No new module. A check that raises blocks the call (`dispatch._failed`), so no new code may raise on a bad path or an unreadable file.

## Module placement

Edits only:
- `hooks/hooks.json`, `hooks/block_invisible_unicode.py`
- `hooks/protect_config.py`, `hooks/block_suppression_markers.py`
- `hooks/tests/test_hooks_json.py`, `test_protect_config.py`, `test_block_suppression_markers.py`, `test_block_invisible_unicode.py`
- `rules/coding-style.md`, `CHANGELOG.md`

## Interfaces & contracts

### hooks.json

All four commands quote the script path: `python3 "${CLAUDE_PLUGIN_ROOT}/hooks/dispatch.py"` (three entries) and `python3 "${CLAUDE_PLUGIN_ROOT}/hooks/nag_sweep_fix.py"`.

In `test_hooks_json.py` three present tests pin the unquoted form and change with it: `test_every_registered_script_exists` takes the path from `shlex.split(command)[1]`; `test_pretooluse_registers_the_dispatcher_exactly_three_times` and `test_nag_sweep_fix_is_registered_under_posttooluse` expect the quoted strings. New `TestPluginPathWithASpace` copies `hooks/` to `<tmp>/plug in root/hooks`, replaces `${CLAUDE_PLUGIN_ROOT}` with that root in each command, runs it with `sh -c`, payload `{}` on stdin, expects exit 0. One more row sends a Write of `biome.json` to a dispatcher command and expects exit 2 and the text `BLOCKED: editing biome.json` on stderr, so that a check really runs (`python3` also exits with 2 when it cannot open the script).

### block_invisible_unicode.py

Append to `BLOCKED_RANGES`, in this order: `(0x00AD, 0x00AD)`, `(0x034F, 0x034F)`, `(0x061C, 0x061C)`, `(0x17B4, 0x17B5)`, `(0x200E, 0x200F)`, `(0x2065, 0x2065)`, `(0x206A, 0x206F)`, `(0xFFA0, 0xFFA0)`, `(0xFFF9, 0xFFFB)`, `(0x1D173, 0x1D17A)`. `EXPECTED_RANGES` in the test gets the same entries in the same order. `test_blocked_ranges_hold_exactly_the_twelve_entries` becomes `test_blocked_ranges_hold_exactly_the_expected_entries` (compares the two lists only). `test_allows_neighbours_outside_each_range` loses U+2065 and U+206A and gets U+2070. New `TestMoreInvisibleCharacters`.

### protect_config.py

`PROTECTED_BASENAMES` stays a lower-case frozenset and gains: `.stylelintrc.js .stylelintrc.mjs .stylelintrc.cjs .stylelintrc.yaml stylelint.config.js stylelint.config.mjs stylelint.config.cjs stylelint.config.ts .prettierrc.json5 .prettierrc.ts .prettierrc.mjs .prettierrc.mts .prettierrc.cts .prettierrc.toml prettier.config.ts prettier.config.mts prettier.config.cts .markdownlint.jsonc .markdownlint.yml .markdownlint.cjs .markdownlint.mjs .markdownlint-cli2.jsonc .markdownlint-cli2.yaml .markdownlint-cli2.cjs .markdownlint-cli2.mjs .biome.json .biome.jsonc shellcheckrc .flake8 mypy.ini .mypy.ini .golangci.yml .golangci.yaml .golangci.toml .golangci.json pylintrc .pylintrc pylintrc.toml .pylintrc.toml pyrightconfig.json .oxlintrc.json .oxlintrc.jsonc oxlint.config.ts oxlint.config.mts`.

```python
# protect_config.py adds `from __future__ import annotations` (python 3.9).
RUFF_SECTION = re.compile(r"\s*\[tool\.ruff[\].]")

def protected_name(file_path: str) -> str | None:
    """The lower-case protected name of the given path or of its real path, else None."""

def has_ruff_section(file_path: str) -> bool:
    """Whether a pyproject.toml in the file's directory or a parent has a [tool.ruff] section."""
```

- `protected_name`: checks `os.path.basename(file_path).casefold()` first, then `os.path.basename(os.path.realpath(file_path)).casefold()` (`casefold` matches the folding of APFS). A `ValueError` or `OSError` from `realpath` leaves only the given name. `only_version_pin` also catches `ValueError` from `open` (NUL in the path) and returns False.
- `has_ruff_section`: starts at `os.path.dirname(os.path.realpath(file_path))`, walks up until the parent equals the directory. Reads `pyproject.toml` only when `os.path.isfile`, `encoding="utf-8"`, with `readline(4096)` until the end (never the whole file), testing with `RUFF_SECTION.match` only the chunks that start a line. A file that raises `OSError` or `UnicodeDecodeError` anywhere counts as unreadable and is skipped, so a match returns only after the whole file was read. A `ValueError` from `realpath` gives False.
- `main`: `name = protected_name(file_path)`; None allows. The pin exemption applies only when all hold: the casefolded given basename is in `RUFF_CONFIGS`; `not os.path.islink(file_path)`; `only_version_pin(file_path, tool_input)`; and `os.path.exists(file_path) or not has_ruff_section(file_path)`. Otherwise block. The message keeps its text and names `os.path.basename(file_path)` as given.

Tests: `TestOtherSpellingsOfAName`, `TestNamesOfEachTool` (also allows `.eslintrc.mjs`, `pyproject.toml`), `TestRuffSectionOfAProject` (`[tool.ruff]`, `[tool.ruff.lint]`, same and parent directory, `[tool.ruffian]` passes, no project file passes, existing pin-only file passes, non-UTF-8 parent is skipped, `ruff.toml` as a link is denied).

### block_suppression_markers.py

Adds `from __future__ import annotations`. `count_markers` and `diff_added` are removed.

```python
def find_markers(text: str) -> list[tuple[str, frozenset[str] | str]]:
    """Each marker of the text as (label, codes); an empty set means all codes; a str is an unreadable list. Falsy text gives []."""

def added_markers(old_text: str, new_text: str) -> list[tuple[str, int]]:
    """(label, count) of the new markers that no old marker covers, in pattern order."""
```

`SUPPRESSION_PATTERNS` becomes a list of `(pattern, label, style)`, all compiled use with `re.MULTILINE`. Present labels keep their text.

| pattern | label | style |
|---|---|---|
| `#!?\[allow(?=\s*\()` | `Rust #[allow(...)] / #![allow(...)]` | rust |
| `#!?\[expect(?=\s*\()` | `Rust #[expect(...)] / #![expect(...)]` | rust |
| `#\s*type:\s*ignore` | `Python # type: ignore` | square |
| `#\s*pyright:\s*ignore` | `Python # pyright: ignore` | square |
| `#\s*mypy:\s*(?:OFF[ \t]*,[ \t]*)*(?!OFF)(?:ignore-errors\|disable-error-code\|ignore\|disable)`, where `OFF` is `ignore-errors[ \t]*=[ \t]*[Ff]alse` | `Python # mypy: ignore / disable` | assign |
| `#\s*(?i:noqa)` | `Python # noqa` | noqa |
| `#\s*(?i:(?:ruff\|flake8):\s*noqa)` | `Python # ruff/flake8: noqa (file-level)` | noqa |
| `#\s*ruff:\s*(?:file-ignore\|ignore\|disable)(?=\[)` | `Python # ruff: ignore / disable` | square |
| `#\s*pylint:\s*disable(?:-next\|-line)?` | `Python # pylint: disable` | assign |
| `#\s*nosec` | `Python # nosec (bandit)` | nosec |
| `//\s*eslint-disable(?:-next-line\|-line)?` | `JS/TS // eslint-disable` | eslint |
| `/\*\s*eslint-disable(?:-next-line\|-line)?` | `JS/TS /* eslint-disable */` | eslint-block |
| `//\s*biome-ignore(?!-end)(?:-all\|-start)?` | `JS/TS // biome-ignore` | biome |
| `/\*\s*biome-ignore(?!-end)(?:-all\|-start)?` | `JS/TS /* biome-ignore */` | biome |
| `(?://\|/\*+)\s*@ts-ignore\|^[ \t]*(?:\*[ \t]*)?@ts-ignore` | `TS // @ts-ignore` | none |
| `//\s*@ts-nocheck` | `TS // @ts-nocheck` | none |
| `(?://\|/\*+)\s*@ts-expect-error\|^[ \t]*(?:\*[ \t]*)?@ts-expect-error` | `TS // @ts-expect-error` | none |
| `@SuppressWarnings` | `Java @SuppressWarnings` | paren |
| `@(?:file:)?Suppress\b` | `Kotlin @Suppress` | paren |
| `//\s*nolint` | `Go //nolint` | assign |
| `(?://\|/\*)\s*NOLINT(?!END)(?:NEXTLINE\|BEGIN)?` | `C/C++ // NOLINT` | nolint |

(`\|` in the table is a plain regex `|`.)

Code extraction uses a strict grammar: a list is read only when it has exactly the plain shape below; anything else is **unreadable**. Every read is limited to `window = text[m.end():m.end() + LIST_LIMIT]`, `LIST_LIMIT = 2000`. Each grammar step is one `regex.match(window, pos)` in a loop, with no nested quantifiers.

Three results:
- `frozenset()`: the marker carries no list the tool would read (all codes).
- non-empty `frozenset[str]`: a list read in full.
- `str`: unreadable. It is the window itself. When the window is full (`len == LIST_LIMIT`) and the step in progress (gap, list or line) has not met its terminator, the result is the empty string, which means over-long.

Bracket styles. Gap before the opener: `square` (Python) `[ \t]*`; `rust` and `paren` (Java, Kotlin) `\s*`; `nolint` none. `rust`, `paren` and `nolint` share the list grammar below (`(` opener); only `rust` has the `//` comment rule. After the gap: the opener (`[` for square, `(` for paren) starts the list; a `/*` or `//` in a `paren` style is unreadable; anything else gives the empty set. A full window that is all gap is over-long. List grammar, with whitespace (newlines only in `paren`) allowed between tokens:

```
list   := [ prefix ] ( "{" items "}" | items ) [ "," reason [","] ] closer
prefix := ("value" | "names") "="          (paren only)
reason := reason = "text without quote or backslash"
items  := [ item ("," item)* [","] ]
item   := [A-Za-z0-9_.:*/+-]+  |  the same between one pair of " or '
closer := "]" or ")"
```

`prefix` and `reason` are tried before `item`. In Rust lists a `//` comment to the end of the line counts as whitespace. So a `/* */` comment, a nested bracket, an escape, a comma or space inside quotes, or any expression makes the list unreadable.

Line styles. The line is the window up to the first newline (`eslint-block`: up to the first `*/` or `--`, may span lines). A full window without that end is over-long.

| style | list | items |
|---|---|---|
| noqa | `[ \t]*:[ \t]*` then the code run `[A-Za-z]+[0-9]+(?:[ \t,]+[A-Za-z]+[0-9]+)*`; no match means blanket | `[A-Za-z0-9]+`; later text is a reason |
| nosec | cut at the first `#` or `--` | each id, at any position and behind any separator: `(?<![A-Za-z0-9_])B[0-9]+(?![A-Za-z0-9_])`; other text is a reason. Without an id: the words `[A-Za-z0-9]*_[A-Za-z0-9_]*`, without duplicates, sorted and joined with one space to **one** code, so an old marker with only names covers only an equal set of names. With neither: blanket |
| assign | a `# mypy:` marker whose match ends with `ignore-errors` is always blanket; after `(?:-error-code)?[ \t]*[:=]` (no match means blanket), cut at `#`, `//` or `--` | split on `,`, strip whitespace and quotes; a mypy item that is `OFF` in full is dropped |
| eslint, eslint-block | cut at `--` or `*/` | split on `,`, strip whitespace and quotes |
| biome | cut at `:` | split on whitespace, kept verbatim |
| none | - | always empty |

Blanket words: an item `all` (any style), `warnings` (Rust) or `*` (NOLINT) makes the set empty. An empty item list gives the empty set.

`TestCodesOfAMarker` "three steps" per form (to blanket: deny; one more code: deny; one code less: pass), blanket forms: bare `# noqa`, bare `# type: ignore`, `eslint-disable-line` with no rule, `pylint: disable=all`, `#[allow(warnings)]`. Denied cases: `# nosec B602 - trusted input` to `# nosec - trusted input`; `nosec B602` to `nosec B602, B101`; `# nosec B602 check_input() validates` to `# nosec check_input() validates`; a multi-line `/* eslint-disable` list that loses all rules or gains one on its third line; `eslint-disable-line 'a'` to no rule; `biome-ignore lint/a/b(x): r` to `biome-ignore lint: r`; `@SuppressWarnings(value = "a")` to `@SuppressWarnings("all")`; the same with `(` on the next line or behind `/* c */`; `# type: ignore[a]` to `# type: ignore` followed by a line `[a]`; a Rust list with a nested comment that gains a code; bare `# noqa` to an over-long list; `# noqa: E501` to the same, then `,`, 2000 spaces, `F401`; `@SuppressWarnings("a,b")` to `@SuppressWarnings({"a", "b"})`; 10,000 markers on one line ends under the dispatcher deadline. Also tested: `# nosec B602 - validated by check_input` to `# nosec - validated by check_input` denied; `# mypy: ignore-errors=False` to `=True` denied, and also with `, disable-error-code=misc` behind both; a new `# mypy: ignore-errors=False, disable-error-code=misc` denied; a new `# mypy: ignore-errors=False` passes, and so does adding `, ignore-errors=False` behind `disable-error-code=misc`; `#[allow (a)]` to `#[allow (a, b)]` denied; a marker moved to another line passes; of two markers with one label, one gets wider: denied with count 1. Passing cases: a `nosec B602` reason edit that names a function; a `nosec B602` reason-only edit; an unchanged `// NOLINT(build/c++11)`, `#[expect(dead_code, reason = "x",)]` and a Rust list with a `//` comment, each with the next line edited; `@SuppressWarnings(value = {"a", "b"})` to `@SuppressWarnings("a")`; reason-only edit after `--`; an unchanged unreadable marker; null `old_string`; adding `biome-ignore-end` and `NOLINTEND`. `/** @ts-ignore */` is denied.

More `nosec` rows of `TestCodesOfAMarker` (the text after the marker word; "nothing" is the bare marker):

| old | new | verdict |
|---|---|---|
| `[B602]`, ` [B602]` or ` (B602)` | nothing | deny |
| `[B602]` | `[B602, B607]` | deny |
| `[B602, B607]` | `[B602]` | pass |
| ` B602` | `[B602]` | pass |
| ` B602` | ` B602 and B607`, ` B602/B607` | deny |
| ` - B602` | nothing | deny |
| ` assert_used` | nothing | deny |
| ` assert_used` | ` assert_used, B602`, ` assert_used, try_except_pass` | deny |
| ` assert_used` | ` assert_used - reason` | pass |
| nothing | ` assert_used`, ` B602` | pass |
| ` - trusted input` | ` - validated input` | pass |
| ` check_input() validates` | ` check_args() validates` | deny (price, see Risks) |
| ` B602, assert_used` | ` assert_used` | deny (price, see Risks) |

`added_markers`, per label: cancel old and new markers with equal results one for one, except that an over-long result never equals anything. After that, every unreadable new marker is added, and unreadable old markers cover nothing. For the rest: Sort the remaining new ones widest first (empty set first, then by size, descending). Give each the narrowest remaining old marker that covers it (old set empty, or new set non-empty and a subset of the old one; an empty old set counts as widest) and remove that old marker (among equally narrow ones the first in the old text; new markers of equal width go in text order). A new marker with no partner counts as added.

`main` calls `added_markers` for Edit, each MultiEdit edit, and Write against the file on disk. Report lines are unchanged.

Tests: `TestFormsOfEachLinter` (each form; allows `# NoSec`, `# Type: ignore`), `TestCodesOfAMarker`. Marker strings are assembled with the present `marker()` helper.

### rules/coding-style.md and CHANGELOG.md

The rule file names the added tools (flake8, mypy, golangci-lint, pylint, pyright, oxlint) and Kotlin, and says that `pyproject.toml setup.cfg tox.ini tsconfig.json package.json` are not protected because they hold other settings too. It also notes that a new ruff file below a `[tool.ruff]` section is denied. CHANGELOG `[Unreleased]` `### Fixed` gets one line per capability (four).

## Data flow

Payload -> dispatcher -> check. `protect_config`: path -> two lower-case names -> pin exemption (may read parent `pyproject.toml` files) -> verdict. Markers: old and new text -> `find_markers` each -> `added_markers` -> report.

## Reuse inventory

- `hooks/_common.py` (`read_input`, `capture_main`, `allow`, `block`, `WORKING_DOC_EXTENSIONS`) and `hooks/lib/hook_flags.py` (`emit`, `is_disabled`): unchanged.
- `protect_config.only_version_pin` and `RUFF_CONFIGS`: reused for the pin exemption.
- `run_hook`, `edit`, `marker`, `write_payload` in the marker tests; `edit_payload` in `test_protect_config.py`.
- Marker or code-list parsing, path name comparison, TOML section search: nothing found, greps tried: `count_markers|diff_added|SUPPRESSION_PATTERNS|PROTECTED_BASENAMES` over hooks, rules, skills, dev, README.md. No `tomllib` (Python 3.10).

## Alternatives considered

1. Smallest diff: only add patterns and names and keep counting. It misses the widening rows (`# noqa: E501` to `# noqa`), so it fails the PRD.
2. A parser per language that strips strings and reads comments. It would avoid matches inside strings, but it is large, and Edit fragments cannot be parsed reliably.
3. **Chosen:** a pattern table with a small set of code styles and a set-cover pairing. The extra size over option 1 buys the widening check.

## Risks & edge cases

- An Edit whose `old_string` and `new_string` hold only part of a marker (the codes without the marker word) shows no marker, so a widening made that way passes. The count-based check has the same limit.
- A change of scope with equal codes (`eslint-disable-line x` to a file-wide `/* eslint-disable x */` in the same comment style, `biome-ignore` to `biome-ignore-all`) passes: the PRD compares codes only.
- Group and glob codes: narrowing `lint` to `lint/x/y`, `bugprone-*` to `bugprone-foo` or `clippy::all` to one lint is denied (false denial). Narrow mypy `ignore-<option>` forms all read as blanket, so `ignore-missing-imports` to a bare `ignore` passes.
- `nosec`, false denials (the price of reading names without a list of the bandit test names): in a marker without an id, an edit of a word with `_` in the reason (`check_input() validates` to `check_args() validates`) is denied, and so is the removal of one of two names. A change from an id to a name is denied, also when it covers less (`B101` to `assert_used`, `B602, assert_used` to `assert_used`).
- `nosec`, widenings that pass: a name added behind an id (`B602` to `B602, assert_used`); a list that keeps only an id that bandit does not know (`B602, B9999` to `B9999`), which bandit reads as all codes; an id or name behind `--`, which the PRD calls a reason but bandit reads; a bandit name without `_` (nine in bandit 1.9.4, for example `pickle`, `md5` and `eval`), which reads as a reason. Bandit reads only the last code of a list without spaces (`B602,B607`); the check reads each one.
- Greedy pairing can deny in a contrived set of overlapping code lists; it never allows more.
- A marker whose list or line runs past 2000 characters is denied even when unchanged. An unreadable marker is denied when any of the 2000 characters after it change.
- `only_version_pin` and the Write path of the marker check read the edited file whole, as they do today.
- `README.md` still says "~40" config files; it is outside this PRD's tree and belongs to PRD 00030.
- Likely next changes: more names (one set entry), more markers (one table row). A marker whose codes use a new syntax needs one more style.

## Test strategy outline

Subprocess and `run()` tests as in the present files, on Python 3.10 and 3.13. Each row of the PRD table is a named test. Link tests use `os.symlink` in a temporary directory. Gate: `python3 -m unittest discover -s hooks/tests`, then `dev/bin/release-checks`.

## Review log

- attempt 1 failed after 3 dispatches (lenient list parsing; unbounded pyproject read); this is attempt 2, with a strict list grammar.
- non-blocker (open): `TestPluginPathWithASpace` sends `{}` and reaches no check; add one denied `biome.json` Write expecting exit 2.
- non-blocker (open): a bare `@ts-ignore` at the start of a line outside a comment counts as a marker.
- question (open): a new pin-only ruff file can shadow another ruff file; the PRD looks only at pyproject.toml.
dispatch 1 (claude): cardinal-sin 0, blocker 1, non-blocker 4, question 0
- fixed: nosec reason words read as codes. Also folded in: NOLINT `/+` items, trailing comma after reason, Rust `//` comments, `ignore-errors` blanket, styles `rust`/`nolint`, group codes in Risks.
dispatch 2 (codex): cardinal-sin 0, blocker 2, non-blocker 3, question 0
- fixed: nosec reads only the leading run of ids; `ignore-errors=False` is not a marker. Also folded in: Rust space before `(`, two pairing tests.
- non-blocker (open): a `[tool.ruff]` header behind more than 4096 characters of leading space is missed.
dispatch 3 (codex): cardinal-sin 0, blocker 1, non-blocker 1, question 0
- OPEN at the ceiling, design NOT approved: `# nosec B602 check_input() validates` to `# nosec check_input() validates` passes, because any word with `_` reads as a test name.
- changed 2026-12-26 in the triage of batch 202612261116 (`deac2ac`), reviewed the same day, see dispatch 4: only `B[0-9]+` ids are codes, and a test name is a reason. It replaces the proposal below and needs no list of names. The PRD names no bandit test name, so no row of it changes.
- proposed fix, not taken: a word counts only when it is `B[0-9]+` or in a constant set of the known bandit test names; add that widening case and a reason-only function rename as tests.
- non-blocker (open): `ignore-errors=False, disable-error-code=...` on one mypy line is not matched; apply the exclusion per option.
dispatch 4 (claude, 2026-12-26, plan step 12, reads `deac2ac` only): cardinal-sin 0, blocker 2, non-blocker 3, question 0. Design NOT approved, the PRD stays in `prds/hold/`. By instruction of the owner nothing was fixed.
- The blocker of dispatch 3 is closed: `# nosec B602 check_input() validates` to `# nosec check_input() validates` is denied. The pairing is sound in a model (16,250 combinations).
- Both new blockers have one cause: a marker with a code is read as a marker for all codes, and as the old marker it then covers each wider one. The main session ran both against the parser of bandit (`_parse_nosec_comment`).
- BLOCKER A (open, older than `deac2ac`): an id in brackets or parentheses is not read. `# nosec[B602]` to `# nosec`, or to `# nosec[B602, B607]`, passes; the same with ` [B602]` and ` (B602)`. Bandit reads the id in each form, and the PRD says that names in brackets or parentheses are codes. The reviewer found the form in 7 public repos.
- BLOCKER B (open, new with `deac2ac`): `# nosec assert_used` to `# nosec`, and to `# nosec assert_used, B602`, passes. The rule before it denied both. Bandit reads `assert_used` as B101 only, and its documentation shows this form. The statement in Risks is true, but the PRD wants this edit denied.
- Limit of the evidence: the local transcripts hold no real edit of a `nosec` marker, only test data of reviews. The rating comes from the PRD text and from public use of the forms.
- Rule that closes the class, modelled against bandit, not reviewed: only a marker with no code and no possible name covers all codes. (1) Read each `B[0-9]+` between the marker and the first `#` or `--`, at any position and behind any separator. (2) Without an id, the words with `_` in that text are a set, and as an old marker this set covers only an equal set. (3) Only a marker with neither counts as "all codes". A new marker with only names is covered by an equal set or by an old marker for all codes. This needs no list of names.
- The model denies each widening of A and B and the blocker of dispatch 3, and it passes a reason edit behind an id. Its price: an edit of a function name in the reason of a marker without an id is denied, and so is a change from an id to a name (`B602, assert_used` to `assert_used`). Still passing: a name added behind an id, an unknown id (`B9999`), an id behind `--` (the PRD says so), and a name without `_`.
- non-blocker (open): ids behind another separator or word (`B602 and B607`, `B602/B607`, `- B602`) are not read, so a widening there passes. The rule above closes it.
- non-blocker (open): `B602, assert_used` to `assert_used` covers less and is denied; Risks does not name it.
- non-blocker (open): exit 2 alone does not prove that a check ran, because `python3` also exits with 2 when it cannot open the script. In the `biome.json` row of `TestPluginPathWithASpace`, also expect the text `BLOCKED: editing biome.json` on stderr.
- changed 2026-12-26 after dispatch 4, by an agent under the gates of `~/.claude/AGENTS.md`, not in the words of the owner: the rule of dispatch 4 is in the design, with its test rows and its price in Risks. It closes blockers A and B and the three non-blockers of dispatch 4. Also closed: the `biome.json` row on stderr (attempt 1), and `ignore-errors=False` read per option (dispatch 3), except for N2 below.
- Tested before it was written, in a scratch model against `_parse_nosec_comment` of bandit 1.9.4: 33 rows as wanted; in 36.9 million pairs of marker texts each widening that passes falls in a class that Risks names; the pairing is exact in 47,952 combinations.
dispatch 5 (claude): cardinal-sin 0, blocker 0, non-blocker 5, question 0
- Design APPROVED, 2026-12-26 (plan step 12). One reviewer with a fresh context read the design without this log against the PRD, and ran 88 rows in a model of its own with no mismatch. The five non-blockers are open; nothing was changed after the review.
- non-blocker (open, N1, a close call for the reviewer): a name behind an id (`B602` to `B602, assert_used`) and a name without `_` (`pickle` to nothing) pass. Risks names both, but not that they depart from the PRD sentence "A marker that covers more than before counts as new". Not a blocker by its frequency: about 200 `nosec` comments with an id in local code, none with such a name. Proposed: a constant with the bandit test names.
- non-blocker (open, N2): the `mypy` pattern skips only `ignore-errors=False` items. `ignore-errors=False, warn-unused-ignores, ignore-errors=True` and `ignore-errors=False, strict-equality, disable-error-code=misc` are denied today and pass in the design. Proposed: after an `OFF` item, skip each option without a marker word.
- non-blocker (open, N3): in the `mypy` marker, each later option behind `disable-error-code=misc` reads as a code, so adding `disallow-untyped-defs` or `ignore-errors=0` is denied. A new `ignore_errors=False` (underscore) is denied. `ignore-missing-imports` to `ignore-errors` passes, as it does today.
- non-blocker (open, N4): "newlines only in `paren`" must also name `rust`; a multi-line `#[allow(` list is readable. The test row with the `//` comment needs it. Say it for `nolint` too.
- non-blocker (open, N5): `# noqa: E501` to `# noqa: E501F401` passes, and ruff reads both codes. Proposed: an optional separator in the code run.
- changed 2026-12-27 in the triage of batch 202612262039 (`d59a122`), by an agent. Record: `reviews/202612262039-triage.md`. Reviewed 2026-12-27 with no high finding: `reviews/00029-widen-edit-guard-coverage-v1-review-3.md`. These rules replace the text above:
  - mypy: the first option decides, `#\s*mypy:\s*(?!OFF)(?:ignore|disable)`. This closes N2 by giving it up: a new `ignore-errors=False, disable-error-code=misc` passes, and so does the change of `ignore-errors=False` to it.
  - An unreadable list is its text up to the first closer (`)`, or `]` and the line end for `square`), not the 2000 characters behind the marker. An over-long list is the window itself, and it equals itself. The last sentence pair of Risks on 2000 characters no longer holds.
