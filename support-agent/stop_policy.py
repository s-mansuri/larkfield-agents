# Lesson 2.3: stopping correctly. One function decides what every stop_reason means,
# and the loop branches on that decision, never on the words in the reply.
# Sources: platform.claude.com/docs/en/build-with-claude/handling-stop-reasons
#          platform.claude.com/docs/en/test-and-evaluate/strengthen-guardrails/handle-streaming-refusals
import json
import os
from dataclasses import dataclass, field

from hooks import post_tool_use, pre_tool_use, record_state
from mock_tools import TOOL_FUNCTIONS
from tools_v2 import TOOLS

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


MODEL = os.environ.get("DEMO_MODEL", "claude-sonnet-5-5")   # DEMO_MODEL=claude-haiku-5-5 for the rate runs
MAX_ITERATIONS = 10        # safety net only: reaching it is a failure to report, not a way to stop
MAX_PAUSE_RESUMES = 5      # pause_turn: resend as-is, but not for ever (the docs' example uses 5)
MAX_TOKENS_LADDER = (1024, 4096)  # one retry at a larger budget when a tool call was cut off

SYSTEM_PROMPT = (
    "You are a customer support agent for Larkfield Home, an online home-and-electronics retailer. "
    "Help customers with order status, refunds, and account questions. "
    "Always look up the order or customer before answering questions about them. "
    "Be concise and professional."
)


@dataclass
class LoopOutcome:
    """What the loop hands back. Callers branch on `status`, never on `text`."""
    status: str                 # answered | truncated | refused | halted | iteration_cap
    text: str = ""
    stop_reason: str | None = None
    iterations: int = 0
    details: dict = field(default_factory=dict)


def text_of(content):
    """Join the text blocks of a response, read by type (a response can open with a thinking block)."""
    return "\n".join(b.text for b in content if b.type == "text")


def run_tools(tool_uses, state):
    """Run every tool_use block of one turn; return ALL results for ONE user message."""
    results = []
    for tu in tool_uses:
        blocked, substitute = pre_tool_use(tu.name, tu.input, state)
        if blocked:
            result = substitute
        else:
            result = post_tool_use(tu.name, tu.input, TOOL_FUNCTIONS[tu.name](**tu.input))
            record_state(tu.name, result, state)
        results.append({"type": "tool_result", "tool_use_id": tu.id,
                        "content": json.dumps(result),
                        "is_error": bool(blocked or "error" in result)})
    return results


def run_agent_production(user_query, client, model=MODEL):
    """The 2.2 loop with every stop_reason handled explicitly."""
    messages = [{"role": "user", "content": user_query}]
    state = {}
    budget_step = 0
    pauses = 0
    nudged_empty = False

    for iteration in range(1, MAX_ITERATIONS + 1):
        response = client.messages.create(model=model, max_tokens=MAX_TOKENS_LADDER[budget_step],
                                          system=SYSTEM_PROMPT, tools=TOOLS, messages=messages)
        reason = response.stop_reason

        if reason == "tool_use":
            messages.append({"role": "assistant", "content": response.content})
            tool_uses = [b for b in response.content if b.type == "tool_use"]
            messages.append({"role": "user", "content": run_tools(tool_uses, state)})
            continue

        if reason == "end_turn":
            text = text_of(response.content)
            if not response.content and not nudged_empty:
                # Docs: an empty end_turn can follow tool results. Do not resend the same request;
                # add a NEW user message once, as the docs' last-resort pattern does.
                # (Our tool_result messages carry no trailing text, the docs' first cause.)
                messages.append({"role": "user", "content": "Please continue"})
                nudged_empty = True
                continue
            return LoopOutcome("answered", text, reason, iteration)

        if reason == "pause_turn":
            # Server tools hit their iteration limit mid-turn. Send the assistant content back unchanged.
            # Our tools are client tools, so this cannot happen until a server tool (web search) is added.
            pauses += 1
            if pauses > MAX_PAUSE_RESUMES:
                return LoopOutcome("halted", text_of(response.content), reason, iteration,
                                   {"why": f"pause_turn more than {MAX_PAUSE_RESUMES} times"})
            messages.append({"role": "assistant", "content": response.content})
            continue

        if reason == "max_tokens":
            last = response.content[-1] if response.content else None
            if last is not None and last.type == "tool_use" and budget_step + 1 < len(MAX_TOKENS_LADDER):
                # The tool call itself was cut off: its input is incomplete, so never run it.
                # Retry the SAME request (nothing appended) with a larger budget.
                budget_step += 1
                continue
            return LoopOutcome("truncated", text_of(response.content), reason, iteration,
                               {"why": "output budget exhausted; this text is not an answer"})

        if reason == "model_context_window_exceeded":
            return LoopOutcome("truncated", text_of(response.content), reason, iteration,
                               {"why": "context window full; trim history before retrying"})

        if reason == "refusal":
            # A refusal is an HTTP 200, not an exception. The refused turn is NOT appended:
            # continuing a conversation that contains it produces further refusals.
            details = getattr(response, "stop_details", None)
            category = getattr(details, "category", None) if details is not None else None
            return LoopOutcome("refused", "", reason, iteration,
                               {"category": category,
                                "next_step": "route to a human agent, or retry on a fallback model"})

        if reason == "stop_sequence":
            return LoopOutcome("answered", text_of(response.content), reason, iteration,
                               {"stop_sequence": response.stop_sequence})

        return LoopOutcome("halted", text_of(response.content), reason, iteration,
                           {"why": f"unknown stop_reason {reason!r}"})

    return LoopOutcome("iteration_cap", "", None, MAX_ITERATIONS,
                       {"why": f"no end_turn within {MAX_ITERATIONS} iterations: investigate, do not ship"})


if __name__ == "__main__":
    import os
    import sys
    if os.environ.get("MOCK") == "1":
        from fakeclient import Fake, msg
        from anthropic.types import TextBlock, ToolUseBlock
        client = Fake([
            msg([TextBlock(type="text", text="Let me check that order."),
                 ToolUseBlock(type="tool_use", id="t1", name="lookup_order", input={"identifier": "12345"})], "tool_use"),
            msg([TextBlock(type="text", text="Order 12345 was delivered on 15 May 2026.")], "end_turn"),
        ])
    else:
        import anthropic
        _load_api_key()
        client = anthropic.Anthropic()
    print(run_agent_production(" ".join(sys.argv[1:]) or "Where is order #12345?", client))
