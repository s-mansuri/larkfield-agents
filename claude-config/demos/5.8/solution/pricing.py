"""Order pricing (reference AFTER for lesson 5.8, task 1: the one-guard fix)."""

from decimal import ROUND_HALF_UP, Decimal

VAT_RATE = Decimal("0.05")  # UAE VAT
DISCOUNT_CODES = {"WELCOME10": Decimal("0.10"), "EID15": Decimal("0.15")}


def apply_discount(subtotal: Decimal, code: str | None) -> Decimal:
    """Return the subtotal after the discount for `code`. Unknown or missing codes give no discount."""
    if not code:
        return subtotal
    rate = DISCOUNT_CODES.get(code.strip().upper(), Decimal("0"))
    return subtotal - (subtotal * rate)


def order_total(subtotal: Decimal, code: str | None = None) -> Decimal:
    """Discount first, then VAT, rounded to fils (2 dp, half-up)."""
    discounted = apply_discount(subtotal, code)
    with_vat = discounted * (1 + VAT_RATE)
    return with_vat.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
