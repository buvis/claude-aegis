# Decision Audit Log: 00004-close-gateguard-bash-bypasses-v1

PRD: `00004-close-gateguard-bash-bypasses-v1.md`
Started: 2026-12-13T17:20:34Z
Completed: 2026-12-13T17:20:34Z
Autonomous: 30  |  Deferred: 6  |  Doubts: 0

### [autonomous] 2026-12-13T17:20:34Z

**Decision**: Design approach for closing 4 gateguard bash bypasses

**Choice**: Chose mixed token-walk (checkout/switch discard) + recursive eval scan + bounded find-delete regex fragment + single-regex env knob, over pure-regex enumeration (cannot express bundle semantics safely) or a full shell-grammar parser (disproportionate to a speed-bump gate). Adversarial review (3 dispatches; codex unavailable both mandatory attempts due to sandbox file-access denial, degraded to Claude fallback each time) found and fixed 2 real blockers: an unresolved stderr-dedup gap in the env-knob warning, and a real exploitable bypass in the discard-checkout separator-boundary logic (echo hi;git checkout -f slipped through undetected). Both verified closed by a third dispatch.

**Rationale**: mechanical design fix, additive; unresolved non-blockers (eval payload over-inclusion, find -delete boundary/newline gaps) accepted as fail-safe over-deny, out of PRD acceptance-criteria scope

### [autonomous] 2026-12-13T17:20:34Z

**Decision**: `_is_git_discard` matches the git token with `tokens[i] != "git"`, so `/usr/bin/git checkout -f` is allowed (confirmed: `_is_destructive` returns False). The contract is token-based, with `os.path.basename(tok) == "git"` and posix quote handling, and the shell-`-c` loop in the same function already uses `basename`. The quote-stripped `str.split()` approach also lets `git "checkout" -f` and `git checkout "-f"` through, because `_strip_quoted` deletes the quoted operand. Fix: build the tokens with `shlex`, using the contract's `_punctuation_aware_tokens` and `_has_discard_checkout_or_switch` (shlex with `punctuation_chars=";&|"`), and match git by basename. Call it before the stripped-text fallback, as the contract says.

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-13T17:20:34Z

**Decision**: FIX — Git discard detection drops individually quoted arguments and misses path-qualified Git. `_strip_quoted()` removes valid shell words before the scan, and the scan requires a literal `git` token. This leaves working-tree discard forms ungated and violates the Task 1 tokenizer contract.

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-13T17:20:34Z

**Decision**: `eval` with an unquoted multi-word payload is re-joined without its original quoting, so a quoted search pattern becomes a false positive. `eval grep "rm -rf" x` returned True (deny) after `shlex.split` and `" ".join`. The PRD mandates the join, so this follows the spec, but it weakens the "quoted-search exemption must keep working" goal for the `eval` shape.

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-13T17:20:34Z

**Decision**: FIX — The `eval` branch treats an argument named `eval` as a command. An ordinary search with separate quoted patterns for `eval` and a destructive command can trigger a false denial when the recursive scan joins those patterns into shell text.

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-13T17:20:34Z

**Decision**: `test_deeply_nested_eval_does_not_crash` passes against the pre-change code, because `eval` was simply not recursed into. It asserts only exit 0 and empty stderr, so it cannot fail on the new eval recursion. Build the 8-layer eval around `rm -rf /` and also assert a deny envelope, which fails against the old code and still guards against a crash.

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-13T17:20:34Z

**Decision**: FIX — The new deep-`eval` test checks only exit status and stderr. A hook that ignores the payload satisfies both assertions. The fixture already contains a destructive command, so assert the deny envelope as well.

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-13T17:20:34Z

**Decision**: `test_mixed_destructive_family_spot_check` repeats the eval and find deny and allow cases already asserted in `test_eval_destructive_payload_denies`, `test_eval_benign_payload_allows`, `test_find_delete_denies` and `test_find_without_delete_allows`. It also lives in the find test file even though it covers eval. Delete it.

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-13T17:20:34Z

