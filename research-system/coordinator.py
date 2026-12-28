# Kenji's research desk, on the Claude Agent SDK. The coordinator holds one built-in tool, Agent
# (the exam's "Task" tool), and delegates every search; hooks enforce the parts that must not be left
# to the prompt. Two coordinator prompts: NARROW (the planted "before") and GOALS (the "after").
import json
import os
import time

from claude_agent_sdk import ClaudeAgentOptions, HookMatcher

from agents import AGENTS
from findings import REPORT
from tools import ALL_TOOLS, build_server

COORDINATOR_MODEL = "claude-opus-5-5"

# BEFORE. Looks reasonable, and it is how a too-narrow decomposition gets built: a fixed count of
# subtopics and a worked example that anchors every run on one facet (pricing).
NARROW = (
    "You are Larkfield Home's research coordinator. Split the topic into three subtopics and send each "
    "one to the web_search agent. Example: for 'AI in consumer electronics retail' use 'AI price "
    "optimisation for televisions', 'AI price optimisation for smartphones' and 'AI price optimisation "
    "for laptops'. Then send all findings to the synthesis agent and return its report.")

# AFTER. Goals and quality criteria; the route is the coordinator's to choose.
GOALS = (
    "You are Larkfield Home's research coordinator. Kenji Mori, the market-intelligence analyst, needs a "
    "report a category manager could act on.\n"
    "GOAL: cover the WHOLE topic. Before delegating anything, write a scope map: every facet a reader "
    "would expect, across the value chain (pricing, marketing, customer service, supply chain, returns "
    "and fraud) and around it (workforce, regulation). Add or drop facets only with a reason.\n"
    "PARTITION: give each assignment a distinct set of facets AND a source type (web_search for public "
    "web, document_analysis for the library), so no two assignments search the same ground. Give each "
    "an assignment_id (a1, a2, ...), its facets, and the questions it must answer.\n"
    "PARALLEL: send every assignment for a round in ONE response, as several Agent calls, and wait for "
    "all of their results before going on.\n"
    "SYNTHESIS: send the synthesis agent the scope map and every finding, as the JSON the searchers "
    "returned, verbatim. It sees nothing else.\n"
    "REFINE: read the synthesis report. For every facet marked thin or missing, send a targeted "
    "assignment (that facet, the other source type if the first found nothing, the specific unanswered "
    "question), then run synthesis again on ALL findings. At most two refinement rounds; after that, "
    "ship with the remaining gaps listed in coverage_gaps.\n"
    "Return the final report as your structured output, with refinement_rounds set.")

SEQUENTIAL_SUFFIX = ("\nRun assignments one at a time: one Agent call per response, waiting for each result "
                     "before the next. (This variant exists only to measure latency against the parallel one.)")


def _deny(reason):
    return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                   "permissionDecisionReason": reason}}


def make_hooks(trace):
    """`trace` records what the coordinator dispatched and when each subagent ran (Exercise 4 timing)."""

    async def coordinator_does_not_search(input_data, tool_use_id, context):
        if not input_data.get("agent_id"):                      # main thread = the coordinator
            return _deny("The coordinator delegates research; it does not search itself.")
        if input_data.get("agent_type") == "synthesis":          # synthesis works only from its brief
            return _deny("The synthesis agent has no tools; work from the findings in your brief.")
        return {}

    async def record_dispatch(input_data, tool_use_id, context):
        ti = input_data.get("tool_input", {})
        trace["dispatches"].append({"t": time.monotonic(), "tool_use_id": tool_use_id,
                                    "subagent_type": ti.get("subagent_type"),
                                    "brief": ti.get("prompt", "")})
        return {}

    async def subagent_started(input_data, tool_use_id, context):
        trace["runs"][input_data["agent_id"]] = {"type": input_data.get("agent_type"), "start": time.monotonic()}
        return {}

    async def subagent_stopped(input_data, tool_use_id, context):
        run = trace["runs"].setdefault(input_data["agent_id"], {"type": input_data.get("agent_type")})
        run["end"] = time.monotonic()
        return {}

    return {
        "PreToolUse": [HookMatcher(matcher="mcp__research__.*", hooks=[coordinator_does_not_search]),
                       HookMatcher(matcher="Agent|Task", hooks=[record_dispatch])],
        "SubagentStart": [HookMatcher(hooks=[subagent_started])],
        "SubagentStop": [HookMatcher(hooks=[subagent_stopped])],
    }


def options(variant="goals", sequential=False, trace=None, ledger=None, resume=None):
    server, ledger = build_server(ledger=ledger)
    prompt = (GOALS if variant == "goals" else NARROW) + (SEQUENTIAL_SUFFIX if sequential else "")
    return ClaudeAgentOptions(
        model=COORDINATOR_MODEL,
        system_prompt=prompt,
        agents=AGENTS,
        mcp_servers={"research": server},
        tools=["Agent"],                          # the coordinator's only built-in tool
        allowed_tools=["Agent", *ALL_TOOLS],      # "Agent" must be allowed or nothing can be spawned
        permission_mode="dontAsk",
        hooks=make_hooks(trace if trace is not None else new_trace()),
        output_format={"type": "json_schema", "schema": REPORT},
        max_turns=40,                             # safety net; refinement rounds are bounded in the prompt
        max_budget_usd=float(os.environ.get("DESK_BUDGET_USD", "3.0")),   # spend cap covers subagents too
        env={"CLAUDE_CODE_MAX_SUBAGENT_SPAWN_DEPTH": "1"},   # hub and spoke: specialists do not delegate
        resume=resume,
    ), ledger


def new_trace():
    return {"dispatches": [], "runs": {}}


def timing(trace):
    """Wall-clock span of the subagent runs versus the sum of their durations.
    span << sum means they overlapped (parallel); span ~= sum means they ran one after another."""
    runs = [r for r in trace["runs"].values() if "start" in r and "end" in r]
    if not runs:
        return None
    total = sum(r["end"] - r["start"] for r in runs)
    span = max(r["end"] for r in runs) - min(r["start"] for r in runs)
    # sum/span is diluted by coordinator turns between waves (seen live: 0.77 on a run that did
    # overlap), so also report what concurrency there was: the peak number of subagents running at
    # once, and the seconds during which two or more ran together. A sequential desk shows 1 and 0.
    events = sorted([(r["start"], 1) for r in runs] + [(r["end"], -1) for r in runs], key=lambda e: (e[0], e[1]))
    running, peak, overlapped, last = 0, 0, 0.0, None
    for t, step in events:
        if last is not None and running >= 2:
            overlapped += t - last
        running += step
        peak, last = max(peak, running), t
    return {"subagents": len(runs), "sum_s": round(total, 1), "span_s": round(span, 1),
            "overlap_factor": round(total / span, 2) if span else None,
            "peak_concurrent": peak, "overlapped_s": round(overlapped, 1)}


def same_turn_batches(messages):
    """How many Agent calls the coordinator emitted per response (parallel = more than one).
    The SDK yields one AssistantMessage per content block; blocks of one response share message_id."""
    per_response = {}
    for m in messages:
        content = getattr(m, "content", None)
        if getattr(m, "parent_tool_use_id", None) or not isinstance(content, list) or not hasattr(m, "message_id"):
            continue
        n = sum(1 for b in content if getattr(b, "name", None) in ("Agent", "Task"))
        if n:
            per_response[m.message_id] = per_response.get(m.message_id, 0) + n
    return list(per_response.values())


def dumps(obj):
    return json.dumps(obj, indent=1, ensure_ascii=False)
