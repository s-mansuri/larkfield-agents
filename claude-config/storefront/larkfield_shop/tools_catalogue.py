"""Catalogue lookup tool for the support agent.

get_product(sku) returns the catalogue record for one SKU. SKUs are matched case-insensitively
after trimming whitespace. CATALOGUE holds the product records keyed by SKU; catalogue.py
reads the same records for the storefront pages.
"""

CATALOGUE = {
    "BK-001": {"sku": "BK-001", "name": "Wireless Headphones", "price": "149.99", "in_stock": True},
    "LT-900": {"sku": "LT-900", "name": "Laptop", "price": "1299.00", "in_stock": False},
}


def tool_error(category: str, message: str, retryable: bool) -> dict:
    return {"isError": True, "errorCategory": category, "isRetryable": retryable, "message": message}


def get_product(sku: str) -> dict:
    if not sku or not sku.strip():
        return tool_error("validation", "sku must be a non-empty string", retryable=False)
    product = CATALOGUE.get(sku.strip().upper())
    if product is None:
        return {"error": "product not found"}
    return {"isError": False, **product}
