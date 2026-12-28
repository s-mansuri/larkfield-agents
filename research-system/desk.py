# Run Kenji's research desk.
#   python desk.py --variant narrow            # the planted "before"
#   python desk.py --variant goals             # the "after"
#   python desk.py --variant goals --sequential   # same desk, one subagent at a time (latency baseline)
#   MOCK=1 python desk.py                      # no model: runs simulate.py
import argparse
import asyncio
import os

TOPIC = "How is AI changing home-and-electronics retail in the GCC, and what should Larkfield Home do about it?"
BACKSTOP_ROUNDS = 1   # code-level refinement if the model ships gaps while rounds remain


async def run_once(prompt, variant, sequential, trace, ledger, resume=None):
    from claude_agent_sdk import ResultMessage, query
    from coordinator import options
    opts, ledger = options(variant, sequential, trace, ledger, resume)
    messages, result = [], None
    try:
        async for m in query(prompt=prompt, options=opts):
            messages.append(m)
            if isinstance(m, ResultMessage):
                result = m
    except Exception as error:      # query() raises after yielding an error result
        print(f"[desk] run ended with an error: {error}")
    return messages, result, ledger


async def run_desk(variant="goals", sequential=False, topic=TOPIC):
    from coordinator import dumps, new_trace, same_turn_batches, timing
    from findings import thin_or_missing, unattributed_claims
    trace, ledger = new_trace(), []
    messages, result, ledger = await run_once(topic, variant, sequential, trace, ledger)
    report = result.structured_output if result else None

    for _ in range(BACKSTOP_ROUNDS):
        # The prompt asks for refinement; this makes sure a gap is never shipped silently by accident.
        if variant != "goals" or not report or not thin_or_missing(report) or report.get("refinement_rounds", 0) >= 2:
            break
        gaps = thin_or_missing(report)
        print(f"[desk] backstop: report still marks {gaps} thin or missing; resuming the coordinator")
        more, result, ledger = await run_once(
            f"Your report marks these facets thin or missing: {gaps}. Run one targeted refinement round for "
            f"them, re-run synthesis on all findings, and return the updated report.",
            variant, sequential, trace, ledger, resume=result.session_id)
        messages += more
        report = result.structured_output if result else report

    print("\n=== DISPATCHES (what the coordinator briefed) ===")
    for d in trace["dispatches"]:
        print(f"- {d['subagent_type']}: {d['brief'][:160]!r}")
    print("Agent calls per coordinator response:", same_turn_batches(messages))
    print("Subagent timing:", timing(trace))
    print("Accepted submissions:", [(s["assignment_id"], len(s["findings"])) for s in ledger])
    if report:
        print("\n=== REPORT ===\n" + dumps(report))
        print("Unattributed claims:", unattributed_claims(report) or "none")
        print("Thin or missing facets:", thin_or_missing(report) or "none")
    if result:
        print(f"\n[{result.subtype}] turns={result.num_turns} cost=${result.total_cost_usd} session={result.session_id}")
    return report


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--variant", choices=["narrow", "goals"], default="goals")
    ap.add_argument("--sequential", action="store_true")
    args = ap.parse_args()
    if os.environ.get("MOCK") == "1":
        import runpy
        runpy.run_path(os.path.join(os.path.dirname(__file__), "simulate.py"), run_name="__main__")
    else:
        asyncio.run(run_desk(args.variant, args.sequential))
