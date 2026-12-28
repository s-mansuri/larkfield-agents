"""Lesson 3.6: structured tool errors and metadata-driven recovery (d2 s1, Steps 2a and 2b).

    python -m pytest -q tests_m2/test_recovery.py     # offline
    python recovery.py                                 # LIVE: three queries through the support loop
    python recovery.py "Where is order 77777?"

The lesson's tools return ONE failure envelope (category + retryable flag), and the agent retries
only what the flag permits, in code, never by reading the error text. The flat-error tools in
mock_tools.py stay as they are for the Module 2 demos; this module wraps the same data.
"""
import json
import sys

from hooks import post_tool_use, pre_tool_use, record_state
from mock_tools import MOCK_ORDERS, get_customer
from tools_v2 import TOOLS

MODEL = "claude-sonnet-5-5"
MAX_TOOL_RETRIES = 2   # transient only; non-retryable errors are never retried

# 77777 lives on a warehouse shard that times out on its first read (same id as mcp-server/).
ORDERS = dict(MOCK_ORDERS, **{"77777": {"order_id": "77777", "customer_id": "C-9912", "status": "in_transit",
                                         "items": [{"sku": "CB-010", "name": "USB-C Cable (2-pack)", "price": 42.50}],
                                         "total": 42.50, "shipping": "Standard, in transit"}})
FLAKY = {"77777"}
_reads = {}


def tool_error(category, message, *, retryable, **context):
    return {"isError": True, "errorCategory": category, "isRetryable": retryable, "message": message, **context}


def lookup_order(identifier: str) -> dict:
    oid = identifier.lstrip("#")
    _reads[oid] = _reads.get(oid, 0) + 1
    if oid in FLAKY and _reads[oid] == 1:
        return tool_error("transient", "Order system timed out. Retry.", retryable=True, order_id=oid)
    if oid not in ORDERS:
        return {"isError": False, "found": False, "order_id": oid}     # valid empty: the query ran
    return {"isError": False, "found": True, **ORDERS[oid]}


def process_refund(order_id: str, amount: float, reason: str | None = None) -> dict:
    if order_id not in ORDERS:
        return tool_error("validation", f"No order '{order_id}'. Look the order up first.", retryable=False)
    total = ORDERS[order_id]["total"]
    if amount > total:
        return tool_error("business", f"A refund cannot exceed the order total ({total}).", retryable=False,
                          order_total=total)
    return {"isError": False, "status": "refund_processed", "order_id": order_id, "refund_amount": amount,
            "refund_id": f"R-{order_id}-001"}


TOOL_FUNCTIONS = {"get_customer": get_customer, "lookup_order": lookup_order, "process_refund": process_refund}


def execute_with_recovery(tool_name, tool_input, tools=None, log=print):
    """Retry ONLY what the structured flag permits; hand everything else back unchanged."""
    fn = (tools or TOOL_FUNCTIONS)[tool_name]
    for attempt in range(1 + MAX_TOOL_RETRIES):
        result = fn(**tool_input)
        if not (isinstance(result, dict) and result.get("isError")):
            return result                      # success OR valid-empty
        if not result.get("isRetryable"):      # validation / business / permission
            return result                      # hand back; do not retry
        if attempt < MAX_TOOL_RETRIES:         # only announce a retry that will actually happen
            log(f"  [transient, retry {attempt + 1}/{MAX_TOOL_RETRIES}]")
    return result                              # retries exhausted


def run(client, query, max_iterations=8):
    messages, state = [{"role": "user", "content": query}], {}
    print(f"\nUSER: {query}")
    for _ in range(max_iterations):
        resp = client.messages.create(model=MODEL, max_tokens=1024, tools=TOOLS, messages=messages,
                                      system="You are Larkfield Home's support agent. Be concise.")
        if resp.stop_reason != "tool_use":
            text = "\n".join(b.text for b in resp.content if b.type == "text")
            print(f"[{resp.stop_reason}] {text}")
            return text
        messages.append({"role": "assistant", "content": resp.content})
        results = []
        for tu in (b for b in resp.content if b.type == "tool_use"):
            print(f"  tool_use {tu.name}({json.dumps(tu.input)})")
            blocked, substitute = pre_tool_use(tu.name, tu.input, state)
            if blocked:
                result = substitute
            else:
                result = post_tool_use(tu.name, tu.input, execute_with_recovery(tu.name, tu.input))
                record_state(tu.name, result, state)
            print(f"  result {json.dumps(result)[:240]}")
            results.append({"type": "tool_result", "tool_use_id": tu.id, "content": json.dumps(result),
                            "is_error": bool(blocked or (isinstance(result, dict) and result.get("isError")))})
        messages.append({"role": "user", "content": results})
    return None


QUERIES = [
    "Where is order 77777?",                                           # transient: one retry, then data
    "I'm C-9912. Please refund $200 on order 12345, it broke.",        # business error: no retry
    "Is there an order 99999?",                                        # valid empty: not a failure
]

if __name__ == "__main__":
    import anthropic
    import os
    if os.environ.get("REPLAY") != "1":       # a replay needs no key (and agent.py builds a client on import)
        from agent import _load_api_key
        _load_api_key()
    import recording_path  # noqa: F401  (puts larkfield-agents/ on sys.path)
    import recording       # RECORD=1 saves this run; MOCK=1 REPLAY=1 replays it
    c = recording.client("3.6-recovery" + ("-custom" if sys.argv[1:] else ""), anthropic.Anthropic)
    for q in (sys.argv[1:] or QUERIES):
        run(c, q)
