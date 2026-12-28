"""MOCK=1 client for rehearsing the extraction and batch demos offline.

IT RETURNS THE GROUND TRUTH, NOT MODEL OUTPUT, plus a few deliberate faults so the
retry and resubmission paths have something to do. Never show its output as a run.

Faults:
  inv-005-ddmm (hand-written set): first call returns invoice_date "03/09/2026";
      a follow-up carrying <validation_errors> returns the corrected record.
  any *-statement document sent whole: stop_reason max_tokens (output did not fit).
  the batch returns its results in reverse order of submission.
"""

import json
import pathlib
import re
from types import SimpleNamespace

from anthropic.types import Message, TextBlock, ToolUseBlock, Usage

HERE = pathlib.Path(__file__).resolve().parent
TRUTH_FILES = [HERE / "invoices" / "truth.json", HERE / "out" / "batch-100" / "truth.json"]
DOC = re.compile(r"<document>\n(.*?)\n</document>", re.S)
ROW = re.compile(r"^(CTN-\d{4})\s+Carton \S+\s+(\d+)\s+([\d.]+)\s+([\d,.]+)$", re.M)


def _load():
    by_text = {}
    for tf in TRUTH_FILES:
        if not tf.exists():
            continue
        for doc_id, entry in json.loads(tf.read_text()).items():
            if doc_id.startswith("_"):
                continue
            path = tf.parent / f"{doc_id}.txt"
            if path.exists():
                by_text[path.read_text()] = (doc_id, entry)
    return by_text


def _msg(blocks, stop):
    return Message(id="msg_mock", type="message", role="assistant", model="claude-haiku-5-5",
                   content=blocks, stop_reason=stop, stop_sequence=None,
                   usage=Usage(input_tokens=0, output_tokens=0))


class MockClient:
    def __init__(self):
        self.truth, self.calls, self._batches = _load(), [], {}

    @property
    def messages(self):
        return self

    @property
    def batches(self):
        return _Batches(self)

    def _partial_statement(self, text):
        items = [{"description": f"Carton {sku}", "quantity": int(q), "unit_price": float(p),
                  "line_total": float(t.replace(",", ""))} for sku, q, p, t in ROW.findall(text)]
        last = "[continued in next part]" not in text
        num = lambda label: (float(m.group(1).replace(",", "")) if (m := re.search(label + r" ([\d,]+\.\d\d)", text)) else None)
        return ("extract_invoice", {
            "supplier_name": "Emirates Packaging Industries LLC", "invoice_number": "EPI-2026-0900",
            "invoice_date": "2026-09-30", "due_date": None, "po_number": "LH-PO-56999", "currency": "AED",
            "payment_terms": "net_90", "line_items": items,
            "subtotal": num("Subtotal") if last else None, "vat_amount": num("VAT 5%") if last else None,
            "stated_total": num("TOTAL AED") if last else None})

    def create(self, **kw):
        self.calls.append(kw)
        prompt = kw["messages"][-1]["content"]
        if not isinstance(prompt, str):
            return _msg([TextBlock(type="text", text="MATCH")], "end_turn")
        m = DOC.search(prompt)
        text = m.group(1) if m else ""
        if text.startswith("EMIRATES PACKAGING") and "--- Page" in text:
            if "[continued in next part]" not in text and text.count("--- Page") > 20:
                return _msg([], "max_tokens")
            tool, rec = self._partial_statement(text)
        elif text in self.truth:
            doc_id, entry = self.truth[text]
            tool, rec = entry["tool"], json.loads(json.dumps(entry["record"]))
            if doc_id == "inv-005-ddmm" and "<validation_errors>" not in prompt:
                rec["invoice_date"] = "03/09/2026"
        else:
            if "Enrich" in prompt or "match_purchase_order" in prompt:
                return _msg([TextBlock(type="text", text="MATCH")], "end_turn")
            return _msg([TextBlock(type="text", text="I could not find a document.")], "end_turn")
        allowed = {t["name"] for t in kw.get("tools", [])}
        if allowed and tool not in allowed:
            return _msg([TextBlock(type="text", text=f"This is a {tool} document.")], "end_turn")
        return _msg([ToolUseBlock(id="toolu_mock", type="tool_use", name=tool, input=rec)], "tool_use")


class _Batches:
    def __init__(self, parent):
        self.p = parent

    def create(self, requests):
        bid = f"msgbatch_mock{len(self.p._batches) + 1:03d}"
        out = []
        for r in requests:
            msg = self.p.create(**r["params"])
            out.append(SimpleNamespace(custom_id=r["custom_id"],
                                       result=SimpleNamespace(type="succeeded", message=msg)))
        self.p._batches[bid] = list(reversed(out))  # results in ANY order
        return SimpleNamespace(id=bid, processing_status="in_progress")

    def retrieve(self, bid):
        res = self.p._batches[bid]
        return SimpleNamespace(id=bid, processing_status="ended",
                               request_counts=SimpleNamespace(succeeded=len(res), errored=0, canceled=0, expired=0))

    def results(self, bid):
        return iter(self.p._batches[bid])
