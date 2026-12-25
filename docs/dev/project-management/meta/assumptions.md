# Assumption ledger (PRD 00024)

## 1: scanner words, quotes, separators, groups, keywords

- `scan_commands` raises `_Unparsed` until the coarse reader (task 4) exists.
- The `((...))` word is the raw source text.
- `$'...'` octal escapes keep one byte; `;;` outside `case` is a plain separator; newlines inside a `case` pattern list are skipped.
- A newline before the first command gives it operator `"\n"`.
- Pat ran as a native Sonnet agent: the `sonnet-run.sh` lane failed on OAuth in the sandbox.
