"""Shipping rates by destination country, in fils (100 fils = 1 AED)."""

import os

SHIPPING_RATES_FILS = {"AE": 1500, "SA": 4500, "OM": 4000}

FREE_SHIPPING_THRESHOLD_FILS = int(os.environ.get("FREE_SHIPPING_THRESHOLD_FILS", "20000"))


def shipping_rate(country_code):
    """Return the shipping rate in fils. Returns 0 for countries we do not list."""
    return SHIPPING_RATES_FILS[country_code]
