# MOCK=1: the research desk's control flow with NO model. Rule-based stand-ins play the coordinator,
# the searchers and synthesis, over the same backend, the same findings contract and the same
# coverage check the live desk uses. Every number it prints is a real run of THIS SIMULATION;
# none of it is model output, and the lesson must say so on screen.
import asyncio
import time

from backend import MockBackend
from findings import unattributed_claims, validate_submission

FULL_SCOPE = ["pricing", "marketing", "customer_service", "supply_chain", "returns_fraud", "workforce", "regulation"]
QUERY_FOR = {"pricing": "dynamic pricing retailers", "marketing": "product descriptions recommendation bundles",
             "customer_service": "chatbot customer contacts resolved", "supply_chain": "demand forecasting stockouts",
             "returns_fraud": "returns abuse flagged", "workforce": "staff contact-centre roles headcount",
             "regulation": "automated decisions consumer disclosure guidance"}

NARROW_PLAN = [  # what the NARROW prompt's example produces: three slices of one facet
    {"assignment_id": "a1", "agent": "web_search", "query": "AI price optimisation televisions"},
    {"assignment_id": "a2", "agent": "web_search", "query": "AI price optimisation smartphones"},
    {"assignment_id": "a3", "agent": "web_search", "query": "AI price optimisation laptops"},
]


def goals_plan(scope):
    """Partition: distinct facets per assignment, and a source type per assignment."""
    web = [("a1", ["pricing", "marketing"]), ("a2", ["customer_service", "workforce"]),
           ("a3", ["supply_chain", "returns_fraud", "regulation"])]
    plan = [{"assignment_id": a, "agent": "web_search", "facets": f} for a, f in web]
    plan.append({"assignment_id": "a4", "agent": "document_analysis", "facets": ["pricing", "customer_service"]})
    return plan


async def run_searcher(backend, job, latency):
    """Stand-in searcher: search, read the hits, return findings in the real contract."""
    await asyncio.sleep(latency)                                   # pretend this is model + tool time
    queries = [job["query"]] if "query" in job else [QUERY_FOR[f] for f in job["facets"]]
    findings = []
    for q in queries:
        if job["agent"] == "web_search":
            for hit in backend.search_web(q, 3):
                page = backend.fetch_page(hit["url"])
                findings.append({"claim": page["text"].split(". ")[0] + ".", "evidence": page["text"][:200],
                                 "subtopic": q, "source": {"url": page["url"], "document": None, "page": None,
                                                            "title": page["title"], "publisher": page["publisher"],
                                                            "published": page["published"]}})
        else:
            for hit in backend.search_documents(q, 3):
                pg = backend.read_document_page(hit["doc_id"], hit["page"])
                findings.append({"claim": pg["text"].split(". ")[0] + ".", "evidence": pg["text"][:200],
                                 "subtopic": q, "source": {"url": None, "document": pg["document"], "page": pg["page"],
                                                            "title": None, "publisher": pg["publisher"],
                                                            "published": pg["published"]}})
    sub = {"assignment_id": job["assignment_id"], "findings": findings, "unanswered": []}
    assert not validate_submission(sub, backend), validate_submission(sub, backend)
    return sub


async def run_round(backend, jobs, parallel=True, latency=0.3):
    t0 = time.perf_counter()
    if parallel:
        subs = await asyncio.gather(*(run_searcher(backend, j, latency) for j in jobs))
    else:
        subs = [await run_searcher(backend, j, latency) for j in jobs]
    return list(subs), time.perf_counter() - t0


