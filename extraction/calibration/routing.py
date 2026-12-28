"""Route each extraction: auto-accept, or a human, and in what order (Task 5.5).

This is the course's ONE confidence router: lesson 4.11 builds it and lesson 6.13 reuses it for
per-finding confidence (assembly decision 2026-10-12). extraction/validate.route() is a different
thing: the 6.9 accept/retry/human gate on schema and arithmetic checks, with no confidence in it.

A document goes to a human when ANY of these holds:
  - a field's confidence is below its calibrated threshold for that document type, or the segment
    has no threshold at all (calibration showed it cannot be trusted);
  - the document type was never validated (no labelled data, so no calibrated threshold exists);
  - the source contradicts itself: subtotal + VAT does not equal the total (the Module 6
    calculated-vs-stated check), or a required field is missing.
Reviewer capacity is limited, so the queue is ordered by money at risk: the amount on the document
times the chance it is wrong, plus a fixed weight for contradictions, which are wrong by definition.
"""

TOLERANCE = 0.01


def _contradictions(doc):
    f = {k: v["value"] for k, v in doc["fields"].items()}
    problems = []
    if all(isinstance(f.get(k), (int, float)) for k in ("subtotal", "vat_amount", "total")):
        if abs(f["subtotal"] + f["vat_amount"] - f["total"]) > TOLERANCE:
            problems.append("subtotal + vat_amount != total")
    for k in ("supplier_name", "document_number", "total"):
        if k in doc["fields"] and f.get(k) in (None, ""):
            problems.append(f"{k} missing")
    return problems


def route(doc, thresholds):
    """Return {'decision': 'auto'|'human', 'reasons': [...], 'priority': float}."""
    reasons = _contradictions(doc)
    if not any(seg[0] == doc["doc_type"] for seg in thresholds):
        reasons.append(f"unvalidated document type: {doc['doc_type']}")
    else:
        for f, v in doc["fields"].items():
            t = thresholds.get((doc["doc_type"], f), {}).get("threshold")
            if t is None:
                reasons.append(f"{f}: no calibrated threshold for {doc['doc_type']}")
            elif v["confidence"] < t:
                reasons.append(f"{f}: confidence {v['confidence']:.2f} < {t:.2f}")
    amount = doc["fields"].get("total", {}).get("value") or 0
    p_wrong = 1 - min(v["confidence"] for v in doc["fields"].values())
    priority = float(amount) * p_wrong + (10_000 if _contradictions(doc) else 0)
    return {"decision": "human" if reasons else "auto", "reasons": reasons, "priority": priority}


def route_naive(doc, global_threshold):
    """The BEFORE: one threshold, document-level minimum confidence, no other signal."""
    low = min(v["confidence"] for v in doc["fields"].values()) < global_threshold
    return {"decision": "human" if low else "auto", "reasons": ["low confidence"] if low else []}


def build_queue(docs, thresholds, capacity):
    """Route everything; return (auto, queue_within_capacity, overflow)."""
    routed = [(d, route(d, thresholds)) for d in docs]
    auto = [d for d, r in routed if r["decision"] == "auto"]
    human = sorted(((d, r) for d, r in routed if r["decision"] == "human"),
                   key=lambda x: x[1]["priority"], reverse=True)
    return auto, human[:capacity], human[capacity:]
