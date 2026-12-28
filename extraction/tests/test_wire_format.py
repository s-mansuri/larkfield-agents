"""Send our requests through the real SDK into a local transport (no network).

Checks that what the SDK actually serialises is what the lessons say it sends:
strict on the tool, tool_choice, output_config.format, and batch request bodies.
The fake key below never leaves this process.
"""

import json

import anthropic
import httpx2 as httpx  # the anthropic SDK (1.x) ships its own httpx fork

from extraction import batch, choose, extract

MESSAGE = {
    "id": "msg_1", "type": "message", "role": "assistant", "model": "claude-haiku-5-5",
    "content": [{"type": "tool_use", "id": "t", "name": "extract_invoice",
                 "input": {"supplier_name": "X", "currency": "AED", "line_items": []}}],
    "stop_reason": "tool_use", "stop_sequence": None, "usage": {"input_tokens": 1, "output_tokens": 1},
}
BATCH = {"id": "msgbatch_1", "type": "message_batch", "processing_status": "in_progress",
         "request_counts": {"processing": 1, "succeeded": 0, "errored": 0, "canceled": 0, "expired": 0},
         "created_at": "2026-10-12T00:00:00Z", "expires_at": "2026-10-13T00:00:00Z",
         "ended_at": None, "cancel_initiated_at": None, "archived_at": None, "results_url": None}


def client(sent):
    def handler(request):
        sent.append((request.url.path, json.loads(request.content)))
        return httpx.Response(200, json=BATCH if request.url.path.endswith("/batches") else MESSAGE)

    return anthropic.Anthropic(api_key="sk-test-offline", base_url="http://offline.test",
                               http_client=httpx.Client(transport=httpx.MockTransport(handler)))


def test_forced_tool_request_on_the_wire():
    sent = []
    extract.extract_tool(client(sent), "doc")
    path, body = sent[0]
    assert path == "/v1/messages"
    assert body["tool_choice"] == {"type": "tool", "name": "extract_invoice"}
    assert body["tools"][0]["strict"] is True and body["model"] == "claude-haiku-5-5"


def test_any_with_two_tools_on_the_wire():
    sent = []
    choose.extract_unknown_any(client(sent), "doc")
    assert sent[0][1]["tool_choice"] == {"type": "any"} and len(sent[0][1]["tools"]) == 2


def test_output_config_on_the_wire():
    sent = []
    MESSAGE_TEXT = {**MESSAGE, "content": [{"type": "text", "text": '{"supplier_name": "X"}'}], "stop_reason": "end_turn"}

    def handler(request):
        sent.append(json.loads(request.content))
        return httpx.Response(200, json=MESSAGE_TEXT)

    c = anthropic.Anthropic(api_key="sk-test-offline", base_url="http://offline.test",
                            http_client=httpx.Client(transport=httpx.MockTransport(handler)))
    assert extract.extract_native(c, "doc") == {"supplier_name": "X"}
    assert sent[0]["output_config"]["format"]["type"] == "json_schema"


def test_batch_create_on_the_wire():
    sent = []
    bid = batch.submit(client(sent), batch.build_requests({"inv-1": "doc one", "inv-2": "doc two"}))
    path, body = sent[0]
    assert bid == "msgbatch_1" and path == "/v1/messages/batches"
    assert [r["custom_id"] for r in body["requests"]] == ["inv-1", "inv-2"]
    assert body["requests"][0]["params"]["tool_choice"] == {"type": "any"}