def synthesise(backend, scope, findings):
    """Stand-in synthesis. Facet grouping uses the corpus answer key (a model would read the text);
    the contested/trend rules are the ones the synthesis prompt states."""
    sections = []
    for facet in scope:
        mine = [f for f in findings if facet in backend.facets_of(f["source"])]
        uniq = {f["source"].get("url") or (f["source"]["document"], f["source"]["page"]): f for f in mine}
        coverage = "missing" if not uniq else ("thin" if len(uniq) == 1 else "covered")
        sections.append({"facet": facet, "coverage": coverage, "contested": [],
                         "established": [{"claim": f["claim"], "sources": [f["source"]]} for f in uniq.values()]})
    by_url = {f["source"].get("url") or f["source"]["document"]: f for f in findings}
    w01 = by_url.get("https://gulfretailpulse.example/2026/ai-pricing-survey")
    d01 = next((f for f in findings if f["source"].get("document", "") and "Halden" in f["source"]["document"]
                and f["source"]["page"] == 7), None)
    if w01 and d01:   # two credible sources, different figures, different definitions: keep both
        pricing = next(s for s in sections if s["facet"] == "pricing")
        pricing["contested"].append({"question": "Share of GCC electronics retailers using AI dynamic pricing",
                                     "positions": [{"value": "41%", "source": w01["source"], "method_note": "counts any tool its vendor calls AI"},
                                                   {"value": "27%", "source": d01["source"], "method_note": "counts ML models in production only"}]})
    gaps = [s["facet"] for s in sections if s["coverage"] != "covered"]
    return {"topic": "How is AI changing home-and-electronics retail in the GCC?", "scope_map": scope,
            "sections": sections, "coverage_gaps": gaps, "refinement_rounds": 0}


async def desk(variant="goals", parallel=True, max_rounds=2, log=print):
    backend = MockBackend(fail="")
    if variant == "narrow":
        scope, jobs = ["pricing (televisions, smartphones, laptops)"], NARROW_PLAN
    else:
        scope, jobs = FULL_SCOPE, goals_plan(FULL_SCOPE)
    log(f"[coordinator] scope map: {scope}")
    log(f"[coordinator] round 1: {len(jobs)} assignments in one response")
    subs, secs = await run_round(backend, jobs, parallel)
    log(f"[coordinator] round 1 took {secs:.2f}s ({'parallel' if parallel else 'sequential'})")
    findings = [f for s in subs for f in s["findings"]]
    # Score every run against the FULL topic, whatever the coordinator thought the scope was.
    report = synthesise(backend, FULL_SCOPE, findings)
    rounds = 0
    while variant == "goals" and report["coverage_gaps"] and rounds < max_rounds:
        rounds += 1
        retry = [{"assignment_id": f"r{rounds}-{g}", "agent": "document_analysis", "facets": [g]}
                 for g in report["coverage_gaps"]]
        log(f"[coordinator] refinement {rounds}: thin/missing {report['coverage_gaps']} -> re-delegate to "
            f"document_analysis")
        more, _ = await run_round(backend, retry, parallel)
        findings += [f for s in more for f in s["findings"]]
        report = synthesise(backend, FULL_SCOPE, findings)
    report["refinement_rounds"] = rounds
    assert not unattributed_claims(report)
    return report


def summary(report):
    return {s["facet"]: s["coverage"] for s in report["sections"]}


if __name__ == "__main__":
    for variant in ("narrow", "goals"):
        print(f"\n===== SIMULATION, {variant.upper()} coordinator (no model calls) =====")
        rep = asyncio.run(desk(variant))
        print("coverage by facet:", summary(rep))
        print("gaps shipped:", rep["coverage_gaps"] or "none", "| refinement rounds:", rep["refinement_rounds"])
        for s in rep["sections"]:
            for q in s["contested"]:
                print("contested:", q["question"], [(p["value"], p["source"]["publisher"]) for p in q["positions"]])
    print("\n===== SIMULATION, latency: the same four assignments =====")
    b = MockBackend(fail="")
    _, par = asyncio.run(run_round(b, goals_plan(FULL_SCOPE), parallel=True))
    _, seq = asyncio.run(run_round(b, goals_plan(FULL_SCOPE), parallel=False))
    print(f"parallel {par:.2f}s vs sequential {seq:.2f}s (simulated 0.3s per subagent)")
