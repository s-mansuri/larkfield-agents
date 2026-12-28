# Offline tests for lessons 4.3 (shaping.py) and 4.9 (report.py). No network, no key.
import json
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fake_messages import FakeClient                                     # noqa: E402
from report import (checked_prose, reconcile, render_report, unsupported_figures,  # noqa: E402
                    write_prose)
from report_corpus import COVERAGE_GAPS, FINDINGS, QUESTION, verbose_upstream_outputs  # noqa: E402
from shaping import (apply_budget, build_synthesis_input, naive_aggregate,  # noqa: E402
                     relative_position, to_structured)


# ---------------- 4.3 ----------------
def test_before_buries_the_second_market_size_and_drops_dates():
    before = naive_aggregate(QUESTION, verbose_upstream_outputs())
    assert 0.3 < relative_position(before, "3.4") < 0.7          # in the middle
    assert "2026-04-02" not in before                              # metadata lost upstream


def test_after_puts_key_findings_first_and_question_last():
    kept, dropped = apply_budget(FINDINGS, 900)
    after = build_synthesis_input(QUESTION, kept, dropped, COVERAGE_GAPS)
    assert after.startswith("<key_findings>")
    assert relative_position(after, "3.4") < 0.1
    assert after.rstrip().endswith(f"<question>{QUESTION}</question>")
    assert '<section title="Market size">' in after
    assert "2026-04-02" in after


def test_budget_drops_lowest_relevance_and_names_what_it_dropped():
    kept, dropped = apply_budget(FINDINGS, 600)
    kept_rel = min(f["relevance"] for f in kept)
    assert all(d["relevance"] <= kept_rel for d in dropped)
    after = build_synthesis_input(QUESTION, kept, dropped)
    for d in dropped:
        assert d["id"] in after                                    # dropped, but not silently


def test_upstream_contract_rejects_a_finding_without_a_date():
    bad = dict(FINDINGS[0], source=dict(FINDINGS[0]["source"], published=None))
    with pytest.raises(ValueError, match="source.published"):
        to_structured(bad)


def test_one_finding_format_across_module_2_and_module_4():
    # Every Module 4 finding passes the research desk's own provenance rule and carries no field
    # outside Module 2's FINDING contract other than the numeric extras and the relevance score.
    from findings import FINDING, SOURCE, provenance_gaps
    extras = {"id", "agent", "content_type", "metric", "value", "unit", "period", "methodology", "relevance"}
    for f in FINDINGS:
        assert provenance_gaps(f) == []
        assert set(f) - set(FINDING["properties"]) <= extras
        assert set(f["source"]) == set(SOURCE["properties"])



def test_long_corpus_is_past_20k_tokens_with_the_second_market_size_in_the_middle():
    from long_corpus import long_findings
    findings = long_findings()
    before = naive_aggregate(QUESTION, verbose_upstream_outputs(findings))
    assert len(before) // 4 > 20000                                # the size the guidance addresses
    assert 0.4 < relative_position(before, "AED 3.4 billion") < 0.6  # F2's evidence, mid-input
    extras = [f for f in findings if f["id"].startswith("X")]
    assert len(extras) == 180
    for f in extras:                                               # no decoy for the live check
        text = " ".join(str(f.get(k, "")) for k in ("claim", "evidence", "value"))
        assert "2.9" not in text and "3.4" not in text
        assert f["relevance"] < min(g["relevance"] for g in FINDINGS)
    kept, dropped = apply_budget(findings, 1000)
    assert [f["id"] for f in kept] == [f["id"] for f in apply_budget(FINDINGS, 1000)[0]]
    after = build_synthesis_input(QUESTION, kept, dropped, COVERAGE_GAPS)
    assert relative_position(after, "3.4") < 0.05 and len(dropped) == 183

# ---------------- 4.9 ----------------
def _group(rec, period, metric_start):
    return next(g for g in rec["groups"] if g["period"] == period and g["metric"].startswith(metric_start))


def test_reconcile_labels_contested_established_single_and_series():
    rec = reconcile(FINDINGS)
    assert _group(rec, "2025", "UAE smart-home")["status"] == "contested"
    assert _group(rec, "2025-2030", "Forecast CAGR")["status"] == "well_established"
    assert _group(rec, "2024", "UAE smart-home")["status"] == "single_source"
    assert rec["time_series"]["UAE smart-home device retail revenue"] == ["2024", "2025"]


def test_contested_group_keeps_every_value_with_its_source():
    g = _group(reconcile(FINDINGS), "2025", "UAE smart-home")
    assert sorted(v["value"] for v in g["values"]) == [2.9, 3.4]
    assert {v["source"]["publisher"] for v in g["values"]} == {"Gulf Retail Insights", "Meridian Consumer Tech"}


def test_figure_check_catches_an_average_but_not_sourced_figures():
    assert unsupported_figures("About AED 3.15bn in 2025.", FINDINGS) == [3.15]
    assert unsupported_figures("AED 2.9bn (2026-02-10) and AED 3.4bn; 18.4% to 2030.", FINDINGS) == []


def _draft(summary):
    return json.dumps({"summary": summary, "drivers": "Developers bundle hubs."})


def test_checked_prose_retries_once_then_accepts():
    client = FakeClient([_draft("About AED 3.15bn."), _draft("AED 2.9bn or AED 3.4bn.")])
    prose = checked_prose(client, reconcile(FINDINGS), FINDINGS, COVERAGE_GAPS, on_reject=lambda m: None)
    assert "3.15" not in prose["summary"] and len(client.calls) == 2
    assert "previous_error" in json.loads(client.calls[1]["messages"][0]["content"])["brief"]


def test_checked_prose_refuses_after_second_bad_draft():
    client = FakeClient([_draft("About AED 3.15bn."), _draft("Roughly AED 3.2bn.")])
    with pytest.raises(ValueError):
        checked_prose(client, reconcile(FINDINGS), FINDINGS, COVERAGE_GAPS, on_reject=lambda m: None)


def test_write_prose_request_follows_current_api_rules():
    client = FakeClient([_draft("x")])
    write_prose(client, {}, [])
    call = client.calls[0]
    assert call["model"] == "claude-opus-5-5"
    assert "temperature" not in call and call["messages"][-1]["role"] == "user"   # no prefill
    assert call["output_config"]["format"]["type"] == "json_schema"


def test_render_uses_tables_prose_and_lists_by_content_type():
    rec = reconcile(FINDINGS)
    md = render_report(QUESTION, rec, {"summary": "S.", "drivers": "D."}, COVERAGE_GAPS)
    contested = md.split("## Contested findings")[1].split("## Single-source")[0]
    assert "AED 2.9bn" in contested
    assert "AED 3.4bn" in contested and "|---|" in contested            # financial -> table
    technical = md.split("## Technical findings")[1].split("## Coverage gaps")[0]
    assert technical.strip().startswith("- **")                          # technical -> list
    assert "Arabian Smart Living Quarterly" in md.split("## Coverage gaps")[1]
    assert "## Well-established findings" in md
