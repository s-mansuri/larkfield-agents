"""Time-dependent behaviour: return windows, weekly reports, invoice stamps and restocks."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal

from larkfield_shop.inventory import Inventory
from larkfield_shop.invoices import due_date, stamp
from larkfield_shop.orders import Order
from larkfield_shop.reports import orders_last_7_days
from larkfield_shop.returns import parse_courier_timestamp, within_return_window


def _courier_iso(days_ago: int) -> str:
    when = datetime.now(timezone.utc) - timedelta(days=days_ago)
    return when.strftime("%Y-%m-%dT%H:%M:%SZ")


def test_delivered_three_days_ago_is_returnable():
    assert within_return_window(parse_courier_timestamp(_courier_iso(3)))


def test_delivered_twenty_days_ago_is_not_returnable():
    assert not within_return_window(parse_courier_timestamp(_courier_iso(20)))


def test_new_order_appears_in_weekly_report():
    order = Order("O-1", "C-9912", Decimal("10"))
    assert orders_last_7_days([order]) == [order]


def test_invoice_stamp_keeps_z_suffix_for_finance():
    value = stamp()
    assert value.endswith("Z") and "+00:00" not in value


def test_invoice_due_in_thirty_days():
    issued = due_date() - timedelta(days=30)
    assert abs((due_date(issued) - issued) - timedelta(days=30)) < timedelta(seconds=1)


def test_restock_records_time_and_quantity():
    inv = Inventory({"BK-001": 1})
    inv.restock("BK-001", 4)
    assert inv.available("BK-001") == 5
    assert "BK-001" in inv.last_restock
