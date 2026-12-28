import json, os
SESSION_DIR = "sessions"

def _to_json(obj):
    """SDK content blocks are pydantic models, not dicts — dump them (keeps thinking signatures)."""
    if hasattr(obj, "model_dump"):
        return obj.model_dump(exclude_none=True)
    raise TypeError(f"Cannot serialise {type(obj).__name__}")

def save_session(name, messages):
    """Persist a conversation to a named slot on disk."""
    os.makedirs(SESSION_DIR, exist_ok=True)
    with open(f"{SESSION_DIR}/{name}.json", "w") as f:
        json.dump(messages, f, default=_to_json)     # the whole conversation -> a named file
    print(f"  [session] saved '{name}' ({len(messages)} turns)")

def resume_session(name):
    """Load a named session back so you can keep appending to it (the --resume idea)."""
    with open(f"{SESSION_DIR}/{name}.json") as f:
        return json.load(f)

def fork_saved_session(name, new_name):
    """Copy a saved baseline into an independent branch (the idea behind the SDK's fork_session; renamed so the two never clash)."""
    baseline = resume_session(name)                  # load the shared starting point
    save_session(new_name, baseline)                 # write a separate copy under a new name
    return resume_session(new_name)                  # the two now evolve independently
