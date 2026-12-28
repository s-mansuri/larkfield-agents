import asyncio
import json

import pytest

import simulate
from backend import MockBackend
from coordinator import GOALS, NARROW, make_hooks, new_trace, options, same_turn_batches, timing
from findings import flatten, thin_or_missing, unattributed_claims, validate_submission
from tools import ALL_TOOLS, DOC_TOOLS, WEB_TOOLS, build_tools


def run(coro):
    return asyncio.run(coro)


# ---- backend and tools ------------------------------------------------------------------------
def test_regulation_lives_only_in_documents():
    b = MockBackend(fail="")
    q = simulate.QUERY_FOR["regulation"]
    assert not any("regulation" in b.facets_of({"url": h["url"]}) for h in b.search_web(q))
    assert any("regulation" in b.facets_of({"document": h["document"]}) for h in b.search_documents(q))


def test_timeout_is_an_error_not_an_empty_result():
    tools, _ = build_tools(MockBackend(fail="search_web"))
    out = run(tools[0].handler({"query": "dynamic pricing"}))
    assert out.get("is_error") is True
    body = json.loads(out["content"][0]["text"])
    assert body["error_type"] == "timeout" and body["attempted_query"] == "dynamic pricing"


def test_search_tools_are_marked_read_only_so_they_can_run_in_parallel():
    tools, _ = build_tools(MockBackend(fail=""))
    by_name = {t.name: t for t in tools}
    assert all(by_name[n].annotations.read_only_hint for n in ("search_web", "fetch_page", "search_documents", "read_document_page"))
    assert by_name["submit_findings"].annotations is None


def _finding(url=None, document=None, page=None):
    return {"claim": "x", "evidence": "y", "subtopic": "z",
            "source": {"url": url, "document": document, "page": page, "title": None,
                       "publisher": "p", "published": "2026-01-01"}}


def test_submit_findings_rejects_an_invented_source_and_keeps_a_real_one():
    ledger = []
    tools, ledger = build_tools(MockBackend(fail=""), ledger)
    submit = {t.name: t for t in tools}["submit_findings"]
    bad = run(submit.handler({"assignment_id": "a1", "unanswered": [],
                              "findings": [_finding(url="https://made-up.example/x")]}))
    assert bad.get("is_error") and ledger == []
    good = run(submit.handler({"assignment_id": "a1", "unanswered": [],
                               "findings": [_finding(url="https://gulfretailpulse.example/2026/ai-pricing-survey")]}))
    assert not good.get("is_error") and len(ledger) == 1


def test_document_citation_needs_a_page():
    b = MockBackend(fail="")
    name = "Halden Advisory - GCC Electronics Retail AI Adoption 2026.pdf"
    assert validate_submission({"findings": [_finding(document=name, page=None)]}, b)
    assert not validate_submission({"findings": [_finding(document=name, page=7)]}, b)


def test_flattening_loses_which_source_said_which_number():
    b = MockBackend(fail="")
    f1 = _finding(url="https://gulfretailpulse.example/2026/ai-pricing-survey"); f1["claim"] = "41% use AI pricing."
    f1["source"]["publisher"] = "Gulf Retail Pulse"
    f2 = _finding(document="Halden Advisory - GCC Electronics Retail AI Adoption 2026.pdf", page=7)
    f2["claim"] = "27% use AI pricing."; f2["source"]["publisher"] = "Halden Advisory"
    prose = flatten([f1, f2])
    assert "41%" in prose and "27%" in prose
    assert "Gulf Retail Pulse" in prose and prose.index("Sources:") > prose.index("27%")  # mapping gone


# ---- the simulation: the lesson's before and after ------------------------------------------------
def test_narrow_decomposition_ships_gaps():
    rep = run(simulate.desk("narrow", log=lambda *_: None))
    assert {"customer_service", "supply_chain", "regulation"} <= set(rep["coverage_gaps"])


