"""The only code that moves money: posts a credit to the payment processor (stubbed)."""


def _post_credit(order_id: str, amount: float) -> str:
    if amount <= 0:
        raise ValueError("amount must be positive")
    return f"CR-{order_id}-{int(amount * 100)}"
