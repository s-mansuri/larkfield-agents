"""The report_findings tool. Its category enum follows the enabled categories (R2)."""

from .criteria import CATEGORIES

SEVERITIES = ["critical", "major", "minor"]


def build_findings_tool(disabled=frozenset(), extra_categories=("style", "other")):
    """report_findings with only the enabled categories in its enum.

    `extra_categories` stay in the enum on purpose: with the vague prompt the model
    is free to report style, which is exactly the noise lesson 6.1 measures. A
    disabled category is removed from the enum, so with strict: true the reviewer
    cannot emit it at all: the prompt asks, the grammar guarantees.
    """
    enabled = [c for c in CATEGORIES if c not in disabled] + list(extra_categories)
    finding = {
        "type": "object",
        "properties": {
            "file": {"type": "string", "description": "Path exactly as given in the file header."},
            "line": {"type": "integer", "description": "Line number from the numbered listing."},
            "category": {"type": "string", "enum": enabled},
            "issue": {
                "type": "string",
                "description": "What goes wrong, on what input. One or two sentences.",
            },
            "severity": {"type": "string", "enum": SEVERITIES},
            "suggested_fix": {
                "type": "string",
                "description": "The concrete change, naming the code to write.",
            },
            "detected_pattern": {
                "type": "string",
                "description": "Short snake_case name of the code construct that "
                "triggered the finding, e.g. fstring_sql, unchecked_optional. Used to "
                "analyse which patterns developers dismiss.",
            },
            "confidence": {"type": "string", "enum": ["high", "medium", "low"]},
        },
        "required": [
            "file", "line", "category", "issue", "severity",
            "suggested_fix", "detected_pattern", "confidence",
        ],
        "additionalProperties": False,
    }
    return {
        "name": "report_findings",
        "description": (
            "Report the code-review findings that meet the review criteria in the prompt. "
            "Call it exactly once per review, with every finding in one list; an empty "
            "list means the code meets the criteria. Each finding names one location "
            "(file and line), the issue, its severity, a concrete fix, the construct "
            "that triggered it, and your confidence."
        ),
        "strict": True,
        "input_schema": {
            "type": "object",
            "properties": {"findings": {"type": "array", "items": finding}},
            "required": ["findings"],
            "additionalProperties": False,
        },
    }


REPORT_FINDINGS = build_findings_tool()