def test_goal_based_coordinator_refines_until_covered_and_keeps_both_figures():
    rep = run(simulate.desk("goals", log=lambda *_: None))
    assert rep["coverage_gaps"] == [] and rep["refinement_rounds"] == 1
    pricing = next(s for s in rep["sections"] if s["facet"] == "pricing")
    assert [p["value"] for p in pricing["contested"][0]["positions"]] == ["41%", "27%"]
    assert not unattributed_claims(rep)


def test_parallel_round_is_faster_than_sequential():
    b = MockBackend(fail="")
    plan = simulate.goals_plan(simulate.FULL_SCOPE)
    _, par = run(simulate.run_round(b, plan, True, latency=0.05))
    _, seq = run(simulate.run_round(b, plan, False, latency=0.05))
    assert seq > 3 * par


# ---- the SDK wiring ---------------------------------------------------------------------------
def test_coordinator_options():
    opts, _ = options("goals")
    assert opts.tools == ["Agent"] and "Agent" in opts.allowed_tools
    assert set(opts.agents) == {"web_search", "document_analysis", "synthesis"}
    assert opts.agents["synthesis"].tools == [] and opts.agents["synthesis"].model == "opus"
    assert opts.agents["web_search"].tools == WEB_TOOLS and opts.agents["document_analysis"].tools == DOC_TOOLS
    assert opts.model == "claude-opus-5-5" and opts.output_format["type"] == "json_schema"
    assert opts.env["CLAUDE_CODE_MAX_SUBAGENT_SPAWN_DEPTH"] == "1"
    assert set(ALL_TOOLS) <= set(opts.allowed_tools)
    assert options("narrow")[0].system_prompt == NARROW and opts.system_prompt == GOALS


def test_hooks_keep_the_coordinator_and_synthesis_away_from_search():
    hooks = make_hooks(new_trace())
    gate = hooks["PreToolUse"][0].hooks[0]
    deny = lambda out: out.get("hookSpecificOutput", {}).get("permissionDecision") == "deny"
    assert deny(run(gate({"tool_name": "mcp__research__search_web", "tool_input": {}}, "t", None)))
    assert deny(run(gate({"tool_name": "mcp__research__search_web", "agent_id": "s1", "agent_type": "synthesis",
                          "tool_input": {}}, "t", None)))
    assert run(gate({"tool_name": "mcp__research__search_web", "agent_id": "w1", "agent_type": "web_search",
                     "tool_input": {}}, "t", None)) == {}


def test_timing_and_batches():
    trace = new_trace()
    trace["runs"] = {"a": {"start": 0, "end": 10}, "b": {"start": 1, "end": 11}, "c": {"start": 2, "end": 12}}
    assert timing(trace)["overlap_factor"] == 2.5

    class M:
        def __init__(self, mid, names, parent=None):
            self.message_id, self.parent_tool_use_id = mid, parent
            self.content = [type("B", (), {"name": n})() for n in names]
    msgs = [M("r1", ["Agent"]), M("r1", ["Agent"]), M("r1", ["Agent"]), M("r2", ["Agent"]),
            M("x", ["Agent"], parent="tu1")]
    assert same_turn_batches(msgs) == [3, 1]


def test_thin_or_missing_includes_facets_dropped_from_sections():
    rep = {"scope_map": ["pricing", "regulation"], "sections": [{"facet": "pricing", "coverage": "covered"}]}
    assert thin_or_missing(rep) == ["regulation"]


def test_schemas_are_valid_and_the_simulated_report_matches_the_report_schema():
    jsonschema = pytest.importorskip("jsonschema")
    from findings import FINDINGS_SUBMISSION, REPORT
    for schema in (REPORT, FINDINGS_SUBMISSION):
        jsonschema.Draft7Validator.check_schema(schema)
    jsonschema.validate(run(simulate.desk("goals", log=lambda *_: None)), REPORT)
