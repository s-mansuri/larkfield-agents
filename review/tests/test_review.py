"""Offline tests for the reviewer. No network: every client here is a stub."""

import pytest
from anthropic.types import Message, TextBlock, ThinkingBlock, ToolUseBlock, Usage

from review import criteria, few_shot, review, schema
from review.dismissals import dismissal_report
from review.lint import lint_finding
from review.mock import CRITERIA, VAGUE
from review.score import load_planted, score


def msg(blocks, stop="tool_use"):
    return Message(id="m", type="message", role="assistant", model="claude-opus-5-5",
                   content=blocks, stop_reason=stop, stop_sequence=None,
                   usage=Usage(input_tokens=1, output_tokens=1))


class Stub:
    def __init__(self, response):
        self.response, self.calls = response, []

    @property
    def messages(self):
        return self

    def create(self, **kw):
        self.calls.append(kw)
        return self.response


def tool_block(findings):
    return ToolUseBlock(id="t", type="tool_use", name="report_findings", input={"findings": findings})


# --- 4.1 criteria -----------------------------------------------------------

def test_vague_prompt_contains_the_three_ineffective_instructions():
    for phrase in ("Be conservative", "only report high-confidence", "comments are accurate"):
        assert phrase in criteria.VAGUE_PROMPT


def test_explicit_criteria_name_report_and_skip_and_anchor_severity():
    text = criteria.REVIEW_CRITERIA
    assert "Report ONLY" in text and "Never report:" in text
    for level in ("critical:", "major:", "minor:"):
        assert level in text
    assert "contradicts what the" in text  # the comment criterion is about contradiction


def test_disabling_a_category_reaches_prompt_and_schema():
    text = criteria.build_criteria({"documentation"})
    assert "- documentation:" not in text
    assert "documentation category is switched off" in text
    enum = schema.build_findings_tool({"documentation"})["input_schema"]["properties"][
        "findings"]["items"]["properties"]["category"]["enum"]
    assert "documentation" not in enum and "security" in enum


def test_unknown_category_is_rejected():
    with pytest.raises(ValueError):
        criteria.build_criteria({"docs"})


def test_findings_tool_is_strict_with_no_optional_or_union_fields():
    tool = schema.REPORT_FINDINGS
    item = tool["input_schema"]["properties"]["findings"]["items"]
    assert tool["strict"] is True
    assert set(item["required"]) == set(item["properties"])
    assert item["additionalProperties"] is False
    assert not any(isinstance(p.get("type"), list) for p in item["properties"].values())


# --- the call -----------------------------------------------------------------

def test_call_uses_opus_auto_and_strict_tool():
    stub = Stub(msg([tool_block([])]))
    review.call_review(stub, "p", schema.REPORT_FINDINGS)
    kw = stub.calls[0]
    assert kw["model"] == "claude-opus-5-5"
    assert kw["tool_choice"] == {"type": "auto"}  # forced/any would 400 on Opus 5.5
    assert kw["tools"][0]["strict"] is True
    assert "temperature" not in kw


def test_reads_tool_use_by_type_after_thinking_and_text():
    blocks = [ThinkingBlock(type="thinking", thinking="...", signature="s"),
              TextBlock(type="text", text="Reviewing."), tool_block(CRITERIA[:1])]
    assert review.call_review(Stub(msg(blocks)), "p", schema.REPORT_FINDINGS) == CRITERIA[:1]


def test_text_only_answer_is_an_error_not_an_empty_review():
    stub = Stub(msg([TextBlock(type="text", text="Looks fine to me.")], stop="end_turn"))
    with pytest.raises(review.ReviewError):
        review.call_review(stub, "p", schema.REPORT_FINDINGS)


@pytest.mark.parametrize("stop", ["max_tokens", "refusal"])
def test_early_stop_is_an_error(stop):
    with pytest.raises(review.ReviewError):
        review.call_review(Stub(msg([tool_block([])], stop=stop)), "p", schema.REPORT_FINDINGS)


