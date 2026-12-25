# Decision Audit Log: 00024-add-linear-shell-scanner-v1

PRD: `00024-add-linear-shell-scanner-v1.md`
Started: 2026-12-25T13:13:55Z
Completed: 2026-12-25T13:13:55Z
Autonomous: 20  |  Deferred: 3  |  Doubts: 0

### [autonomous] 2026-12-25T13:13:55Z

**Decision**: PRD 00024 design approach

**Choice**: hand-written single-cursor scanner with coarse fallback; unescape quotes in backticks inside double quotes; coarse reading joins continuations and keeps redirect ampersands

**Rationale**: the PRD rules as written would hide or split commands that bash runs; open non-blockers are in the design Review log

### [autonomous] 2026-12-25T13:13:55Z

**Decision**: shell_parse.py would exceed 800 lines with redirects and coarse reading

**Choice**: move scanner to hooks/shell_scan.py, re-export from shell_parse

**Rationale**: file size limit; public names unchanged

### [autonomous] 2026-12-25T13:13:55Z

**Decision**: Task 6: 12 commands where shlex.split disagrees with the scanner

**Choice**: bash quoting rules win over shlex; scanner unchanged, the 12 rows are pinned with bash words in SHLEX_IS_WRONG

### [autonomous] 2026-12-25T13:13:55Z

**Decision**: A line continuation (backslash-newline) inside a multi-character token hides commands, with `coarse` false. `cat <<\<NL>-E<NL>body<NL>E<NL>rm -rf y` is read as `<<` with delimiter `-E`, so `rm` lands in the here-document body; bash reads `<<-E` and runs the next command. `a <\<NL><<E<NL>b x` hides `b x` in the same way. `$\<NL>'b' x` gives the word `$b`, bash runs `b`; `echo $\<NL>'\''; rm -rf y #'` gives one `echo` command and no `rm`. `(\<NL>(x<<E))<NL>rm -rf y<NL>E` also swallows `rm`. Fix: skip continuations before the quote test after `$`, and raise `_Unparsed` when a continuation splits an operator. The design accepts split operators only because it assumed that they over-read.

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-25T13:13:55Z

**Decision**: The coarse reading deletes every backslash-newline, also where bash sees no continuation, so a command disappears into the previous one. `x=(1); echo a\\<NL>rm -rf y` gives the words `echo a rm -rf y`, and `x=(1) # note \<NL>rm -rf y` gives `# note rm -rf y`. Bash runs the second line in both cases. The PRD says to split at newline. Fix: keep the joined reading for a real continuation, but never lose the command that starts on the next line (join only after an odd number of backslashes, and do not join away a line after a comment). `test_continuations_are_deleted_whatever_the_number_of_backslashes` pins the wrong behavior and must change with the fix.

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-25T13:13:55Z

**Decision**: `for x do rm -rf "$x"; done` (also `select`) is valid bash, but `do rm -rf $x` becomes arguments of the `for` command, parsed and not coarse, so the command of the loop body is hidden. Design review note N1 asked for `_Unparsed` on `for NAME do`. Fix: raise `_Unparsed` when the third word of a `for` or `select` command is an unquoted `do`, and add a test.

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-25T13:13:55Z

**Decision**: `_read_body` builds `document.delimiter + ")"` for every nested body line, so the run time is quadratic when the delimiter length and the line count grow together (measured: 300 KB 0.15 s, 600 KB 0.65 s, 1.8 MB 4.8 s). It contradicts the linear requirement. Compute the text once before the loop and add this shape to `TestScanIsLinear`.

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-25T13:13:55Z

**Decision**: Open array subscripts hide commands, with `coarse` false. `a[1<NL><<2]=3<NL>b x` and `time a[1 <<2]=3<NL>b x` give `b x` as a here-document body, and bash 3.2 and 5.3 run `b x`. `a[1;<<2]=3<NL>rm x` and `a[1 #]=3; echo z` lose the last command in the same way. Fix: raise `_Unparsed` when a word in assignment position ends with its subscript open.

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-25T13:13:55Z

**Decision**: The assumption ledger replaces about 535 lines of history with nine lines and deletes the sections of earlier PRDs. Restore the text of `git show 1ae055a769187a787312663e30c20c7f4dfec2a0:docs/dev/project-management/meta/assumptions.md` and append PRD 00024 under its own heading.

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-25T13:13:55Z

**Decision**: After a leading blank line or comment line, the first command gets operator `\n` (`# c<NL>echo a`). The PRD gives the first command the empty operator, and design question Q3 asks for the same. Four later PRDs consume this record. Fix: ignore a newline separator while no command was opened at the top level; test a leading comment and a leading blank line.

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-25T13:13:55Z

