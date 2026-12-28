"""Offline tests for Module 3's research-system tool-design builds (3.2, 3.8). No network: a scripted client stands in for the API."""
import json
import re
import sys
from pathlib import Path

import pytest
from anthropic.types import Message, TextBlock, ToolUseBlock, Usage

RESEARCH_SYSTEM = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RESEARCH_SYSTEM))

from tool_design import harness, research_tools, role_tools  # noqa: E402


def msg(blocks, stop):
    return Message(id="m", type="message", role="assistant", model="claude-haiku-5-5", content=blocks,
                   stop_reason=stop, stop_sequence=None, usage=Usage(input_tokens=1, output_tokens=1))


def use(name, inp=None, i=0):
    return ToolUseBlock(type="tool_use", id=f"tu_{name}_{i}", name=name, input=inp or {})


class Scripted:
    def __init__(self, script):
        self.script, self.calls = list(script), []

    @property
    def messages(self):
        return self

    def create(self, **kw):
        self.calls.append(kw)
        item = self.script.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    def parse(self, **kw):
        self.calls.append(kw)
        m = self.script.pop(0)
        m.parsed_output = kw["output_format"].model_validate_json(m.content[0].text)
        return m


# ---- 3.2 rename and split ----
def test_v1_descriptions_overlap_and_v2_do_not():
    a, b = (t["description"] for t in research_tools.V1_TOOLS)
    assert a.replace("content", "X").replace("a document", "X") == b.replace("a document", "X").replace("content", "X")
    names = [t["name"] for t in research_tools.V2_TOOLS]
    assert names == ["extract_web_results", "extract_data_points", "summarize_content", "verify_claim_against_source"]
    for t in research_tools.V2_TOOLS:
        assert re.search(r"\b(Do not|Not for|Does not)\b", t["description"]), t["name"]   # stated boundary
        assert "Returns" in t["description"]                                              # stated output contract
    assert {c["expect_v2"] for c in research_tools.CASES} == set(names)


def test_route_eval_counts_misroutes():
    tools = research_tools.V2_TOOLS
    cases = [{"id": "a", "query": "q", "expect": "summarize_content"}]
    client = Scripted([msg([use("summarize_content")], "tool_use"), msg([use("extract_data_points")], "tool_use")])
    assert harness.route_eval(client, label="t", model="m", tools=tools, cases=cases, repeats=2) == 0.5


# ---- 3.8 distribution ----
def test_before_set_is_18_and_roles_are_scoped():
    assert len(role_tools.BEFORE_SET) == 18
    for role, names in role_tools.ROLE_TOOLSETS.items():
        assert 3 <= len(names) <= 5, role
    synth = set(role_tools.ROLE_TOOLSETS["synthesis_agent"])
    assert "verify_fact" in synth and not synth & role_tools.OUT_OF_ROLE["synthesis_agent"]
    assert "fetch_url" not in {n for names in role_tools.ROLE_TOOLSETS.values() for n in names}


@pytest.mark.parametrize("claim,verdict", [
    ("smart kettles grew 41% year on year", "supported"),
    ("smart kettles grew 38%", "contradicted"),
    ("the GCC small-appliance market was USD 3.2bn in 2025", "supported"),
    ("Larkfield's market share in the UAE is 7%", "needs_research"),
])
def test_verify_fact_is_scoped(claim, verdict):
    assert role_tools.verify_fact(claim)["verdict"] == verdict


@pytest.mark.parametrize("url,ok", [
    ("https://reports.gulfresearch.example/2026/gcc-appliances.pdf", True),
    ("http://reports.gulfresearch.example/2026/gcc-appliances.pdf", False),
    ("https://blog.example/kettles.html", False),
    ("https://reports.gulfresearch.example/search?q=kettles", False),
    ("https://reports.gulfresearch.example/2026/", False),
])
def test_load_document_validates(url, ok):
    r = role_tools.load_document(url)
    assert (r["isError"] is False) == ok
    if not ok:
        assert r["errorCategory"] == "validation" and r["isRetryable"] is False


# ---- harness record / replay ----
def test_replay_round_trip(tmp_path, monkeypatch):
    monkeypatch.setattr(harness, "RECORDINGS", tmp_path)
    m = msg([use("extract_metadata", {"title": "t"})], "tool_use")
    (tmp_path / "x.jsonl").write_text(m.model_dump_json() + "\n" + json.dumps({"_error": {"status": 400, "message": "no"}}) + "\n")
    monkeypatch.setenv("MOCK", "1")
    client = harness.get_client("x")
    assert harness.tool_calls(client.messages.create()) == ["extract_metadata"]
    with pytest.raises(harness.ReplayedAPIError):
        client.messages.create()


def test_mock_without_recording_refuses(tmp_path, monkeypatch):
    monkeypatch.setattr(harness, "RECORDINGS", tmp_path)
    monkeypatch.setenv("MOCK", "1")
    with pytest.raises(SystemExit, match="record a live run first"):
        harness.get_client("missing")
