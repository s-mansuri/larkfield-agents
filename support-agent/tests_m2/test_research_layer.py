# Lessons 4.7-4.8: the deterministic worker and coordinator recovery (the lesson's isolation checks).
from mock_research import research_source
from research_layer import gather_research

ALL = ["src_meridian", "src_aperture", "src_northwind", "src_paywall"]


def test_worker_contracts():
    m = research_source("src_meridian", "market size")
    assert m["status"] == "ok" and "4.2B" in m["findings"][0]["claim"] and m["findings"][0]["publication_date"] == "2024-03-15"
    v = research_source("src_paywall", "market size")
    assert v["status"] == "error" and v["attempted_query"] == "market size"
    n = research_source("src_northwind", "market size")
    assert n["status"] == "ok" and n["findings"] == []           # valid empty is a success


def test_gather_recovers_locally_and_keeps_gaps_apart_from_empties():
    g = gather_research("market size and growth", ALL)
    assert len(g["findings"]) == 2
    assert [c["source"] for c in g["coverage_gaps"]] == ["src_paywall"]
    assert g["empty_sources"] == ["src_northwind"]
