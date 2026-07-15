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

    async def test_default_on_pre_llm_returns_none(self):
        class MyService(Service):
            pass
        svc = MyService()
        assert await svc.on_pre_llm([], []) is None

    async def test_default_on_post_llm_returns_none(self):
        class MyService(Service):
            pass
        svc = MyService()
        resp = ModelResponse(content="ok", tool_calls=[], finish_reason="stop", usage=None)
        assert await svc.on_post_llm(resp) is None
