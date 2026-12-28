from types import SimpleNamespace

import pytest

from extraction import batch, make_invoices, sla
from extraction.evaluate import evaluate
from extraction.mock import MockClient
from extraction.sample_first import stratified_sample
from extraction.tests.conftest import msg, text, tool


@pytest.fixture(scope="module")
def corpus(tmp_path_factory):
    out = tmp_path_factory.mktemp("batch-100")
    truth = make_invoices.generate(out)
    return out, truth, batch.load_docs(out)


def result(cid, kind, message=None, error_type=None, error_msg=""):
    if kind == "succeeded":
        r = SimpleNamespace(type=kind, message=message)
    elif kind == "errored":
        r = SimpleNamespace(type=kind, error=SimpleNamespace(error=SimpleNamespace(type=error_type, message=error_msg)))
    else:
        r = SimpleNamespace(type=kind)
    return SimpleNamespace(custom_id=cid, result=r)


# --- custom_id ---------------------------------------------------------------------

def test_custom_ids_follow_the_documented_pattern():
    assert batch.custom_id_for("inv 001/2026.txt") == "inv-001-2026-txt"
    assert batch.custom_id_for("x" * 80, part=3).endswith("__p03")
    assert batch.CUSTOM_ID.match(batch.custom_id_for("x" * 80, part=3))
    assert batch.base_id("inv-051-statement__p02") == "inv-051-statement"


def test_corpus_mix_and_unique_ids(corpus):
    _, truth, docs = corpus
    assert len(docs) == 100
    layouts = [t["layout"] for t in truth.values()]
    assert layouts.count("credit") == 4 and layouts.count("mismatch") == 5
    reqs = batch.build_requests(docs)
    ids = [r["custom_id"] for r in reqs]
    assert len(ids) == len(set(ids)) == 100
    p = reqs[0]["params"]
    assert p["model"] == "claude-haiku-5-5" and p["tool_choice"] == {"type": "any"}
    assert not {"temperature", "stream"} & set(p)


# --- results in any order ---------------------------------------------------------------

def test_results_are_joined_by_custom_id_not_position():
    docs = {"a": "A", "b": "B"}
    ra = {"supplier_name": "A", "currency": "AED", "line_items": []}
    rb = {"supplier_name": "B", "currency": "AED", "line_items": []}
    results = [result("b", "succeeded", msg([tool("extract_invoice", rb)])),
               result("a", "succeeded", msg([tool("extract_invoice", ra)]))]
    records, failures = batch.collect(results, docs)
    assert records["a"]["record"]["supplier_name"] == "A" and records["b"]["record"]["supplier_name"] == "B"
    assert failures == {}


@pytest.mark.parametrize("res,status", [
    (result("x", "errored", error_type="invalid_request_error", error_msg="bad"), "fix"),
    (result("x", "errored", error_type="api_error"), "resend"),
    (result("x", "expired"), "resend"),
    (result("x", "canceled"), "resend"),
    (result("x", "succeeded", msg([], stop="max_tokens")), "chunk"),
    (result("x", "succeeded", msg([text("hello")], stop="end_turn")), "no_tool"),
])
def test_every_result_type_is_classified(res, status):
    assert batch.classify(res)[0] == status


def test_only_failures_are_resubmitted_and_each_as_its_status_needs(corpus):
    _, _, docs = corpus
    statement = next(d for d in docs if d.endswith("statement"))
    table = next(d for d in docs if d.endswith("table"))
    failures = {statement: ("chunk", None), table: ("resend", "overloaded_error"),
                "inv-002-credit": ("fix", "tools.0: invalid schema")}
    reqs = batch.resubmission_requests(failures, {**docs, "inv-002-credit": "x"})
    ids = [r["custom_id"] for r in reqs]
    assert table in ids
    assert all(i.startswith(statement + "__p") for i in ids if i != table)
    assert "inv-002-credit" not in ids  # a non-size invalid request needs a person first
    assert len(reqs) < len(docs)


def test_chunks_keep_the_header_and_cover_every_page(corpus):
    _, _, docs = corpus
    doc = docs[next(d for d in docs if d.endswith("statement"))]
    chunks = batch.chunk_document(doc)
    assert len(chunks) == 7
    assert all(c.startswith("EMIRATES PACKAGING") and "LH-PO-56999" in c for c in chunks)
    assert sum(c.count("--- Page") for c in chunks) == 40
    assert "TOTAL AED" in chunks[-1] and "TOTAL AED" not in chunks[0]


def test_full_mock_run_out_of_order_with_chunked_resubmission(corpus):
    out, truth, docs = corpus
    client = MockClient()
    client.truth.update({docs[d]: (d, t) for d, t in truth.items()})
    first = batch.submit(client, batch.build_requests(docs))
    records, failures = batch.collect(client.messages.batches.results(first), docs)
    assert len(records) == 99 and list(failures.values()) == [("chunk", None)]
    second = batch.submit(client, batch.resubmission_requests(failures, docs))
    more, failures = batch.collect(client.messages.batches.results(second), docs)
    records.update(more)
    assert failures == {} and len(records) == 100
    report = evaluate(records, truth)
    assert report["per_field"]["line_values"] == 1.0  # merged statement matches truth
    assert sum(r["record"].get("conflict_detected", False) for r in records.values()) == 5


def test_stratified_sample_covers_every_layout(corpus):
    _, truth, _ = corpus
    picked = stratified_sample(truth, size=12)
    assert len(picked) == 12
    assert {truth[d]["layout"] for d in picked} == {t["layout"] for t in truth.values()}


# --- SLA arithmetic -------------------------------------------------------------------------

def test_thirty_hour_sla_with_24_hour_batches():
    assert sla.max_interval(30) == 6
    assert sla.max_interval(30, margin_hours=2) == 4  # the exam guide's 4-hour windows
    assert sla.worst_case_hours(6) == 30


def test_resubmitting_failures_as_a_batch_breaks_the_sla():
    assert sla.worst_case_hours(4, margin_hours=2, resubmit_batches=1) == 54


def test_an_sla_shorter_than_the_batch_window_means_synchronous():
    with pytest.raises(ValueError, match="synchronous"):
        sla.max_interval(20)


def test_empty_lines_with_a_subtotal_go_back_chunked():
    """Seen live: the 1,200-line statement returned a tool call with zero line items and a correct subtotal."""
    docs = {"inv-051-statement": "--- Page 1 of 2 ---\nrow\n--- Page 2 of 2 ---\nrow\n"}
    cut = {"supplier_name": "E", "currency": "AED", "subtotal": 313427.5, "line_items": []}
    records, failures = batch.collect([result("inv-051-statement", "succeeded", msg([tool("extract_invoice", cut)]))], docs)
    assert "inv-051-statement" not in records
    assert failures["inv-051-statement"][0] == "chunk"
    assert batch.resubmission_requests(failures, docs)   # the chunked parts
