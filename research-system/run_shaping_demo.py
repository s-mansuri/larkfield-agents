# Lesson 4.3 demo: the same research, read two ways.
#
#   python run_shaping_demo.py                 # offline: sizes, positions, what was kept and dropped
#   CORPUS=long python run_shaping_demo.py     # the same ten findings inside 180 more (20k+ tokens)
#   LIVE=1 python run_shaping_demo.py          # also asks claude-opus-5-5 to synthesise from both inputs
#   LIVE=1 CORPUS=long RUNS=3 python run_shaping_demo.py
#
# LIVE=1 calls the real API and needs ANTHROPIC_API_KEY. It is a separate, approved step.
# DEMO_MODEL overrides the synthesis model (for example claude-haiku-5-5 for a cheap rate).
import os
import re

from report_corpus import COVERAGE_GAPS, FINDINGS, QUESTION, verbose_upstream_outputs
from shaping import (apply_budget, build_synthesis_input, estimate_tokens, naive_aggregate,
                     relative_position)

BUDGET_TOKENS = int(os.environ.get("BUDGET_TOKENS", "1000"))   # the synthesiser's slice for findings
WATCH = "3.4"          # the second market-size figure: the one a reader is most likely to lose
MODEL = os.environ.get("DEMO_MODEL", "claude-opus-5-5")

# What the answer must carry. Figures are matched with their unit so an unrelated "3.4" cannot pass.
CHECKS = {
    "F1 AED 2.9bn": re.compile(r"2\.9\s*(bn|billion)", re.I),
    "F2 AED 3.4bn": re.compile(r"3\.4\s*(bn|billion)", re.I),
    "F2 dated": re.compile(r"2026-04-02|2 April 2026|April 2,? 2026|April 2026|Apr(il)? 2026", re.I),
    "gap named": re.compile(r"Arabian Smart Living|paywall", re.I),
}


def corpus():
    if os.environ.get("CORPUS") == "long":
        from long_corpus import long_findings
        return long_findings()
    return FINDINGS


def build_inputs(findings=None):
    findings = corpus() if findings is None else findings
    before = naive_aggregate(QUESTION, verbose_upstream_outputs(findings))
    kept, dropped = apply_budget(findings, BUDGET_TOKENS)
    after = build_synthesis_input(QUESTION, kept, dropped, COVERAGE_GAPS)
    return before, after, kept, dropped


def describe(label, text, counted=None):
    size = f"{counted} tokens (count_tokens)" if counted else f"~{estimate_tokens(text)} tokens"
    print(f"{label}: {size}, "
          f"'{WATCH}' first appears at {relative_position(text, WATCH)} of the input, "
          f"publication dates present: {'2026-04-02' in text}")


def synthesise(client, text):
    resp = client.messages.create(model=MODEL, max_tokens=4000,
                                  messages=[{"role": "user", "content": text}])
    if resp.stop_reason == "max_tokens":
        raise RuntimeError("synthesis stopped early: max_tokens")
    if resp.stop_reason == "refusal":       # a result in its own right: counted, never retried here
        return None
    return "".join(b.text for b in resp.content if b.type == "text")   # read blocks by type


def check(answer):
    return {name: bool(rx.search(answer)) for name, rx in CHECKS.items()}


def main():
    before, after, kept, dropped = build_inputs()
    live = os.environ.get("LIVE") == "1"
    client = None
    counts = {}
    if live:
        import anthropic
        client = anthropic.Anthropic()
        for label, text in (("BEFORE", before), ("AFTER", after)):
            counts[label] = client.messages.count_tokens(
                model=MODEL, messages=[{"role": "user", "content": text}]).input_tokens
    describe("BEFORE (concatenated reports)", before, counts.get("BEFORE"))
    describe("AFTER  (structured, key findings first)", after, counts.get("AFTER"))
    shown = [d["id"] for d in dropped]
    print(f"kept {len(kept)} findings within a {BUDGET_TOKENS}-token budget; "
          f"dropped {shown if len(shown) <= 12 else shown[:6] + ['…'] + shown[-3:]} ({len(shown)} in all)")
    if not live:
        return
    runs = int(os.environ.get("RUNS", "1"))
    tally = {label: {**{name: 0 for name in CHECKS}, "refusal": 0} for label in ("BEFORE", "AFTER")}
    for n in range(1, runs + 1):
        for label, text in (("BEFORE", before), ("AFTER", after)):
            answer = synthesise(client, text)
            if answer is None:
                tally[label]["refusal"] += 1
                print(f"\n=== {label} synthesis, run {n} of {runs} ({MODEL}) ===\n[stop_reason] refusal, no text")
                continue
            result = check(answer)
            for name, ok in result.items():
                tally[label][name] += ok
            print(f"\n=== {label} synthesis, run {n} of {runs} ({MODEL}) ===\n{answer}")
            print(f"[check] {result}")
    print(f"\n=== tally over {runs} run(s) on {MODEL} ===")
    for label, row in tally.items():
        print(f"{label}: " + ", ".join(f"{name} {v}/{runs}" for name, v in row.items()))


if __name__ == "__main__":
    main()
