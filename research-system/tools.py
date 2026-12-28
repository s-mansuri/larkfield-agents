# The research tools as an in-process MCP server for the Agent SDK.
# Read-only tools carry readOnlyHint so the SDK may run several at once (custom tools default to
# sequential: code.claude.com/docs/en/agent-sdk/agent-loop, "Parallel tool execution").
import json

from claude_agent_sdk import ToolAnnotations, create_sdk_mcp_server, tool

from backend import MockBackend, SourceUnavailable
from findings import FINDINGS_SUBMISSION, validate_submission

READ_ONLY = ToolAnnotations(readOnlyHint=True, openWorldHint=False)


QUERY = {"type": "object", "properties": {"query": {"type": "string"},
                                         "max_results": {"type": "integer", "minimum": 1, "maximum": 10}},
         "required": ["query"]}


def _ok(data):
    return {"content": [{"type": "text", "text": json.dumps(data)}]}


def _err(data):
    return {"content": [{"type": "text", "text": json.dumps(data)}], "is_error": True}


def build_tools(backend=None, ledger=None):
    """`ledger` collects every accepted submission: the audit copy of who found what, from where."""
    backend = backend or MockBackend()
    ledger = ledger if ledger is not None else []

    @tool("search_web", "Search public web pages (news, surveys, trade press). Returns url, title, publisher, "
          "published date and a snippet per hit. Start broad (2-4 words), then narrow.",
          QUERY, annotations=READ_ONLY)
    async def search_web(args):
        try:
            return _ok(backend.search_web(args["query"], args.get("max_results", 5)))
        except SourceUnavailable as e:
            # Access failure, NOT an empty result: say so, with what was attempted.
            return _err({"error_type": "timeout", "retryable": True, "attempted_query": args["query"],
                         "partial_results": [], "message": str(e)})

    @tool("fetch_page", "Fetch the full text of a web page returned by search_web, by its url.",
          {"url": str}, annotations=READ_ONLY)
    async def fetch_page(args):
        page = backend.fetch_page(args["url"])
        return _ok(page) if page else _err({"error_type": "not_found", "retryable": False, "url": args["url"]})

    @tool("search_documents", "Search Larkfield's document library (analyst reports, regulator guidance, board "
          "papers). Returns document name, page, publisher, date and a snippet per hit.",
          QUERY, annotations=READ_ONLY)
    async def search_documents(args):
        try:
            return _ok(backend.search_documents(args["query"], args.get("max_results", 5)))
        except SourceUnavailable as e:
            return _err({"error_type": "unavailable", "retryable": True, "attempted_query": args["query"],
                         "partial_results": [], "message": str(e)})

    @tool("read_document_page", "Read one page of a library document, by doc_id and page number.",
          {"doc_id": str, "page": int}, annotations=READ_ONLY)
    async def read_document_page(args):
        page = backend.read_document_page(args["doc_id"], args["page"])
        return _ok(page) if page else _err({"error_type": "not_found", "retryable": False, **args})

    @tool("submit_findings", "Submit your findings for your assignment. Call once, when your search is done. "
          "If it returns errors, fix them and submit again.", FINDINGS_SUBMISSION)
    async def submit_findings(args):
        errors = validate_submission(args, backend)
        if errors:
            return _err({"accepted": False, "errors": errors})
        ledger.append(args)
        return _ok({"accepted": True, "findings": len(args["findings"])})

    return [search_web, fetch_page, search_documents, read_document_page, submit_findings], ledger


def build_server(backend=None, ledger=None):
    tools, ledger = build_tools(backend, ledger)
    return create_sdk_mcp_server(name="research", version="1.0.0", tools=tools), ledger


T = "mcp__research__"
WEB_TOOLS = [T + "search_web", T + "fetch_page", T + "submit_findings"]
DOC_TOOLS = [T + "search_documents", T + "read_document_page", T + "submit_findings"]
ALL_TOOLS = sorted(set(WEB_TOOLS + DOC_TOOLS))
