"""Inventory (reference AFTER for lesson 5.8, task 2; stock reservation, task 3, is still a plan).

Task 3 is a new feature with several valid designs: reserve at add-to-cart, reserve at checkout
with a time-to-live, or decrement only when payment succeeds. Each has different oversell and
abandoned-cart behaviour, which is why it goes to plan mode.
"""

from datetime import datetime

from .clock import utc_now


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
        self.last_restock[sku] = utc_now()

    def sell(self, sku: str, qty: int) -> None:
        if qty > self.available(sku):
            raise ValueError(f"insufficient stock for {sku}")
        self._stock[sku] -= qty
