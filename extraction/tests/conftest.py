import pytest
from anthropic.types import Message, TextBlock, ThinkingBlock, ToolUseBlock, Usage


def msg(blocks, stop="tool_use"):
    return Message(id="m", type="message", role="assistant", model="claude-haiku-5-5",
                   content=blocks, stop_reason=stop, stop_sequence=None,
                   usage=Usage(input_tokens=1, output_tokens=1))


def tool(name, data, id="t1"):
    return ToolUseBlock(id=id, type="tool_use", name=name, input=data)


def text(s):
    return TextBlock(type="text", text=s)


def thinking():
    return ThinkingBlock(type="thinking", thinking="...", signature="sig")


class Stub:
    """Scripted messages.create: returns the queued responses in order, records calls."""

    def __init__(self, *responses):
        self.queue, self.calls = list(responses), []

    @property
    def messages(self):
        return self

    def create(self, **kw):
        self.calls.append(kw)
        return self.queue.pop(0)


@pytest.fixture
def stub():
    return Stub
