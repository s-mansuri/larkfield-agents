"""Structural checks on the returns service: file layout, call sites and config layout.

Plain-Python checks over the source tree, so a refactor that moves a caller or reshapes the
config shows up here as well as in the behaviour tests.
"""
import ast
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def grep(pattern, glob="**/*.py"):
    rx = re.compile(pattern)
    return sorted(str(p.relative_to(ROOT)) for p in ROOT.glob(glob)
                  if "tests" not in p.parts and rx.search(p.read_text()))


def exported_names(module_path):
    tree = ast.parse((ROOT / module_path).read_text())
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(getattr(t, "id", None) == "__all__" for t in node.targets):
            return [elt.value for elt in node.value.elts]
    return []


def test_glob_finds_exactly_the_two_tsx_tests():
    assert sorted(str(p.relative_to(ROOT)) for p in ROOT.glob("**/*.test.tsx")) == [
        "web/src/components/RefundButton.test.tsx", "web/src/pages/Returns.test.tsx"]


def test_grep_finds_the_error_message_source():
    assert grep(r"Refund window expired") == ["app/services/refunds.py"]


def test_naive_trace_misses_two_callers():
    """Callers of issue_credit outside the billing package."""
    assert [f for f in grep(r"\bissue_credit\b") if not f.startswith("app/billing")] == ["app/services/refunds.py"]


def test_alias_aware_trace_finds_every_money_path():
    """Callers of every name the billing package exports."""
    names = exported_names("app/billing/__init__.py")
    assert names == ["issue_credit", "refund_customer", "credit_back"]
    callers = sorted({f for n in names for f in grep(rf"\b{n}\b") if not f.startswith("app/billing")})
    assert callers == ["app/jobs/nightly.py", "app/services/refunds.py", "app/support/macros.py"]


def test_edit_anchor_is_not_unique_but_context_makes_it_unique():
    src = (ROOT / "app/config.py").read_text()
    assert src.count('"limit": 500,') == 2                                   # refund and goodwill
    anchored = '"refund": {\n        "window_days": 30,\n        "limit": 500,'
    assert src.count(anchored) == 1                                          # refund block only
