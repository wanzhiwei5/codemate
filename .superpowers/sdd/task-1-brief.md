### Task 1: 核心类型定义

**Files:**
- Create: `codemate/core/__init__.py`
- Create: `codemate/core/types.py`
- Test: `tests/test_core_types.py`

**Interfaces:**
- Produces: `ToolCall`, `Usage`, `ModelResponse`, `DeltaToolCall`, `StreamChunk`, `ToolResult`, `ToolDef`, `ToolContext`, `SessionContext`

Complete code for `codemate/core/types.py`:

```python
"""CodeMate 核心类型定义 —— 所有 TypedDict 和 dataclass"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional, TypedDict


class ToolCall(TypedDict):
    id: str
    name: str
    arguments: str                 # JSON 字符串


class Usage(TypedDict):
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int


class ModelResponse(TypedDict):
    content: Optional[str]
    tool_calls: list[ToolCall]
    finish_reason: Optional[str]
    usage: Optional[Usage]


class DeltaToolCall(TypedDict):
    id: Optional[str]
    index: int
    name: Optional[str]
    arguments: str


class StreamChunk(TypedDict):
    delta_content: str
    delta_reasoning: str
    delta_tool_calls: list[DeltaToolCall]
    finish_reason: Optional[str]


class ToolResult(TypedDict):
    ok: bool
    output: str
    needs_confirm: bool           # 默认 False


class ToolDef(TypedDict):
    name: str
    description: str
    parameters: dict


class ToolContext(TypedDict):
    workspace: str
    session_id: str
    security: Optional[object]


@dataclass
class SessionContext:
    session_id: str
    workspace: Path
    config: dict = field(default_factory=dict)
    memory: dict = field(default_factory=dict)
```

Tests for `tests/test_core_types.py`:

```python
"""测试核心类型定义的构造和默认值"""
import json
from pathlib import Path

from codemate.core.types import (
    ToolCall, ToolResult, ToolDef, ToolContext,
    ModelResponse, StreamChunk, DeltaToolCall,
    Usage, SessionContext,
)


def test_tool_result_default_needs_confirm():
    r = ToolResult(ok=True, output="done")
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
```

Steps:
1. Create `codemate/core/__init__.py` (empty file)
2. Write `codemate/core/types.py` with the code above
3. Write `tests/test_core_types.py` with the code above
4. Run `pytest tests/test_core_types.py -v` (Expected: 9 PASS)
5. Commit: `git add codemate/core/__init__.py codemate/core/types.py tests/test_core_types.py` then `git commit -m "feat(core): add core type definitions (TypedDict + SessionContext)"`
