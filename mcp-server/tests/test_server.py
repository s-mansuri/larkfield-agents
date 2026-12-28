"""Offline tests for larkfield-orders: the real MCP client talks to the real server, in process or over stdio."""
import importlib
import json
import os
import sys
from pathlib import Path

import anyio
import pytest
from mcp import Client, StdioServerParameters

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def load_server(**env):
    """Fresh import so env-driven settings (descriptions, access mode) and the flaky-order memory reset."""
    for k, v in env.items():
        os.environ[k] = v
    import larkfield_orders.server as server
    return importlib.reload(server)


def envelope(result):
    text = next(b.text for b in result.content if b.type == "text")
    return json.loads(text)


async def call(server, name, args):
    async with Client(server.mcp) as client:
        return await client.call_tool(name, args)


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    monkeypatch.setenv("LARKFIELD_TODAY", "2026-10-12")
    monkeypatch.setenv("LARKFIELD_ACCESS", "read-write")
    monkeypatch.setenv("LARKFIELD_DESCRIPTIONS", "full")


def run(coro_fn, *a):
    return anyio.run(coro_fn, *a)


def test_lists_three_tools_two_resources_one_prompt():
    server = load_server()

    async def go():
        async with Client(server.mcp) as c:
            tools = {t.name: t for t in (await c.list_tools()).tools}
            resources = {str(r.uri) for r in (await c.list_resources()).resources}
            prompts = {p.name for p in (await c.list_prompts()).prompts}
            return tools, resources, prompts
    tools, resources, prompts = run(go)
    assert set(tools) == {"lookup_order", "list_customer_orders", "request_refund"}
    assert "exports/" in tools["lookup_order"].description          # the full description names the trap
    assert resources == {"larkfield://policies/refunds", "larkfield://orders/index"}
    assert prompts == {"refund_triage"}


def test_minimal_descriptions_mode():
    server = load_server(LARKFIELD_DESCRIPTIONS="minimal")

    async def go():
        async with Client(server.mcp) as c:
            return {t.name: t.description for t in (await c.list_tools()).tools}
    assert run(go)["lookup_order"] == "Look up an order."


def test_success_has_text_and_structured_content():
    server = load_server()
    r = run(call, server, "lookup_order", {"order_id": "#12345"})
    assert r.is_error is False
    assert envelope(r)["status"] == "delivered"
    assert r.structured_content["order_id"] == "12345"


def test_valid_empty_is_not_an_error():
    server = load_server()
    r = run(call, server, "lookup_order", {"order_id": "99999"})
    assert r.is_error is False and envelope(r) == {"found": False, "order_id": "99999"}
    r = run(call, server, "list_customer_orders", {"customer_id": "C-0417"})
    assert r.is_error is False and envelope(r)["orders"] == []


def test_validation_error_is_structured_and_not_retryable():
    server = load_server()
    r = run(call, server, "lookup_order", {"order_id": "ORD-12"})
    assert r.is_error is True
    e = envelope(r)
    assert e["errorCategory"] == "validation" and e["isRetryable"] is False


def test_transient_then_success_on_retry():
    server = load_server()

    async def go():
        async with Client(server.mcp) as c:
            first = await c.call_tool("lookup_order", {"order_id": "77777"})
            second = await c.call_tool("lookup_order", {"order_id": "77777"})
            return first, second
    first, second = run(go)
    assert first.is_error and envelope(first)["isRetryable"] is True
    assert envelope(first)["errorCategory"] == "transient"
    assert second.is_error is False and envelope(second)["status"] == "in_transit"


def test_business_errors_carry_customer_message():
    server = load_server()
    expired = envelope(run(call, server, "request_refund", {"order_id": "12345", "amount_usd": 50, "reason": "faulty"}))
    assert expired["errorCategory"] == "business" and expired["isRetryable"] is False
    assert "30-day" in expired["customerMessage"]
    ceiling = envelope(run(call, server, "request_refund", {"order_id": "55501", "amount_usd": 1299, "reason": "faulty"}))
    assert ceiling["errorCategory"] == "business" and "approval" in ceiling["message"]


def test_refund_success_inside_window_and_ceiling():
    server = load_server()
    r = run(call, server, "request_refund", {"order_id": "60210", "amount_usd": 89.0, "reason": "faulty"})
    assert r.is_error is False and envelope(r)["refund_id"] == "R-60210-001"


def test_permission_error_on_read_only_key():
    server = load_server(LARKFIELD_ACCESS="read-only")
    e = envelope(run(call, server, "request_refund", {"order_id": "60210", "amount_usd": 10, "reason": "x"}))
    assert e["errorCategory"] == "permission" and e["isRetryable"] is False


def test_resource_reads():
    server = load_server()

    async def go():
        async with Client(server.mcp) as c:
            pol = await c.read_resource("larkfield://policies/refunds")
            idx = await c.read_resource("larkfield://orders/index")
            return pol.contents[0].text, json.loads(idx.contents[0].text)
    policy, index = run(go)
    assert "30 days" in policy and "500" in policy
    assert {o["order_id"] for o in index} == {"12345", "55501", "60210", "60388", "77777"}


def test_v0_uniform_error_gives_the_agent_nothing():
    """The BEFORE: an exception that escapes the tool arrives as a bare, uncategorised message."""
    import larkfield_orders.server_v0 as v0
    r = run(call, v0, "request_refund", {"order_id": "12345", "amount_usd": 50, "reason": "faulty"})
    assert r.is_error is True
    text = next(b.text for b in r.content if b.type == "text")
    assert text.startswith("Error executing tool request_refund")
    with pytest.raises(json.JSONDecodeError):
        json.loads(text)                                     # no envelope: nothing to branch on


def test_stdio_end_to_end():
    """Launch the server the way Claude Code does (a subprocess on stdio) and call it."""
    params = StdioServerParameters(command=sys.executable, args=["-m", "larkfield_orders"], cwd=str(ROOT),
                                   env={**os.environ, "LARKFIELD_ACCESS": "read-only"})

    async def go():
        async with Client(params) as c:
            return await c.call_tool("request_refund", {"order_id": "60210", "amount_usd": 10, "reason": "x"})
    r = run(go)
    assert r.is_error is True and envelope(r)["errorCategory"] == "permission"


def test_mcp_json_has_no_literal_secret():
    cfg = json.loads((ROOT / ".mcp.json").read_text())
    gh = cfg["mcpServers"]["github"]
    assert gh["headers"]["Authorization"] == "Bearer ${GITHUB_TOKEN}"
    lark = cfg["mcpServers"]["larkfield-orders"]
    assert lark["env"]["LARKFIELD_ACCESS"] == "${LARKFIELD_ACCESS:-read-only}"   # safe default for the team
    assert "ghp_" not in json.dumps(cfg) and "github_pat_" not in json.dumps(cfg)


def test_valid_refund_hits_transient_then_succeeds():
    """Lesson 3.7 (redesigned after the live run): a request the policy allows reaches the error path."""
    server = load_server()
    first = run(call, server, "request_refund", {"order_id": "60388", "amount_usd": 64.0, "reason": "broken"})
    e = envelope(first)
    assert first.is_error is True and e["errorCategory"] == "transient" and e["isRetryable"] is True
    second = run(call, server, "request_refund", {"order_id": "60388", "amount_usd": 64.0, "reason": "broken"})
    assert second.is_error is False and envelope(second)["refund_id"] == "R-60388-001"
