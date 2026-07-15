"""测试 Agent 核心循环和 StreamCollator"""

import pytest
from codemate.core.agent import StreamCollator
from codemate.core.types import StreamChunk, DeltaToolCall


class TestStreamCollator:
    def test_single_text_chunk(self):
        c = StreamCollator()
        c.feed(StreamChunk(
            delta_content="Hello, ", delta_reasoning="",
            delta_tool_calls=[], finish_reason=None,
        ))
        c.feed(StreamChunk(
            delta_content="world!", delta_reasoning="",
            delta_tool_calls=[], finish_reason="stop",
        ))
        content, bufs, finish, _ = c.result()
        assert content == "Hello, world!"
        assert finish == "stop"
        assert bufs == {}

    def test_stream_with_reasoning(self):
        c = StreamCollator()
        c.feed(StreamChunk(
            delta_content="", delta_reasoning="Let me think",
            delta_tool_calls=[], finish_reason=None,
        ))
        assert "".join(c.reasoning_parts) == "Let me think"

    def test_parallel_tool_calls(self):
        c = StreamCollator()
        c.feed(StreamChunk(
            delta_content="", delta_reasoning="",
            delta_tool_calls=[
                DeltaToolCall(id="call_0", index=0, name="read_file", arguments='{"path": '),
                DeltaToolCall(id="call_1", index=1, name="read_file", arguments='{"path": '),
            ],
            finish_reason=None,
        ))
        c.feed(StreamChunk(
            delta_content="", delta_reasoning="",
            delta_tool_calls=[
                DeltaToolCall(id=None, index=0, name=None, arguments='"a.py"}'),
                DeltaToolCall(id=None, index=1, name=None, arguments='"b.py"}'),
            ],
            finish_reason="tool_calls",
        ))
        _, bufs, finish, _ = c.result()
        assert finish == "tool_calls"
        assert len(bufs) == 2
        assert bufs[0]["name"] == "read_file"
        assert bufs[0]["id"] == "call_0"
        assert '"a.py"}' in bufs[0]["arguments"]
        assert bufs[1]["name"] == "read_file"
        assert bufs[1]["id"] == "call_1"
        assert '"b.py"}' in bufs[1]["arguments"]

    def test_tool_call_without_id_uses_none(self):
        c = StreamCollator()
        c.feed(StreamChunk(
            delta_content="", delta_reasoning="",
            delta_tool_calls=[
                DeltaToolCall(id=None, index=0, name="search", arguments='{"q":"test"}'),
            ],
            finish_reason=None,
        ))
        _, bufs, _, _ = c.result()
        assert bufs[0]["id"] is None

    def test_empty_stream(self):
        c = StreamCollator()
        content, bufs, finish, _ = c.result()
        assert content == ""
        assert bufs == {}
        assert finish is None
