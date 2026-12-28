# Domain 2 Task 2.1 — Correct version with detailed tool descriptions.

TOOLS = [
    {
        "name": "get_customer",
        "description": (
            "Retrieve a customer's profile record by their customer ID or "
            "registered email address. Use this tool ONLY when you need "
            "customer-level details: name, email, account status, loyalty tier, "
            "or contact preferences. "
            "DO NOT use this tool for order-related queries — orders are handled "
            "by the lookup_order tool. "
            "Example queries: 'What is the account status of customer C-9912?', "
            "'Look up the customer with email alice@example.com'. "
            "Input: a customer ID (format: 'C-' followed by 4 digits) or an "
            "email address. Returns: customer name, email, account status, tier."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "identifier": {
                    "type": "string",
                    "description": "Customer ID (e.g., 'C-1234') or email address",
                }
            },
            "required": ["identifier"],
        },
    },
    {
        "name": "lookup_order",
        "description": (
            "Retrieve order details by order number. Use this tool whenever the "
            "user mentions an order, purchase, shipment, delivery, or asks "
            "about something they bought. "
            "DO NOT use this tool for customer profile queries — those are "
            "handled by get_customer. "
            "Example queries: 'Check my order 12345', 'When will order #98765 "
            "arrive?', 'What did I buy last week?'. "
            "Input: an order ID (format: 4-6 digits, optionally prefixed with '#'). "
            "Returns: order date, items, status, shipping info, total amount."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "identifier": {
                    "type": "string",
                    "description": "Order ID (e.g., '12345' or '#12345')",
                }
            },
            "required": ["identifier"],
        },
    },
    {
        "name": "process_refund",
        "description": (
            "Initiate a refund against a specific order. Use this tool when the "
            "customer has explicitly requested a refund AND you have already "
            "verified the order exists via lookup_order. "
            "DO NOT use this tool without first calling lookup_order to confirm "
            "the order ID is valid. "
            "Refunds above $500 require human approval and will be rejected "
            "by the system. "
            "Input: order_id (the ID returned by lookup_order) and amount "
            "(in USD, must be ≤ the order total)."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "order_id": {
                    "type": "string",
                    "description": "Order ID previously verified via lookup_order",
                },
                "amount": {
                    "type": "number",
                    "description": "Refund amount in USD (≤ order total, ≤ $500 auto-approved)",
                },
                "reason": {
                    "type": "string",
                    "description": "Why the customer wants the refund, in one sentence (the root cause, e.g. 'arrived with a cracked screen'). Carried into any human handoff.",
                },
            },
            "required": ["order_id", "amount"],
        },
    },
]
