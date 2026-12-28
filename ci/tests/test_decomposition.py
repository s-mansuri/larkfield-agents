"""Offline tests for lesson 2.17's review chain and legacy test plan (moved from support-agent/).

Lesson 6.13 reuses the same 14-file fixture. No network: a fake client stands in for the API.
"""
import json
import sys
from pathlib import Path

from anthropic.types import Message, TextBlock, Usage

DECOMP = Path(__file__).resolve().parent.parent / "decomposition"
sys.path.insert(0, str(DECOMP))

import legacy_test_plan as ltp  # noqa: E402
import review_chain as rc  # noqa: E402

FIXTURE = DECOMP / "fixtures"


class ReviewFake:
    """Answers per-file passes with one finding on line 1, and the integration pass with X2."""
    def __init__(self):
        self.calls = []

    @property
    def messages(self):
        return self

    def create(self, **kw):
        self.calls.append(kw)
        user = kw["messages"][0]["content"]
        if user.startswith("File: "):
            path = user.split("\n", 1)[0].removeprefix("File: ")
            body = {"findings": [{"file": "IGNORED", "line": 22 if path == "warranty/store.py" else 1,
                                  "rule": "r", "severity": "low", "message": "m"}],
                    "interface": {"provides": [path], "assumes": []}}
        else:
            body = {"findings": [{"file": "warranty/api.py", "line": 27, "rule": "arg-order", "severity": "high",
                                  "message": "get_claim args swapped"}]}
        return Message(id="m", type="message", role="assistant", model=kw["model"], stop_reason="end_turn",
                       stop_sequence=None, content=[TextBlock(type="text", text=json.dumps(body))],
                       usage=Usage(input_tokens=1, output_tokens=1))


def test_chain_sends_one_file_per_pass_then_one_integration_pass():
    files = rc.load_pr(FIXTURE / "pr-214")
    assert len(files) == 14
    fake = ReviewFake()
    local, cross = rc.chained_review(fake, files)
    per_file = [c for c in fake.calls if c["messages"][0]["content"].startswith("File: ")]
    integ = [c for c in fake.calls if not c["messages"][0]["content"].startswith("File: ")]
    assert len(per_file) == 14 and len(integ) == 1
    assert all(c["model"] == "claude-sonnet-5-5" for c in per_file) and integ[0]["model"] == "claude-opus-5-5"
    assert all(c["messages"][0]["content"].count("\n  1| ") == 1 for c in per_file)   # exactly one file each
    assert '"callee": "get_claim"' in integ[0]["messages"][0]["content"]
    assert all(f["file"] != "IGNORED" for f in local)              # the file is pinned by code
    assert all("output_config" in c and "temperature" not in c for c in fake.calls)


def test_score_counts_cross_file_hits_and_one_sided_consistency():
    planted = json.loads((FIXTURE / "PLANTED-pr-214.json").read_text())
    findings = [{"file": "warranty/api.py", "line": 27}, {"file": "warranty/store.py", "line": 22}]
    s = rc.score(findings, planted)
    assert s["caught"] == ["X2"] and s["consistency"]["P1"] == "one"
    s2 = rc.score(findings + [{"file": "warranty/notify.py", "line": 10}], planted)
    assert "P1" in s2["caught"]


def test_interface_map_exposes_the_swapped_arguments():
    calls = rc.interface_map(rc.load_pr(FIXTURE / "pr-214"))["cross_file_calls"]
    gc = next(c for c in calls if c["callee"] == "get_claim")
    assert gc["params"] == ["customer_id", "claim_id"] and gc["args"] == ["claim_id", "customer_id"]


def test_legacy_plan_ranks_shared_untested_modules_first_and_replans():
    plan = ltp.rank(ltp.map_structure(FIXTURE / "pr-214"))
    order = [p["module"] for p in plan]
    assert order.index("money") < order.index("report")           # 2 dependants beat 0
    moved = [p["module"] for p in ltp.replan(plan, {"api": ["money"]})]
    assert moved.index("money") < moved.index("api")
    assert "Before writing tests for a module" in ltp.claude_code_prompt(plan)


