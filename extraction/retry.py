"""Validation-retry with specific error feedback (Task 4.4, lesson 6.9).

The follow-up request carries three things: the original document, the failed
extraction, and the specific validation errors. "Please try again" carries none of
them and fixes nothing.

What is NOT retried, and why:
  - kind "absent": the document does not contain the value. Asking again returns
    null again (a wasted call) or a fabricated value (worse).
  - conflict_detected: the source is inconsistent; the model copied it correctly.
  - "unclear": the ambiguity is in the document. A person decides.
A retry that returns the same errors stops early: no progress means no point.
"""

import json
from collections import Counter

from .extract import MAX_TOKENS, tool_input
from .models import EXTRACTION_MODEL, check_tool_choice
from .prompts import build_prompt
from .schema import TOOLS
from .validate import reconcile, route, validate

RETRYABLE = frozenset({"format", "structure"})


def feedback_prompt(document, failed, errors):
    lines = "\n".join(f"- {e['field']}: {e['error']}" for e in errors)
    return (
        build_prompt(document)
        + "\n\nYour previous extraction of this document failed validation.\n"
        + f"<previous_extraction>{json.dumps(failed)}</previous_extraction>\n"
        + f"<validation_errors>\n{lines}\n</validation_errors>\n"
        + "Return a corrected extraction. Change only what the errors name; keep every "
        "other value, including nulls, exactly as before."
    )


def retry_once(client, document, failed, errors, tool_name="extract_invoice", model=EXTRACTION_MODEL):
    tool_choice = {"type": "tool", "name": tool_name}
    check_tool_choice(model, tool_choice)
    resp = client.messages.create(
        model=model,
        max_tokens=MAX_TOKENS,
        tools=[TOOLS[tool_name]],
        tool_choice=tool_choice,
        messages=[{"role": "user", "content": feedback_prompt(document, failed, errors)}],
    )
    return tool_input(resp, {tool_name})[1]


def extract_with_retry(client, document, first, tool_name="extract_invoice", max_retries=2,
                       completeness=False, retryable=RETRYABLE):
    """Validate `first`; retry correctable errors with feedback while progress is made.

    Returns (record, report). The report says which errors a retry resolved and which
    were never sent because no retry can resolve them.

    `not_retried` does not change the route, by design (decided 2026-10-12 after the live run).
    An "absent" value is a correct null: the document does not print it, so the extraction is
    complete and certain. Exam Guide Task 5.5 routes LOW-CONFIDENCE extractions and AMBIGUOUS or
    CONTRADICTORY sources to a person; a Schedule B invoice is neither, and sending every one to a
    reviewer spends the reviewer capacity that task says to protect. Conflicts and "unclear" still
    go to a person through route(). The figure that IS printed (the total) is checked against the
    purchase order downstream (6.7-C), so nothing untraceable is posted.
    """
    record, attempts = first, 0
    initial = validate(record, tool_name, completeness)
    not_retried = [e for e in initial if e["kind"] not in retryable]
    errors = [e for e in initial if e["kind"] in retryable]
    while errors and attempts < max_retries:
        attempts += 1
        before = {(e["field"], e["error"]) for e in errors}
        record = retry_once(client, document, record, errors, tool_name)
        errors = [e for e in validate(record, tool_name) if e["kind"] in retryable]
        if {(e["field"], e["error"]) for e in errors} == before:
            break  # no progress: stop paying for identical answers
    if tool_name == "extract_invoice":
        record = reconcile(record)
    sent, left = Counter(e["kind"] for e in initial if e["kind"] in retryable), Counter(e["kind"] for e in errors)
    return record, {
        "attempts": attempts,
        "resolved_by_kind": {k: sent[k] - left.get(k, 0) for k in sent},
        "unresolved": errors,
        "not_retried": not_retried,
        "route": "human" if errors else route(record, []),
    }


def naive_retry(client, document, first, tool_name="extract_invoice", max_retries=3):
    """BEFORE (6.9): retry on ANY error, including values the document never had."""
    record, attempts = first, 0
    errors = validate(record, tool_name, completeness=True)
    while errors and attempts < max_retries:
        attempts += 1
        record = retry_once(client, document, record, errors, tool_name)
        errors = validate(record, tool_name, completeness=True)
    return record, {"attempts": attempts, "unresolved": errors}
