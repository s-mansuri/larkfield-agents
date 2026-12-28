import threading
import time

from anthropic.types import ToolUseBlock

import multi_concern as mc
from fakeclient import Fake, msg

PLAN = {"customer_identifier": "alex.wong@example.com", "concerns": [
    {"id": "c1", "kind": "refund", "summary": "cracked laptop screen, refund $1,299", "order_id": "55501", "amount": 1299},
    {"id": "c2", "kind": "order_status", "summary": "was headphones order delivered?", "order_id": "12345", "amount": None},
    {"id": "c3", "kind": "account", "summary": "account shows silver, expects gold", "order_id": None, "amount": None}]}


def test_decompose_forces_the_tool_on_haiku():
    fake = Fake([msg([ToolUseBlock(type="tool_use", id="d", name="record_concerns", input=PLAN)], "tool_use")])
    assert mc.decompose(fake, mc.THREE_ISSUE_MESSAGE) == PLAN
    call = fake.calls[0]
    assert call["model"] == "claude-haiku-5-5" and call["tool_choice"] == {"type": "tool", "name": "record_concerns"}


def test_shared_facts_are_fetched_once_and_go_into_every_brief():
    facts = mc.shared_case_facts(PLAN)
    assert facts["verified_customer_id"] == "C-9912" and set(facts["orders"]) == {"55501", "12345"}
    for item in PLAN["concerns"]:
        assert "C-9912" in mc.brief_for(item, facts) and "55501" in mc.brief_for(item, facts)


def test_items_are_investigated_in_parallel(monkeypatch):
    seen = []

    def slow(role, brief):
        seen.append(threading.get_ident()); time.sleep(0.2); return '{"id": "x"}'
    monkeypatch.setattr(mc, "run_subagent", slow)
    t0 = time.perf_counter()
    mc.investigate(PLAN, mc.shared_case_facts(PLAN))
    assert time.perf_counter() - t0 < 0.45 and len(set(seen)) == 3


def test_uncovered_names_the_item_the_reply_dropped():
    assert mc.uncovered(PLAN, "Refund escalated...\nDelivered...\nCOVERED: c1, c2") == ["c3"]
    assert mc.uncovered(PLAN, "...\nCOVERED: c1,c2,c3") == []
    assert mc.uncovered(PLAN, "A friendly reply with no index line.") == ["c1", "c2", "c3"]
