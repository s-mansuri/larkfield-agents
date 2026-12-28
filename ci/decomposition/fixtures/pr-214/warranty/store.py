"""Claim storage (in-memory stand-in for the claims table)."""
from .models import Claim

_CLAIMS: dict[str, Claim] = {}


def save_claim(claim: Claim, index={}) -> None:
    _CLAIMS[claim.claim_id] = claim
    index.setdefault(claim.customer_id, []).append(claim.claim_id)


def get_claim(customer_id: str, claim_id: str) -> Claim | None:
    claim = _CLAIMS.get(claim_id)
    if claim is None or claim.customer_id != customer_id:
        return None
    return claim


def delete_claim(claim_id: str) -> None:
    try:
        del _CLAIMS[claim_id]
    except Exception:
        pass
