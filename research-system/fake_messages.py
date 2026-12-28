# A scripted stand-in for client.messages.create (no network). Used by MOCK=1 runs and the tests.
# Each scripted reply is either a Message or a plain string (wrapped as one text block, end_turn).
from anthropic.types import Message, TextBlock, Usage


def text_message(text, stop_reason="end_turn", model="claude-opus-5-5"):
    return Message(id="msg_fake", type="message", role="assistant", model=model,
                   content=[TextBlock(type="text", text=text)], stop_reason=stop_reason,
                   stop_sequence=None, usage=Usage(input_tokens=1, output_tokens=1))


class FakeClient:
    def __init__(self, script):
        self.script = list(script)
        self.calls = []

    @property
    def messages(self):
        return self

    def create(self, **kwargs):
        self.calls.append(kwargs)
        reply = self.script.pop(0)
        return text_message(reply) if isinstance(reply, str) else reply
