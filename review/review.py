"""Run one review of a set of files and score it against the planted defects.

    python -m review.review --prompt vague
    python -m review.review --prompt criteria
    python -m review.review --prompt criteria --disable documentation
    python -m review.review --prompt criteria+examples
    MOCK=1 python -m review.review --prompt criteria     # offline rehearsal
    MOCK=1 REPLAY=1 python -m review.review --prompt vague   # the recorded live run

Run from larkfield-agents/. The reviewer is claude-opus-5-5 (course convention: reviewers
run on Opus). Forced tool_choice returns a 400 on Opus 5.5, so the call uses
tool_choice auto + a prompt naming report_findings + strict: true, and checks that a
tool_use block actually came back.
"""

import argparse
import json
import os
import pathlib

from .criteria import VAGUE_PROMPT, build_criteria
from .few_shot import render_examples
from .lint import actionable_rate, render_comment
from .schema import build_findings_tool
from .score import load_planted, score

REVIEW_MODEL = "claude-opus-5-5"
SAMPLE_APP = pathlib.Path(__file__).resolve().parent.parent / "ci" / "sample-app"


class ReviewError(RuntimeError):
    pass


def numbered(path, text):
    body = "\n".join(f"{i:>3}  {line}" for i, line in enumerate(text.splitlines(), 1))
    return f'<file path="{path}">\n{body}\n</file>'


def load_files(root=SAMPLE_APP, package="larkfield_billing"):
    files = {}
    for p in sorted((root / package).glob("*.py")):
        if p.name != "__init__.py":
            files[f"{package}/{p.name}"] = p.read_text()
    return files


def build_prompt(files, mode="criteria", disabled=frozenset()):
    if mode == "vague":
        instructions = VAGUE_PROMPT
    else:
        instructions = build_criteria(disabled)
        if mode == "criteria+examples":
            instructions += "\n\nWorked examples of the judgement and the output format:\n"
            instructions += render_examples()
    # Long input first, instructions after it (prompting best practice for long inputs).
    code = "\n\n".join(numbered(p, t) for p, t in files.items())
    return f"{code}\n\n{instructions}"


def call_review(client, prompt, tool, model=REVIEW_MODEL, max_tokens=16000):
    resp = client.messages.create(
        model=model,
        max_tokens=max_tokens,
        tools=[tool],
        tool_choice={"type": "auto"},
        messages=[{"role": "user", "content": prompt}],
    )
    if resp.stop_reason in ("max_tokens", "refusal"):
        raise ReviewError(f"review stopped early: {resp.stop_reason}")
    # Read blocks by type: the response can open with thinking or text blocks.
    calls = [b for b in resp.content if b.type == "tool_use" and b.name == tool["name"]]
    if not calls:
        raise ReviewError("reviewer answered in text without calling report_findings")
    return list(calls[0].input["findings"])


def run(client, mode="criteria", disabled=frozenset(), files=None):
    files = files or load_files()
    tool = build_findings_tool(disabled=disabled)
    findings = call_review(client, build_prompt(files, mode, disabled), tool)
    # Belt and braces: drop any disabled category even if a non-strict path let it through.
    findings = [f for f in findings if f["category"] not in disabled]
    return findings, score(findings, load_planted(), disabled=disabled)


def _client():
    if os.environ.get("MOCK") == "1":
        from .mock import MockReviewClient

        return MockReviewClient()
    import anthropic

    return anthropic.Anthropic()


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--prompt", choices=["vague", "criteria", "criteria+examples"], default="criteria")
    ap.add_argument("--disable", action="append", default=[])
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    import recording   # RECORD=1 saves this run; MOCK=1 REPLAY=1 replays it (run from larkfield-agents/)
    name = "6.2-review-" + args.prompt.replace("+", "-") + "".join(f"-no-{d}" for d in sorted(args.disable))
    findings, result = run(recording.client(name, _client), args.prompt, frozenset(args.disable))
    if args.json:
        print(json.dumps({"findings": findings, "score": result}, indent=2))
        return
    for f in findings:
        print(render_comment(f), "\n")
    print(
        f"precision {result['precision']:.2f}  recall {result['recall']:.2f}  "
        f"false positives {result['false_positives']}  actionable {actionable_rate(findings):.2f}"
    )
    print("missed:", ", ".join(result["missed"]) or "none")


if __name__ == "__main__":
    main()
