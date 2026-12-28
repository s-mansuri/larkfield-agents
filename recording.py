"""Record a live run once, replay it offline (MOCK=1 REPLAY=1). Used by the demos outside tool_design/.

    RECORD=1 <live command>           # saves every response to recordings/<name>.jsonl
    MOCK=1 REPLAY=1 <same command>    # replays that run: no key, no network, the same output

MOCK=1 on its own still runs each folder's SCRIPTED rehearsal (fake turns, or the ground truth),
which the offline tests rely on. REPLAY=1 is the recorded real run instead. A missing recording is
an error, never invented output.

Responses are keyed by a fingerprint of the request, not by call order, so a demo that runs its
conversations in parallel threads replays correctly: each conversation's next request includes the
replies it has already been given, so it can only match its own next recorded reply. Identical
requests (run 1 and run 7 of a 20-run rate demo) share a key and are served in recorded order. If
the code has changed since the recording, the request no longer matches and the replay says so.
"""
import hashlib
import json
import os
import threading
from pathlib import Path

RECORDINGS = Path(__file__).resolve().parent / "recordings"


def _plain(obj):
    if hasattr(obj, "model_dump"):
        return obj.model_dump(mode="json", exclude_none=True)
    if isinstance(obj, dict):
        return {k: _plain(v) for k, v in obj.items() if v is not None}
    if isinstance(obj, (list, tuple)):
        return [_plain(v) for v in obj]
    if isinstance(obj, type):
        return f"{obj.__module__}.{obj.__qualname__}"   # e.g. parse(output_format=Invoice)
    return obj


def fingerprint(method, kwargs):
    body = json.dumps({"method": method, **_plain(kwargs)}, sort_keys=True, default=str)
    return hashlib.sha256(body.encode()).hexdigest()[:20]


class ReplayedAPIError(Exception):
    """A recorded API error (for example the 400 for forced tool_choice on Opus 5.5), raised again."""

    def __init__(self, status, message):
        super().__init__(message)
        self.status_code, self.message = status, message


class _Replay:
    def __init__(self, name):
        path = RECORDINGS / f"{name}.jsonl"
        if not path.exists():
            raise SystemExit(f"REPLAY=1 but {path} does not exist: record a live run first (RECORD=1).")
        self._by_key, self._lock = {}, threading.Lock()
        for line in path.read_text().splitlines():
            item = json.loads(line)
            self._by_key.setdefault(item["key"], []).append(item)

    @property
    def messages(self):
        return self

    def _next(self, method, kwargs):
        key = fingerprint(method, kwargs)
        with self._lock:
            queue = self._by_key.get(key)
            if not queue:
                raise SystemExit(f"No recorded response for this {method} request (key {key}). The code or "
                                 "its inputs changed since the recording, or the demo made more calls: re-record.")
            item = queue.pop(0)
        if "error" in item:   # raised again under the SDK's own class name, so the demo prints the same line
            cls = type(item["error"].get("class", "ReplayedAPIError"), (ReplayedAPIError,), {})
            raise cls(item["error"]["status"], item["error"]["message"])
        from anthropic.types import Message
        return Message.model_validate(item["response"])

    def create(self, **kwargs):
        return self._next("create", kwargs)

    def parse(self, *, output_format, **kwargs):
        msg = self._next("parse", dict(kwargs, output_format=output_format))
        text = next(b.text for b in msg.content if b.type == "text")
        msg.parsed_output = output_format.model_validate_json(text)
        return msg


class _Recorder:
    def __init__(self, client, name):
        self._client, self._path, self._lock = client, RECORDINGS / f"{name}.jsonl", threading.Lock()
        RECORDINGS.mkdir(exist_ok=True)
        self._path.write_text("")

    @property
    def messages(self):
        return self

    @property
    def batches(self):   # batch demos are not recorded; pass through so the live run still works
        return self._client.messages.batches

    def _write(self, item):
        with self._lock, self._path.open("a") as f:
            f.write(json.dumps(item) + "\n")

    def _call(self, method, kwargs, fn, exclude=None):
        import anthropic
        key = fingerprint(method, kwargs)
        try:
            resp = fn(**kwargs)
        except anthropic.APIStatusError as e:
            self._write({"key": key, "error": {"status": e.status_code, "message": e.message,
                                               "class": type(e).__name__}})
            raise
        self._write({"key": key, "response": json.loads(resp.model_dump_json(exclude_none=True, exclude=exclude))})
        return resp

    def create(self, **kwargs):
        return self._call("create", kwargs, self._client.messages.create)

    def parse(self, **kwargs):
        return self._call("parse", kwargs, self._client.messages.parse, exclude={"parsed_output"})


_instances = {}


def recording_on():
    return os.environ.get("REPLAY") == "1" or os.environ.get("RECORD") == "1"


def client(name, live_factory):
    """The client a demo should use: a replay (MOCK=1 REPLAY=1), a recorder (RECORD=1), or the live one.
    One instance per recording name per process, so a demo may ask for its client more than once."""
    if os.environ.get("REPLAY") == "1":
        if name not in _instances:
            _instances[name] = _Replay(name)
        return _instances[name]
    if os.environ.get("RECORD") == "1":
        if name not in _instances:
            _instances[name] = _Recorder(live_factory(), name)
        return _instances[name]
    return live_factory()
