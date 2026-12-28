"""Billing facade. Older modules import the money function under the names they grew up with.

All three public names below are the SAME function.
"""
from ._gateway import _post_credit as issue_credit

refund_customer = issue_credit   # name used by the 2020 support macros
credit_back = issue_credit       # name used by the nightly reconciliation job

__all__ = ["issue_credit", "refund_customer", "credit_back"]
