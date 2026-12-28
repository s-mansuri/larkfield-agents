"""Lesson 3.10, agent-workflow half: the support agent using larkfield-orders through the Agent SDK.

The same server Claude Code launches from .mcp.json, passed in code. Run from mcp-server/:
    python sdk_agent.py "What's the status of order 55501?"
"""
import asyncio
import os
import sys
from pathlib import Path

from claude_agent_sdk import ClaudeAgentOptions, ResultMessage, SystemMessage, query

HERE = Path(__file__).resolve().parent


def options():
    return ClaudeAgentOptions(
        model="claude-sonnet-5-5",                     # the support agent's loop model
        system_prompt="You are Larkfield Home's support agent. Be concise.",
        mcp_servers={
            "larkfield-orders": {
                "command": sys.executable,
                "args": ["-m", "larkfield_orders"],
                "env": {"LARKFIELD_ACCESS": os.environ.get("LARKFIELD_ACCESS", "read-only"),
                        "PYTHONPATH": str(HERE)},
            }
        },
        tools=[],                                       # no built-ins: the MCP tools are the whole surface
        allowed_tools=["mcp__larkfield-orders__*"],     # auto-approve this server's tools, nothing else
        permission_mode="dontAsk",
        setting_sources=[],                             # do not also load .mcp.json from the project
        max_turns=8,
    )


async def main(prompt):
    import json
    from claude_agent_sdk import AssistantMessage, ToolResultBlock, ToolUseBlock, UserMessage
    print(f"USER: {prompt}")
    async for message in query(prompt=prompt, options=options()):
        if isinstance(message, SystemMessage) and message.subtype == "init":
            print("MCP servers:", message.data.get("mcp_servers"))
        elif isinstance(message, AssistantMessage):
            for b in message.content:
                if isinstance(b, ToolUseBlock):
                    print(f"  tool_use {b.name}({json.dumps(b.input)})")
        elif isinstance(message, UserMessage) and isinstance(message.content, list):
            for b in message.content:
                if isinstance(b, ToolResultBlock):
                    body = b.content if isinstance(b.content, str) else json.dumps(b.content)
                    print(f"  result is_error={b.is_error} {body[:300]}")
        if isinstance(message, ResultMessage):
            print(message.result)


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1] if len(sys.argv) > 1 else "What's the status of order 55501?"))
