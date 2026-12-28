# Module 4 mocks: the Domain 1/5 mocks plus two customers called Ahmed and the escalation backend.
# Additive: mock_tools.py is imported, not edited.
import copy

import mock_tools
from escalation import escalate_to_human

MOCK_CUSTOMERS = copy.deepcopy(mock_tools.MOCK_CUSTOMERS)
MOCK_CUSTOMERS.update({
    "C-2041": {"customer_id": "C-2041", "name": "Ahmed Al-Mansoori", "email": "ahmed.m@example.com",
               "account_status": "active", "tier": "silver", "created_at": 1701388800, "verified": True},
    "C-3307": {"customer_id": "C-3307", "name": "Ahmed Khan", "email": "a.khan@example.com",
               "account_status": "active", "tier": "standard", "created_at": 1714521600, "verified": True},
})

MOCK_ORDERS = mock_tools.MOCK_ORDERS


def get_customer(identifier: str) -> dict:
    """ID or email -> one record; a name -> one record, or a multiple_matches signal."""
    if identifier in MOCK_CUSTOMERS:
        return MOCK_CUSTOMERS[identifier]
    for c in MOCK_CUSTOMERS.values():
        if c["email"].lower() == identifier.lower():
            return c
    hits = [c for c in MOCK_CUSTOMERS.values() if identifier.lower() in c["name"].lower()]
    if len(hits) == 1:
        return hits[0]
    if len(hits) > 1:
        return {"multiple_matches": [c["customer_id"] for c in hits], "count": len(hits),
                "hint": "Ask the customer for their email address or customer ID."}
    return {"isError": False, "found": False, "identifier": identifier}


TOOL_FUNCTIONS = {
    "get_customer": get_customer,
    "lookup_order": mock_tools.lookup_order,
    "process_refund": mock_tools.process_refund,
    "escalate_to_human": escalate_to_human,
}
