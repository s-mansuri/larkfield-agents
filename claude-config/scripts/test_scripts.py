"""Offline tests for the Module 5 helper scripts. Run: python -m pytest -q scripts/test_scripts.py"""

import io
import json
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))
sys.path.insert(0, str(Path(__file__).parent.parent / ".claude" / "hooks"))

import log_instructions  # noqa: E402
import memory_report as mr  # noqa: E402

REPO = Path(__file__).resolve().parent.parent


# ------------------------------------------------------------------ globs (lesson 5.4)

@pytest.mark.parametrize("glob, path, expected", [
    ("tools_*.py", "tools_v2.py", True),
    ("tools_*.py", "storefront/larkfield_shop/tools_catalogue.py", False),  # the 5.4 BEFORE bug
    ("**/tools_*.py", "storefront/larkfield_shop/tools_catalogue.py", True),
    ("**/tools_*.py", "tools_v2.py", True),                                 # ** matches zero dirs
    ("**/*.test.tsx", "web/src/cart/Cart.test.tsx", True),
    ("terraform/**/*", "terraform/modules/vpc/main.tf", True),
    ("terraform/**/*", "infra/terraform.tf", False),
    ("src/**/*.{ts,tsx}", "src/a/b.tsx", True),
    ("src/**/*.{ts,tsx}", "src/a/b.js", False),
    ("*.md", "docs/readme.md", False),
])
def test_glob_semantics(glob, path, expected):
    assert mr.glob_matches([glob], path) is expected


def test_invalid_bracket_matches_nothing():
    assert mr.glob_matches(["photos [2024/**"], "photos [2024/a.jpg") is False


# ------------------------------------------------------------------ frontmatter

@pytest.mark.parametrize("text, expected", [
    ('---\npaths:\n  - "src/**/*.ts"\n  - "lib/*.ts"\n---\nbody', ["src/**/*.ts", "lib/*.ts"]),
    ('---\npaths: ["a/**", "b/**"]\n---\n', ["a/**", "b/**"]),
    ("---\npaths: a/**, b/**\n---\n", ["a/**", "b/**"]),
    ("---\ndescription: x\n---\n", None),
    ("# no frontmatter\n", None),
])
def test_paths_frontmatter(text, expected):
    assert mr.read_paths_frontmatter(text) == expected


def test_repo_rules_parse():
    assert mr.read_paths_frontmatter((REPO / ".claude/rules/tools.md").read_text()) == [
        "**/tools_*.py", "**/mock_tools.py"]


# ------------------------------------------------------------------ imports

def test_imports_skip_code_and_quotes():
    text = "See @README and @docs/a.md.\n`@not/this`\n```\n@nor/this\n```\nmail me@example.com\n@\"quoted\"\n"
    assert mr.find_imports(text) == ["README", "docs/a.md"]


def test_import_depth_capped_at_four(tmp_path):
    for i in range(6):
        (tmp_path / f"f{i}.md").write_text(f"@f{i + 1}.md\n")
    (tmp_path / "f6.md").write_text("end\n")
    out = []
    mr.expand_imports(tmp_path / "f0.md", tmp_path, 1, set(), out)
    assert [Path(e.path).name for e in out] == ["f1.md", "f2.md", "f3.md", "f4.md"]


# ------------------------------------------------------------------ the 5.2 diagnosis

def _scenario(tmp_path):
    repo = tmp_path / "larkfield-agents"
    (repo / ".claude" / "rules").mkdir(parents=True)
    (repo / "CLAUDE.md").write_text("# project\n- Tests: pytest\n")
    (repo / ".claude" / "rules" / "tools.md").write_text('---\npaths:\n  - "**/tools_*.py"\n---\nx\n')
    (repo / ".claude" / "rules" / "style.md").write_text("# always on\n")
    tomas = tmp_path / "tomas" / ".claude"
    tomas.mkdir(parents=True)
    (tomas / "CLAUDE.md").write_text("- Money is Decimal\n")
    newhire = tmp_path / "newhire" / ".claude"
    newhire.mkdir(parents=True)
    return repo, tomas, newhire


def test_user_level_conventions_reach_only_their_author(tmp_path):
    repo, tomas, newhire = _scenario(tmp_path)
    nowhere = tmp_path / "no-managed"
    t = mr.report(repo, tomas, nowhere)
    n = mr.report(repo, newhire, nowhere)
    assert [e["scope"] for e in t["launch"]][0] == "User"
    assert all(e["scope"] != "User" for e in n["launch"])
    assert {Path(e["path"]).name for e in n["launch"]} == {"CLAUDE.md", "style.md"}


def test_scoped_rule_is_on_demand_and_unscoped_rule_is_at_launch(tmp_path):
    repo, tomas, _ = _scenario(tmp_path)
    rep = mr.report(repo, tomas, tmp_path / "none")
    assert any(Path(e["path"]).name == "style.md" for e in rep["launch"])
    assert [Path(e["path"]).name for e in rep["on_demand"]] == ["tools.md"]
    assert mr.triggered_by(rep, repo, "pkg/tools_x.py")[0]["path"].endswith("tools.md")
    assert mr.triggered_by(rep, repo, "pkg/other.py") == []


