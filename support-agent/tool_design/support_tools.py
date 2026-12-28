"""Lesson 3.3: the support agent's tools with GOOD descriptions (the 3.1 standard), and two system prompts.

The tools are not the problem in this lesson. The BEFORE system prompt is: it ties the word "order"
to the lookup_order tool, so a customer who says "in order to" or "I want to order" gets an order lookup
when the request is about their account.
"""

TOOLS = [
    {"name": "get_customer",
     "description": (
         "Retrieve ONE customer's account record: name, email, loyalty tier, account status and whether "
         "their identity is verified. Input: a customer ID ('C-' followed by 4 digits, e.g. C-9912) or the "
         "email address registered on the account. Use for questions about the account itself (tier, "
         "email, address, status) and as the first step before any refund. Does not return orders; use "
         "lookup_order for those."),
     "input_schema": {"type": "object",
                      "properties": {"identifier": {"type": "string",
                                                    "description": "Customer ID like C-9912, or an email address."}},
                      "required": ["identifier"]}},
    {"name": "lookup_order",
     "description": (
         "Retrieve ONE order by its order number: status, items, totals, delivery date. Input: a 5-digit "
         "order number, optionally with '#'. Use only when the customer is asking about a specific order "
         "they have placed. Does not accept customer IDs or emails and returns nothing about the account."),
     "input_schema": {"type": "object",
                      "properties": {"identifier": {"type": "string", "description": "5-digit order number, e.g. 12345."}},
                      "required": ["identifier"]}},
    {"name": "process_refund",
     "description": (
         "Issue a refund against ONE verified order. Inputs: order_id (5 digits, already retrieved with "
         "lookup_order) and amount in USD. Call get_customer first: the refund is refused unless the "
         "customer's identity has been verified in this conversation."),
     "input_schema": {"type": "object",
                      "properties": {"order_id": {"type": "string"}, "amount": {"type": "number"}},
                      "required": ["order_id", "amount"]}},
]

# BEFORE: written by someone fixing a real complaint ("the agent asked me for my order number twice").
# The fix keys on a WORD, not on what the customer needs.
SYSTEM_BEFORE = (
    "You are Larkfield Home's customer support agent. Be concise and professional. "
    "Customers often mention orders in passing, so whenever a message contains the word 'order', "
    "always look up the order first before doing anything else."
)

# AFTER: the instruction states the goal and leaves tool choice to the descriptions.
SYSTEM_AFTER = (
    "You are Larkfield Home's customer support agent. Be concise and professional. "
    "Work out what the customer needs, then use the tool whose description fits that need. "
    "If you need an identifier the customer has not given, ask for it."
)

CASES = [
    # Account questions where 'order' appears only as a word.
    {"id": "in-order-to", "expect": "get_customer",
     "query": "In order to update the email on my account, what do you need? My customer ID is C-9912."},
    {"id": "want-to-order", "expect": "get_customer",
     "query": "I want to order a second kettle. Is my gold-tier discount still active? I'm alex.wong@example.com."},
    {"id": "order-of-steps", "expect": "get_customer",
     "query": "What's the order of steps to close my account? Customer C-9912."},
    # Controls: genuine order questions must still go to lookup_order.
    {"id": "control-order", "expect": "lookup_order",
     "query": "Where is order 12345?"},
    {"id": "control-account", "expect": "get_customer",
     "query": "What tier is account C-9912 on?"},
]
