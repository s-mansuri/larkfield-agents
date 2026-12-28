# The three specialists. Each prompt states a goal, a quality bar and boundaries; none lists steps.
# Models follow the course convention: lookups on Haiku, reasoning workers on Sonnet, synthesis on Opus.
import json
import os

from claude_agent_sdk import AgentDefinition

from findings import FINDINGS_SUBMISSION, REPORT
from tools import DOC_TOOLS, WEB_TOOLS

CONTRACT = ("When you are done, call submit_findings with your assignment_id, then reply with exactly the "
            "same JSON you submitted and nothing else. Schema: " + json.dumps(FINDINGS_SUBMISSION))

SEARCHER_BAR = (
    "Quality bar: every finding quotes the evidence it rests on, and its source fields come from the "
    "tool result you read, never from memory. Keep content (claim, evidence) and metadata (url or "
    "document, page, publisher, published) in their own fields. Two sources that disagree are two "
    "findings; do not reconcile them. If a question in your scope has no evidence, list it in "
    "'unanswered' rather than stretching a weak source. Stay inside the scope you were given.")

web_tools = WEB_TOOLS
if os.environ.get("RESEARCH_BACKEND") == "web":
    # Real search: the SDK's built-in web tools replace the mock ones. Everything else is unchanged.
    web_tools = ["WebSearch", "WebFetch", "mcp__research__submit_findings"]

AGENTS = {
    "web_search": AgentDefinition(
        description=("Finds evidence on the public web (news, surveys, trade press) for ONE assigned subtopic. "
                     "Give it the subtopic, the questions to answer, and an assignment_id."),
        prompt="You research one subtopic on the public web for Larkfield Home's market-intelligence desk. "
               + SEARCHER_BAR + " " + CONTRACT,
        tools=web_tools, model="haiku"),
    "document_analysis": AgentDefinition(
        description=("Reads Larkfield's document library (analyst reports, regulator guidance, board papers) for "
                     "ONE assigned subtopic, citing document and page. Give it the subtopic, questions, assignment_id."),
        prompt="You analyse library documents for one subtopic for Larkfield Home's market-intelligence desk. "
               "Cite the document name and page for every finding, and note how each source defines what it "
               "measures. " + SEARCHER_BAR + " " + CONTRACT,
        tools=DOC_TOOLS, model="sonnet"),
    "synthesis": AgentDefinition(
        description=("Combines findings into one report. Pass it the scope map and EVERY finding as JSON, verbatim; "
                     "it has no tools and sees nothing else."),
        prompt=("You write the research report from the findings in your brief and nothing else. Group by facet "
                "of the scope map. A claim two or more sources agree on is 'established'. Sources that disagree "
                "go under 'contested' with every value, its source and how that source measured it; never pick "
                "one or average them. Figures from different years are a trend, not a conflict: say so. Mark each "
                "facet covered, thin (one source or weak evidence) or missing. Carry every source object through "
                "unchanged. Reply with JSON only, matching: " + json.dumps(REPORT)),
        tools=[], model="opus"),
}
