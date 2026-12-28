# Offline tests for recording.py: a recorded run replays exactly, in any thread order, and a changed
# request is refused instead of being served someone else's reply.
import sys
from pathlib import Path

import pytest
from anthropic.types import Message

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import recording  # noqa: E402


def _msg(text):
    return Message.model_validate({"id": "msg_x", "type": "message", "role": "assistant", "model": "claude-haiku-5-5",
                                   "content": [{"type": "text", "text": text}], "stop_reason": "end_turn",
                                   "usage": {"input_tokens": 1, "output_tokens": 1}})


class _Live:
    """Answers each prompt with a reply derived from it, so a mismatched replay is visible."""
    def __init__(self):
        self.messages = self

    def create(self, **kw):
        return _msg("reply to " + kw["messages"][-1]["content"])


@pytest.fixture
def rec_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(recording, "RECORDINGS", tmp_path)
    monkeypatch.setattr(recording, "_instances", {})
    return tmp_path


def test_replay_returns_the_reply_recorded_for_that_request(rec_dir, monkeypatch):
    monkeypatch.setenv("RECORD", "1")
    c = recording.client("t", _Live)
    for q in ("a", "b", "a"):
        c.create(model="m", max_tokens=5, messages=[{"role": "user", "content": q}])
    monkeypatch.delenv("RECORD")
    monkeypatch.setenv("REPLAY", "1")
    monkeypatch.setattr(recording, "_instances", {})
    r = recording.client("t", lambda: pytest.fail("a replay must not build a live client"))
    # asked in a different order than recorded: each request still gets its own reply
    for q in ("b", "a", "a"):
        out = r.create(model="m", max_tokens=5, messages=[{"role": "user", "content": q}])
        assert out.content[0].text == "reply to " + q


def test_a_changed_request_is_refused(rec_dir, monkeypatch):
    monkeypatch.setenv("RECORD", "1")
    recording.client("t", _Live).create(model="m", max_tokens=5, messages=[{"role": "user", "content": "a"}])
    monkeypatch.delenv("RECORD")
    monkeypatch.setenv("REPLAY", "1")
    monkeypatch.setattr(recording, "_instances", {})
    with pytest.raises(SystemExit):
        recording.client("t", _Live).create(model="m", max_tokens=6, messages=[{"role": "user", "content": "a"}])
