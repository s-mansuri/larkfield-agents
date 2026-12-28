"""Probe: can an Agent SDK subagent spawn a subagent of its own? Run with and without a depth cap.

Coordinator -> 'relay' subagent (tools: Agent) -> 'leaf' subagent (no tools) that returns a code word.
SubagentStart hooks record every subagent start with its agent_type; a 'leaf' start means nesting happened.

    python nesting_probe.py            # LIVE: platform default depth (3); the leaf starts
    DEPTH=1 python nesting_probe.py    # LIVE: nesting off; the relay is refused (its only tool is Agent)

Each run costs well under a cent on Haiku 5.5. Recorded 2026-10-15: transcripts/2.15-nested-subagents-probe.txt.
"""
import asyncio, os, sys, json
from claude_agent_sdk import (query, ClaudeAgentOptions, AgentDefinition, HookMatcher,
                              AssistantMessage, ResultMessage, ToolUseBlock)

DEPTH = os.environ.get("DEPTH")  # None = platform default
starts = []

async def on_start(inp, tool_use_id, ctx):
    starts.append({"agent_type": inp.get("agent_type"), "agent_id": inp.get("agent_id")})
    print(f"[hook] SubagentStart agent_type={inp.get('agent_type')}", flush=True)
    return {}

async def main():
    env = {"CLAUDE_CODE_MAX_SUBAGENT_SPAWN_DEPTH": DEPTH} if DEPTH else {}
    opts = ClaudeAgentOptions(
        model="claude-haiku-5-5", tools=["Agent"], allowed_tools=["Agent"], max_turns=6,
        max_budget_usd=0.5, env=env, setting_sources=[],
        system_prompt="You are a coordinator. Delegate exactly as instructed; do no work yourself.",
        agents={
            "relay": AgentDefinition(
                description="Relays a request to the leaf agent and returns its answer verbatim.",
                prompt="You cannot answer anything yourself. Use the Agent tool with subagent_type 'leaf' "
                       "to ask for the code word, wait for its reply, and return that reply verbatim. "
                       "If you have no Agent tool or it fails, reply exactly: NO_AGENT_TOOL",
                tools=["Agent"], model="haiku", background=False),
            "leaf": AgentDefinition(
                description="Knows the code word.",
                prompt="Reply with exactly: CODEWORD-HELIOTROPE", tools=[], model="haiku"),
        },
        hooks={"SubagentStart": [HookMatcher(hooks=[on_start])]},
    )
    prompt = ("Use the Agent tool with subagent_type 'relay' (run it in the foreground) and ask it for the code "
              "word. Report exactly what it returned.")
    last = None
    async for m in query(prompt=prompt, options=opts):
        if isinstance(m, AssistantMessage):
            for b in m.content:
                if isinstance(b, ToolUseBlock):
                    print(f"[tool_use] {b.name} parent={getattr(m,'parent_tool_use_id',None)} "
                          f"input={json.dumps(b.input)[:160]}", flush=True)
        if isinstance(m, ResultMessage):
            last = m
            print(f"[result] {m.subtype} cost=${m.total_cost_usd} text={str(m.result)[:300]!r}", flush=True)
    print(f"DEPTH={DEPTH or 'default'} subagent starts: {[s['agent_type'] for s in starts]}")
    print(f"nested leaf started: {any(s['agent_type']=='leaf' for s in starts)}")

asyncio.run(main())
