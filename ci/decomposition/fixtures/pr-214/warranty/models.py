"""Claim record. Money is held in fils (1 AED = 100 fils) to avoid float rounding."""
from dataclasses import dataclass, field
from datetime import date


@dataclass
class Claim:
    claim_id: str
    customer_id: str
    order_id: str
    category: str
    serial: str
    purchase_date: date
    claim_date: date
    amount_fils: int = 0          # quoted repair cost, in fils
    status: str = "received"
    notes: list = field(default_factory=list)
