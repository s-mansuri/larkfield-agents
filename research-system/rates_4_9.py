"""Lesson 4.9, measured: how often does the one-prompt report invent a figure, and does the check hold?

    LIVE=1 DEMO_MODEL=claude-haiku-5-5 python rates_4_9.py --runs 20

BEFORE: the uniform prompt with every finding (write_prose on the raw findings).
AFTER:  the coordinator reconciles first; checked_prose rejects any figure no source contains,
        retries once, then refuses. Every run of both is scored by the same code check.
"""
import sys
from concurrent.futures import ThreadPoolExecutor

from report import checked_prose, reconcile, unsupported_figures, write_prose
from report_corpus import COVERAGE_GAPS, FINDINGS


def main():
    import anthropic
    runs = int(sys.argv[sys.argv.index("--runs") + 1]) if "--runs" in sys.argv else 20
    client = anthropic.Anthropic()
    reconciled = reconcile(FINDINGS)

    def before(_):
        try:
            p = write_prose(client, {"findings": FINDINGS}, COVERAGE_GAPS)
        except Exception as e:   # e.g. stop_reason=max_tokens: an outcome, recorded
            return {"text": f"STOPPED: {e}", "invented": [], "both_sizes": False, "stopped": True}
        text = p["summary"] + " " + p["drivers"]
        return {"text": p["summary"], "invented": unsupported_figures(text, FINDINGS),
                "both_sizes": "2.9" in text and "3.4" in text}

    def after(_):
        notes = []
        try:
            p = checked_prose(client, reconciled, FINDINGS, COVERAGE_GAPS, on_reject=notes.append)
        except Exception as e:   # the check refusing is an outcome, not a crash
            return {"text": f"REFUSED: {e}", "invented": [], "both_sizes": False, "notes": notes}
        text = p["summary"] + " " + p["drivers"]
        return {"text": p["summary"], "invented": unsupported_figures(text, FINDINGS),
                "both_sizes": "2.9" in text and "3.4" in text, "notes": notes}

    for name, fn in (("before", before), ("after", after)):
        with ThreadPoolExecutor(max_workers=5) as pool:
            res = list(pool.map(fn, range(runs)))
        print(f"\n===== {name.upper()} ({runs} runs)")
        for i, r in enumerate(res, 1):
            print(f"--- run {i}: invented={r['invented']} both_sizes={r['both_sizes']} {r.get('notes') or ''}")
            print(r["text"])
        print(f"{name.upper()} SUMMARY: invented a figure in {sum(1 for r in res if r['invented'])}/{runs}; "
              f"named both sizes in {sum(1 for r in res if r['both_sizes'])}/{runs}; "
              f"check rejected a first draft in {sum(1 for r in res if r.get('notes'))}/{runs}; "
              f"stopped or refused in {sum(1 for r in res if r.get('stopped') or r['text'].startswith('REFUSED'))}/{runs}")


if __name__ == "__main__":
    main()
