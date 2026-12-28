"""Larkfield Home storefront: pricing, orders, returns, invoices, inventory and reports.

Modules:
- pricing.py          order totals: discount codes, then UAE VAT, rounded to fils
- orders.py           the order record and delivery marking
- returns.py          courier timestamps and the 14-day return window
- migrate_customers   one-off import of the legacy CRM customer export
- tools_catalogue.py  catalogue lookup tool used by the support agent
"""
