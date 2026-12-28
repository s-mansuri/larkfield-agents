"""Lesson 4.11 demo, end to end and offline (synthetic data; no model call).

    cd larkfield-agents && python -m extraction.calibration.run_review

Each numbered block is one slide's worth of evidence. Every number comes from synthetic.py with
fixed seeds, so the run is reproducible; none of it is model output.
"""
from collections import Counter

from .calibrate import fit_thresholds, reliability_table, single_global_threshold
from .routing import build_queue, route, route_naive
from .sampling import (audit, baseline_error_rates, novel_error_patterns, simple_random_sample,
                       stratified_sample)
from .segments import (accuracy_table, document_accuracy, failing_segments, overall_field_accuracy,
                       wilson_interval)
from .synthetic import is_correct, make_production_batch, make_validation_set

REVIEW_CAPACITY = 450          # documents Reem's reviewers can check in this slice of the month
TARGET = 0.985


def pct(x):
    return f"{100 * x:.1f}%"


def unreviewed_errors(docs, decisions):
    """Wrong fields that would reach the ledger with no human seeing them."""
    errs = Counter()
    for d, dec in zip(docs, decisions):
        if dec["decision"] == "auto":
            for f in d["fields"]:
                if not is_correct(d, f):
                    errs[(d["doc_type"], f)] += 1
    return errs


def main():
    val = make_validation_set()
    acc, n = overall_field_accuracy(val)
    print(f"1. THE HEADLINE  field accuracy {pct(acc)} over {n} labelled fields "
          f"({len(val)} documents). Document accuracy (every field right): {pct(document_accuracy(val)[0])}.")

    print("\n2. BY DOCUMENT TYPE")
    for r in accuracy_table(val, "doc_type"):
        print(f"   {r['segment']:<26} n={r['n']:>6}  {pct(r['accuracy']):>6}  (95% CI {pct(r['lower'])}-{pct(r['upper'])})")

    failing, under = failing_segments(val, target=TARGET)
    print(f"\n3. BY DOCUMENT TYPE x FIELD: segments shown to be below {pct(TARGET)}")
    for r in failing:
        print(f"   {str(r['segment']):<44} n={r['n']:>4}  {pct(r['accuracy'])}")
    if under:
        print(f"   under-sampled (n<30): {[r['segment'] for r in under]}")

    print("\n4. IS THE MODEL'S CONFIDENCE TRUSTWORTHY? credit_note / total")
    for r in reliability_table(val, "credit_note", "total"):
        print(f"   stated {r['bin']}  n={r['n']:>3}  mean stated {r['mean_confidence']:.2f}  actual {pct(r['accuracy'])}")

    g = single_global_threshold(val, TARGET)
    th = fit_thresholds(val, TARGET)
    never = sorted(k for k, v in th.items() if v["threshold"] is None)
    print(f"\n5. CALIBRATED THRESHOLDS (target {pct(TARGET)} lower bound)")
    print(f"   BEFORE: one global threshold = {g}")
    print(f"   AFTER: {len(th) - len(never)} (doc_type, field) segments get their own threshold; "
          f"{len(never)} never auto-accept:")
    for k in never:
        n_lab = th[k]["labelled"]
        why = ("too few labels: even 100% correct cannot prove the target"
               if wilson_interval(n_lab, n_lab)[0] < TARGET else "accuracy too low at every threshold")
        print(f"     {str(k):<46} labelled n={n_lab:>4}  {why}")

    prod = make_production_batch()
    before = [route_naive(d, g) for d in prod]
    after = [route(d, th) for d in prod]
    for tag, label, decs in (("6a", "BEFORE (global threshold)", before),
                             ("6b", "AFTER (calibrated, segmented)", after)):
        auto = sum(x["decision"] == "auto" for x in decs)
        errs = unreviewed_errors(prod, decs)
        print(f"\n{tag}. ROUTING {label}: {auto}/{len(prod)} auto-accepted, "
              f"{sum(errs.values())} wrong fields reach the ledger unreviewed")
        for k, c in errs.most_common(4):
            print(f"     {k}: {c}")

    auto_docs, queue, overflow = build_queue(prod, th, REVIEW_CAPACITY)
    reasons = Counter(r.split(":")[0] for _, x in queue for r in x["reasons"])
    print(f"\n7. REVIEW QUEUE  {len(queue) + len(overflow)} need a human; capacity {REVIEW_CAPACITY}; "
          f"{len(overflow)} wait for the next slot (lowest money at risk first to wait)")
    print(f"   top reasons in today's queue: {reasons.most_common(5)}")

    validated_suppliers = {d["supplier"] for d in val}

    def stratum(d):
        return d["doc_type"] + ("" if d["supplier"] in validated_suppliers else " / new supplier")

    print("\n8. SAMPLING WHAT NOBODY REVIEWS")
    naive_auto = [d for d, x in zip(prod, before) if x["decision"] == "auto"]
    srs = simple_random_sample(naive_auto)
    strat, sizes = stratified_sample(naive_auto, key=stratum)
    print(f"   a) under the BEFORE routing ({len(naive_auto)} auto-accepted docs):")
    print(f"      simple random 2%: {len(srs)} docs, credit notes drawn: "
          f"{sum(d['doc_type'] == 'credit_note' for d in srs)}")
    print(f"      stratified 2%, min 20 per stratum: {len(strat)} docs, credit notes drawn: "
          f"{sum(d['doc_type'] == 'credit_note' for d in strat)}")
    rows, est = audit(strat, sizes, key=stratum)
    for r in rows:
        print(f"        {r['stratum']:<40} {r['fields_checked']:>4} fields checked, error {pct(r['error_rate'])}")
    print(f"      weighted error estimate: {pct(est)}")

    strat2, sizes2 = stratified_sample(auto_docs, key=stratum)
    print(f"   b) under the AFTER routing ({len(auto_docs)} auto-accepted docs), {len(strat2)} sampled:")
    rows2, est2 = audit(strat2, sizes2, key=stratum)
    for r in rows2:
        print(f"        {r['stratum']:<40} {r['fields_checked']:>4} fields checked, error {pct(r['error_rate'])}")
    print(f"      weighted error estimate: {pct(est2)}")
    for p in novel_error_patterns(strat2, baseline_error_rates(val)):
        print(f"      NOVEL PATTERN: {p['doc_type']} / {p['field']} from {p['group']}: "
              f"{pct(p['error_rate'])} wrong on {p['checked']} checks vs {pct(p['baseline'])} validated "
              "-> back to full review and add to the labelled set")


if __name__ == "__main__":
    main()
