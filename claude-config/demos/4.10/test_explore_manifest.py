# Offline tests for lesson 4.10's coordinator. Needs git on PATH; no model calls.
import os
import subprocess
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import explore_manifest as em  # noqa: E402

TOTAL_QUESTIONS = sum(len(p["questions"]) for p in em.PHASES)
MAP_QUESTIONS = tuple(q["q"][:30] for q in em.PHASES[0]["questions"])   # these cite orders.py


def _git(repo, *args):
    subprocess.run(["git", "-C", repo, *args], check=True, capture_output=True)


@pytest.fixture
def repo(tmp_path):
    r = str(tmp_path)
    _git(r, "init", "-q")
    _git(r, "config", "user.email", "t@example.test")
    _git(r, "config", "user.name", "t")
    for name in ("refunds.py", "orders.py"):
        (tmp_path / name).write_text("x = 1\n")
    _git(r, "add", ".")
    _git(r, "commit", "-qm", "init")
    return r


def recording_worker(prompts, crash_on=None):
    def worker(prompt, repo):
        q = prompt.split("Question: ", 1)[1].split("\n", 1)[0]
        prompts.append(prompt)
        if crash_on and crash_on in q:
            raise RuntimeError("simulated crash (laptop slept)")
        return {"answer": f"answer to {q[:30]}", "open_questions": [],
                "key_files": [{"path": "orders.py" if q.startswith(MAP_QUESTIONS) else "refunds.py",
                               "symbol": "Refund.create", "role": "entry"}]}
    return worker


def test_crash_then_resume_skips_finished_work(repo):
    prompts = []
    with pytest.raises(RuntimeError):
        em.run(repo, recording_worker(prompts, crash_on="Trace the refund flow"), log=lambda m: None)
    finished_before_crash = len(prompts) - 1
    assert em.load_finding(repo, "trace-refund")["status"] == "running"     # the crash is visible
    calls = em.run(repo, recording_worker([]), log=lambda m: None)
    assert calls == TOTAL_QUESTIONS - finished_before_crash                # only the remainder


def test_without_a_manifest_everything_is_redone(repo, tmp_path):
    em.run(repo, recording_worker([]), log=lambda m: None)
    os.remove(os.path.join(repo, em.STATE_DIR, "manifest.json"))
    for f in os.listdir(os.path.join(repo, em.STATE_DIR, "agents")):
        os.remove(os.path.join(repo, em.STATE_DIR, "agents", f))
    assert em.run(repo, recording_worker([]), log=lambda m: None) == TOTAL_QUESTIONS


def test_next_phase_prompts_carry_the_previous_phase_summary(repo):
    prompts = []
    em.run(repo, recording_worker(prompts), log=lambda m: None)
    map_prompts = [p for p in prompts if p.split("Question: ", 1)[1].startswith(MAP_QUESTIONS)]
    trace_prompt = next(p for p in prompts if "Question: Trace the refund flow" in p)
    assert all("Earlier phases" not in p for p in map_prompts)
    assert "Phase 'map' findings" in trace_prompt and "orders.py::Refund.create" in trace_prompt


def test_changed_file_reasks_only_findings_that_cite_it(repo):
    em.run(repo, recording_worker([]), log=lambda m: None)
    with open(os.path.join(repo, "refunds.py"), "a") as f:
        f.write("y = 2\n")
    _git(repo, "commit", "-qam", "change refunds")
    prompts = []
    calls = em.run(repo, recording_worker(prompts), log=lambda m: None)
    cites_refunds = TOTAL_QUESTIONS - len(MAP_QUESTIONS)
    assert calls == cites_refunds < TOTAL_QUESTIONS
    assert all("refunds.py" in p for p in prompts)                         # told what changed


def test_scratchpad_lists_every_question(repo):
    em.run(repo, recording_worker([]), log=lambda m: None)
    pad = open(os.path.join(repo, em.STATE_DIR, "SCRATCHPAD.md")).read()
    for p in em.PHASES:
        for q in p["questions"]:
            assert q["id"] in pad


def test_parse_finding_keeps_non_json_as_an_open_question():
    assert em.parse_finding('Done.\n{"answer": "A", "key_files": []}')["answer"] == "A"
    assert em.parse_finding("typically a RefundService")["open_questions"] == ["worker did not return JSON"]
