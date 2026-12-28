"""Choosing the extraction tool (lesson 6.7, Task 4.3).

Reem's inbox mixes invoices and credit notes and nothing upstream labels them.

  extract_unknown_auto   BEFORE: auto with both tools. The model may answer in text
                         ("this looks like a credit note...") and no record exists.
  extract_unknown_any    EXAM ANSWER: tool_choice {"type": "any"}. A tool call is
                         guaranteed; the model picks which. Haiku 5.5 only.
  extract_unknown_current  Opus/Sonnet 5.5: auto + both tools strict + a prompt
                         that names both, and code that refuses a text-only answer.

  extract_then_enrich    "a particular extraction runs before enrichment": step 1 is a
                         FORCED extract_invoice (Haiku 5.5); only its output reaches the
                         enrichment loop. On Opus/Sonnet the ordering moves into code:
                         step 1 becomes its own structured-output call.
"""

import json

from .extract import MAX_TOKENS, ExtractionError, extract_native, tool_input
from .models import AGENT_MODEL, EXTRACTION_MODEL, LARGE_MODEL, check_tool_choice
from .prompts import build_prompt
from .schema import EXTRACT_CREDIT_NOTE, EXTRACT_INVOICE

BOTH = [EXTRACT_INVOICE, EXTRACT_CREDIT_NOTE]
NAMES = {t["name"] for t in BOTH}


def _create(client, model, tool_choice, document, suffix=""):
    check_tool_choice(model, tool_choice)
    return client.messages.create(
        model=model,
        max_tokens=MAX_TOKENS,
        tools=BOTH,
        tool_choice=tool_choice,
        messages=[{"role": "user", "content": build_prompt(document) + suffix}],
    )


def extract_unknown_auto(client, document, model=EXTRACTION_MODEL):
    return tool_input(_create(client, model, {"type": "auto"}, document), NAMES)


def extract_unknown_any(client, document, model=EXTRACTION_MODEL):
    return tool_input(_create(client, model, {"type": "any"}, document), NAMES)


def extract_unknown_current(client, document, model=LARGE_MODEL):
    suffix = (
        "\n\nDecide whether the document is an invoice or a credit note, then respond "
        "only by calling extract_invoice or extract_credit_note, exactly once."
    )
    return tool_input(_create(client, model, {"type": "auto"}, document, suffix), NAMES)


# --- Forcing a first step before enrichment -------------------------------------

PURCHASE_ORDERS = {  # stand-in for Larkfield's PO system
    "LH-PO-55102": {"supplier": "Gulf Lighting Trading LLC", "approved_total": 9870.0, "status": "open"},
    "LH-PO-55187": {"supplier": "Al Noor Electronics FZE", "approved_total": 3228.75, "status": "open"},
    "LH-PO-55090": {"supplier": "Desert Rose Home Decor Trading", "approved_total": 1575.0, "status": "open"},
}

MATCH_PO = {
    "name": "match_purchase_order",
    "description": (
        "Look up a Larkfield purchase order by its number (LH-PO-#####) and return the "
        "supplier, the approved total in AED and the status. Use it to check an "
        "extracted invoice against what was ordered. Returns found=false for an unknown "
        "number; it does not search by supplier name."
    ),
    "strict": True,
    "input_schema": {
        "type": "object",
        "properties": {"po_number": {"type": "string"}},
        "required": ["po_number"],
        "additionalProperties": False,
    },
}


def match_purchase_order(po_number):
    po = PURCHASE_ORDERS.get(po_number)
    return {"found": False} if po is None else {"found": True, **po}


ENRICH_PROMPT = """Here is an invoice record already extracted from a supplier document:
{record}

Check it against the purchase order with match_purchase_order when it has a po_number.
Then reply with one line: MATCH, MISMATCH (say which field) or NO_PO."""


def _enrich_loop(client, record, model=AGENT_MODEL, max_turns=4):
    """Ordinary agent loop: continue on tool_use, stop on end_turn."""
    messages = [{"role": "user", "content": ENRICH_PROMPT.format(record=json.dumps(record))}]
    for _ in range(max_turns):
        resp = client.messages.create(
            model=model, max_tokens=MAX_TOKENS, tools=[MATCH_PO], messages=messages
        )
        if resp.stop_reason != "tool_use":
            if resp.stop_reason in ("max_tokens", "refusal"):
                raise ExtractionError(f"enrichment stopped: {resp.stop_reason}")
            return "".join(b.text for b in resp.content if b.type == "text").strip()
        messages.append({"role": "assistant", "content": resp.content})
        results = [
            {"type": "tool_result", "tool_use_id": b.id,
             "content": json.dumps(match_purchase_order(**b.input))}
            for b in resp.content if b.type == "tool_use"
        ]
        messages.append({"role": "user", "content": results})  # all results, one message
    raise ExtractionError("enrichment did not finish within max_turns")


def extract_then_enrich(client, document):
    """Exam pattern: force the extraction tool first (Haiku 5.5), then enrich."""
    resp = client.messages.create(
        model=EXTRACTION_MODEL,
        max_tokens=MAX_TOKENS,
        tools=[EXTRACT_INVOICE, MATCH_PO],
        # Both tools are on the request, but the first call can ONLY be the extraction:
        # the model cannot look up a PO number it has not extracted yet.
        tool_choice={"type": "tool", "name": "extract_invoice"},
        messages=[{"role": "user", "content": build_prompt(document)}],
    )
    _, record = tool_input(resp, {"extract_invoice"})
    return record, _enrich_loop(client, record)


def extract_then_enrich_current(client, document, extraction_model=LARGE_MODEL):
    """Opus/Sonnet 5.5: the sequence lives in code. Step 1 is its own call.

    No tool_choice is needed: step 1 has no tools at all (output_config.format), so
    there is nothing to choose between, and step 2 only ever sees the finished record.
    """
    record = extract_native(client, document, model=extraction_model)
    return record, _enrich_loop(client, record)
