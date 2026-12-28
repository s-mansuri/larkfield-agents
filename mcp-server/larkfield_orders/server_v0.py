"""The planted BEFORE for lesson 3.7: the same refund tool written the obvious way.

Every failure is an exception that escapes the tool. The SDK still sets isError, so the protocol is
satisfied, but an unanticipated exception reaches the model only as "Error executing tool request_refund":
no category, no retry signal, nothing to tell the customer. The agent cannot choose a recovery.
"""
from datetime import date, timedelta

from mcp.server.mcpserver import MCPServer

from . import data

mcp = MCPServer("larkfield-orders-v0")


@mcp.tool(description="Refund an order.")
def request_refund(order_id: str, amount_usd: float, reason: str) -> dict:
    order = data.ORDERS[order_id]                                   # KeyError on an unknown order
    delivered = date.fromisoformat(order["delivered_on"])           # TypeError when not yet delivered
    if data.today() > delivered + timedelta(days=data.RETURN_WINDOW_DAYS):
        raise RuntimeError("Operation failed")                      # the uniform error the exam warns about
    if amount_usd > data.REFUND_CEILING_USD:
        raise RuntimeError("Operation failed")
    return {"status": "refunded", "order_id": order_id, "amount_usd": amount_usd}


if __name__ == "__main__":
    mcp.run(transport="stdio")
