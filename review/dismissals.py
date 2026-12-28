"""Which detected_pattern values do developers dismiss? (Tasks 4.1 and 4.4)

Input: findings the reviewer posted, each with the developer's outcome
("accepted" or "dismissed"). Output: dismissal rate per category and per
detected_pattern, and the categories that cross the threshold, which are the
candidates to switch off while their criteria are rewritten.

The pattern level is the useful one. "documentation: 70% dismissed" says the
category is noisy; "documentation/loose_docstring: 95%, documentation/
contradicting_docstring: 10%" says which criterion to tighten.
"""

from collections import defaultdict


def dismissal_report(outcomes, threshold=0.5, min_count=5):
    by_cat, by_pat = defaultdict(lambda: [0, 0]), defaultdict(lambda: [0, 0])
    for o in outcomes:
        dismissed = o["outcome"] == "dismissed"
        for table, key in ((by_cat, o["category"]), (by_pat, (o["category"], o["detected_pattern"]))):
            table[key][0] += dismissed
            table[key][1] += 1

    def rates(table):
        return {k: {"dismissed": d, "total": n, "rate": d / n} for k, (d, n) in table.items()}

    cats = rates(by_cat)
    return {
        "categories": cats,
        "patterns": rates(by_pat),
        "disable_candidates": sorted(
            c for c, r in cats.items() if r["total"] >= min_count and r["rate"] > threshold
        ),
    }
