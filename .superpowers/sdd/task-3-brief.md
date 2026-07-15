### Task 3: 核心协议定义 (ABC)

**Files:**
- Create: `codemate/core/protocols.py`
- Test: `tests/test_protocols.py`

**Interfaces:**
- Consumes: `ToolResult`, `ToolDef`, `ToolContext`, `ModelResponse`, `StreamChunk`, `Usage`, `SessionContext` (from Task 1)
- Produces: `ModelProvider(ABC)`, `ToolProvider(ABC)`, `OutputSink(ABC)`, `Service(ABC)`

Complete code for `codemate/core/protocols.py`:

```python
"""CodeMate 核心协议 —— 4 个抽象基类"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import AsyncIterator
from typing import Optional

from .types import (
    ModelResponse, StreamChunk, ToolContext, ToolDef,
    ToolResult, Usage, SessionContext,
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

    def on_session_start(self, ctx: SessionContext) -> None:
        ...

    def on_session_end(self, ctx: SessionContext) -> None:
        ...

    def on_pre_llm(
        self, messages: list[dict], tools: list[dict],
    ) -> Optional[list[dict]]:
        """可修改 prompt 或返回消息以短路 LLM 调用"""
        return None

    def on_post_llm(
        self, response: ModelResponse,
    ) -> Optional[ModelResponse]:
        """可替换响应用于校验/重试"""
        return None

    def on_pre_tool(self, tool_id: str, name: str, args: dict) -> None:
        ...

    def on_post_tool(self, tool_id: str, name: str, result: ToolResult) -> None:
        ...

    def on_tool_error(self, tool_id: str, name: str, error: Exception) -> None:
        ...

    def describe(self) -> str:
        """返回服务能力描述，由 PromptBuilder 注入 system prompt"""
        return ""
```

Complete tests for `tests/test_protocols.py`:

```python
"""测试核心协议的抽象方法签名和默认实现"""

import pytest
from codemate.core.protocols import ModelProvider, ToolProvider, OutputSink, Service
from codemate.core.types import (
    ToolResult, ToolDef, ToolContext, ModelResponse,
    StreamChunk, Usage, SessionContext,
)


class TestModelProvider:
    def test_cannot_instantiate_directly(self):
        with pytest.raises(TypeError):
            ModelProvider()

    def test_subclass_must_implement_chat(self):
        class Incomplete(ModelProvider):
            pass
        with pytest.raises(TypeError):
            Incomplete()


class TestToolProvider:
    def test_default_prefix_is_empty(self):
        class MyProvider(ToolProvider):
            def definitions(self):
                return []
            async def execute(self, name, args, ctx):
                return ToolResult(ok=True, output="ok")
        p = MyProvider()
        assert p.prefix == ""

    def test_definitions_must_be_implemented(self):
        with pytest.raises(TypeError):
            ToolProvider()


class TestOutputSink:
    def test_default_methods_do_not_raise(self):
        class MySink(OutputSink):
            pass
        sink = MySink()
        sink.on_reasoning("think")
        sink.on_text("hello")
        sink.on_tool_start("id1", "read", {"path": "x"})
        sink.on_tool_result("id1", "read", ToolResult(ok=True, output="ok"))
        sink.on_tool_error("id1", "read", Exception("fail"))
        sink.on_error("general error")
        sink.on_finish(Usage(prompt_tokens=1, completion_tokens=1, total_tokens=2))


class TestService:
    def test_default_describe_returns_empty(self):
        class MyService(Service):
            pass
        svc = MyService()
        assert svc.describe() == ""

    def test_default_on_pre_llm_returns_none(self):
        class MyService(Service):
            pass
        svc = MyService()
        assert svc.on_pre_llm([], []) is None

    def test_default_on_post_llm_returns_none(self):
        class MyService(Service):
            pass
        svc = MyService()
        resp = ModelResponse(content="ok", tool_calls=[], finish_reason="stop", usage=None)
        assert svc.on_post_llm(resp) is None
```

Steps:
1. Write `codemate/core/protocols.py` with the code above
2. Write `tests/test_protocols.py` with the code above
3. Run `pytest tests/test_protocols.py -v` (Expected: 8 PASS)
4. Commit: `git add codemate/core/protocols.py tests/test_protocols.py` then `git commit -m "feat(core): add core protocol ABCs (ModelProvider, ToolProvider, OutputSink, Service)"`
