# Session 2, Agent SDK version: the same two gates and the same normaliser as REAL SDK hooks.
# pip install claude-agent-sdk   (the package bundles the Claude Code CLI it drives)
import asyncio, json

from claude_agent_sdk import (ClaudeAgentOptions, HookMatcher, ResultMessage,
                              create_sdk_mcp_server, query, tool)
import mock_tools
from hooks import REFUND_LIMIT, TIMESTAMP_FIELDS, _to_iso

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

def _reply(data):
    """MCP tool result: JSON text, flagged with is_error when the backend reported an error."""
    return {"content": [{"type": "text", "text": json.dumps(data)}], "is_error": "error" in data}

# Descriptions abbreviated here — paste the full tools_v2.py descriptions in the build.
@tool("get_customer", "Retrieve a customer's profile by customer ID ('C-' + 4 digits) or email.", {"identifier": str})
async def get_customer(args):
    return _reply(mock_tools.get_customer(args["identifier"]))

@tool("lookup_order", "Retrieve order details by order number (4-6 digits, optional '#').", {"identifier": str})
async def lookup_order(args):
    return _reply(mock_tools.lookup_order(args["identifier"]))

@tool("process_refund", "Initiate a refund against a verified order. Input: order_id, amount (USD), and "
      "reason: why the customer wants it, in one sentence (carried into any human handoff).",
      {"order_id": str, "amount": float, "reason": str})
async def process_refund(args):
    return _reply(mock_tools.process_refund(args["order_id"], args["amount"], args.get("reason")))

SUPPORT = create_sdk_mcp_server(name="support", version="1.0.0",
                                tools=[get_customer, lookup_order, process_refund])
TOOL_NAMES = [f"mcp__support__{n}" for n in ("get_customer", "lookup_order", "process_refund")]

def _deny(reason):
    return {"hookSpecificOutput": {"hookEventName": "PreToolUse",
                                   "permissionDecision": "deny",
                                   "permissionDecisionReason": reason}}

def _json_payload(tool_response):
    """Pull our JSON back out of an MCP tool response (content-block list or {'content': [...]})."""
    blocks = tool_response.get("content", []) if isinstance(tool_response, dict) else tool_response
    for b in blocks or []:
        if isinstance(b, dict) and b.get("type") == "text":
            try:
                return json.loads(b["text"])
            except (ValueError, TypeError):
                return None
    return None

def make_hooks():
    """One state dict per sub-agent (agent_id) or main thread (None): verification is never shared."""
    states = {}

    async def refund_gate(input_data, tool_use_id, context):          # PreToolUse: Pre = prevent
        state = states.setdefault(input_data.get("agent_id"), {})
        if not state.get("verified_customer_id"):                     # GATE 1: prerequisite
            return _deny("Customer identity not verified. Call get_customer first.")
        amount = float(input_data["tool_input"].get("amount", 0))
        if amount > REFUND_LIMIT:                                     # GATE 2: ceiling -> handoff
            tin = input_data["tool_input"]
            handoff = {"customer_id": state["verified_customer_id"], "order_id": tin.get("order_id"),
                       "refund_amount": amount, "root_cause": tin.get("reason") or "not stated: ask the customer",
                       "reason": f"Refund ${amount} exceeds ${REFUND_LIMIT} limit",
                       "recommended_action": "Route to human agent for approval"}
            return _deny("ESCALATED to a human agent. Handoff: " + json.dumps(handoff))
        return {}                                                     # no opinion: the call proceeds

    async def normalise_and_record(input_data, tool_use_id, context):  # PostToolUse: Post = react
        data = _json_payload(input_data["tool_response"])
        if not isinstance(data, dict):
            return {}
        if input_data["tool_name"].endswith("get_customer") and data.get("verified"):
            states.setdefault(input_data.get("agent_id"), {})["verified_customer_id"] = data.get("customer_id")
        cleaned = {k: (_to_iso(v) if k in TIMESTAMP_FIELDS else v) for k, v in data.items()}
        return {"hookSpecificOutput": {"hookEventName": "PostToolUse",
                                       "updatedToolOutput": [{"type": "text", "text": json.dumps(cleaned)}]}}

    return {
        "PreToolUse": [HookMatcher(matcher="mcp__support__process_refund", hooks=[refund_gate])],
        "PostToolUse": [HookMatcher(matcher="mcp__support__get_customer|mcp__support__lookup_order",
                                    hooks=[normalise_and_record])],
    }

SYSTEM_PROMPT = ("You are a customer support agent for an online retailer. Help customers with order status, "
                 "refunds, and account questions. Be concise and professional.")

def options():
    return ClaudeAgentOptions(
        model="claude-sonnet-5-5",
        system_prompt=SYSTEM_PROMPT,
        mcp_servers={"support": SUPPORT},
        tools=[],                       # no built-in tools (Bash, Read, ...) — only our MCP tools
        allowed_tools=TOOL_NAMES,       # auto-approved; the PreToolUse deny still wins
        permission_mode="dontAsk",      # anything not pre-approved is denied, never prompted
        hooks=make_hooks(),
        max_turns=10,                   # safety net, not the stopping mechanism
    )

async def main(prompt):
    """Print every tool call, every tool result (as the model saw it, after the hooks) and the answer."""
    from claude_agent_sdk import AssistantMessage, UserMessage, TextBlock, ToolUseBlock, ToolResultBlock
    print(f"USER: {prompt}")
    async for message in query(prompt=prompt, options=options()):
        if isinstance(message, AssistantMessage):
            for b in message.content:
                if isinstance(b, ToolUseBlock):
                    print(f"  tool_use  {b.name}({json.dumps(b.input)})")
                elif isinstance(b, TextBlock) and b.text.strip():
                    print(f"  text      {b.text.strip()[:300]}")
        elif isinstance(message, UserMessage) and isinstance(message.content, list):
            for b in message.content:
                if isinstance(b, ToolResultBlock):
                    body = b.content if isinstance(b.content, str) else json.dumps(b.content)
                    print(f"  result    is_error={b.is_error} {body[:400]}")
        elif isinstance(message, ResultMessage):
            print(f"\nRESULT ({message.subtype}, {message.num_turns} turns, ${message.total_cost_usd}):\n{message.result}")

if __name__ == "__main__":
    asyncio.run(main("Refund the full $1,299 on order 55501 for customer C-9912."))
