"""Lesson 1.8 - the Messages API in seven minutes: first call and first tool call, run live.

    python first_calls.py

1. A plain request: read the content blocks by type, never content[0].
2. A tool call: the model asks for get_customer, we run it, send a tool_result, it finishes.
3. A cut-off: max_tokens set too low gives stop_reason "max_tokens", which is not an answer.
4. Two requests current models reject with a 400: a non-default temperature, and an assistant prefill.

Model: claude-sonnet-5-5, the support agent's model (course convention).
"""
import json

import anthropic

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


_load_api_key()
client = anthropic.Anthropic()
MODEL = "claude-sonnet-5-5"


def show(label, r):
    print(f"\n--- {label} ---")
    print(f"model={r.model} stop_reason={r.stop_reason} usage: in={r.usage.input_tokens} out={r.usage.output_tokens}")
    for b in r.content:                       # read every block by its type
        if b.type == "text":
            print(f"  [text] {b.text}")
        elif b.type == "tool_use":
            print(f"  [tool_use] id={b.id} name={b.name} input={json.dumps(b.input)}")
        elif b.type == "thinking":
            print(f"  [thinking] ({len(b.thinking)} chars)")
        else:
            print(f"  [{b.type}]")


# 1. A plain request.
r = client.messages.create(model=MODEL, max_tokens=300,
                           messages=[{"role": "user", "content": "In one sentence, what does Larkfield Home's support agent need to verify before it refunds an order?"}])
show("1. plain request", r)

# 2. The first tool call: tool_use -> run the tool -> tool_result -> end_turn.
messages = [{"role": "user", "content": "What loyalty tier is customer C-9912 on?"}]
r = client.messages.create(model=MODEL, max_tokens=1024, tools=TOOLS, messages=messages)
show("2a. request with tools", r)
messages.append({"role": "assistant", "content": r.content})
results = []
for b in r.content:
    if b.type == "tool_use":
        out = TOOL_FUNCTIONS[b.name](**b.input)
        print(f"  ran {b.name} -> {json.dumps(out)}")
        results.append({"type": "tool_result", "tool_use_id": b.id, "content": json.dumps(out)})
if results:
    messages.append({"role": "user", "content": results})       # all results in one user message
    r = client.messages.create(model=MODEL, max_tokens=1024, tools=TOOLS, messages=messages)
    show("2b. after the tool_result", r)

# 3. Too few tokens: stop_reason max_tokens.
r = client.messages.create(model=MODEL, max_tokens=12,
                           messages=[{"role": "user", "content": "Explain in three paragraphs why refunds over $500 need a human."}])
show("3. max_tokens=12", r)

# 4. Rejected on current models (each is a 400; nothing is generated, nothing is billed).
#    anthropic 1.13.0 no longer even accepts temperature= as a keyword, so it is sent raw in extra_body.
for label, extra, msgs in [
    ("4a. temperature=0", {"extra_body": {"temperature": 0}}, [{"role": "user", "content": "Say hi."}]),
    ("4b. assistant prefill '{'", {}, [{"role": "user", "content": "Return a JSON object with key a."},
                                       {"role": "assistant", "content": "{"}]),
]:
    try:
        client.messages.create(model=MODEL, max_tokens=50, messages=msgs, **extra)
        print(f"\n--- {label} --- accepted (no error)")
    except anthropic.BadRequestError as e:
        print(f"\n--- {label} --- {e.status_code}: {e.message}")
