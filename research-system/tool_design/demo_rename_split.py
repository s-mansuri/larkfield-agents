"""Lesson 3.2 demo: the same six requests through v1 (overlapping, overloaded) and v2 (renamed, split).

    python -m tool_design.demo_rename_split            # live, Sonnet 5.5 (the subagent's model)
    RECORD=1 python -m tool_design.demo_rename_split   # live, and save the run for MOCK=1 replay
    MOCK=1 python -m tool_design.demo_rename_split     # replay a recorded run, no key needed

Run from research-system/.
"""
import os
import sys

from .harness import get_client, route_eval
from .research_tools import CASES, SYSTEM, V1_TOOLS, V2_TOOLS

MODEL = os.environ.get("DEMO_MODEL", "claude-sonnet-5-5")   # DEMO_MODEL=claude-haiku-5-5 for the rate runs


def main(repeats=3):
    client = get_client("3.2-rename-split")
    v1 = [{"id": c["id"], "query": c["query"], "expect": c["expect_v1"]} for c in CASES]
    v2 = [{"id": c["id"], "query": c["query"], "expect": c["expect_v2"]} for c in CASES]
    before = route_eval(client, label="BEFORE: analyze_content + analyze_document", model=MODEL,
                        tools=V1_TOOLS, cases=v1, system=SYSTEM, repeats=repeats)
    after = route_eval(client, label="AFTER: renamed + split (4 tools)", model=MODEL,
                       tools=V2_TOOLS, cases=v2, system=SYSTEM, repeats=repeats)
    print(f"\nmisroute rate: before {before:.0%} -> after {after:.0%}")


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 3)
