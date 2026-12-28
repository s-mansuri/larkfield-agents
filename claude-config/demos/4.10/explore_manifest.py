"""Lesson 4.10: exploring a large codebase in phases, with crash recovery (Tasks 5.4 and 1.7).

The coordinator is plain Python. Each question goes to a fresh, read-only worker agent (Agent SDK
query() with Read/Grep/Glob), so verbose discovery stays in the worker's context and only a short
structured finding comes back. Four mechanisms from Task 5.4, each in one function:

  - state export:      every worker's result is written to .exploration/agents/<id>.json
  - manifest:          .exploration/manifest.json says which phase and question is done
  - resume:            a restarted run loads the manifest and skips finished work
  - phase summary:     findings from one phase are summarised and injected into the next phase's prompts
  - scratchpad:        .exploration/SCRATCHPAD.md is rebuilt from findings so a person, or the
                       interactive session, can re-read facts instead of relying on memory
  - changed files:     findings that cite a file changed since the commit they were made on are
                       marked stale and re-asked, instead of re-exploring everything

    python explore_manifest.py --repo /path/to/large/repo            # MOCK worker (no model calls)
    LIVE=1 python explore_manifest.py --repo /path/to/large/repo     # Agent SDK workers (approved step)
"""
import argparse
import json
import os
import subprocess
from datetime import datetime, timezone

STATE_DIR = ".exploration"

PHASES = [
    {"name": "map", "questions": [
        {"id": "map-tests", "q": "Find all test files that exercise refunds or payments. List paths only, grouped by directory."},
        {"id": "map-entry", "q": "Find the public entry points (API mutations, views or commands) that start a refund."},
    ]},
    {"name": "trace", "questions": [
        {"id": "trace-refund", "q": "Trace the refund flow from its entry point to the call that moves money. Name each class and function in order."},
        {"id": "trace-totals", "q": "Where is the refundable amount calculated, and which order fields does it read?"},
    ]},
    {"name": "plan", "questions": [
        {"id": "plan-risk", "q": "Given the traced flow, which three files would a change to partial-refund rules touch, and which tests cover them?"},
    ]},
]

FINDING_FORMAT = (
    "Finish with ONLY a JSON object: {\"answer\": str, \"key_files\": [{\"path\": str, \"symbol\": str, "
    "\"role\": str}], \"open_questions\": [str]}. Cite real paths and symbols you opened; if you did not "
    "find something, say so in open_questions rather than describing what such code typically looks like."
)


def _now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _path(root, *parts):
    return os.path.join(root, STATE_DIR, *parts)


