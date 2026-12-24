# A wrapper flag with a separate value hides the command from prefer_tools

Status: processed, specced as PRD 00028. Recorded 2026-12-14.

Discovery (2026-12-24): part of `docs/dev/project-management/intake/processed/00023-qa-round-2026-12-14/discovery.md`, PRD P6.

Source: PRD 00011 (extract shared shell parser), deferred items of batch 202612141530 (`docs/dev/project-management/autopilot/deferred/202612141530-deferred.json`, type `scope-deferred`) and review 2, finding R3 (`docs/dev/project-management/reviews/00011-extract-shared-shell-parser-v1-review-2.md`). The triage (`docs/dev/project-management/reviews/202612141530-triage.md`) did not fix it: PRD 00011 names only `timeout DURATION` and `nice -n N`, and a table of value flags changes the contract of `hooks/shell_parse.py`.

## Idea

`peel_command` in `hooks/shell_parse.py` skips each flag of a wrapper, but not the value of a flag when the value is a separate token. `first_binary` then returns the value, and `prefer_tools.py` does not see the denied reader behind it. Measured by the reviewers on 2026-12-14:

| Command | `first_binary` returns | Wanted |
|---|---|---|
| `sudo -u root cat f` | `root` | `cat` |
| `xargs -n 1 cat` | `1` | `cat` |
| `env -u FOO cat f` | `FOO` | `cat` |
| `timeout -k 1 5 grep x` | `5` | `grep` |
| `timeout -s KILL 5 grep x` | `5` | `grep` |

Wanted: one table that maps a wrapper to its flags that take a separate value. `OPERAND_WRAPPERS` has this shape for `nice -n` already. First proposal for the table (check each flag against the man page when you write the PRD):

- `sudo`: `-u`, `-g`, `-h`, `-p`, `-C`, `-D`, `-R`, `-T`, `-U`
- `doas`: `-u`, `-C`
- `xargs`: `-n`, `-I`, `-P`, `-L`, `-s`, `-d`, `-E`, `-a`
- `env`: `-u`, `-C`
- `timeout`: `-k`, `-s`
- `stdbuf`: `-i`, `-o`, `-e`
- `nice`: `-n` (exists)

## Notes

- The glued forms (`-n1`, `--max-args=1`, `-oL`) work today: the token starts with `-`.
- `peel_command` also returns the peeled wrapper names. The stream rule of `prefer_tools.py` reads them. Keep that result the same.
- Write this PRD together with intake 00021 or after it. The two items change the same kind of flag parsing in two hooks.
