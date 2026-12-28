# Lesson 3.6: metadata-driven recovery retries only what the flag permits.
import recovery as rc


def counting(results):
    calls = []
    def fn(**kw):
        calls.append(kw)
        return results[min(len(calls) - 1, len(results) - 1)]
    return fn, calls


def test_transient_is_retried_then_succeeds():
    fn, calls = counting([rc.tool_error("transient", "t/o", retryable=True), {"isError": False, "found": True}])
    assert rc.execute_with_recovery("x", {}, tools={"x": fn}, log=lambda *_: None)["found"] is True
    assert len(calls) == 2


def test_business_error_is_never_retried():
    fn, calls = counting([rc.tool_error("business", "too much", retryable=False)])
    out = rc.execute_with_recovery("x", {}, tools={"x": fn}, log=lambda *_: None)
    assert out["errorCategory"] == "business" and len(calls) == 1


def test_retries_are_bounded():
    fn, calls = counting([rc.tool_error("transient", "t/o", retryable=True)])
    out = rc.execute_with_recovery("x", {}, tools={"x": fn}, log=lambda *_: None)
    assert out["isRetryable"] and len(calls) == 1 + rc.MAX_TOOL_RETRIES


def test_tools_return_the_envelope_and_valid_empty():
    rc._reads.clear()
    assert rc.lookup_order("77777")["errorCategory"] == "transient"
    assert rc.lookup_order("77777")["found"] is True
    assert rc.lookup_order("99999") == {"isError": False, "found": False, "order_id": "99999"}
    assert rc.process_refund("12345", 200)["errorCategory"] == "business"
