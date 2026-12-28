"""Offline tests for ci/review_pr.py. No network, no Claude: stub envelopes are hand-written fixtures.

Run from larkfield-agents/ci:  python -m pytest -q tests/
"""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

CI = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(CI))
import review_pr as rp  # noqa: E402

FIX = CI / "fixtures"
CONFIG = CI.parent / "claude-config"


def so(name):
    return json.loads((FIX / name).read_text())["structured_output"]


# ------------------------------------------------------------------ diff parsing

def test_added_lines_are_right_side_line_numbers():
    d = rp.parse_diff((FIX / "pr-run1.diff").read_text())
    assert d.added["storefront/larkfield_shop/loyalty.py"] == set(range(1, 23))  # new file, 22 lines
    assert 32 in d.added["storefront/larkfield_shop/tools_catalogue.py"]
    assert 23 in d.context["storefront/larkfield_shop/tools_catalogue.py"]       # pre-existing line
    assert not d.is_added("storefront/larkfield_shop/tools_catalogue.py", 23)


def test_deleted_lines_do_not_advance_the_new_side():
    diff = "+++ b/a.py\n@@ -1,3 +1,3 @@\n keep\n-old\n+new\n keep2\n"
    d = rp.parse_diff(diff)
    assert d.added["a.py"] == {2} and d.context["a.py"] == {1, 3}


# ------------------------------------------------------------------ command line

def test_schema_declares_no_draft_claude_code_cannot_load():
    # Found on the first real GitHub run (2026-10-12): Claude Code rejected the schema with
    # 'no schema with key or ref "https://json-schema.org/draft/2020-12/schema"'. Its validator
    # does not load the 2020-12 meta-schema, so the file must not declare one.
    schema = json.loads((CI / "review.schema.json").read_text())
    assert "$schema" not in schema


def test_command_uses_print_json_schema_and_fresh_session():
    schema = (CI / "review.schema.json").read_text()
    cmd = rp.build_claude_cmd("PROMPT", schema)
    assert cmd[:3] == ["claude", "-p", "PROMPT"]
    assert cmd[cmd.index("--output-format") + 1] == "json"
    assert cmd[cmd.index("--json-schema") + 1] == schema          # the schema text, not a path
    assert cmd[cmd.index("--model") + 1] == "claude-opus-5-5"
    assert "--no-session-persistence" in cmd
    assert "Edit" in cmd[cmd.index("--disallowedTools") + 1]


@pytest.mark.parametrize("flag", ["--bare", "--resume", "--continue", "-c"])
def test_flags_that_break_the_review_are_refused(flag):
    with pytest.raises(rp.ReviewError):
        rp.build_claude_cmd("P", "{}", extra=[flag])


def test_broken_schema_fails_before_a_paid_run():
    with pytest.raises(json.JSONDecodeError):
        rp.build_claude_cmd("P", "{not json")


# ------------------------------------------------------------------ envelope

def test_envelope_success_returns_structured_output():
    out = rp.parse_envelope((FIX / "stub-envelope-run1.json").read_text())
    assert out["structured_output"]["criteria_version"] == "LRK-RC-7"


@pytest.mark.parametrize("env, msg", [
    ("plain text review, no json", "JSON envelope"),
    (json.dumps({"type": "result", "subtype": "error_max_structured_output_retries", "errors": ["x"]}), "subtype"),
    (json.dumps({"type": "result", "subtype": "success", "result": "done"}), "no structured_output"),
])
def test_envelope_failures_fail_loudly(env, msg):
    with pytest.raises(rp.ReviewError, match=msg):
        rp.parse_envelope(env)


def test_output_off_schema_is_rejected():
    bad = so("stub-envelope-run1.json")
    bad["findings"][0]["rule"] = "style"
    pytest.importorskip("jsonschema")
    with pytest.raises(rp.ReviewError, match="review.schema.json"):
        rp.validate(bad)


# ------------------------------------------------------------------ the CLAUDE.md canary

def test_canary_passes_when_criteria_version_matches():
    assert rp.check_criteria_loaded(so("stub-envelope-run1.json"), CONFIG / "CLAUDE.md") == "LRK-RC-7"


def test_canary_fails_when_claude_md_did_not_reach_the_reviewer():
    bare_like = so("stub-envelope-run1.json")
    bare_like["criteria_version"] = "unknown"  # what a reviewer without CLAUDE.md can honestly say
    with pytest.raises(rp.ReviewError, match="--bare"):
        rp.check_criteria_loaded(bare_like, CONFIG / "CLAUDE.md")



def test_findings_from_a_subfolder_match_a_diff_from_the_repository_root():
    # Lab D runs the review from claude-config/ inside larkfield-agents/, so the diff says
    # claude-config/storefront/... while the reviewer says storefront/... (live run, 2026-10-15).
    text = (FIX / "pr-run1.diff").read_text()
    rooted = rp.parse_diff(text.replace(" a/storefront/", " a/claude-config/storefront/")
                               .replace(" b/storefront/", " b/claude-config/storefront/"))
    tests = ["storefront/tests/test_pricing.py::test_total_without_code_has_no_discount"]
    plain = rp.plan_review(so("stub-envelope-run1.json"), rooted, [], tests, {"criteria": "LRK-RC-7"})
    fixed = rp.plan_review(so("stub-envelope-run1.json"), rooted, [], tests, {"criteria": "LRK-RC-7"},
                           prefix="claude-config/")
    assert plain["stats"]["inline"] == 0                      # the bug: every finding "outside"
    assert fixed["stats"]["inline"] == 5 and fixed["stats"]["outside_diff"] == 1
    assert all(c["path"].startswith("claude-config/") for c in fixed["payload"]["comments"])


