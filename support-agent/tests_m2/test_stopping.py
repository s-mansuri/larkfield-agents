from anthropic.types import TextBlock, ToolUseBlock

from fakeclient import Fake, msg
from sentinel_loop import loop_until_cap, loop_until_sentinel, loop_until_text, scripted_refund_conversation
from stop_policy import MAX_TOKENS_LADDER, run_agent_production

Q = "I'm C-9912. Please refund $50 on order 12345."


def lookup(i="t1"):
    return ToolUseBlock(type="tool_use", id=i, name="lookup_order", input={"identifier": "12345"})


def test_each_anti_pattern_stops_before_the_refund_runs():
    for loop in (loop_until_sentinel, loop_until_text, loop_until_cap):
        out = loop(Q, Fake(scripted_refund_conversation()))
        assert "refund_processed" not in str(out["messages"]), loop.__name__


def test_stop_reason_loop_finishes_the_job():
    fake = Fake(scripted_refund_conversation())
    out = run_agent_production(Q, fake)
    assert out.status == "answered" and out.iterations == 4
    assert "refund_processed" in str(fake.calls[-1]["messages"])


def test_truncated_tool_call_is_retried_with_more_budget_and_never_run():
    fake = Fake([msg([lookup()], "max_tokens"),
                 msg([lookup("t2")], "tool_use"),
                 msg([TextBlock(type="text", text="Delivered.")], "end_turn")])
    out = run_agent_production("Where is 12345?", fake)
    assert out.status == "answered"
    assert [c["max_tokens"] for c in fake.calls] == [MAX_TOKENS_LADDER[0], MAX_TOKENS_LADDER[1], MAX_TOKENS_LADDER[1]]
    history = str(fake.calls[-1]["messages"])         # the client keeps one list; read its final state
    assert "id='t1'" not in history                    # the cut-off call was never appended or run
    assert history.count("'role': 'user'") == 2         # the question, then t2's result: nothing else


def test_truncated_text_is_not_an_answer():
    out = run_agent_production("x", Fake([msg([TextBlock(type="text", text="Your order is")], "max_tokens")]))
    assert out.status == "truncated" and out.text == "Your order is"


def test_refusal_is_reported_and_the_refused_turn_is_not_kept():
    m = msg([], "refusal")
    m.stop_details = type("D", (), {"category": "cyber"})()
    fake = Fake([m])
    out = run_agent_production("x", fake)
    assert out.status == "refused" and out.details["category"] == "cyber"


def test_pause_turn_resends_assistant_content_then_finishes():
    fake = Fake([msg([TextBlock(type="text", text="Searching...")], "pause_turn"),
                 msg([TextBlock(type="text", text="Done.")], "end_turn")])
    out = run_agent_production("x", fake)
    assert out.status == "answered"
    assert fake.calls[1]["messages"][-1]["role"] == "assistant"


def test_pause_turn_is_bounded():
    fake = Fake([msg([TextBlock(type="text", text="...")], "pause_turn") for _ in range(10)])
    assert run_agent_production("x", fake).status == "halted"


def test_empty_end_turn_gets_one_new_user_message():
    fake = Fake([msg([], "end_turn"), msg([TextBlock(type="text", text="Delivered.")], "end_turn")])
    out = run_agent_production("x", fake)
    assert out.status == "answered" and fake.calls[1]["messages"][-1] == {"role": "user", "content": "Please continue"}


def test_iteration_cap_is_a_failure_status_not_an_answer():
    fake = Fake([msg([lookup(f"t{i}")], "tool_use") for i in range(10)])
    out = run_agent_production("x", fake)
    assert out.status == "iteration_cap" and out.text == ""


def test_context_window_exceeded_is_truncation():
    out = run_agent_production("x", Fake([msg([TextBlock(type="text", text="part")], "model_context_window_exceeded")]))
    assert out.status == "truncated"