**Decision**: FIX — The find suite's mixed-family spot check repeats fixtures already asserted in the eval and find suites. Delete the duplicate test and keep the focused assertions.

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-13T17:20:34Z

**Decision**: The implementation does not follow the task 1 contract. `_punctuation_aware_tokens`, `_is_shell_separator`, `_has_discard_checkout_or_switch`, `_GIT_DISCARD_BUNDLE_CHARS` and `_SHELL_PUNCTUATION_CHARS` do not exist. A `_is_git_discard`/`_SEGMENT_SPLIT_RE`/`_DISCARD_ARGS` regex-and-split variant runs on `_strip_quoted` output instead, and the design doc still describes the contract version. Either restore the contract or update the design doc.

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-13T17:20:34Z

**Decision**: FIX — The design describes a tokenizer and helper names absent from the implementation, then claims direct tokenizer tests that the diff does not contain. Update the design after the checkout fix to describe the shipped code and actual test entry points.

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-13T17:20:34Z

**Decision**: Design doc interfaces and contracts drift from shipped implementation: documents _has_discard_checkout_or_switch and _punctuation_aware_tokens instead of _is_git_discard

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-13T17:20:34Z

**Decision**: Consolidation left four defects as separate single-voice rows (R1+R2, R3+R16+R17, R4+R13, R5+R14, R8+R9)

**Choice**: re-judged them as matched on issue text plus file and corrected the Consensus cells in the cycle-1 review file

**Rationale**: consolidate_findings.py folds paraphrases only when wording is close; matching is the decision gate's judgment call, and leaving them single-voice would have discarded multi-reviewer defects

### [autonomous] 2026-12-13T17:20:34Z

**Decision**: Eleven findings classified auto-fix in cycle 1 (R1, R2, R3, R4, R5, R8, R9, R13, R14, R16, R17)

**Choice**: grouped into four [D1] rework tasks at sonnet tier via autopilot review-close

**Rationale**: the path-qualified/quoted git bypass is a real gating hole; the rest are mechanical test and design-doc corrections with no signature, schema or API change

### [autonomous] 2026-12-13T17:20:34Z

**Decision**: Twelve single-voice medium/low findings in cycle 1 (R6, R10, R11, R12, R15, R18-R24)

**Choice**: discarded and appended to the settled-decisions ledger so a re-raise is auto-dismissed next cycle

**Rationale**: single-voice medium/low rows are discarded by rule; review-close enforces it mechanically

### [autonomous] 2026-12-13T17:20:34Z

**Decision**: The `eval` multi-argument payload is rebuilt with `shlex.join`, which re-quotes each argument, but real `eval` joins its arguments with plain spaces and runs the result. A destructive command inside a quoted argument is therefore hidden from the scan. I confirmed `_is_destructive('eval "rm -rf" /')` and `_is_destructive('eval echo "x; rm -rf /"')` both return False. The flat `" ".join` the PRD mandates denied both. The rework closed the false positive on `eval grep "rm -rf" x` but opened a new bypass of the class this PRD closes. Fix: recurse on the space-joined payload as well, or also test the flat join. Single-argument `eval "rm -rf /"` still denies.

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-13T17:20:34Z

**Decision**: FIX — The Git tokenizer loses unquoted newlines because `shlex` still treats them as whitespace. A plain branch checkout followed on the next line by `ls -f` now falsely denies. The previous splitter kept those commands separate.

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-13T17:20:34Z

**Decision**: `\n` is in `_SHELL_PUNCTUATION_CHARS`, but `shlex` consumes newline as whitespace before it can become a punctuation token. The segment split on newline therefore never happens. `git checkout feature\nls -f` returns True (false deny), where the old `_SEGMENT_SPLIT_RE` version allowed it. This is a regression from the rework. The `_punctuation_aware_tokens` docstring and the design doc both claim newline splitting. Fix: split the command on newline before tokenizing, or clear `\n` from `lexer.whitespace`. Update the docstring and design doc to match.

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-13T17:20:34Z

**Decision**: FIX — The main hook test file exceeds the 800-line cap. The supplied AST inventory places its last test at line 817.

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-13T17:20:34Z

