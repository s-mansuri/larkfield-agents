"""Validation and reconciliation (Task 4.4, lesson 6.9).

Two different kinds of check, kept apart on purpose:

  validate()   problems the MODEL can fix if told about them: a date not in
               YYYY-MM-DD, "other" with no detail, a currency symbol left in a
               number. Retrying with these errors usually works.
  reconcile()  arithmetic on the SOURCE: calculated_total next to stated_total and
               a conflict_detected flag. A conflict is the supplier's mistake (or
               ours), not the model's; asking again would only pressure the model
               to change a correctly copied figure. Conflicts go to a person.

A null is neither. An absent PO number is a correct extraction, and a retry that
asks for it is futile: the information is not in the document.

Strict tool use removes the SYNTAX class (bad JSON, wrong types, missing keys).
Everything here is SEMANTIC, which no schema can remove.
"""

import re

ISO_DATE = re.compile(r"^\d{4}-(0[1-9]|1[0-2])-(0[1-9]|[12]\d|3[01])$")
TOLERANCE = 0.01  # money compared with a tolerance, never ==
UAE_VAT = 0.05


def validate(record, tool="extract_invoice", completeness=False):
    """Return a list of {field, error, kind}.

    kinds "format" and "structure" are correctable by a retry. completeness=True adds
    kind "absent" for null money fields: the 6.9 "before", a rule that treats a
    missing value as an error. A retry cannot fix those.
    """
    errors = []

    def err(field, message, kind="format"):
        errors.append({"field": field, "error": message, "kind": kind})

    date_fields = ("invoice_date", "due_date") if tool == "extract_invoice" else ("credit_note_date",)
    for f in date_fields:
        v = record.get(f)
        if v is not None and not ISO_DATE.match(v):
            err(f, f"{f} '{v}' is not a YYYY-MM-DD date")
    for enum_field in ("currency", "payment_terms", "reason"):
        if record.get(enum_field) in ("other", "unclear") and not record.get(f"{enum_field}_detail"):
            err(f"{enum_field}_detail",
                f"{enum_field} is '{record[enum_field]}' but {enum_field}_detail is empty; "
                "copy what the document shows", kind="structure")
    for i, item in enumerate(record.get("line_items") or []):
        if item.get("quantity") is not None and item["quantity"] <= 0:
            err(f"line_items[{i}].quantity", f"quantity {item['quantity']} must be positive", kind="structure")
    if record.get("due_date") and record.get("invoice_date") and ISO_DATE.match(record["due_date"] or "") \
            and ISO_DATE.match(record["invoice_date"] or "") and record["due_date"] < record["invoice_date"]:
        err("due_date", "due_date is before invoice_date; check day/month order", kind="format")
    if completeness:
        for i, item in enumerate(record.get("line_items") or []):
            if item.get("unit_price") is None:
                err(f"line_items[{i}].unit_price", "unit_price is missing", kind="absent")
    return errors


def reconcile(record):
    """Add calculated_total and conflict_detected. Assert a conflict only on full data."""
    out = dict(record)
    items = record.get("line_items") or []
    line_conflicts = []
    for i, item in enumerate(items):
        q, p, t = item.get("quantity"), item.get("unit_price"), item.get("line_total")
        if None not in (q, p, t) and abs(q * p - t) > TOLERANCE:
            line_conflicts.append(f"line {i + 1}: {q} x {p} = {round(q * p, 2)}, printed {t}")

    def line_amount(item):
        if item.get("line_total") is not None:
            return item["line_total"]
        if item.get("quantity") is not None and item.get("unit_price") is not None:
            return item["quantity"] * item["unit_price"]
        return None

    amounts = [line_amount(i) for i in items]
    subtotal = round(sum(amounts), 2) if items and None not in amounts else record.get("subtotal")
    vat = record.get("vat_amount")
    stated = record.get("stated_total")
    calculated = round(subtotal + vat, 2) if subtotal is not None and vat is not None else None

    reasons = list(line_conflicts)
    if calculated is not None and stated is not None and abs(calculated - stated) > TOLERANCE:
        reasons.append(f"calculated_total {calculated} != stated_total {stated} (gap {round(stated - calculated, 2)})")
    if record.get("subtotal") is not None and items and None not in amounts \
            and abs(sum(amounts) - record["subtotal"]) > TOLERANCE:
        reasons.append(f"line items sum to {round(sum(amounts), 2)}, printed subtotal {record['subtotal']}")
    if record.get("currency") == "AED" and subtotal is not None and vat is not None \
            and abs(round(subtotal * UAE_VAT, 2) - vat) > TOLERANCE:
        reasons.append(f"VAT {vat} is not 5% of {subtotal}")

    out["calculated_total"] = calculated            # None: not enough data to check
    out["conflict_detected"] = bool(reasons)        # never True on incomplete data
    out["conflict_reasons"] = reasons
    return out


def route(record, errors):
    """accept | retry | human. Pure function of the checks above."""
    if errors:
        return "retry"
    if record.get("conflict_detected") or record.get("currency") == "unclear":
        return "human"
    return "accept"
