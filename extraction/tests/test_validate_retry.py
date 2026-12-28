import json
import pathlib

import pytest

from extraction import retry
from extraction.tests.conftest import Stub, msg, tool
from extraction.validate import reconcile, route, validate

TRUTH = json.loads((pathlib.Path(__file__).parents[1] / "invoices" / "truth.json").read_text())


def rec(doc_id):
    return json.loads(json.dumps(TRUTH[doc_id]["record"]))


# --- semantic checks (reconcile) ------------------------------------------------

def test_mismatched_invoice_is_flagged_with_both_totals():
    out = reconcile(rec("inv-003-mismatch"))
    assert out["calculated_total"] == 3228.75 and out["stated_total"] == 3328.75
    assert out["conflict_detected"] is True
    assert route(out, []) == "human"


@pytest.mark.parametrize("doc", ["inv-001-table", "inv-002-email", "inv-005-ddmm", "inv-008-stacked"])
def test_consistent_invoices_reconcile_cleanly(doc):
    out = reconcile(rec(doc))
    assert out["conflict_detected"] is False and out["calculated_total"] == out["stated_total"]


def test_no_conflict_is_asserted_on_incomplete_data():
    out = reconcile(rec("inv-007-external-schedule"))  # unit prices are in Schedule B
    assert out["calculated_total"] is None and out["conflict_detected"] is False


def test_wrong_field_placement_shows_up_as_a_line_conflict():
    r = rec("inv-008-stacked")
    r["line_items"][0]["unit_price"] = 1872.0  # the Line column copied into unit_price
    out = reconcile(r)
    assert out["conflict_detected"] and "line 1" in out["conflict_reasons"][0]


def test_vat_that_is_not_five_percent_is_flagged():
    r = rec("inv-001-table")
    r["vat_amount"], r["stated_total"] = 500.0, 9900.0
    assert any("VAT" in x for x in reconcile(r)["conflict_reasons"])


# --- correctable errors (validate) ---------------------------------------------------

def test_non_iso_date_is_a_format_error():
    r = rec("inv-005-ddmm")
    r["invoice_date"] = "03/09/2026"
    assert [e["kind"] for e in validate(r)] == ["format"]


def test_other_without_detail_is_a_structure_error():
    r = rec("inv-005-ddmm")
    del r["payment_terms_detail"]
    assert validate(r)[0]["field"] == "payment_terms_detail"


def test_nulls_are_not_errors_by_default_but_are_under_the_naive_rule():
    r = rec("inv-007-external-schedule")
    assert validate(r) == []
    assert [e["kind"] for e in validate(r, completeness=True)] == ["absent"]


# --- retry --------------------------------------------------------------------------------

def test_retry_sends_document_failed_extraction_and_specific_error():
    bad = rec("inv-005-ddmm")
    bad["invoice_date"] = "03/09/2026"
    s = Stub(msg([tool("extract_invoice", rec("inv-005-ddmm"))]))
    out, report = retry.extract_with_retry(s, "DOC-TEXT", bad)
    prompt = s.calls[0]["messages"][0]["content"]
    assert "DOC-TEXT" in prompt
    assert '"invoice_date": "03/09/2026"' in prompt
    assert "invoice_date '03/09/2026' is not a YYYY-MM-DD date" in prompt
    assert s.calls[0]["tool_choice"] == {"type": "tool", "name": "extract_invoice"}
    assert out["invoice_date"] == "2026-09-03"
    assert report["resolved_by_kind"] == {"format": 1} and report["route"] == "accept"


def test_absent_data_is_never_sent_for_retry():
    s = Stub()  # any call would fail: the queue is empty
    out, report = retry.extract_with_retry(s, "doc", rec("inv-007-external-schedule"), completeness=True)
    assert s.calls == [] and report["attempts"] == 0
    assert [e["kind"] for e in report["not_retried"]] == ["absent"]


def test_absent_unit_price_is_a_correct_null_and_routes_accept():
    # 6.9-B decision (2026-10-12): a value the document does not print is a correct extraction,
    # not a low-confidence or contradictory one (Exam Guide 4.4 / 5.5), so it neither retries nor
    # goes to a person. A conflict or an unclear currency on the same record still would.
    out, report = retry.extract_with_retry(Stub(), "doc", rec("inv-007-external-schedule"), completeness=True)
    assert report["route"] == "accept" and out["conflict_detected"] is False
    unclear = dict(rec("inv-007-external-schedule"), currency="unclear", currency_detail="$")
    assert retry.extract_with_retry(Stub(), "doc", unclear, completeness=True)[1]["route"] == "human"


def test_naive_retry_burns_calls_on_absent_data():
    same = rec("inv-007-external-schedule")
    s = Stub(*[msg([tool("extract_invoice", same)]) for _ in range(3)])
    _, report = retry.naive_retry(s, "doc", same)
    assert report["attempts"] == 3 and report["unresolved"]


def test_retry_stops_when_nothing_changes():
    bad = rec("inv-005-ddmm")
    bad["invoice_date"] = "03/09/2026"
    s = Stub(msg([tool("extract_invoice", bad)]), msg([tool("extract_invoice", bad)]))
    _, report = retry.extract_with_retry(s, "doc", bad, max_retries=2)
    assert report["attempts"] == 1 and report["route"] == "human"


def test_conflicts_are_routed_not_retried():
    s = Stub()
    out, report = retry.extract_with_retry(s, "doc", rec("inv-003-mismatch"))
    assert s.calls == [] and out["conflict_detected"] and report["route"] == "human"


def test_missing_vat_means_no_calculated_total_and_no_conflict():
    r = rec("inv-001-table")
    r["vat_amount"] = None  # printed subtotal and total, no VAT line
    out = reconcile(r)
    assert out["calculated_total"] is None and out["conflict_detected"] is False
