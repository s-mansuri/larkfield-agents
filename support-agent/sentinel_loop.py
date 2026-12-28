# Lesson 2.3, the "before": three stopping rules the exam lists as anti-patterns (Task 1.1).
# Each one decides "done" from something other than stop_reason. Run with MOCK=1 to see
# all three fail on the same scripted conversation that stop_policy.py finishes correctly.
from stop_policy import SYSTEM_PROMPT, run_tools, text_of
from tools_v2 import TOOLS

MODEL = "claude-sonnet-5-5"


def loop_until_sentinel(user_query, client, sentinel="DONE"):
    """Anti-pattern 1: ask the model to write DONE, then stop when the text contains it."""
    system = SYSTEM_PROMPT + f" When you have finished helping, write {sentinel}."
    messages = [{"role": "user", "content": user_query}]
    state = {}
    for _ in range(10):
        r = client.messages.create(model=MODEL, max_tokens=1024, system=system, tools=TOOLS, messages=messages)
        messages.append({"role": "assistant", "content": r.content})
        if sentinel in text_of(r.content):            # parses natural language to decide termination
            return {"stopped_by": "sentinel", "text": text_of(r.content), "state": state, "messages": messages}
        tool_uses = [b for b in r.content if b.type == "tool_use"]
        if tool_uses:
            messages.append({"role": "user", "content": run_tools(tool_uses, state)})
    return {"stopped_by": "cap", "state": state, "messages": messages}


def loop_until_text(user_query, client):
    """Anti-pattern 2: treat 'the reply has text' as 'the reply is finished'."""
    messages = [{"role": "user", "content": user_query}]
    state = {}
    for _ in range(10):
        r = client.messages.create(model=MODEL, max_tokens=1024, system=SYSTEM_PROMPT, tools=TOOLS, messages=messages)
        messages.append({"role": "assistant", "content": r.content})
        if text_of(r.content).strip():                 # text can sit alongside a tool_use block
            return {"stopped_by": "has_text", "text": text_of(r.content), "state": state, "messages": messages}
        tool_uses = [b for b in r.content if b.type == "tool_use"]
        messages.append({"role": "user", "content": run_tools(tool_uses, state)})
    return {"stopped_by": "cap", "state": state, "messages": messages}


def loop_until_cap(user_query, client, cap=2):
    """Anti-pattern 3: a fixed number of rounds is the stopping mechanism."""
    messages = [{"role": "user", "content": user_query}]
    state = {}
    last = None
    for _ in range(cap):                               # "two rounds is usually enough"
        last = client.messages.create(model=MODEL, max_tokens=1024, system=SYSTEM_PROMPT, tools=TOOLS, messages=messages)
        messages.append({"role": "assistant", "content": last.content})
        tool_uses = [b for b in last.content if b.type == "tool_use"]
        if tool_uses:
            messages.append({"role": "user", "content": run_tools(tool_uses, state)})
    return {"stopped_by": "cap", "text": text_of(last.content), "state": state, "messages": messages}


def scripted_refund_conversation():
    """A three-step refund the way current models often narrate it: text beside each tool call.
    Turn 1 even says 'done' about the first step, which is exactly what a sentinel check trips on."""
    from anthropic.types import TextBlock, ToolUseBlock
    from fakeclient import msg
    return [
        msg([TextBlock(type="text", text="I'll verify your account first."),
             ToolUseBlock(type="tool_use", id="t1", name="get_customer", input={"identifier": "C-9912"})], "tool_use"),
        msg([TextBlock(type="text", text="Verification DONE. Now the order."),
             ToolUseBlock(type="tool_use", id="t2", name="lookup_order", input={"identifier": "12345"})], "tool_use"),
        msg([TextBlock(type="text", text="Processing the $50 refund."),
             ToolUseBlock(type="tool_use", id="t3", name="process_refund", input={"order_id": "12345", "amount": 50})], "tool_use"),
        msg([TextBlock(type="text", text="Your $50 refund on order 12345 is processed (R-12345-001).")], "end_turn"),
    ]


if __name__ == "__main__":
    from fakeclient import Fake
    from stop_policy import run_agent_production
    q = "I'm C-9912. Please refund $50 on order 12345."
    for name, fn in [("sentinel", loop_until_sentinel), ("has text", loop_until_text), ("cap=2", loop_until_cap)]:
        out = fn(q, Fake(scripted_refund_conversation()))
        print(f"{name:9} stopped_by={out['stopped_by']:9} refund ran={'refund_processed' in str(out['messages'])}  text={out.get('text', '')!r}")
    out = run_agent_production(q, Fake(scripted_refund_conversation()))
    print(f"stop_reason loop: status={out.status} iterations={out.iterations} text={out.text!r}")
