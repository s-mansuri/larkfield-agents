"""Model IDs for the extraction package (course convention, CORRECTIONS §2)."""

# Bulk extraction, and every demo of forced or "any" tool_choice. Haiku 5.5 still
# accepts both modes; Opus 5.5, Sonnet 5.5 and Fable 5.2 return a 400 for them.
EXTRACTION_MODEL = "claude-haiku-5-5"
# The enrichment agent loop (lesson 6.7's second step) runs on Sonnet 5.5.
AGENT_MODEL = "claude-sonnet-5-5"
# Shown only in the current-platform variants that run on a larger model.
LARGE_MODEL = "claude-opus-5-5"

FORCED_TOOL_CHOICE_OK = {EXTRACTION_MODEL}


def check_tool_choice(model, tool_choice):
    """Fail in our code, with a reason, before the API fails with a 400."""
    if tool_choice and tool_choice.get("type") in ("any", "tool") and model not in FORCED_TOOL_CHOICE_OK:
        raise ValueError(
            f"tool_choice {tool_choice['type']!r} is rejected by {model}; use auto + strict "
            "tools + a prompt naming the tool, or output_config.format"
        )
