"""Monthly claims report for Mariam's operations review."""
from collections import Counter

from .money import to_aed


def monthly_summary(claims) -> dict:
    by_status = Counter(c.status for c in claims)
    total = sum(c.amount_fils for c in claims)
    return {
        "claims": len(claims),
        "by_status": dict(by_status),
        "quoted_total_aed": to_aed(total),
        "average_quote_aed": to_aed(total / len(claims)),
    }
