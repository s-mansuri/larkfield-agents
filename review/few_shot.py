"""Few-shot examples for the reviewer (Task 4.2, lesson 6.4).

Three examples, each with its reasoning:
  1. a genuine issue, written in the exact output format we want (location, issue,
     severity, suggested fix);
  2. an acceptable pattern that looks like the same bug, and why it is NOT reported;
  3. an ambiguous case (an f-string in SQL built from a constant), and why the
     criterion "untrusted input" decides it.

None of the snippets comes from the code under review: an example that matches the
target too closely teaches the model to pattern-match that one case instead of
generalising the judgement.
"""

import json

EXAMPLES = [
    {
        "title": "Genuine: dict indexed by a key real data can lack",
        "code": (
            "# warehouse/slots.py\n"
            "12  BAY_FOR_ZONE = {'A': 1, 'B': 2, 'C': 3}\n"
            "13  def bay(zone):\n"
            "14      return BAY_FOR_ZONE[zone]"
        ),
        "reasoning": (
            "The inbound feed also sends zone 'D' (the overflow zone), so line 14 raises "
            "KeyError on a normal input. That is a crash with no security or money "
            "impact, which matches the major anchor."
        ),
        "findings": [
            {
                "file": "warehouse/slots.py",
                "line": 14,
                "category": "correctness",
                "issue": "bay('D') raises KeyError: BAY_FOR_ZONE lists A-C but the feed also sends the overflow zone D.",
                "severity": "major",
                "suggested_fix": "Return BAY_FOR_ZONE.get(zone) and handle None in the caller, or add 'D' to BAY_FOR_ZONE.",
                "detected_pattern": "non_exhaustive_dict_index",
                "confidence": "high",
            }
        ],
    },
    {
        "title": "Acceptable: an Optional return the caller checks",
        "code": (
            "# warehouse/stock.py\n"
            "30  def find_sku(conn, sku):\n"
            "31      \"\"\"Return the SKU row, or None.\"\"\"\n"
            "32      return conn.execute('SELECT * FROM skus WHERE sku = ?', (sku,)).fetchone()\n"
            "40  row = find_sku(conn, sku)\n"
            "41  if row is None:\n"
            "42      return 0\n"
            "43  return row['on_hand']"
        ),
        "reasoning": (
            "This looks like an unchecked None, but line 41 handles it before line 43 "
            "reads the row, and the query uses a placeholder. Nothing meets a REPORT "
            "criterion, so the right output is an empty list. Reporting it would be a "
            "false positive."
        ),
        "findings": [],
    },
    {
        "title": "Ambiguous: an f-string in SQL, built from a constant",
        "code": (
            "# warehouse/report.py\n"
            "5  TABLE = 'stock_daily'\n"
            "6  def rows_since(conn, day):\n"
            "7      return conn.execute(f'SELECT * FROM {TABLE} WHERE day >= ?', (day,)).fetchall()"
        ),
        "reasoning": (
            "An f-string in a query is the usual sign of injection, but the only "
            "interpolated value is the module constant TABLE and the user-supplied day "
            "goes through a placeholder. The security criterion is about untrusted "
            "input, and none reaches the query. Not reported."
        ),
        "findings": [],
    },
]


def render_examples(examples=EXAMPLES):
    """Render the examples in <examples> tags, separate from the instructions."""
    parts = ["<examples>"]
    for ex in examples:
        parts.append("<example>")
        parts.append(f"<code>\n{ex['code']}\n</code>")
        parts.append(f"<reasoning>{ex['reasoning']}</reasoning>")
        parts.append(
            "<report_findings_input>"
            + json.dumps({"findings": ex["findings"]}, indent=2)
            + "</report_findings_input>"
        )
        parts.append("</example>")
    parts.append("</examples>")
    return "\n".join(parts)
