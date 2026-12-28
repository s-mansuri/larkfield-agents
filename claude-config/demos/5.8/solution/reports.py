"""Weekly reports (reference AFTER for lesson 5.8, task 2)."""

from datetime import datetime, timedelta

from .clock import utc_now
from .orders import Order


def orders_last_7_days(orders: list[Order], now: datetime | None = None) -> list[Order]:
    cutoff = (now or utc_now()) - timedelta(days=7)
    return [o for o in orders if o.created_at >= cutoff]
