"""Lessons 4.7-4.8 (d5 s2), Checkpoints 2 and 3: coordinator recovery, then provenance synthesis.

    python -m pytest -q tests_m2/test_research_layer.py       # offline (C1 + C2)
    python research_layer.py                                  # LIVE: run_research on the lesson's query

Assembled 2026-10-12 from the lesson listings. In the lesson these extend subagents.py; here
they sit in their own module so the Module 2 demos are unchanged. The one LLM call is
synthesise_research.
"""
import json
import sys

from mock_research import RESEARCH_SOURCES, research_source

client = None   # set in __main__ (or by a test) so importing this module needs no key



def gather_research(query, source_ids):
    """Coordinator step: dispatch each source, inspect status, recover locally, annotate."""
    findings, coverage_gaps, empty_sources = [], [], []
    for sid in source_ids:
        res = research_source(sid, query)
        if res["status"] == "error":                  # ACCESS FAILURE — record gap, keep going
            coverage_gaps.append({"source": sid,
                                  "missing": res["attempted_query"],
                                  "note": res["suggested_alternative"]})
            continue                                  # NOT return/raise -> no terminate-all
        if not res["findings"]:                       # VALID-EMPTY — covered, nothing to add
            empty_sources.append(sid)                 # no gap, no retry
            continue
        findings.extend(res["findings"])              # OK + FINDINGS — collect for synthesis
    return {"findings": findings,
            "coverage_gaps": coverage_gaps,           # synthesis must surface these (the Q8 gap note)
            "empty_sources": empty_sources}           # checked, empty — distinct from a gap



SYNTH_SYSTEM = (
    "You are a research synthesiser. You are given findings, each with a source and a "
    "publication date, plus any coverage gaps. Write one concise answer. Rules: "
    "(1) attribute every figure to its source and date. "
    "(2) If two sources give different values for the same thing, present BOTH with their "
    "attributions and dates — never pick one, never average. If their dates differ, treat the "
    "newer figure as a likely revision of the older, not a contradiction. "
    "(3) State any coverage gaps explicitly. (4) Use only the findings given; invent nothing."
)

def synthesise_research(query, gathered):
    """The ONE LLM step: provenance-preserving, conflict-aware synthesis."""
    brief = {"query": query, "findings": gathered["findings"],
             "coverage_gaps": gathered["coverage_gaps"], "empty_sources": gathered["empty_sources"]}
    resp = client.messages.create(model="claude-sonnet-5-5", max_tokens=1024,
                                  system=SYNTH_SYSTEM,
                                  messages=[{"role": "user", "content": json.dumps(brief, indent=2)}])
    if resp.stop_reason in ("max_tokens", "refusal"):   # don't pass a cut-off answer off as complete
        raise RuntimeError(f"synthesis stopped early: stop_reason={resp.stop_reason}")
    return "".join(b.text for b in resp.content if b.type == "text")   # read blocks by type

def run_research(query, source_ids=None):
    """End-to-end: deterministic gather + recover, then LLM synthesis."""
    if source_ids is None:
        source_ids = list(RESEARCH_SOURCES)            # default: every source
    gathered = gather_research(query, source_ids)       # Checkpoint 2 (deterministic)
    return synthesise_research(query, gathered)         # Checkpoint 3 (LLM)


if __name__ == "__main__":
    import anthropic
    import os
    if os.environ.get("REPLAY") != "1":       # a replay needs no key (and agent.py builds a client on import)
        from agent import _load_api_key
        _load_api_key()
    import recording_path  # noqa: F401  (puts larkfield-agents/ on sys.path)
    import recording       # RECORD=1 saves this run; MOCK=1 REPLAY=1 replays it
    client = recording.client("4.7-4.8-research-layer" + ("-custom" if sys.argv[1:] else ""), anthropic.Anthropic)
    q = " ".join(sys.argv[1:]) or "market size and growth of the AI agent platform market"
    gathered = gather_research(q, list(RESEARCH_SOURCES))
    print("GATHERED:", json.dumps({k: (len(v) if k == "findings" else v) for k, v in gathered.items()}))
    print("\nSYNTHESIS:\n" + synthesise_research(q, gathered))
