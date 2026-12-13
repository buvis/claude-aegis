# Split note: 00012-exempt-docs-from-suppression-scan-v1.md
planned=3 prd_tasks=5 expansion=0.60 reasons=module_drift

## . (UNLISTED)

- 3 Phase 2: update README hook table row and CHANGELOG entry: README.md, CHANGELOG.md

## hooks (UNLISTED)

- 1 Phase 0: hoist WORKING_DOC_EXTENSIONS into hooks/_common.py and re-import in gateguard: hooks/_common.py, hooks/gateguard_fact_force.py
- 2 Phase 1: add extension gate in block_suppression_markers.main() plus regression/matrix tests: hooks/block_suppression_markers.py

## hooks/tests (UNLISTED)

- 1 Phase 0: hoist WORKING_DOC_EXTENSIONS into hooks/_common.py and re-import in gateguard: hooks/tests/test_block_suppression_markers.py
- 2 Phase 1: add extension gate in block_suppression_markers.main() plus regression/matrix tests: hooks/tests/test_block_suppression_markers.py
