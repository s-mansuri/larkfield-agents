"""Returns (reference AFTER for lesson 5.8, task 2): keep the offset instead of stripping it."""

from datetime import datetime, timedelta

from .clock import parse_iso_utc, utc_now

RETURN_WINDOW = timedelta(days=14)


def parse_courier_timestamp(value: str) -> datetime:
    return parse_iso_utc(value)


def within_return_window(delivered_at: datetime, now: datetime | None = None) -> bool:
    now = now or utc_now()
    return now - delivered_at <= RETURN_WINDOW
