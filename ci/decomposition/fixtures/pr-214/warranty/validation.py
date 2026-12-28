"""Request validation for new claims."""
import re

SERIAL = re.compile(r"[A-Z]{2}\d{6}")


def validate_claim_request(payload: dict) -> list[str]:
    errors = []
    for key in ("customer_id", "order_id", "category", "serial", "part"):
        if not payload.get(key):
            errors.append(f"missing {key}")
    serial = payload.get("serial", "")
    if serial and not SERIAL.match(serial):
        errors.append("serial must be two letters and six digits")
    return errors
