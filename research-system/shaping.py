# Module 4, lesson 4.3: shaping what a model reads (Task 5.1).
#
# Two upstream fixes and one layout fix:
#   1. Upstream agents return STRUCTURED findings (key fact, value, citation, date, relevance),
#      not prose and reasoning chains, when the downstream agent has a limited context budget.
#   2. A budget is applied by relevance, and anything dropped is LISTED, never silently lost.
#   3. The aggregated input puts a key-findings summary first and groups the detail under explicit
#      section headers, with the question and instructions at the end.
#
# No LLM here: every function is deterministic, so the before/after can be measured offline.
import json
from collections import OrderedDict

from findings import provenance_gaps   # the one finding format, shared with Module 2's desk

SECTION_TITLES = OrderedDict([
    ("market_size", "Market size"),
    ("cagr", "Growth forecasts"),
    ("household_adoption", "Household adoption"),
    ("drivers", "Demand drivers (news)"),
    ("standards", "Technical standards"),
    # lesson 4.3's long corpus (long_corpus.py) adds these lower-relevance subtopics
    ("adjacent_markets", "Adjacent markets"),
    ("channels", "Sales channels"),
    ("pricing", "Pricing"),
    ("intent", "Purchase intent"),
    ("vendor_news", "Vendor news"),
])

KEEP_KEYS = ("id", "subtopic", "content_type", "claim", "evidence", "metric", "value", "unit", "period",
             "methodology", "relevance", "source")

MAX_EVIDENCE_CHARS = 160


def estimate_tokens(text):
    """Rough offline estimate (about 4 characters per token for English).

    Live, use client.messages.count_tokens(...) instead; this exists so the budget logic is testable
    without a key. It is an estimate, and the lesson says so on screen.
    """
    return max(1, len(text) // 4)


# ---------------------------------------------------------------------------------------------
# BEFORE: concatenate whatever the subagents returned, in arrival order.
# ---------------------------------------------------------------------------------------------
def naive_aggregate(question, verbose_outputs):
    """The planted failure: instructions and question first, then every report glued together."""
    return ("You are a research synthesiser. Answer the question using the reports below.\n"
            f"Question: {question}\n\n" + "\n\n".join(verbose_outputs))


# ---------------------------------------------------------------------------------------------
# AFTER, step 1: the upstream contract.
# ---------------------------------------------------------------------------------------------
def to_structured(finding):
    """What an upstream agent should return per finding: key fact + citation + date + relevance.

    Reasoning chains and 'I searched for...' narration are dropped; metadata the synthesiser needs
    (date, source, method) is required, because without it a 2024 figure and a 2025 figure look like
    a contradiction.
    """
    missing = provenance_gaps(finding)
    if missing:
        raise ValueError(f"finding {finding.get('id')} is missing required metadata: {missing}")
    out = {k: finding[k] for k in KEEP_KEYS if k in finding}
    out["source"] = {k: v for k, v in finding["source"].items() if v is not None}   # nulls cost tokens
    if len(out.get("evidence", "")) > MAX_EVIDENCE_CHARS:
        out["evidence"] = out["evidence"][:MAX_EVIDENCE_CHARS - 1] + "…"
    return out


def apply_budget(findings, budget_tokens):
    """Keep the most relevant findings that fit the downstream budget; report what was dropped.

    Returns (kept, dropped). Dropped items are named so the synthesis can say a topic was trimmed,
    which is the difference between a budget and silent loss. Once one finding does not fit, every
    less relevant one is dropped too, so a small low-relevance record never displaces a larger,
    more relevant one.
    """
    ranked = sorted((to_structured(f) for f in findings), key=lambda f: f["relevance"], reverse=True)
    kept, dropped, used, full = [], [], 0, False
    for f in ranked:
        cost = estimate_tokens(json.dumps(f))
        full = full or used + cost > budget_tokens
        if not full:
            kept.append(f)
            used += cost
        else:
            dropped.append({"id": f["id"], "subtopic": f["subtopic"], "claim": f["claim"],
                            "relevance": f["relevance"]})
    return kept, dropped


# ---------------------------------------------------------------------------------------------
# AFTER, step 2: the layout.
# ---------------------------------------------------------------------------------------------
def key_findings_summary(kept, limit=5):
    """One line per top finding, each with its source and date, for the TOP of the input."""
    top = sorted(kept, key=lambda f: f["relevance"], reverse=True)[:limit]
    return "\n".join(f"- {f['claim']} ({f['source']['publisher']}, {f['source']['published']})" for f in top)


def _render_finding(f):
    lines = [f'<finding id="{f["id"]}">',
             f"  <claim>{f['claim']}</claim>"]
    if "value" in f:
        lines.append(f"  <value>{f['value']} {f.get('unit', '')} ({f.get('period', 'n/a')})</value>")
    src = f["source"]
    where = (f"  <url>{src['url']}</url>" if src.get("url")
             else f'  <document page="{src["page"]}">{src["document"]}</document>')
    lines += [f"  <publisher>{src['publisher']}</publisher>",
              where,
              f"  <published>{src['published']}</published>",
              f"  <methodology>{f.get('methodology', 'not stated')}</methodology>",
              f"  <evidence>{f.get('evidence', '')}</evidence>",
              "</finding>"]
    return "\n".join(lines)


def build_synthesis_input(question, kept, dropped=(), coverage_gaps=()):
    """Key findings first; detail grouped under explicit headers; question and instructions last.

    The ordering follows two sources that agree: Exam Guide Task 5.1 (key findings summary at the
    beginning, explicit section headers) and Anthropic's long-context guidance (long data at the top,
    the query at the end).
    """
    parts = ["<key_findings>", key_findings_summary(kept), "</key_findings>", ""]
    by_topic = OrderedDict()
    for f in kept:
        by_topic.setdefault(f["subtopic"], []).append(f)
    for topic in list(SECTION_TITLES) + [t for t in by_topic if t not in SECTION_TITLES]:
        if topic not in by_topic:
            continue
        parts.append(f'<section title="{SECTION_TITLES.get(topic, topic)}">')
        parts += [_render_finding(f) for f in by_topic[topic]]
        parts += ["</section>", ""]
    if dropped or coverage_gaps:
        parts.append("<not_included>")
        for d in dropped:
            parts.append(f"- Trimmed for context budget: {d['id']} ({d['subtopic']}): {d['claim']}")
        for g in coverage_gaps:
            parts.append(f"- Source unavailable: {g['source']} ({g['error_type']}): {g['note']}")
        parts += ["</not_included>", ""]
    parts += [
        "<instructions>",
        "Answer the question from the findings above. Attribute every figure to its source and "
        "publication date. If two sources give different values for the same metric and period, "
        "report both with their methods; never pick one and never average. Say what was not included.",
        "</instructions>",
        f"<question>{question}</question>",
    ]
    return "\n".join(parts)


def relative_position(text, needle):
    """Where a fact first appears in the input, 0.0 = first character, 1.0 = last. None if absent."""
    i = text.find(needle)
    return None if i < 0 else round(i / max(1, len(text)), 3)
