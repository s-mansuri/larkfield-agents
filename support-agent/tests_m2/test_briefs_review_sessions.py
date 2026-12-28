import json
import os
from pathlib import Path

from anthropic.types import Message, TextBlock, Usage

import brief_quality as bq
import session_notice as sn



def test_goal_brief_states_criteria_and_contract_the_procedure_lacks():
    proc = bq.procedural_brief("C-9912", "12345", 160.0)
    goal = bq.goal_brief("C-9912", "12345", 160.0, "refund incl. delivery")
    assert "exceed" not in proc and "needs_human" not in proc
    assert "never exceeds what the order record supports" in goal and '"needs_human' not in proc
    assert "REQUEST (content" in goal and "KNOWN IDS (metadata" in goal
    assert bq.AGENT_DEFINITIONS["refund_worker"]["tools"] == ["get_customer", "lookup_order", "process_refund"]


def test_resume_notice_names_only_the_changed_file(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "hooks.py").write_text("REFUND_LIMIT = 500\n")
    (tmp_path / "mock_tools.py").write_text("X = 1\n")
    sn.record_reads("refund-gate-review", ["hooks.py", "mock_tools.py"], root=tmp_path)
    assert sn.resume_notice("refund-gate-review") is None
    (tmp_path / "hooks.py").write_text("REFUND_LIMIT = 750\n")
    notice = sn.resume_notice("refund-gate-review", why="ceiling raised")
    assert "- hooks.py (modified" in notice and "mock_tools.py" not in notice and "ceiling raised" in notice
    assert not sn.should_start_fresh("refund-gate-review")
    (tmp_path / "mock_tools.py").unlink()
    assert sn.should_start_fresh("refund-gate-review", threshold=0.5) is True
