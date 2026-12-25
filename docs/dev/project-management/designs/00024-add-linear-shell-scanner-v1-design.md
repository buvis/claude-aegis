# Design: one linear shell scanner (PRD 00024)

## Architecture fit

`hooks/shell_parse.py` is the shared parsing layer of the PreToolUse checks. The scanner and coarse reader live in the new module `hooks/shell_scan.py`; `shell_parse.py` re-exports the public names, beside `split_segments` and `tokenize`. No check module changes, so no verdict changes. PRDs 00025-00028 move the checks to it later. Stdlib only; the tested floor is 3.10 and the file must import on 3.9.

## Module placement

Edits:
- `hooks/shell_parse.py`: re-export of `Redirect`, `Command`, `scan_commands`; one-line change in `split_segments`; module docstring names the third reader. Stays below 800 lines.
- `hooks/tests/test_shell_parse.py`: one timing test for `split_segments`.
- `.github/workflows/test.yml`: job `python-3-9`.
- `CHANGELOG.md`: one `Fixed` line under `[Unreleased]`, for the `split_segments` change only.

New:
- `hooks/shell_scan.py`: `Redirect`, `Command`, `scan_commands`, private scanner and coarse reader.
- `hooks/tests/test_shell_scan*.py`: `TestScanWords`, `TestScanSeparators`, `TestScanRedirects`, `TestScanSubstitutions`, `TestNotParsed`, `TestScanAgreesWithBash`, `TestScanAgreesWithShlex`, `TestScanIsLinear` (all `unittest.TestCase`).

## Interfaces & contracts

```python
class Redirect(NamedTuple):
    operator: str
    target: str


class Command(NamedTuple):
    operator: str
    keywords: tuple[str, ...]
    words: tuple[str, ...]
    quoted: tuple[bool, ...]
    redirects: tuple[Redirect, ...]
    parent: int | None
    previous: int | None
    coarse: bool


@functools.lru_cache(maxsize=128)
def scan_commands(command: str) -> tuple[Command, ...]: ...
```

Private: `class _Unparsed(Exception)`, `class _Scanner`, `def _coarse_commands(command: str) -> tuple[Command, ...]`, `_MAX_DEPTH = 64`. `scan_commands` returns the scanner's result and, on `_Unparsed`, `_coarse_commands(command)`. `scan_commands("")` returns `()`.

### Field rules

