"""Result helpers.

MCP gives a tool exactly one failure signal: `isError: true` on the tool result (in the Python SDK,
`CallToolResult(is_error=True)`). Everything else in the error envelope below -- errorCategory,
isRetryable, customerMessage -- is Larkfield's own APPLICATION CONVENTION, carried inside the result
content as JSON text. The exam teaches those fields; the MCP specification does not define them.
"""
import json
from typing import Any, Literal

from mcp.types import CallToolResult, TextContent

ErrorCategory = Literal["transient", "validation", "business", "permission"]


def ok(data: dict[str, Any]) -> CallToolResult:
    """A successful result: JSON text for the model, plus the same data as structuredContent."""
    return CallToolResult(content=[TextContent(type="text", text=json.dumps(data))],
                          structured_content=data)


def tool_error(category: ErrorCategory, message: str, *, retryable: bool,
               customer_message: str | None = None, **detail: Any) -> CallToolResult:
    """A failure the agent can act on: isError (the protocol flag) plus our metadata in the content."""
    envelope: dict[str, Any] = {
        "errorCategory": category,   # convention: transient | validation | business | permission
        "isRetryable": retryable,    # convention: True only when the same call may succeed later
        "message": message,          # for the agent: what went wrong and what to do next
    }
    if customer_message:
        envelope["customerMessage"] = customer_message  # safe to repeat to the customer verbatim
    if detail:
        envelope["detail"] = detail
    return CallToolResult(content=[TextContent(type="text", text=json.dumps(envelope))], is_error=True)
