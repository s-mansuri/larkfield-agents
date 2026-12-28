#!/usr/bin/env python3
"""InstructionsLoaded hook: append one line per loaded CLAUDE.md or rule file (lessons 5.2 and 5.4).

Claude Code fires InstructionsLoaded at session start for eagerly loaded files and again when a
file loads lazily (a nested CLAUDE.md, or a rule whose `paths:` glob matched). The hook cannot
block anything; it is an observability record. Registered in .claude/settings.json.

    python3 .claude/hooks/log_instructions.py --show      # print the log as a table
    python3 .claude/hooks/log_instructions.py --clear     # start a fresh take

Fields per https://code.claude.com/docs/en/hooks (InstructionsLoaded input): file_path,
memory_type (User | Project | Local | Managed), load_reason (session_start | nested_traversal |
path_glob_match | include | compact), globs, trigger_file_path, parent_file_path.
"""

import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

KEEP = ("session_id", "memory_type", "load_reason", "file_path", "globs",
        "trigger_file_path", "parent_file_path")


def log_path() -> Path:
    root = os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd()
    return Path(root) / ".claude" / "logs" / "instructions.jsonl"


def record(event: dict, path: Path) -> dict:
    entry = {"at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}
    entry.update({k: event[k] for k in KEEP if k in event})
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry) + "\n")
    return entry


def show(path: Path) -> str:
    if not path.exists():
        return "(no instruction loads logged yet)"
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    root = os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd()
    home = str(Path.home())

    def short(p: str | None) -> str:
        if not p:
            return ""
        return p.replace(root, ".").replace(home, "~")

    lines = [f"{'time (UTC)':20} {'scope':8} {'reason':16} file  [trigger]"]
    for r in rows:
        trig = f"  [{short(r.get('trigger_file_path'))}]" if r.get("trigger_file_path") else ""
        lines.append(f"{r['at_utc']:20} {r.get('memory_type', ''):8} {r.get('load_reason', ''):16} "
                     f"{short(r.get('file_path'))}{trig}")
    return "\n".join(lines)


def main(argv: list[str]) -> int:
    path = log_path()
    if "--show" in argv:
        print(show(path))
        return 0
    if "--clear" in argv:
        path.unlink(missing_ok=True)
        return 0
    try:
        event = json.load(sys.stdin)
    except json.JSONDecodeError:
        return 0  # never disturb the session over a malformed payload
    if event.get("hook_event_name") == "InstructionsLoaded":
        record(event, path)
    return 0  # exit code is ignored for this event; print nothing


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
