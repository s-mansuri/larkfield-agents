"""Generate the 100-document batch corpus with its ground truth (lessons 6.10-6.11).

    python -m extraction.make_invoices            # writes extraction/out/batch-100/

Deterministic (seed 42). The mix is deliberate: most documents are routine tables,
and the rest carry the defects the pipeline must survive.

    60 table      routine tax invoices, ISO-ish dates
    10 email      amounts in prose, no PO, terms but no due date
     8 stacked    key/value line blocks, two money columns
     8 ddmm       DD/MM/YYYY dates, "Dhs." currency, early-payment terms -> other
     5 mismatch   table invoices whose printed total is off: conflict_detected
     4 credit     credit notes: the extract_credit_note tool must be chosen
     2 sparse     "$" amount only: currency unclear, everything else null
     2 schedule   unit prices "as per Schedule B", sent separately: absent, not an error
     1 statement  1,200 lines over 40 pages: its output cannot fit one response,
                  so it fails and is resubmitted in chunks
"""

import json
import pathlib
import random

OUT = pathlib.Path(__file__).resolve().parent / "out" / "batch-100"

SUPPLIERS = [
    ("Gulf Lighting Trading LLC", "Al Quoz, Dubai"), ("Noor Textiles Trading", "Deira, Dubai"),
    ("Al Noor Electronics FZE", "Jebel Ali Free Zone"), ("Desert Rose Home Decor Trading", "Naif, Dubai"),
    ("Oasis Kitchenware Supplies", "Al Qusais, Dubai"), ("Sharjah Carpets & Rugs LLC", "Sharjah"),
    ("Emirates Bath Fittings Co.", "Ras Al Khor, Dubai"), ("Palm Garden Furniture LLC", "Ajman"),
]
PRODUCTS = [
    ("LED panel 60x60 cm", 85.0), ("Ceiling fan 52in", 240.0), ("Cushion cover, linen", 18.5),
    ("Knitted throw", 42.0), ("Rattan basket, large", 35.0), ("Ceramic vase, 30 cm", 22.5),
    ("Frying pan, 28 cm", 39.0), ("Knife block set", 115.0), ("Bath towel, grey", 12.0),
    ("Shower mixer, chrome", 310.0), ("Rug 160x230, wool", 690.0), ("Garden chair, teak", 275.0),
    ("Smart plug, UK type", 65.0), ("Table lamp, brass", 145.0), ("Duvet cover, king", 96.0),
]
MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August",
          "September", "October", "November", "December"]


def money(x):
    return f"{x:,.2f}"


def _lines(rng, n):
    items = []
    for desc, price in rng.sample(PRODUCTS, n):
        qty = rng.choice([4, 6, 10, 12, 20, 24, 30, 40, 48, 60])
        items.append({"description": desc, "quantity": qty, "unit_price": price,
                      "line_total": round(qty * price, 2)})
    return items


def _header(rng, i):
    supplier, place = rng.choice(SUPPLIERS)
    day, month = rng.randint(1, 28), rng.randint(7, 9)
    return supplier, place, day, month, f"LH-PO-{56000 + i}", f"{supplier.split()[0][:3].upper()}-{30000 + i}"


def _record(supplier, number, date, po, terms, items, sub, vat, total, **extra):
    rec = {"supplier_name": supplier, "invoice_number": number, "invoice_date": date,
           "due_date": None, "po_number": po, "currency": "AED", "payment_terms": terms,
           "line_items": items, "subtotal": sub, "vat_amount": vat, "stated_total": total}
    rec.update(extra)
    return rec


def table(rng, i, wrong_total=False):
    supplier, place, d, m, po, num = _header(rng, i)
    items = _lines(rng, rng.randint(2, 4))
    sub = round(sum(x["line_total"] for x in items), 2)
    vat = round(sub * 0.05, 2)
    total = round(sub + vat + (100.0 if wrong_total else 0.0), 2)
    rows = "\n".join(f"{k + 1}  {x['description']:<26}{x['quantity']:>5}{money(x['unit_price']):>12}{money(x['line_total']):>14}"
                     for k, x in enumerate(items))
    doc = (f"{supplier.upper()}\n{place}, UAE\n\nTAX INVOICE\nInvoice No: {num}\n"
           f"Invoice Date: {d} {MONTHS[m - 1]} 2026\nPO Ref: {po}\nTerms: Net 30\n\n"
           f"#  Description               Qty   Unit (AED)   Amount (AED)\n{rows}\n\n"
           f"Subtotal {money(sub)}\nVAT 5% {money(vat)}\nTOTAL AED {money(total)}\n")
    return doc, "extract_invoice", _record(supplier, num, f"2026-{m:02d}-{d:02d}", po, "net_30", items, sub, vat, total)


