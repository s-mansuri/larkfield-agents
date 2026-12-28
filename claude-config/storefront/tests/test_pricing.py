from decimal import Decimal

from larkfield_shop.pricing import order_total


def test_total_without_code_has_no_discount(subtotal):
    assert order_total(subtotal) == Decimal("210.00")


def test_welcome10_takes_ten_percent_before_vat(subtotal):
    assert order_total(subtotal, "WELCOME10") == Decimal("189.00")


def test_code_is_case_and_space_insensitive(subtotal):
    assert order_total(subtotal, " welcome10 ") == Decimal("189.00")


def test_unknown_code_gives_no_discount(subtotal):
    assert order_total(subtotal, "NOPE") == Decimal("210.00")
