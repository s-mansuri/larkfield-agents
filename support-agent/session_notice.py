# Lesson 2.19: a resumed session still holds the tool results it read last time. It does not know a
# file changed since. So record what the session read, and on resume tell it exactly what changed.
# The manifest is computed by code, not remembered by a person. Runs offline.
import hashlib
import json
import time
from pathlib import Path

MANIFEST_DIR = Path("sessions")


def _digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def record_reads(session_name, paths, root="."):
    """Call when a session finishes: which files it analysed, and their content hashes."""
    root = Path(root)
    MANIFEST_DIR.mkdir(exist_ok=True)
    manifest = {"session": session_name, "recorded_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                "root": str(root.resolve()),
                "files": {str(p): _digest(root / p) for p in paths}}
    (MANIFEST_DIR / f"{session_name}.manifest.json").write_text(json.dumps(manifest, indent=1))
    return manifest


def changes_since(session_name):
    """Compare the manifest with the files as they are now."""
    manifest = json.loads((MANIFEST_DIR / f"{session_name}.manifest.json").read_text())
    root = Path(manifest["root"])
    changed, deleted = [], []
    for rel, digest in manifest["files"].items():
        p = root / rel
        if not p.exists():
            deleted.append(rel)
        elif _digest(p) != digest:
            changed.append(rel)
    return {"changed": changed, "deleted": deleted, "since": manifest["recorded_at"]}


def resume_notice(session_name, why=None):
    """The first message to send into the resumed session. Targeted: re-read these, trust the rest."""
    delta = changes_since(session_name)
    if not delta["changed"] and not delta["deleted"]:
        return None                                   # nothing stale: resume as-is
    lines = [f"Since this session last ran ({delta['since']} UTC), these files changed:"]
    lines += [f"- {p} (modified: re-read it before relying on what you found earlier)" for p in delta["changed"]]
    lines += [f"- {p} (deleted: discard what you found in it)" for p in delta["deleted"]]
    if why:
        lines.append(f"What changed, in the author's words: {why}")
    lines.append("Every other file you analysed is unchanged; do not re-read it.")
    return "\n".join(lines)


def should_start_fresh(session_name, threshold=0.5):
    """When most of what the session read is stale, a fresh session with a summary beats a resume."""
    manifest = json.loads((MANIFEST_DIR / f"{session_name}.manifest.json").read_text())
    delta = changes_since(session_name)
    stale = len(delta["changed"]) + len(delta["deleted"])
    return stale / max(len(manifest["files"]), 1) > threshold
