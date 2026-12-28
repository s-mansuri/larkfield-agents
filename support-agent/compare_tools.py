# Compare v1 (minimal) vs v2 (proper) descriptions across three queries
# of increasing ambiguity. Shows the daylight between the two as inputs
# become less explicit.

import os

import anthropic
import tools_v1
import tools_v2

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
import recording_path  # noqa: E402,F401  (puts larkfield-agents/ on sys.path)
import recording  # noqa: E402  RECORD=1 saves this run; MOCK=1 REPLAY=1 replays it
client = recording.client("3.1-compare-tools-" + os.environ.get("DEMO_MODEL", "claude-sonnet-5-5"), anthropic.Anthropic)

TEST_QUERIES = [
    "Hi, I want to check on my order 12345 please.",
    "Hi, can you look into 12345 for me?",
    "Can you check what's happening with C-9912? I'm worried.",
    # Harder cases (lesson 3.1, live run 2026-10-12): current models route the three above correctly
    # even on V1, so these remove the cues a strong model leans on.
    "9912 again. Same problem as last time.",                                  # bare digits: customer or order?
    "alex.wong@example.com - where's the thing I bought?",                     # email + order question, no order ID
    "Please refund 55501, it arrived broken.",                                 # refund without a prior lookup
]


MODEL = os.environ.get("DEMO_MODEL", "claude-sonnet-5-5")  # exact current ID; DEMO_MODEL=claude-haiku-5-5 for the rate runs


def ask(tools_module, label, query):
    response = client.messages.create(
        model=MODEL,
        max_tokens=1024,  # room for any thinking before the tool call
        tools=tools_module.TOOLS,
        messages=[{"role": "user", "content": query}],
    )
    tool_calls = [b for b in response.content if b.type == "tool_use"]
    print(f"\n--- {label} ---")
    print(f"Query: {query}")
    print(f"stop_reason: {response.stop_reason}")
    if tool_calls:
        for tc in tool_calls:
            print(f"  -> chose tool: {tc.name}")
            print(f"  -> with input: {tc.input}")
    else:
        text = " ".join(b.text for b in response.content if b.type == "text")  # read blocks by type
        print(f"  -> chose NO tool, replied with text: {text[:140]}")


RECORD = []
for i, query in enumerate(TEST_QUERIES, start=1):
    print(f"\n{'=' * 60}")
    print(f"QUERY {i}")
    print(f"{'=' * 60}")
    ask(tools_v1, "V1 (minimal)", query)
    ask(tools_v2, "V2 (proper)", query)
