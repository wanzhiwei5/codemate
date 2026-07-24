"""CodeMate 核心类型定义 —— 所有 TypedDict 和 dataclass"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import TypedDict


class ToolCall(TypedDict):
    id: str
    name: str
    arguments: str                 # JSON 字符串


class Usage(TypedDict):
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int


class ModelResponse(TypedDict):
    content: str | None
    tool_calls: list[ToolCall]
    finish_reason: str | None
    usage: Usage | None


class DeltaToolCall(TypedDict):
    id: str | None
    index: int
    name: str | None
    arguments: str


class StreamChunk(TypedDict, total=False):
    delta_content: str
    delta_reasoning: str
    delta_tool_calls: list[DeltaToolCall]
    finish_reason: str | None
    usage: dict | None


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
    security: object | None
    memory_manager: object | None


@dataclass
class SessionContext:
    session_id: str
    workspace: Path
    config: dict = field(default_factory=dict)
    memory: dict = field(default_factory=dict)
