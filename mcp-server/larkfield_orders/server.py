"""larkfield-orders: a small, real MCP server (lesson 3.7), built on the official MCP Python SDK v2.

Run it:        uv run python -m larkfield_orders            (stdio, which is what Claude Code launches)
Inspect it:    uv run mcp dev larkfield_orders/server.py     (MCP Inspector)
Add it:        claude mcp add --scope project larkfield-orders -- uv run --directory mcp-server python -m larkfield_orders

Exposes three tools (actions), two resources (read-only catalogues) and one prompt (a template).
Every anticipated failure returns isError plus a structured envelope (see errors.py).
"""
import json
import os
import re
from datetime import date, timedelta

from mcp.server.mcpserver import MCPServer
from mcp.types import CallToolResult

from . import data
from .errors import ok, tool_error

ORDER_ID = re.compile(r"^#?\d{5}$")
CUSTOMER_ID = re.compile(r"^C-\d{4}$")

# LARKFIELD_DESCRIPTIONS selects a description set (set through ${VAR:-default} in .mcp.json).
# "full" is the default; "minimal" keeps one-line descriptions.
DESCRIPTIONS = {
    "minimal": {
        "lookup_order": "Look up an order.",
        "list_customer_orders": "List orders.",
        "request_refund": "Refund an order.",
    },
    "full": {
        "lookup_order": (
            "Fetch ONE order from Larkfield's live order system of record: current status, delivery date, "
            "items and total in USD. Input: a 5-digit order number, with or without a leading '#' "
            "(e.g. '12345' or '#12345'). Use this for any question about an order's current state. "
            "Do NOT search the CSV files under exports/ for order status: they are monthly snapshots and are "
            "stale by design. Returns {\"found\": false} when the number is well-formed but no such order "
            "exists (a successful lookup with no match, not an error). Errors carry errorCategory and "
            "isRetryable; retry only when isRetryable is true."
        ),
        "list_customer_orders": (
            "List every order for ONE customer from the live order system, newest first. Input: a customer "
            "ID ('C-' followed by 4 digits). Use when the customer does not know the order number. An empty "
            "list means the customer exists and has no orders; it is not a failure. For a single known "
            "order number use lookup_order instead."
        ),
        "request_refund": (
            "Issue a refund against ONE delivered order. Inputs: order_id (5 digits), amount_usd (greater "
            "than 0 and no more than the order total), reason (short text for the audit log). Policy: refunds "
            "are allowed within 30 days of delivery, and any refund above USD 500 needs human approval, so "
            "this tool refuses it with a business error. Business errors include customerMessage, which is "
            "safe to read to the customer. Do not retry business, validation or permission errors."
        ),
    },
}
MODE = os.environ.get("LARKFIELD_DESCRIPTIONS", "full")
D = DESCRIPTIONS["minimal" if MODE == "minimal" else "full"]

mcp = MCPServer(
    "larkfield-orders",
    instructions=(
        "Larkfield Home's live order system. Use these tools for order status, a customer's order history "
        "and refunds. Read larkfield://policies/refunds before deciding whether a refund is allowed."
    ),
)

_seen_flaky: set = set()  # per server process, i.e. per Claude Code session


def _clean_order_id(order_id: str) -> str | None:
    s = order_id.strip()
    return s.lstrip("#") if ORDER_ID.match(s) else None


@mcp.tool(description=D["lookup_order"])
def lookup_order(order_id: str) -> CallToolResult:
    oid = _clean_order_id(order_id)
    if oid is None:
        return tool_error("validation", f"'{order_id}' is not an order number. Expected 5 digits, e.g. 12345.",
                          retryable=False, received=order_id)
    if oid in data.FLAKY_ORDERS and oid not in _seen_flaky:
        _seen_flaky.add(oid)
        return tool_error("transient", "The warehouse shard holding this order timed out. Retry once.",
                          retryable=True, order_id=oid)
    order = data.ORDERS.get(oid)
    if order is None:
        return ok({"found": False, "order_id": oid})        # valid empty: the query ran, nothing matched
    return ok({"found": True, **order})


