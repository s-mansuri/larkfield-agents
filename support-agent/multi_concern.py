# Lesson 2.10: a message with several concerns. Decompose it into items, establish the shared
# case facts ONCE, investigate the items in parallel with those facts, then write ONE resolution
# that a check in code can hold to "every item answered".
import json
from concurrent.futures import ThreadPoolExecutor

from hooks import post_tool_use, record_state
from mock_tools import TOOL_FUNCTIONS
from subagents import run_subagent

def _load_api_key():
    """Set ANTHROPIC_API_KEY, and nothing else, from larkfield-agents/.env if it is not already set.

    Never a bare load_dotenv(): that walks up the tree and loads every variable in any parent .env.
    MOCK=1 runs need no key, so this does nothing for them.
    """
    import os
    from pathlib import Path
    if os.environ.get("MOCK") == "1" or os.environ.get("ANTHROPIC_API_KEY"):
        return
    root = next((d for d in Path(__file__).resolve().parents if (d / "requirements.txt").is_file()), None)
    env = root / ".env" if root else None
    if env and env.is_file():
        for line in env.read_text().splitlines():
            if line.startswith("ANTHROPIC_API_KEY="):
                os.environ["ANTHROPIC_API_KEY"] = line.split("=", 1)[1].strip().strip("'\"")
                return


DECOMPOSER_MODEL = "claude-haiku-5-5"     # forced tool_choice is a Haiku 5.5 job in this course
RESOLVER_MODEL = "claude-sonnet-5-5"

RECORD_CONCERNS = {
    "name": "record_concerns",
    "description": ("Record every distinct concern in the customer's message, one item per concern. "
                    "Include requests made in passing or in a P.S., and stated preferences or constraints "
                    "(for example how the customer wants to be contacted): each is its own item."),
    "input_schema": {
        "type": "object",
        "properties": {
            "customer_identifier": {"type": ["string", "null"],
                                    "description": "Customer ID ('C-' + 4 digits) or email, if the customer gave one."},
            "concerns": {"type": "array", "items": {
                "type": "object",
                "properties": {
                    "id": {"type": "string", "description": "c1, c2, ... in the order raised"},
                    "kind": {"type": "string", "enum": ["order_status", "refund", "account", "other"]},
                    "summary": {"type": "string"},
                    "order_id": {"type": ["string", "null"]},
                    "amount": {"type": ["number", "null"]},
                },
                "required": ["id", "kind", "summary", "order_id", "amount"]}},
        },
        "required": ["customer_identifier", "concerns"],
    },
}

ROLE_FOR_KIND = {"order_status": "order_specialist", "refund": "refund_specialist",
                 "account": "account_specialist", "other": "account_specialist"}


def decompose(client, message):
    """Step 1. A forced tool call on Haiku 5.5 returns the items as data, not prose."""
    r = client.messages.create(model=DECOMPOSER_MODEL, max_tokens=1024, tools=[RECORD_CONCERNS],
                               tool_choice={"type": "tool", "name": "record_concerns"},
                               messages=[{"role": "user", "content": message}])
    call = next(b for b in r.content if b.type == "tool_use")
    return call.input


def shared_case_facts(plan):
    """Step 2. Look the customer and every mentioned order up ONCE, in code. Every investigator
    gets the same facts, so no two items can disagree about who the customer is or what an order says."""
    facts, state = {"customer": None, "orders": {}}, {}
    if plan.get("customer_identifier"):
        c = post_tool_use("get_customer", {}, TOOL_FUNCTIONS["get_customer"](plan["customer_identifier"]))
        record_state("get_customer", c, state)
        facts["customer"] = c
    for item in plan["concerns"]:
        oid = item.get("order_id")
        if oid and oid not in facts["orders"]:
            facts["orders"][oid] = post_tool_use("lookup_order", {}, TOOL_FUNCTIONS["lookup_order"](oid))
    facts["verified_customer_id"] = state.get("verified_customer_id")
    return facts


def brief_for(item, facts):
    """A self-contained brief: the item, the shared facts, and what 'done' looks like."""
    return (f"Concern {item['id']} ({item['kind']}): {item['summary']}\n"
            f"Shared case facts, already verified by the desk (do not contradict them):\n"
            f"{json.dumps(facts, indent=1)}\n"
            f"Resolve only this concern. Return JSON: "
            f'{{"id": "{item["id"]}", "outcome": "resolved|needs_human|cannot_resolve", "detail": "..."}}')


