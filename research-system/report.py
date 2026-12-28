# Module 4, lesson 4.9: a research report that shows its uncertainty (Task 5.6).
#
# Three parts, in this order:
#   1. reconcile()      - COORDINATOR side, deterministic. Groups findings by metric and period and
#                         labels each group: well_established / contested / single_source, and links
#                         different periods of the same metric as a time series (not a conflict).
#                         It annotates; it never picks a winner and never averages.
#   2. write_prose()    - the one model call (claude-opus-5-5). It writes ONLY the prose parts
#                         (summary, drivers) from the reconciled brief. A checker rejects any figure
#                         in the prose that is not in the sources: an averaged figure is a new number.
#   3. render_report()  - deterministic rendering BY CONTENT TYPE: financial data as tables, news as
#                         prose, technical findings as a structured list; explicit sections for
#                         well-established vs contested findings, and for coverage gaps.
import json
import os
import re
from collections import OrderedDict

REL_TOLERANCE = 0.05     # values within 5% of each other count as agreeing (a stated, tunable rule)


# ---------------------------------------------------------------------------------------------
# 1. Coordinator-side reconciliation
# ---------------------------------------------------------------------------------------------
def _agree(values, tol=REL_TOLERANCE):
    lo, hi = min(values), max(values)
    return hi == lo or (lo > 0 and (hi - lo) / lo <= tol)


def reconcile(findings, tol=REL_TOLERANCE):
    """Label every quantitative finding group; pass qualitative findings through untouched.

    A group is one (metric, period). Within it:
      - 2+ independent sources whose values agree within `tol`  -> well_established
      - 2+ sources whose values do not agree                      -> contested (all values kept)
      - 1 source                                                  -> single_source
    Groups that share a metric but not a period are linked as a time series, so 2024 vs 2025 is
    never reported as a disagreement.
    """
    groups = OrderedDict()
    qualitative = []
    for f in findings:
        if f.get("value") is None or not f.get("metric"):
            qualitative.append(f)
            continue
        groups.setdefault((f["metric"], f["period"]), []).append(f)

    labelled = []
    for (metric, period), items in groups.items():
        sources = {i["source"]["publisher"] for i in items}
        values = [i["value"] for i in items]
        if len(sources) < 2:
            status = "single_source"
        elif _agree(values, tol):
            status = "well_established"
        else:
            status = "contested"
        labelled.append({
            "metric": metric, "period": period, "unit": items[0]["unit"], "status": status,
            "values": [{"value": i["value"], "source": i["source"], "methodology": i["methodology"],
                        "finding_id": i["id"]} for i in items],
            "content_type": items[0]["content_type"], "subtopic": items[0]["subtopic"],
        })

    series = OrderedDict()
    for g in labelled:
        series.setdefault(g["metric"], []).append(g["period"])
    time_series = {m: sorted(p) for m, p in series.items() if len(p) > 1}
    return {"groups": labelled, "time_series": time_series, "qualitative": qualitative}


# ---------------------------------------------------------------------------------------------
# 2. The model writes prose only, and its figures are checked against the sources
# ---------------------------------------------------------------------------------------------
PROSE_SYSTEM = (
    "You write the prose parts of a market-research report for Larkfield Home. You receive a "
    "reconciled brief. Rules: (1) use only figures that appear in the brief, attributed to source "
    "and date; (2) a group marked 'contested' must be described as contested, with every value, its "
    "source and its method; never choose one and never compute an average or midpoint; (3) a "
    "time_series is a change over time, not a disagreement; (4) mention every coverage gap. "
    "Return JSON with keys 'summary' (3-5 sentences) and 'drivers' (one paragraph from the news items)."
)

PROSE_SCHEMA = {
    "type": "object",
    "properties": {"summary": {"type": "string"}, "drivers": {"type": "string"}},
    "required": ["summary", "drivers"],
    "additionalProperties": False,
}

# A number not glued to other digits: matches "2.9" in "AED 2.9bn" and "18" in "18%".
_NUM = re.compile(r"(?<![\d.])(\d+(?:\.\d+)?)(?!\d)(?!\.\d)")


def allowed_figures(findings):
    """Every number that appears anywhere in the sources (values, claims, evidence, periods, dates)."""
    nums = set()
    for f in findings:
        if f.get("value") is not None:
            nums.add(float(f["value"]))
        for key in ("claim", "evidence", "period", "methodology", "metric"):
            nums.update(float(n) for n in _NUM.findall(str(f.get(key, ""))))
        nums.update(float(n) for n in _NUM.findall(str((f.get("source") or {}).get("published", ""))))
    return nums


def unsupported_figures(text, findings):
    """Figures in model prose that no source contains. An average of 2.9 and 3.4 shows up here."""
    allowed = allowed_figures(findings)
    return sorted({n for n in (float(x) for x in _NUM.findall(text)) if n not in allowed})


