from router import QUERIES, route, run_tree


def test_anticipated_single_intent_works():
    out = run_tree(QUERIES[0])
    assert [c[0] for c in out["calls"]] == ["lookup_order"] and out["calls"][0][2]["status"] == "delivered"


def test_two_intents_get_one_branch_and_the_pattern_grabs_the_wrong_number():
    out = run_tree(QUERIES[1])
    names = [c[0] for c in out["calls"]]
    assert names == ["lookup_order"]                       # the tier question is never looked at
    assert out["calls"][0][1] == {"identifier": "9912"}    # \d{4,6} matched inside C-9912
    assert out["calls"][0][2]["error"] == "order_not_found"


def test_mandated_sequence_is_where_the_tree_is_right():
    out = run_tree(QUERIES[2])
    assert [c[0] for c in out["calls"]] == ["get_customer", "lookup_order", "process_refund"]
    assert out["calls"][-1][2]["status"] == "refund_processed"


def test_unanticipated_phrasing_falls_through():
    assert route(QUERIES[3])[0] == "ask"


def test_gates_still_apply_inside_the_tree():
    out = run_tree("Refund $1299 on order 55501 for customer C-9912.")
    assert out["calls"][-1][2]["status"] == "escalated"
