import json
import os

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

if os.environ.get("SIGN_STRIPPED") == "1":
    # Lesson 2.7 climax: remove the "$500 requires approval" SIGN from the description, so the model has
    # no prose reason to hesitate. Only the PreToolUse gate in hooks.py is left to stop the payout.
    import copy
    TOOLS = copy.deepcopy(TOOLS)
    pr = next(t for t in TOOLS if t["name"] == "process_refund")
    pr["description"] = pr["description"].replace(
        "Refunds above $500 require human approval and will be rejected by the system. ", "")
    pr["input_schema"]["properties"]["amount"]["description"] = "Refund amount in USD (≤ order total)"
    print("[SIGN_STRIPPED=1: the $500 sentence is removed from process_refund's description]")

MODEL = "claude-sonnet-5-5"  # exact current ID, never date-suffixed
MAX_ITERATIONS = 10  # Safety net — NOT the primary termination signal.

SYSTEM_PROMPT = (
    "You are a customer support agent for an online retailer. "
    "Help customers with order status, refunds, and account questions. "
    "Always look up the order or customer before answering questions about them. "
    "Be concise and professional."
)


def run_agent(user_query: str) -> str:
    """Run the agentic loop until Claude returns end_turn."""
    messages = [{"role": "user", "content": user_query}]
    state = {}  # Session 2: fresh hook state per conversation

    print(f"\n{'=' * 60}")
    print(f"USER QUERY: {user_query}")
    print(f"{'=' * 60}")

    for iteration in range(MAX_ITERATIONS):
        print(f"\n--- Iteration {iteration + 1} ---")

        response = client.messages.create(
            model=MODEL,
            max_tokens=1024,
            system=SYSTEM_PROMPT,
            tools=TOOLS,
            messages=messages,
        )

        print(f"stop_reason: {response.stop_reason}")

        # Keep the model's whole turn (thinking, text and tool_use blocks) in history.
        messages.append({"role": "assistant", "content": response.content})

        if response.stop_reason == "end_turn":
            text_blocks = [b.text for b in response.content if b.type == "text"]
            final = "\n".join(text_blocks)
            print(f"\nFINAL RESPONSE:\n{final}")
            return final

        elif response.stop_reason == "tool_use":
            tool_uses = [b for b in response.content if b.type == "tool_use"]

            tool_results = []
            for tool_use in tool_uses:
                print(f"  Tool call: {tool_use.name}({tool_use.input})")
                blocked, substitute = pre_tool_use(tool_use.name, tool_use.input, state)
                if blocked:
                    result = substitute
                    print(f"  [PRE-HOOK BLOCKED] -> {result}")
                else:
                    result = TOOL_FUNCTIONS[tool_use.name](**tool_use.input)
                    result = post_tool_use(tool_use.name, tool_use.input, result)
                    record_state(tool_use.name, result, state)
                print(f"  Tool result: {result}")
                tool_results.append({
                    "type": "tool_result",
                    "tool_use_id": tool_use.id,
                    "content": json.dumps(result),
                    "is_error": blocked or "error" in result,
                })

            # ALL results for this turn go back in ONE user message.
            messages.append({"role": "user", "content": tool_results})

        elif response.stop_reason == "pause_turn":
            continue  # the API paused a long turn; send the conversation back unchanged to resume it

        elif response.stop_reason == "max_tokens":
            return "[Response cut off at max_tokens — raise max_tokens; do not treat this as an answer]"

        elif response.stop_reason == "refusal":
            return "[Model declined the request — route to a human agent]"

        else:
            print(f"Unexpected stop_reason: {response.stop_reason}. Halting.")
            return "[Loop halted on unexpected stop_reason]"

    return f"[Loop hit MAX_ITERATIONS={MAX_ITERATIONS} without end_turn]"


if __name__ == "__main__":
    queries = [
        "What's the status of my order 12345?",
        "Can you tell me about customer C-9912?",
        "I want a refund of $50 on order 12345.",
        "Refund the full $1,299 on order 55501.",   # exercises the $500 amount gate (lesson 2.7)
    ]
    import sys
    for q in (sys.argv[1:] or queries):
        run_agent(q)
