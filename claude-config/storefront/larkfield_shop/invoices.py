"""Supplier invoices: payment due dates and the timestamps sent to the finance system."""

from datetime import datetime, timedelta

PAYMENT_TERMS = timedelta(days=30)


def due_date(issued_at: datetime | None = None) -> datetime:
    return (issued_at or datetime.utcnow()) + PAYMENT_TERMS


def stamp(issued_at: datetime | None = None) -> str:
    """ISO 8601 UTC with a Z suffix: the finance system rejects '+00:00'."""
    return (issued_at or datetime.utcnow()).strftime("%Y-%m-%dT%H:%M:%SZ")