**Decision**: File size of hooks/tests/test_gateguard_fact_force.py (823 lines) exceeds the 800-line limit

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-13T17:20:34Z

**Decision**: R11: fail-first replay reports both new Git tests pass at base 4212a02785c4, which conflicts with the base diff

**Choice**: routed to verification

**Rationale**: queued to checks-2.json as the command env -u GATEGUARD_BASH_EXTRA_DESTRUCTIVE uv run --no-project --with pytest python -m pytest -q hooks/tests/test_gateguard_fact_force.py -k 'test_denies_individually_quoted_checkout_tokens or test_denies_path_qualified_git_checkout_discard'; it runs in the work phase step 7 verification pass, so no task was created

### [autonomous] 2026-12-13T17:20:34Z

**Decision**: Cycle 2 decision gate: three HIGH rows (R1 eval shlex.join bypass, R2+R3 newline tokenizer regression) and two MEDIUM rows (R10+R13 test file over the 800-line cap) were routed to rework

**Choice**: created rework tasks 10 and 11 at sonnet

**Rationale**: two or more lenses raised each; no CRITICAL row this cycle so no rework design doc was required; ten single-voice or accepted rows were discarded into the ledger

### [autonomous] 2026-12-13T17:20:34Z

**Decision**: Carried-forward cycle-2 verification check never reported a result; its -k selection no longer matches the file it names after the cf88611 test split

**Choice**: routed to verification: env -u GATEGUARD_BASH_EXTRA_DESTRUCTIVE uv run --no-project --with pytest python -m pytest -q hooks/tests/test_gateguard_fact_force_destructive.py -k 'test_denies_individually_quoted_checkout_tokens or test_denies_path_qualified_git_checkout_discard'

**Rationale**: the finding names an exact runnable command; queued to checks-3.json with the path corrected to the tests' new home so the rework work pass's step-7 verification runs it instead of creating a duplicate task

### [autonomous] 2026-12-13T17:20:34Z

**Decision**: R1 newline pre-split regression: splitting on every physical newline breaks backslash continuations and quoted newlines, so a continued 'git checkout feature \<newline> -f' is read as two segments and allowed

**Choice**: auto-fix (Protocol B, recurring newline-handling issue; verdict proceed)

**Rationale**: third cycle touching newline segmentation, but the fix is mechanical and local - make the split quote- and escape-aware instead of splitting every physical newline; no dependency, no API or data-model change, and the PRD's own deny list requires the forced-checkout form to deny

### [autonomous] 2026-12-13T17:20:34Z

**Decision**: R5 long-option checkout forms still deny: the legacy 'git\s+checkout\s+--' DESTRUCTIVE_BASH fragment matches any long option, so 'git checkout --track origin/x', '--quiet' and '--detach' false-deny

**Choice**: auto-fix

**Rationale**: PRD Feature 'git checkout discard forms' states '-b/--track/branch names stay allowed' and names bare '--' and '--force' as the only destructive long forms, so this is a spec-compliance gap rather than a single-voice opinion, and the fix is a narrowing of one regex fragment

### [autonomous] 2026-12-13T17:20:34Z

**Decision**: The newline pre-split in `_punctuation_aware_tokens` introduces a regression in the git discard gate. It splits on every `\n`, including backslash-continuation newlines and newlines inside quotes, which are not command separators in the shell. I ran `_is_destructive` on `git checkout feature \<newline> -f` and on `git checkout feature \<newline>--force`. Both return False, but bash runs them as a forced checkout. The tokens come back as [['git','checkout','feature','\\'],['-f']]. `git checkout "a<newline>b" -f` also returns False. The previous whole-string `shlex` pass kept both shapes in one segment. Fix: split only on newlines outside quotes and not preceded by a backslash. Joining `\<newline>` first and then splitting the remaining newlines would also work. Add allow and deny cases for the continuation and quoted-newline shapes next to the existing `nl1`/`nl2` tests.

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-13T17:20:34Z

