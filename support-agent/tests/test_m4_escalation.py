# Offline tests for lesson 4.5. No network, no key.
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import mock_tools_m4                                                    # noqa: E402
from escalation import ESCALATE_TOOL, PROMPTS, escalate_to_human, validate_handoff  # noqa: E402
from escalation_agent import run_conversation                           # noqa: E402
from escalation_cases import CASES, score                               # noqa: E402
from escalation_scripts import SCRIPTS, handoff, say, tool              # noqa: E402
from fakeclient import Fake                                             # noqa: E402


def _strict_ok(schema):
    """Every object in the schema lists all its properties as required and forbids extras."""
    if schema.get("type") == "object":
        assert schema.get("additionalProperties") is False
        assert set(schema["required"]) == set(schema["properties"])
        for sub in schema["properties"].values():
            _strict_ok(sub)
    if schema.get("type") == "array":
        _strict_ok(schema["items"])


def test_escalate_tool_is_strict_compatible():
    assert ESCALATE_TOOL["strict"] is True
    _strict_ok(ESCALATE_TOOL["input_schema"])


def test_handoff_content_checks():
    assert "customer_request is empty" in validate_handoff({"customer_request": " ", "summary": "s",
                                                            "recommended_next_step": "n"})
    assert validate_handoff({"reason": "policy_gap", "customer_request": "match", "summary": "s",
                             "recommended_next_step": "n", "facts": []})
    bad = escalate_to_human(reason="no_progress", customer_id="unverified", customer_request="",
                            summary="s", facts=[], actions_taken=[], recommended_next_step="n")
    assert bad["isError"] and bad["error_type"] == "validation"


def test_name_search_signals_two_ahmeds_and_email_resolves():
    amb = mock_tools_m4.get_customer("Ahmed")
    assert sorted(amb["multiple_matches"]) == ["C-2041", "C-3307"]
    assert mock_tools_m4.get_customer("ahmed.m@example.com")["customer_id"] == "C-2041"
    assert mock_tools_m4.get_customer("Nobody")["found"] is False


@pytest.mark.parametrize("case", list(CASES))
def test_sentiment_prompt_scripts_fail_and_calibrated_scripts_pass(case):
    for version, expected in (("sentiment", False), ("calibrated", True)):
        events = run_conversation(Fake(SCRIPTS[(version, case)]), CASES[case]["turns"], version)
        ok, detail = score(events, CASES[case]["check"])
        assert ok is expected, (version, case, detail)


def test_no_account_action_after_handoff():
    script = [handoff("customer_requested_human", "human please", "asked for a human", {"order_id": "12345"},
                      [], "call back"),
              tool("process_refund", order_id="12345", amount=10.0),
              say("done")]
    events = run_conversation(Fake(script), ["human please"], "calibrated")
    refund = [e for e in events if e["type"] == "tool_result" and e["name"] == "process_refund"][0]
    assert refund["blocked"] and refund["result"]["error_type"] == "permission"


def test_request_shape_follows_current_api_rules():
    fake = Fake(SCRIPTS[("calibrated", "explicit_request")])
    run_conversation(fake, CASES["explicit_request"]["turns"], "calibrated")
    call = fake.calls[0]
    assert call["model"] == "claude-sonnet-5-5"
    assert "tool_choice" not in call and "temperature" not in call
    assert "escalate_to_human" in [t["name"] for t in call["tools"]]
    assert "Frustration on its own is not a reason" in call["system"]


def test_before_prompt_is_the_planted_failure():
    assert "seems upset" in PROMPTS["sentiment"] and "LOOKUP POLICY" not in PROMPTS["sentiment"]


def test_missing_parcel_is_covered_by_policy_in_both_prompts():
    # The repeated-request case is a delivered-but-missing parcel. If the policy is silent on that,
    # "policy gap" is a fair reason to escalate on turn 1 and the case tests two boundaries at once
    # (live run, Sonnet 5.5: 4 of 5 did exactly that). Both prompts must carry the same clause, so
    # BEFORE and AFTER still differ only in their escalation rules.
    from escalation import PROMPTS
    for version in ("sentiment", "calibrated"):
        text = PROMPTS[version]
        assert "never arrived" in text and "replacement" in text, version