def investigate(plan, facts, parallel=True):
    """Step 3. One isolated specialist per item, all at once."""
    jobs = [(ROLE_FOR_KIND[i["kind"]], brief_for(i, facts)) for i in plan["concerns"]]
    if not parallel:
        return [run_subagent(role, brief) for role, brief in jobs]
    with ThreadPoolExecutor() as pool:
        return list(pool.map(lambda job: run_subagent(*job), jobs))


def resolve(client, message, plan, findings):
    """Step 4. One reply that answers every item, plus a machine-checkable index of what it covered."""
    r = client.messages.create(
        model=RESOLVER_MODEL, max_tokens=2048,
        system=("You write Larkfield Home's single reply to a customer who raised several concerns. "
                "Answer every concern in the order raised. Then, on the last line, write "
                "COVERED: followed by the concern ids you answered, comma-separated."),
        messages=[{"role": "user", "content":
                   f"Customer message:\n{message}\n\nConcerns:\n{json.dumps(plan['concerns'])}\n\n"
                   f"Findings, one per concern:\n" + "\n".join(findings)}])
    if r.stop_reason != "end_turn":
        raise RuntimeError(f"resolver stopped with {r.stop_reason}")
    return "".join(b.text for b in r.content if b.type == "text")


def uncovered(plan, reply):
    """The check. The item list is data, so code can hold the reply to it."""
    covered_line = next((ln for ln in reversed(reply.splitlines()) if ln.startswith("COVERED:")), "")
    covered = {c.strip() for c in covered_line.removeprefix("COVERED:").split(",") if c.strip()}
    return [i["id"] for i in plan["concerns"] if i["id"] not in covered]


def handle(client, message):
    plan = decompose(client, message)
    facts = shared_case_facts(plan)
    findings = investigate(plan, facts)
    reply = resolve(client, message, plan, findings)
    missing = uncovered(plan, reply)
    return {"plan": plan, "findings": findings, "reply": reply, "missing": missing}


THREE_ISSUE_MESSAGE = (
    "Hi, it's Alex Wong (alex.wong@example.com). Three things. My laptop order 55501 came with a cracked "
    "screen and I want my money back, all $1,299. Also, has my headphones order 12345 actually been "
    "delivered? The tracking page is blank. And my account page says silver but I'm sure I'm gold."
)

# Harder case (added after the first live run, 2026-10-12): on THREE_ISSUE_MESSAGE the single loop
# answered all three items, so "coverage was luck" had no visible failure. Six concerns, two of which
# no tool can resolve, one buried in a P.S.
SIX_ISSUE_MESSAGE = (
    "Hi, it's Alex Wong (alex.wong@example.com). My laptop order 55501 came with a cracked screen and I want "
    "my money back, all $1,299. Also, has my headphones order 12345 actually been delivered? The tracking page "
    "is blank. My account page says silver but I'm sure I'm gold. While you're at it, please change my delivery "
    "address for future orders to Villa 12, Street 4, Al Barsha, and the invoice for 12345 shows the wrong VAT "
    "number, so I need a corrected copy. Thanks. P.S. Please don't phone me about any of this, email only."
)

if __name__ == "__main__":
    import anthropic
    import sys
    _load_api_key()
    message = SIX_ISSUE_MESSAGE if "--hard" in sys.argv else THREE_ISSUE_MESSAGE
    print("CUSTOMER:", message, "\n")
    if "--before" in sys.argv:        # the single loop, no item list: nothing can tell if one is dropped
        from stop_policy import run_agent_production
        print(run_agent_production(message, anthropic.Anthropic()))
        sys.exit()
    out = handle(anthropic.Anthropic(), message)
    print(json.dumps(out["plan"], indent=1))
    print("\nFINDINGS (one isolated specialist per item, run in parallel):")
    for f in out["findings"]:
        print(" ", f)
    print("\nREPLY:")
    print(out["reply"])
    print("UNANSWERED ITEMS:", out["missing"] or "none")