def _write_json(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(data, f, indent=2)
    os.replace(tmp, path)                       # atomic: a crash never leaves half a manifest


def git_head(repo):
    try:
        return subprocess.run(["git", "-C", repo, "rev-parse", "HEAD"], capture_output=True,
                              text=True, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return None


def changed_since(repo, commit):
    if not commit:
        return set()
    try:
        out = subprocess.run(["git", "-C", repo, "diff", "--name-only", commit, "HEAD"],
                             capture_output=True, text=True, check=True).stdout
        return {line.strip() for line in out.splitlines() if line.strip()}
    except (OSError, subprocess.CalledProcessError):
        return set()


# ---------------------------------------------------------------------------------------------
# Manifest
# ---------------------------------------------------------------------------------------------
def load_manifest(root):
    p = _path(root, "manifest.json")
    if not os.path.exists(p):
        return {"created": _now(), "phases": {}, "summaries": {}}
    with open(p) as f:
        return json.load(f)


def save_manifest(root, manifest):
    manifest["updated"] = _now()
    _write_json(_path(root, "manifest.json"), manifest)


def load_finding(root, qid):
    p = _path(root, "agents", f"{qid}.json")
    if not os.path.exists(p):
        return None
    with open(p) as f:
        return json.load(f)


# ---------------------------------------------------------------------------------------------
# Phase summary and scratchpad
# ---------------------------------------------------------------------------------------------
def summarise_phase(findings, max_files=8):
    """A short, structured recap of one phase: what the NEXT phase's workers are told up front."""
    lines = []
    for fd in findings:
        lines.append(f"- {fd['question_id']}: {fd['answer'].strip()[:300]}")
    files = []
    for fd in findings:
        for k in fd.get("key_files", []):
            ref = f"{k['path']}::{k.get('symbol', '')} ({k.get('role', '')})"
            if ref not in files:
                files.append(ref)
    if files:
        lines.append("Key files: " + "; ".join(files[:max_files]))
    open_q = [q for fd in findings for q in fd.get("open_questions", [])]
    if open_q:
        lines.append("Still open: " + "; ".join(open_q))
    return "\n".join(lines)


def build_prompt(question, manifest, phase_name):
    """Worker prompt = prior phase summaries (from the manifest) + the question + output format."""
    prior = [f"## Phase '{p}' findings\n{s}" for p, s in manifest["summaries"].items() if p != phase_name]
    context = ("Earlier phases already established the following. Build on it; do not re-explore it.\n\n"
               + "\n\n".join(prior) + "\n\n") if prior else ""
    return f"{context}Question: {question}\n\n{FINDING_FORMAT}"


def render_scratchpad(root, manifest):
    out = ["# Exploration scratchpad", "",
           "Rebuilt from .exploration/ after every finding. Re-read this before answering a question "
           "about the codebase; do not answer from memory of earlier turns.", ""]
    for phase in PHASES:
        out.append(f"## {phase['name']}")
        for q in phase["questions"]:
            fd = load_finding(root, q["id"])
            if not fd:
                out.append(f"- [ ] {q['id']}: not yet answered")
                continue
            mark = "stale, re-asking" if fd.get("stale") else fd["status"]
            out.append(f"- [{'x' if fd['status'] == 'done' and not fd.get('stale') else ' '}] "
                       f"{q['id']} ({mark}, commit {str(fd.get('commit'))[:8]}): {fd.get('answer', '')[:200]}")
            for k in fd.get("key_files", []):
                out.append(f"    - `{k['path']}` {k.get('symbol', '')}: {k.get('role', '')}")
        out.append("")
    with open(_path(root, "SCRATCHPAD.md"), "w") as f:
        f.write("\n".join(out))


# ---------------------------------------------------------------------------------------------
# The run
# ---------------------------------------------------------------------------------------------
def mark_stale(root, repo):
    """Flag findings that cite files changed since the commit they were made on."""
    stale = []
    for phase in PHASES:
        for q in phase["questions"]:
            fd = load_finding(root, q["id"])
            if not fd or fd.get("status") != "done":
                continue
            touched = changed_since(repo, fd.get("commit")) & {k["path"] for k in fd.get("key_files", [])}
            if touched:
                fd["stale"] = sorted(touched)
                _write_json(_path(root, "agents", f"{q['id']}.json"), fd)
                stale.append(q["id"])
    return stale


def run(repo, worker, root=None, log=print):
    """Run every phase; resume from the manifest; return the number of worker calls made."""
    root = root or repo
    manifest = load_manifest(root)
    stale = mark_stale(root, repo)
    if stale:
        log(f"[resume] re-asking {stale}: files they cite changed since they were answered")
    calls = 0
    for phase in PHASES:
        name = phase["name"]
        manifest["phases"].setdefault(name, {"status": "pending"})
        done_here = []
        for q in phase["questions"]:
            fd = load_finding(root, q["id"])
            if fd and fd["status"] == "done" and not fd.get("stale"):
                log(f"[resume] {q['id']}: done earlier, skipped")
                done_here.append(fd)
                continue
            extra = ""
            if fd and fd.get("stale"):
                extra = ("\n\nYour earlier answer is out of date because these files changed: "
                         + ", ".join(fd["stale"]) + ". Re-check only what depends on them.")
            _write_json(_path(root, "agents", f"{q['id']}.json"),
                        {"question_id": q["id"], "status": "running", "started": _now()})
            save_manifest(root, manifest)
            result = worker(build_prompt(q["q"], manifest, name) + extra, repo)
            calls += 1
            finding = {"question_id": q["id"], "status": "done", "finished": _now(),
                       "commit": git_head(repo), **result}
            _write_json(_path(root, "agents", f"{q['id']}.json"), finding)
            done_here.append(finding)
            render_scratchpad(root, manifest)
            log(f"[done] {q['id']}")
        manifest["summaries"][name] = summarise_phase(done_here)       # summary BEFORE next phase
        manifest["phases"][name]["status"] = "done"
        save_manifest(root, manifest)
    render_scratchpad(root, manifest)
    return calls


# ---------------------------------------------------------------------------------------------
# Workers
# ---------------------------------------------------------------------------------------------
def parse_finding(text):
    """Pull the JSON object out of a worker's final message; keep the text if it is not JSON."""
    start, end = text.find("{"), text.rfind("}")
    if start >= 0 and end > start:
        try:
            data = json.loads(text[start:end + 1])
            if isinstance(data, dict) and "answer" in data:
                data.setdefault("key_files", [])
                data.setdefault("open_questions", [])
                return data
        except json.JSONDecodeError:
            pass
    return {"answer": text.strip(), "key_files": [], "open_questions": ["worker did not return JSON"]}


def mock_worker(prompt, repo):
    """No model: returns a canned finding so the manifest and resume logic can be shown offline."""
    q = prompt.split("Question: ", 1)[1].split("\n", 1)[0]
    return {"answer": f"(mock) {q}", "key_files": [{"path": "README.md", "symbol": "", "role": "mock"}],
            "open_questions": []}


def sdk_worker(prompt, repo):
    """A fresh read-only agent per question (the exam's 'spawn a subagent for a specific question')."""
    import asyncio

    from claude_agent_sdk import ClaudeAgentOptions, ResultMessage, query

    async def go():
        options = ClaudeAgentOptions(
            model="claude-sonnet-5-5",
            cwd=repo,
            tools=["Read", "Grep", "Glob"],          # read-only by construction
            allowed_tools=["Read", "Grep", "Glob"],
            permission_mode="dontAsk",
            max_turns=40,                            # safety net, not the stopping rule
            system_prompt=("You are a codebase investigator. Answer one question about this repository "
                           "using Read, Grep and Glob. Be specific: real paths, real symbols."),
        )
        final = ""
        async for message in query(prompt=prompt, options=options):
            if isinstance(message, ResultMessage):
                final = message.result or ""
        return final

    return parse_finding(asyncio.run(go()))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", required=True)
    args = ap.parse_args()
    worker = sdk_worker if os.environ.get("LIVE") == "1" else mock_worker
    n = run(os.path.abspath(args.repo), worker)
    print(f"{n} worker call(s) this run; see {os.path.join(args.repo, STATE_DIR, 'SCRATCHPAD.md')}")


if __name__ == "__main__":
    main()
