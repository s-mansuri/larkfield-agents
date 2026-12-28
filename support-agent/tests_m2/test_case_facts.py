# Lessons 4.1-4.2: case facts, trim, and multiple-match signalling (offline).
import case_facts as cf
from mock_tools import TOOL_FUNCTIONS as BASE


def test_facts_accumulate_and_ignore_failures():
    facts = {}
    cf.update_case_facts("get_customer", cf.get_customer("C-9912"), facts)
    cf.update_case_facts("lookup_order", BASE["lookup_order"]("12345"), facts)
    cf.update_case_facts("lookup_order", {"error": "order_not_found"}, facts)          # ignored
    cf.update_case_facts("lookup_order", {"isError": False, "found": False}, facts)    # ignored (d2 s1 shape)
    cf.update_case_facts("process_refund", BASE["process_refund"]("12345", 50), facts)
    assert facts == {"customer_id": "C-9912", "verified": True, "order_id": "12345", "order_total": 149.99,
                     "order_status": "delivered", "refund": {"refund_id": "R-12345-001", "refund_amount": 50}}
    assert cf.render_case_facts(facts).startswith("CASE FACTS")


def test_trim_keeps_the_join_key_and_passes_errors_through():
    seen = cf.trim_for_context("lookup_order", BASE["lookup_order"]("12345"))
    assert set(seen) == {"order_id", "customer_id", "status", "total", "order_date"}
    err = {"error": "order_not_found"}
    assert cf.trim_for_context("lookup_order", err) is err


def test_two_alexes_signal_instead_of_picking():
    r = cf.get_customer("Alex")
    assert r["multiple_matches"] == ["C-9912", "C-1001"] and r["count"] == 2
    facts = {}
    cf.update_case_facts("get_customer", r, facts)
    assert facts == {}


def test_a_hook_substitute_reaches_the_model_untrimmed():
    """Seen live: trimming the gate's substitute left {"status": "blocked"} with no reason."""
    import json
    from anthropic.types import TextBlock, ToolUseBlock
    from fakeclient import Fake, msg
    refund = ToolUseBlock(type="tool_use", id="t1", name="process_refund", input={"order_id": "12345", "amount": 50})
    fake = Fake([msg([refund], "tool_use"), msg([TextBlock(type="text", text="ok")], "end_turn")])
    cf.run(fake, "refund $50 on 12345")
    sent = json.loads(fake.calls[1]["messages"][-1]["content"][0]["content"])
    assert sent["status"] == "blocked" and "verified" in sent["reason"].lower()
