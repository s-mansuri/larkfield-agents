import json

import pytest
from anthropic import transform_schema

from extraction import choose, extract, models, schema
from extraction.tests.conftest import Stub, msg, text, thinking, tool

INVOICE = schema.EXTRACT_INVOICE["input_schema"]
CREDIT = schema.EXTRACT_CREDIT_NOTE["input_schema"]


def objects(s):
    if s.get("type") == "object":
        yield s
    for p in s.get("properties", {}).values():
        yield from objects(p)
    if "items" in s:
        yield from objects(s["items"])


# --- 6.6 schema design --------------------------------------------------------------

def test_every_object_is_closed_and_required_names_exist():
    for s in (INVOICE, CREDIT):
        for obj in objects(s):
            assert obj["additionalProperties"] is False
            assert set(obj["required"]) <= set(obj["properties"])


def test_only_the_detail_strings_are_optional():
    opt = set(INVOICE["properties"]) - set(INVOICE["required"])
    assert opt == {"currency_detail", "payment_terms_detail"}
    assert set(CREDIT["properties"]) - set(CREDIT["required"]) == {"currency_detail", "reason_detail"}


def test_fields_the_source_may_lack_are_nullable():
    for f in ("invoice_number", "invoice_date", "due_date", "po_number", "subtotal", "vat_amount", "stated_total"):
        assert "null" in INVOICE["properties"][f]["type"], f
    assert {"type": "null"} in INVOICE["properties"]["payment_terms"]["anyOf"]


def test_enums_carry_other_and_unclear():
    for values in (schema.CURRENCIES, schema.PAYMENT_TERMS, schema.CREDIT_REASONS):
        assert "other" in values and "unclear" in values


def test_both_strict_tools_fit_one_request_budget():
    b = schema.schema_budget([INVOICE, CREDIT])
    assert b == {"schemas": 2, "optional": 4, "union": 15, "ok": True}


def test_a_draft_with_nullable_detail_fields_breaks_the_union_budget():
    draft = json.loads(json.dumps([INVOICE, CREDIT]))
    for s in draft:
        for k in list(s["properties"]):
            if k.endswith("_detail"):
                s["properties"][k] = {"type": ["string", "null"]}
                s["required"].append(k)
    b = schema.schema_budget(draft)
    assert b["union"] == 19 and not b["ok"]  # documented limit: 16 union-typed params


def test_pydantic_model_is_the_same_contract():
    t = transform_schema(schema.Invoice)
    assert set(t["required"]) == set(INVOICE["required"])
    assert schema.schema_budget([t])["ok"]


# --- tool_choice rules ---------------------------------------------------------------

@pytest.mark.parametrize("model", ["claude-opus-5-5", "claude-sonnet-5-5", "claude-fable-5-2"])
@pytest.mark.parametrize("mode", [{"type": "any"}, {"type": "tool", "name": "extract_invoice"}])
def test_forced_and_any_refused_before_the_api_does(model, mode):
    with pytest.raises(ValueError):
        models.check_tool_choice(model, mode)


def test_haiku_accepts_forced_and_any():
    models.check_tool_choice("claude-haiku-5-5", {"type": "any"})
    models.check_tool_choice("claude-haiku-5-5", {"type": "auto"})


# --- 6.5 the same extraction two ways ---------------------------------------------------

RECORD = {"supplier_name": "X", "currency": "AED", "line_items": []}


def test_prose_json_breaks_on_a_fenced_reply():
    s = Stub(msg([text('Here is the JSON:\n```json\n{"supplier_name": "X"}\n```')], stop="end_turn"))
    with pytest.raises(extract.ExtractionError, match="not JSON"):
        extract.extract_prose_json(s, "doc")


def test_exam_path_forces_the_tool_on_haiku_without_sampling_params():
    s = Stub(msg([tool("extract_invoice", RECORD)]))
    assert extract.extract_tool(s, "doc") == RECORD
    kw = s.calls[0]
    assert kw["model"] == "claude-haiku-5-5"
    assert kw["tool_choice"] == {"type": "tool", "name": "extract_invoice"}
    assert kw["tools"][0]["strict"] is True
    assert not {"temperature", "top_p", "top_k"} & set(kw)
    assert kw["messages"][-1]["role"] == "user"  # no assistant prefill


def test_exam_path_on_opus_fails_in_our_code_not_at_the_api():
    with pytest.raises(ValueError):
        extract.extract_tool(Stub(), "doc", model="claude-opus-5-5")


