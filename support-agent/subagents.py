import json
from concurrent.futures import ThreadPoolExecutor

import anthropic
from tools_v2 import TOOLS
from mock_tools import TOOL_FUNCTIONS
from hooks import pre_tool_use, post_tool_use, record_state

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


_load_api_key()
client = anthropic.Anthropic()

COORDINATOR_MODEL = "claude-opus-5-5"   # synthesis + routing judgement

AGENT_DEFINITIONS = {
    "order_specialist":   {"tools": ["lookup_order"],  "model": "claude-haiku-5-5",   # cheap lookup worker
                           "system": "Order-status specialist. Use your tools, report concisely."},
    "account_specialist": {"tools": ["get_customer"], "model": "claude-haiku-5-5",
                           "system": "Account specialist. Use your tools, report concisely."},
    "refund_specialist":  {"tools": ["get_customer", "process_refund"], "model": "claude-sonnet-5-5",
                           "system": ("Refund specialist. The order id and amount are in your brief — do not look "
                                      "anything up. Call get_customer to verify, then process_refund. Report concisely.")},
}

def run_subagent(role, brief):
    """Spawn an isolated subagent: fresh context, restricted tools, condensed text return."""
    spec = AGENT_DEFINITIONS[role]
    tools = [t for t in TOOLS if t["name"] in spec["tools"]]   # TOOL RESTRICTION (only this role's tools)
    messages = [{"role": "user", "content": brief}]            # FRESH context — no coordinator history
    state = {}                                                 # own hook state — verification can't be inherited
    for _ in range(8):
        resp = client.messages.create(model=spec["model"], max_tokens=1024,
                                       system=spec["system"], tools=tools, messages=messages)
        messages.append({"role": "assistant", "content": resp.content})
        if resp.stop_reason == "pause_turn":
            continue
        if resp.stop_reason != "tool_use":
            text = "".join(b.text for b in resp.content if b.type == "text")
            if resp.stop_reason == "end_turn":
                return text
            # tell the coordinator what went wrong instead of passing a truncated answer off as complete
            return json.dumps({"status": "subagent_incomplete", "role": role,
                               "stop_reason": resp.stop_reason, "partial": text})
        results = []
        for tu in [b for b in resp.content if b.type == "tool_use"]:
            blocked, sub = pre_tool_use(tu.name, tu.input, state)
            result = sub if blocked else post_tool_use(tu.name, tu.input, TOOL_FUNCTIONS[tu.name](**tu.input))
            if not blocked:
                record_state(tu.name, result, state)
            results.append({"type": "tool_result", "tool_use_id": tu.id, "content": json.dumps(result),
                            "is_error": blocked or "error" in result})
        messages.append({"role": "user", "content": results})
    return json.dumps({"status": "subagent_incomplete", "role": role, "reason": "iteration cap"})

DISPATCH_TOOL = {
    "name": "dispatch_subagent",
    "description": ("Delegate a subtask to a specialist subagent. Roles: order_specialist (order status; needs an "
                    "order id), account_specialist (account/tier; needs a customer id), refund_specialist (processes "
                    "a refund; brief MUST include order id and amount). Subagents share no memory — put every fact in 'brief'."),
    "input_schema": {"type": "object",
        "properties": {"role": {"type": "string", "enum": list(AGENT_DEFINITIONS.keys())},
                       "brief": {"type": "string", "description": "Complete, self-contained instructions and facts."}},
        "required": ["role", "brief"]}}

COORDINATOR_SYSTEM = ("You are a customer-support coordinator. You hold no customer tools yourself; you delegate with "
                      "dispatch_subagent. Dispatch only the specialists a request needs. Each subagent has no memory of "
                      "this conversation, so every brief must be self-contained. When you have the findings, write one reply.")

def run_coordinator(user_query):
    """The hub: decide which subagents to invoke, brief each, aggregate their returns."""
    messages = [{"role": "user", "content": user_query}]
    for _ in range(6):
        resp = client.messages.create(model=COORDINATOR_MODEL, max_tokens=1500,
                                       system=COORDINATOR_SYSTEM, tools=[DISPATCH_TOOL], messages=messages)
        messages.append({"role": "assistant", "content": resp.content})
        if resp.stop_reason == "pause_turn":
            continue
        if resp.stop_reason != "tool_use":
            return "".join(b.text for b in resp.content if b.type == "text")   # editor wrote the reply
        dispatches = [b for b in resp.content if b.type == "tool_use"]          # one or many dispatches
        for tu in dispatches:
            print(f"  -> dispatch {tu.input['role']}")
        with ThreadPoolExecutor() as pool:                                      # run this turn's workers in parallel
            condensed = list(pool.map(lambda tu: run_subagent(tu.input["role"], tu.input["brief"]), dispatches))
        results = [{"type": "tool_result", "tool_use_id": tu.id, "content": c}
                   for tu, c in zip(dispatches, condensed)]
        messages.append({"role": "user", "content": results})                   # all results, ONE message
    return "[coordinator hit dispatch cap]"
