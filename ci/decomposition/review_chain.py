# Lesson 2.17: reviewing a 14-file PR. One pass over everything (the "before") versus a chain:
# a focused pass per file, then a separate integration pass over how the files fit together.
#
# Exam answer for structured output is tool_use + a JSON schema. This file uses native structured
# outputs (output_config.format), the current platform's way to get schema-valid JSON on Sonnet 5.5
# and Opus 5.5, where forced tool_choice is rejected. See the platform note in the lesson.
import ast
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

def _load_api_key():
    """Set ANTHROPIC_API_KEY, and nothing else, from larkfield-agents/.env if it is not already set.

    Never a bare load_dotenv(): that walks up the tree and loads every variable in any parent .env.
    MOCK=1 runs need no key, so this does nothing for them.
    """
    import os
    from pathlib import Path
    if os.environ.get("MOCK") == "1" or os.environ.get("ANTHROPIC_API_KEY"):
        return
    root = next((d for d in Path(__file__).resolve().parents if (d / "requirements.txt").is_file()), None)
    env = root / ".env" if root else None
    if env and env.is_file():
        for line in env.read_text().splitlines():
            if line.startswith("ANTHROPIC_API_KEY="):
                os.environ["ANTHROPIC_API_KEY"] = line.split("=", 1)[1].strip().strip("'\"")
                return


FILE_MODEL = "claude-sonnet-5-5"          # a worker that reasons about one file
INTEGRATION_MODEL = "claude-opus-5-5"     # the cross-file reviewer

FINDING = {"type": "object", "additionalProperties": False,
           "properties": {"file": {"type": "string"}, "line": {"type": "integer"},
                          "rule": {"type": "string"}, "severity": {"type": "string", "enum": ["high", "medium", "low"]},
                          "message": {"type": "string"}},
           "required": ["file", "line", "rule", "severity", "message"]}

FILE_SCHEMA = {"type": "object", "additionalProperties": False,
               "properties": {"findings": {"type": "array", "items": FINDING},
                              "interface": {"type": "object", "additionalProperties": False,
                                            "properties": {"provides": {"type": "array", "items": {"type": "string"}},
                                                           "assumes": {"type": "array", "items": {"type": "string"}}},
                                            "required": ["provides", "assumes"]}},
               "required": ["findings", "interface"]}

FINDINGS_SCHEMA = {"type": "object", "additionalProperties": False,
                   "properties": {"findings": {"type": "array", "items": FINDING}}, "required": ["findings"]}

RULES = ("Report real defects only: wrong results, crashes, data loss, security or privacy exposure, "
         "a policy limit not enforced. Do not report style. Give the 1-based line of the defect.")


def load_pr(root):
    root = Path(root)
    return {str(p.relative_to(root)): p.read_text() for p in sorted(root.rglob("*.py"))}


def numbered(text):
    return "\n".join(f"{i:>3}| {line}" for i, line in enumerate(text.splitlines(), 1))


def _json_call(client, model, system, user, schema, max_tokens=4096):
    r = client.messages.create(model=model, max_tokens=max_tokens, system=system,
                               output_config={"format": {"type": "json_schema", "schema": schema}},
                               messages=[{"role": "user", "content": user}])
    if r.stop_reason != "end_turn":
        raise RuntimeError(f"{model} stopped with {r.stop_reason}")
    return json.loads("".join(b.text for b in r.content if b.type == "text"))


def single_pass_review(client, files):
    """Before: every file in one prompt, one answer."""
    blob = "\n\n".join(f"=== {path}\n{numbered(text)}" for path, text in files.items())
    out = _json_call(client, FILE_MODEL, "You review pull requests for Larkfield Home. " + RULES,
                     f"Review this {len(files)}-file pull request.\n\n{blob}", FINDINGS_SCHEMA, 8192)
    return out["findings"]


def interface_map(files):
    """Deterministic facts for the integration pass: each function's signature, and each call
    to a function defined in another file of the PR, with the arguments as written."""
    defs, calls = {}, []
    for path, text in files.items():
        for node in ast.walk(ast.parse(text)):
            if isinstance(node, ast.FunctionDef):
                defs[node.name] = {"file": path, "line": node.lineno,
                                   "params": [a.arg for a in node.args.args],
                                   "returns": ast.unparse(node.returns) if node.returns else None}
    for path, text in files.items():
        for node in ast.walk(ast.parse(text)):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                target = defs.get(node.func.id)
                if target and target["file"] != path:
                    calls.append({"caller": path, "line": node.lineno, "callee": node.func.id,
                                  "defined_in": target["file"], "params": target["params"],
                                  "args": [ast.unparse(a) for a in node.args],
                                  "kwargs": {k.arg: ast.unparse(k.value) for k in node.keywords}})
    return {"definitions": defs, "cross_file_calls": calls}


