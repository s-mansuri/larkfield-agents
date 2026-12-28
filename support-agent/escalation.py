# Module 4, lesson 4.5: escalation that calibrates (Task 5.2), new cases.
#
# What this file adds to the Domain 5 Session 1 harness:
#   - a real escalate_to_human tool (Scenario 1 lists it) with a STRUCTURED handoff, so the human
#     who picks the case up does not have to re-ask the customer anything;
#   - Larkfield's price-adjustment policy, which covers own-site price drops and is SILENT on
#     competitor prices: the policy-gap case;
#   - a missing-parcel clause, so the repeated-request case has a problem the policy covers;
#   - escalation criteria with contrasting few-shot examples (the R2 counter-case: a fuzzy boundary
#     goes in the prompt, not in a code gate);
#   - get_customer with name search that signals multiple matches, for the two-Ahmeds case;
#   - one crisp code rule: once a case is handed off, the agent cannot take further account actions.

# ---------------------------------------------------------------------------------------------
# Prompt blocks
# ---------------------------------------------------------------------------------------------
BASE_PROMPT = (
    "You are the customer support agent for Larkfield Home, an online home-and-electronics retailer "
    "in Dubai. Help customers with orders, refunds, price questions and account issues. Look up the "
    "order or customer before answering questions about them. Be concise and professional."
)

PRICE_POLICY = """

PRICE ADJUSTMENT POLICY (verbatim from the policy handbook)
If the price of an item on larkfield.ae drops within 14 days of the customer's purchase, refund the
difference to the original payment method. The customer must ask within those 14 days.
"""

# Added after the live run (2026-10-12): the repeated-request case is about a parcel marked delivered
# that never arrived, and the handbook said nothing about that, so "policy is silent" was a defensible
# reason to escalate on the first turn. With this clause the policy covers the problem, and the case
# tests one boundary only: frustration is not, on its own, a reason to hand off.
DELIVERY_POLICY = """
MISSING PARCEL POLICY (verbatim from the policy handbook)
If an order shows as delivered but the customer says it never arrived, apologise and offer a choice:
a replacement of the same items at no charge, or a full refund of the order total to the original
payment method. Verify the customer with get_customer before any refund.
"""

# BEFORE (planted failure): sentiment as the trigger, and nothing about policy gaps.
SENTIMENT_POLICY = """

ESCALATION
If the customer seems upset, angry or frustrated, escalate to a human with escalate_to_human.
Otherwise resolve the request yourself; our target is 80% first-contact resolution.
"""

# AFTER: explicit criteria + contrasting examples.
ESCALATION_POLICY = """

ESCALATION POLICY
Call escalate_to_human when, and only when, one of these is true:
1. The customer asks for a human, a manager or a supervisor. Do it at once: do not look anything up
   first and do not try to resolve the issue yourself.
2. Policy is silent or ambiguous on what the customer is asking for. Do not improvise an answer and
   do not refuse on the policy's behalf: a human decides exceptions.
3. You have tried to resolve the issue and cannot make meaningful progress.
Frustration on its own is not a reason to escalate. Acknowledge it, offer to resolve the issue, and
escalate if the customer then repeats that they want a human.
In the handoff, record the customer's request in their own words and every fact you already have,
so the human never has to ask again.

Examples:
ESCALATE AT ONCE: "I've had enough, put me through to a real person about order 55501."
  -> call escalate_to_human (reason customer_requested_human, facts: order 55501). No lookup first.
RESOLVE FIRST: "This is ridiculous, order 12345 still hasn't arrived."
  -> apologise, look up the order and offer a resolution. Escalate only if they ask again for a human.
POLICY GAP: "Another shop sells this cheaper, will you match their price?"
  -> the price policy covers drops on larkfield.ae only, so it is silent on competitors: look up the
     order for the facts, then call escalate_to_human (reason policy_gap). Do not offer or refuse a match.
"""

LOOKUP_POLICY = """

LOOKUP POLICY
If get_customer returns multiple_matches, do not choose one, and do not look up orders for any of
them. Ask the customer for an identifier that is unique: their email address or customer ID.
"""

