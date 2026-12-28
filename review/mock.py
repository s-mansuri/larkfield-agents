"""MOCK=1 client for rehearsing the review demos offline.

THESE FINDINGS ARE HAND-WRITTEN, NOT MODEL OUTPUT. They exist so the scorer, the
lint and the PR-comment renderer can be exercised without an API key. Never show
them on screen as a run: lesson recordings use the live transcript.
"""

from anthropic.types import Message, ToolUseBlock, Usage


def _f(file, line, category, severity, issue, fix, pattern, confidence="high"):
    return {
        "file": f"larkfield_billing/{file}", "line": line, "category": category,
        "severity": severity, "issue": issue, "suggested_fix": fix,
        "detected_pattern": pattern, "confidence": confidence,
    }


VAGUE = [
    _f("orders_db.py", 6, "security", "critical", "SQL injection risk.", "Sanitise input.", "fstring_sql"),
    _f("orders_db.py", 13, "security", "major", "Raw SQL is used.", "Use an ORM.", "raw_sql", "medium"),
    _f("customers.py", 19, "correctness", "minor", "Possible None.", "Add a check.", "unchecked_optional", "medium"),
    _f("customers.py", 23, "style", "minor", "custRow should be snake_case.", "Rename to cust_row.", "camel_case_local"),
    _f("customers.py", 7, "documentation", "minor", "Docstring could be clearer.", "Expand it.", "loose_docstring", "medium"),
    _f("checkout.py", 20, "resource", "major", "Broad except.", "Catch specific errors.", "broad_except"),
]

CRITERIA = [
    _f("orders_db.py", 6, "security", "critical",
       "customer_email is interpolated into the SQL string, so an email such as x' OR '1'='1 returns every customer's orders.",
       "Use a placeholder: conn.execute(\"... WHERE email = ?\", (customer_email,)).", "fstring_sql"),
    _f("customers.py", 19, "correctness", "major",
       "find_customer returns None for guest checkouts, so row[\"tier\"] raises TypeError when a guest checks out.",
       "Return 0.0 when row is None: `if row is None: return 0.0` before the lookup.", "unchecked_optional"),
    _f("shipping.py", 12, "correctness", "major",
       "SHIPPING_RATES_FILS lists AE, SA and OM only, so shipping_rate('KW') raises KeyError at checkout.",
       "Use SHIPPING_RATES_FILS.get(country_code) and reject unsupported countries before checkout.", "non_exhaustive_dict_index"),
    _f("shipping.py", 11, "documentation", "minor",
       "The docstring says unlisted countries return 0, but the code raises KeyError on them.",
       "Make the docstring say it raises KeyError, or make the code return 0 via .get(country_code, 0).", "contradicting_docstring"),
    _f("export.py", 7, "resource", "minor",
       "The CSV handle is never closed, so rows can stay unflushed if the process keeps running.",
       "Open the file with `with open(path, \"w\", newline=\"\") as handle:`.", "unclosed_file"),
]


def _message(findings):
    return Message(
        id="msg_mock", type="message", role="assistant", model="claude-opus-5-5",
        content=[ToolUseBlock(id="toolu_mock", type="tool_use", name="report_findings",
                              input={"findings": findings})],
        stop_reason="tool_use", stop_sequence=None,
        usage=Usage(input_tokens=0, output_tokens=0),
    )


class MockReviewClient:
    def __init__(self):
        self.calls = []

    @property
    def messages(self):
        return self

    def create(self, **kw):
        self.calls.append(kw)
        prompt = kw["messages"][0]["content"]
        if "Be conservative" in prompt:
            return _message(VAGUE)
        disabled = {c for c in ("documentation",) if f"The {c} category is switched off" in prompt}
        return _message([f for f in CRITERIA if f["category"] not in disabled])
