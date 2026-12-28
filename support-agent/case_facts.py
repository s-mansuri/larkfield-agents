"""Lessons 4.1-4.2 (d5 s1): case facts pinned in the system prompt, trimmed tool results,
escalation criteria and ask-don't-guess on multiple matches.

    python -m pytest -q tests_m2/test_case_facts.py   # offline
    python case_facts.py                               # LIVE: the four queries from the lesson's §4
    python case_facts.py "I want to speak to a human agent."

Loop order is load-bearing: post_tool_use -> record_state -> update_case_facts -> trim_for_context.
Bookkeeping reads the FULL result; the trim shapes only the model's copy.
"""
import copy
import json
import sys

from agent import MODEL, SYSTEM_PROMPT
from hooks import post_tool_use, pre_tool_use, record_state
from mock_tools import MOCK_CUSTOMERS, TOOL_FUNCTIONS as BASE_TOOLS
from tools_v2 import TOOLS as BASE_TOOL_DEFS


# --- Checkpoint 1: persist the transactional anchors -------------------------------------------
def _is_failure_or_empty(result):
    """True for errors and valid-empty results, in this session's shape ({"error": ...})
    and in the Domain 2 Session 1 envelope ({"isError": True, ...} / {"found": False})."""
    return (not isinstance(result, dict) or "error" in result
            or result.get("isError") or result.get("found") is False)


def update_case_facts(tool_name, result, facts):
    """After a tool runs, copy the transactional anchors into `facts`."""
    if _is_failure_or_empty(result) or "multiple_matches" in result:
        return                                            # ignore failures / empties / ambiguity
    if tool_name == "get_customer" and result.get("verified"):
        facts["customer_id"] = result["customer_id"]
        facts["verified"] = True
    elif tool_name == "lookup_order":
        facts["order_id"] = result["order_id"]
        facts["order_total"] = result["total"]
        facts["order_status"] = result["status"]
    elif tool_name == "process_refund" and result.get("status") == "refund_processed":
        facts["refund"] = {"refund_id": result["refund_id"], "refund_amount": result["refund_amount"]}


def render_case_facts(facts):
    """Turn the facts into a pinned text block for the START of the system prompt."""
    if not facts:
        return ""
    lines = "\n".join(f"- {k}: {v}" for k, v in facts.items())
    return "CASE FACTS (verified — do not re-derive or look up again):\n" + lines


# --- Checkpoint 2: trim tool outputs to a whitelist ---------------------------------------------
KEEP_FIELDS = {
    "get_customer": ("customer_id", "name", "account_status", "tier", "verified"),
    "lookup_order": ("order_id", "customer_id", "status", "total", "order_date"),
    "process_refund": ("status", "order_id", "refund_amount", "refund_id"),
}


def trim_for_context(tool_name, result):
    """Slim a tool result to the fields the model needs, before it enters history."""
    if _is_failure_or_empty(result) or "multiple_matches" in result:
        return result                                   # pass errors / empties / ambiguity signals through
    keep = KEEP_FIELDS.get(tool_name)
    if not keep:
        return result
    return {k: result[k] for k in keep if k in result}


# --- Checkpoint 3: escalation calibration (a fuzzy boundary: prompt, not code) -------------------
ESCALATION_POLICY = """

ESCALATION POLICY
Escalate to a human agent immediately when:
1. The customer explicitly asks to speak to a human or supervisor — do NOT investigate first.
2. Policy is ambiguous or silent on their specific situation — do not improvise.
3. You have attempted resolution and cannot make meaningful progress.

If the customer is frustrated but has NOT explicitly asked for a human: acknowledge the
frustration, offer to resolve. Escalate only if they then reiterate a preference for a human.

Examples:
ESCALATE — Customer: "I've been waiting three weeks, get me a manager."
  → Respond: "Of course — let me connect you with a human agent right away." Do not look
    up the order first. The explicit request takes precedence.

RESOLVE FIRST — Customer: "This is ridiculous, my package hasn't arrived."
  → Respond: "I'm really sorry about that. Let me check the order status for you now."
    Investigate. Escalate only if they insist on a human after you offer help.
"""

# --- Checkpoint 4: disambiguation on multiple matches -------------------------------------------
LOOKUP_POLICY = """

LOOKUP POLICY
If a customer lookup returns multiple_matches: do not select one — ask the customer
for a more specific identifier (email address, full name, or customer ID) before proceeding.
"""

