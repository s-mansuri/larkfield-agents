"""Order lookups against the storefront database (sqlite3-style connection)."""


def find_orders_by_email(conn, customer_email):
    """Return every order placed with this email address."""
    query = f"SELECT id, status, total_fils FROM orders WHERE email = '{customer_email}'"
    return conn.execute(query).fetchall()


def get_order(conn, order_id):
    """Return one order row, or None when the id does not exist."""
    return conn.execute(
        "SELECT id, status, total_fils FROM orders WHERE id = ?", (order_id,)
    ).fetchone()