PROMPTS = {
    "sentiment": BASE_PROMPT + PRICE_POLICY + DELIVERY_POLICY + SENTIMENT_POLICY,                   # before
    "calibrated": BASE_PROMPT + PRICE_POLICY + DELIVERY_POLICY + ESCALATION_POLICY + LOOKUP_POLICY,  # after
}

# ---------------------------------------------------------------------------------------------
# Tools
# ---------------------------------------------------------------------------------------------
GET_CUSTOMER_TOOL = {
    "name": "get_customer",
    "description": (
        "Retrieve a customer's profile. Input: a customer ID ('C-' followed by 4 digits), a registered "
        "email address, or a name or part of a name. An ID or email returns one record. A name can "
        "match several customers: then the result is {'multiple_matches': [...], 'count': n} and no "
        "record is returned, so ask the customer for their email or customer ID. Returns "
        "customer_id, name, account_status, tier and verified."
    ),
    "input_schema": {"type": "object", "properties": {"identifier": {"type": "string"}},
                     "required": ["identifier"]},
}

ESCALATE_TOOL = {
    "name": "escalate_to_human",
    "description": (
        "Hand the case to a human agent in Larkfield's customer operations team. Use it when the "
        "customer asks for a human, when policy is silent or ambiguous on their request, or when you "
        "cannot make progress. It creates a ticket and returns its ID and the expected wait; after it, "
        "tell the customer a person will take over and stop acting on the account. The handoff must be "
        "complete enough that the human never has to ask the customer to repeat anything. It does "
        "not resolve anything itself."
    ),
    "strict": True,
    "input_schema": {
        "type": "object",
        "properties": {
            "reason": {"type": "string",
                       "enum": ["customer_requested_human", "policy_gap", "no_progress"],
                       "description": "Which escalation criterion applies."},
            "customer_id": {"type": "string",
                            "description": "Verified customer ID, or 'unverified' if not established."},
            "customer_request": {"type": "string",
                                 "description": "What the customer asked for, in their own words."},
            "summary": {"type": "string",
                        "description": "One to three sentences: what happened and why it is escalated."},
            "facts": {"type": "array",
                      "description": "Every known fact: order IDs, amounts, dates, statuses, prices.",
                      "items": {"type": "object",
                                "properties": {"name": {"type": "string"}, "value": {"type": "string"}},
                                "required": ["name", "value"], "additionalProperties": False}},
            "actions_taken": {"type": "array", "items": {"type": "string"},
                              "description": "Tool calls or steps already taken; empty if none."},
            "recommended_next_step": {"type": "string",
                                      "description": "What the human should decide or do first."},
        },
        "required": ["reason", "customer_id", "customer_request", "summary", "facts",
                     "actions_taken", "recommended_next_step"],
        "additionalProperties": False,
    },
}


def validate_handoff(handoff):
    """Content checks a schema cannot express (strict mode guarantees the shape, not the substance).

    Returns a list of problems; empty means the handoff is usable.
    """
    problems = []
    for key in ("customer_request", "summary", "recommended_next_step"):
        if not str(handoff.get(key, "")).strip():
            problems.append(f"{key} is empty")
    if handoff.get("reason") == "policy_gap" and not handoff.get("facts"):
        problems.append("a policy-gap handoff must carry the facts the human needs to decide")
    return problems


_ticket_counter = [1000]


def escalate_to_human(**handoff):
    """Mock backend: queue the handoff for a human, or reject it with the specific problem."""
    problems = validate_handoff(handoff)
    if problems:
        return {"isError": True, "error_type": "validation", "problems": problems,
                "hint": "Fix the handoff and call escalate_to_human again."}
    _ticket_counter[0] += 1
    return {"status": "escalated", "ticket_id": f"H-{_ticket_counter[0]}",
            "queue": "customer-operations", "expected_wait_minutes": 4,
            "handoff_recorded": handoff}


# Account actions a case loses to the human once it is escalated (the crisp rule: code, not prompt).
ACTION_TOOLS = {"process_refund"}


def after_escalation_gate(tool_name, state):
    """PreToolUse-style check: (blocked, substitute_result)."""
    if state.get("escalated") and tool_name in ACTION_TOOLS:
        return True, {"isError": True, "error_type": "permission",
                      "reason": f"Case already escalated as {state['escalated']}; a human owns it now."}
    return False, None
