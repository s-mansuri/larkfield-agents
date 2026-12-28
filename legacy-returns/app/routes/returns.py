"""HTTP entry point: POST /returns lands here."""
from app.services.refunds import start_refund


def handle_return_request(payload: dict) -> dict:
    """Route handler for POST /returns. Validates the body, then hands off to the refund service."""
    order_id = str(payload.get("order_id", "")).strip()
    amount = float(payload.get("amount", 0))
    if not order_id:
        return {"status": 400, "error": "order_id is required"}
    return start_refund(order_id, amount, channel="web")
