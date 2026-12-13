# Split note: 00013-consolidate-pretooluse-dispatcher-v1.md
planned=3 prd_tasks=6 expansion=0.50 reasons=module_drift

## . (UNLISTED)

- 3 Phase 2: hooks.json rewiring + test_hooks_json.py relocation + CHANGELOG: CHANGELOG.md

## hooks (UNLISTED)

- 1 Phase 0: dispatcher core (dispatch.py + capture_main + stub tests): hooks/dispatch.py, hooks/_common.py
- 2 Phase 1: run() on all 8 checks + subprocess/run() parity tests: hooks/validate_commit_msg.py, hooks/block_working_document_redirects.py, hooks/prefer_tools.py, hooks/block_poll_loops.py, hooks/block_force_push.py, hooks/gateguard_fact_force.py, hooks/protect_config.py, hooks/block_suppression_markers.py
- 3 Phase 2: hooks.json rewiring + test_hooks_json.py relocation + CHANGELOG: hooks/hooks.json

## hooks/tests (UNLISTED)

- 1 Phase 0: dispatcher core (dispatch.py + capture_main + stub tests): hooks/tests/test_dispatch.py
- 2 Phase 1: run() on all 8 checks + subprocess/run() parity tests: hooks/tests/test_dispatch_parity.py
- 3 Phase 2: hooks.json rewiring + test_hooks_json.py relocation + CHANGELOG: hooks/tests/test_hooks_json.py
