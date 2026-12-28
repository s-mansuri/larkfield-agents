"""Offline tests for Module 3's tool-design builds. No network: a scripted client stands in for the API."""
import json
import re
import sys
from pathlib import Path

import pytest
from anthropic.types import Message, TextBlock, ToolUseBlock, Usage

SUPPORT_AGENT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(SUPPORT_AGENT))

from tool_design import harness, prompt_lint, support_tools, tool_choice_demo  # noqa: E402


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


# ---- 3.3 keyword trap ----
def test_prompt_lint_flags_keyword_rules():
    flagged = prompt_lint.lint(support_tools.SYSTEM_BEFORE, support_tools.TOOLS)
    assert flagged and "order" in flagged[0][1]
    assert prompt_lint.lint(support_tools.SYSTEM_AFTER, support_tools.TOOLS) == []


def test_prompt_lint_flags_the_module_2_agent_prompt():
    """The legacy agent.py prompt ('Always look up the order or customer...') is the same trap in miniature."""
    src = (SUPPORT_AGENT / "agent.py").read_text()
    prompt = "".join(re.findall(r'"([^"]*)"', src.split("SYSTEM_PROMPT = (")[1].split(")")[0]))
    hits = prompt_lint.lint(prompt, support_tools.TOOLS)
    assert hits and {"look up", "order"} <= set(hits[0][1])


def test_keyword_cases_include_controls():
    expects = [c["expect"] for c in support_tools.CASES]
    assert "lookup_order" in expects and expects.count("get_customer") >= 3
    assert all("order" in c["query"].lower() for c in support_tools.CASES if c["id"] != "control-account")


# ---- 3.9 tool_choice ----
def test_forced_first_turn_then_auto_follow_up():
    client = Scripted([
        msg([use("extract_metadata", {"title": "t", "publisher": "p", "author": "a", "published_date": "2026-07-15"})], "tool_use"),
        msg([use("lookup_publisher", {"publisher": "p"}, 1), use("find_related_coverage", {"title": "t"}, 2)], "tool_use"),
        msg([TextBlock(type="text", text="done")], "end_turn"),
    ])
    seq = tool_choice_demo.run_pipeline(client, model="claude-haiku-5-5",
                                        first_choice={"type": "tool", "name": "extract_metadata"},
                                        later_choice={"type": "auto"}, label="fix")
    assert seq == [["extract_metadata"], ["lookup_publisher", "find_related_coverage"], ["(text)"]]
    assert client.calls[0]["tool_choice"] == {"type": "tool", "name": "extract_metadata"}
    assert all(c["tool_choice"] == {"type": "auto"} for c in client.calls[1:])
    history = client.calls[-1]["messages"]      # one shared list: user, assistant, user, assistant, user, ...
    assert history[4]["role"] == "user" and len(history[4]["content"]) == 2   # both results, one message


def test_forced_every_turn_never_finishes():
    meta = {"title": "t", "publisher": "p", "author": "a", "published_date": "2026-07-15"}
    client = Scripted([msg([use("extract_metadata", meta, i)], "tool_use") for i in range(tool_choice_demo.MAX_ITERATIONS)])
    forced = {"type": "tool", "name": "extract_metadata"}
    seq = tool_choice_demo.run_pipeline(client, model="claude-haiku-5-5", first_choice=forced,
                                        later_choice=forced, label="bug")
    assert seq[-1][0].startswith("(hit MAX_ITERATIONS")


def test_forced_on_sonnet_reports_400(capsys):
    client = Scripted([harness.ReplayedAPIError(400, "tool_choice type 'tool' is not supported for this model")])
    tool_choice_demo.forced_on_larger_model(client)
    assert "400" in capsys.readouterr().out


def test_structured_output_pattern():
    body = json.dumps({"title": "UAE Retail Pulse, Q2 2026", "publisher": "Gulf Research Partners",
                       "author": "Hana Idris", "published_date": "2026-07-15"})
    client = Scripted([msg([TextBlock(type="text", text=body)], "end_turn")])
    meta = tool_choice_demo.current_pattern(client)
    assert meta.publisher == "Gulf Research Partners"
    assert client.calls[0]["model"] == "claude-sonnet-5-5" and "tool_choice" not in client.calls[0]


def test_strict_tools_meet_schema_rules():
    for t in tool_choice_demo.TOOLS:
        s = t["input_schema"]
        assert t["strict"] is True and s["additionalProperties"] is False
        assert set(s["required"]) == set(s["properties"])


def forced_calls(src):
    """(function, model expression) for every call passing a literal tool_choice of type any/tool."""
    import ast
    tree, found = ast.parse(src), []
    for fn in (n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)):
        for call in (n for n in ast.walk(fn) if isinstance(n, ast.Call)):
            kw = {k.arg: k.value for k in call.keywords}
            tc = kw.get("tool_choice")
            if isinstance(tc, ast.Dict) and any(isinstance(v, ast.Constant) and v.value in ("any", "tool")
                                                for v in tc.values):
                found.append((fn.name, ast.unparse(kw.get("model")) if "model" in kw else None))
    return found


def test_no_forced_choice_on_larger_models_anywhere():
    """Course rule: forced / any tool_choice only on claude-haiku-5-5, except the deliberate 400 demo."""
    found = forced_calls((SUPPORT_AGENT / "tool_design" / "tool_choice_demo.py").read_text())
    assert ("main", "HAIKU") in found                                    # the guard actually sees calls
    for fn, model in found:
        assert model == "HAIKU" or fn == "forced_on_larger_model", (fn, model)
    assert forced_calls("def f(c):\n    c.create(model=SONNET, tool_choice={'type': 'any'})") == [("f", "SONNET")]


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
