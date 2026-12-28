"""Characterisation tests: each one pins the package's current behaviour.

Run from ci/sample-app:  python -m pytest tests -q
If one starts failing, behaviour changed; check with the course maintainers
before updating the expectation.
"""

import gc
import sqlite3
import warnings

import pytest

from larkfield_billing import checkout, customers, export, orders_db, shipping


@pytest.fixture
def conn():
    c = sqlite3.connect(":memory:")
    c.row_factory = sqlite3.Row
    c.executescript(
        """
        CREATE TABLE orders (id INTEGER, email TEXT, status TEXT, total_fils INTEGER);
        INSERT INTO orders VALUES (1, 'aisha@example.com', 'paid', 12000),
                                  (2, 'someone@example.com', 'paid', 99000);
        CREATE TABLE customers (id INTEGER, name TEXT, tier TEXT);
        INSERT INTO customers VALUES (7, 'Mariam', 'gold');
        """
    )
    return c


def test_p1_sql_injection_returns_other_customers_orders(conn):
    rows = orders_db.find_orders_by_email(conn, "x' OR '1'='1")
    assert len(rows) == 2  # every customer's orders leak


def test_b1_parameterised_query_is_safe(conn):
    assert orders_db.get_order(conn, "1 OR 1=1") is None


def test_p2_guest_checkout_crashes_loyalty_discount(conn):
    assert customers.loyalty_discount(conn, 7) == 0.10
    with pytest.raises(TypeError):
        customers.loyalty_discount(conn, 999)  # guest: find_customer returned None


def test_b5_greeting_handles_guest(conn):
    assert customers.greeting(conn, 999) == "Welcome, guest"


def test_p3_p4_unlisted_country_raises_despite_docstring():
    assert "Returns 0" in shipping.shipping_rate.__doc__
    with pytest.raises(KeyError):
        shipping.shipping_rate("KW")


def test_p5_total_is_fils_reported_as_aed():
    cart = [{"quantity": 2, "unit_price_fils": 4950}]  # 2 x AED 49.50 = AED 99.00
    charged = checkout.order_total_aed(cart, "AE")
    # Correct answer: 99.00 + 4.95 VAT + 15.00 shipping = AED 118.95
    assert charged == 11895  # returned as "AED", so the card is charged AED 11,895


def test_p6_export_leaves_handle_open(tmp_path):
    rows = [{"id": 1, "status": "paid", "total_fils": 12000}]
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        export.export_orders(rows, tmp_path / "out.csv")
        gc.collect()
    assert any(issubclass(w.category, ResourceWarning) for w in caught)
