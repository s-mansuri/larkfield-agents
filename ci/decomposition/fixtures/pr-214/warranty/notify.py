"""Customer notifications."""
from .money import to_aed


def send_claim_email(send, claim, email: str) -> None:
    body = (f"We received warranty claim {claim.claim_id} for order {claim.order_id}. "
            f"Quoted repair cost: AED {to_aed(claim.amount_fils):.2f}.")
    try:
        send(to=email, subject="Your warranty claim", body=body)
    except Exception:
        pass
