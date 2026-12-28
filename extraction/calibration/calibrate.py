"""Field-level confidence, calibrated on the labelled validation set (Task 5.5).

The model's raw confidence is a score, not a probability: 0.95 does not mean "right 95% of the time".
Calibration measures what each score actually delivers on labelled data, per segment, and sets the
auto-accept threshold where the measured accuracy (its lower confidence bound, not the point
estimate) clears the target. A segment where no threshold clears the target never auto-accepts.

This is what separates the 5.5 answer (model confidence, calibrated) from the 5.2 distractor
(self-reported confidence used as-is).
"""
from collections import defaultdict

from .segments import wilson_interval
from .synthetic import is_correct

BINS = [0.0, 0.5, 0.7, 0.8, 0.9, 0.95, 0.98, 1.001]


def _items(docs, doc_type=None, field=None):
    for d in docs:
        if doc_type and d["doc_type"] != doc_type:
            continue
        for f, v in d["fields"].items():
            if field and f != field:
                continue
            yield v["confidence"], is_correct(d, f)


def reliability_table(docs, doc_type=None, field=None):
    """Per confidence bin: how many items, mean stated confidence, measured accuracy."""
    bins = defaultdict(lambda: [0, 0.0, 0])           # bin -> [n, sum_conf, correct]
    for conf, ok in _items(docs, doc_type, field):
        for lo, hi in zip(BINS, BINS[1:]):
            if lo <= conf < hi:
                b = bins[(lo, hi)]
                b[0] += 1
                b[1] += conf
                b[2] += ok
                break
    rows = []
    for (lo, hi), (n, s, c) in sorted(bins.items()):
        rows.append({"bin": f"{lo:.2f}-{min(hi, 1.0):.2f}", "n": n, "mean_confidence": s / n,
                     "accuracy": c / n})
    return rows


def expected_calibration_error(docs, doc_type=None, field=None):
    rows = reliability_table(docs, doc_type, field)
    total = sum(r["n"] for r in rows)
    return sum(r["n"] / total * abs(r["mean_confidence"] - r["accuracy"]) for r in rows) if total else 0.0


def fit_threshold(pairs, target=0.985, min_support=50):
    """Lowest confidence t such that items with confidence >= t have Wilson lower bound >= target.

    Returns (threshold, support, lower_bound), or (None, ...) when no threshold qualifies.
    """
    pairs = sorted(pairs, key=lambda p: p[0], reverse=True)
    best, correct = None, 0
    for i, (conf, ok) in enumerate(pairs, start=1):
        correct += ok
        if i < len(pairs) and pairs[i][0] == conf:
            continue                    # a threshold admits EVERY item at this confidence: finish the tie
        lo, _ = wilson_interval(correct, i)
        if i >= min_support and lo >= target:
            best = (conf, i, lo)
    return best or (None, len(pairs), None)


def fit_thresholds(docs, target=0.985, min_support=50):
    """One threshold per (doc_type, field). None means: always send this field to a human."""
    by_seg = defaultdict(list)
    for d in docs:
        for f, v in d["fields"].items():
            by_seg[(d["doc_type"], f)].append((v["confidence"], is_correct(d, f)))
    out = {}
    for seg, pairs in by_seg.items():
        t, support, lo = fit_threshold(pairs, target, min_support)
        out[seg] = {"threshold": t, "support": support, "lower_bound": lo, "labelled": len(pairs)}
    return out


def single_global_threshold(docs, target=0.985, min_support=50):
    """The BEFORE: one threshold for every field of every document type."""
    return fit_threshold(list(_items(docs)), target, min_support)[0]
