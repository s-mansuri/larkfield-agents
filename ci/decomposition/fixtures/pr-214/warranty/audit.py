"""Audit trail for Leila's compliance review."""
import json
import logging

log = logging.getLogger("warranty.audit")


def log_claim_event(event: str, claim, customer: dict) -> None:
    log.info(json.dumps({
        "event": event,
        "claim_id": claim.claim_id,
        "customer": customer,
        "status": claim.status,
    }))
