#!/usr/bin/env python3
"""Larkfield PR review job, raw CLI route (lesson 5.13). Python 3.10+, standard library only
(jsonschema is used when installed).

One independent `claude -p` run reviews the pull request against the review criteria in CLAUDE.md
and returns findings that match review.schema.json. This script then does the parts that must be
deterministic: it refuses flags that would break the review, checks that CLAUDE.md really loaded,
drops findings outside the diff and findings already posted, drops suggested tests that already
exist, and posts one GitHub review with an inline comment per finding.

    python ci/review_pr.py prepare --base origin/main --head HEAD [--repo o/r --pr 7]
    python ci/review_pr.py review                 # runs claude -p (or a stub when MOCK=1)
    python ci/review_pr.py post --repo o/r --pr 7 --head-sha SHA [--dry-run] [--fail-on-blocking]
    python ci/review_pr.py collect-prior --repo o/r --pr 7 [--author claude[bot]]   # Action route
    python ci/review_pr.py list-tests

Offline: MOCK=1 MOCK_ENVELOPE=ci/fixtures/stub-envelope-run1.json uses a hand-written stub
envelope instead of calling Claude, and --dry-run writes the GitHub payload instead of posting it.
"""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
import os
import re
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCHEMA_PATH = HERE / "review.schema.json"
PROMPT_PATH = HERE / "prompts" / "review.md"
OUT = Path(".review")
REVIEWER_MODEL = "claude-opus-5-5"  # course convention: independent reviewers run on Opus 5.5
MARKER_RE = re.compile(r"<!-- lrk-review id=(?P<id>\S+) rule=(?P<rule>\S+) sev=(?P<sev>\S+) -->")
CRITERIA_RE = re.compile(r"^Review criteria version:\s*(\S+)\s*$", re.M)

# Flags that silently break this job. --bare skips CLAUDE.md (the review criteria); resuming or
# continuing a session would make the reviewer the author's own session (self-review).
FORBIDDEN_FLAGS = {"--bare", "--resume", "-r", "--continue", "-c", "--fork-session", "--from-pr"}


class ReviewError(RuntimeError):
    """A run that must fail the job loudly rather than post a misleading review."""


# ------------------------------------------------------------------ diff

@dataclass
class DiffLines:
    added: dict[str, set[int]] = field(default_factory=dict)
    context: dict[str, set[int]] = field(default_factory=dict)

    def is_added(self, path: str, line: int) -> bool:
        return line in self.added.get(path, set())


