"""Lesson 4.3 (Task 5.1): a separate context layer for multi-issue sessions.

case_facts.py (4.1-4.2) pins ONE case: a second lookup_order overwrites order_id, order_total and
order_status, so in a session about two orders the first order's facts are gone. The issue layer
keeps one structured record per issue, keyed by order ID, outside the conversation history, and
renders it at the start of the system prompt on every turn.

    python issue_layer.py        # offline: two orders in one session, both ways
"""
from case_facts import update_case_facts
from mock_tools import lookup_order, process_refund


def update_issue_layer(tool_name, result, layer):
    """After a tool runs, update the record for the issue it concerns; never overwrite another."""
    if not isinstance(result, dict) or "error" in result or result.get("found") is False:
        return
    if tool_name == "lookup_order":
        issue = layer.setdefault(result["order_id"], {"order_id": result["order_id"]})
        issue.update(total=result["total"], status=result["status"])
    elif tool_name == "process_refund" and result.get("status") == "refund_processed":
        issue = layer.setdefault(result["order_id"], {"order_id": result["order_id"]})
        issue["refund"] = {"refund_id": result["refund_id"], "amount": result["refund_amount"]}


def render_issue_layer(layer):
    """One line per issue, for the START of the system prompt, rebuilt every turn."""
    if not layer:
        return ""
    lines = [f"- order {i['order_id']}: total {i.get('total')}, status {i.get('status')}, "
             f"refund {i['refund']['refund_id'] + ' for ' + str(i['refund']['amount']) if 'refund' in i else 'none'}"
             for i in layer.values()]
    return "OPEN ISSUES (one record per order, from tool results; do not re-derive):\n" + "\n".join(lines)


def two_issue_session():
    """Customer C-9912 asks about two orders: refund the headphones, then check the laptop."""
    calls = [("lookup_order", lookup_order("12345")),
             ("process_refund", process_refund("12345", 149.99, "Not as described")),
             ("lookup_order", lookup_order("55501"))]
    facts, layer = {}, {}
    for name, result in calls:
        update_case_facts(name, result, facts)
        update_issue_layer(name, result, layer)
    return facts, layer


if __name__ == "__main__":
    facts, layer = two_issue_session()
    print("case facts (one slot):", facts)
    print(render_issue_layer(layer))
