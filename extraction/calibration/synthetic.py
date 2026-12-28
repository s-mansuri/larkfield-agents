"""Synthetic labelled extractions for lesson 4.11 (Task 5.5). Deterministic: same seed, same data.

Reem Rahman's team extracts about 20,000 supplier documents a month. Before reducing human review
she needs a LABELLED validation set: documents whose correct values a person has confirmed. This
module fabricates one, with known flaws planted so the lesson has something true to find:

  - overall field accuracy comes out near 97%, which looks ready to automate;
  - credit notes are a small share of volume but fail badly on `total` (the pre-VAT line amount is
    taken instead of the credited total) and on `document_number` (the original invoice number is
    taken instead of the credit-note number), and the model is CONFIDENT when it does this;
  - multi-page invoices lose the PO number, which is printed on page two;
  - scanned invoices are weaker on dates and VAT.

`make_production_batch` adds what the validation set never contained: a new document type
(pro-forma invoices) and a new supplier template whose dates are misread with high confidence.
Those are the novel patterns that only ongoing sampling of high-confidence output can catch.

Nothing here is model output. Field names follow the Module 6 schema through contract.py.
"""
import random
from datetime import date, timedelta

INVOICE_FIELDS = ["supplier_name", "document_number", "document_date", "po_number", "currency",
                  "subtotal", "vat_amount", "total"]
CREDIT_NOTE_FIELDS = ["supplier_name", "document_number", "document_date", "currency", "total"]

FIELDS_BY_TYPE = {
    "invoice_typed": INVOICE_FIELDS,
    "invoice_scanned": INVOICE_FIELDS,
    "invoice_multipage": INVOICE_FIELDS,
    "invoice_foreign_currency": INVOICE_FIELDS,
    "credit_note": CREDIT_NOTE_FIELDS,
    "pro_forma": INVOICE_FIELDS,              # production only: never validated
}

VALIDATION_MIX = {"invoice_typed": 0.66, "invoice_scanned": 0.16, "invoice_multipage": 0.07,
                  "credit_note": 0.08, "invoice_foreign_currency": 0.03}

# Probability that a field is extracted WRONG, per document type. Unlisted fields use "_default".
ERROR_RATES = {
    "invoice_typed": {"_default": 0.015},
    "invoice_scanned": {"_default": 0.02, "document_date": 0.07, "vat_amount": 0.05, "total": 0.04},
    "invoice_multipage": {"_default": 0.008, "po_number": 0.16, "subtotal": 0.07, "total": 0.05},
    "invoice_foreign_currency": {"_default": 0.008, "currency": 0.14},
    "credit_note": {"_default": 0.012, "total": 0.42, "document_number": 0.28},
    "pro_forma": {"_default": 0.03, "total": 0.20},
}

# Errors the model makes CONFIDENTLY (systematic misreadings rather than noisy reads).
CONFIDENT_ERRORS = {("credit_note", "total"), ("credit_note", "document_number"),
                    ("template_hijri", "document_date")}

SUPPLIERS = ["Gulf Lighting Trading LLC", "Noor Textiles Trading", "Al Noor Electronics FZE",
             "Desert Rose Furniture", "Marina Kitchenware", "Falcon Appliances Co",
             "Oasis Home Linen", "Emirates Smart Devices"]
NEW_TEMPLATE_SUPPLIER = "Qamar Imports Est."          # production only: the novel template
CURRENCY_BY_TYPE = {"invoice_foreign_currency": ["USD", "EUR", "CNY"]}


