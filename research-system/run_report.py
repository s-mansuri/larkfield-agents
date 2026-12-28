# Lesson 4.9 demo: the uniform report (before) and the report that shows its uncertainty (after).
#
#   MOCK=1 python run_report.py   # offline; the "model" is scripted, including one bad draft
#   LIVE=1 python run_report.py   # claude-opus-5-5 writes the prose (separate, approved step)
import json
import os

from report import (checked_prose, reconcile, render_report, render_uniform, unsupported_figures,
                    write_prose)
from report_corpus import COVERAGE_GAPS, FINDINGS, QUESTION

# What an unguided synthesiser tends to do with two market sizes: split the difference.
AVERAGING_DRAFT = json.dumps({
    "summary": ("The UAE smart-home device market was worth about AED 3.15bn in 2025 and is forecast "
                "to grow around 18% a year to 2030. Adoption is broad, at 41% of Dubai households."),
    "drivers": "Developers and telecom operators are bundling devices into homes and subscriptions.",
})

GOOD_DRAFT = json.dumps({
    "summary": (
        "Estimates of the 2025 UAE smart-home device market are contested: Gulf Retail Insights "
        "(2026-02-10) puts retail sell-out at AED 2.9bn from a survey of retailers, while Meridian "
        "Consumer Tech (2026-04-02) sizes it at AED 3.4bn with a shipment model that also counts "
        "installer channels. Growth is well established: both sources forecast about 18% a year to "
        "2030 (18% and 18.4%). One survey reports 41% household adoption in Dubai (2025-11-30). One "
        "source, Arabian Smart Living Quarterly, could not be reached."),
    "drivers": (
        "Two developments are pulling demand forward. Gulf Property Daily (2026-05-18) reports that a "
        "large Dubai developer now hands over every new villa with a hub installed, and Telecom Review "
        "ME (2026-03-07) reports that two operators have launched bundled smart-home subscriptions."),
})


def get_client():
    if os.environ.get("LIVE") == "1":
        import anthropic
        return anthropic.Anthropic()
    from fake_messages import FakeClient
    return FakeClient([AVERAGING_DRAFT, AVERAGING_DRAFT, GOOD_DRAFT])


def main():
    client = get_client()
    reconciled = reconcile(FINDINGS)

    print("=== BEFORE: one prompt, one uniform list ===")
    naive = write_prose(client, {"findings": FINDINGS}, COVERAGE_GAPS)
    print(render_uniform(FINDINGS, naive))
    print(f"[check] figures in the prose that no source contains: "
          f"{unsupported_figures(naive['summary'], FINDINGS)}")

    print("\n=== AFTER: coordinator reconciles, model writes prose only, renderer formats by type ===")
    for g in reconciled["groups"]:
        print(f"  {g['status']:<17} {g['metric']} ({g['period']}): "
              f"{[v['value'] for v in g['values']]}")
    prose = checked_prose(client, reconciled, FINDINGS, COVERAGE_GAPS)
    print()
    print(render_report(QUESTION, reconciled, prose, COVERAGE_GAPS))


if __name__ == "__main__":
    main()
