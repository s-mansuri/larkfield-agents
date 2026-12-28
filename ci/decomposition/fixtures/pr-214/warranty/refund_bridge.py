"""When a repair is impossible, refund the quoted amount through the support refund tool."""
from .models import Claim

REFUND_CEILING_AED = 500


def issue_refund(process_refund, claim: Claim) -> dict:
    if claim.status != "approved":
        return {"error": "claim_not_approved"}
    result = process_refund(order_id=claim.order_id, amount=claim.amount_fils)
    claim.status = "refunded"
    return result
