# gateguard misses the common flag forms of destructive commands

Status: processed, specced as PRD 00026. Recorded 2026-12-14.

Discovery (2026-12-24): part of `docs/dev/project-management/intake/processed/00023-qa-round-2026-12-14/discovery.md`, PRD P4.

Source: the review of the hand triage of batch 202612131348 (`docs/dev/project-management/reviews/202612131348-triage.md`, section "Review of the triage change"). The gaps are older than the batch. PRD 00004 did not list them, and its scope rule stops an open bypass hunt, so the triage did not fix them.

## Idea

`DESTRUCTIVE_BASH` in `hooks/gateguard_fact_force.py` matches one spelling of each command. The final `\b` of the pattern also rejects a flag that has more letters after it. Measured on 2026-12-14 with `_is_destructive`:

| Command | Verdict |
|---|---|
| `git clean -f`, `git clean -f -d` | gated |
| `git clean -fd`, `git clean -fdx`, `git clean -xfd`, `git clean -d -f`, `git clean --force` | not gated |
| `rm -rf x`, `rm -Rf x` | gated |
| `rm -fr x`, `rm -rfv x`, `rm -r -f x`, `rm --recursive --force x` | not gated |
| `git push --force-with-lease` | gated |
| `git push -f origin master` | not gated here (`block_force_push.py` is the hook for it) |

Wanted: read the flags from the tokens of the command, as `_has_discard_checkout_or_switch` does for `git checkout`, and not from one regex spelling. `git clean -fd` is the usual spelling of that command, so it is the first one to close.

## Notes

- `git clean -n` with `-f` is a dry run and discards nothing. Do not gate it.
- PRD 00011 (extract the shared shell parser) changes the tokenizer. Write this PRD after 00011 is done.
- The scope rule of PRD 00004 stays valid: gateguard is a speed bump, not a sandbox. This item closes the usual spellings only.
