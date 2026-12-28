# Stub of client.messages.create returning scripted Message objects (no network).
from anthropic.types import Message, TextBlock, ToolUseBlock, Usage
def msg(blocks, stop):
    return Message(id="m", type="message", role="assistant", model="claude-sonnet-5-5", content=blocks,
                   stop_reason=stop, stop_sequence=None, usage=Usage(input_tokens=1, output_tokens=1))
class Fake:
    def __init__(self, script): self.script=list(script); self.calls=[]
    @property
    def messages(self): return self
    def create(self, **kw):
        self.calls.append(kw); return self.script.pop(0)