@mcp.tool(description=D["list_customer_orders"])
def list_customer_orders(customer_id: str) -> CallToolResult:
    cid = customer_id.strip().upper()
    if not CUSTOMER_ID.match(cid):
        return tool_error("validation", f"'{customer_id}' is not a customer ID. Expected 'C-' and 4 digits.",
                          retryable=False, received=customer_id)
    if cid not in data.CUSTOMERS:
        return ok({"customer_found": False, "customer_id": cid, "orders": []})
    orders = sorted((o for o in data.ORDERS.values() if o["customer_id"] == cid),
                    key=lambda o: o["order_id"], reverse=True)
    return ok({"customer_found": True, "customer_id": cid,
               "orders": [{"order_id": o["order_id"], "status": o["status"], "total_usd": o["total_usd"]}
                          for o in orders]})


@mcp.tool(description=D["request_refund"])
def request_refund(order_id: str, amount_usd: float, reason: str) -> CallToolResult:
    if data.access_mode() != "read-write":
        return tool_error("permission", "This server was started with a read-only key; it cannot issue refunds. "
                          "Hand the case to a human agent.", retryable=False)
    oid = _clean_order_id(order_id)
    if oid is None or oid not in data.ORDERS:
        return tool_error("validation", f"No order '{order_id}' to refund. Look the order up first.",
                          retryable=False, received=order_id)
    order = data.ORDERS[oid]
    if amount_usd <= 0 or amount_usd > order["total_usd"]:
        return tool_error("validation", f"amount_usd must be > 0 and <= the order total ({order['total_usd']}).",
                          retryable=False, order_total_usd=order["total_usd"], received=amount_usd)
    if order["delivered_on"] is None:
        return tool_error("business", "The order has not been delivered yet, so it cannot be refunded.",
                          retryable=False, customer_message="Your order is still on its way. Once it "
                          "arrives you can request a refund within 30 days.")
    window_ends = date.fromisoformat(order["delivered_on"]) + timedelta(days=data.RETURN_WINDOW_DAYS)
    if data.today() > window_ends:
        return tool_error("business", f"Refund window closed on {window_ends.isoformat()}.", retryable=False,
                          customer_message=f"This order was delivered on {order['delivered_on']}, and our "
                          "30-day refund window has closed, so I can't refund it.",
                          window_ended=window_ends.isoformat())
    if amount_usd > data.REFUND_CEILING_USD:
        return tool_error("business", f"Refunds above USD {data.REFUND_CEILING_USD:.0f} need human approval. "
                          "Escalate with the customer ID, order, amount and reason.", retryable=False,
                          customer_message="I've passed your refund to a colleague who can approve it; "
                          "they'll be in touch.", ceiling_usd=data.REFUND_CEILING_USD)
    if oid in data.FLAKY_REFUNDS and ("refund", oid) not in _seen_flaky:
        _seen_flaky.add(("refund", oid))
        return tool_error("transient", "The payment processor timed out. No refund was issued; retry once.",
                          retryable=True, order_id=oid)
    return ok({"status": "refunded", "order_id": oid, "amount_usd": amount_usd,
               "refund_id": f"R-{oid}-001", "reason": reason})


# Resources: read-only catalogues the client can show or attach without an exploratory tool call.
@mcp.resource("larkfield://policies/refunds", name="refund-policy", mime_type="text/markdown",
              description="Larkfield Home refund policy: window, ceiling, exclusions.")
def refund_policy() -> str:
    return (
        "# Larkfield Home refund policy\n\n"
        f"- Refunds are allowed within {data.RETURN_WINDOW_DAYS} days of delivery.\n"
        f"- Any refund above USD {data.REFUND_CEILING_USD:.0f} needs approval from a human agent.\n"
        "- Orders not yet delivered cannot be refunded; offer a cancellation instead.\n"
        "- Owner: Leila Nasser, risk and compliance.\n"
    )


@mcp.resource("larkfield://orders/index", name="order-index", mime_type="application/json",
              description="Catalogue of every order number with its customer and status (no line items).")
def order_index() -> str:
    return json.dumps([{"order_id": o["order_id"], "customer_id": o["customer_id"], "status": o["status"]}
                       for o in data.ORDERS.values()])


@mcp.prompt(description="Triage a refund request against the policy before calling request_refund.")
def refund_triage(order_id: str) -> str:
    return (f"A customer wants a refund on order {order_id}. Read larkfield://policies/refunds, look the order "
            "up, decide whether the policy allows it, and say what you will do before calling request_refund.")


def main() -> None:
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
