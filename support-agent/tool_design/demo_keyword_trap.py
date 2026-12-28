"""Lesson 3.3 demo: good descriptions, one keyword rule in the system prompt, and misrouting appears.

    python -m tool_design.demo_keyword_trap            # live, Sonnet 5.5 (the support agent's model)
    RECORD=1 python -m tool_design.demo_keyword_trap
    MOCK=1 python -m tool_design.demo_keyword_trap

Run from support-agent/. Only the system prompt changes between the two runs.
"""
import os
import sys

from .harness import get_client, route_eval
from .prompt_lint import lint
from .support_tools import CASES, SYSTEM_AFTER, SYSTEM_BEFORE, TOOLS

MODEL = os.environ.get("DEMO_MODEL", "claude-sonnet-5-5")   # DEMO_MODEL=claude-haiku-5-5 for the rate runs


def main(repeats=3):
    client = get_client("3.3-keyword-trap")
    print("prompt review (BEFORE):", lint(SYSTEM_BEFORE, TOOLS))
    before = route_eval(client, label="BEFORE: keyword rule in system prompt", model=MODEL,
                        tools=TOOLS, cases=CASES, system=SYSTEM_BEFORE, repeats=repeats)
    print("prompt review (AFTER):", lint(SYSTEM_AFTER, TOOLS))
    after = route_eval(client, label="AFTER: goal-based system prompt", model=MODEL,
                       tools=TOOLS, cases=CASES, system=SYSTEM_AFTER, repeats=repeats)
    print(f"\nmisroute rate: before {before:.0%} -> after {after:.0%}")


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 3)
