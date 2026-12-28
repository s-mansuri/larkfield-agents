"""extract_invoice and extract_credit_note (Task 4.3, lessons 6.5-6.7).

Three kinds of field, three meanings:
  required, non-null  always present in the source: supplier_name, currency.
  required, nullable  the key is always returned; null means "the document does
                      not say". This is what stops the model inventing a PO number.
  optional            may be omitted: the *_detail strings, which only mean
                      something when the matching enum is "other" or "unclear".

Enums carry "other" (+ a detail string) for values outside the list, and "unclear"
for a value that is present but ambiguous. null and "unclear" are different
defects: absent versus ambiguous.

strict: true budget (structured-outputs docs, "JSON Schema limitations"): across
ALL strict schemas in one request, at most 24 optional parameters and 16 parameters
with union types (anyOf or type arrays such as ["string", "null"]). The two tools
are sent together in lesson 6.7, so they share one budget; schema_budget() checks it.
"""

from typing import Literal, Optional

from pydantic import BaseModel, Field

CURRENCIES = ["AED", "USD", "EUR", "GBP", "SAR", "CNY", "INR", "other", "unclear"]
PAYMENT_TERMS = ["due_on_receipt", "net_30", "net_60", "net_90", "other", "unclear"]
CREDIT_REASONS = ["return", "damaged", "pricing_error", "short_delivery", "other", "unclear"]

STR_OR_NULL = {"type": ["string", "null"]}
NUM_OR_NULL = {"type": ["number", "null"]}


def _nullable(schema, description):
    return {**schema, "description": description}


LINE_ITEM = {
    "type": "object",
    "properties": {
        "description": {"type": "string"},
        "quantity": _nullable(NUM_OR_NULL, "Units as stated. null if not stated."),
        "unit_price": _nullable(NUM_OR_NULL, "Price per unit as stated. null if the document gives only a line or order total."),
        "line_total": _nullable(NUM_OR_NULL, "Line amount as printed. null if not printed; never compute it."),
    },
    "required": ["description", "quantity", "unit_price", "line_total"],
    "additionalProperties": False,
}

EXTRACT_INVOICE = {
    "name": "extract_invoice",
    "description": (
        "Record one supplier INVOICE (a request for payment) as structured data. Use it "
        "only for invoices, never for credit notes. Copy values as the document states "
        "them, normalised by the rules in the prompt. Return null for any nullable field "
        "the document does not state; never infer, compute or guess a value. Use "
        "'unclear' when a value is present but ambiguous, and 'other' plus the matching "
        "*_detail field when it is clear but not in the list."
    ),
    "strict": True,
    "input_schema": {
        "type": "object",
        "properties": {
            "supplier_name": {"type": "string", "description": "Legal or trading name of the issuer."},
            "invoice_number": _nullable(STR_OR_NULL, "As printed, including prefixes."),
            "invoice_date": _nullable(STR_OR_NULL, "YYYY-MM-DD."),
            "due_date": _nullable(STR_OR_NULL, "YYYY-MM-DD, only when a due date is printed. Do not compute it from terms."),
            "po_number": _nullable(STR_OR_NULL, "Larkfield purchase-order reference, e.g. LH-PO-55102."),
            "currency": {"type": "string", "enum": CURRENCIES},
            "currency_detail": {"type": "string", "description": "What the document shows. Only when currency is other or unclear."},
            "payment_terms": {
                "anyOf": [{"type": "string", "enum": PAYMENT_TERMS}, {"type": "null"}],
                "description": "null when no terms are stated.",
            },
            "payment_terms_detail": {"type": "string", "description": "The terms as written. Only when payment_terms is other or unclear."},
            "line_items": {"type": "array", "items": LINE_ITEM},
            "subtotal": _nullable(NUM_OR_NULL, "Amount before VAT as printed."),
            "vat_amount": _nullable(NUM_OR_NULL, "VAT as printed."),
            "stated_total": _nullable(NUM_OR_NULL, "The total the document says is payable, as printed."),
        },
        "required": [
            "supplier_name", "invoice_number", "invoice_date", "due_date", "po_number",
            "currency", "payment_terms", "line_items", "subtotal", "vat_amount", "stated_total",
        ],
        "additionalProperties": False,
    },
}

