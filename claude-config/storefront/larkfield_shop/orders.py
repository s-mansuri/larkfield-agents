"""Orders: the order record, its timestamps and delivery marking."""

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal


@dataclass
class Order:
    order_id: str
    customer_id: str
    subtotal: Decimal
    created_at: datetime = field(default_factory=datetime.utcnow)  # naive UTC
    delivered_at: datetime | None = None


def mark_delivered(order: Order, when: datetime | None = None) -> Order:
    order.delivered_at = when or datetime.utcnow()
    return order
