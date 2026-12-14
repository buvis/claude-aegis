# Implementor assumptions — PRD 00012-exempt-docs-from-suppression-scan-v1

## 1: Hoist WORKING_DOC_EXTENSIONS into _common.py and import-alias it in gateguard

- Tess: `gateguard_fact_force` is importable with no import-time side effects (no stdin read, no exit).
- Tess: the gateguard module-level name is exactly `_WORKING_DOC_EXTENSIONS` (given in the task).
- Tess: tuple value checked by exact equality (order and contents), per the task text.
- Ivan: the alias `_WORKING_DOC_EXTENSIONS = WORKING_DOC_EXTENSIONS` (rather than importing under the private name) was chosen to keep the existing name and uses untouched.

## 2: Add the working-doc regression test and the exemption matrix tests

- Ivan: Edit rows build the payload with `edit()` and then add `file_path` to `tool_input`, because `edit()` has no path parameter.
- Ivan: the `NOTES.TXT` Write uses a nonexistent temp path named `aegis_nonexistent_NOTES.TXT`, deleted first if present, like the existing Write test.
- Ivan: the `noqa` marker is the fixture for all new rows.
