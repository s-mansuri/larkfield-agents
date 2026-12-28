"""Product catalogue reads for the storefront and the support agent.

fetch_product() returns one product record (name, price, stock flag) from the merchandising
system, which takes about 300 ms per call in production. It returns None for an unknown SKU.
Callers include the product page, the cart and the support agent's lookup tool.
"""

from .tools_catalogue import CATALOGUE


def fetch_product(sku: str) -> dict | None:
    return CATALOGUE.get(sku)
