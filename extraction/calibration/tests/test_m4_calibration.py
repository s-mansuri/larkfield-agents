# Offline tests for lesson 4.11. Run from larkfield-agents/:  python -m pytest extraction/calibration/tests
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))))

from extraction.calibration.calibrate import (fit_threshold, fit_thresholds,  # noqa: E402
                                              single_global_threshold)
from extraction.calibration.contract import from_module6, with_field_confidence  # noqa: E402
from extraction.calibration.routing import route, route_naive  # noqa: E402
from extraction.calibration.sampling import (baseline_error_rates, novel_error_patterns,  # noqa: E402
                                             simple_random_sample, stratified_sample)
from extraction.calibration.segments import (accuracy_table, failing_segments,  # noqa: E402
                                             overall_field_accuracy, wilson_interval)
from extraction.calibration.synthetic import (make_production_batch,  # noqa: E402
                                              make_validation_set)

VAL = make_validation_set()
PROD = make_production_batch()
TH = fit_thresholds(VAL)


def test_dataset_is_deterministic():
    assert make_validation_set(50) == make_validation_set(50)


def test_the_97_percent_trap():
    acc, _ = overall_field_accuracy(VAL)
    assert 0.965 < acc < 0.985                                   # looks ready to automate
    credit = next(r for r in accuracy_table(VAL, "doc_type") if r["segment"] == "credit_note")
    assert credit["upper"] < 0.90                                # a whole document type is not
    failing, _ = failing_segments(VAL, target=0.985)
    worst = failing[0]["segment"]
    assert worst == ("credit_note", "total") and failing[0]["accuracy"] < 0.7


def test_wilson_is_wider_for_small_samples():
    lo_small, _ = wilson_interval(19, 20)
    lo_big, _ = wilson_interval(950, 1000)
    assert lo_small < lo_big


def test_threshold_needs_support_and_lower_bound():
    pairs = [(0.99, True)] * 40                                  # all correct, but only 40
    assert fit_threshold(pairs, target=0.9, min_support=50)[0] is None
    pairs = [(0.99, True)] * 400 + [(0.5, False)] * 20
    t, support, lo = fit_threshold(pairs, target=0.98, min_support=50)
    assert t == 0.99 and support == 400 and lo >= 0.98


def test_confidently_wrong_segment_never_auto_accepts():
    assert TH[("credit_note", "total")]["threshold"] is None
    assert TH[("invoice_typed", "total")]["threshold"] is not None


def test_calibrated_routing_lets_fewer_errors_through_than_one_global_threshold():
    g = single_global_threshold(VAL)

    def leaked(decide):
        return sum(1 for d in PROD for f, v in d["fields"].items()
                   if decide(d)["decision"] == "auto" and v["value"] != d["truth"].get(f))
    assert leaked(lambda d: route(d, TH)) < 0.5 * leaked(lambda d: route_naive(d, g))


def test_unvalidated_type_and_contradiction_go_to_a_human():
    pro = next(d for d in PROD if d["doc_type"] == "pro_forma")
    assert any("unvalidated" in r for r in route(pro, TH)["reasons"])
    doc = next(d for d in VAL if d["doc_type"] == "invoice_typed")
    bad = {**doc, "fields": {**doc["fields"], "total": {"value": doc["fields"]["total"]["value"] + 50,
                                                       "confidence": 0.999}}}
    assert "subtotal + vat_amount != total" in route(bad, TH)["reasons"]


def test_stratified_sample_reaches_rare_types_simple_sample_misses():
    srs = simple_random_sample(PROD)
    strat, _ = stratified_sample(PROD)
    count = lambda s, t: sum(d["doc_type"] == t for d in s)          # noqa: E731
    assert count(strat, "credit_note") >= 20 and count(strat, "pro_forma") >= 20
    assert count(srs, "pro_forma") < 20


def test_new_supplier_template_is_detected_as_novel():
    seen = {d["supplier"] for d in VAL}
    auto = [d for d in PROD if route(d, TH)["decision"] == "auto"]
    strat, _ = stratified_sample(auto, key=lambda d: d["doc_type"] + ("" if d["supplier"] in seen else "*"))
    hits = novel_error_patterns(strat, baseline_error_rates(VAL))
    assert any(h["group"] == "Qamar Imports Est." and h["field"] == "document_date" for h in hits)


def test_module6_contract_adds_required_confidence_and_maps_fields():
    schema_mod = pytest.importorskip("extraction.schema")
    tool = with_field_confidence(schema_mod.EXTRACT_INVOICE)
    fc = tool["input_schema"]["properties"]["field_confidence"]
    assert "field_confidence" in tool["input_schema"]["required"]
    assert set(fc["required"]) == set(fc["properties"]) and fc["additionalProperties"] is False
    assert "field_confidence" not in schema_mod.EXTRACT_INVOICE["input_schema"]["properties"]  # copy
    rec = from_module6("X1", "credit_note", {"supplier_name": "Gulf Lighting Trading LLC",
                                             "credit_note_number": "CN-GLT-0912", "credit_total": 504.0,
                                             "field_confidence": {"credit_total": 1.7}})
    assert rec["fields"]["total"] == {"value": 504.0, "confidence": 1.0}
    assert rec["fields"]["document_number"]["confidence"] == 0.0


def test_field_confidence_keeps_both_tools_inside_the_strict_budget():
    """Assembly check (2026-10-12): the added field_confidence object must pass Module 6's strict-limit check.

    Both tools travel in one request in lesson 6.7, so they share one budget of 24 optional and 16
    union-typed parameters. field_confidence adds only required, non-nullable numbers.
    """
    from extraction.schema import EXTRACT_CREDIT_NOTE, EXTRACT_INVOICE, schema_budget
    from extraction.calibration.contract import with_field_confidence
    both = [with_field_confidence(t)["input_schema"] for t in (EXTRACT_INVOICE, EXTRACT_CREDIT_NOTE)]
    b = schema_budget(both)
    assert b["ok"], b
    base = schema_budget([EXTRACT_INVOICE["input_schema"], EXTRACT_CREDIT_NOTE["input_schema"]])
    assert (b["optional"], b["union"]) == (base["optional"], base["union"])   # confidence costs nothing
