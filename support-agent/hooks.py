from datetime import datetime, timezone

# Whitelist — only these keys are treated as timestamps (never guess-by-shape).
TIMESTAMP_FIELDS = ("created_at", "order_date", "shipped_at")

def _to_iso(value):
    """Parse any supported timestamp shape, re-emit canonical ISO 8601 UTC."""
    if isinstance(value, (int, float)):                       # Unix epoch seconds
        dt = datetime.fromtimestamp(value, tz=timezone.utc)
    else:
        s = str(value).strip()
        try:
            dt = datetime.fromisoformat(s.replace("Z", "+00:00"))            # already-ISO
        except ValueError:
            dt = datetime.strptime(s, "%d/%m/%Y %H:%M")                      # DD/MM local
        if dt.tzinfo is None:                                 # naive -> treat as UTC, never machine-local
            dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

def post_tool_use(tool_name, tool_input, result):
    """PostToolUse hook: normalise timestamp fields before the model sees the result."""
    if isinstance(result, dict):
        result = dict(result)                                 # copy — never mutate the backend's record
        for key in TIMESTAMP_FIELDS:
            if key in result:
                result[key] = _to_iso(result[key])
    return result

REFUND_LIMIT = 500

def pre_tool_use(tool_name, tool_input, state):
    """PreToolUse hook: returns (blocked, substitute_result)."""
    if tool_name == "process_refund":
        if not state.get("verified_customer_id"):          # GATE 1: prerequisite (reads STATE)
            return True, {"status": "blocked",
                          "reason": "Customer identity not verified. Call get_customer first."}
        amount = float(tool_input.get("amount", 0))         # GATE 2: ceiling (reads INPUT)
        if amount > REFUND_LIMIT:
            return True, {"status": "escalated",
                          "handoff": {"customer_id": state["verified_customer_id"],
                                      "order_id": tool_input.get("order_id"),
                                      "refund_amount": amount,
                                      "root_cause": tool_input.get("reason") or "not stated: ask the customer",
                                      "reason": f"Refund ${amount} exceeds ${REFUND_LIMIT} limit",
                                      "recommended_action": "Route to human agent for approval"}}
    return False, None

def record_state(tool_name, result, state):
    """After a tool runs: capture the verified customer ID the prerequisite gate depends on."""
    if tool_name == "get_customer" and isinstance(result, dict) and result.get("verified"):
        state["verified_customer_id"] = result.get("customer_id")
