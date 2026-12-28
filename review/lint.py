"""Deterministic checks on a finding's CONTENT (lesson 6.4).

strict: true already guarantees the shape: every finding has file, line, issue,
severity and suggested_fix. What the schema cannot guarantee is that those fields
are useful. These checks are the "is the format consistent?" measure used in the
before/after of the few-shot demo.
"""

import re

_CONDITION = re.compile(r"\b(when|if|on|for|because|unless|such as|raises|returns)\b", re.I)
_CODEY = re.compile(r"`|\(|\)|=|\.get|\bis None\b|\bwith\b|\?")
_EXPECTED_SEVERITY = {"security": {"critical"}}


def lint_finding(f):
    """Return a list of content problems; empty means the finding is actionable."""
    problems = []
    if f.get("line", 0) < 1:
        problems.append("location: line must be a real line number")
    if not _CONDITION.search(f.get("issue", "")):
        problems.append("issue: does not say on what input or condition it fails")
    if len(f.get("suggested_fix", "")) < 15 or not _CODEY.search(f["suggested_fix"]):
        problems.append("suggested_fix: not a concrete code change")
    allowed = _EXPECTED_SEVERITY.get(f.get("category"))
    if allowed and f.get("severity") not in allowed:
        problems.append(f"severity: {f['category']} findings anchor at {sorted(allowed)}")
    return problems


def actionable_rate(findings):
    if not findings:
        return 1.0
    return sum(1 for f in findings if not lint_finding(f)) / len(findings)


def render_comment(f):
    """One PR comment in the team's fixed format: location, severity, issue, fix."""
    return (
        f"**{f['file']}:{f['line']}** · {f['severity']} · {f['category']}\n"
        f"{f['issue']}\n"
        f"Fix: {f['suggested_fix']}"
    )
