"""Score review findings against ci/sample-app/PLANTED.json (deterministic)."""

import json
import pathlib

PLANTED = pathlib.Path(__file__).resolve().parent.parent / "ci" / "sample-app" / "PLANTED.json"


def _resolve(entry, root):
    lines = (root / entry["file"]).read_text().splitlines()
    hits = [i for i, line in enumerate(lines, 1) if entry["match"] in line]
    if len(hits) != 1:
        raise ValueError(f"{entry['id']}: match resolves to {hits}, expected one line")
    return {**entry, "line": hits[0]}


def load_planted(path=PLANTED):
    data = json.loads(pathlib.Path(path).read_text())
    root = pathlib.Path(path).parent
    return {k: [_resolve(e, root) for e in data[k]] for k in ("defects", "bait", "debatable")}


def _hits(finding, entry, tolerance=1):
    return finding["file"] == entry["file"] and abs(finding["line"] - entry["line"]) <= tolerance


def score(findings, planted, disabled=frozenset()):
    """Precision and recall. A disabled category's defects leave the recall base."""
    targets = [d for d in planted["defects"] if d["category"] not in disabled]
    found, false_pos, severity_agree, debatable = set(), [], 0, 0
    for f in findings:
        # Nearest defect within tolerance; a same-category defect wins a tie, so a
        # docstring finding one line above a code defect credits the docstring defect.
        near = [d for d in targets if _hits(f, d)]
        near.sort(key=lambda d: (abs(f["line"] - d["line"]), d["category"] != f["category"]))
        match = near[0] if near else None
        if match:
            # Strict enums can come back differing only in capitalisation (structured-outputs docs).
            if match["id"] not in found and f["severity"].lower() == match["severity"]:
                severity_agree += 1
            found.add(match["id"])
        elif any(_hits(f, d) for d in planted["debatable"]):
            debatable += 1  # neither credit nor penalty
        else:
            bait = next((b["id"] for b in planted["bait"] if _hits(f, b)), None)
            false_pos.append(bait or f"{f['file']}:{f['line']}")
    scored = len(findings) - debatable
    return {
        "precision": (len(findings) - debatable - len(false_pos)) / scored if scored else 1.0,
        "recall": len(found) / len(targets) if targets else 1.0,
        "found": sorted(found),
        "missed": sorted(d["id"] for d in targets if d["id"] not in found),
        "false_positives": false_pos,
        "severity_agreement": severity_agree / len(found) if found else None,
    }
