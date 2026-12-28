# Lesson 2.4: a pre-configured decision tree for the same support desk.
# The tree picks a FIXED tool sequence from keywords and patterns before any model is involved.
# It runs offline (no API call), so every line it prints is a real run.
import re

from hooks import post_tool_use, pre_tool_use, record_state
from mock_tools import TOOL_FUNCTIONS

ORDER_ID = re.compile(r"#?\b(\d{4,6})\b")
CUSTOMER_ID = re.compile(r"\bC-\d{4}\b")
EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")
AMOUNT = re.compile(r"\$\s?(\d+(?:\.\d{1,2})?)")


def route(query):
    """The tree. First matching branch wins; each branch is a fixed list of (tool, args)."""
    q = query.lower()
    order = ORDER_ID.search(query)
    customer = CUSTOMER_ID.search(query) or EMAIL.search(query)
    amount = AMOUNT.search(query)

    if "refund" in q:                                   # branch 1: refund, a mandated order of steps
        if not (customer and order and amount):
            return "ask", "To process a refund I need your customer ID or email, the order number and the amount."
        return "run", [("get_customer", {"identifier": customer.group(0)}),
                       ("lookup_order", {"identifier": order.group(1)}),
                       ("process_refund", {"order_id": order.group(1), "amount": float(amount.group(1))})]
    if "order" in q or "deliver" in q or "ship" in q:   # branch 2: order status
        if not order:
            return "ask", "Please give me your order number."
        return "run", [("lookup_order", {"identifier": order.group(1)})]
    if "account" in q or "tier" in q:                   # branch 3: account
        if not customer:
            return "ask", "Please give me your customer ID or email."
        return "run", [("get_customer", {"identifier": customer.group(0)})]
    return "ask", "Sorry, I can help with orders, refunds and accounts."


def run_tree(query):
    """Execute the branch the tree chose. The same gates as the loop still apply."""
    kind, plan = route(query)
    if kind == "ask":
        return {"branch": "ask", "reply": plan, "calls": []}
    state, calls = {}, []
    for name, args in plan:
        blocked, substitute = pre_tool_use(name, args, state)
        result = substitute if blocked else post_tool_use(name, args, TOOL_FUNCTIONS[name](**args))
        if not blocked:
            record_state(name, result, state)
        calls.append((name, args, result))
    return {"branch": plan[0][0] if len(plan) == 1 else "refund", "calls": calls}


QUERIES = [
    "Where is order #12345?",                                          # anticipated: one intent, has an ID
    "I'm C-9912. Did my headphones order 12345 arrive, and am I still gold tier?",  # two intents
    "Refund $50 on order 12345 for customer C-9912.",                  # mandated sequence
    "The laptop I bought in May arrived with a cracked screen. I'm alex.wong@example.com.",  # unanticipated phrasing
]

if __name__ == "__main__":
    for q in QUERIES:
        out = run_tree(q)
        print(f"\nQUERY: {q}")
        if out["branch"] == "ask":
            print(f"  tree asks: {out['reply']}")
        for name, args, result in out["calls"]:
            keys = {k: result[k] for k in ("status", "tier", "refund_id", "reason", "error") if k in result}
            print(f"  {name}({args}) -> {keys}")
