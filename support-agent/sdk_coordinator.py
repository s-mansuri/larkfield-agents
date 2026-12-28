# Session 3, Agent SDK version: the coordinator spawns subagents through the Agent tool (the exam's "Task" tool).
import asyncio

from claude_agent_sdk import AgentDefinition, ClaudeAgentOptions, HookMatcher, ResultMessage, query
from sdk_support import SUPPORT, TOOL_NAMES, _deny, make_hooks

# Live finding (three runs, 2026-10-12, SDK 0.2.165 / bundled CLI 2.1.294): every subagent was launched
# ASYNCHRONOUSLY ("Async agent launched successfully"), even with AgentDefinition(background=False). The
# coordinator's first ResultMessage is therefore an interim reply written before the findings exist; the
# query keeps streaming, and a later ResultMessage carries the answer built from all three. Read the LAST
# ResultMessage, never the first. Opus also spent a turn on a throwaway "noop" Agent call while it waited.
AGENTS = {
    "order_specialist": AgentDefinition(
        description="Order-status specialist. Use for order status questions; needs an order id.",
        prompt="Order-status specialist. Use your tools, report concisely.",
        tools=["mcp__support__lookup_order"], model="haiku"),
    "account_specialist": AgentDefinition(
        description="Account specialist. Use for account status or tier; needs a customer id.",
        prompt="Account specialist. Use your tools, report concisely.",
        tools=["mcp__support__get_customer"], model="haiku"),
    "refund_specialist": AgentDefinition(
        description="Processes a refund. The brief MUST include customer id, order id and amount.",
        prompt=("Refund specialist. The order id and amount are in your brief — do not look anything up. "
                "Call get_customer to verify, then process_refund. Report concisely."),
        tools=["mcp__support__get_customer", "mcp__support__process_refund"], model="sonnet"),
}

COORDINATOR_SYSTEM = ("You are a customer-support coordinator. You hold no customer tools yourself; you delegate "
                      "with the Agent tool. Dispatch only the specialists a request needs, in parallel where they are "
                      "independent. Each subagent sees only the prompt you write, so every brief must be "
                      "self-contained. When you have the findings, write one reply.")

async def coordinator_has_no_customer_tools(input_data, tool_use_id, context):
    """Structural restriction: on the main thread (no agent_id) the coordinator may not call backend tools."""
    if input_data.get("agent_id") is None:
        return _deny("The coordinator delegates; it does not call customer tools directly.")
    return {}

def options():
    hooks = make_hooks()
    hooks["PreToolUse"].insert(0, HookMatcher(matcher="mcp__support__.*", hooks=[coordinator_has_no_customer_tools]))
    return ClaudeAgentOptions(
        model="claude-opus-5-5",
        system_prompt=COORDINATOR_SYSTEM,
        agents=AGENTS,
        mcp_servers={"support": SUPPORT},
        tools=["Agent"],                          # the only built-in tool: spawn a subagent
        allowed_tools=["Agent", *TOOL_NAMES],     # "Agent" must be allowed or no subagent can be spawned
        permission_mode="dontAsk",
        hooks=hooks,
        max_turns=12,
    )

async def main(prompt):
    """Trace: the init tool list, each Agent dispatch, each subagent tool call, timings, the reply."""
    import json, time
    from claude_agent_sdk import AssistantMessage, SystemMessage, UserMessage, ToolResultBlock, ToolUseBlock
    t0, started = time.monotonic(), {}
    stamp = lambda: f"[{time.monotonic() - t0:6.2f}s]"
    print(f"USER: {prompt}")
    async for message in query(prompt=prompt, options=options()):
        if isinstance(message, SystemMessage) and message.subtype == "init":
            print(f"{stamp()} init tools: {message.data.get('tools')}")
        elif isinstance(message, AssistantMessage):
            who = "subagent" if message.parent_tool_use_id else "coordinator"
            for b in message.content:
                if isinstance(b, ToolUseBlock):
                    if b.name in ("Agent", "Task"):
                        started[b.id] = time.monotonic()
                        print(f"{stamp()} {who} -> {b.name}(subagent_type={b.input.get('subagent_type')!r}) "
                              f"brief={b.input.get('prompt')!r}")
                    else:
                        print(f"{stamp()} {who} ({message.model}) tool_use {b.name}({json.dumps(b.input)})")
        elif isinstance(message, UserMessage) and isinstance(message.content, list):
            for b in message.content:
                if isinstance(b, ToolResultBlock) and b.tool_use_id in started:
                    body = b.content if isinstance(b.content, str) else json.dumps(b.content)
                    print(f"{stamp()} Agent result after {time.monotonic() - started[b.tool_use_id]:.2f}s: {body[:300]}")
        elif isinstance(message, ResultMessage):
            print(f"\n{stamp()} RESULT ({message.subtype}, {message.num_turns} turns, ${message.total_cost_usd}):\n{message.result}")

if __name__ == "__main__":
    asyncio.run(main("For customer C-9912: status of order 12345, my tier, and refund $50 on that order."))
