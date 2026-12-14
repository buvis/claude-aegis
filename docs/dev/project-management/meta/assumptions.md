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