def write_prose(client, brief, coverage_gaps, model=os.environ.get("DEMO_MODEL", "claude-opus-5-5")):
    """One call on the coordinator's synthesis model; JSON via native structured outputs.

    No temperature, no prefill, content read by block type (CORRECTIONS §3).
    """
    payload = {"brief": brief, "coverage_gaps": coverage_gaps}
    resp = client.messages.create(
        model=model, max_tokens=1500, system=PROSE_SYSTEM,
        output_config={"format": {"type": "json_schema", "schema": PROSE_SCHEMA}},
        messages=[{"role": "user", "content": json.dumps(payload, indent=2)}],
    )
    if resp.stop_reason in ("max_tokens", "refusal"):
        raise RuntimeError(f"prose step stopped early: stop_reason={resp.stop_reason}")
    text = "".join(b.text for b in resp.content if b.type == "text")
    return json.loads(text)


def checked_prose(client, brief, findings, coverage_gaps, on_reject=print):
    """write_prose with the figure check: retry ONCE with the specific error, then refuse.

    The check is deliberately strict. It also flags a derived figure such as a difference between
    two contested values; the report should not do arithmetic on values it calls contested.
    """
    prose = write_prose(client, brief, coverage_gaps)
    bad = unsupported_figures(prose["summary"] + " " + prose["drivers"], findings)
    if not bad:
        return prose
    on_reject(f"[check] draft rejected: figures not in any source {bad}; retrying once")
    retry_brief = dict(brief, previous_error=(
        f"Your last draft used figures that are not in any source: {bad}. Remove them and report "
        "contested values side by side, each with its source and date."))
    prose = write_prose(client, retry_brief, coverage_gaps)
    bad = unsupported_figures(prose["summary"] + " " + prose["drivers"], findings)
    if bad:
        raise ValueError(f"prose still contains unsupported figures after one retry: {bad}")
    return prose


# ---------------------------------------------------------------------------------------------
# 3. Rendering by content type
# ---------------------------------------------------------------------------------------------
def _fmt(v, unit):
    if unit == "%":
        return f"{v:g}%"
    if unit.endswith(" bn"):                       # "AED bn" -> "AED 2.9bn"
        return f"{unit[:-3]} {v:g}bn"
    return f"{v:g} {unit}"


def _cite(src):
    """One source object, as a reader sees it: publisher, page for a document, and the date."""
    page = f", p. {src['page']}" if src.get("document") and src.get("page") is not None else ""
    return f"{src['publisher']}{page} ({src['published']})"


def _table(groups):
    rows = ["| Metric | Period | Value | Source (published) | Method |", "|---|---|---|---|---|"]
    for g in groups:
        for v in g["values"]:
            rows.append(f"| {g['metric']} | {g['period']} | {_fmt(v['value'], g['unit'])} | "
                        f"{_cite(v['source'])} | {v['methodology']} |")
    return "\n".join(rows)


def render_report(question, reconciled, prose, coverage_gaps):
    groups = reconciled["groups"]
    fin = [g for g in groups if g["content_type"] == "financial"]
    established = [g for g in fin if g["status"] == "well_established"]
    contested = [g for g in fin if g["status"] == "contested"]
    single = [g for g in fin if g["status"] == "single_source"]
    news = [f for f in reconciled["qualitative"] if f["content_type"] == "news"]
    technical = [f for f in reconciled["qualitative"] if f["content_type"] == "technical"]

    out = [f"# {question}", "", "## Summary", "", prose["summary"], ""]

    out += ["## Well-established findings", "",
            "Two or more independent sources agree (values within "
            f"{int(REL_TOLERANCE * 100)}%).", ""]
    out += [_table(established) if established else "None.", ""]

    out += ["## Contested findings", "",
            "Credible sources disagree. Every value is shown with its source, date and method; "
            "none has been chosen or averaged.", ""]
    for g in contested:
        out += [f"### {g['metric']}, {g['period']}", "", _table([g]), ""]
    if not contested:
        out += ["None.", ""]

    out += ["## Single-source findings", "", _table(single) if single else "None.", ""]

    if reconciled["time_series"]:
        out += ["## Changes over time", ""]
        for metric, periods in reconciled["time_series"].items():
            out.append(f"- {metric}: figures exist for {', '.join(periods)}. Read these as a series, "
                       "not as a conflict.")
        out.append("")

    out += ["## Demand drivers", "", prose["drivers"], ""]
    if news:
        out += ["Sources: " + "; ".join(_cite(n["source"]) for n in news), ""]

    out += ["## Technical findings", ""]
    for t in technical:
        out.append(f"- **{t['claim']}**")
        out.append(f"  - Source: {_cite(t['source'])}")
        out.append(f"  - Method: {t['methodology']}")
        out.append(f"  - Evidence: \"{t['evidence']}\"")
    if not technical:
        out.append("None.")
    out.append("")

    out += ["## Coverage gaps", ""]
    out += [f"- {g['source']}: {g['error_type']} on \"{g['attempted_query']}\". {g['note']}"
            for g in coverage_gaps] or ["None."]
    return "\n".join(out) + "\n"


# ---------------------------------------------------------------------------------------------
# BEFORE: the uniform report the lesson starts from
# ---------------------------------------------------------------------------------------------
def render_uniform(findings, prose):
    """The planted failure: one bullet list for everything, sources dropped, no sections."""
    return "\n".join(["# Report", "", prose["summary"], ""] + [f"- {f['claim']}" for f in findings]) + "\n"
