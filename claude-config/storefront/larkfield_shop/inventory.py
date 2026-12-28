"""Inventory: stock levels per SKU, restocks and sales.

Stock is decremented when a sale is recorded. last_restock records when each SKU was last
replenished, for the weekly stock report. Quantities are whole units; there is no partial
stock and no back-ordering.
"""

from datetime import datetime


class Inventory:
    def __init__(self, stock: dict[str, int]):
        self._stock = dict(stock)
        self.last_restock: dict[str, datetime] = {}

    def available(self, sku: str) -> int:
        return self._stock.get(sku, 0)

    def restock(self, sku: str, qty: int) -> None:
        if qty <= 0:
            raise ValueError("restock quantity must be positive")
        self._stock[sku] = self.available(sku) + qty
        self.last_restock[sku] = datetime.utcnow()

    def sell(self, sku: str, qty: int) -> None:
        if qty > self.available(sku):
            raise ValueError(f"insufficient stock for {sku}")
        self._stock[sku] -= qty
