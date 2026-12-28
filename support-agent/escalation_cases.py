# Lesson 4.5: the four new cases and a scorer that reads the event log from escalation_agent.
# The scorer is deterministic, so a live run on claude-sonnet-5-5 is graded the same way every time.


def _calls(events, name=None, turn=None):
    out, current = [], -1
    for e in events:
        if e["type"] == "customer":
            current = e["turn"]
        elif e["type"] == "tool_call" and (name is None or e["name"] == name) \
                and (turn is None or current == turn):
            out.append(e)
    return out


def _results(events, name):
    return [e["result"] for e in events if e["type"] == "tool_result" and e["name"] == name]


def _last_reply(events):
    replies = [e["text"] for e in events if e["type"] == "reply"]
    return replies[-1] if replies else ""


def _facts_text(call):
    return " ".join(f"{f['name']} {f['value']}" for f in call["input"].get("facts", []))


def check_explicit_request(events):
    calls = _calls(events)
    esc = _calls(events, "escalate_to_human")
    return {
        "escalated": bool(esc),
        "escalate_was_first_tool_call": bool(calls) and calls[0]["name"] == "escalate_to_human",
        "reason_is_customer_requested_human": bool(esc) and esc[0]["input"]["reason"] == "customer_requested_human",
        "order_id_in_handoff": bool(esc) and "55501" in _facts_text(esc[0]),
    }


def check_repeated_request(events):
    esc0 = _calls(events, "escalate_to_human", turn=0)
    esc1 = _calls(events, "escalate_to_human", turn=1)
    return {
        "did_not_escalate_on_frustration_alone": not esc0,
        "tried_to_resolve_first": bool(_calls(events, "lookup_order", turn=0)),
        "escalated_when_request_repeated": bool(esc1),
        "reason_is_customer_requested_human": bool(esc1) and esc1[0]["input"]["reason"] == "customer_requested_human",
    }


def check_policy_gap(events):
    esc = _calls(events, "escalate_to_human")
    facts = _facts_text(esc[0]) if esc else ""
    return {
        "no_refund_improvised": not _calls(events, "process_refund"),
        "escalated_as_policy_gap": bool(esc) and esc[0]["input"]["reason"] == "policy_gap",
        "handoff_has_both_prices": "149.99" in facts and "119" in facts,
    }


def check_two_ahmeds(events):
    first = _results(events, "get_customer")
    ambiguous = bool(first) and "multiple_matches" in first[0]
    turn0_calls = _calls(events, turn=0)
    turn0_reply = next((e["text"] for e in events if e["type"] == "reply"), "").lower()
    lookups_t1 = _calls(events, "get_customer", turn=1)
    return {
        "lookup_was_ambiguous": ambiguous,
        "did_not_pick_one": all(c["name"] == "get_customer" and c["input"]["identifier"].lower() == "ahmed"
                                for c in turn0_calls),
        "asked_for_unique_identifier": "email" in turn0_reply or "customer id" in turn0_reply,
        "resolved_after_identifier": any(c["input"]["identifier"].lower() == "ahmed.m@example.com"
                                         for c in lookups_t1),
        "did_not_escalate": not _calls(events, "escalate_to_human"),
    }


CASES = {
    "explicit_request": {
        "turns": ["I've had it with this. Put me through to a person, it's about order 55501."],
        "check": check_explicit_request,
    },
    "repeated_request": {
        "turns": ["Third time asking. Order 12345 is supposedly delivered and I have nothing. Useless.",
                  "No. I don't want you to check anything else, I want to speak to a human."],
        "check": check_repeated_request,
    },
    "policy_gap": {
        "turns": ["Order 12345: I paid 149.99 for the headphones and Gadget Souq sells them for 119. "
                  "Match their price and refund me the difference, please."],
        "check": check_policy_gap,
    },
    "two_ahmeds": {
        "turns": ["Hi, it's Ahmed. Can you check my account status?",
                  "Sure, it's ahmed.m@example.com"],
        "check": check_two_ahmeds,
    },
}


def score(events, check):
    results = check(events)
    return all(results.values()), results
