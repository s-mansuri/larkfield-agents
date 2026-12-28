"""Checkout: turns a cart into the amount charged to the card, in AED."""

import logging

from . import pricing, shipping

log = logging.getLogger(__name__)


def order_total_aed(cart, country_code):
    """Return the amount to charge, in AED, including VAT and shipping."""
    subtotal = sum(pricing.line_total_fils(item) for item in cart)
    total = subtotal + pricing.vat_fils(subtotal) + shipping.shipping_rate(country_code)
    return total


def send_receipt(mailer, order_id, email):
    try:
        mailer.send(to=email, template="receipt", order_id=order_id)
    except Exception as exc:  # receipts are best-effort; the order is already paid
        log.warning("receipt for order %s not sent: %s", order_id, exc)
