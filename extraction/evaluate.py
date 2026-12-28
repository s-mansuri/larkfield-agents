"""Score extractions against ground truth, per layout and per field (lessons 6.8, 6.11).

Exercise 3 asks for accuracy "by document type and field"; an aggregate hides a
layout that always fails. Field comparison is exact after normalising numbers and
case (the structured-outputs docs warn that enum values can differ in capitalisation).
"""

from collections import defaultdict

from .validate import route, validate

SCALARS = ["supplier_name", "invoice_number", "invoice_date", "due_date", "po_number", "currency",
           "payment_terms", "subtotal", "vat_amount", "stated_total",
           "credit_note_number", "credit_note_date", "original_invoice_number", "reason", "credit_total"]


def _norm(v):
    if isinstance(v, (int, float)):
        return round(float(v), 2)
    if isinstance(v, str):
        return " ".join(v.lower().split())
    return v


def compare(pred_tool, pred, truth_tool, truth):
    """Return {field: bool} for every field the truth defines."""
    if pred_tool != truth_tool:
        return {"tool": False}
    out = {"tool": True}
    for f in SCALARS:
        if f in truth:
            out[f] = _norm(pred.get(f)) == _norm(truth[f])
    if "line_items" in truth:
        t, p = truth["line_items"], pred.get("line_items") or []
        out["line_count"] = len(t) == len(p)
        out["line_values"] = len(t) == len(p) and all(
            _norm(a.get(k)) == _norm(b.get(k)) for a, b in zip(p, t) for k in ("quantity", "unit_price", "line_total"))
    return out


def evaluate(records, truth):
    """records: {doc_id: {"tool", "record"}}; truth: {doc_id: {"layout", "tool", "record"}}."""
    per_layout = defaultdict(lambda: {"docs": 0, "all_correct": 0, "missing": 0, "valid_first_pass": 0})
    per_field = defaultdict(lambda: [0, 0])
    routes = defaultdict(int)
    for doc_id, t in truth.items():
        lay = per_layout[t.get("layout", doc_id)]
        lay["docs"] += 1
        r = records.get(doc_id)
        if r is None:
            lay["missing"] += 1
            continue
        errors = validate(r["record"], r["tool"])
        lay["valid_first_pass"] += not errors
        routes[route(r["record"], errors)] += 1
        cmp = compare(r["tool"], r["record"], t["tool"], t["record"])
        lay["all_correct"] += all(cmp.values())
        for f, ok in cmp.items():
            per_field[f][0] += ok
            per_field[f][1] += 1
    return {
        "per_layout": dict(per_layout),
        "per_field": {f: round(ok / n, 3) for f, (ok, n) in per_field.items()},
        "routes": dict(routes),
        "first_pass_valid": sum(v["valid_first_pass"] for v in per_layout.values()) / max(1, len(truth)),
    }
