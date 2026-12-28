# larkfield-agents

Larkfield Home's Claude systems: the support agent, the research system, the extraction pipeline
and the storefront demo app. Owner: Tomás Silva (engineering lead).

<!-- Maintainer note: this file is loaded into every session, CI review included. Keep it under
     200 lines. Path-specific conventions live in .claude/rules/, procedures in .claude/skills/.
     HTML comments like this one are stripped before Claude sees the file. -->

## Commands
- Tests: `python -m pytest -q` from `storefront/` (deprecation warnings are errors by design).
- One file: `python -m pytest -q tests/test_pricing.py`.

## Models (course convention; never change a pin in code without a review)
- Agent loops and reasoning subagents: `claude-sonnet-5-5`.
- Coordinators, independent reviewers, the CI reviewer: `claude-opus-5-5`.
- Lookups, classification, bulk extraction, any forced `tool_choice`: `claude-haiku-5-5`.

## Code conventions (every file)
- Money is `Decimal`, never `float`. Round to fils with `ROUND_HALF_UP` at the edge only.
- Time is timezone-aware UTC. Never call `datetime.utcnow()`; it is deprecated and naive.
- Inbound timestamps are parsed to aware datetimes; outbound ones use the `Z` suffix.
- Tool conventions are in `.claude/rules/tools.md` and load when a tool file is read.

## Testing standards
- A valuable test pins behaviour a customer or another system depends on: a total, a window, a
  format another service parses. Do not add tests that only restate the implementation.
- Cover the edge cases named in the task, nulls and blanks first. Parametrise similar cases.
- Reuse fixtures in `storefront/tests/conftest.py` (`legacy_rows`, `subtotal`) before writing new ones.
- Before proposing a test, check the existing test files; never propose one that is already covered.

## Review criteria (also used by the CI reviewer)
Review criteria version: LRK-RC-7
Report only these, each with file, line and a concrete fix:
1. `tool-error-envelope`: a tool returns a bare `{"error": ...}` instead of the `tool_error` envelope.
2. `utc-aware-datetime`: naive datetimes, `utcnow()`, or an offset stripped to compare times.
3. `money-decimal`: `float` used for an amount.
4. `none-handling`: an optional input dereferenced without a guard.
5. `test-quality`: a test that duplicates an existing one or asserts nothing meaningful.
Do not report style preferences, naming, or anything a linter already enforces.
