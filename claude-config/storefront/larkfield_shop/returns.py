"""Returns: courier delivery timestamps and the return window.

delivered_at arrives from the courier API as ISO 8601 with a Z suffix. A delivered order can be
returned for RETURN_WINDOW after delivery; within_return_window() is what the returns form and
the support agent both call.
"""

from datetime import datetime, timedelta

RETURN_WINDOW = timedelta(days=14)


def parse_courier_timestamp(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00")).replace(tzinfo=None)


def within_return_window(delivered_at: datetime, now: datetime | None = None) -> bool:
    now = now or datetime.utcnow()
    return now - delivered_at <= RETURN_WINDOW