- `operator`: `""`, `;`, `&`, `|`, `&&`, `||`, `;;`, `(`, `)`, `{`, `$(`, `` ` ``, `<(`, `>(`, `"\n"`. `|&` is stored as `|`. When several separators stand before a command, the last one wins, except that a newline never replaces another one (`a |\nb` gives `|`). The first command of a substitution has the opener as operator.
- `{` as a keyword also sets the operator of its command to `{`. `}` is a keyword only.
- `keywords`: `if then elif else fi do done while until esac ! { }`, only when unquoted and the command has no word and no redirect yet. A command with keywords only (`fi`, `}`) is returned.
- `for`, `select`, `case` are ordinary words; they are not in `keywords`.
- `previous`: set only when `operator == "|"`: the index of the last command finished at the same substitution level; else `None`.
- `parent`: index of the command that holds the substitution; `None` at top level.
- Order: a command takes its index when its first token starts (word, keyword or redirect). A substitution inside it takes a later index. So no returned command is ever empty and no index needs remapping.
- `quoted[i]`: true when any part of word i came from `'...'`, `"..."`, `$'...'` or a backslash escape. Quotes inside a substitution's raw text do not count. A keyword or `[[`, `]]`, `case`, `in`, `esac` counts only when `quoted` is false.

### Lexing rules (unquoted, at command level)

- Blank is space or tab only. `\r` is part of a word.
- Operators, longest first: `<(` `>(` (substitutions, checked before redirects); `&>>` `<<-` `<<<` `&>` `>>` `>|` `<>` `>&` `<&` `<<` `>` `<` (redirects); `&&` `||` `;;` `|&` `;` `&` `|` newline (separators). `;&` and `;;&` raise `_Unparsed`.
- A redirect drops the current word when that word is unquoted digits and touches the operator. The target is the next word, quotes removed. No word before the next separator gives target `""`.
- `\x` gives `x`; `\` + newline is removed and does not mark quoted; a lone `\` at the end of the text stays.
- `'...'` literal. `"..."`: backslash escapes only `$` `` ` `` `"` `\` newline; `$(`, backtick, `$((`, `${` are read inside it.
- `$'...'`: decode `\n \t \r \\ \' \" \a \b \e \f \v`, `\xHH` (1-2 hex), `\uHHHH` (1-4), `\UHHHHHHHH` (1-8), `\ooo` (1-3 octal). Any other escape, and a code point above 0x10FFFF, stays as written. `$"` raises `_Unparsed`.
- `#` begins a comment only when no word is in progress; it ends before the newline.
- `$name`, `${...}`, `$((...))` and substitution text stay in the word as written.
- `${...}`: match braces with a counter for nested `${`, skipping backslash pairs. A `'`, `"`, backtick, `$(`, `<(` or `>(` inside raises `_Unparsed`. `${` followed by a blank, newline or `|` (bash 5.3 command substitution) raises `_Unparsed`.
- An unquoted or double-quoted `$[` raises `_Unparsed`. So does `<<` that touches a word in progress holding an unquoted `[` (array subscript).
- After `$`, any `\`+newline pairs are skipped before the test for `(` or `{`, both outside and inside `"..."`.
- Every recursive entry (`$(`, `<(`, `>(`, backtick, `$((` inside arithmetic or quotes, `"..."` inside arithmetic, here-document body) counts toward `_MAX_DEPTH`; no input raises `RecursionError`.
- `(`: when the command has no word and no redirect, `((` starts an arithmetic word, and a single `(` ends the pending command (which may hold keywords only) and opens a subshell. Otherwise (touches a word, or follows words) raise `_Unparsed`. `)` closes the innermost subshell or substitution; if there is none raise `_Unparsed`. A redirect after `)` belongs to a new command with operator `)`.
- Arithmetic (`((...))` command and `$((...))`): count parens. Bash expands arithmetic text as if double-quoted, so `$(...)`, backticks and `${` are read inside both `"..."` and `'...'` there; quotes only hide parens from the count. `<<` has no meaning. The closing must be `))` at depth 0, else `_Unparsed` (no retry as a subshell). The `((...))` word has `quoted` false.
- Substitutions: `$(`, `<(`, `>(` recurse; the word gets `text[start:end]`. Backticks: find the next unescaped backtick, remove the backslash before `` ` ``, `\`, `$` (and also before `"` when the backtick opened inside `"..."`; not in here-document bodies), scan that body with a sub-scanner that shares the command list and the depth. Depth 64 is parsed, 65 raises `_Unparsed`.
- `[[`: when it is the unquoted command word, until the word `]]` the characters `<` `>` `&&` `||` are words (each its own word) and newlines are blanks. `(`, `)`, `;`, `&`, single `|` raise `_Unparsed`. No `]]` before the end of the level raises `_Unparsed`.
- `case`: when the words are `case X in` (unquoted `case` and `in`; newlines between `X` and `in` are skipped), the command ends after `in` and the level enters pattern state. Pattern state: skip blanks, newlines and comments; an unquoted `esac` as the next word ends the case and is read as a keyword; otherwise read words, `|` and one optional leading `(` up to `)`. Pattern words give no command; substitutions in them give commands with `parent` of the enclosing level (`None` at top). After `)` commands follow; the first one has operator `)`. `;;` returns to pattern state. `case` states nest per level. The keyword `esac` in command state also closes the innermost case. A case still open at the end of its level raises `_Unparsed`.
- The unquoted command words `coproc` and `function` raise `_Unparsed`.
- A substitution or quote open at the end of the text raises `_Unparsed`. An unclosed subshell or `{` does not.

### Here-documents

- For `<<` and `<<-` the next word is the delimiter; `quoted` = any part quoted. An empty, missing delimiter word raises `_Unparsed`.
- The pending list belongs to one substitution level. Newlines inside arithmetic do not start a body; newlines inside `[[`, in `case` pattern state and between `case X` and `in` do.
- Unquoted delimiter: a line ending in an odd number of backslashes is joined with the next (backslash and newline removed), for the end-line compare and for the body scan.
- Inside a substitution level, a body line that starts with the delimiter followed by `)` raises `_Unparsed`.
- Pending here-documents are read in order at the next unquoted newline, before that newline is processed as a separator for the following text. Read line by line with `str.find("\n", pos)`; `<<-` strips leading tabs from each line before the compare and in the body. The redirect's `target` is the body, each line with its `"\n"`; `operator` stays `<<` or `<<-`. No end line: the body is the rest of the text. No newline at all: `""`.
- Unquoted delimiter: a sub-scanner reads the body for `$(`, backticks, `$((` and `${` only (quotes are literal, backslash skips the next character); nested commands get `parent` = owner command, operator `$(` or `` ` ``.
- A here-document still pending when the `$(`/`<(`/`>(`/backtick level that opened it closes raises `_Unparsed`.

### Coarse reading

`_coarse_commands`: first join a physical line to the next only when it ends in an odd run of backslashes (delete the last one and the newline), and never after a possible comment `#`; then replace every `'`, `"` and `\` with a space; split into pieces and separators with one `re.finditer` pattern whose first alternatives are the redirect operators `&>>|&>|>&|<&|>\||<>|>>|<<-|<<<|<<|>|<` (kept in the piece), followed by the separators `&&|\|\||\$\(|[;|&()`\n]`, so `2>&1` and `&>` never split a command; in each piece tokenize with one pattern that matches a redirect operator or a run of characters that are not blank, `<` or `>`. A redirect operator takes the next non-operator token as target (`""` if none); an all-digit token that touches the operator on the left is dropped. Leading keyword tokens move to `keywords`. Pieces with nothing are not returned. `operator` follows the newline rule above (and `{` rule). `previous` is the index of the last returned command when `operator == "|"`, `parent` None, `quoted` all False, `coarse` True.

An operator split by a `\`+newline, and `for NAME do` / `select NAME do`, are read by the coarse reading; for the loops it ends the command before `do`. The coarse reading can lose arguments.

### split_segments

`command[: m.start()].endswith((">", "<"))` becomes `command.endswith((">", "<"), 0, m.start())`.

### CI job

```yaml
  python-3-9:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.9"
      - run: python -c "import sys, importlib; sys.path.insert(0, 'hooks'); import dispatch, nag_sweep_fix; [importlib.import_module(n) for names in dispatch.ROUTES.values() for n in names]"
      - run: python -m unittest discover -s hooks/tests -p "test_dispatch.py"
```

## Data flow

`command str` -> `scan_commands` (cache) -> `_Scanner`: one cursor; compiled patterns consume a run of ordinary characters or jump to the next special one; a mutable builder per open command (lists of word parts, words, flags, redirects); one frame per substitution level (parent index, pending builder, pending separator, last finished index, subshell/case stack). At the end builders are frozen into `Command` tuples. `_Unparsed` anywhere discards the builders and runs `_coarse_commands` on the original text.

## Reuse inventory

- `SEPARATORS`, `_QUOTED_RE`, `_SEGMENT_RE` (`hooks/shell_parse.py`): not reused; they model no escapes, comments or here-documents, and changing them would change verdicts.
- `tokenize` / `shlex.split`: not reused (quadratic on one large argument); used only as the test oracle.
- `functools.lru_cache`, `typing.NamedTuple`, `str.translate`: stdlib, used.
- Existing scanner: nothing found, greps tried: `rg "shlex|split_segments|scan_commands|shell_parse" hooks dev .github`; the only other lexer is the `shlex.shlex` punctuation lexer in `hooks/gateguard_fact_force.py`, which has the same quadratic cost.

## Alternatives considered

1. Smallest diff: `shlex.shlex(punctuation_chars=True)` plus a here-document pre-pass. Rejected: quadratic on one large argument (the measured defect), and no substitutions or parents.
2. A grammar library (`bashlex`). Rejected: hooks are stdlib only.
3. **Chosen:** hand-written single-cursor scanner with compiled jump patterns and a coarse fallback. It costs ~450 lines and buys linear time, nesting and redirect records.

## Risks & edge cases

- A misread text: no check uses the scanner yet; bash and `shlex` comparison tests cover it.
- Speed in CPython: `;`, `>`, `$(a) ` shapes create one iteration per 1-5 characters (up to 300k). Keep per-token work small: no slicing of the remaining text, no tuple concatenation in loops, join word parts once.
- Recursion: bounded by depth 64 (about 4 frames per level); subshell nesting is an explicit stack.
- Known differences from bash, accepted: an operator split by a line continuation (`&\<newline>&`), `for ((;;))` and `if(a)` take the coarse reading.
- Likely next changes (00025-00028): guards read `words` and `redirects`; the gateguard needs `-c` payloads, which callers handle by calling `scan_commands` again on the word (cached). The record shape boxes in source offsets: no field gives the command's position in the text; a later need adds a field at the end of `Command`.

## Test strategy outline

- Per-class cases as listed in the PRD's phase acceptance lines.
- `TestScanAgreesWithBash`: functions `a`, `b`, `c`, `n` append name and NUL-separated arguments to a file in a `tempfile.TemporaryDirectory`; process substitutions are asynchronous, so texts wait for them (e.g. read their output through `< <(...)`). Compare multisets; at least 30 texts; `skipUnless(shutil.which("bash"))`; skip `|&`/`&>>` rows when `BASH_VERSINFO[0] < 4`. Run bash with `cwd` set to the temporary directory.
- Required bash-table rows (assert the call also appears in the coarse result when the text raises): `echo $(( "$(a; echo 1)" + 1 ))`, `(( '$(a; echo 1)' ))`, a backtick pair with `\"it's\"` inside double quotes around a call of `a`, `echo $[1<<2]` + newline + `a`, `x[1<<2]=3` + newline + `a`, `echo ${ a; }`, a here-document whose end line is split by a continuation, `echo $(cat <<E` / `hi` / `E)` / `a`, `echo "$\` + newline + `(a)"`. `TestNotParsed` also holds `x=(1); git push 2>&1 --force` and the continuation form; each gives one command with `--force` after `push`.
- Comparison rule: a bash call and a scanner command compare by name and all arguments only when every argument word is literal (holds no `$`, backtick, `<(` or `>(` as raw text). A call whose words hold expansion text compares by name and count only, because bash passes expanded arguments and the scanner keeps the source text. Each row is marked with which rule it uses.
- Version gates on rows: `|&` and `&>>` need bash 4 or later; the `${ a; }` row needs bash 5.3 or later for the bash execution. The scanner assertions of a skipped row still run on every version.
- `TestScanAgreesWithShlex`: literal list of at least 40 commands from present tests.
- `TestScanIsLinear`: 300 KB per shape under 1 s; call `scan_commands.cache_clear()` first.
- `split_segments`: 1 MB of `& ` under 1 s.
- Gate: `dev/bin/release-checks`; CI job commands with `uv run --no-project --python 3.9`.

## Review log

PRD deviations adopted here (PRD not edited): `\"` is also unescaped in backticks within double quotes; the coarse reading joins continuations and does not split at the `&` of a redirect. Both make the scanner find more, never less.

- non-blocker N1: `[[`/`case` after a preceding assignment or redirect; `for x do ...` without `in` puts the body in `for` words. Prefer raising `_Unparsed` for `for NAME do`.
- non-blocker N2: `time` is not a prefix for keywords; limit for PRD 00025.
- non-blocker N3: `$'...'` should truncate at NUL and mask octal to 8 bits.
- non-blocker N4: digits before `&>`/`&>>` are an argument in bash.
- non-blocker N5: `| {` / `| (` loses `previous`; limit for PRD 00025.
- non-blocker N7: `parent` of a `case` pattern substitution could be the `case` command.
- question Q3: a first command after comment lines should keep operator `""`.
- question Q4: `<<(` and `<(` inside `[[` may raise.

dispatch 1 (claude): cardinal-sin 0, blocker 7, non-blocker 8, question 4

- non-blocker C3: consume the pending here-document list by iteration then clear (no pop from the front).
- non-blocker C4: consumers read `Command` by attribute, never by unpacking, so a later field does not break them.
- non-blocker C5: the bash trace records an argument count per call and uses one file per call.
- question C6: operator precedence: a substitution opener or `{` replaces an earlier separator; a newline replaces nothing.
- question C7: an empty result means no command; consumers treat every empty tuple the same.
- question C8: an unterminated here-document body is the remaining text as written; no newline is added.
- dispatch 2 note: codex declined to write guard-bypass inputs; it reviewed contracts, complexity and tests only.

dispatch 2 (codex): cardinal-sin 0, blocker 2, non-blocker 3, question 3

- non-blocker C9: "name and count only" means the number of calls per command name; argument counts are not compared for expanded calls.

dispatch 3 (codex): cardinal-sin 0, blocker 0, non-blocker 1, question 0
