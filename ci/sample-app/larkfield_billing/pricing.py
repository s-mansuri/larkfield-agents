"""Line pricing. All amounts in this module are integer fils (100 fils = 1 AED)."""


def line_total_fils(item):
    """Return quantity x unit price for one cart line, in fils."""
    return item["quantity"] * item["unit_price_fils"]


def vat_fils(amount_fils, rate=0.05):
    """UAE VAT at 5%, rounded to the nearest fils."""
    return round(amount_fils * rate)
