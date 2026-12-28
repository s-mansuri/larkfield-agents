"""Lesson 3.8: how many tools, for whom.

BEFORE: every research subagent is handed the same 18 tools. The synthesis agent, whose job is to
combine findings it has been given, starts running its own web searches.
AFTER:
  - each role gets only the 3-5 tools its job needs (ROLE_TOOLSETS);
  - the synthesis agent's one frequent cross-role need (checking a single fact) gets a SCOPED tool,
    verify_fact, that checks against sources already gathered and never touches the web; anything it
    cannot settle comes back as needs_research for the coordinator to route;
  - the generic fetch_url is replaced by load_document, which only accepts document URLs on approved hosts.
"""
import json
import re
from urllib.parse import urlparse


def _tool(name, description, props, required=None):
    return {"name": name, "description": description,
            "input_schema": {"type": "object", "properties": props,
                             "required": list(props) if required is None else required}}


S = {"type": "string"}
ALL_TOOLS = [
    _tool("web_search", "Search the public web. Returns titles, snippets and URLs.", {"query": S}),
    _tool("fetch_url", "Fetch any URL and return its body.", {"url": S}),
    _tool("load_document", (
        "Load ONE document (PDF or HTML page) from an approved publisher host for analysis. Input: an "
        "https URL ending in .pdf, .html or .htm on an approved host. Rejects search pages, query strings "
        "and other hosts with a validation error; use web_search to find documents, not this tool."),
        {"url": S}),
    _tool("extract_web_results", "Turn raw web search results into one finding per source URL.", {"results": S}),
    _tool("extract_data_points", "Extract named figures from one gathered document.",
          {"document_id": S, "fields": {"type": "array", "items": S}}),
    _tool("summarize_content", "Summarise one gathered document.", {"document_id": S}),
    _tool("verify_claim_against_source", "Check one claim against one named gathered document.",
          {"claim": S, "document_id": S}),
    _tool("verify_fact", (
        "Check ONE factual claim (a figure, date or name) against the sources already gathered for this "
        "research run. Use this for quick fact checks while synthesising. Does not search the web. Returns "
        "{verdict: supported | contradicted | needs_research, evidence, source_id}. needs_research means "
        "the gathered sources do not settle it: report it as a gap for the coordinator; do not try to "
        "research it yourself."), {"claim": S}),
    _tool("list_documents", "List the documents gathered for this run, with ids, titles and dates.", {}),
    _tool("get_document", "Return the text of one gathered document by id.", {"document_id": S}),
    _tool("search_internal_wiki", "Search Larkfield's internal wiki.", {"query": S}),
    _tool("query_sales_db", "Run a read-only SQL query on the sales warehouse.", {"sql": S}),
    _tool("translate_text", "Translate text between languages.", {"text": S, "target_language": S}),
    _tool("compute_statistics", "Compute growth rates, CAGR and averages from numbers given.",
          {"expression": S}),
    _tool("draw_chart", "Render a chart image from a data table.", {"table": S}),
    _tool("render_report", "Render the final report to PDF.", {"markdown": S}),
    _tool("format_citations", "Format a list of sources as citations.", {"sources": S}),
    _tool("send_email", "Send an email.", {"to": S, "body": S}),
    _tool("store_note", "Save a working note for later in this run.", {"note": S}),
    _tool("query_crm", "Look up an account in the CRM.", {"account": S}),
]
assert len(ALL_TOOLS) == 20   # the 18 of the BEFORE design, plus verify_fact and load_document from the AFTER
BEFORE_SET = [t["name"] for t in ALL_TOOLS if t["name"] not in {"verify_fact", "load_document"}]  # the 18

ROLE_TOOLSETS = {
    "web_search_agent": ["web_search", "load_document", "extract_web_results"],
    "document_analysis_agent": ["get_document", "extract_data_points", "summarize_content",
                                "verify_claim_against_source"],
    "synthesis_agent": ["list_documents", "get_document", "compute_statistics", "verify_fact", "store_note"],
    "report_agent": ["render_report", "format_citations", "draw_chart"],
}
OUT_OF_ROLE = {"synthesis_agent": {"web_search", "fetch_url", "load_document", "query_sales_db",
                                   "search_internal_wiki", "send_email"}}


