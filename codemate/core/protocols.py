"""CodeMate 核心协议 —— 4 个抽象基类"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import AsyncIterator

from .types import (
    ModelResponse,
    SessionContext,
    StreamChunk,
    ToolContext,
    ToolDef,
    ToolResult,
    Usage,
)


class ModelProvider(ABC):
    """LLM 模型适配器"""

    @abstractmethod
    async def chat(
        self, messages: list[dict], tools: list[dict],
    ) -> ModelResponse:
        """同步返回完整响应"""
        ...

    @abstractmethod
    async def chat_stream(
        self, messages: list[dict], tools: list[dict],
    ) -> AsyncIterator[StreamChunk]:
        """流式返回响应块"""
        ...


class ToolProvider(ABC):
    """工具来源 —— 内置工具和 MCP 工具统一接口"""

    prefix: str = ""

    @abstractmethod
    def definitions(self) -> list[ToolDef]:
        """返回不带前缀的原始工具定义列表"""
        ...

    @abstractmethod
    async def execute(
        self, name: str, args: dict, ctx: ToolContext,
    ) -> ToolResult:
        """执行工具，name 为不带前缀的原始名"""
        ...


class OutputSink(ABC):
    """输出目标 —— 解耦 Agent 循环和终端输出"""

    def on_reasoning(self, chunk: str) -> None:
        ...

    def on_text(self, chunk: str) -> None:
        ...

    def on_tool_start(self, tool_id: str, name: str, args: dict) -> None:
        ...

    def on_tool_result(self, tool_id: str, name: str, result: ToolResult) -> None:
        ...

    def on_tool_error(self, tool_id: str, name: str, error: Exception) -> None:
        ...

    def on_error(self, error: str) -> None:
        ...

    def on_finish(self, usage: Usage) -> None:
        ...


class Service(ABC):
    """生命周期钩子 —— 在 Agent Loop 的关键节点注入行为"""

    async def on_session_start(self, ctx: SessionContext) -> None:
        ...

    async def on_session_end(self, ctx: SessionContext) -> None:
        ...

    async def on_pre_llm(
        self, messages: list[dict], tools: list[dict],
    ) -> list[dict] | None:
        """可修改 prompt 或返回消息以短路 LLM 调用"""
        return None

    async def on_post_llm(
        self, response: ModelResponse,
    ) -> ModelResponse | None:
        """可替换响应用于校验/重试"""
        return None

    async def on_pre_tool(self, tool_id: str, name: str, args: dict) -> None:
        ...

    async def on_post_tool(self, tool_id: str, name: str, result: ToolResult) -> None:
        ...

    async def on_tool_error(self, tool_id: str, name: str, error: Exception) -> None:
        ...

    def describe(self) -> str:
        """返回服务能力描述，由 PromptBuilder 注入 system prompt"""
        return ""
