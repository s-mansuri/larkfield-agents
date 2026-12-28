---
paths:
  - "tools_*.py"
---
# Tool and error conventions

- Every tool returns a dict. Failures use the `tool_error(category, message, retryable)` envelope.
- Never return a bare `{"error": ...}` dict.
