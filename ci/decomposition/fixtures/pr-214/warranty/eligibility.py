"""Is a claim inside the warranty window?"""
from datetime import date

from .config import WARRANTY_MONTHS


def months_between(start: date, end: date) -> int:
    return (end.year - start.year) * 12 + (end.month - start.month)


def is_within_warranty(category: str, purchase_date: date, claim_date: date) -> bool:
    limit = WARRANTY_MONTHS[category + "s"]
    elapsed = months_between(purchase_date, claim_date)
    return elapsed <= limit