**Decision**: A `(` that touches a word is parsed, not refused, when the word is a keyword: `!(a)` and `if(a)` give a subshell reading that is not coarse, although the PRD and the design ask for the coarse reading. Check adjacency before the keyword promotion and add a regression test.

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-25T13:13:55Z

**Decision**: `shell_parse` re-exports the private names `_MAX_DEPTH` and `_Unparsed`. Nothing uses `_Unparsed` through it, and only one test line reads `_MAX_DEPTH`. Drop both re-exports and have that test import `shell_scan`.

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-25T13:13:55Z

**Decision**: The coarse reading returns the operator `${` (for example for `echo ${ a; }`), which is outside the operator list of the PRD. Normalize it to the documented `$(` and assert the complete record.

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-25T13:13:55Z

**Decision**: `TestNotParsed` has no array assignment: the PRD error case `x=(a b); rm y`, the two design fixtures (`x=(1); git push 2>&1 --force` and its continuation form) and an extended pattern such as `@(a)` are missing. Add them and assert the complete coarse records.

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-25T13:13:55Z

**Decision**: The module docstring of `shell_parse` does not name the third reader (`scan_commands`) and its coarse fallback, which task 4 and the design require.

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-25T13:13:55Z

**Decision**: The scanner lives in the new module `hooks/shell_scan.py` and its tests in several files, but the design still names `hooks/shell_parse.py` and one test file, so its discovery pattern omits six suites. Document the split in the design and use the pattern `test_shell_scan*.py`.

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-25T13:13:55Z

**Decision**: Review cycle 1: 13 findings (R1 to R13) to fix, among them 6 high

**Choice**: auto-fix in rework tasks 10 to 13; task 10 on opus, the others on sonnet

**Rationale**: bounded fixes in the scanner, its tests and two documents; task 10 changes shell grammar rules

### [autonomous] 2026-12-25T13:13:55Z

**Decision**: R5 open array subscript hides a command

**Choice**: raised from medium to high and queued for rework

**Rationale**: bash 3.2 and 5.3 run the command that the scanner hides; same effect as R1

### [autonomous] 2026-12-25T13:13:55Z

**Decision**: Review cycle 1: 21 medium and low findings (R14 to R34)

**Choice**: discarded, recorded in the review ledger

**Rationale**: single-voice, or contradicted by a check run in the session; reasons per finding are in the ledger

### [autonomous] 2026-12-25T13:13:55Z

**Decision**: Review cycle 2: 22 medium and low findings (R3 to R11, R13 to R25)

**Choice**: discarded, recorded in the review ledger

**Rationale**: single-voice, settled in cycle 1, or contradicted by a check run in the session; reasons per finding are in the ledger

### [deferred] 2026-12-25T13:13:55Z

**Decision**: `if (( 1 )) then abc y; fi` and `if [[ -n 1 ]] then abc y; fi` (also `while` and `until` with `do`, and `elif`) hide the body command with `coarse` false. `then abc y` becomes words of the `((...))` or `[[` command. Bash 5.3 runs `abc y`; bash 3.2 rejects the text. This is the same class as the `for NAME do` defect of cycle 1: a keyword right after a compound head with no separator. Fix: treat an unquoted `then` or `do` after a `((...))` word or `]]` as the start of the body (or raise `_Unparsed`), and add bash table rows. The coarse reading also needs the split after `]]`, because it has no separator there either. (hooks/shell_scan.py:345)

**Choice**: deferred to batch end

**Rationale**: rework cap reached with this finding unresolved

### [deferred] 2026-12-25T13:13:55Z

**Decision**: PRD gap: the coarse reading can lose a command that bash runs, against the risk note that it only finds more commands. Blanking the backslash turns a literal `\>` before `&` or a pipe character into a redirect operator, so the next word becomes a target and not a command: `c\>&a` runs `a`, and `\>` with a pipe to `c` runs `c`, but neither is returned as a command. This follows the specified algorithm and must be settled before the checks move to the scanner. (hooks/shell_scan.py:80)

**Choice**: deferred to batch end

**Rationale**: rework cap reached with this finding unresolved; reproduced on cycle 1 and HEAD, to settle before PRD 00025

### [deferred] 2026-12-25T13:13:55Z

**Decision**: The rework lets the coarse reading lose a command name, not only arguments. `x=(1); echo " #"; a\<newline>bc y` gives the records `a` and `bc y`, while bash runs `abc y` and the cycle 1 code joined it. A quoted `#` earlier on the line stops the join. The recorded low gap and the design speak only of lost arguments, and the PRD says the coarse reading never makes a guard weaker. Fix: on such an ambiguous line, emit the joined reading as well as the split one. (hooks/shell_scan.py:744)

**Choice**: deferred to batch end

**Rationale**: rework cap reached with this finding unresolved; reproduced, a regression of task 10