EXTRACT_CREDIT_NOTE = {
    "name": "extract_credit_note",
    "description": (
        "Record one supplier CREDIT NOTE (money the supplier owes back, usually against "
        "an earlier invoice) as structured data. Use it only for credit notes, never for "
        "invoices. Same rules: null when not stated, 'unclear' when ambiguous, 'other' "
        "plus the *_detail field when not in the list."
    ),
    "strict": True,
    "input_schema": {
        "type": "object",
        "properties": {
            "supplier_name": {"type": "string"},
            "credit_note_number": _nullable(STR_OR_NULL, "As printed."),
            "credit_note_date": _nullable(STR_OR_NULL, "YYYY-MM-DD."),
            "original_invoice_number": _nullable(STR_OR_NULL, "The invoice this credit is against."),
            "currency": {"type": "string", "enum": CURRENCIES},
            "currency_detail": {"type": "string"},
            "reason": {"type": "string", "enum": CREDIT_REASONS},
            "reason_detail": {"type": "string", "description": "Only when reason is other or unclear."},
            "credit_total": _nullable(NUM_OR_NULL, "Total credited, as printed."),
        },
        "required": [
            "supplier_name", "credit_note_number", "credit_note_date",
            "original_invoice_number", "currency", "reason", "credit_total",
        ],
        "additionalProperties": False,
    },
}

TOOLS = {t["name"]: t for t in (EXTRACT_INVOICE, EXTRACT_CREDIT_NOTE)}

# The 6.6 "before": every field required and non-nullable, currency a free string.
# Kept so the lesson can show what it does to a sparse invoice.
EXTRACT_INVOICE_NAIVE = {
    "name": "extract_invoice",
    "description": "Extract the invoice.",
    "input_schema": {
        "type": "object",
        "properties": {
            "supplier_name": {"type": "string"},
            "invoice_number": {"type": "string"},
            "invoice_date": {"type": "string"},
            "due_date": {"type": "string"},
            "po_number": {"type": "string"},
            "currency": {"type": "string"},
            "payment_terms": {"type": "string"},
            "stated_total": {"type": "number"},
        },
        "required": [
            "supplier_name", "invoice_number", "invoice_date", "due_date",
            "po_number", "currency", "payment_terms", "stated_total",
        ],
    },
}

# Documented strict limits (structured-outputs docs, fetched 2026-10-12).
MAX_STRICT_TOOLS, MAX_OPTIONAL, MAX_UNION = 20, 24, 16


def _walk(schema):
    """Yield every property schema, nested ones included, with its parent's required list."""
    if schema.get("type") == "object" or "properties" in schema:
        required = set(schema.get("required", []))
        for name, prop in schema.get("properties", {}).items():
            yield name, prop, name in required
            yield from _walk(prop)
    if "items" in schema:
        yield from _walk(schema["items"])
    for branch in schema.get("anyOf", []):
        yield from _walk(branch)


def schema_budget(schemas):
    """Count optional and union-typed parameters across the strict schemas of one request.

    Nested properties are counted too. The docs say "total parameters" without saying
    whether nested ones count, so this counts them: the conservative reading.
    """
    optional = union = 0
    for s in schemas:
        # Pydantic-generated schemas keep nested models under $defs; walk those too.
        roots = [s, *s.get("$defs", {}).values()]
        for _, prop, is_required in (x for r in roots for x in _walk(r)):
            optional += not is_required
            union += isinstance(prop.get("type"), list) or "anyOf" in prop
    return {
        "schemas": len(schemas), "optional": optional, "union": union,
        "ok": len(schemas) <= MAX_STRICT_TOOLS and optional <= MAX_OPTIONAL and union <= MAX_UNION,
    }


# --- The same contract as Pydantic models, for client.messages.parse() (lesson 6.5) ---

class LineItem(BaseModel):
    description: str
    quantity: Optional[float]
    unit_price: Optional[float] = Field(description="Price per unit as stated; null if only a total is given.")
    line_total: Optional[float]


class Invoice(BaseModel):
    supplier_name: str
    invoice_number: Optional[str]
    invoice_date: Optional[str] = Field(description="YYYY-MM-DD.")
    due_date: Optional[str] = Field(description="Only when printed; never computed.")
    po_number: Optional[str]
    currency: Literal["AED", "USD", "EUR", "GBP", "SAR", "CNY", "INR", "other", "unclear"]
    currency_detail: str = Field(default="", description="Only when currency is other or unclear.")
    payment_terms: Optional[Literal["due_on_receipt", "net_30", "net_60", "net_90", "other", "unclear"]]
    payment_terms_detail: str = Field(default="", description="Only when payment_terms is other or unclear.")
    line_items: list[LineItem]
    subtotal: Optional[float]
    vat_amount: Optional[float]
    stated_total: Optional[float]
