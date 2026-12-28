"""Lesson 3.8, Agent SDK form: the same role-scoped tool sets as AgentDefinition.tools.

Each subagent's `tools` list is the restriction. The coordinator holds only the Agent tool (the exam's
"Task" tool) and routes anything verify_fact reports as needs_research back to the web search agent.
"""
import asyncio
import json

from claude_agent_sdk import AgentDefinition, ClaudeAgentOptions, ResultMessage, create_sdk_mcp_server, query, tool

from . import role_tools


def _reply(data):
    return {"content": [{"type": "text", "text": json.dumps(data)}],
            "is_error": isinstance(data, dict) and data.get("isError") is True}


@tool("verify_fact", role_tools.describe("verify_fact"), {"claim": str})
async def verify_fact(args):
    return _reply(role_tools.verify_fact(args["claim"]))


@tool("load_document", role_tools.describe("load_document"), {"url": str})
async def load_document(args):
    return _reply(role_tools.load_document(args["url"]))


@tool("list_documents", "List the documents gathered for this run, with ids, titles and dates.", {})
async def list_documents(args):
    return _reply(role_tools.IMPLEMENTATIONS["list_documents"]())


@tool("get_document", "Return the text of one gathered document by id.", {"document_id": str})
async def get_document(args):
    return _reply(role_tools.IMPLEMENTATIONS["get_document"](args["document_id"]))


RESEARCH = create_sdk_mcp_server(name="research", version="1.0.0",
                                 tools=[verify_fact, load_document, list_documents, get_document])


def m(name):
    return f"mcp__research__{name}"


AGENTS = {
    "web_search_agent": AgentDefinition(
        description="Finds and loads sources on the open web. Use for new research and for any fact the "
                    "synthesis agent reports as needs_research.",
        prompt="Find sources for the question you are given. Load documents only with load_document.",
        tools=["WebSearch", m("load_document")], model="sonnet"),
    "synthesis_agent": AgentDefinition(
        description="Combines findings already gathered into a cited brief. Give it the document ids.",
        prompt=("Combine the gathered findings into a cited brief. Check figures with verify_fact. Report any "
                "needs_research verdict as a gap; never research it yourself."),
        tools=[m("list_documents"), m("get_document"), m("verify_fact")],
        disallowedTools=["WebSearch", "WebFetch", "Bash"],   # a hard fence on top of the allow list
        model="sonnet"),
}


def options():
    return ClaudeAgentOptions(
        model="claude-opus-5-5",                       # coordinator: synthesis judgement and routing
        system_prompt=("You coordinate Larkfield's research desk. Delegate with the Agent tool. If the synthesis "
                       "agent reports a gap, send that one question to the web search agent, then re-synthesise."),
        agents=AGENTS,
        mcp_servers={"research": RESEARCH},
        tools=["Agent", "WebSearch"],
        allowed_tools=["Agent", "WebSearch", *(m(n) for n in ("verify_fact", "load_document",
                                                               "list_documents", "get_document"))],
        permission_mode="dontAsk",
        max_turns=16,
    )


async def main(prompt):
    async for message in query(prompt=prompt, options=options()):
        if isinstance(message, ResultMessage):
            print(message.result)


if __name__ == "__main__":
    asyncio.run(main("Brief Kenji on UAE small-appliance demand using DOC-7 and DOC-9; check every figure."))
