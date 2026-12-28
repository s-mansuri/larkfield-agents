"""Shared harness for Module 3's tool-design demos (lessons 3.2, 3.3, 3.8, 3.9).

- get_client(): the real Anthropic client, or a replay client when MOCK=1.
  RECORD=1 saves every live response to recordings/<name>.jsonl so learners without a key can replay
  the exact run shown on screen. Until a live run has been recorded, MOCK=1 has nothing to replay and
  says so; it never invents output.
- first_tool(): which tool (if any) the model chose on its first turn.
- route_eval(): run labelled cases N times and report the misroute rate.
"""
import json
import os
from collections import Counter
from pathlib import Path

def _load_api_key():
    """Set ANTHROPIC_API_KEY, and nothing else, from larkfield-agents/.env if it is not already set.

    Never a bare load_dotenv(): that walks up the tree and loads every variable in any parent .env.
    MOCK=1 runs need no key, so this does nothing for them.
    """
    import os
    from pathlib import Path
    if os.environ.get("MOCK") == "1" or os.environ.get("ANTHROPIC_API_KEY"):
        return
    root = next((d for d in Path(__file__).resolve().parents if (d / "requirements.txt").is_file()), None)
    env = root / ".env" if root else None
    if env and env.is_file():
        for line in env.read_text().splitlines():
            if line.startswith("ANTHROPIC_API_KEY="):
                os.environ["ANTHROPIC_API_KEY"] = line.split("=", 1)[1].strip().strip("'\"")
                return


RECORDINGS = Path(__file__).parent / "recordings"


class ReplayedAPIError(Exception):
    """A recorded API error (e.g. the 400 for forced tool_choice on Sonnet 5.5), raised again on replay."""

    def __init__(self, status, message):
        super().__init__(message)
        self.status_code, self.message = status, message


class _Replay:
    """Replays recorded Message objects in order, for MOCK=1."""

    def __init__(self, name):
        path = RECORDINGS / f"{name}.jsonl"
        if not path.exists():
            raise SystemExit(f"MOCK=1 but {path} does not exist yet: record a live run first (RECORD=1).")
        self._script = [json.loads(line) for line in path.read_text().splitlines()]

    @property
    def messages(self):
        return self

    def create(self, **kwargs):
        if not self._script:
            raise SystemExit("Recording exhausted: the demo made more calls than the recorded run.")
        from anthropic.types import Message
        item = self._script.pop(0)
        if "_error" in item:
            raise ReplayedAPIError(item["_error"]["status"], item["_error"]["message"])
        return Message.model_validate(item)

    def parse(self, *, output_format, **kwargs):
        """Replay a structured-output call: the recorded text block is re-validated against the model."""
        msg = self.create(**kwargs)
        text = next(b.text for b in msg.content if b.type == "text")
        msg.parsed_output = output_format.model_validate_json(text)   # attribute set for the demo's print
        return msg


class _Recorder:
    """Wraps the real client and appends each response to recordings/<name>.jsonl."""

    def __init__(self, client, name):
        self._client, self._path = client, RECORDINGS / f"{name}.jsonl"
        RECORDINGS.mkdir(exist_ok=True)
        self._path.write_text("")

    @property
    def messages(self):
        return self

    def create(self, **kwargs):
        import anthropic
        try:
            resp = self._client.messages.create(**kwargs)
        except anthropic.APIStatusError as e:
            with self._path.open("a") as f:
                f.write(json.dumps({"_error": {"status": e.status_code, "message": e.message}}) + "\n")
            raise
        with self._path.open("a") as f:
            f.write(resp.model_dump_json(exclude_none=True) + "\n")
        return resp

    def parse(self, **kwargs):
        resp = self._client.messages.parse(**kwargs)
        with self._path.open("a") as f:
            f.write(resp.model_dump_json(exclude_none=True, exclude={"parsed_output"}) + "\n")
        return resp


def get_client(name):
    # RECORDING=<suffix> selects a second recording, e.g. RECORDING=haiku-n20 for the 20-run rate demo.
    if os.environ.get("RECORDING"):
        name = f"{name}-{os.environ['RECORDING']}"
    if os.environ.get("MOCK") == "1":
        return _Replay(name)
    import anthropic
    _load_api_key()
    client = anthropic.Anthropic()
    return _Recorder(client, name) if os.environ.get("RECORD") == "1" else client


def tool_calls(response):
    """Names of every tool_use block, read by type (never content[0])."""
    return [b.name for b in response.content if b.type == "tool_use"]


def first_tool(client, *, model, tools, query, system=None, tool_choice=None, max_tokens=512):
    kwargs = dict(model=model, max_tokens=max_tokens, tools=tools,
                  messages=[{"role": "user", "content": query}])
    if system:
        kwargs["system"] = system
    if tool_choice:
        kwargs["tool_choice"] = tool_choice
    resp = client.messages.create(**kwargs)
    calls = tool_calls(resp)
    return (calls[0] if calls else None), resp


def route_eval(client, *, label, model, tools, cases, system=None, repeats=3):
    """cases: [{"id", "query", "expect": tool_name | None}]. Prints one line per case, returns misroute rate."""
    misroutes, total = 0, 0
    print(f"\n== {label}  ({model}, {repeats} runs per case)")
    for case in cases:
        picks = Counter()
        for _ in range(repeats):
            name, _resp = first_tool(client, model=model, tools=tools, query=case["query"], system=system)
            picks[name or "(text)"] += 1
        wrong = sum(n for pick, n in picks.items() if pick != (case["expect"] or "(text)"))
        misroutes, total = misroutes + wrong, total + repeats
        mark = "ok " if wrong == 0 else "MIS"
        print(f"  {mark} {case['id']:<22} expect={case['expect'] or '(text)':<28} got={dict(picks)}")
    rate = misroutes / total if total else 0.0
    print(f"  misroutes: {misroutes}/{total} ({rate:.0%})")
    return rate
