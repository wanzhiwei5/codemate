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