def email(rng, i):
    supplier, _, d, m, _, num = _header(rng, i)
    items = _lines(rng, 2)
    for x in items:
        x["line_total"] = None
    sub = round(sum(x["quantity"] * x["unit_price"] for x in items), 2)
    vat = round(sub * 0.05, 2)
    parts = " and ".join(f"{x['quantity']} x {x['description'].lower()} at AED {money(x['unit_price'])} each" for x in items)
    doc = (f"From: accounts@{supplier.split()[0].lower()}.ae\nSubject: Invoice {num}\n\nHello Reem,\n\n"
           f"Please treat this email as invoice {num} dated {d} {MONTHS[m - 1]} 2026 for {parts}. "
           f"That comes to AED {money(sub)} plus AED {money(vat)} VAT, AED {money(sub + vat)} in total, "
           f"payable within 60 days.\n\nRegards,\n{supplier}\n")
    return doc, "extract_invoice", _record(supplier, num, f"2026-{m:02d}-{d:02d}", None, "net_60", items, sub, vat, round(sub + vat, 2))


def stacked(rng, i):
    supplier, _, d, m, po, num = _header(rng, i)
    items = _lines(rng, 2)
    sub = round(sum(x["line_total"] for x in items), 2)
    vat = round(sub * 0.05, 2)
    blocks = "\n\n".join(f"Item: {x['description']}\n  Qty: {x['quantity']}\n  Rate: {money(x['unit_price'])}\n  Line: {money(x['line_total'])}" for x in items)
    doc = (f"{supplier}\nInvoice number: {num} | Issued: {d:02d}-{MONTHS[m - 1][:3]}-2026 | PO number: {po}\n"
           f"Currency: AED | Terms: Net 60\n\n{blocks}\n\nGoods: {money(sub)}   VAT: {money(vat)}   Payable: {money(sub + vat)}\n")
    return doc, "extract_invoice", _record(supplier, num, f"2026-{m:02d}-{d:02d}", po, "net_60", items, sub, vat, round(sub + vat, 2))


def ddmm(rng, i):
    supplier, place, _, m, po, num = _header(rng, i)
    d = rng.randint(1, 12)  # day <= 12: the date reads both ways, only the rule settles it
    items = _lines(rng, 2)
    sub = round(sum(x["line_total"] for x in items), 2)
    vat = round(sub * 0.05, 2)
    rows = "\n".join(f"{x['description']} .... {x['quantity']} @ Dhs. {money(x['unit_price'])} = Dhs. {money(x['line_total'])}" for x in items)
    doc = (f"{supplier.upper()}\n{place}\n\nInvoice: {num}\nDate: {d:02d}/{m:02d}/2026\nYour order: {po}\n"
           f"Terms: 2% 10 days, net 30\n\n{rows}\n\nSub-total Dhs. {money(sub)}\nVAT 5% Dhs. {money(vat)}\nTotal Dhs. {money(sub + vat)}\n")
    return doc, "extract_invoice", _record(
        supplier, num, f"2026-{m:02d}-{d:02d}", po, "other", items, sub, vat, round(sub + vat, 2),
        payment_terms_detail="2% discount within 10 days, otherwise net 30")


def ddmm_footer(rng, i):
    """The harder DD/MM sample (added after the live run, 2026-10-12).

    In the batch's own ddmm layout the supplier's emirate sits under its name, so the country is in
    plain view. Here the day is 1-12 and never equals the month, so both readings are real dates,
    and the only thing that settles the reading is the registered-office line in the footer.
    """
    supplier, place, _, m, po, num = _header(rng, i)
    d = rng.choice([x for x in range(1, 13) if x != m])
    items = _lines(rng, 2)
    sub = round(sum(x["line_total"] for x in items), 2)
    vat = round(sub * 0.05, 2)
    rows = "\n".join(f"{x['description']:<24} {x['quantity']:>4} x {money(x['unit_price']):>9} {money(x['line_total']):>11}" for x in items)
    doc = (f"{supplier}\n\nTAX INVOICE {num}\nDate: {d:02d}/{m:02d}/2026\nPurchase order: {po}\n"
           f"Payment: net 30 days\n\n{rows}\n\nSubtotal {money(sub)}\nVAT 5% {money(vat)}\nTotal due {money(sub + vat)}\n\n"
           f"--\nRegistered office: {place}, United Arab Emirates. All amounts in UAE dirhams.\n")
    return doc, "extract_invoice", _record(supplier, num, f"2026-{m:02d}-{d:02d}", po, "net_30", items, sub, vat,
                                           round(sub + vat, 2))


def generate_ddmm_hard(out=OUT.parent / "ddmm-hard", n=20, seed=11):
    """python -m extraction.make_invoices --ddmm-hard   # writes extraction/out/ddmm-hard/ (20 documents)"""
    rng = random.Random(seed)
    out.mkdir(parents=True, exist_ok=True)
    truth = {}
    for k in range(1, n + 1):
        doc_id = f"ddh-{k:03d}"
        doc, tool, record = ddmm_footer(rng, 200 + k)
        (out / f"{doc_id}.txt").write_text(doc)
        truth[doc_id] = {"layout": "ddmm_footer", "tool": tool, "record": record}
    (out / "truth.json").write_text(json.dumps(truth, indent=1))
    return truth


