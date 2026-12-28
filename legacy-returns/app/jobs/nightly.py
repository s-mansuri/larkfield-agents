"""Nightly reconciliation: re-credits refunds the processor dropped."""
from app import billing


def recredit_dropped(dropped: list[tuple[str, float]]) -> list[str]:
    return [billing.credit_back(order_id, amount) for order_id, amount in dropped]
