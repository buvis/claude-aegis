# Decision Audit Log: 00008-block-invisible-unicode-v1

PRD: `00008-block-invisible-unicode-v1.md`
Started: 2026-12-14T09:48:38Z
Completed: 2026-12-14T09:48:38Z
Autonomous: 6  |  Deferred: 0  |  Doubts: 0

### [autonomous] 2026-12-14T09:48:38Z

**Decision**: PRD sequences the CHANGELOG entry as its own Phase 2 task, so feature commits land before the changelog line

**Choice**: Follow the PRD sequence; changelog lands in task 5 with the README

### [autonomous] 2026-12-14T09:48:38Z

**Decision**: R1 MultiEdit block report covers only the first offending field (3/3 consensus, low)

**Choice**: discarded

**Rationale**: design contract: the design doc chose first-field reporting and field-relative line numbers, and test_reports_only_the_first_offending_field pins it; all three lenses said no action needed

### [autonomous] 2026-12-14T09:48:38Z

**Decision**: R4-R11: eight single-voice medium/low findings (changelog wording, violation retention, test-wrapper repetition, registration coverage, debug-flag support, LRM/RLM omission, linear range scan)

**Choice**: discarded

**Rationale**: single-voice: each was raised by exactly one of three reviewers; the Phase 5 classification rule discards single-voice medium and low findings and ledgers them so a re-raise is auto-dismissed next cycle

### [autonomous] 2026-12-14T09:48:38Z

**Decision**: Carl (gemini/copilot) failed with monthly quota exceeded during cycle 1

**Choice**: continued with three reviewers, no retry

**Rationale**: graceful degradation per the Safety Checks table; exit 1 is a runtime failure, not the exit-4 permanent-unavailability latch, and a monthly-quota exhaustion is not transient so the one-retry budget would only burn Copilot credits

### [autonomous] 2026-12-14T09:48:38Z

**Decision**: Simplification: main() repeats the scan, append and dead ternary three times. `content if isinstance(content, str) else ""` at lines 97, 102 and 112 can never take the else branch, because `vs` is non-empty only when the field is a `str`. The design doc and task 2 name this as known, so it is not a defect. A simpler shape keeps the behavior: build a list of `(field_value, bom_exempt)` pairs per tool (Write gives one pair, Edit gives one, MultiEdit gives one per dict edit), then loop once, scan each field and `block()` on the first non-empty result. That removes the dead ternaries and about 12 lines. Low-risk to defer, since the contract was copied verbatim by design.

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-14T09:48:38Z

**Decision**: The tests import the hook module directly (`importlib.import_module`) for the pure-function tests, while the design doc and capsule say hook tests are subprocess-only. The design left this undecided and task 1 allowed it. The fail-open, dispatch and cap-at-hook tests do use the subprocess harness, so this is acceptable. Fail-first replay is vacuous because the module is new at base.

**Choice**: auto-fixed

**Rationale**: fixed by review-close
