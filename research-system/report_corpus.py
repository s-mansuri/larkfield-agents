# Module 4 (lessons 4.3 and 4.9): Kenji's research corpus.
#
# Kenji Mori, Larkfield Home's market-intelligence analyst, asks the research system:
#   "How big is the UAE smart-home device market, how fast is it growing, and what is driving it?"
#
# Three upstream subagents (web search, document analysis, news) have already run. This file holds
# what they found, in the STRUCTURED shape Task 5.6 asks for. It is the same finding format as
# Module 2's research desk (findings.py): content (claim, evidence, subtopic) kept apart from one
# nested `source` object (url or document + page, title, publisher, published). Numeric findings add
# metric, value, unit, period and methodology; every finding carries a relevance score.
#
# Every organisation, figure and URL below is FICTIONAL (example.test). Do not cite them as facts.
#
# The corpus is built so each lesson has something to show:
#   - market_size / 2025 : two credible sources DISAGREE (AED 2.9bn vs AED 3.4bn), different methods
#                          -> a contested finding; both values must survive, never averaged.
#   - market_size / 2024 : a different PERIOD -> not a conflict with the 2025 figures (temporal).
#   - cagr / 2025-2030   : two independent sources AGREE (18% and 18.4%) -> well established.
#   - household_adoption : one source only -> single-source, reported as such.
#   - news items         : rendered as prose.
#   - technical items    : rendered as a structured list.
#   - one source unreachable -> a coverage gap.


def _src(publisher, published, url=None, document=None, page=None, title=None):
    """The one source object every agent in the course repo uses (research-system/findings.py SOURCE)."""
    return {"url": url, "document": document, "page": page, "title": title,
            "publisher": publisher, "published": published}


FINDINGS = [
    # ---- financial: market size ------------------------------------------------------------
    {
        "id": "F1", "agent": "document_analysis", "subtopic": "market_size", "content_type": "financial",
        "metric": "UAE smart-home device retail revenue", "period": "2025",
        "value": 2.9, "unit": "AED bn",
        "claim": "UAE smart-home device retail revenue was AED 2.9bn in 2025.",
        "source": _src("Gulf Retail Insights", "2026-02-10", url="https://example.test/gri-smart-home-2026"),
        "methodology": "Survey of 140 electronics retailers; sell-out revenue, VAT excluded",
        "evidence": "Retail sell-out of connected home devices reached AED 2.9 billion in calendar 2025.",
        "relevance": 0.95,
    },
    {
        "id": "F2", "agent": "web_search", "subtopic": "market_size", "content_type": "financial",
        "metric": "UAE smart-home device retail revenue", "period": "2025",
        "value": 3.4, "unit": "AED bn",
        "claim": "The UAE smart-home device market was worth AED 3.4bn in 2025.",
        "source": _src("Meridian Consumer Tech", "2026-04-02", url="https://example.test/meridian-gcc-home-2026"),
        "methodology": "Shipment-based model; includes installer and developer channel sales",
        "evidence": "We size the 2025 UAE market at AED 3.4 billion, including B2B installer channels.",
        "relevance": 0.93,
    },
    {
        "id": "F3", "agent": "document_analysis", "subtopic": "market_size", "content_type": "financial",
        "metric": "UAE smart-home device retail revenue", "period": "2024",
        "value": 2.4, "unit": "AED bn",
        "claim": "UAE smart-home device retail revenue was AED 2.4bn in 2024.",
        "source": _src("Gulf Retail Insights", "2025-02-14", url="https://example.test/gri-smart-home-2025"),
        "methodology": "Survey of 130 electronics retailers; sell-out revenue, VAT excluded",
        "evidence": "Connected home sell-out totalled AED 2.4 billion in 2024.",
        "relevance": 0.80,
    },
    # ---- financial: growth -----------------------------------------------------------------
    {
        "id": "F4", "agent": "web_search", "subtopic": "cagr", "content_type": "financial",
        "metric": "Forecast CAGR, UAE smart-home devices", "period": "2025-2030",
        "value": 18.0, "unit": "%",
        "claim": "The market is forecast to grow at 18% a year from 2025 to 2030.",
        "source": _src("Meridian Consumer Tech", "2026-04-02", url="https://example.test/meridian-gcc-home-2026"),
        "methodology": "Shipment-based model, base case",
        "evidence": "Base-case CAGR of 18% for 2025-2030.",
        "relevance": 0.90,
    },
    {
        "id": "F5", "agent": "document_analysis", "subtopic": "cagr", "content_type": "financial",
        "metric": "Forecast CAGR, UAE smart-home devices", "period": "2025-2030",
        "value": 18.4, "unit": "%",
        "claim": "Retail revenue is expected to compound at 18.4% a year to 2030.",
        "source": _src("Gulf Retail Insights", "2026-02-10", url="https://example.test/gri-smart-home-2026"),
        "methodology": "Retailer survey, forward-looking panel estimate",
        "evidence": "Panel members expect 18.4% compound growth through 2030.",
        "relevance": 0.88,
    },
    # ---- financial: adoption (single source) -----------------------------------------------
    {
        "id": "F6", "agent": "web_search", "subtopic": "household_adoption", "content_type": "financial",
        "metric": "Dubai households with at least one smart-home device", "period": "2025",
        "value": 41.0, "unit": "%",
        "claim": "41% of Dubai households owned at least one smart-home device in 2025.",
        "source": _src("Emirates Digital Living Survey", "2025-11-30", url="https://example.test/edls-2025"),
        "methodology": "Online panel, n=2,100 households",
        "evidence": "Ownership of one or more connected home devices stood at 41%.",
        "relevance": 0.70,
    },
    # ---- news (rendered as prose) ----------------------------------------------------------
    {
        "id": "N1", "agent": "news", "subtopic": "drivers", "content_type": "news",
        "claim": "A large Dubai developer now ships every new villa with a pre-installed smart-home hub.",
        "source": _src("Gulf Property Daily", "2026-05-18", url="https://example.test/gpd-hub-villas"),
        "methodology": "News report",
        "evidence": "All handovers from June will include a hub and three connected devices as standard.",
        "relevance": 0.75,
    },
    {
        "id": "N2", "agent": "news", "subtopic": "drivers", "content_type": "news",
        "claim": "Two regional telecom operators launched bundled smart-home subscriptions.",
        "source": _src("Telecom Review ME", "2026-03-07", url="https://example.test/trme-bundles"),
        "methodology": "News report",
        "evidence": "Subscribers can add a camera, hub and sensors for a monthly fee.",
        "relevance": 0.65,
    },
    # ---- technical (rendered as a structured list) -----------------------------------------
    {
        "id": "T1", "agent": "document_analysis", "subtopic": "standards", "content_type": "technical",
        "claim": "Matter support appears on 3 of the 5 best-selling hubs in the UAE.",
        "source": _src("Larkfield category review (internal)", "2026-06-01", document="larkfield-hub-category-review-2026.pdf", page=4),
        "methodology": "Spec-sheet review of top-5 hubs by Larkfield unit sales",
        "evidence": "Hubs A, B and D list Matter 1.3; C and E do not.",
        "relevance": 0.60,
    },
    {
        "id": "T2", "agent": "document_analysis", "subtopic": "standards", "content_type": "technical",
        "claim": "Thread border-router capability ships on 2 of the 5 best-selling hubs.",
        "source": _src("Larkfield category review (internal)", "2026-06-01", document="larkfield-hub-category-review-2026.pdf", page=5),
        "methodology": "Spec-sheet review of top-5 hubs by Larkfield unit sales",
        "evidence": "Only A and D act as Thread border routers.",
        "relevance": 0.55,
    },
]

