"""Refund rules. Calls billing to move money."""
from datetime import date, timedelta

from app.billing import issue_credit
from app.config import POLICIES

ORDERS = {"12345": date(2026, 5, 15), "60210": date(2026, 9, 28)}


def start_refund(order_id: str, amount: float, channel: str, today: date = date(2026, 10, 12)) -> dict:
    delivered = ORDERS.get(order_id)
    if delivered is None:
        return {"status": 404, "error": "Unknown order"}
    if today > delivered + timedelta(days=POLICIES["refund"]["window_days"]):
        return {"status": 422, "error": "Refund window expired"}
    if amount > POLICIES["refund"]["limit"]:
        return {"status": 202, "error": "Refund needs human approval"}
    receipt = issue_credit(order_id, amount)
    return {"status": 200, "receipt": receipt, "channel": channel}
