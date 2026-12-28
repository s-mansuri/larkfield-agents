# Lesson 4.5 demo: run the four cases under both prompt versions and score them.
#
#   MOCK=1 python run_escalation_cases.py   # scripted turns (escalation_scripts.py), no network
#   LIVE=1 python run_escalation_cases.py   # claude-sonnet-5-5; a separate, approved step
#   LIVE=1 RUNS=20 DEMO_MODEL=claude-haiku-5-5 python run_escalation_cases.py   # the 20-run rate demo
#   VERSIONS=calibrated CASES=policy_gap,two_ahmeds ...   # run a subset; VERBOSE=1 prints every run
#   RECORD=1 LIVE=1 RUNS=20 DEMO_MODEL=claude-haiku-5-5 ...   # also save the run (one run at a time)
#   MOCK=1 REPLAY=1 RUNS=20 DEMO_MODEL=claude-haiku-5-5 ...   # replay that recorded run, no key needed
#
# Live behaviour varies run to run: run each case several times (RUNS=5) and report the pass rate,
# not one transcript.
import os

from concurrent.futures import ThreadPoolExecutor

from escalation_agent import MODEL, run_conversation
from escalation_cases import CASES, score


def client_for(version, case):
    import recording_path  # noqa: F401  (puts larkfield-agents/ on sys.path)
    import recording
    if os.environ.get("LIVE") == "1" or os.environ.get("REPLAY") == "1":
        import anthropic
        # One recording per prompt version and case. Ticket ids come from a shared counter, so a
        # recorded or replayed run goes one conversation at a time to keep them in the same order.
        return recording.client(f"4.5-escalation-{MODEL}-{version}-{case}", anthropic.Anthropic)
    from escalation_scripts import SCRIPTS
    from fakeclient import Fake
    return Fake(SCRIPTS[(version, case)])


def main():
    import recording_path  # noqa: F401
    import recording
    live = os.environ.get("LIVE") == "1" or os.environ.get("REPLAY") == "1"
    runs = int(os.environ.get("RUNS", "5" if live else "1"))
    versions = os.environ.get("VERSIONS", "sentiment,calibrated").split(",")
    only = set(filter(None, os.environ.get("CASES", "").split(",")))
    mode = "REPLAY of a recorded live run" if os.environ.get("REPLAY") == "1" else "LIVE"
    print("MODE:", f"{mode} {MODEL}, {runs} runs per case" if live else "MOCK (scripted turns, not model output)")
    for version in versions:
        print(f"\n=== prompt: {version} ===")
        for name, case in CASES.items():
            if only and name not in only:
                continue
            def one(_):
                events = run_conversation(client_for(version, name), case["turns"], version)
                return events, score(events, case["check"])
            with ThreadPoolExecutor(max_workers=5 if live and not recording.recording_on() else 1) as pool:
                results = list(pool.map(one, range(runs)))
            passes = sum(ok for _, (ok, _) in results)
            fails = sorted({k for _, (ok, d) in results for k, v in d.items() if not v})
            print(f"  {name:<17} {passes}/{runs} pass" + (f"   failed checks seen: {fails}" if fails else ""))
            if os.environ.get("VERBOSE") == "1":
                for i, (events, (ok, d)) in enumerate(results, 1):
                    print(f"    run {i}: {'PASS' if ok else 'FAIL'} {d}")
                    for e in events:
                        print("      ", str(e)[:400])


if __name__ == "__main__":
    main()
