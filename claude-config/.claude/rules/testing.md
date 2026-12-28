---
paths:
  - "**/test_*.py"
  - "**/*_test.py"
  - "**/conftest.py"
---
# Test-file conventions (loads only when Claude touches a test file, wherever it lives)

- pytest, plain `assert`, no unittest classes.
- One behaviour per test; the name says the behaviour (`test_missing_phone_becomes_none`).
- Parametrise cases that differ only in data; put the reason for each case in a trailing comment.
- Never weaken or delete an existing assertion to make a change pass. Report the conflict instead.
