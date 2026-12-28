"""Module 6's first live requests (2026-10-12 live run). Run from larkfield-agents/:

    python -m extraction.live_checks compile        # does the strict schema compile? one call, then both tools
    python -m extraction.live_checks batch-forced   # does forced tool_choice fail inside a batch on Sonnet 5.5?
    python -m extraction.live_checks batch-loop     # 6.10-C: a tool loop in a batch stops at the first tool_use

compile: the first request of the module, before anything is batched. A strict schema the API cannot
compile fails with a 400 on the first call, so it is checked synchronously, on one small document.
batch-forced: ONE tiny request on claude-sonnet-5-5 with tool_choice {"type": "tool"}, in a batch of one.
CORRECTIONS §3 says forced tool_choice returns a 400 inside Batches too; the batch docs do not say.
Batch validation is asynchronous, so the failure (if any) appears as an `errored` result, not at submit.
"""
import json
import pathlib
import sys
import time

import anthropic

from .choose import extract_unknown_any
from .extract import extract_tool
from .schema import EXTRACT_CREDIT_NOTE, EXTRACT_INVOICE, schema_budget

HERE = pathlib.Path(__file__).parent


def compile_check(client):
    print("strict budget for the two tools together:", schema_budget([EXTRACT_INVOICE["input_schema"], EXTRACT_CREDIT_NOTE["input_schema"]]))
    doc = (HERE / "invoices" / "inv-001-table.txt").read_text()
    rec = extract_tool(client, doc)                         # Haiku 5.5, forced extract_invoice, strict: true
    print("1. extract_invoice alone (forced, strict) -> compiled; record:", json.dumps(rec)[:400])
    cn = (HERE / "invoices" / "inv-006-credit-note.txt").read_text()
    tool, rec2 = extract_unknown_any(client, cn)            # Haiku 5.5, any, both strict tools in one request
    print(f"2. both strict tools, tool_choice any -> compiled; chose {tool}; record:", json.dumps(rec2)[:400])


def batch_forced(client):
    req = {"custom_id": "forced-sonnet-1", "params": {
        "model": "claude-sonnet-5-5", "max_tokens": 200,
        "tools": [{"name": "say", "description": "Say a word.", "input_schema": {
            "type": "object", "properties": {"word": {"type": "string"}}, "required": ["word"]}}],
        "tool_choice": {"type": "tool", "name": "say"},
        "messages": [{"role": "user", "content": "Say hello."}]}}
    b = client.messages.batches.create(requests=[req])
    print("submitted", b.id, "status", b.processing_status, "(submit accepted: validation is asynchronous)")
    while True:
        b = client.messages.batches.retrieve(b.id)
        if b.processing_status == "ended":
            break
        time.sleep(15)
    print("ended; request_counts:", b.request_counts.model_dump())
    for r in client.messages.batches.results(b.id):
        print(r.custom_id, r.result.type, json.dumps(r.result.model_dump(), default=str)[:600])


def batch_loop(client):
    """6.10-C: an extract-then-enrich request in a batch of one. A batch runs ONE turn per request,
    so the result can only end at the first tool_use: nobody is there to send the tool_result."""
    from .choose import MATCH_PO
    from .prompts import build_prompt
    doc = (HERE / "invoices" / "inv-003-mismatch.txt").read_text()
    req = {"custom_id": "loop-inv-003", "params": {
        "model": "claude-sonnet-5-5", "max_tokens": 4000, "tools": [EXTRACT_INVOICE, MATCH_PO],
        "messages": [{"role": "user", "content": build_prompt(doc) + "\n\nThen check the invoice against its "
                      "purchase order with match_purchase_order and say MATCH or MISMATCH."}]}}
    b = client.messages.batches.create(requests=[req])
    print("submitted", b.id)
    while client.messages.batches.retrieve(b.id).processing_status != "ended":
        time.sleep(15)
    for r in client.messages.batches.results(b.id):
        m = r.result.message if r.result.type == "succeeded" else None
        print(r.custom_id, r.result.type, "stop_reason:", m.stop_reason if m else None)
        for blk in (m.content if m else []):
            print("  block:", blk.type, getattr(blk, "name", ""), json.dumps(getattr(blk, "input", None) or getattr(blk, "text", ""))[:200])


if __name__ == "__main__":
    client = anthropic.Anthropic()
    {"compile": compile_check, "batch-forced": batch_forced, "batch-loop": batch_loop}[sys.argv[1]](client)
