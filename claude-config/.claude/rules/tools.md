---
paths:
  - "**/tools_*.py"
  - "**/mock_tools.py"
---
# Tool and error conventions (loads only when Claude reads, writes or edits a tool file)

- Every tool returns a dict. Failures use the `tool_error(category, message, retryable)` envelope:
  `isError`, `errorCategory` (transient | validation | business | permission), `isRetryable`, `message`.
- Never return a bare `{"error": ...}` dict.
- "No match" is a valid empty result (`isError: False` with an empty payload), not an error.
- Retry logic branches on `isRetryable` only, never on the message text.

Note: `isError` is the MCP protocol's failure signal. `errorCategory` and `isRetryable` are this
project's convention inside the result content, not MCP spec fields.