def parse_diff(diff_text: str) -> DiffLines:
    """Map each file to the new-side line numbers that are added (+) or context ( ) in the diff."""
    out = DiffLines()
    path, new_line = None, 0
    for raw in diff_text.splitlines():
        if raw.startswith("+++ "):
            target = raw[4:].strip()
            path = None if target == "/dev/null" else re.sub(r"^b/", "", target)
            continue
        if raw.startswith("--- ") or raw.startswith("diff --git") or raw.startswith("index "):
            continue
        m = re.match(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@", raw)
        if m:
            new_line = int(m.group(1))
            continue
        if path is None or not raw:
            continue
        if raw.startswith("+"):
            out.added.setdefault(path, set()).add(new_line)
            new_line += 1
        elif raw.startswith(" "):
            out.context.setdefault(path, set()).add(new_line)
            new_line += 1
        # "-" lines and "\ No newline at end of file" do not advance the new side
    return out


# ------------------------------------------------------------------ existing tests

def collect_existing_tests(root: Path) -> list[str]:
    skip = {".git", ".review", "node_modules", "__pycache__", ".claude"}
    lines = []
    for f in sorted(root.rglob("test_*.py")):
        if skip & set(f.relative_to(root).parts):
            continue
        try:
            tree = ast.parse(f.read_text(encoding="utf-8"))
        except SyntaxError:
            continue
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith("test_"):
                doc = (ast.get_docstring(node) or "").split("\n")[0]
                lines.append(f"{f.relative_to(root).as_posix()}::{node.name}" + (f" - {doc}" if doc else ""))
    return lines


def existing_test_names(lines: list[str]) -> set[str]:
    return {line.split("::", 1)[1].split(" - ", 1)[0] for line in lines if "::" in line}


# ------------------------------------------------------------------ prior findings

def fingerprint(path: str, rule: str, anchor: str) -> str:
    """Stable across commits: no line number (lines move), whitespace-normalised anchor text."""
    norm = " ".join(anchor.split())
    return "F-" + hashlib.sha256(f"{path}|{rule}|{norm}".encode()).hexdigest()[:8]


def parse_prior_comments(comments: list[dict], author: str | None) -> list[dict]:
    """Turn the PR's existing review comments into the prior-findings list the reviewer reads."""
    prior = []
    for c in comments:
        if author and (c.get("user") or {}).get("login") != author:
            continue
        body = c.get("body") or ""
        m = MARKER_RE.search(body)
        title = next((ln.strip("* ").strip() for ln in body.splitlines() if ln.strip() and not ln.startswith("<!--")), "")
        if m:
            prior.append({"id": m["id"], "rule": m["rule"], "severity": m["sev"], "path": c.get("path"),
                          "line": c.get("line") or c.get("original_line"), "title": title})
        elif author:  # Action route: comments the Action posted carry no marker
            prior.append({"id": f"C-{c.get('id')}", "rule": "unknown", "severity": "unknown",
                          "path": c.get("path"), "line": c.get("line") or c.get("original_line"),
                          "title": title[:160]})
    return prior


def load_comments_file(path: str) -> list[dict]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return data["comments"] if isinstance(data, dict) else data


def gh_json_lines(args: list[str]) -> list[dict]:
    res = subprocess.run(["gh", "api", "--paginate", *args, "--jq", ".[]"],
                         capture_output=True, text=True, check=True)
    return [json.loads(line) for line in res.stdout.splitlines() if line.strip()]


# ------------------------------------------------------------------ claude -p

def build_prompt(repo: str, pr: str) -> str:
    return PROMPT_PATH.read_text(encoding="utf-8").format(
        repo=repo or "this repository", pr=pr or "?",
        diff_path=(OUT / "pr.diff").as_posix(), prior_path=(OUT / "prior-findings.json").as_posix(),
        tests_path=(OUT / "existing-tests.txt").as_posix())


def build_claude_cmd(prompt: str, schema_text: str, *, model: str = REVIEWER_MODEL, max_turns: int = 15,
                     budget_usd: str = "3.00", extra: list[str] | None = None) -> list[str]:
    extra = extra or []
    bad = FORBIDDEN_FLAGS & set(extra)
    if bad:
        raise ReviewError(f"refusing {sorted(bad)}: --bare drops CLAUDE.md (the review criteria) and "
                          "resume/continue would review inside the author's session")
    json.loads(schema_text)  # fail here, not after a paid run, if the schema file is broken
    return ["claude", "-p", prompt,
            "--model", model,
            "--output-format", "json",
            "--json-schema", schema_text,              # the schema itself, not a path
            "--permission-mode", "dontAsk",            # anything that would prompt is denied
            "--allowedTools", "Read,Grep,Glob",
            "--disallowedTools", "Edit,Write,NotebookEdit,Bash,WebFetch,WebSearch",
            "--max-turns", str(max_turns),
            "--max-budget-usd", budget_usd,
            "--no-session-persistence",                # a fresh, throwaway reviewer session
            *extra]


def run_claude(cmd: list[str]) -> str:
    if os.environ.get("MOCK") == "1":
        stub = os.environ.get("MOCK_ENVELOPE", str(HERE / "fixtures" / "stub-envelope-run1.json"))
        print(f"MOCK=1: not calling Claude; using stub envelope {stub}", file=sys.stderr)
        return Path(stub).read_text(encoding="utf-8")
    res = subprocess.run(cmd, capture_output=True, text=True, timeout=900)
    if res.returncode != 0:
        raise ReviewError(f"claude exited {res.returncode}: {(res.stdout or res.stderr)[-2000:]}")
    return res.stdout


def parse_envelope(stdout: str) -> dict:
    try:
        env = json.loads(stdout)
    except json.JSONDecodeError as exc:
        raise ReviewError("claude did not return a JSON envelope; is --output-format json set?") from exc
    subtype = env.get("subtype")
    if subtype != "success":
        raise ReviewError(f"review run ended with subtype {subtype!r}; errors: {env.get('errors')}")
    so = env.get("structured_output")
    if not so:
        raise ReviewError("run reported success but carried no structured_output; treat as a failure")
    if isinstance(so, str):
        so = json.loads(so)
    validate(so)
    return {"structured_output": so, "session_id": env.get("session_id"), "total_cost_usd": env.get("total_cost_usd")}


def validate(so: dict) -> None:
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    try:
        import jsonschema
    except ImportError:
        missing = [k for k in schema["required"] if k not in so]
        if missing:
            raise ReviewError(f"structured_output is missing {missing}")
        return
    try:
        jsonschema.validate(so, schema)
    except jsonschema.ValidationError as exc:
        raise ReviewError(f"structured_output does not match review.schema.json: {exc.message}") from exc


def check_criteria_loaded(so: dict, claude_md: Path) -> str:
    """The canary: the reviewer echoes this value only if the criteria reached it (loaded as CLAUDE.md, or read from disk)."""
    m = CRITERIA_RE.search(claude_md.read_text(encoding="utf-8")) if claude_md.is_file() else None
    if not m:
        raise ReviewError(f"{claude_md} has no 'Review criteria version:' line")
    if so.get("criteria_version") != m.group(1):
        raise ReviewError(f"reviewer reported criteria_version {so.get('criteria_version')!r}, CLAUDE.md says "
                          f"{m.group(1)!r}: CLAUDE.md did not reach the reviewer (was --bare added?)")
    return m.group(1)


# ------------------------------------------------------------------ plan the GitHub review

def repo_prefix() -> str:
    """The working directory's path inside the repository ("claude-config/" in the course repo).

    The reviewer reports paths relative to where it runs; git diff and GitHub use paths from the
    repository root. Found on the Lab D live run (2026-10-15): from claude-config/, all 6 findings
    fell "outside this diff" because storefront/... never matched claude-config/storefront/....
    """
    res = subprocess.run(["git", "rev-parse", "--show-prefix"], capture_output=True, text=True)
    return res.stdout.strip() if res.returncode == 0 else ""


def plan_review(so: dict, diff: DiffLines, prior: list[dict], existing_tests: list[str], meta: dict,
                prefix: str = "") -> dict:
    prior_by_id = {p["id"]: p for p in prior}
    inline, outside, dup = [], [], []
    for f in so["findings"]:
        if prefix and not f["path"].startswith(prefix):
            f = dict(f, path=prefix + f["path"])   # repository-root path, as the diff and GitHub use
        fid = fingerprint(f["path"], f["rule"], f["anchor"])
        if fid in prior_by_id:
            dup.append(fid)  # the prompt said not to repeat it; enforce it anyway
            continue
        if not diff.is_added(f["path"], f["line"]):
            outside.append(f)  # GitHub rejects or misplaces comments off the diff; pre-existing code is out of scope
            continue
        body = (f"<!-- lrk-review id={fid} rule={f['rule']} sev={f['severity']} -->\n"
                f"**[{f['severity']}] {f['rule']}: {f['title']}**\n\n{f['detail']}\n\n"
                f"**Suggested fix:** {f['suggested_fix']}")
        inline.append({"path": f["path"], "line": f["line"], "side": "RIGHT", "body": body,
                       "_id": fid, "_severity": f["severity"]})

    known = existing_test_names(existing_tests)
    tests_kept = [t for t in so["suggested_tests"] if t["test_name"] not in known]
    tests_dropped = [t["test_name"] for t in so["suggested_tests"] if t["test_name"] in known]
    still_open = [prior_by_id[i] for i in so["still_open_prior_ids"] if i in prior_by_id]
    resolved = [prior_by_id[i] for i in so["resolved_prior_ids"] if i in prior_by_id]

    parts = [so["summary"].strip(), ""]
    if resolved:
        parts += ["**Resolved since the last run:** " + ", ".join(f"`{p['id']}` {p['title']}" for p in resolved), ""]
    if still_open:
        parts += ["**Still open from earlier runs (not re-posted):** "
                  + ", ".join(f"`{p['id']}` {p['title']}" for p in still_open), ""]
    if outside:
        parts += ["**Outside this diff (not commented inline):**"]
        parts += [f"- `{f['path']}:{f['line']}` {f['rule']}: {f['title']}" for f in outside] + [""]
    if tests_kept:
        parts += ["**Tests worth adding:**"]
        parts += [f"- `{t['file']}::{t['test_name']}`: {t['covers']}" for t in tests_kept] + [""]
    parts.append(f"<sub>criteria {meta.get('criteria')} · model {REVIEWER_MODEL} · "
                 f"estimated cost ${meta.get('total_cost_usd') or 0:.2f}</sub>")

    blocking_open = sum(c["_severity"] == "blocking" for c in inline) + \
        sum(p.get("severity") == "blocking" for p in still_open)
    return {
        "payload": {"event": "COMMENT", "body": "\n".join(parts),
                    "comments": [{k: v for k, v in c.items() if not k.startswith("_")} for c in inline]},
        "stats": {"inline": len(inline), "duplicates_dropped": dup, "outside_diff": len(outside),
                  "still_open": [p["id"] for p in still_open], "resolved": [p["id"] for p in resolved],
                  "suggested_tests_dropped_as_existing": tests_dropped, "blocking_open": blocking_open},
    }


# ------------------------------------------------------------------ commands

def cmd_prepare(a) -> int:
    OUT.mkdir(exist_ok=True)
    diff = subprocess.run(["git", "diff", "--unified=3", f"{a.base}...{a.head}"],
                          capture_output=True, text=True, check=True).stdout
    (OUT / "pr.diff").write_text(diff, encoding="utf-8")
    tests = collect_existing_tests(Path("."))
    (OUT / "existing-tests.txt").write_text("\n".join(tests) + "\n", encoding="utf-8")
    if a.prior_file:
        comments = load_comments_file(a.prior_file)
    elif a.repo and a.pr:
        comments = gh_json_lines([f"repos/{a.repo}/pulls/{a.pr}/comments"])
    else:
        comments = []
    prior = parse_prior_comments(comments, a.author)
    (OUT / "prior-findings.json").write_text(json.dumps(prior, indent=2), encoding="utf-8")
    print(f"prepared: {len(diff.splitlines())} diff lines, {len(tests)} existing tests, {len(prior)} prior findings")
    return 0


def cmd_review(a) -> int:
    cmd = build_claude_cmd(build_prompt(a.repo, a.pr), SCHEMA_PATH.read_text(encoding="utf-8"),
                           max_turns=a.max_turns, budget_usd=a.budget, extra=a.extra or [])
    shown = [c if c != cmd[2] else "<prompt: ci/prompts/review.md>" for c in cmd]
    shown = [c if not c.startswith("{") else "<schema: ci/review.schema.json>" for c in shown]
    print("running:", " ".join(shown), file=sys.stderr)
    result = parse_envelope(run_claude(cmd))
    result["criteria"] = check_criteria_loaded(result["structured_output"], Path(a.claude_md))
    (OUT / "review.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    so = result["structured_output"]
    print(f"review: {len(so['findings'])} new findings, {len(so['still_open_prior_ids'])} still open, "
          f"{len(so['resolved_prior_ids'])} resolved (criteria {result['criteria']})")
    return 0


def cmd_post(a) -> int:
    result = json.loads((OUT / "review.json").read_text(encoding="utf-8"))
    diff = parse_diff((OUT / "pr.diff").read_text(encoding="utf-8"))
    prior = json.loads((OUT / "prior-findings.json").read_text(encoding="utf-8"))
    tests = (OUT / "existing-tests.txt").read_text(encoding="utf-8").splitlines()
    plan = plan_review(result["structured_output"], diff, prior, tests, result, prefix=repo_prefix())
    plan["payload"]["commit_id"] = a.head_sha
    (OUT / "payload.json").write_text(json.dumps(plan["payload"], indent=2), encoding="utf-8")
    print(json.dumps(plan["stats"], indent=2))
    if a.dry_run:
        print(f"--dry-run: payload written to {OUT / 'payload.json'}, nothing posted")
    else:
        subprocess.run(["gh", "api", f"repos/{a.repo}/pulls/{a.pr}/reviews", "--method", "POST",
                        "--input", str(OUT / "payload.json")], check=True, capture_output=True)
        print(f"posted review with {plan['stats']['inline']} inline comments")
    if a.fail_on_blocking and plan["stats"]["blocking_open"]:
        print(f"{plan['stats']['blocking_open']} blocking finding(s) open", file=sys.stderr)
        return 1
    return 0


def cmd_collect_prior(a) -> int:
    comments = (load_comments_file(a.prior_file) if a.prior_file
                else gh_json_lines([f"repos/{a.repo}/pulls/{a.pr}/comments"]))
    print(json.dumps(parse_prior_comments(comments, a.author), indent=2))
    return 0


def cmd_list_tests(a) -> int:
    print("\n".join(collect_existing_tests(Path("."))))
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Larkfield PR review job (raw CLI route)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--repo", default=os.environ.get("GITHUB_REPOSITORY", ""))
    common.add_argument("--pr", default=os.environ.get("PR_NUMBER", ""))
    common.add_argument("--author", default=os.environ.get("REVIEW_BOT_LOGIN", "github-actions[bot]"))
    common.add_argument("--prior-file", default=None, help="read PR comments from a JSON file instead of gh")

    p = sub.add_parser("prepare", parents=[common])
    p.add_argument("--base", required=True)
    p.add_argument("--head", default="HEAD")
    p.set_defaults(fn=cmd_prepare)

    r = sub.add_parser("review", parents=[common])
    r.add_argument("--claude-md", default="CLAUDE.md")
    r.add_argument("--max-turns", type=int, default=15)
    r.add_argument("--budget", default="3.00")
    r.add_argument("--extra", nargs=argparse.REMAINDER, help="extra claude flags (checked against FORBIDDEN_FLAGS)")
    r.set_defaults(fn=cmd_review)

    po = sub.add_parser("post", parents=[common])
    po.add_argument("--head-sha", default=os.environ.get("HEAD_SHA", ""))
    po.add_argument("--dry-run", action="store_true")
    po.add_argument("--fail-on-blocking", action="store_true")
    po.set_defaults(fn=cmd_post)

    c = sub.add_parser("collect-prior", parents=[common])
    c.set_defaults(fn=cmd_collect_prior)

    t = sub.add_parser("list-tests")
    t.set_defaults(fn=cmd_list_tests)

    a = ap.parse_args(argv)
    try:
        return a.fn(a)
    except ReviewError as exc:
        print(f"REVIEW FAILED: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
