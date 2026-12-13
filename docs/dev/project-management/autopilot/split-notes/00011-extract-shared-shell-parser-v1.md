# Split note: 00011-extract-shared-shell-parser-v1.md
planned=6 prd_tasks=7 expansion=0.86 reasons=module_drift

## . (UNLISTED)

- 6 Phase 2: add CHANGELOG.md entry for shared shell parser extraction: CHANGELOG.md

## hooks (UNLISTED)

- 1 Phase 0: write hooks/shell_parse.py and its test suite: hooks/shell_parse.py
- 2 Phase 1a: migrate hooks/prefer_tools.py onto shell_parse.py, fixing the 3 holes: hooks/prefer_tools.py
- 3 Phase 1b: migrate hooks/block_force_push.py onto shell_parse.py (behavior-preserving): hooks/block_force_push.py
- 4 Phase 1c: migrate hooks/block_working_document_redirects.py onto shell_parse.py, fixing the quoted-redirect false positive: hooks/block_working_document_redirects.py
- 5 Phase 1d: migrate hooks/gateguard_fact_force.py onto shell_parse.py (behavior-preserving): hooks/gateguard_fact_force.py

## hooks/tests (UNLISTED)

- 1 Phase 0: write hooks/shell_parse.py and its test suite: hooks/tests/test_shell_parse.py
- 2 Phase 1a: migrate hooks/prefer_tools.py onto shell_parse.py, fixing the 3 holes: hooks/tests/test_prefer_tools.py
- 4 Phase 1c: migrate hooks/block_working_document_redirects.py onto shell_parse.py, fixing the quoted-redirect false positive: hooks/tests/test_block_working_document_redirects.py