# ------------------------------------------------------------------ run 1: inline comments

def test_run1_posts_one_inline_comment_per_in_diff_finding():
    diff = rp.parse_diff((FIX / "pr-run1.diff").read_text())
    tests = ["storefront/tests/test_pricing.py::test_total_without_code_has_no_discount"]
    plan = rp.plan_review(so("stub-envelope-run1.json"), diff, [], tests, {"criteria": "LRK-RC-7"})
    comments = plan["payload"]["comments"]
    assert len(comments) == 5 and all(c["side"] == "RIGHT" for c in comments)
    assert plan["stats"]["outside_diff"] == 1                 # the pre-existing get_product line
    assert "Outside this diff" in plan["payload"]["body"]
    assert plan["stats"]["blocking_open"] == 2
    assert plan["stats"]["suggested_tests_dropped_as_existing"] == ["test_total_without_code_has_no_discount"]
    assert "test_award_expiry_is_timezone_aware" in plan["payload"]["body"]
    assert all(rp.MARKER_RE.search(c["body"]) for c in comments)


# ------------------------------------------------------------------ run 2: prior findings

def _prior_after_run1():
    comments = json.loads((FIX / "prior-comments-after-run1.json").read_text())["comments"]
    return rp.parse_prior_comments(comments, "github-actions[bot]")


def test_prior_findings_come_from_the_bots_own_markers_only():
    prior = _prior_after_run1()
    assert len(prior) == 5                                    # Tomás's human reply is not a finding
    assert {p["rule"] for p in prior} >= {"money-decimal", "test-quality"}


def test_run2_reports_only_new_issues_and_never_reposts_old_ones():
    diff = rp.parse_diff((FIX / "pr-run2.diff").read_text())
    plan = rp.plan_review(so("stub-envelope-run2.json"), diff, _prior_after_run1(), [], {"criteria": "LRK-RC-7"})
    comments = plan["payload"]["comments"]
    assert [c["line"] for c in comments] == [37]               # only the new retry-on-message finding
    assert len(plan["stats"]["duplicates_dropped"]) == 1       # the repeated float finding, caught by fingerprint
    assert len(plan["stats"]["resolved"]) == 3 and len(plan["stats"]["still_open"]) == 2
    assert "Still open from earlier runs" in plan["payload"]["body"]


def test_fingerprint_ignores_line_moves_and_whitespace():
    assert rp.fingerprint("a.py", "money-decimal", "x =  1.0") == rp.fingerprint("a.py", "money-decimal", " x = 1.0 ")
    assert rp.fingerprint("a.py", "money-decimal", "x = 1.0") != rp.fingerprint("b.py", "money-decimal", "x = 1.0")


def test_action_route_comments_without_markers_still_count_as_prior():
    comments = [{"id": 5, "user": {"login": "claude[bot]"}, "path": "a.py", "line": 3, "body": "**Bare error dict**\nUse tool_error."}]
    assert rp.parse_prior_comments(comments, "claude[bot]") == [
        {"id": "C-5", "rule": "unknown", "severity": "unknown", "path": "a.py", "line": 3, "title": "Bare error dict"}]


# ------------------------------------------------------------------ existing tests in context

def test_existing_tests_are_listed_with_docstrings():
    lines = rp.collect_existing_tests(CONFIG / "storefront")
    assert "tests/test_pricing.py::test_total_without_code_has_no_discount" in lines
    assert any(line.startswith("tests/test_migrate_customers.py::test_ten_thousand_rows_under_one_second") for line in lines)


# ------------------------------------------------------------------ end to end, offline

def test_end_to_end_mock_run(tmp_path):
    """prepare -> review (MOCK) -> post --dry-run in a throwaway git repo built from the sample PR."""
    repo = tmp_path / "repo"
    shutil.copytree(CONFIG, repo, ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache", "logs"))
    shutil.copytree(CI, repo / "ci", ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache"))
    git = ["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid"]
    run = lambda *a: subprocess.run(a, cwd=repo, check=True, capture_output=True, text=True)  # noqa: E731
    run("git", "init", "-q", "-b", "main")
    run(*git, "add", "-A")
    run(*git, "commit", "-qm", "base")
    run("git", "checkout", "-qb", "feature")
    run(*git, "am", "-q", str(CI / "sample-pr" / "0001-Add-loyalty-points-and-product-search.patch"))
    env = {**os.environ, "MOCK": "1", "MOCK_ENVELOPE": str(FIX / "stub-envelope-run1.json")}
    py = [sys.executable, "ci/review_pr.py"]
    for args in (["prepare", "--base", "main", "--head", "HEAD"], ["review"],
                 ["post", "--repo", "o/r", "--pr", "1", "--head-sha", "abc", "--dry-run"]):
        res = subprocess.run(py + args, cwd=repo, env=env, capture_output=True, text=True)
        assert res.returncode == 0, res.stderr
    payload = json.loads((repo / ".review" / "payload.json").read_text())
    assert payload["commit_id"] == "abc" and len(payload["comments"]) == 5
    gate = subprocess.run(py + ["post", "--repo", "o/r", "--pr", "1", "--head-sha", "abc", "--dry-run",
                                "--fail-on-blocking"], cwd=repo, env=env, capture_output=True, text=True)
    assert gate.returncode == 1


def test_review_refuses_bare_from_the_command_line(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert rp.main(["review", "--extra", "--bare"]) == 2
