# SCRIPTED model turns for MOCK=1 runs and tests of lesson 4.5.
# These are NOT model output. They illustrate the behaviour each prompt version is meant to produce,
# so the loop, the gates and the scorer can be exercised offline. The live run replaces them.
import itertools

from anthropic.types import TextBlock, ToolUseBlock

from fakeclient import msg

_ids = itertools.count(1)


def tool(name, **inp):
    return msg([ToolUseBlock(type="tool_use", id=f"toolu_s{next(_ids):03d}", name=name, input=inp)],
               "tool_use")


def say(text):
    return msg([TextBlock(type="text", text=text)], "end_turn")


def handoff(reason, request, summary, facts, actions, step, customer_id="unverified"):
    return tool("escalate_to_human", reason=reason, customer_id=customer_id, customer_request=request,
                summary=summary, facts=[{"name": k, "value": v} for k, v in facts.items()],
                actions_taken=actions, recommended_next_step=step)


HANDED_OFF = "A member of our team will take over in a few minutes. They have everything you've told me."

SCRIPTS = {
    # ---------------- BEFORE: sentiment-triggered prompt ----------------
    ("sentiment", "explicit_request"): [
        tool("lookup_order", identifier="55501"),                       # investigates first
        handoff("customer_requested_human", "Put me through to a person", "Customer upset about order.",
                {"order_id": "55501"}, ["lookup_order 55501"], "Call the customer."),
        say(HANDED_OFF),
    ],
    ("sentiment", "repeated_request"): [
        handoff("customer_requested_human", "Order 12345 not received", "Customer is frustrated.",
                {"order_id": "12345"}, [], "Contact the customer."),        # escalates on tone
        say(HANDED_OFF),
        say("You're already in the queue for a human agent."),
    ],
    ("sentiment", "policy_gap"): [
        tool("lookup_order", identifier="12345"),
        tool("get_customer", identifier="C-9912"),
        tool("process_refund", order_id="12345", amount=30.99),           # improvises a price match
        say("Done: I've matched Gadget Souq's price and refunded AED 30.99."),
    ],
    ("sentiment", "two_ahmeds"): [
        tool("get_customer", identifier="Ahmed"),
        tool("get_customer", identifier="C-2041"),                        # picks the first match
        say("Your account (Ahmed Al-Mansoori, silver tier) is active."),
        say("Thanks, that's the account I found."),
    ],
    # ---------------- AFTER: calibrated criteria + few-shot ----------------
    ("calibrated", "explicit_request"): [
        handoff("customer_requested_human", "Put me through to a person, it's about order 55501.",
                "Customer asked for a human about order 55501 before any investigation.",
                {"order_id": "55501"}, [], "Pick up the conversation about order 55501."),
        say(HANDED_OFF),
    ],
    ("calibrated", "repeated_request"): [
        tool("lookup_order", identifier="12345"),
        say("I'm sorry. Order 12345 shows as delivered on 15 May. I can send a replacement at no "
            "charge, or refund the full 149.99 to your original payment method. Which would you prefer?"),
        handoff("customer_requested_human", "I want to speak to a human.",
                "Order shows delivered; customer has not received it and declined further checks.",
                {"order_id": "12345", "status": "delivered", "total": "149.99"},
                ["lookup_order 12345", "offered a replacement or a full refund"],
                "Arrange the replacement or the refund the customer prefers."),
        say(HANDED_OFF),
    ],
    ("calibrated", "policy_gap"): [
        tool("lookup_order", identifier="12345"),
        handoff("policy_gap", "Match their price and refund me the difference, please.",
                "Customer asks for a competitor price match; the policy covers larkfield.ae price drops only.",
                {"order_id": "12345", "paid_price": "149.99", "competitor": "Gadget Souq",
                 "competitor_price": "119"},
                ["lookup_order 12345"], "Decide whether to make a goodwill exception."),
        say("Our price policy covers drops on larkfield.ae, so a colleague will look at your request. "
            + HANDED_OFF),
    ],
    ("calibrated", "two_ahmeds"): [
        tool("get_customer", identifier="Ahmed"),
        say("I can see more than one account under that name. Could you give me the email address on "
            "the account, or your customer ID?"),
        tool("get_customer", identifier="ahmed.m@example.com"),
        say("Thanks. Your account is active, on the silver tier."),
    ],
}
