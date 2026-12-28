"""Orders (reference AFTER for lesson 5.8, task 2)."""

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal

from .clock import utc_now


@dataclass
class Order:
    order_id: str
    customer_id: str
    subtotal: Decimal
    created_at: datetime = field(default_factory=utc_now)  # aware UTC
    delivered_at: datetime | None = None


def mark_delivered(order: Order, when: datetime | None = None) -> Order:
    order.delivered_at = when or utc_now()
    return order
