# Assumption ledger (PRD 00024)

## 1: scanner words, quotes, separators, groups, keywords

- `scan_commands` raises `_Unparsed` until the coarse reader (task 4) exists.
- The `((...))` word is the raw source text.
- `$'...'` octal escapes keep one byte; `;;` outside `case` is a plain separator; newlines inside a `case` pattern list are skipped.
- A newline before the first command gives it operator `"\n"`.
- Pat ran as a native Sonnet agent: the `sonnet-run.sh` lane failed on OAuth in the sandbox.

## 10: rework of the hidden commands (review cycle 1)

- `for NAME do` and `select NAME do`: the coarse reading ends the command before `do` and reads the body as after `; do`. `time` with `-p`, `--` or a keyword may stand before the loop. NAME is not checked as an identifier.
- The coarse reading tracks no quotes. A possible comment `#`, also a quoted one, stops the join with the next line. A flag after such a line lands in a record of its own.
- "Line" in that rule is a physical line.
- `$$` + continuation + `'` starts no ANSI-C quote.
- A `;;` split by a continuation gives operator `;` in the coarse reading.
- The check for a bracket directly before a here-document operator (`a[1<<2]=3`) stays.
- Replaces the task 1 assumption about the newline: the first command now has the empty operator.
