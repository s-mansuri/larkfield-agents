# Lesson 4.3, Task 5.1: the multi-issue context layer. Offline, no key.
from issue_layer import render_issue_layer, two_issue_session, update_issue_layer


def test_single_slot_case_facts_lose_the_first_order():
    facts, _ = two_issue_session()
    assert facts["order_id"] == "55501" and facts["order_total"] == 1299.0   # 12345 overwritten


def test_issue_layer_keeps_one_record_per_order():
    _, layer = two_issue_session()
    assert set(layer) == {"12345", "55501"}
    assert layer["12345"]["refund"] == {"refund_id": "R-12345-001", "amount": 149.99}
    assert "refund" not in layer["55501"]
    text = render_issue_layer(layer)
    assert text.startswith("OPEN ISSUES") and "order 12345" in text and "order 55501" in text


def test_failures_do_not_create_issues():
    layer = {}
    update_issue_layer("lookup_order", {"error": "order_not_found", "identifier": "999"}, layer)
    assert layer == {}
