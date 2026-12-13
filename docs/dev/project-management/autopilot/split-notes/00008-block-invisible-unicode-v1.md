# Split note: 00008-block-invisible-unicode-v1.md
planned=4 prd_tasks=5 expansion=0.80 reasons=module_drift

## . (UNLISTED)

- 4 Register hook in hooks.json; update README and CHANGELOG: README.md, CHANGELOG.md

## hooks (UNLISTED)

- 1 TDD find_violations over the blocked Unicode set: hooks/block_invisible_unicode.py
- 2 TDD main() dispatch for Write/Edit/MultiEdit payloads: hooks/block_invisible_unicode.py
- 3 TDD fail-open guards and message cap: hooks/block_invisible_unicode.py
- 4 Register hook in hooks.json; update README and CHANGELOG: hooks/hooks.json

## hooks/tests (UNLISTED)

- 1 TDD find_violations over the blocked Unicode set: hooks/tests/test_block_invisible_unicode.py
- 2 TDD main() dispatch for Write/Edit/MultiEdit payloads: hooks/tests/test_block_invisible_unicode.py
- 3 TDD fail-open guards and message cap: hooks/tests/test_block_invisible_unicode.py