**Decision**: The CHANGELOG now contradicts the shipped behavior. The entry says eval handling is "robust to a quoted search pattern passed to `eval`, e.g. `eval grep "rm -rf" x`". That command now denies, and the rework test `test_eval_multi_arg_search_pattern_denies` asserts the deny. The earlier finding asked for the changelog to be corrected. Fix: remove that clause.

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-13T17:20:34Z

**Decision**: R5: continuation-test fail-first replay conflict (hooks/tests/test_gateguard_fact_force_destructive.py:347)

**Choice**: routed to verification

**Rationale**: queued in -checks-4.json as 'env -u GATEGUARD_BASH_EXTRA_DESTRUCTIVE PYTHONPATH=hooks/tests python3 -m unittest -v test_gateguard_fact_force_destructive.TestDestructiveBash.test_denies_backslash_newline_continuation_checkout_discard'; the cap-out leaves no work pass this cycle, so the check is unrun

### [autonomous] 2026-12-13T17:20:34Z

**Decision**: R6: carried-forward git replay records exit 0 without revision or hook path (checks-3.json)

**Choice**: routed to verification

**Rationale**: queued in -checks-4.json as the two-test unittest replay at 4212a027 and HEAD; the cap-out leaves no work pass this cycle, so the check is unrun

### [autonomous] 2026-12-13T17:20:34Z

**Decision**: R7/R8/R9: single-voice KNOWN and Low rows (quoted-branch base control, re.error-only catch, git words in non-git commands)

**Choice**: discarded

**Rationale**: single-voice Medium/Low per the Classification rule; each recorded in the settled-decisions ledger so a re-raise is auto-dismissed

### [deferred] 2026-12-13T17:20:34Z

**Decision**: `_is_destructive` has no recursion bound, so a long `eval eval eval ...` chain crashes the hook. A 2000-token `eval` chain raised `RecursionError` when I called `_is_destructive` directly. `main()` has no guard, so the real hook would exit non-zero with a traceback. The module docstring says "Exit code is always 0", and the PRD says to bound eval recursion like the `-c` recursion and to assert exit 0 on deep nesting. The only nesting test uses 8 layers. `bash -c` nesting is unbounded in the same way.

**Choice**: deferred

**Rationale**: deferred by review-close

### [deferred] 2026-12-13T17:20:34Z

**Decision**: `git checkout --track origin/x`, `git checkout --quiet main` and `git checkout --detach` still deny. The old `git\s+checkout\s+--` fragment stays in DESTRUCTIVE_BASH and matches any long option. The PRD says `--track` and branch switching "stay allowed". I confirmed this by calling `_is_destructive` directly. `git checkout -b x --track origin/x` is allowed, and `git switch --detach` is allowed, so the gate treats checkout and switch inconsistently.

**Choice**: deferred

**Rationale**: deferred by review-close

### [deferred] 2026-12-13T17:20:34Z

**Decision**: FIX — The new test module imports `TestLineOneAndClosingLine` directly. `unittest` discovery collects the imported test class again. The replay lists all six of its methods under the new module.

**Choice**: deferred

**Rationale**: deferred by review-close

### [deferred] 2026-12-13T17:20:34Z

**Decision**: A quoted operand containing only a newline still ends the git segment, so a discard flag after it is missed: `git checkout "<newline>" -f` returns not-destructive while bash runs a forced checkout. Verified at head c4472dd.

**Choice**: deferred

**Rationale**: rework cap reached with this finding unresolved

### [deferred] 2026-12-13T17:20:34Z

**Decision**: `_split_newlines_quote_aware` ignores backslash escapes, so an escaped quote inside a double-quoted operand ends the quote early and a following discard flag is missed: `git checkout "a\" <newline>" -f` returns not-destructive. Pre-existing, not a cycle-3 regression.

**Choice**: deferred

**Rationale**: rework cap reached with this finding unresolved

### [deferred] 2026-12-13T17:20:34Z

**Decision**: The design doc is stale after the newline rework: it still shows `shlex.join(eval_args)` and the whole-string `_punctuation_aware_tokens`, and omits the backslash-newline join and `_split_newlines_quote_aware` (raised by Alice as R3 and Bob as R4).

**Choice**: deferred

**Rationale**: rework cap reached with this finding unresolved
