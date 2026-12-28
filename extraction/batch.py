"""A real Message Batches run over 100 supplier documents (lessons 6.10-6.11).

    python -m extraction.batch submit   --dir extraction/out/batch-100
    python -m extraction.batch collect  --batch-id msgbatch_...
    python -m extraction.batch resubmit --batch-id msgbatch_...   # failures only
    MOCK=1 python -m extraction.batch run --dir extraction/out/batch-100   # offline rehearsal

Facts this module is built on (batch-processing docs, fetched 2026-10-12):
  - 50% of standard price; most batches finish within an hour, but results are only
    guaranteed by the 24-hour expiry. There is no latency SLA.
  - Results come back in ANY order. custom_id is the only join key:
    1-64 chars of [a-zA-Z0-9_-], unique within the batch.
  - Result types: succeeded, errored, canceled, expired. Errored, canceled and
    expired requests are not billed. An errored invalid_request_error must be FIXED
    before resending; other errors can be resent as they are.
  - params are validated asynchronously: a malformed request only shows up when the
    whole batch has ended, so dry-run one request shape synchronously first.

Each request is single-shot: one extraction, no tools executed. A request that ends
in stop_reason "tool_use" is simply over; supplying the tool_result needs a new
request, which in a batch means a new batch and up to another 24 hours.
"""

import argparse
import json
import os
import pathlib
import re
import time

from .extract import MAX_TOKENS
from .models import EXTRACTION_MODEL, check_tool_choice
from .prompts import build_prompt
from .schema import EXTRACT_CREDIT_NOTE, EXTRACT_INVOICE
from .validate import reconcile, validate

CUSTOM_ID = re.compile(r"^[a-zA-Z0-9_-]{1,64}$")
CHARS_PER_TOKEN = 4             # rough estimate; use messages.count_tokens for real numbers
CHUNK_INPUT_TOKENS = 90_000     # stay under Haiku 5.5's 100K-token price step
LINES_PER_CHUNK = 200           # ~30 output tokens per line item: ~6,000 tokens per chunk, inside max_tokens
TOOLS = [EXTRACT_INVOICE, EXTRACT_CREDIT_NOTE]


def custom_id_for(doc_id, part=None):
    cid = re.sub(r"[^a-zA-Z0-9_-]", "-", doc_id)[:58]
    if part is not None:
        cid = f"{cid}__p{part:02d}"
    if not CUSTOM_ID.match(cid):
        raise ValueError(f"cannot make a valid custom_id from {doc_id!r}")
    return cid


def base_id(custom_id):
    return custom_id.split("__p")[0]


def request_for(custom_id, document, version="v2", max_tokens=MAX_TOKENS):
    tool_choice = {"type": "any"}  # document type unknown: invoice or credit note (6.7)
    check_tool_choice(EXTRACTION_MODEL, tool_choice)
    return {
        "custom_id": custom_id,
        "params": {
            "model": EXTRACTION_MODEL,
            "max_tokens": max_tokens,
            "tools": TOOLS,
            "tool_choice": tool_choice,
            "messages": [{"role": "user", "content": build_prompt(document, version)}],
        },
    }


def chunk_document(document, lines_per_chunk=LINES_PER_CHUNK):
    """Split on page markers into chunks of about `lines_per_chunk` lines.

    The header (everything before the first page marker) is repeated in every chunk,
    so each chunk is a self-contained document the same tool can extract.
    """
    pages = re.split(r"(?m)^(?=--- Page \d+ of \d+ ---$)", document)
    header, body = pages[0], pages[1:]
    if not body:  # no page markers: fall back to plain line blocks
        lines = document.splitlines()
        return ["\n".join(lines[i:i + lines_per_chunk]) for i in range(0, len(lines), lines_per_chunk)]
    chunks, current, size = [], [], 0
    for page in body:
        n = page.count("\n") + 1
        if current and size + n > lines_per_chunk:
            chunks.append(current)
            current, size = [], 0
        current.append(page)
        size += n
    chunks.append(current)
    return [header + "".join(c) + ("\n[continued in next part]" if k < len(chunks) - 1 else "")
            for k, c in enumerate(chunks)]


def build_requests(docs, version="v2", preflight=True):
    """docs: {doc_id: text}. Oversized inputs are chunked up front when preflight is on."""
    requests, seen = [], set()
    for doc_id, text in docs.items():
        parts = [text]
        if preflight and len(text) / CHARS_PER_TOKEN > CHUNK_INPUT_TOKENS:
            parts = chunk_document(text)
        for k, part in enumerate(parts, 1):
            cid = custom_id_for(doc_id, k if len(parts) > 1 else None)
            if cid in seen:
                raise ValueError(f"duplicate custom_id {cid}")
            seen.add(cid)
            requests.append(request_for(cid, part, version))
    return requests


def classify(result):
    """One batch result -> (status, payload). status drives what happens next.

    ok          -> (tool, record)
    fix         invalid_request_error: resending unchanged fails again
    resend      server-side error, expired or canceled: resend as it is
    chunk       succeeded but stop_reason max_tokens: the output did not fit
    no_tool     succeeded without a tool call (should not happen with "any")
    """
    r = result.result
    if r.type == "succeeded":
        msg = r.message
        if msg.stop_reason == "max_tokens":
            return "chunk", None
        if msg.stop_reason == "refusal":
            return "human", None
        for block in msg.content:
            if block.type == "tool_use" and block.name in ("extract_invoice", "extract_credit_note"):
                return "ok", (block.name, dict(block.input))
        return "no_tool", None
    if r.type == "errored":
        if r.error.error.type == "invalid_request_error":
            return "fix", r.error.error.message
        return "resend", r.error.error.type
    return "resend", r.type  # expired or canceled: never sent to the model, not billed