CUSTOMERS = dict(MOCK_CUSTOMERS, **{"C-1001": {
    "customer_id": "C-1001", "name": "Alex Rahman", "email": "alex.rahman@example.com",
    "account_status": "active", "tier": "standard", "created_at": 1704067200, "verified": True}})


def get_customer(identifier: str) -> dict:
    """get_customer with partial-name search that SIGNALS ambiguity instead of picking."""
    if identifier in CUSTOMERS:
        return CUSTOMERS[identifier]
    for c in CUSTOMERS.values():
        if c["email"] == identifier:
            return c
    name_hits = [c for c in CUSTOMERS.values() if identifier.lower() in c["name"].lower()]
    if len(name_hits) == 1:
        return name_hits[0]
    if len(name_hits) > 1:
        return {"multiple_matches": [c["customer_id"] for c in name_hits], "count": len(name_hits),
                "hint": "Ask for a more specific identifier."}
    return {"error": "customer_not_found", "identifier": identifier}


TOOL_FUNCTIONS = dict(BASE_TOOLS, get_customer=get_customer)
TOOLS = copy.deepcopy(BASE_TOOL_DEFS)
for _t in TOOLS:   # capability and advertised contract change together
    if _t["name"] == "get_customer":
        _t["description"] += (" Also accepts a full or partial customer name. If more than one customer "
                              "matches, returns {multiple_matches: [ids], count, hint} instead of a record.")


def run(client, query, max_iterations=8):
    messages, state, facts = [{"role": "user", "content": query}], {}, {}
    print(f"\nUSER: {query}")
    for i in range(1, max_iterations + 1):
        system = "\n\n".join(p for p in (render_case_facts(facts), SYSTEM_PROMPT + ESCALATION_POLICY + LOOKUP_POLICY) if p)
        resp = client.messages.create(model=MODEL, max_tokens=1024, system=system, tools=TOOLS, messages=messages)
        if resp.stop_reason != "tool_use":
            text = "\n".join(b.text for b in resp.content if b.type == "text")
            print(f"Iter {i}: {resp.stop_reason} -> {text}")
            print("CASE FACTS at the end:", json.dumps(facts))
            return text, facts
        messages.append({"role": "assistant", "content": resp.content})
        results = []
        for tu in (b for b in resp.content if b.type == "tool_use"):
            blocked, substitute = pre_tool_use(tu.name, tu.input, state)
            if blocked:
                full = substitute
                print(f"Iter {i}: {tu.name}({json.dumps(tu.input)}) -> [PRE-HOOK BLOCKED] {substitute}")
            else:
                full = post_tool_use(tu.name, tu.input, TOOL_FUNCTIONS[tu.name](**tu.input))
                record_state(tu.name, full, state)
                update_case_facts(tu.name, full, facts)        # reads the FULL result
            # last: shapes only the model's copy. Never trim a hook's substitute: on the first live run
            # (2026-10-12) the whitelist stripped the gate's "reason", the model saw only
            # {"status": "blocked"}, said "the system didn't give a reason" and escalated.
            seen = full if blocked else trim_for_context(tu.name, full)
            if not blocked:
                print(f"Iter {i}: {tu.name}({json.dumps(tu.input)}) -> {json.dumps(seen)[:200]}")
            results.append({"type": "tool_result", "tool_use_id": tu.id, "content": json.dumps(seen),
                            "is_error": bool(blocked or _is_failure_or_empty(full))})
        messages.append({"role": "user", "content": results})
    return None, facts


QUERIES = [
    "I want a refund of $50 on order 12345.",
    "I want to speak to a human agent.",
    "This is unacceptable, my order is late.",
    "Please look up my account. My name is Alex.",
]

if __name__ == "__main__":
    import anthropic
    import os
    if os.environ.get("REPLAY") != "1":       # a replay needs no key (and agent.py builds a client on import)
        from agent import _load_api_key
        _load_api_key()
    import recording_path  # noqa: F401  (puts larkfield-agents/ on sys.path)
    import recording       # RECORD=1 saves this run; MOCK=1 REPLAY=1 replays it
    c = recording.client("4.1-4.2-case-facts" + ("-custom" if sys.argv[1:] else ""), anthropic.Anthropic)
    for q in (sys.argv[1:] or QUERIES):
        run(c, q)
