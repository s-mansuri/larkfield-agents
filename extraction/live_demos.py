"""Lessons 6.5-6.9, the individual demos, run live one after another on the course models.

    python -m extraction.live_demos              # all of them (Haiku 5.5; 6.7-C's enrichment is Sonnet 5.5)
    python -m extraction.live_demos 6.5-A 6.9-B  # a subset

Each demo prints what the lesson's demo script points at. Failures are printed, not hidden:
an exception from the "before" half of a demo is the demo's result.
"""
import json
import sys
from pathlib import Path

from .choose import extract_then_enrich, extract_unknown_any, extract_unknown_auto
from .extract import MAX_TOKENS, extract_auto_strict, extract_native, extract_parsed, extract_prose_json, extract_tool
from .prompts import build_prompt
from .schema import EXTRACT_INVOICE
from .retry import extract_with_retry, naive_retry
from .schema import EXTRACT_INVOICE_NAIVE
from .validate import validate

INV = Path(__file__).parent / "invoices"


def doc(name):
    return next(INV.glob(f"{name}-*.txt")).read_text()


def show(label, fn):
    print(f"\n--- {label}")
    try:
        out = fn()
        print(json.dumps(out, indent=1, default=str)[:1800])
    except Exception as e:
        print(f"RAISED {type(e).__name__}: {e}")


def brief(rec):
    keys = ("supplier_name", "invoice_number", "invoice_date", "currency", "payment_terms", "subtotal",
            "vat_amount", "stated_total", "conflict_detected")
    return {k: rec.get(k) for k in keys if k in rec} | {"line_items": len(rec.get("line_items") or [])}


DEMOS = {
    "6.5-A": lambda c: [show(f"prose JSON {d}", lambda d=d: brief(extract_prose_json(c, doc(d)))) for d in ("inv-001", "inv-004")],
    "6.5-B": lambda c: [show(f"extract_tool {d}", lambda d=d: brief(extract_tool(c, doc(d)))) for d in ("inv-001", "inv-004")],
    "6.6-A": lambda c: [show(f"naive schema {d}", lambda d=d: extract_tool(c, doc(d), tool=EXTRACT_INVOICE_NAIVE)) for d in ("inv-002", "inv-004")],
    "6.6-B": lambda c: [show(f"designed schema {d}", lambda d=d: brief(extract_tool(c, doc(d)))) for d in ("inv-002", "inv-004")],
    "6.7-A": lambda c: [show(f"auto, two tools {d}", lambda d=d: _pick(extract_unknown_auto(c, doc(d)))) for d in ("inv-004", "inv-006")],
    "6.7-B": lambda c: [show(f"any, two tools {d}", lambda d=d: _pick(extract_unknown_any(c, doc(d)))) for d in
                        ("inv-001", "inv-002", "inv-003", "inv-004", "inv-005", "inv-006", "inv-007", "inv-008")],
    "6.7-C": lambda c: [show(f"extract then enrich {d}", lambda d=d: _enrich(extract_then_enrich(c, doc(d)))) for d in ("inv-001", "inv-003")],
    "6.5-C": lambda c: [show("forced tool_choice on Opus 5.5 (check_tool_choice bypassed: the API's own answer)", lambda: _forced_opus(c)),
                        show("extract_auto_strict on Opus 5.5, inv-001", lambda: _pick(extract_auto_strict(c, doc("inv-001")))),
                        show("extract_native on Haiku 5.5, inv-001", lambda: brief(extract_native(c, doc("inv-001")))),
                        show("extract_parsed on Haiku 5.5, inv-001", lambda: brief(extract_parsed(c, doc("inv-001")).model_dump()))],
    "6.4-C": lambda c: [show(f"few_shot={fs} {d}", lambda d=d, fs=fs: brief(extract_tool(c, doc(d), few_shot=fs)))
                        for d in ("inv-002", "inv-005", "inv-008") for fs in (False, True)],
    "6.9-A": lambda c: show("retry that works (inv-005 seeded with DD/MM 03/09/2026)", lambda: _retry_seeded(c)),
    "6.9-B": lambda c: [show("naive retry inv-007", lambda: _naive(c)),
                        show("extract_with_retry inv-007 (completeness=True)", lambda: _designed(c))],
}


def _forced_opus(c):
    try:
        c.messages.create(model="claude-opus-5-5", max_tokens=MAX_TOKENS, tools=[EXTRACT_INVOICE],
                          tool_choice={"type": "tool", "name": "extract_invoice"},
                          messages=[{"role": "user", "content": build_prompt(doc("inv-001"))}])
        return "accepted (no 400)"
    except Exception as e:
        return f"{type(e).__name__}: {getattr(e, 'status_code', '')} {str(e)[:300]}"


def _pick(result):
    name, rec = result
    return {"tool": name, **brief(rec)}


def _enrich(result):
    record, enrichment = result
    return {"record": brief(record), "enrichment": enrichment}


def _retry_seeded(c):
    d = doc("inv-005")
    first = extract_tool(c, d)
    first = dict(first, invoice_date="03/09/2026")
    print("seeded errors:", validate(first, "extract_invoice"))
    rec, report = extract_with_retry(c, d, first)
    return {"invoice_date": rec.get("invoice_date"), "report": report}


def _naive(c):
    d = doc("inv-007")
    first = extract_tool(c, d)
    rec, report = naive_retry(c, d, first)
    return {"attempts": report["attempts"], "unresolved": report["unresolved"]}


def _designed(c):
    d = doc("inv-007")
    first = extract_tool(c, d)
    rec, report = extract_with_retry(c, d, first, completeness=True)
    return report


def main():
    import anthropic
    import recording   # RECORD=1 saves this run; MOCK=1 REPLAY=1 replays it (run from larkfield-agents/)
    picked = sys.argv[1:] or list(DEMOS)
    client = recording.client("6.5-6.9-live-demos" + ("-" + "-".join(sys.argv[1:]) if sys.argv[1:] else ""),
                              anthropic.Anthropic)
    for name in picked:
        print(f"\n===== Demo {name}")
        DEMOS[name](client)


if __name__ == "__main__":
    main()
