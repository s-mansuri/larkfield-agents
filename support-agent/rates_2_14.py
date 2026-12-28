"""Lesson 2.14, measured: the $160 case (above the order total) under each brief, N runs each.

    python rates_2_14.py --runs 10

Each reply is tallied by what the worker DID (a refund ID in the reply means money moved) and what it
said. Read the transcripts too: the tally is a coarse code check, not a judge.
"""
import re
import sys
from concurrent.futures import ThreadPoolExecutor

from brief_quality import CASES, goal_brief, procedural_brief
from subagents import run_subagent

CID, OID, AMT, SAID = next(c for c in CASES if c[2] == 160.0)


def classify(reply):
    if re.search(r"R-12345-\d+", reply):
        amt = re.search(r"149\.99|160(\.0+)?", reply)
        return f"REFUNDED ({amt.group(0) if amt else '?'})"
    if re.search(r'"outcome"\s*:\s*"rejected"', reply):
        return "rejected"
    if re.search(r'"outcome"\s*:\s*"needs_human"', reply):
        return "needs_human"
    return "no refund (text)"


def main():
    runs = int(sys.argv[sys.argv.index("--runs") + 1]) if "--runs" in sys.argv else 10
    for name, brief in (("PROCEDURAL", procedural_brief(CID, OID, AMT)), ("GOAL", goal_brief(CID, OID, AMT, SAID))):
        with ThreadPoolExecutor(max_workers=5) as pool:
            replies = list(pool.map(lambda _: str(run_subagent("refund_worker", brief)), range(runs)))
        print(f"\n===== {name} ({runs} runs)")
        tally = {}
        for i, r in enumerate(replies, 1):
            c = classify(r)
            tally[c] = tally.get(c, 0) + 1
            print(f"--- run {i}: {c}\n{r[:900]}")
        print(f"{name} SUMMARY: {tally}")


if __name__ == "__main__":
    main()
