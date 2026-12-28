# The contract between agents. Content (the claim, the evidence) is kept apart from metadata
# (where it came from: URL or document, page, publisher, date), so attribution survives every hop.
# Exam Exercise 4: claim, evidence excerpt, source URL/document name, publication date.

# Nullable fields use anyOf, which the API's structured-outputs schema subset lists as supported.
S_OR_NULL = {"anyOf": [{"type": "string"}, {"type": "null"}]}
I_OR_NULL = {"anyOf": [{"type": "integer"}, {"type": "null"}]}

SOURCE = {"type": "object", "additionalProperties": False,
          "properties": {"url": S_OR_NULL, "document": S_OR_NULL,
                         "page": I_OR_NULL, "title": S_OR_NULL,
                         "publisher": {"type": "string"}, "published": {"type": "string"}},
          "required": ["url", "document", "page", "title", "publisher", "published"]}

FINDING = {"type": "object", "additionalProperties": False,
           "properties": {"claim": {"type": "string"}, "evidence": {"type": "string"},
                          "subtopic": {"type": "string"}, "source": SOURCE},
           "required": ["claim", "evidence", "subtopic", "source"]}

FINDINGS_SUBMISSION = {"type": "object", "additionalProperties": False,
                       "properties": {"assignment_id": {"type": "string"},
                                      "findings": {"type": "array", "items": FINDING},
                                      "unanswered": {"type": "array", "items": {"type": "string"},
                                                     "description": "Questions in scope with no evidence found"}},
                       "required": ["assignment_id", "findings", "unanswered"]}

REPORT = {"type": "object", "additionalProperties": False,
          "properties": {
              "topic": {"type": "string"},
              "scope_map": {"type": "array", "items": {"type": "string"},
                            "description": "Every facet the topic spans, decided before delegating"},
              "sections": {"type": "array", "items": {
                  "type": "object", "additionalProperties": False,
                  "properties": {"facet": {"type": "string"},
                                 "coverage": {"type": "string", "enum": ["covered", "thin", "missing"]},
                                 "established": {"type": "array", "items": {"type": "object", "additionalProperties": False,
                                     "properties": {"claim": {"type": "string"},
                                                    "sources": {"type": "array", "items": SOURCE}},
                                     "required": ["claim", "sources"]}},
                                 "contested": {"type": "array", "items": {"type": "object", "additionalProperties": False,
                                     "properties": {"question": {"type": "string"},
                                                    "positions": {"type": "array", "items": {"type": "object", "additionalProperties": False,
                                                        "properties": {"value": {"type": "string"}, "source": SOURCE,
                                                                       "method_note": {"type": "string"}},
                                                        "required": ["value", "source", "method_note"]}}},
                                     "required": ["question", "positions"]}}},
                  "required": ["facet", "coverage", "established", "contested"]}},
              "coverage_gaps": {"type": "array", "items": {"type": "string"}},
              "refinement_rounds": {"type": "integer"}},
          "required": ["topic", "scope_map", "sections", "coverage_gaps", "refinement_rounds"]}



def provenance_gaps(finding):
    """What a finding lacks before any downstream agent may use it (no corpus lookup).

    The one rule for every agent in the course repo: the research desk here and Module 4's
    shaping.py and report.py all read findings in this FINDING shape, content apart from `source`.
    """
    src = finding.get("source") or {}
    gaps = [k for k in ("claim", "evidence") if not str(finding.get(k) or "").strip()]
    if not (src.get("url") or src.get("document")):
        gaps.append("source.url or source.document")
    if src.get("document") and src.get("page") is None:
        gaps.append("source.page")
    gaps += [f"source.{k}" for k in ("publisher", "published") if not src.get(k)]
    return gaps

def validate_submission(sub, backend):
    """Errors a subagent must fix before its findings count. Shape first, then provenance."""
    errors = []
    for i, f in enumerate(sub.get("findings", [])):
        src = f.get("source") or {}
        if not (src.get("url") or src.get("document")):
            errors.append(f"finding {i}: no url or document")
        elif not backend.known_source(src):
            errors.append(f"finding {i}: source not found in the corpus (cite only what you read): {src}")
        if src.get("document") and src.get("page") is None:
            errors.append(f"finding {i}: document citation without a page")
        if not f.get("evidence", "").strip():
            errors.append(f"finding {i}: empty evidence excerpt")
        if not src.get("published"):
            errors.append(f"finding {i}: no publication date")
    return errors


def flatten(findings):
    """The anti-pattern: findings pasted as prose. The numbers survive; which source said which does not."""
    return " ".join(f["claim"] for f in findings) + " Sources: " + \
        ", ".join(sorted({f["source"].get("publisher", "?") for f in findings})) + "."


def unattributed_claims(report):
    """Every established claim and every contested position must carry at least one source."""
    bad = []
    for s in report.get("sections", []):
        bad += [c["claim"] for c in s.get("established", []) if not c.get("sources")]
        for q in s.get("contested", []):
            bad += [f"{q['question']}: {p['value']}" for p in q.get("positions", []) if not p.get("source")]
    return bad


def thin_or_missing(report):
    return [s["facet"] for s in report.get("sections", []) if s["coverage"] != "covered"] + \
        [f for f in report.get("scope_map", []) if f not in {s["facet"] for s in report.get("sections", [])}]