# A source the web-search subagent could not reach (Task 5.3 shape, carried into the report).
COVERAGE_GAPS = [
    {"source": "Arabian Smart Living Quarterly", "error_type": "access_failed",
     "attempted_query": "UAE smart-home market size 2025",
     "partial_findings": [],
     "note": "Paywalled; the 2025 sizing there could not be checked."},
]

QUESTION = ("How big is the UAE smart-home device market, how fast is it growing, "
            "and what is driving it?")


def verbose_upstream_outputs(findings=None):
    """The BEFORE shape (lesson 4.3): what the three subagents return when nobody asked for structure.

    Each one is prose plus its own reasoning chain, the way an unconstrained agent narrates its work.
    The facts are all there, but buried, unlabelled and long. Pass `findings` to render another
    corpus (lesson 4.3's long corpus, long_corpus.py); reports keep the order agents first appear in.
    """
    by_agent = {}
    for f in (FINDINGS if findings is None else findings):
        by_agent.setdefault(f["agent"], []).append(f)
    outputs = []
    for agent, items in by_agent.items():
        lines = [f"[{agent} subagent report]",
                 f"I started by working out what the question needs. I ran several searches and read "
                 f"{len(items) + 3} documents, discarding a few that were off-topic or duplicated. "
                 f"Here is my reasoning and what I found, in the order I found it."]
        for f in items:
            lines.append(
                f"Next I looked at material from {f['source']['publisher']}. After reading the whole piece and "
                f"comparing it with what I already had, I noted that {f['claim'][0].lower() + f['claim'][1:]} "
                f"The relevant passage reads: \"{f['evidence']}\" I considered whether this was reliable "
                f"and decided it was worth including. I also checked related pages, which repeated the "
                f"same point in different words, so I have not listed them separately."
            )
        lines.append("That completes my search. I am fairly confident in these results overall.")
        outputs.append("\n".join(lines))
    return outputs
