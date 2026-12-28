"""Supplier invoices (reference AFTER for lesson 5.8, task 2)."""

from datetime import datetime, timedelta

from .clock import to_iso_z, utc_now

PAYMENT_TERMS = timedelta(days=30)


def due_date(issued_at: datetime | None = None) -> datetime:
    return (issued_at or utc_now()) + PAYMENT_TERMS


def stamp(issued_at: datetime | None = None) -> str:
    """ISO 8601 UTC with a Z suffix: the finance system rejects '+00:00'."""
    return to_iso_z(issued_at or utc_now())
