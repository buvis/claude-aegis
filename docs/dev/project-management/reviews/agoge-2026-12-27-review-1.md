# Review of the repairs of the QA report of 2026-12-27

Range: `git diff cbbd391..a71c56f` (7 commits). Report: `audit-results/agoge-2026-12-27.md`. Plan: step 18 of `plans/next-master.md`.
Date: 2026-12-27. The session that wrote the repairs did not write this review.

## Verdict

**No critical or high finding.** Three medium findings. Two are repaired, and one is older than the range and is now documented. Step 19 (push) can run.

## Method

- The skill `code-review` at level high read the range in its own context. It reported two findings (R1 and R2).
- The reviewing session read the range itself and found R3.
- Each finding was replayed through the real `hooks/dispatch.py` of v0.5.0, `cbbd391` and `a71c56f`: 242 commands written by hand.
- A generator made about 18,000 unreadable commands for which the correct verdict is known. The three versions judged each one, with the `run` function of each check.
- The tests of `a71c56f` ran on the hooks of `cbbd391`: 58 failures, in each group of tests that the repairs added for a hook or a document. So the tests detect the old faults.
- No Claude Code host ran the hooks. GitHub, Linux and Intel macOS were not run.

## The repairs of step 17

| QA finding | Repair | Result of this review |
|---|---|---|
| 1, CI command | `091c149` | Correct. The command stops with 4 import errors at `cbbd391` and passes now. |
| 2, cut git call | `6ccfdb3` | Correct. See the table below. R3 is a gap beside it. |
| 3, reads that were denied | `0ef5ab7` | Correct for reads. It lost some writes: R1 and R2. |
| 5, new linter config | `ef00da4`, `a71c56f` | Correct. Both new first steps work: a `target-version` in `pyproject.toml` passes the hooks. |
| 8, Monitor calls | `ae61d25` | Correct. Both tools are blocked with the value `(`. |
| 9 and 10, release notes | `3cca2e9`, `0ef5ab7` | Correct. Each changed line was replayed against v0.5.0. |

Verdicts on the generated commands. "Missed" is a real case that passes. "False" is a harmless command that is denied.

| Check | Real cases | v0.5.0 missed / false | `cbbd391` missed / false | `a71c56f` missed / false | After this review |
|---|---|---|---|---|---|
| Redirect into the two folders | 5112 | 576 / 44 | 0 / 2196 | 377 / 0 | 109 / 0 |
| Destructive git or `rm -rf` | 3950 | 2867 / 0 | 2096 / 0 | 411 / 0 | 411 / 0 |
| Bad commit | 1556 | 1094 / 0 | 1123 / 0 | 227 / 0 | 227 / 0 |

The generator uses difficult folder names much more often than an agent does, so the numbers compare versions. They are not a rate for daily work. A `git push origin +master` also asks for facts; the generator did not count it as destructive, and it is left out of "false".

## Findings

All three need a command that the hooks cannot read exactly, such as one with an array or a function.

| # | Severity | Finding | v0.5.0 / `cbbd391` / `a71c56f` | Disposition |
|---|---|---|---|---|
| R1 | 🟡 | The redirect check stops at a substitution with more than one nested level: `a=(1); ls \| tee "$(dirname "$(dirname "$(pwd)")")/docs/dev/tmp/y"` (`hooks/block_working_document_redirects.py`, `_WORD_PART`). The same target behind `>` passes too | denied / denied / passes (behind `>`: passes / denied / passes) | Repaired in `a9e8095`, up to four levels |
| R2 | 🟡 | The redirect check stops at a parenthesis in a folder name: `a=(1); echo x > "/data/Notes(old)/docs/dev/tmp/y"`, and `tee "/data/Notes (old)/docs/dev/tmp/y"` | denied / denied / passes | Repaired in `bd5f5b9` |
| R3 | 🟡 | A git option value that is quoted in part or holds a quoted blank hides the subcommand: `a=(1); git -c user.name="A B" commit -m "Bad"`, `a=(1); git --git-dir="$ROOT"/.git reset --hard`. The range did not cause it | denied / passes / passes | Not repaired, documented in `332d73e` |

R1 and R2: each new test row failed before its repair. The worst hostile text of 300 KB takes the same time as before (3.5 s on Python 3.10, load 5 to 10), and v0.5.0 reaches its 4 s limit on such text.

R3: a repair must follow quotes in the coarse reader, which each Bash guard uses. That is not small, and a wrong quote there can hide a command from all guards. Review 1 of PRD 00027 (R2) names the same cause. The changelog and `rules/development-workflow.md` promised more than the code does, so both now name the limit, and a test row pins it.

`bd5f5b9` has no changelog line: v0.5.0 denies these commands too, so a user sees no change.

## Dropped

- A quoted blank, `&` or `;` before the folder behind `>` (`> "/data/my notes/docs/dev/tmp/y"`) passes. The minutes accept the blank, and v0.5.0 passes all three.
- `tee "$(echo ")")/docs/dev/tmp/y"` passes, and v0.5.0 denies it. Nobody writes a lone parenthesis there.
- `x="git $(b)" cat notes.txt` passes prefer-tools, and v0.5.0 denies it. It needs the word `git` in an assignment before the reader.
- A git call with more than 10 words before the substitution, with a blank behind it (`"$(pwd)/my dir"`) or with a `case` inside it is not read on. v0.5.0 passes `reset --hard` there too.
- Text that only names `git -C $(pwd) reset --hard` in quotes now asks for facts in an unreadable command. The same text without the substitution asked before.
- 300 KB of repeated `` git `a` `` take 3.4 s on Python 3.10, against 1.8 s at `cbbd391`. The time grows linearly, and v0.5.0 blocks such a command after 4 s.
- An empty new `ruff.toml` gets the text about `target-version`.

## Checks at `332d73e`

| Check | Result |
|---|---|
| Pytest command of `.github/workflows/test.yml`, Python 3.10.22 | 1485 passed, coverage 97.13% |
| The same command, Python 3.13.18 | 1485 passed, coverage 97.13% |
| `dev/bin/release-checks` (Python 3.15) | 1485 tests, OK |
| Both commands of the job `python-3-9`, Python 3.9.6 | import OK, 56 tests, OK |

The load of the machine was about 10. The commands ran through `uv run --no-project --with pytest --with pytest-cov`, not `pip install`.
