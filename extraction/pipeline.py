"""Reem's pipeline, synchronous path (lesson 6.8): document -> schema-valid record.

    python -m extraction.pipeline                       # the 8 hand-written invoices
    python -m extraction.pipeline --dir extraction/out/batch-100 --limit 20
    MOCK=1 python -m extraction.pipeline                # offline rehearsal

Per document:
  1. extract with tool_choice "any" over extract_invoice + extract_credit_note
     (Haiku 5.5; the type is unknown until the model reads it)
  2. validate; retry correctable errors with specific feedback (at most 2)
  3. reconcile: calculated_total vs stated_total, conflict_detected
  4. route: accept, or a person (conflict, "unclear", or errors left after retry)
"""

import argparse
import json
import pathlib

from .batch import _client, load_docs
from .choose import extract_unknown_any
from .evaluate import evaluate
from .extract import ExtractionError
from .retry import extract_with_retry

HERE = pathlib.Path(__file__).resolve().parent


def process(client, doc_id, text):
    try:
        tool, first = extract_unknown_any(client, text)
    except ExtractionError as exc:
        return {"doc_id": doc_id, "route": "human", "reason": str(exc)}
    record, report = extract_with_retry(client, text, first, tool_name=tool)
    return {"doc_id": doc_id, "tool": tool, "record": record, **report}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default=str(HERE / "invoices"))
    ap.add_argument("--limit", type=int)
    args = ap.parse_args(argv)
    client, docs = _client(), load_docs(args.dir)
    ids = sorted(docs)[: args.limit]
    results = {d: process(client, d, docs[d]) for d in ids}
    for d, r in results.items():
        rec = r.get("record", {})
        extra = ""
        if rec.get("conflict_detected"):
            extra = "; ".join(rec["conflict_reasons"])
        elif rec.get("currency") == "unclear":
            extra = f"currency unclear: {rec.get('currency_detail', '')}"
        elif r.get("attempts"):
            extra = f"fixed by retry: {r['resolved_by_kind']}"
        print(f"{d:<28} {r.get('tool', '-'):<20} {r['route']:<6} {extra}")
    truth_path = pathlib.Path(args.dir) / "truth.json"
    if truth_path.exists():
        truth = {k: v for k, v in json.loads(truth_path.read_text()).items() if k in results}
        for v in truth.values():
            v.setdefault("layout", "hand-written")
        records = {d: r for d, r in results.items() if "record" in r}
        print(json.dumps(evaluate(records, truth)["per_field"], indent=1))
    calls = getattr(client, "calls", None)
    if calls is not None:
        print(f"{len(calls)} model calls for {len(ids)} documents")


if __name__ == "__main__":
    main()
