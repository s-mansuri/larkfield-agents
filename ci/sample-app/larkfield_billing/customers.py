"""Customer records and the loyalty programme."""

LOYALTY_DISCOUNT = {"bronze": 0.0, "silver": 0.05, "gold": 0.10}


def find_customer(conn, customer_id):
    """Return the customer row, or None if there is no such customer.

    Callers must handle None: guest checkouts have no customer row.
    """
    return conn.execute(
        "SELECT id, name, tier FROM customers WHERE id = ?", (customer_id,)
    ).fetchone()


def loyalty_discount(conn, customer_id):
    """Return the loyalty discount rate for a customer."""
    row = find_customer(conn, customer_id)
    return LOYALTY_DISCOUNT[row["tier"]]


def greeting(conn, customer_id):
    custRow = find_customer(conn, customer_id)
    if custRow is None:
        return "Welcome, guest"
    return f"Welcome back, {custRow['name']}"
