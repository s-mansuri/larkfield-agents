"""Weekly reports: orders placed in the last seven days."""

from datetime import datetime, timedelta

from .orders import Order


def orders_last_7_days(orders: list[Order], now: datetime | None = None) -> list[Order]:
    cutoff = (now or datetime.utcnow()) - timedelta(days=7)
    return [o for o in orders if o.created_at >= cutoff]
