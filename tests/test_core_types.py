"""测试核心类型定义的构造和默认值"""
import json
from pathlib import Path

from codemate.core.types import (
    ToolCall, ToolResult, ToolDef, ToolContext,
    ModelResponse, StreamChunk, DeltaToolCall,
    Usage, SessionContext,
)


def test_tool_result_default_needs_confirm():
    r = ToolResult(ok=True, output="done", needs_confirm=False)
    assert r["ok"] is True
    assert r["output"] == "done"
    assert r["needs_confirm"] is False


def test_tool_result_with_confirm():
    r = ToolResult(ok=True, output="danger", needs_confirm=True)
    assert r["needs_confirm"] is True


def test_tool_call_structure():
    tc = ToolCall(id="call_1", name="read_file", arguments='{"path": "src/main.py"}')
    assert tc["id"] == "call_1"
    assert tc["name"] == "read_file"
    args = json.loads(tc["arguments"])
    assert args["path"] == "src/main.py"


def test_delta_tool_call():
    dtc = DeltaToolCall(id=None, index=0, name="read_file", arguments='{"path":')
    assert dtc["index"] == 0
    assert dtc["name"] == "read_file"
    assert dtc["id"] is None


def test_stream_chunk():
    chunk = StreamChunk(
        delta_content="Hello",
        delta_reasoning="Let me think...",
        delta_tool_calls=[],
        finish_reason=None,
    )
    assert chunk["delta_content"] == "Hello"
    assert chunk["delta_reasoning"] == "Let me think..."
    assert chunk["finish_reason"] is None


def test_model_response():
    response = ModelResponse(
        content="Final answer",
        tool_calls=[],
        finish_reason="stop",
        usage=Usage(prompt_tokens=100, completion_tokens=50, total_tokens=150),
    )
    assert response["content"] == "Final answer"
    assert response["finish_reason"] == "stop"
    assert response["usage"]["total_tokens"] == 150


def test_session_context_defaults():
    ctx = SessionContext(session_id="abc123", workspace=Path("/tmp"))
    assert ctx.session_id == "abc123"
    assert ctx.workspace == Path("/tmp")
    assert ctx.config == {}
    assert ctx.memory == {}


def test_tool_context():
    ctx = ToolContext(workspace="/tmp", session_id="s1", security=None)
    assert ctx["workspace"] == "/tmp"
    assert ctx["security"] is None


def test_tool_def():
    td = ToolDef(
        name="read_file",
        description="Read file content",
        parameters={"type": "object", "properties": {"path": {"type": "string"}}},
    )
    assert td["name"] == "read_file"
    assert "path" in td["parameters"]["properties"]
