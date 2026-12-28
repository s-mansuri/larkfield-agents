"""Lesson 2.10, measured: how often does each design drop a concern from the six-concern message?

    python rates_2_10.py --runs 20                 # before (single loop) and after (item list + check)
    python rates_2_10.py --runs 20 --only before
    DEMO_MODEL=claude-haiku-5-5 python rates_2_10.py --runs 20 --only before
    RECORD=1 python rates_2_10.py --runs 20        # also save the run (one run at a time, so a replay matches)
    MOCK=1 REPLAY=1 python rates_2_10.py --runs 20 # replay the recorded run, no key needed

One run on today's models usually covers everything, so a single transcript proves nothing either
way. This runs each design N times and scores every reply with the SAME check in code: one keyword
test per concern. A prompt gives you a rate; the item list plus `uncovered()` is what turns a dropped
item from "the customer notices" into "the code notices".
"""
import json
import os
import re
import sys
from concurrent.futures import ThreadPoolExecutor

from multi_concern import SIX_ISSUE_MESSAGE, _load_api_key, handle

# One test per concern in SIX_ISSUE_MESSAGE. Deliberately loose: any mention counts as "addressed".
CONCERNS = {
    "refund_55501": r"55501|refund|1,?299",
    "delivery_12345": r"12345.*(deliver|track|transit|ship)|(deliver|track|transit|ship).*12345",
    "tier_gold": r"\bgold\b|\btier\b|\bsilver\b",
    "address": r"Al Barsha|address",
    "vat_invoice": r"\bVAT\b|invoice",
    "email_only": r"email[- ]only|by email|via email|won'?t (phone|call)|not (phone|call)|no (phone )?calls?|email you|over email",
}


def missed(reply):
    return [k for k, rx in CONCERNS.items() if not re.search(rx, reply or "", re.I | re.S)]


def before_once(client):
    from stop_policy import run_agent_production
    out = run_agent_production(SIX_ISSUE_MESSAGE, client, model=os.environ.get("DEMO_MODEL", "claude-sonnet-5-5"))
    reply = getattr(out, "text", out)
    return {"reply": f"[status={getattr(out, 'status', '?')}]\n{reply}", "missed": missed(reply)}


def after_once(client):
    out = handle(client, SIX_ISSUE_MESSAGE)
    return {"items": len(out["plan"]["concerns"]), "uncovered": out["missing"], "reply": out["reply"],
            "missed": missed(out["reply"])}


def main():
    import anthropic
    import recording_path  # noqa: F401  (puts larkfield-agents/ on sys.path)
    import recording
    _load_api_key()
    runs = int(sys.argv[sys.argv.index("--runs") + 1]) if "--runs" in sys.argv else 20
    only = sys.argv[sys.argv.index("--only") + 1] if "--only" in sys.argv else None
    name = f"2.10-rates-{os.environ.get('DEMO_MODEL', 'claude-sonnet-5-5')}-n{runs}" + (f"-{only}" if only else "")
    client = recording.client(name, anthropic.Anthropic)
    if recording.recording_on():
        # The AFTER design's investigators run through subagents.py's own module client. Point it at the
        # same recorder, or their calls go unrecorded and a replay cannot serve them (found 2026-10-12).
        import subagents
        subagents.client = client
    workers = 1 if recording.recording_on() else 5   # shared mock state (refund ids) must replay in order
    for name, fn in (("before", before_once), ("after", after_once)):
        if only and only != name:
            continue
        with ThreadPoolExecutor(max_workers=workers) as pool:
            results = list(pool.map(lambda _: _safe(fn, client), range(runs)))
        print(f"\n===== {name.upper()}  ({runs} runs)")
        for i, r in enumerate(results, 1):
            print(f"\n--- run {i}: missed={r.get('missed')} " + (f"items={r.get('items')} uncovered={r.get('uncovered')}" if name == "after" else ""))
            print(r.get("error") or r["reply"])
        ok = [r for r in results if "error" not in r]
        dropped = sum(1 for r in ok if r["missed"])
        print(f"\n{name.upper()} SUMMARY: {dropped}/{len(ok)} replies missed at least one concern; "
              f"errors {len(results) - len(ok)}")
        for k in CONCERNS:
            print(f"  {k:<16} missed in {sum(1 for r in ok if k in r['missed'])}/{len(ok)}")
        if name == "after":
            print(f"  decomposer item counts: {sorted(r['items'] for r in ok)}; "
                  f"runs where uncovered() flagged something: {sum(1 for r in ok if r['uncovered'])}")


def _safe(fn, client):
    try:
        return fn(client)
    except Exception as e:   # recorded, not hidden: an error is a result too
        return {"error": f"{type(e).__name__}: {e}", "missed": None}


if __name__ == "__main__":
    main()
