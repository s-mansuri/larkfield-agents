"""Extraction prompts and few-shot examples (Tasks 4.2 and 4.3).

v1 is the first draft: correct in intent, no normalisation rules.
v2 adds the normalisation rules that sit alongside the strict schema. The schema
fixes the SHAPE; only the prompt can say that "Dhs." means AED or that a UAE
supplier's 03/09/2026 is 3 September.
"""

import json

EXTRACTION_PROMPT_V1 = """Extract the supplier document below with the matching tool.
Return null for anything the document does not state."""

NORMALISATION_RULES = """Rules:
- Use extract_invoice for an invoice and extract_credit_note for a credit note.
- Dates: write YYYY-MM-DD. Suppliers in the UAE, GCC and UK write day first:
  03/09/2026 is 2026-09-03. If a date could be read two ways and the supplier's
  country does not settle it, return null and say so in no other field.
- Currency: "AED", "Dhs", "Dhs.", "dirham(s)" are AED. A bare "$" is unclear unless
  the document names the currency; put what it shows in currency_detail.
- Numbers: plain decimals, no thousands separators or symbols: 1,575.00 -> 1575.0.
- Copy amounts as printed. Do not compute a subtotal, VAT, total, line total or due
  date that the document does not print, and do not correct a printed figure that
  looks wrong; the pipeline checks the arithmetic itself.
- A line total or an order total is not a unit price. Fill unit_price only when a
  per-unit price is printed.
- Payment terms: "Net 30", "30 days" -> net_30; "due on receipt", "payable
  immediately" -> due_on_receipt; anything else (early-payment discounts,
  instalments) -> other, with the terms as written in payment_terms_detail."""

EXTRACTION_PROMPT_V2 = EXTRACTION_PROMPT_V1 + "\n\n" + NORMALISATION_RULES

# Three examples (assembly decision 2026-10-12: three fits both the exam's 2-4 and the
# prompting guide's 3-5), chosen for variety the rules cannot enumerate: amounts in
# running prose; line items as stacked key/value blocks with two money columns; and a
# document whose date and terms cannot be normalised, so the right output is null and
# "other" + detail rather than a guess. None is one of the evaluation invoices.
FEW_SHOT_INVOICES = [
    {
        "layout": "prose email",
        "document": (
            "Subject: Inv 22-417\nHello, invoice 22-417 (dated 2 Aug 2026) covers 15 floor "
            "lamps at 130 dirhams each, AED 1,950.00 plus AED 97.50 VAT, AED 2,047.50 in "
            "all. Payment 30 days. Regards, Lumen Home Supplies"
        ),
        "reasoning": (
            "Line items come from the sentence, not a table. The unit price is printed "
            "('130 dirhams each') but no line total is, so line_total is null. '30 days' "
            "is net_30, but no due date is printed, so due_date stays null. No PO is "
            "mentioned: po_number is null, not a guess."
        ),
        "tool": "extract_invoice",
        "input": {
            "supplier_name": "Lumen Home Supplies", "invoice_number": "22-417",
            "invoice_date": "2026-08-02", "due_date": None, "po_number": None,
            "currency": "AED", "payment_terms": "net_30",
            "line_items": [{"description": "Floor lamp", "quantity": 15, "unit_price": 130.0, "line_total": None}],
            "subtotal": 1950.0, "vat_amount": 97.5, "stated_total": 2047.5,
        },
    },
    {
        "layout": "stacked key/value lines",
        "document": (
            "Marina Linen Co | Bill no. ML-88 | 11/08/2026 | PO LH-PO-54001\n"
            "Product: Bath towel, grey\n  Units: 200\n  Each: 12.00\n  Extended: 2,400.00\n"
            "Total before tax 2,400.00 | Tax 120.00 | Grand total AED 2,520.00"
        ),
        "reasoning": (
            "Each item is a block of labelled lines. 'Each' is the unit price and "
            "'Extended' is the line total; taking 2,400 as the unit price would be the "
            "classic wrong-field error. 11/08/2026 from a UAE supplier is 11 August. "
            "No terms are printed, so payment_terms is null."
        ),
        "tool": "extract_invoice",
        "input": {
            "supplier_name": "Marina Linen Co", "invoice_number": "ML-88",
            "invoice_date": "2026-08-11", "due_date": None, "po_number": "LH-PO-54001",
            "currency": "AED", "payment_terms": None,
            "line_items": [{"description": "Bath towel, grey", "quantity": 200, "unit_price": 12.0, "line_total": 2400.0}],
            "subtotal": 2400.0, "vat_amount": 120.0, "stated_total": 2520.0,
        },
    },
    {
        "layout": "letterhead with no country",
        "document": (
            "ATELIER VOSS - lighting & fittings\nINVOICE  AV-3305    Date: 04/05/2026\n"
            "Pendant shade, smoked glass   40 x EUR 31.00   EUR 1,240.00\n"
            "Net EUR 1,240.00   VAT 0.00   Total due EUR 1,240.00\n"
            "Terms: 2% discount if paid within 10 days, otherwise net 30"
        ),
        "reasoning": (
            "No address or country is printed, so 04/05/2026 could be 4 May or 5 April: "
            "invoice_date is null rather than a guess. The terms are clear but not one of "
            "the listed values (an early-payment discount), so payment_terms is other and "
            "payment_terms_detail carries them as written. VAT 0.00 is printed, so it is "
            "0.0, not null."
        ),
        "tool": "extract_invoice",
        "input": {
            "supplier_name": "Atelier Voss", "invoice_number": "AV-3305",
            "invoice_date": None, "due_date": None, "po_number": None,
            "currency": "EUR", "payment_terms": "other",
            "payment_terms_detail": "2% discount if paid within 10 days, otherwise net 30",
            "line_items": [{"description": "Pendant shade, smoked glass", "quantity": 40, "unit_price": 31.0, "line_total": 1240.0}],
            "subtotal": 1240.0, "vat_amount": 0.0, "stated_total": 1240.0,
        },
    },
]


def render_few_shot(examples=FEW_SHOT_INVOICES):
    parts = ["<examples>"]
    for ex in examples:
        parts += [
            "<example>",
            f"<document>\n{ex['document']}\n</document>",
            f"<reasoning>{ex['reasoning']}</reasoning>",
            f"<{ex['tool']}_input>{json.dumps(ex['input'])}</{ex['tool']}_input>",
            "</example>",
        ]
    parts.append("</examples>")
    return "\n".join(parts)


def build_prompt(document, version="v2", few_shot=True):
    """Document first, then instructions, then examples (long input at the top)."""
    rules = EXTRACTION_PROMPT_V1 if version == "v1" else EXTRACTION_PROMPT_V2
    examples = ("\n\nWorked examples:\n" + render_few_shot()) if few_shot else ""
    return f"<document>\n{document}\n</document>\n\n{rules}{examples}"