def test_prompt_puts_numbered_code_before_instructions():
    p = review.build_prompt({"a.py": "x = 1\ny = 2"}, mode="criteria")
    assert p.index('<file path="a.py">') < p.index("Report ONLY")
    assert "  2  y = 2" in p


def test_run_filters_disabled_category_even_if_returned():
    stub = Stub(msg([tool_block(CRITERIA)]))  # includes a documentation finding
    findings, _ = review.run(stub, "criteria", frozenset({"documentation"}))
    assert all(f["category"] != "documentation" for f in findings)


# --- scoring ----------------------------------------------------------------------

def test_planted_ground_truth_resolves_to_single_lines():
    planted = load_planted()
    assert len(planted["defects"]) == 6 and len(planted["bait"]) == 6


def test_score_vague_vs_criteria_on_the_mock_findings():
    planted = load_planted()
    vague, explicit = score(VAGUE, planted), score(CRITERIA, planted)
    assert explicit["precision"] > vague["precision"]
    assert set(vague["false_positives"]) >= {"B1", "B2", "B3", "B6"}
    assert explicit["missed"] == ["P5"]  # the cross-file bug: lesson 6.13's integration pass


def test_disabled_category_leaves_the_recall_base():
    planted = load_planted()
    no_docs = [f for f in CRITERIA if f["category"] != "documentation"]
    assert score(no_docs, planted, disabled={"documentation"})["recall"] == pytest.approx(4 / 5)


# --- 4.2 few-shot -------------------------------------------------------------------

def test_two_to_four_examples_each_with_reasoning_and_at_least_one_empty():
    assert 2 <= len(few_shot.EXAMPLES) <= 4
    assert all(ex["reasoning"] for ex in few_shot.EXAMPLES)
    assert any(ex["findings"] == [] for ex in few_shot.EXAMPLES)  # acceptable pattern


def test_examples_do_not_leak_the_code_under_review():
    target = "\n".join(review.load_files().values())
    for ex in few_shot.EXAMPLES:
        for line in ex["code"].splitlines()[1:]:
            code = line.split("  ", 1)[-1].strip()
            assert code not in target, code


def test_example_findings_validate_against_the_tool_schema_fields():
    item = schema.REPORT_FINDINGS["input_schema"]["properties"]["findings"]["items"]
    for ex in few_shot.EXAMPLES:
        for f in ex["findings"]:
            assert set(f) == set(item["properties"])
            assert not lint_finding(f)


def test_lint_flags_vague_findings_and_passes_concrete_ones():
    assert all(lint_finding(f) for f in VAGUE[:1])
    assert not any(lint_finding(f) for f in CRITERIA)


# --- detected_pattern dismissal analysis ---------------------------------------------

def test_dismissal_report_finds_the_noisy_category_and_pattern():
    outcomes = (
        [{"category": "documentation", "detected_pattern": "loose_docstring", "outcome": "dismissed"}] * 9
        + [{"category": "documentation", "detected_pattern": "contradicting_docstring", "outcome": "accepted"}] * 3
        + [{"category": "security", "detected_pattern": "fstring_sql", "outcome": "accepted"}] * 6
    )
    rep = dismissal_report(outcomes)
    assert rep["disable_candidates"] == ["documentation"]
    assert rep["patterns"][("documentation", "loose_docstring")]["rate"] == 1.0
    assert rep["patterns"][("documentation", "contradicting_docstring")]["rate"] == 0.0


def test_vague_and_criteria_prompts_end_with_the_same_output_instruction():
    # Live run, Opus 5.5: the vague prompt without an explicit "call report_findings" line was
    # answered in text, so the before/after comparison had nothing to score. Both prompts must
    # ask for the tool call in the same words, so they differ only in their criteria.
    from review.criteria import OUTPUT_INSTRUCTION, REVIEW_CRITERIA, VAGUE_PROMPT
    assert VAGUE_PROMPT.endswith(OUTPUT_INSTRUCTION)
    assert REVIEW_CRITERIA.endswith(OUTPUT_INSTRUCTION)
