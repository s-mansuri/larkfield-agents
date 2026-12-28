#!/usr/bin/env python3
"""Predict which instruction files Claude Code loads for a launch directory (lessons 5.2 and 5.4).

This is a MODEL of the documented loading rules, written so the course can show the answer
before and after a fix without a live session. It is not Claude Code. The live check is still
`/context` (Memory files), `/memory`, the "Loaded ..." line in the terminal, and the
InstructionsLoaded log written by .claude/hooks/log_instructions.py.

Rules modelled (https://code.claude.com/docs/en/memory, fetched 2026-10-12):
- Load order, broadest first: managed policy CLAUDE.md, user ~/.claude/CLAUDE.md and unscoped
  ~/.claude/rules/, then CLAUDE.md / .claude/CLAUDE.md / CLAUDE.local.md in every directory from
  the filesystem root down to the launch directory, then unscoped project .claude/rules/.
  Everything is concatenated; nothing overrides anything.
- AGENTS.md is read only when no CLAUDE.md or CLAUDE.local.md exists on the path (user file aside).
- `@path` imports expand at launch, relative to the importing file, up to four hops; imports in
  code spans and fenced blocks are skipped; an import outside the project needs one-time approval.
- Rules with `paths:` frontmatter and CLAUDE.md files in subdirectories load on demand, when
  Claude reads, writes or edits a matching file. Globs match from the project root.

Not modelled: claudeMdExcludes, the managed-settings `claudeMd` key, --add-dir, symlinked rules,
the "Project instructions" setting, brace-expansion budgets.

    python3 scripts/memory_report.py                         # what loads at launch here
    python3 scripts/memory_report.py --touch storefront/larkfield_shop/tools_catalogue.py
    CLAUDE_CONFIG_DIR=/tmp/newhire/.claude python3 scripts/memory_report.py
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path

MANAGED = {
    "darwin": Path("/Library/Application Support/ClaudeCode/CLAUDE.md"),
    "linux": Path("/etc/claude-code/CLAUDE.md"),
    "win32": Path(r"C:\Program Files\ClaudeCode\CLAUDE.md"),
}
MAX_IMPORT_HOPS = 4


@dataclass
class Entry:
    path: str
    scope: str            # Managed | User | Project | Local | Import
    when: str             # launch | on-demand
    note: str = ""
    globs: list[str] = field(default_factory=list)


# ---------------------------------------------------------------- frontmatter and globs

def read_paths_frontmatter(text: str) -> list[str] | None:
    """Return the `paths` globs, or None when the file has no (parseable) paths field."""
    if not text.startswith("---"):
        return None
    end = text.find("\n---", 3)
    if end == -1:
        return None
    block = text[3:end].splitlines()
    for i, line in enumerate(block):
        m = re.match(r"^paths:\s*(.*)$", line)
        if not m:
            continue
        rest = m.group(1).strip()
        if rest.startswith("["):
            return [p.strip().strip("'\"") for p in rest.strip("[]").split(",") if p.strip()]
        if rest:
            return [p.strip().strip("'\"") for p in rest.split(",") if p.strip()]
        items = []
        for nxt in block[i + 1:]:
            item = re.match(r"^\s*-\s*(.+)$", nxt)
            if not item:
                break
            items.append(item.group(1).strip().strip("'\""))
        return items
    return None


def _expand_braces(pattern: str) -> list[str]:
    m = re.search(r"\{([^{}]*)\}", pattern)
    if not m:
        return [pattern]
    head, tail = pattern[: m.start()], pattern[m.end():]
    out = []
    for option in m.group(1).split(","):
        out.extend(_expand_braces(head + option + tail))
    return out


def glob_to_regex(pattern: str) -> re.Pattern:
    """picomatch-style: `**/` = zero or more directories, `*` and `?` stay within one segment."""
    i, out = 0, []
    while i < len(pattern):
        if pattern.startswith("**/", i):
            out.append("(?:.*/)?")
            i += 3
        elif pattern.startswith("**", i):
            out.append(".*")
            i += 2
        elif pattern[i] == "*":
            out.append("[^/]*")
            i += 1
        elif pattern[i] == "?":
            out.append("[^/]")
            i += 1
        elif pattern[i] == "[":
            j = pattern.find("]", i)
            if j == -1:
                return re.compile(r"(?!)")  # invalid bracket: matches nothing, as documented
            out.append(pattern[i:j + 1])
            i = j + 1
        else:
            out.append(re.escape(pattern[i]))
            i += 1
    return re.compile("^" + "".join(out) + "$")


def glob_matches(globs: list[str], rel_path: str) -> bool:
    rel = rel_path.replace(os.sep, "/")
    rel = rel[2:] if rel.startswith("./") else rel
    return any(glob_to_regex(p).match(rel) for g in globs for p in _expand_braces(g))


# ---------------------------------------------------------------- imports

def _strip_code(text: str) -> str:
    text = re.sub(r"^```.*?^```", "", text, flags=re.S | re.M)
    return re.sub(r"`[^`\n]*`", "", text)


def find_imports(text: str) -> list[str]:
    found = []
    for m in re.finditer(r"(?:(?<=\s)|^)@((?:\\ |[^\s`])+)", _strip_code(text), flags=re.M):
        target = m.group(1).replace("\\ ", " ").rstrip(".,;:)")
        if target.startswith(("'", '"')):
            continue  # a quoted path is not imported
        found.append(target)
    return found


def expand_imports(file: Path, project: Path, hop: int, seen: set[Path], out: list[Entry]) -> None:
    if hop > MAX_IMPORT_HOPS:
        return
    try:
        text = file.read_text(encoding="utf-8")
    except OSError:
        return
    for target in find_imports(text):
        p = Path(os.path.expanduser(target))
        p = p if p.is_absolute() else (file.parent / p)
        p = p.resolve()
        if p in seen or not p.is_file():
            continue
        seen.add(p)
        external = not str(p).startswith(str(project.resolve()))
        note = f"@-import from {file.name} (hop {hop})" + ("; outside project: needs approval" if external else "")
        out.append(Entry(str(p), "Import", "launch", note))
        expand_imports(p, project, hop + 1, seen, out)


# ---------------------------------------------------------------- report

def _rules(rules_dir: Path, scope: str, project: Path) -> tuple[list[Entry], list[Entry]]:
    launch, lazy = [], []
    if not rules_dir.is_dir():
        return launch, lazy
    for f in sorted(rules_dir.rglob("*.md")):
        globs = read_paths_frontmatter(f.read_text(encoding="utf-8"))
        if globs:
            lazy.append(Entry(str(f), scope, "on-demand", "rule with paths:", globs))
        else:
            launch.append(Entry(str(f), scope, "launch", "rule without paths:"))
    return launch, lazy


def report(project: Path, config_dir: Path, managed: Path | None) -> dict:
    project = project.resolve()
    launch: list[Entry] = []
    lazy: list[Entry] = []
    seen: set[Path] = set()

    def add(path: Path, scope: str, note: str = "") -> None:
        if path.is_file() and path.resolve() not in seen:
            seen.add(path.resolve())
            launch.append(Entry(str(path), scope, "launch", note))
            expand_imports(path, project, 1, seen, launch)

    if managed:
        add(managed, "Managed", "organisation policy; cannot be excluded")
    add(config_dir / "CLAUDE.md", "User", "personal: never reaches teammates or CI")
    user_launch, user_lazy = _rules(config_dir / "rules", "User", project)
    launch += user_launch
    lazy += user_lazy

    chain = list(reversed([project, *project.parents]))
    project_files = []
    for d in chain:
        for name, scope in (("CLAUDE.md", "Project"), (".claude/CLAUDE.md", "Project"), ("CLAUDE.local.md", "Local")):
            if name == ".claude/CLAUDE.md" and d == Path.home():
                continue  # that is the user file, reported as User above
            if (d / name).is_file():
                project_files.append((d / name, scope))
    if project_files:
        for path, scope in project_files:
            add(path, scope)
    else:
        for d in chain:
            add(d / "AGENTS.md", "Project", "AGENTS.md read because no CLAUDE.md is on the path")

    proj_launch, proj_lazy = _rules(project / ".claude" / "rules", "Project", project)
    launch += proj_launch
    lazy += proj_lazy

    for sub in sorted(project.rglob("CLAUDE.md")):
        if sub.parent != project and ".claude" not in sub.parts and sub.resolve() not in seen:
            rel_dir = sub.parent.relative_to(project).as_posix()
            lazy.append(Entry(str(sub), "Project", "on-demand", "subdirectory CLAUDE.md", [f"{rel_dir}/**"]))

    return {"project": str(project), "config_dir": str(config_dir),
            "launch": [asdict(e) for e in launch], "on_demand": [asdict(e) for e in lazy]}


def triggered_by(rep: dict, project: Path, touched: str) -> list[dict]:
    rel = Path(touched)
    rel = rel.resolve().relative_to(project.resolve()) if rel.is_absolute() else rel
    return [e for e in rep["on_demand"] if glob_matches(e["globs"], rel.as_posix())]


def render(rep: dict, touches: dict[str, list[dict]]) -> str:
    home = str(Path.home())
    proj = rep["project"]

    def short(p: str) -> str:
        return p.replace(proj, ".").replace(home, "~")

    lines = [f"Launch directory: {short(proj)}    user config: {short(rep['config_dir'])}", "",
             "Loaded at launch (in context order):"]
    if not rep["launch"]:
        lines.append("  (nothing)")
    for i, e in enumerate(rep["launch"], 1):
        lines.append(f"  {i}. [{e['scope']}] {short(e['path'])}" + (f"  - {e['note']}" if e["note"] else ""))
    lines += ["", "Loads on demand (not at launch):"]
    if not rep["on_demand"]:
        lines.append("  (nothing)")
    for e in rep["on_demand"]:
        lines.append(f"  - [{e['scope']}] {short(e['path'])}  when Claude touches: {', '.join(e['globs'])}")
    for touched, hits in touches.items():
        lines += ["", f"If Claude reads {touched}:"]
        lines += [f"  + {short(h['path'])}" for h in hits] or ["  (no rule or nested CLAUDE.md matches)"]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--project", default=".", help="launch directory (default: current directory)")
    ap.add_argument("--config-dir", default=os.environ.get("CLAUDE_CONFIG_DIR", str(Path.home() / ".claude")))
    ap.add_argument("--managed", default=None, help="managed CLAUDE.md path (default: the platform location)")
    ap.add_argument("--touch", action="append", default=[], help="a file Claude reads (repeatable)")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)

    project = Path(args.project)
    managed = Path(args.managed) if args.managed else MANAGED.get(sys.platform)
    rep = report(project, Path(args.config_dir), managed)
    touches = {t: triggered_by(rep, project, t) for t in args.touch}
    if args.json:
        print(json.dumps({**rep, "touches": touches}, indent=2))
    else:
        print(render(rep, touches))
    return 0


if __name__ == "__main__":
    sys.exit(main())
