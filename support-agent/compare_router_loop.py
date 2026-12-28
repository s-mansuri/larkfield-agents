# Lesson 2.4 demo: the same queries through the decision tree (offline) and the model-driven loop (live).
# MOCK=1 runs only the tree half, which needs no key.
import os

from router import QUERIES, run_tree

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


if __name__ == "__main__":
    live = os.environ.get("MOCK") != "1"
    if live:
        import anthropic
        from stop_policy import run_agent_production
        _load_api_key()
        client = anthropic.Anthropic()
    for q in QUERIES:
        print(f"\n=== {q}")
        tree = run_tree(q)
        print("TREE :", tree.get("reply") or [(n, r.get("error") or r.get("status")) for n, _, r in tree["calls"]])
        if live:
            out = run_agent_production(q, client)
            print(f"LOOP : [{out.status}, {out.iterations} iterations] {out.text}")