def credit(rng, i):
    supplier, place, d, m, _, num = _header(rng, i)
    desc, price = rng.choice(PRODUCTS)
    qty = rng.choice([1, 2, 3])
    total = round(qty * price * 1.05, 2)
    doc = (f"{supplier.upper()}\n{place}, UAE\n\nTAX CREDIT NOTE\nCredit Note No: CN-{num}\nDate: {d} {MONTHS[m - 1]} 2026\n"
           f"Against invoice: {num}\nReason: {qty} x {desc} received damaged and returned\n\nCREDIT AED {money(total)}\n")
    return doc, "extract_credit_note", {
        "supplier_name": supplier, "credit_note_number": f"CN-{num}", "credit_note_date": f"2026-{m:02d}-{d:02d}",
        "original_invoice_number": num, "currency": "AED", "reason": "damaged", "credit_total": total}


def sparse(rng, i):
    amount = rng.choice([980.0, 1250.0, 2400.0])
    doc = f"Brightwave Imports Pte Ltd\n21 Kallang Way, Singapore\n\nInvoice {7700 + i}\n\nAmount: ${money(amount)}\n"
    return doc, "extract_invoice", {
        "supplier_name": "Brightwave Imports Pte Ltd", "invoice_number": str(7700 + i), "invoice_date": None,
        "due_date": None, "po_number": None, "currency": "unclear", "currency_detail": "$",
        "payment_terms": None, "line_items": [], "subtotal": None, "vat_amount": None, "stated_total": amount}


def schedule(rng, i):
    supplier, place, d, m, po, num = _header(rng, i)
    qty, total = rng.choice([(12, 26250.0), (8, 15960.0)])
    doc = (f"{supplier.upper()}\n{place}\n\nINVOICE {num}    Date: {d} {MONTHS[m - 1]} 2026\nPO: {po}\n\n"
           f"Supply of {qty} dining sets as per Schedule B, sent separately. Unit prices as per Schedule B.\n\n"
           f"Total including VAT: AED {money(total)}\n")
    return doc, "extract_invoice", _record(
        supplier, num, f"2026-{m:02d}-{d:02d}", po, None,
        [{"description": "Dining set", "quantity": qty, "unit_price": None, "line_total": None}], None, None, total)


def statement(rng, i, pages=40, per_page=30):
    supplier, num = "Emirates Packaging Industries LLC", "EPI-2026-0900"
    items, page_text = [], []
    for p in range(pages):
        rows = []
        for r in range(per_page):
            sku = f"CTN-{p:02d}{r:02d}"
            qty, price = rng.choice([50, 100, 200]), rng.choice([1.25, 1.80, 2.40, 3.10])
            items.append({"description": f"Carton {sku}", "quantity": qty, "unit_price": price, "line_total": round(qty * price, 2)})
            rows.append(f"{sku}  Carton {sku:<10} {qty:>5} {money(price):>8} {money(qty * price):>10}")
        page_text.append(f"--- Page {p + 1} of {pages} ---\n" + "\n".join(rows))
    sub = round(sum(x["line_total"] for x in items), 2)
    vat = round(sub * 0.05, 2)
    doc = (f"EMIRATES PACKAGING INDUSTRIES LLC\nDubai Industrial City\n\nTAX INVOICE {num}\nDate: 30 September 2026\n"
           f"PO: LH-PO-56999\nTerms: Net 90\n\n" + "\n".join(page_text)
           + f"\n\nSubtotal {money(sub)}\nVAT 5% {money(vat)}\nTOTAL AED {money(sub + vat)}\n")
    return doc, "extract_invoice", _record(supplier, num, "2026-09-30", "LH-PO-56999", "net_90", items, sub, vat, round(sub + vat, 2))


MIX = ([("table", table)] * 60 + [("email", email)] * 10 + [("stacked", stacked)] * 8 + [("ddmm", ddmm)] * 8
       + [("mismatch", lambda r, i: table(r, i, wrong_total=True))] * 5 + [("credit", credit)] * 4
       + [("sparse", sparse)] * 2 + [("schedule", schedule)] * 2 + [("statement", statement)])


def generate(out=OUT, seed=42):
    rng = random.Random(seed)
    out.mkdir(parents=True, exist_ok=True)
    order = list(range(len(MIX)))
    rng.shuffle(order)  # layouts interleaved, as they arrive in a real inbox
    truth = {}
    for n, k in enumerate(order, 1):
        layout, make = MIX[k]
        doc_id = f"inv-{n:03d}-{layout}"
        doc, tool, record = make(rng, n)
        (out / f"{doc_id}.txt").write_text(doc)
        truth[doc_id] = {"layout": layout, "tool": tool, "record": record}
    (out / "truth.json").write_text(json.dumps(truth, indent=1))
    return truth


if __name__ == "__main__":
    import sys
    if "--ddmm-hard" in sys.argv:
        t = generate_ddmm_hard()
        print(f"wrote {len(t)} documents to {OUT.parent / 'ddmm-hard'}")
    else:
        t = generate()
        print(f"wrote {len(t)} documents to {OUT}")