def per_file_pass(client, path, text):
    """One file, full attention. Also returns what the file provides and assumes, for the next pass."""
    out = _json_call(client, FILE_MODEL,
                     "You review ONE file of a pull request for Larkfield Home. " + RULES +
                     " Then list what this file provides to other files (names, units, return types) "
                     "and what it assumes about them.",
                     f"File: {path}\n{numbered(text)}", FILE_SCHEMA)
    for f in out["findings"]:
        f["file"] = path                    # the pass only ever saw this file
    return out


def integration_pass(client, files, per_file):
    """The second link: only cross-file questions, with every file's interface in view."""
    summaries = {path: res["interface"] for path, res in per_file.items()}
    user = ("Per-file interface summaries:\n" + json.dumps(summaries, indent=1) +
            "\n\nCall graph across files (from the AST):\n" + json.dumps(interface_map(files), indent=1) +
            "\n\nFind defects that exist only BETWEEN files: argument order, units, keys, return types, "
            "a check one file expects another to have done. Do not repeat single-file issues.")
    return _json_call(client, INTEGRATION_MODEL, "You review how the files of one pull request fit together. " + RULES,
                      user, FINDINGS_SCHEMA)["findings"]


def chained_review(client, files, workers=8):
    """After: per-file passes in parallel, then one integration pass."""
    with ThreadPoolExecutor(max_workers=workers) as pool:
        results = dict(zip(files, pool.map(lambda p: per_file_pass(client, p, files[p]), files)))
    local = [f for r in results.values() for f in r["findings"]]
    cross = integration_pass(client, files, results)
    return local, cross


def score(findings, planted):
    """Which planted bugs did a review catch? A finding counts if it names the bug's file and
    lands within two lines of a planted line. Consistency pairs need BOTH files flagged."""
    def hit(file, lines):
        return any(f["file"] == file and any(abs(f["line"] - ln) <= 2 for ln in lines) for f in findings)
    caught = {b["id"] for b in planted["local"] if hit(b["file"], b["lines"])}
    caught |= {b["id"] for b in planted["cross_file"] if any(hit(fl, lns) for fl, lns in b["lines"].items())}
    split = {}
    for pair in planted["consistency"]:
        flagged = [fl for fl, lns in pair["files"].items() if hit(fl, lns)]
        split[pair["id"]] = "both" if len(flagged) == len(pair["files"]) else ("one" if flagged else "neither")
        if split[pair["id"]] == "both":
            caught.add(pair["id"])
    total = len(planted["local"]) + len(planted["cross_file"]) + len(planted["consistency"])
    return {"caught": sorted(caught), "recall": f"{len(caught)}/{total}", "consistency": split}


if __name__ == "__main__":
    import sys

    here = Path(__file__).parent
    files = load_pr(here / "fixtures" / "pr-214")
    planted = json.loads((here / "fixtures" / "PLANTED-pr-214.json").read_text())
    if "--map" in sys.argv:                       # offline: show what the integration pass is given
        print(json.dumps(interface_map(files)["cross_file_calls"], indent=1))
        sys.exit()
    import anthropic
    _load_api_key()
    client = anthropic.Anthropic()
    def show(label, fs):
        from collections import Counter
        print(f"--- {label}: {len(fs)} findings; per file: {dict(sorted(Counter(f['file'] for f in fs).items()))}")
        for f in sorted(fs, key=lambda f: (f["file"], f["line"])):
            print(f"    {f['file']}:{f['line']} [{f.get('severity')}] {f.get('rule')}: {f.get('message', '')[:110]}")
    single = single_pass_review(client, files)
    show("single pass", single)
    print("SINGLE PASS:", score(single, planted))
    local, cross = chained_review(client, files)
    show("per-file passes", local)
    show("integration pass", cross)
    print("PER-FILE ONLY:", score(local, planted))
    print("CHAINED:", score(local + cross, planted))