def merge_parts(parts):
    """Merge chunk records in part order: first non-null scalar, concatenated lines."""
    merged = {}
    for rec in parts:
        for k, v in rec.items():
            if k == "line_items":
                merged.setdefault(k, []).extend(v)
            elif merged.get(k) is None:
                merged[k] = v
    return merged


def lines_short(rec, tolerance=0.5):
    """True when the extracted line totals fall short of the stated subtotal (an incomplete extraction)."""
    sub = rec.get("subtotal")
    if sub is None:
        return False
    got = sum((li.get("line_total") or 0) for li in (rec.get("line_items") or []))
    return got < sub - tolerance


def collect(results, docs):
    """Join results by custom_id (never by position), merge chunks, validate.

    Returns (records, failures): records[doc_id] = {tool, record, errors};
    failures[custom_id] = (status, detail).
    """
    by_id, failures = {}, {}
    for result in results:  # any order
        status, payload = classify(result)
        if status == "ok":
            by_id[result.custom_id] = payload
        else:
            failures[result.custom_id] = (status, payload)
    records = {}
    for doc_id in docs:
        cid = custom_id_for(doc_id)
        part_ids = sorted(k for k in by_id if base_id(k) == cid and k != cid)
        if cid in by_id:
            tool, rec = by_id[cid]
        elif part_ids and not any(base_id(f) == cid for f in failures):
            tool, rec = by_id[part_ids[0]][0], merge_parts([by_id[p][1] for p in part_ids])
        else:
            continue  # still failing (or a part failed): stays in failures
        if tool == "extract_invoice" and not part_ids and lines_short(rec) and (
                not rec.get("line_items") or "--- Page" in docs[doc_id]):
            # Seen live (2026-10-12): the 1,200-line statement came back stop_reason tool_use with ZERO line items and
            # a correct subtotal, so stop_reason never said "max_tokens" and validation passed. The
            # gate in code: a multi-page document (or an empty line list) whose lines fall short of the
            # subtotal goes back chunked. A one-page mismatch is a conflict, not a cut-off: it stays.
            failures[cid] = ("chunk", "line items do not add up to the subtotal: the output was cut short")
            continue
        rec = reconcile(rec) if tool == "extract_invoice" else rec
        records[doc_id] = {"tool": tool, "record": rec, "errors": validate(rec, tool)}
    return records, failures


def resubmission_requests(failures, docs, version="v2"):
    """Only the failures, each modified as its status requires."""
    out = []
    for cid, (status, detail) in sorted(failures.items()):
        doc_id = next(d for d in docs if custom_id_for(d) == base_id(cid))
        if status == "chunk":
            parts = chunk_document(docs[doc_id])
            out += [request_for(custom_id_for(doc_id, k), p, version) for k, p in enumerate(parts, 1)]
        elif status == "resend":
            out.append(request_for(cid, docs[doc_id], version))
        elif status == "fix" and "prompt is too long" in str(detail):
            parts = chunk_document(docs[doc_id])
            out += [request_for(custom_id_for(doc_id, k), p, version) for k, p in enumerate(parts, 1)]
        # "fix" for any other reason, "human", "no_tool": a person looks first
    return out


def submit(client, requests):
    return client.messages.batches.create(requests=requests).id  # returns at once


def wait(client, batch_id, poll_seconds=60, sleep=time.sleep):
    while True:
        b = client.messages.batches.retrieve(batch_id)
        if b.processing_status == "ended":
            return b
        sleep(poll_seconds)


def load_docs(directory):
    d = pathlib.Path(directory)
    return {p.stem: p.read_text() for p in sorted(d.glob("*.txt"))}


def _client():
    if os.environ.get("MOCK") == "1":
        from .mock import MockClient

        return MockClient()
    import anthropic

    return anthropic.Anthropic()


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("action", choices=["submit", "collect", "resubmit", "run"])
    ap.add_argument("--dir", default="extraction/out/batch-100")
    ap.add_argument("--batch-id")
    ap.add_argument("--no-preflight", action="store_true", help="send oversized docs whole (demo)")
    ap.add_argument("--out", default="extraction/out/records.jsonl")
    args = ap.parse_args(argv)
    client, docs = _client(), load_docs(args.dir)

    if args.action == "submit":
        reqs = build_requests(docs, preflight=not args.no_preflight)
        print(f"{len(reqs)} requests for {len(docs)} documents; batch {submit(client, reqs)}")
        return
    if args.action == "run":  # submit, wait, collect, resubmit failures once, collect again
        batch_id = submit(client, build_requests(docs, preflight=not args.no_preflight))
    else:
        batch_id = args.batch_id
    batch = wait(client, batch_id)
    print(f"batch {batch_id}: {batch.request_counts}")
    records, failures = collect(client.messages.batches.results(batch_id), docs)
    print(f"{len(records)} records, {len(failures)} failures: {failures}")
    if args.action in ("resubmit", "run") and failures:
        retry = resubmission_requests(failures, docs)
        if retry:
            second = submit(client, retry)
            print(f"resubmitted {len(retry)} requests (failures only) as batch {second}")
            wait(client, second)
            more, failures = collect(client.messages.batches.results(second), docs)
            records.update(more)
            print(f"after resubmission: {len(records)} records, {len(failures)} failures")
    with open(args.out, "w") as fh:
        for doc_id, r in sorted(records.items()):
            fh.write(json.dumps({"doc_id": doc_id, **r}) + "\n")
    print(f"wrote {args.out}")


if __name__ == "__main__":
    main()
