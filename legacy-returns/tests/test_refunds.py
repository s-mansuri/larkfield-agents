from datetime import date

from app.routes.returns import handle_return_request
from app.services.refunds import start_refund


def test_inside_window_refunds():
    assert start_refund("60210", 89.0, channel="web")["status"] == 200


def test_window_expired():
    assert start_refund("12345", 10.0, channel="web")["error"] == "Refund window expired"


def test_over_limit_needs_human():
    assert start_refund("60210", 501.0, channel="web", today=date(2026, 10, 1))["status"] == 202


def test_route_requires_order_id():
    assert handle_return_request({})["status"] == 400
