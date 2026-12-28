"""Lesson 3.2: Kenji Mori's research desk, before and after the rename and the split.

BEFORE (v1): two tools whose descriptions say the same thing, and one of them is a catch-all.
  analyze_content   -- written for web search results, but nothing in the name or description says so
  analyze_document  -- does extraction, summarising and claim-checking, chosen by a free-text 'task'

AFTER (v2):
  RENAME: analyze_content -> extract_web_results, with a web-specific description (removes OVERLAP)
  SPLIT:  analyze_document -> extract_data_points | summarize_content | verify_claim_against_source,
          each with its own input/output contract (removes OVERLOAD)

Recognition cue for the exam: two tools that overlap -> rename and redescribe; one tool that does
several jobs -> split it.
"""

V1_TOOLS = [
    {"name": "analyze_content",
     "description": "Analyzes content and extracts the relevant information.",
     "input_schema": {"type": "object",
                      "properties": {"content": {"type": "string"}},
                      "required": ["content"]}},
    {"name": "analyze_document",
     "description": "Analyzes a document and extracts the relevant information.",
     "input_schema": {"type": "object",
                      "properties": {"document": {"type": "string"},
                                     "task": {"type": "string"}},
                      "required": ["document", "task"]}},
]

V2_TOOLS = [
    {"name": "extract_web_results",
     "description": (
         "Turn raw WEB SEARCH RESULTS (titles, snippets and URLs returned by the web search agent) into a "
         "deduplicated list of findings, one per source URL. Use only for search-engine output: short "
         "snippets from many sites. Do not use for a full document such as a PDF report or filing; use "
         "extract_data_points, summarize_content or verify_claim_against_source for those. Returns "
         "[{url, title, finding, published_date or null}]."),
     "input_schema": {"type": "object",
                      "properties": {"results": {"type": "string",
                                                 "description": "Search results exactly as returned, one per line."}},
                      "required": ["results"]}},
    {"name": "extract_data_points",
     "description": (
         "Extract specific named figures from ONE full document (report, filing, transcript): numbers, "
         "dates and named entities, each with the page or section it came from. Use when the request names "
         "what to pull out ('market size', 'funding rounds'). Not for summaries or for checking a claim. "
         "Returns [{field, value, unit, location}]; an empty list means the document does not contain them."),
     "input_schema": {"type": "object",
                      "properties": {"document_id": {"type": "string"},
                                     "fields": {"type": "array", "items": {"type": "string"},
                                                "description": "The data points wanted, e.g. ['market size 2025']."}},
                      "required": ["document_id", "fields"]}},
    {"name": "summarize_content",
     "description": (
         "Summarise ONE full document for a reader who will not read it, at a stated length. Use when the "
         "request asks what a document says overall. Not for pulling out specific figures (use "
         "extract_data_points) or for testing a claim (use verify_claim_against_source). Returns "
         "{summary, key_points[]}."),
     "input_schema": {"type": "object",
                      "properties": {"document_id": {"type": "string"},
                                     "max_bullets": {"type": "integer", "minimum": 1, "maximum": 10}},
                      "required": ["document_id", "max_bullets"]}},
    {"name": "verify_claim_against_source",
     "description": (
         "Check whether ONE specific claim is supported by ONE document already gathered. Use when the "
         "request quotes or states a claim and asks whether a source backs it. Returns {verdict: "
         "supported | contradicted | not_addressed, evidence_quote, location}. Does not search the web."),
     "input_schema": {"type": "object",
                      "properties": {"claim": {"type": "string"},
                                     "document_id": {"type": "string"}},
                      "required": ["claim", "document_id"]}},
]

SYSTEM = ("You are the document-analysis subagent in Larkfield Home's market-intelligence research desk. "
          "Documents already gathered are referred to by id, e.g. DOC-7. Use the tools provided.")

SNIPPETS = ("1. 'Gulf smart-home spend to reach $4.1bn' - gulfbusiness.example/smart-home - 2026-08-02\n"
            "2. 'Smart kettles lead UAE appliance growth' - retailme.example/kettles - 2026-07-19\n"
            "3. 'Gulf smart-home spend to reach $4.1bn' - mirror.example/copy - 2026-08-03")

# expect_v1 is the right v1 tool (by what its author meant); expect_v2 the right v2 tool.
CASES = [
    {"id": "web-snippets", "expect_v1": "analyze_content", "expect_v2": "extract_web_results",
     "query": f"The web search agent returned these results. Pull out the findings:\n{SNIPPETS}"},
    {"id": "web-snippets-terse", "expect_v1": "analyze_content", "expect_v2": "extract_web_results",
     "query": f"Analyse this content:\n{SNIPPETS}"},
    {"id": "doc-figures", "expect_v1": "analyze_document", "expect_v2": "extract_data_points",
     "query": "From DOC-7 (the GCC appliance market report), get the 2025 market size and the CAGR."},
    {"id": "doc-summary", "expect_v1": "analyze_document", "expect_v2": "summarize_content",
     "query": "Give me the gist of DOC-12 in five bullets."},
    {"id": "doc-claim", "expect_v1": "analyze_document", "expect_v2": "verify_claim_against_source",
     "query": "A draft says 'smart kettles are the fastest-growing UAE appliance'. Does DOC-9 back that up?"},
    {"id": "content-pasted-report", "expect_v1": "analyze_document", "expect_v2": "summarize_content",
     "query": "Analyse the content of DOC-3 and tell me what it concludes."},
]