def test_auto_strict_reads_the_tool_block_after_thinking_and_text():
    s = Stub(msg([thinking(), text("Extracting."), tool("extract_invoice", RECORD)]))
    assert extract.extract_auto_strict(s, "doc") == ("extract_invoice", RECORD)
    assert s.calls[0]["tool_choice"] == {"type": "auto"}
    assert "extract_invoice" in s.calls[0]["messages"][0]["content"]


def test_auto_strict_text_only_answer_is_an_error():
    s = Stub(msg([text("This is an invoice from X.")], stop="end_turn"))
    with pytest.raises(extract.ExtractionError):
        extract.extract_auto_strict(s, "doc")


def test_native_structured_output_uses_output_config_and_reads_text():
    s = Stub(msg([text(json.dumps(RECORD))], stop="end_turn"))
    assert extract.extract_native(s, "doc") == RECORD
    fmt = s.calls[0]["output_config"]["format"]
    assert fmt["type"] == "json_schema" and fmt["schema"] is INVOICE
    assert "output_format" not in s.calls[0] and "tools" not in s.calls[0]


@pytest.mark.parametrize("stop", ["refusal", "max_tokens"])
def test_native_refusal_and_truncation_are_errors(stop):
    with pytest.raises(extract.ExtractionError):
        extract.extract_native(Stub(msg([text("{")], stop=stop)), "doc")


# --- 6.7 choosing the tool --------------------------------------------------------------

CREDIT_REC = {"supplier_name": "X", "currency": "AED", "reason": "damaged"}


def test_auto_with_two_tools_can_leave_you_without_a_record():
    s = Stub(msg([text("This document is a credit note, not an invoice.")], stop="end_turn"))
    with pytest.raises(extract.ExtractionError):
        choose.extract_unknown_auto(s, "doc")


def test_any_sends_both_tools_and_returns_whichever_was_chosen():
    s = Stub(msg([tool("extract_credit_note", CREDIT_REC)]))
    assert choose.extract_unknown_any(s, "doc") == ("extract_credit_note", CREDIT_REC)
    assert s.calls[0]["tool_choice"] == {"type": "any"}
    assert {t["name"] for t in s.calls[0]["tools"]} == {"extract_invoice", "extract_credit_note"}


def test_current_platform_variant_uses_auto_on_opus():
    s = Stub(msg([tool("extract_credit_note", CREDIT_REC)]))
    choose.extract_unknown_current(s, "doc")
    assert s.calls[0]["model"] == "claude-opus-5-5" and s.calls[0]["tool_choice"] == {"type": "auto"}


def test_extraction_is_forced_before_enrichment_and_results_go_back_in_one_message():
    record = {**RECORD, "po_number": "LH-PO-55102"}
    s = Stub(
        msg([tool("extract_invoice", record)]),
        msg([text("Checking."), tool("match_purchase_order", {"po_number": "LH-PO-55102"}, id="t2")]),
        msg([text("MATCH")], stop="end_turn"),
    )
    rec, verdict = choose.extract_then_enrich(s, "doc")
    first, second, third = s.calls
    assert first["tool_choice"] == {"type": "tool", "name": "extract_invoice"}
    assert {t["name"] for t in first["tools"]} == {"extract_invoice", "match_purchase_order"}
    assert second["model"] == "claude-sonnet-5-5" and "tool_choice" not in second
    results = third["messages"][-1]["content"]
    assert [r["type"] for r in results] == ["tool_result"] and results[0]["tool_use_id"] == "t2"
    assert json.loads(results[0]["content"])["found"] is True
    assert verdict == "MATCH"


def test_current_enrichment_moves_the_order_into_code():
    s = Stub(msg([text(json.dumps(RECORD))], stop="end_turn"), msg([text("NO_PO")], stop="end_turn"))
    _, verdict = choose.extract_then_enrich_current(s, "doc")
    assert "output_config" in s.calls[0] and "tools" not in s.calls[0]
    assert s.calls[0]["model"] == "claude-opus-5-5"
    assert verdict == "NO_PO"


def test_parse_helper_passes_the_pydantic_model():
    from types import SimpleNamespace

    class ParseStub:
        calls = []

        @property
        def messages(self):
            return self

        def parse(self, **kw):
            self.calls.append(kw)
            return SimpleNamespace(stop_reason="end_turn", parsed_output="INVOICE")

    s = ParseStub()
    assert extract.extract_parsed(s, "doc") == "INVOICE"
    assert s.calls[0]["output_format"] is schema.Invoice
