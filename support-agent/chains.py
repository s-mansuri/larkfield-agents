import anthropic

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

# A chain is a FIXED list of stations; each station's text output feeds the next.
TRIAGE_CHAIN = [
    {"name": "classify", "model": "claude-haiku-5-5",   # classification is a cheap-model job
     "system": "Classify the customer message: category + urgency. Be terse.",
     "prompt": "Customer message:\n{context}"},
    {"name": "plan",     "system": "Given a classification, list the resolution steps. Be terse.",
     "prompt": "Classification:\n{context}"},
    {"name": "draft",    "system": "Given a resolution plan, write a short, warm customer reply.",
     "prompt": "Resolution plan:\n{context}"},
]

def run_chain(steps, context):
    """Fixed prompt-chaining pipeline: predetermined steps, each feeding the next."""
    for step in steps:                                  # FIXED order, built in — no model picks the route
        resp = client.messages.create(model=step.get("model", MODEL), max_tokens=1024,
                                       system=step["system"],
                                       messages=[{"role": "user", "content": step["prompt"].format(context=context)}])
        if resp.stop_reason != "end_turn":              # a truncated station must not feed the next one silently
            raise RuntimeError(f"chain step '{step['name']}' stopped with {resp.stop_reason}")
        context = "".join(b.text for b in resp.content if b.type == "text")   # this step's output = next step's input
        print(f"  [chain] {step['name']} -> done")
    return context
