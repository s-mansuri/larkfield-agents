"""Order pricing: discount codes, UAE VAT and rounding.

Discount codes are looked up case-insensitively after trimming whitespace. VAT is applied to the
discounted subtotal, and the total is rounded to fils (2 dp, half-up) as the last step.
Codes and rates are maintained by the marketing team in DISCOUNT_CODES.
"""

from decimal import ROUND_HALF_UP, Decimal

VAT_RATE = Decimal("0.05")  # UAE VAT
DISCOUNT_CODES = {"WELCOME10": Decimal("0.10"), "EID15": Decimal("0.15")}


def apply_discount(subtotal: Decimal, code: str | None) -> Decimal:
    """Return the subtotal after the discount for `code`. Unknown or missing codes give no discount."""
    rate = DISCOUNT_CODES.get(code.strip().upper(), Decimal("0"))
    return subtotal - (subtotal * rate)


def order_total(subtotal: Decimal, code: str | None = None) -> Decimal:
    """Discount first, then VAT, rounded to fils (2 dp, half-up)."""
    discounted = apply_discount(subtotal, code)
    with_vat = discounted * (1 + VAT_RATE)
    return with_vat.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