def test_agents_md_only_without_claude_md(tmp_path):
    repo = tmp_path / "r"
    repo.mkdir()
    (repo / "AGENTS.md").write_text("x\n")
    rep = mr.report(repo, tmp_path / "cfg", tmp_path / "none")
    assert [Path(e["path"]).name for e in rep["launch"]] == ["AGENTS.md"]
    (repo / "CLAUDE.md").write_text("y\n")
    rep = mr.report(repo, tmp_path / "cfg", tmp_path / "none")
    assert [Path(e["path"]).name for e in rep["launch"]] == ["CLAUDE.md"]


def test_subdirectory_claude_md_loads_on_demand(tmp_path):
    repo = tmp_path / "r"
    (repo / "billing").mkdir(parents=True)
    (repo / "CLAUDE.md").write_text("root\n")
    (repo / "billing" / "CLAUDE.md").write_text("billing\n")
    rep = mr.report(repo, tmp_path / "cfg", tmp_path / "none")
    assert len(rep["launch"]) == 1
    assert mr.triggered_by(rep, repo, "billing/invoice.py")[0]["path"].endswith("billing/CLAUDE.md")


def test_cli_runs_on_this_repo():
    out = subprocess.run([sys.executable, str(REPO / "scripts/memory_report.py"), "--project", str(REPO),
                          "--config-dir", "/nonexistent", "--managed", "/nonexistent",
                          "--touch", "storefront/larkfield_shop/tools_catalogue.py"],
                         capture_output=True, text=True, check=True).stdout
    assert "If Claude reads storefront/larkfield_shop/tools_catalogue.py:\n  + ./.claude/rules/tools.md" in out


# ------------------------------------------------------------------ InstructionsLoaded hook

def test_hook_logs_instructions_loaded(tmp_path, monkeypatch):
    monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(tmp_path))
    event = {"session_id": "s", "hook_event_name": "InstructionsLoaded", "memory_type": "Project",
             "load_reason": "path_glob_match", "file_path": f"{tmp_path}/.claude/rules/tools.md",
             "globs": ["**/tools_*.py"], "trigger_file_path": f"{tmp_path}/a/tools_x.py", "cwd": "ignored"}
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps(event)))
    assert log_instructions.main([]) == 0
    row = json.loads((tmp_path / ".claude/logs/instructions.jsonl").read_text())
    assert row["load_reason"] == "path_glob_match" and "cwd" not in row
    assert "[./a/tools_x.py]" in log_instructions.show(log_instructions.log_path())


def test_hook_ignores_other_events_and_bad_input(tmp_path, monkeypatch):
    monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(tmp_path))
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps({"hook_event_name": "PreToolUse"})))
    assert log_instructions.main([]) == 0
    monkeypatch.setattr("sys.stdin", io.StringIO("not json"))
    assert log_instructions.main([]) == 0
    assert not (tmp_path / ".claude/logs/instructions.jsonl").exists()


# ------------------------------------------------------------------ config files are well formed

def _frontmatter(path: Path) -> dict:
    yaml = pytest.importorskip("yaml")
    text = path.read_text()
    assert text.startswith("---\n"), f"{path} must open with frontmatter on line 1"
    return yaml.safe_load(text.split("---", 2)[1])


SKILL_FIELDS = {"name", "description", "when_to_use", "argument-hint", "arguments", "disable-model-invocation",
                "user-invocable", "allowed-tools", "disallowed-tools", "model", "effort", "context", "agent",
                "background", "hooks", "paths", "shell", "metadata", "license", "compatibility"}


@pytest.mark.parametrize("skill", sorted(REPO.glob("**/SKILL.md")), ids=lambda p: str(p.relative_to(REPO)))
def test_skill_frontmatter_uses_documented_fields(skill):
    fm = _frontmatter(skill)
    unknown = set(fm) - SKILL_FIELDS
    assert not unknown, f"Claude Code silently ignores unknown fields: {unknown}"
    if fm.get("context") == "fork":
        assert fm.get("agent"), "say which subagent runs the fork"
    assert "$ARGUMENTS" in skill.read_text(), "argument-hint is only a hint; the body must use $ARGUMENTS"


def test_auditor_agent_is_read_only():
    fm = _frontmatter(REPO / ".claude/agents/auditor.md")
    tools = {t.strip() for t in fm["tools"].split(",")}
    assert tools == {"Read", "Grep", "Glob"}
    assert fm["model"] == "claude-sonnet-5-5"


def test_settings_registers_instructions_hook():
    settings = json.loads((REPO / ".claude/settings.json").read_text())
    cmd = settings["hooks"]["InstructionsLoaded"][0]["hooks"][0]["command"]
    assert "log_instructions.py" in cmd and "${CLAUDE_PROJECT_DIR}" in cmd


def test_claude_md_is_lean_and_carries_review_marker():
    text = (REPO / "CLAUDE.md").read_text()
    assert len(text.splitlines()) < 200
    assert "Review criteria version: LRK-RC-7" in text
