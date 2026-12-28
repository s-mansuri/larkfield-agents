"""How lesson 4.11 plugs into the Module 6 pipeline (extraction/schema.py).

Two pieces:
  1. with_field_confidence(tool): the Module 6 extraction tool, plus a required `field_confidence`
     object asking the model for a 0-1 score per scalar field. This is the "have models output
     field-level confidence scores" half of Task 5.5. The scores are RAW: calibrate.py turns them into
     thresholds on labelled data before they route anything.
  2. from_module6(...): one Module 6 result -> the record shape segments/calibrate/routing read.

Numeric bounds (minimum/maximum) are not supported by strict schemas (structured-outputs docs), so
the 0-1 range is stated in the description and clamped here.
"""
import copy

# Module 6 field name -> the common name used across invoices and credit notes in this package.
FIELD_MAP = {
    "supplier_name": "supplier_name",
    "invoice_number": "document_number", "credit_note_number": "document_number",
    "invoice_date": "document_date", "credit_note_date": "document_date",
    "po_number": "po_number", "currency": "currency",
    "subtotal": "subtotal", "vat_amount": "vat_amount",
    "stated_total": "total", "credit_total": "total",
}

CONFIDENCE_PROMPT = (
    "In field_confidence, give each field a number from 0 to 1: how likely it is that the value you "
    "recorded is exactly what the document states. Score low when the text is faint, split across "
    "pages, or could be read two ways. Do not score a field high because it looks plausible."
)


def with_field_confidence(tool):
    """Return a copy of a Module 6 tool definition with a required field_confidence object."""
    t = copy.deepcopy(tool)
    schema = t["input_schema"]
    scored = [name for name in schema["properties"] if name in FIELD_MAP]
    schema["properties"]["field_confidence"] = {
        "type": "object",
        "description": "Per-field confidence, 0 to 1. " + CONFIDENCE_PROMPT,
        "properties": {name: {"type": "number"} for name in scored},
        "required": scored,
        "additionalProperties": False,
    }
    schema["required"] = list(schema["required"]) + ["field_confidence"]
    return t


def _clamp(x):
    try:
        return min(1.0, max(0.0, float(x)))
    except (TypeError, ValueError):
        return 0.0                                     # unparseable confidence is no confidence


def from_module6(doc_id, doc_type, record, supplier=None):
    """One Module 6 extraction (tool input dict incl. field_confidence) -> a calibration record."""
    conf = record.get("field_confidence", {})
    fields = {FIELD_MAP[k]: {"value": v, "confidence": _clamp(conf.get(k))}
              for k, v in record.items() if k in FIELD_MAP}
    return {"doc_id": doc_id, "doc_type": doc_type, "supplier": supplier or record.get("supplier_name"),
            "template": "unknown", "fields": fields, "truth": {}}
