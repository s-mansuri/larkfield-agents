"""Review prompts: the vague "before" and the explicit, categorical "after" (Task 4.1).

The criteria are data, not prose, so a category can be switched off in one place
and the change reaches both the prompt and the tool schema (see schema.py).
"""

# The "before". Every instruction in it is one the exam guide names as ineffective:
# "be conservative", "only report high-confidence findings", "check that comments
# are accurate". None of them tells the model where the bar is.
#
# The last line is the same output instruction the criteria prompt ends with. It was added after the
# live run (2026-10-12): without it Opus 5.5 answered the vague prompt in text and never called the
# tool, so the "before" produced no findings to score. With tool_choice auto (forced choice is a 400
# on Opus 5.5), naming the call explicitly is what gets the tool used; the two prompts now differ
# only in their criteria.
OUTPUT_INSTRUCTION = (
    "Call report_findings exactly once. If nothing meets the criteria, call it with "
    "an empty findings list."
)

VAGUE_PROMPT = """Review the code below for problems and report them with the report_findings tool.
Be conservative: only report high-confidence findings. Also check that comments are accurate.
""" + OUTPUT_INSTRUCTION

# What to report, per category, and what to skip inside that category.
CATEGORIES = {
    "security": {
        "report": "Untrusted input (request fields, customer email, file names, headers) "
        "reaching a SQL query, shell command, file path or template without "
        "parameterisation or escaping.",
        "skip": "Queries that use placeholders (?, %s); f-strings built only from "
        "module constants.",
    },
    "correctness": {
        "report": "A bug that gives a wrong result or raises on an input the system will "
        "realistically see: a lookup that can return None used without a check; a dict "
        "indexed by a key real data can lack; a unit or currency mismatch.",
        "skip": "Branches you can see are unreachable; inputs another visible function "
        "already validates.",
    },
    "resource": {
        "report": "A file, connection or lock not released on every path; an exception "
        "caught and discarded with no log line and no comment saying why.",
        "skip": "Best-effort calls that log the failure and state the reason in a comment.",
    },
    "documentation": {
        "report": "A comment or docstring whose claimed behaviour contradicts what the "
        "code actually does.",
        "skip": "Missing, terse or loosely worded documentation that is not false.",
    },
}

ALWAYS_SKIP = (
    "style, naming (including camelCase locals), formatting, line length, missing type "
    "hints, refactoring suggestions, performance without a measured problem, and local "
    "conventions that a comment explains"
)

# Severity anchored to concrete code, so two runs (or two reviewers) put the same
# defect at the same level. The anchors are NOT from the sample app under review.
SEVERITY_ANCHORS = """SEVERITY. Pick the level whose example your finding most resembles.
- critical: exploitable by an outsider, loses data, or moves the wrong amount of money.
    db.execute(f"DELETE FROM carts WHERE token = '{request.args['t']}'")
    charge(card, amount_in_minor_units)   # charge() takes major units
- major: wrong result or crash on a normal input, no security or money impact.
    user = users.get(uid); return user.email          # get() returns None for unknown uid
    return RATES[region]                              # RATES lists 3 of 7 regions
- minor: real, but low impact or only on a rare path.
    f = open(log_path, "a"); f.write(line)            # never closed, short-lived CLI
    # docstring says "returns []", code returns None, every caller already checks"""


def build_criteria(disabled=frozenset()):
    """Return the explicit review prompt with `disabled` categories switched off.

    Disabling is the 4.1 move for a category whose false positives are costing the
    reviewer its credibility: stop reporting it while its criteria are reworked.
    """
    unknown = set(disabled) - set(CATEGORIES)
    if unknown:
        raise ValueError(f"unknown categories: {sorted(unknown)}")
    lines = [
        "Review the code below and report findings with the report_findings tool.",
        "Report ONLY issues that meet one of these criteria:",
    ]
    for name, rule in CATEGORIES.items():
        if name in disabled:
            continue
        lines.append(f"- {name}: {rule['report']} Do not report: {rule['skip']}")
    lines.append(f"Never report: {ALWAYS_SKIP}.")
    for name in sorted(disabled):
        lines.append(
            f"The {name} category is switched off for now. Do not report {name} issues "
            "of any kind, even true ones."
        )
    lines.append(SEVERITY_ANCHORS)
    lines.append(OUTPUT_INSTRUCTION)
    return "\n".join(lines)


REVIEW_CRITERIA = build_criteria()
