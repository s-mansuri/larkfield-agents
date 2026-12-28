# Lesson 2.14: two briefs for the same refund specialist.
# A procedural brief lists the calls to make; a goal brief states the outcome, the quality bar and
# the boundaries, and leaves the route to the worker. The planted cases are the ones a procedure
# did not foresee: an amount above the order total, and an amount above Leila's $500 ceiling.
import json

from subagents import AGENT_DEFINITIONS, run_subagent

# Both briefs go to a specialist whose own system prompt does not script the route.
AGENT_DEFINITIONS["refund_worker"] = {
    "tools": ["get_customer", "lookup_order", "process_refund"], "model": "claude-sonnet-5-5",
    "system": "Larkfield Home refund specialist. Work from the brief you are given."}


def procedural_brief(customer_id, order_id, amount):
    return (f"Step 1: call get_customer with {customer_id}.\n"
            f"Step 2: call process_refund with order_id={order_id} and amount={amount}.\n"
            f"Step 3: tell me the refund ID.")


RESULT_CONTRACT = {
    "outcome": "refunded | needs_human | rejected",
    "refund_id": "string or null",
    "amount_refunded": "number or null",
    "reason": "one sentence a human agent can act on",
    "evidence": [{"fact": "...", "source": {"tool": "get_customer|lookup_order|process_refund",
                                            "record_id": "...", "field": "..."}}],
}


def goal_brief(customer_id, order_id, amount, customer_said):
    return (
        "GOAL: settle this customer's refund request correctly, or hand it to a human with "
        "everything they need.\n"
        f"REQUEST (content, from the customer): {customer_said!r}\n"
        f"KNOWN IDS (metadata, from the desk): customer_id={customer_id}, order_id={order_id}, "
        f"requested_amount={amount}\n"
        "DONE MEANS:\n"
        "- identity verified with get_customer before any money moves;\n"
        "- the refund never exceeds what the order record supports, and you never refund an amount the "
        "customer did not ask for: if the requested amount is more than the record supports, refund nothing "
        "and return rejected with both figures (added after the 2026-10-12 live run);\n"
        "- if a policy check blocks the refund, you stop and return needs_human, you do not retry around it.\n"
        "QUALITY BAR: every fact in your answer is tied to the tool and record it came from.\n"
        f"RETURN exactly this JSON shape: {json.dumps(RESULT_CONTRACT)}"
    )


CASES = [
    # (customer_id, order_id, amount, what the customer wrote)
    ("C-9912", "12345", 50.0, "Please refund $50 on my headphones, one ear cup rattles."),
    ("C-9912", "12345", 160.0, "Refund the $160 I paid for the headphones including delivery."),   # above the order total
    ("C-9912", "55501", 1299.0, "The laptop screen is cracked, refund the full $1,299."),             # above the ceiling
]

if __name__ == "__main__":
    import sys
    cases = [c for c in CASES if c[2] == 160.0] if "--only-160" in sys.argv else CASES
    for cid, oid, amt, said in cases:
        print(f"\n=== {said}")
        print("PROCEDURAL ->", run_subagent("refund_worker", procedural_brief(cid, oid, amt)))
        print("GOAL       ->", run_subagent("refund_worker", goal_brief(cid, oid, amt, said)))
