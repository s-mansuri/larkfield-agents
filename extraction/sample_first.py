"""Refine the prompt on a sample before batching 20,000 (Task 4.5, lesson 6.11).

    python -m extraction.sample_first --version v1      # the first draft
    python -m extraction.sample_first --version v2      # with normalisation rules
    MOCK=1 python -m extraction.sample_first --version v2
    MOCK=1 REPLAY=1 python -m extraction.sample_first --version v1   # the recorded live run

Takes a stratified sample (every layout represented, at least one of each), runs it
SYNCHRONOUSLY with exactly the params the batch will use, and scores it. The batch
is submitted only when the sample clears the gate. Every defect found here costs one
synchronous call; found after the batch, it costs a resubmission of every affected
document and up to another 24 hours.
"""

import argparse
import json
import pathlib
import random
from collections import defaultdict

from .batch import _client, load_docs, request_for
from .evaluate import evaluate
from .extract import ExtractionError, tool_input

GATE = 0.95


def stratified_sample(truth, size=12, seed=7):
    rng, by_layout = random.Random(seed), defaultdict(list)
    for doc_id, t in sorted(truth.items()):
        by_layout[t["layout"]].append(doc_id)
    picked = [rng.choice(ids) for ids in by_layout.values()]  # one of every layout
    rest = [d for ids in by_layout.values() for d in ids if d not in picked]
    picked += rng.sample(rest, max(0, size - len(picked)))
    return sorted(picked)


def run_sample(client, docs, truth, version, size=12):
    """Returns (report, needs_chunking). A document whose output cannot fit one
    response is a SIZE problem, not a prompt problem: it is reported separately and
    left out of the prompt-quality gate, and the batch must chunk it."""
    records, needs_chunking, picked = {}, [], stratified_sample(truth, size)
    for doc_id in picked:
        params = request_for(doc_id, docs[doc_id], version)["params"]  # identical to the batch
        try:
            records[doc_id] = dict(zip(("tool", "record"), tool_input(client.messages.create(**params),
                                                                       {"extract_invoice", "extract_credit_note"})))
        except ExtractionError as exc:
            if str(exc).startswith("max_tokens"):
                needs_chunking.append(doc_id)
            else:
                print(f"{doc_id}: {exc}")
    sample_truth = {d: truth[d] for d in picked if d not in needs_chunking}
    return evaluate(records, sample_truth), needs_chunking


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default="extraction/out/batch-100")
    ap.add_argument("--version", choices=["v1", "v2"], default="v2")
    ap.add_argument("--size", type=int, default=12)
    args = ap.parse_args(argv)
    docs = load_docs(args.dir)
    truth = json.loads((pathlib.Path(args.dir) / "truth.json").read_text())
    import recording   # RECORD=1 saves this run; MOCK=1 REPLAY=1 replays it
    name = f"6.11-sample-first-{args.version}-{pathlib.Path(args.dir).name}-n{args.size}"
    report, needs_chunking = run_sample(recording.client(name, _client), docs, truth, args.version, args.size)
    print(json.dumps(report, indent=1))
    if needs_chunking:
        print("output too large for one response, chunk these in the batch:", ", ".join(needs_chunking))
    correct = sum(v["all_correct"] for v in report["per_layout"].values())
    total = sum(v["docs"] for v in report["per_layout"].values())
    verdict = "SUBMIT the batch" if correct / total >= GATE else "REFINE the prompt first"
    print(f"sample all-fields-correct {correct}/{total} -> {verdict}")


if __name__ == "__main__":
    main()
