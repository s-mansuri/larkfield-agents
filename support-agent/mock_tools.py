# Mock implementations of the three tools defined in tools_v2.py.
# In production, these would hit real backend systems (Salesforce, order
# management, payment processor). For training, they return canned data
# so the focus stays on the agentic loop, not the integration plumbing.

MOCK_CUSTOMERS = {
    "C-9912": {
        "customer_id": "C-9912",
        "name": "Alex Wong",
        "email": "alex.wong@example.com",
        "account_status": "active",
        "tier": "gold",
        "created_at": 1696118400,   # Session 2: Unix epoch SECONDS (int)
        "verified": True,           # Session 2: prerequisite flag the Pre gate reads
    },
}

MOCK_ORDERS = {
    "12345": {
        "order_id": "12345",
        "customer_id": "C-9912",
        "order_date": "2026-05-12T09:15:00Z",  # Session 2: ISO 8601 w/ Z
        "status": "delivered",
        "status_code": 2,
        "shipped_at": "15/05/2026 14:30",      # Session 2: DD/MM/YYYY local
        "items": [
            {"sku": "BK-001", "name": "Wireless Headphones", "price": 149.99},
        ],
        "total": 149.99,
        "shipping": "Standard, delivered 2026-05-15",
    },
    "55501": {
        "order_id": "55501",
        "customer_id": "C-9912",
        "order_date": "2026-09-29T10:00:00Z",
        "status": "delivered",
        "items": [{"sku": "LT-900", "name": "Laptop", "price": 1299.00}],
        "total": 1299.00,
        "shipping": "Express, delivered 2026-10-02",   # same delivery date as mcp-server/larkfield_orders/data.py
    },
}


def get_customer(identifier: str) -> dict:
    """Mock get_customer — looks up a customer by ID or email."""
    if identifier in MOCK_CUSTOMERS:
        return MOCK_CUSTOMERS[identifier]
    for customer in MOCK_CUSTOMERS.values():
        if customer["email"] == identifier:
            return customer
    return {"error": "customer_not_found", "identifier": identifier}


def lookup_order(identifier: str) -> dict:
    """Mock lookup_order — strips '#' prefix and looks up order by ID."""
    clean_id = identifier.lstrip("#")
    if clean_id in MOCK_ORDERS:
        return MOCK_ORDERS[clean_id]
    return {"error": "order_not_found", "identifier": identifier}


def process_refund(order_id: str, amount: float, reason: str | None = None) -> dict:
    """Mock process_refund — simulates a refund."""
    if order_id not in MOCK_ORDERS:
        return {"error": "order_not_found", "order_id": order_id}
    order = MOCK_ORDERS[order_id]
    if amount > order["total"]:
        return {"error": "amount_exceeds_order_total", "order_total": order["total"]}
    return {
        "status": "refund_processed",
        "order_id": order_id,
        "refund_amount": amount,
        "refund_id": f"R-{order_id}-001",
    }


TOOL_FUNCTIONS = {
    "get_customer": get_customer,
    "lookup_order": lookup_order,
    "process_refund": process_refund,
}