def _truth(rng, doc_type, supplier, i):
    d = date(2026, 1, 1) + timedelta(days=rng.randrange(270))
    sub = round(rng.uniform(300, 60000), 2)
    vat = round(sub * 0.05, 2)
    t = {"supplier_name": supplier,
         "document_number": f"{'CN' if doc_type == 'credit_note' else 'INV'}-{10000 + i}",
         "document_date": d.isoformat(),
         "currency": rng.choice(CURRENCY_BY_TYPE.get(doc_type, ["AED"])),
         "total": round(sub + vat, 2)}
    if doc_type != "credit_note":
        t.update({"po_number": f"LH-PO-{50000 + rng.randrange(9999)}", "subtotal": sub, "vat_amount": vat})
    else:
        t["_line_amount"] = sub                       # the pre-VAT figure the model wrongly copies
        t["_original_invoice"] = f"INV-{rng.randrange(10000, 20000)}"
    return t


def _wrong(rng, doc_type, field, truth):
    """A plausible WRONG value for the field, by the failure mode of that segment."""
    if doc_type == "credit_note" and field == "total":
        return truth["_line_amount"]
    if doc_type == "credit_note" and field == "document_number":
        return truth["_original_invoice"]
    if field == "document_date":
        d = date.fromisoformat(truth["document_date"])
        return date(d.year, d.day, d.month).isoformat() if d.day <= 12 and d.day != d.month \
            else (d + timedelta(days=rng.choice([-30, 1, 30]))).isoformat()
    if field == "currency":
        return "AED"
    if field == "po_number":
        return None                                   # missed on page two
    if field in ("subtotal", "vat_amount", "total"):
        return round(truth[field] * rng.choice([0.9, 1.1, 0.5]), 2)
    return str(truth[field]) + "?"


def _confidence(rng, correct, confident_error):
    if correct:
        return round(min(0.999, rng.betavariate(20, 1.3)), 3)
    if confident_error:
        return round(min(0.999, rng.betavariate(20, 1.6)), 3)   # wrong, and sure of it
    return round(rng.betavariate(5, 3), 3)


def _document(rng, i, doc_type, supplier, template="standard"):
    truth = _truth(rng, doc_type, supplier, i)
    fields = {}
    for f in FIELDS_BY_TYPE[doc_type]:
        rates = ERROR_RATES[doc_type]
        p = rates.get(f, rates["_default"])
        key = (doc_type, f)
        if template == "hijri" and f == "document_date":
            p, key = 0.35, ("template_hijri", f)
        wrong = rng.random() < p
        value = _wrong(rng, doc_type, f, truth) if wrong else truth[f]
        fields[f] = {"value": value,
                     "confidence": _confidence(rng, not wrong, key in CONFIDENT_ERRORS)}
    return {"doc_id": f"D{i:05d}", "doc_type": doc_type, "supplier": supplier, "template": template,
            "fields": fields, "truth": {k: v for k, v in truth.items() if not k.startswith("_")}}


def _pick(rng, mix):
    r, acc = rng.random(), 0.0
    for k, w in mix.items():
        acc += w
        if r < acc:
            return k
    return k


def make_validation_set(n=4000, seed=7):
    """Labelled documents (`truth` = what a reviewer confirmed)."""
    rng = random.Random(seed)
    return [_document(rng, i, _pick(rng, VALIDATION_MIX), rng.choice(SUPPLIERS)) for i in range(n)]


def make_production_batch(n=3000, seed=11, pro_forma_share=0.015, new_template_share=0.03):
    """An unlabelled month's slice. `truth` is kept only so the demo can play the reviewer."""
    rng = random.Random(seed)
    docs = []
    for i in range(n):
        r = rng.random()
        if r < pro_forma_share:
            docs.append(_document(rng, 50000 + i, "pro_forma", rng.choice(SUPPLIERS)))
        elif r < pro_forma_share + new_template_share:
            docs.append(_document(rng, 50000 + i, "invoice_scanned", NEW_TEMPLATE_SUPPLIER, "hijri"))
        else:
            docs.append(_document(rng, 50000 + i, _pick(rng, VALIDATION_MIX), rng.choice(SUPPLIERS)))
    return docs


def is_correct(doc, field):
    return doc["fields"][field]["value"] == doc["truth"].get(field)
