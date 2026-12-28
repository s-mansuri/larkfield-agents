"""HTTP-facing handlers for warranty claims."""
import uuid
from datetime import date

from .eligibility import is_within_warranty
from .models import Claim
from .pricing import repair_quote
from .store import get_claim, save_claim
from .validation import validate_claim_request


def create_claim(payload: dict, purchase_date: date, today: date) -> dict:
    errors = validate_claim_request(payload)
    if errors:
        return {"status": 400, "errors": errors}
    if not is_within_warranty(payload["category"], today, purchase_date):
        return {"status": 422, "errors": ["outside warranty"]}
    claim = Claim(claim_id=str(uuid.uuid4()), customer_id=payload["customer_id"],
                  order_id=payload["order_id"], category=payload["category"],
                  serial=payload["serial"], purchase_date=purchase_date, claim_date=today,
                  amount_fils=repair_quote(payload["category"], payload["part"]))
    save_claim(claim)
    return {"status": 201, "claim_id": claim.claim_id}


def get_claim_status(customer_id: str, claim_id: str) -> dict:
    claim = get_claim(claim_id, customer_id)
    if claim is None:
        return {"status": 404}
    return {"status": 200, "claim_status": claim.status}
