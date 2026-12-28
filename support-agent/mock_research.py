"""Lessons 4.7-4.8 (d5 s2), Checkpoint 1: the deterministic research worker and its corpus.

Assembled 2026-10-12 from the lesson listings. No LLM here, so the error and provenance
contracts are unit-testable.
"""
# Domain 5 Tasks 5.3 + 5.6 — research substrate.
# Deterministic gather-and-shape worker over a small mock corpus. The worker holds
# NO LLM: it matches a query to canned claims and returns a structured contract, or a
# structured error. The LLM is reserved for the coordinator's synthesis (subagents.py),
# so the error + provenance contracts stay inspectable and unit-testable.

RESEARCH_SOURCES = {
    "src_meridian": {                                         # CONFLICT PAIR A (older)
        "publisher": "Meridian Research", "url": "https://example.test/meridian-2024",
        "publication_date": "2024-03-15", "flaky": False,
        "claims": [{"topics": {"market_size", "cagr"},
                    "claim": "The AI-agent platform market was USD 4.2B in 2023, 38% CAGR.",
                    "excerpt": "...estimated at USD 4.2 billion in 2023, 38% CAGR through 2028..."}],
    },
    "src_aperture": {                                         # CONFLICT PAIR B (newer, revises A)
        "publisher": "Aperture Analytics", "url": "https://example.test/aperture-2025",
        "publication_date": "2025-06-02", "flaky": False,
        "claims": [{"topics": {"market_size", "cagr"},
                    "claim": "Revised 2023 AI-agent platform revenue was USD 5.1B, 44% CAGR.",
                    "excerpt": "...revised 2023 figure of USD 5.1 billion, 44% CAGR..."}],
    },
    "src_northwind": {                                        # GOOD, non-conflicting (broadens coverage)
        "publisher": "Northwind Advisory", "url": "https://example.test/northwind-2025",
        "publication_date": "2025-01-20", "flaky": False,
        "claims": [{"topics": {"adoption"},
                    "claim": "31% of enterprises were piloting AI agents by end-2024.",
                    "excerpt": "...31% of surveyed enterprises reported active pilots..."}],
    },
    "src_paywall": {                                          # FLAKY — the Q8 access-failure trigger
        "publisher": "Vantage Quarterly", "url": "https://example.test/vantage",
        "publication_date": None, "flaky": True, "claims": [],
    },
}


# Map free-text query -> the topic tags the corpus is keyed on (deterministic, explicit).
_TOPIC_KEYWORDS = {
    "market_size": ("market", "size", "revenue", "valuation"),
    "cagr":        ("cagr", "growth", "grow"),
    "adoption":    ("adoption", "pilot", "uptake"),
}

def _query_topics(query):
    """Derive which topic tags a free-text query is asking about."""
    q = query.lower()
    return {topic for topic, words in _TOPIC_KEYWORDS.items()
            if any(w in q for w in words)}

def research_source(source_id, query):
    """Deterministic worker: one source's findings, valid-empty, or a structured error."""
    src = RESEARCH_SOURCES[source_id]
    if src["flaky"]:                                          # ACCESS-FAILURE path (5.3)
        return {"status": "error", "source": source_id, "error_type": "access_failed",
                "attempted_query": query, "partial_findings": [],
                "suggested_alternative": "retry, or proceed on the reachable sources"}
    wanted = _query_topics(query)
    matched = [c for c in src["claims"] if c["topics"] & wanted]   # claims on-topic for this query
    findings = [{"claim": c["claim"], "source": src["publisher"], "url": src["url"],
                 "excerpt": c["excerpt"], "publication_date": src["publication_date"],
                 "topics": sorted(c["topics"])}          # S3 C3: grouping key for confidence (additive)
                for c in matched]
    covered = sorted({t for c in matched for t in c["topics"]})    # topic tags actually returned
    return {"status": "ok", "source": source_id, "findings": findings,   # VALID-EMPTY when findings == []
            "coverage": ",".join(covered) or "none"}
