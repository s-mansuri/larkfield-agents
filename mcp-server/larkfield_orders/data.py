"""In-memory stand-in for Larkfield Home's order system.

The ids and amounts match support-agent/mock_tools.py so the same cases run in both builds.
"""
import os
from datetime import date

CUSTOMERS = {
    "C-9912": {"customer_id": "C-9912", "name": "Alex Wong", "tier": "gold"},
    "C-0417": {"customer_id": "C-0417", "name": "Noor Saleh", "tier": "standard"},  # no orders: valid empty
}

ORDERS = {
    "12345": {"order_id": "12345", "customer_id": "C-9912", "status": "delivered",
              "delivered_on": "2026-05-15", "total_usd": 149.99,
              "items": [{"sku": "BK-001", "name": "Wireless Headphones", "price_usd": 149.99}]},
    "55501": {"order_id": "55501", "customer_id": "C-9912", "status": "delivered",
              "delivered_on": "2026-10-02", "total_usd": 1299.00,
              "items": [{"sku": "LT-900", "name": "Laptop", "price_usd": 1299.00}]},
    "60210": {"order_id": "60210", "customer_id": "C-9912", "status": "delivered",
              "delivered_on": "2026-09-28", "total_usd": 89.00,
              "items": [{"sku": "KT-220", "name": "Electric Kettle", "price_usd": 89.00}]},
    # 60388 is a valid refund (delivered a week ago, under the ceiling). Its first refund attempt of each
    # session hits a payment-processor timeout: the case that reaches the server's error path legitimately.
    "60388": {"order_id": "60388", "customer_id": "C-9912", "status": "delivered",
              "delivered_on": "2026-10-05", "total_usd": 64.00,
              "items": [{"sku": "LM-031", "name": "Desk Lamp", "price_usd": 64.00}]},
    # 77777 sits on the warehouse shard that times out on the first read of each session.
    "77777": {"order_id": "77777", "customer_id": "C-9912", "status": "in_transit",
              "delivered_on": None, "total_usd": 42.50,
              "items": [{"sku": "CB-010", "name": "USB-C Cable (2-pack)", "price_usd": 42.50}]},
}

FLAKY_ORDERS = {"77777"}
FLAKY_REFUNDS = {"60388"}   # first request_refund per session: payment processor timeout
RETURN_WINDOW_DAYS = 30
REFUND_CEILING_USD = 500.00  # Leila Nasser's rule: above this, a human approves


def today() -> date:
    """The policy clock. LARKFIELD_TODAY pins it so demos and tests are repeatable."""
    return date.fromisoformat(os.environ.get("LARKFIELD_TODAY", "2026-10-12"))


def access_mode() -> str:
    """'read-write' (default) or 'read-only'. A read-only key cannot issue refunds."""
    return os.environ.get("LARKFIELD_ACCESS", "read-write")
