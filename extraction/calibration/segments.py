"""Accuracy by segment (Task 5.5): the 97% trap and how to see through it.

An aggregate accuracy is a weighted average. A segment that is 8% of volume can fail one time in
three and still leave the aggregate near 97%. Before review is reduced, accuracy has to be shown to
hold in EVERY segment that matters: by document type, by field, and by the two together.
"""
import math
from collections import defaultdict

from .synthetic import is_correct


def wilson_interval(correct, n, z=1.96):
    """95% Wilson score interval for a proportion. Honest at small n, unlike correct/n alone."""
    if n == 0:
        return (0.0, 1.0)
    p = correct / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return (max(0.0, centre - half), min(1.0, centre + half))


def _tally(docs, key):
    t = defaultdict(lambda: [0, 0])                  # key -> [correct, total]
    for d in docs:
        for f in d["fields"]:
            k = key(d, f)
            t[k][0] += is_correct(d, f)
            t[k][1] += 1
    return t


def overall_field_accuracy(docs):
    c, n = _tally(docs, lambda d, f: "all")["all"]
    return c / n, n


def document_accuracy(docs):
    """Share of documents with EVERY field right: what a downstream payment run actually needs."""
    ok = sum(all(is_correct(d, f) for f in d["fields"]) for d in docs)
    return ok / len(docs), len(docs)


def accuracy_table(docs, by="doc_type"):
    """Rows of {segment, n, accuracy, lower, upper}. by: 'doc_type', 'field' or 'doc_type x field'."""
    keyfn = {"doc_type": lambda d, f: d["doc_type"],
             "field": lambda d, f: f,
             "doc_type x field": lambda d, f: (d["doc_type"], f)}[by]
    rows = []
    for k, (c, n) in _tally(docs, keyfn).items():
        lo, hi = wilson_interval(c, n)
        rows.append({"segment": k, "n": n, "accuracy": c / n, "lower": lo, "upper": hi})
    return sorted(rows, key=lambda r: r["accuracy"])


def failing_segments(docs, target=0.98, by="doc_type x field", min_n=30):
    """Segments whose 95% upper bound is below target: shown to fail, not just unlucky.

    Segments with fewer than `min_n` labelled items are returned separately as UNDER-SAMPLED, since
    'no evidence of failure' is not evidence of success.
    """
    rows = accuracy_table(docs, by)
    failing = [r for r in rows if r["n"] >= min_n and r["upper"] < target]
    under = [r for r in rows if r["n"] < min_n]
    return failing, under
