"""Stratified random sampling of auto-accepted extractions (Task 5.5).

Once high-confidence output skips review, nobody looks at it, so its error rate is unknown and a new
failure mode (a supplier changes template) goes unseen. A small random sample keeps measuring it.
Sampling is STRATIFIED by document type with a minimum per stratum, because a simple random sample
of 3,000 documents at 2% would draw about five credit notes: too few to see anything.
"""
import random
from collections import defaultdict

from .segments import wilson_interval
from .synthetic import is_correct


def stratified_sample(docs, rate=0.02, min_per_stratum=20, seed=3, key=lambda d: d["doc_type"]):
    rng = random.Random(seed)
    strata = defaultdict(list)
    for d in docs:
        strata[key(d)].append(d)
    sample = []
    for k in sorted(strata):
        items = strata[k]
        n = min(len(items), max(min_per_stratum, round(rate * len(items))))
        sample.extend(rng.sample(items, n))
    return sample, {k: len(v) for k, v in strata.items()}


def simple_random_sample(docs, rate=0.02, seed=3):
    """The BEFORE: same budget, no strata."""
    rng = random.Random(seed)
    return rng.sample(docs, round(rate * len(docs)))


def audit(sample, population_sizes, key=lambda d: d["doc_type"]):
    """Play the reviewer on the sample: per-stratum field error rate and a weighted overall estimate.

    In production the 'truth' comes from the reviewer's corrections, not from the record.
    """
    by = defaultdict(lambda: [0, 0])
    for d in sample:
        for f in d["fields"]:
            by[key(d)][0] += not is_correct(d, f)
            by[key(d)][1] += 1
    total_pop = sum(population_sizes.values())
    rows, weighted = [], 0.0
    for k, (errors, n) in sorted(by.items()):
        lo, hi = wilson_interval(errors, n)
        rate = errors / n
        weighted += rate * population_sizes[k] / total_pop
        rows.append({"stratum": k, "fields_checked": n, "errors": errors, "error_rate": rate,
                     "upper": hi})
    return rows, weighted


def baseline_error_rates(validation_docs):
    """Validated field error rate per (doc_type, field): what 'normal' looks like."""
    by = defaultdict(lambda: [0, 0])
    for d in validation_docs:
        for f in d["fields"]:
            by[(d["doc_type"], f)][0] += not is_correct(d, f)
            by[(d["doc_type"], f)][1] += 1
    return {k: e / n for k, (e, n) in by.items()}


def novel_error_patterns(sample, baseline, group=lambda d: d["supplier"], factor=3.0, min_n=15,
                         floor=0.02):
    """(doc_type, field, group) cells in the sample erring far above their validated baseline.

    `floor` stops a segment with a near-zero baseline from flagging on a single error.
    """
    by = defaultdict(lambda: [0, 0])
    for d in sample:
        for f in d["fields"]:
            k = (d["doc_type"], f, group(d))
            by[k][0] += not is_correct(d, f)
            by[k][1] += 1
    out = []
    for (doc_type, f, g), (e, n) in by.items():
        base = baseline.get((doc_type, f), 0.0)
        if n >= min_n and e / n > max(factor * base, floor) and e >= 3:
            out.append({"doc_type": doc_type, "field": f, "group": g, "checked": n,
                        "error_rate": e / n, "baseline": base})
    return sorted(out, key=lambda r: r["error_rate"], reverse=True)
