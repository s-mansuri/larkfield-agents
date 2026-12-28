# Lesson 4.5: the support loop with escalate_to_human, run over a multi-turn conversation.
# The client is injected, so the same loop runs against the real API (LIVE=1) or a scripted fake.
import json

import mock_tools_m4
from escalation import ESCALATE_TOOL, GET_CUSTOMER_TOOL, PROMPTS, after_escalation_gate
from hooks import post_tool_use, pre_tool_use, record_state
from tools_v2 import TOOLS as TOOLS_V2

MODEL = __import__("os").environ.get("DEMO_MODEL", "claude-sonnet-5-5")  # agent loop model (course convention); tool_choice stays auto
MAX_ITERATIONS = 8                   # safety net per customer turn, not the stopping rule

TOOLS = [GET_CUSTOMER_TOOL] + [t for t in TOOLS_V2 if t["name"] != "get_customer"] + [ESCALATE_TOOL]


def _is_error(result):
    return isinstance(result, dict) and (bool(result.get("isError")) or "error" in result)


def run_turn(client, system, messages, state, events, tool_functions=None):
    """Run the loop for ONE customer message (already appended to `messages`)."""
    tool_functions = tool_functions or mock_tools_m4.TOOL_FUNCTIONS
    for _ in range(MAX_ITERATIONS):
        resp = client.messages.create(model=MODEL, max_tokens=1024, system=system,
                                      tools=TOOLS, messages=messages)
        messages.append({"role": "assistant", "content": resp.content})
        if resp.stop_reason == "pause_turn":
            continue
        if resp.stop_reason != "tool_use":
            text = "".join(b.text for b in resp.content if b.type == "text")
            events.append({"type": "reply", "text": text, "stop_reason": resp.stop_reason})
            return text
        results = []
        for tu in [b for b in resp.content if b.type == "tool_use"]:
            events.append({"type": "tool_call", "name": tu.name, "input": dict(tu.input)})
            blocked, result = after_escalation_gate(tu.name, state)
            if not blocked:
                blocked, result = pre_tool_use(tu.name, tu.input, state)   # Domain 1 gates
            if not blocked:
                result = post_tool_use(tu.name, tu.input, tool_functions[tu.name](**tu.input))
                record_state(tu.name, result, state)
                if tu.name == "escalate_to_human" and result.get("status") == "escalated":
                    state["escalated"] = result["ticket_id"]
            events.append({"type": "tool_result", "name": tu.name, "result": result, "blocked": blocked})
            results.append({"type": "tool_result", "tool_use_id": tu.id, "content": json.dumps(result),
                            "is_error": blocked or _is_error(result)})
        messages.append({"role": "user", "content": results})        # all results, one message
    events.append({"type": "reply", "text": "[iteration cap]", "stop_reason": "cap"})
    return "[iteration cap]"


def run_conversation(client, customer_turns, prompt_version="calibrated"):
    """Play several customer messages in order; return the event log the scorer reads."""
    system = PROMPTS[prompt_version]
    messages, state, events = [], {}, []
    for i, text in enumerate(customer_turns):
        events.append({"type": "customer", "turn": i, "text": text})
        messages.append({"role": "user", "content": text})
        run_turn(client, system, messages, state, events)
    return events
