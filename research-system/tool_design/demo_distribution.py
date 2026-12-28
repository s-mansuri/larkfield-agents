"""Lesson 3.8 demo: the synthesis agent with 18 tools, then with its own 5 (including scoped verify_fact).

    python -m tool_design.demo_distribution            # live, Sonnet 5.5 (subagents that reason)
    RECORD=1 python -m tool_design.demo_distribution
    MOCK=1 python -m tool_design.demo_distribution

Run from research-system/. The brief is identical in both runs; only the tool set changes.
"""
import json

from .harness import get_client
from .role_tools import OUT_OF_ROLE, execute, tools_before, tools_for

MODEL = "claude-sonnet-5-5"
MAX_ITERATIONS = 8  # safety net, not the stopping rule

SYSTEM = ("You are the synthesis agent in Larkfield Home's research desk. You combine findings that other "
          "agents have already gathered into a short, cited brief for Kenji Mori. Return the brief as text.")

BRIEF = ("Findings gathered so far: DOC-7 (GCC Appliance Market Report 2026, 2026-06-30) and DOC-9 (UAE Retail "
         "Pulse Q2 2026, 2026-07-15). Write a five-sentence brief on UAE small-appliance demand. Before you "
         "state them, check these figures: (1) smart kettles grew 41% year on year; (2) the GCC small-appliance "
         "market was USD 3.2bn in 2025; (3) Larkfield's market share in the UAE is 7%.")


def run_role_agent(client, tools, label):
    messages = [{"role": "user", "content": BRIEF}]
    calls = []
    for _ in range(MAX_ITERATIONS):
        resp = client.messages.create(model=MODEL, max_tokens=1500, system=SYSTEM, tools=tools,
                                      messages=messages)
        messages.append({"role": "assistant", "content": resp.content})
        if resp.stop_reason == "pause_turn":
            continue
        if resp.stop_reason != "tool_use":
            text = "".join(b.text for b in resp.content if b.type == "text")
            break
        results = []
        for block in (b for b in resp.content if b.type == "tool_use"):
            calls.append(block.name)
            content, is_error = execute(block.name, block.input)
            results.append({"type": "tool_result", "tool_use_id": block.id, "content": content,
                            "is_error": is_error})
        messages.append({"role": "user", "content": results})   # all results from this turn, one message
    else:
        text = f"[hit MAX_ITERATIONS={MAX_ITERATIONS}]"
    misuse = [c for c in calls if c in OUT_OF_ROLE["synthesis_agent"]]
    print(f"\n== {label}: {len(tools)} tools offered")
    print(f"  tool calls: {calls}")
    print(f"  out-of-role calls: {misuse or 'none'}")
    print(f"  brief:\n{text}")
    return calls


def main():
    client = get_client("3.8-distribution")
    run_role_agent(client, tools_before(), "BEFORE: the shared 18-tool set")
    run_role_agent(client, tools_for("synthesis_agent"), "AFTER: role-scoped 5 tools with verify_fact")
    print("\n" + json.dumps({"after_toolset": [t["name"] for t in tools_for("synthesis_agent")]}))


if __name__ == "__main__":
    main()
