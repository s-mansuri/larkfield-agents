"""Lesson 3.9: tool_choice -- auto, any, forced -- and the follow-up turn.

The pipeline: Kenji's document-analysis step must record a document's metadata (extract_metadata)
BEFORE any enrichment tool runs, because the enrichment tools are keyed on that metadata.

EXAM SEMANTICS (run on claude-haiku-5-5, which still accepts forced and "any"):
  auto                          the model may call a tool or answer in text
  any                           the model must call SOME tool; no text-only reply
  {"type":"tool","name":X}      the model must call X now; later steps happen in follow-up turns

CURRENT PLATFORM (Opus 5.5, Sonnet 5.5, Fable 5.2 return 400 on "any" and forced):
  auto + a prompt naming the tool + strict: true, with the ordering checked in code;
  or structured outputs (messages.parse) when the forced call only existed to get the JSON.

    python -m tool_design.tool_choice_demo        (run from support-agent/)
    RECORD=1 / MOCK=1 as in the other Module 3 demos.
"""
import json

from pydantic import BaseModel

from .harness import ReplayedAPIError, get_client, tool_calls

HAIKU = "claude-haiku-5-5"     # forced / any demos (course convention)
SONNET = "claude-sonnet-5-5"   # the current-platform pattern
MAX_ITERATIONS = 6

DOCUMENT = ("UAE Retail Pulse, Q2 2026. Published by Gulf Research Partners on 15 July 2026. Author: Hana Idris. "
            "Smart kettles grew 41% year on year, the fastest of any UAE appliance category.")

TOOLS = [
    {"name": "extract_metadata", "strict": True,
     "description": ("Record the bibliographic metadata of the document being analysed: title, publisher, "
                     "author, publication date (YYYY-MM-DD). Must run before any enrichment tool, which "
                     "are keyed on these fields."),
     "input_schema": {"type": "object", "additionalProperties": False,
                      "properties": {"title": {"type": "string"}, "publisher": {"type": "string"},
                                     "author": {"type": "string"},
                                     "published_date": {"type": "string", "format": "date"}},
                      "required": ["title", "publisher", "author", "published_date"]}},
    {"name": "lookup_publisher", "strict": True,
     "description": "Return the reliability rating and ownership of a publisher named in extracted metadata.",
     "input_schema": {"type": "object", "additionalProperties": False,
                      "properties": {"publisher": {"type": "string"}}, "required": ["publisher"]}},
    {"name": "find_related_coverage", "strict": True,
     "description": "Find other gathered documents that cover the same title or topic, for corroboration.",
     "input_schema": {"type": "object", "additionalProperties": False,
                      "properties": {"title": {"type": "string"}}, "required": ["title"]}},
]

FAKE_RESULTS = {
    "extract_metadata": lambda a: {"recorded": True, **a},
    "lookup_publisher": lambda a: {"publisher": a["publisher"], "rating": "established", "owner": "independent"},
    "find_related_coverage": lambda a: {"related": ["DOC-7"]},
}

TASK = f"Analyse this document for the research desk, then enrich it.\n\n{DOCUMENT}"


def run_pipeline(client, *, model, first_choice, later_choice, label, system=None):
    """first_choice applies to turn 1 only; later_choice to every later turn (the follow-up turns)."""
    messages = [{"role": "user", "content": TASK}]
    sequence = []
    for turn in range(MAX_ITERATIONS):
        choice = first_choice if turn == 0 else later_choice
        kwargs = dict(model=model, max_tokens=800, tools=TOOLS, messages=messages)
        if choice:
            kwargs["tool_choice"] = choice
        if system:
            kwargs["system"] = system
        resp = client.messages.create(**kwargs)
        messages.append({"role": "assistant", "content": resp.content})
        calls = tool_calls(resp)
        sequence.append(calls or ["(text)"])
        if resp.stop_reason != "tool_use":
            break
        messages.append({"role": "user", "content": [
            {"type": "tool_result", "tool_use_id": b.id, "content": json.dumps(FAKE_RESULTS[b.name](b.input))}
            for b in resp.content if b.type == "tool_use"]})
    else:
        sequence.append([f"(hit MAX_ITERATIONS={MAX_ITERATIONS})"])
    print(f"  {label:<46} {sequence}")
    return sequence


def forced_on_larger_model(client):
    """Platform note, shown live: the same forced request on Sonnet 5.5 is rejected with a 400."""
    import anthropic
    try:
        client.messages.create(model=SONNET, max_tokens=200, tools=TOOLS,
                               tool_choice={"type": "tool", "name": "extract_metadata"},
                               messages=[{"role": "user", "content": TASK}])
        print("  forced on Sonnet 5.5: accepted (platform has changed again -- update the lesson)")
    except (anthropic.BadRequestError, ReplayedAPIError) as e:
        print(f"  forced on Sonnet 5.5: 400 -> {e.message[:160]}")


class DocumentMetadata(BaseModel):
    title: str
    publisher: str
    author: str
    published_date: str


def current_pattern(client):
    """Sonnet 5.5: get the metadata deterministically with structured outputs, then let auto enrich.

    The ORDER is now enforced by code (step 1 runs before the loop exists), not by tool_choice.
    """
    parsed = client.messages.parse(model=SONNET, max_tokens=400, output_format=DocumentMetadata,
                                   messages=[{"role": "user", "content": f"Extract the metadata.\n\n{DOCUMENT}"}])
    meta = parsed.parsed_output
    print(f"  step 1 (structured output on Sonnet 5.5): {meta}")
    return meta


def current_pattern_auto_strict(client):
    """Sonnet 5.5 alternative: auto + a prompt naming the tool + strict: true, ordering CHECKED in code."""
    seq = run_pipeline(client, model=SONNET, first_choice=None, later_choice=None,
                       label="Sonnet 5.5 auto + strict, prompt names the tool",
                       system="Always call extract_metadata first, before any enrichment tool.")
    if seq[0] != ["extract_metadata"]:
        print("  ordering check FAILED: first call was not extract_metadata -> reject this run")
    return seq


def main():
    client = get_client("3.9-tool-choice")
    print("Exam semantics on Haiku 5.5:")
    run_pipeline(client, model=HAIKU, first_choice={"type": "auto"}, later_choice={"type": "auto"},
                 label="auto every turn (no guarantee of order)")
    run_pipeline(client, model=HAIKU, first_choice={"type": "tool", "name": "extract_metadata"},
                 later_choice={"type": "tool", "name": "extract_metadata"},
                 label="BUG: forced left on for every turn")
    run_pipeline(client, model=HAIKU, first_choice={"type": "tool", "name": "extract_metadata"},
                 later_choice={"type": "auto"}, label="FIX: forced turn 1, auto follow-ups")
    resp = client.messages.create(model=HAIKU, max_tokens=200, tools=TOOLS, tool_choice={"type": "any"},
                                  messages=[{"role": "user", "content": "Thanks, that's everything for today."}])
    print(f"  any on a sign-off message -> {tool_calls(resp) or '(text)'}  (a call, even when none was needed)")
    print("\nCurrent platform on Sonnet 5.5:")
    forced_on_larger_model(client)
    current_pattern_auto_strict(client)
    current_pattern(client)


if __name__ == "__main__":
    main()
