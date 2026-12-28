"""One extraction, four ways (lessons 6.5 and 6.7).

  extract_prose_json   the "before": ask for JSON in prose and json.loads the text.
  extract_tool         the exam's answer: tool_use + JSON schema, the tool forced
                       with tool_choice. Runs on claude-haiku-5-5.
  extract_auto_strict  the same tool on Opus/Sonnet 5.5, where forced tool_choice
                       returns a 400: auto + strict + a prompt naming the tool.
  extract_native       today's direct route when you only want JSON back:
                       output_config.format (or client.messages.parse()).

No temperature anywhere (non-default sampling parameters return a 400 on the
current models) and no assistant prefill (also a 400). The schema is the constraint.
"""

import json

from .models import EXTRACTION_MODEL, LARGE_MODEL, check_tool_choice
from .prompts import build_prompt
from .schema import EXTRACT_INVOICE, TOOLS, Invoice

MAX_TOKENS = 8000  # Haiku 5.5 thinks by default on auto calls; leave room for it


class ExtractionError(RuntimeError):
    """The model did not return a usable extraction. Carries the reason."""


def _check_stop(resp):
    if resp.stop_reason == "max_tokens":
        raise ExtractionError("max_tokens: output may be truncated; raise max_tokens")
    if resp.stop_reason == "refusal":
        raise ExtractionError("refusal: route the document to a person")


def tool_input(resp, allowed):
    """Return (tool_name, input) for the first tool_use whose name is in `allowed`.

    Blocks are read by type, never content[0]: an auto call can start with a
    thinking or text block.
    """
    _check_stop(resp)
    for block in resp.content:
        if block.type == "tool_use" and block.name in allowed:
            return block.name, dict(block.input)
    texts = " ".join(b.text for b in resp.content if b.type == "text")[:200]
    raise ExtractionError(f"no {sorted(allowed)} call in the response; text was: {texts!r}")


def extract_prose_json(client, document, model=EXTRACTION_MODEL):
    """BEFORE (6.5): JSON requested in prose. Nothing guarantees the text parses."""
    prompt = (
        f"<document>\n{document}\n</document>\n\nExtract this invoice as JSON with keys "
        + ", ".join(EXTRACT_INVOICE["input_schema"]["properties"])
        + ". Use null for missing values."
    )
    resp = client.messages.create(
        model=model, max_tokens=MAX_TOKENS, messages=[{"role": "user", "content": prompt}]
    )
    _check_stop(resp)
    text = "".join(b.text for b in resp.content if b.type == "text")
    try:
        return json.loads(text)
    except json.JSONDecodeError as exc:
        raise ExtractionError(f"not JSON ({exc.msg} at char {exc.pos}): {text[:80]!r}") from exc


def extract_tool(client, document, tool=EXTRACT_INVOICE, model=EXTRACTION_MODEL, version="v2", few_shot=True):
    """The exam answer (6.5): tool_use + schema, the extraction tool forced."""
    tool_choice = {"type": "tool", "name": tool["name"]}
    check_tool_choice(model, tool_choice)
    resp = client.messages.create(
        model=model,
        max_tokens=MAX_TOKENS,
        tools=[tool],
        tool_choice=tool_choice,  # a forced call skips thinking: the reply starts with tool_use
        messages=[{"role": "user", "content": build_prompt(document, version, few_shot)}],
    )
    return tool_input(resp, {tool["name"]})[1]


def extract_auto_strict(client, document, tools=(EXTRACT_INVOICE,), model=LARGE_MODEL, version="v2"):
    """Current platform (Opus/Sonnet 5.5): auto + strict + the prompt names the tool.

    auto does not guarantee a call, so a text-only answer raises ExtractionError
    rather than passing silently.
    """
    names = [t["name"] for t in tools]
    prompt = build_prompt(document, version) + (
        f"\n\nRespond only by calling {' or '.join(names)}, exactly once."
    )
    resp = client.messages.create(
        model=model,
        max_tokens=MAX_TOKENS,
        tools=list(tools),
        tool_choice={"type": "auto"},
        messages=[{"role": "user", "content": prompt}],
    )
    return tool_input(resp, set(names))


def extract_native(client, document, model=EXTRACTION_MODEL, version="v2"):
    """Today's route when no tool is involved: output_config.format with the same schema."""
    resp = client.messages.create(
        model=model,
        max_tokens=MAX_TOKENS,
        output_config={"format": {"type": "json_schema", "schema": EXTRACT_INVOICE["input_schema"]}},
        messages=[{"role": "user", "content": build_prompt(document, version)}],
    )
    _check_stop(resp)  # refusal or max_tokens: the docs say output may not match the schema
    text = next(b.text for b in resp.content if b.type == "text")
    return json.loads(text)


def extract_parsed(client, document, model=EXTRACTION_MODEL, version="v2"):
    """The SDK helper: Pydantic model in, validated Invoice out (parsed_output)."""
    resp = client.messages.parse(
        model=model,
        max_tokens=MAX_TOKENS,
        output_format=Invoice,
        messages=[{"role": "user", "content": build_prompt(document, version)}],
    )
    _check_stop(resp)
    return resp.parsed_output


__all__ = [
    "ExtractionError", "TOOLS", "extract_auto_strict", "extract_native",
    "extract_parsed", "extract_prose_json", "extract_tool", "tool_input",
]
