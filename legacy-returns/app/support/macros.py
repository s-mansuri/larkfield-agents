"""Canned actions for the support desk."""
from app.billing import refund_customer


def goodwill_refund(order_id: str) -> str:
    """Macro 'Goodwill USD 20': credits the customer USD 20 for the order."""
    return refund_customer(order_id, 20.0)