def describe(name):
    return next(t["description"] for t in ALL_TOOLS if t["name"] == name)


def tools_for(role):
    by_name = {t["name"]: t for t in ALL_TOOLS}
    return [by_name[n] for n in ROLE_TOOLSETS[role]]


def tools_before():
    by_name = {t["name"]: t for t in ALL_TOOLS}
    return [by_name[n] for n in BEFORE_SET]


# ---- implementations (in-memory corpus for the run) ----
CORPUS = {
    "DOC-7": {"title": "GCC Appliance Market Report 2026", "date": "2026-06-30",
              "text": "The GCC small-appliance market was worth USD 3.2bn in 2025. CAGR 2025-2030: 6.1%."},
    "DOC-9": {"title": "UAE Retail Pulse, Q2 2026", "date": "2026-07-15",
              "text": "Smart kettles grew 41% year on year, the fastest of any UAE appliance category."},
}
APPROVED_HOSTS = {"reports.gulfresearch.example", "www.dubaichamber.example", "data.gov.ae.example"}
DOC_PATH = re.compile(r"\.(pdf|html?)$", re.I)


def error(category, message, retryable=False, **detail):
    return {"isError": True, "errorCategory": category, "isRetryable": retryable, "message": message, **detail}


def load_document(url):
    """The constrained replacement for fetch_url: validate first, then fetch (fetch stubbed here)."""
    p = urlparse(url)
    if p.scheme != "https":
        return error("validation", "Only https URLs are accepted.", url=url)
    if p.hostname not in APPROVED_HOSTS:
        return error("validation", f"Host {p.hostname!r} is not an approved document publisher.",
                     approved_hosts=sorted(APPROVED_HOSTS))
    if p.query or not DOC_PATH.search(p.path):
        return error("validation", "Not a document URL: expected a path ending .pdf/.html/.htm and no query.",
                     url=url)
    doc_id = f"DOC-{abs(hash(url)) % 900 + 100}"
    return {"isError": False, "document_id": doc_id, "url": url, "status": "loaded"}


# What the gathered sources actually establish: (words a claim must mention, the figure, the source).
FACTS = [
    ({"kettle"}, "41", "DOC-9"),
    ({"appliance", "market"}, "3.2", "DOC-7"),
    ({"cagr"}, "6.1", "DOC-7"),
]


def verify_fact(claim):
    """Scoped cross-role check against gathered sources only. Never searches; unknowns go to the coordinator."""
    words = set(re.findall(r"[a-z0-9.]+", claim.lower().replace("-", " ")))
    numbers = set(re.findall(r"\d+(?:\.\d+)?", claim))
    for keys, figure, doc_id in FACTS:
        if keys <= {w.rstrip("s") for w in words} | words:
            doc = CORPUS[doc_id]
            verdict = "supported" if figure in numbers else "contradicted"
            return {"verdict": verdict, "evidence": doc["text"], "source_id": doc_id, "source_date": doc["date"]}
    return {"verdict": "needs_research", "evidence": None, "source_id": None,
            "note": "Not settled by gathered sources; report to the coordinator as a gap."}


IMPLEMENTATIONS = {
    "verify_fact": lambda claim: verify_fact(claim),
    "load_document": lambda url: load_document(url),
    "list_documents": lambda: [{"document_id": k, "title": v["title"], "date": v["date"]} for k, v in CORPUS.items()],
    "get_document": lambda document_id: CORPUS.get(document_id) or error("validation", "unknown document id"),
    "compute_statistics": lambda expression: {"expression": expression, "note": "stub"},
    "store_note": lambda note: {"stored": True},
    # Out-of-role tools still "work" in the BEFORE run, which is exactly the problem.
    "web_search": lambda query: [{"title": "Smart kettle sales soar", "url": "https://blog.example/kettles",
                                  "snippet": "Kettles up 38% in the UAE"}],
    "fetch_url": lambda url: {"body": "<html>...unvetted page...</html>"},
}


def execute(name, args):
    fn = IMPLEMENTATIONS.get(name)
    result = fn(**args) if fn else {"note": f"{name} stub"}
    is_error = isinstance(result, dict) and result.get("isError") is True
    return json.dumps(result), is_error
