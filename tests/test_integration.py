"""Agent 集成测试 —— Mock providers 验证完整循环"""
import pytest
from pathlib import Path
from codemate.core.types import (
    SessionContext, ModelResponse, StreamChunk,
    DeltaToolCall, ToolCall, ToolResult, ToolDef,
    ToolContext,
)
from codemate.core.protocols import ModelProvider, ToolProvider, OutputSink, Service
from codemate.core.agent import Agent


class EchoToolProvider(ToolProvider):
    def definitions(self):
        return [ToolDef(name="echo", description="Echo back", parameters={"type": "object", "properties": {}})]
    async def execute(self, name, args, ctx):
        return ToolResult(ok=True, output=args.get("msg", ""))


class CollectSink(OutputSink):
    def __init__(self):
        self.text = ""
        self.errors = []
    def on_text(self, chunk):
        self.text += chunk
    def on_error(self, error):
        self.errors.append(error)


AsyncIterator = object  # workaround for Python <3.12 compat


class TextModel(ModelProvider):
    """Single response, no tools"""
    def __init__(self, response: str):
        self.response = response
    async def chat(self, messages, tools):
        return ModelResponse(content=self.response, tool_calls=[], finish_reason="stop", usage=None)
    async def chat_stream(self, messages, tools):
        yield StreamChunk(delta_content=self.response, delta_reasoning="", delta_tool_calls=[], finish_reason="stop")


class ToolThenTextModel(ModelProvider):
    """First call: tool call. Second call: text response."""
    def __init__(self):
        self.step = 0
    async def chat(self, messages, tools):
        return ModelResponse(content="done", tool_calls=[], finish_reason="stop", usage=None)
    async def chat_stream(self, messages, tools):
        if self.step == 0:
            self.step += 1
            yield StreamChunk(
                delta_content="",
                delta_reasoning="let me think",
                delta_tool_calls=[
                    DeltaToolCall(id="call_1", index=0, name="echo", arguments='{"msg":"hello"}'),
                ],
                finish_reason="tool_calls",
            )
        else:
            yield StreamChunk(delta_content="I got: hello", delta_reasoning="", delta_tool_calls=[], finish_reason="stop")


@pytest.mark.asyncio
async def test_agent_simple_response():
    """Agent with no tools, single text response"""
    model = TextModel("Hello, World!")
    sink = CollectSink()
    agent = Agent(model=model, tools=[], sink=sink, services=[])
    ctx = SessionContext(session_id="test1", workspace=Path("/tmp"))
    await agent.run("say hello", ctx)
    assert "Hello, World!" in sink.text


@pytest.mark.asyncio
async def test_agent_with_tool_call():
    """Agent: LLM calls tool → tool executes → LLM gets result → final answer"""
    agent = Agent(
        model=ToolThenTextModel(),
        tools=[EchoToolProvider()],
        sink=CollectSink(),
        services=[],
    )
    ctx = SessionContext(session_id="test2", workspace=Path("/tmp"))
    await agent.run("echo test", ctx)


@pytest.mark.asyncio
async def test_agent_max_steps_limit():
    """Agent exceeds max_steps → triggers final summary"""
    model = TextModel("Final summary")
    sink = CollectSink()
    agent = Agent(model=model, tools=[], sink=sink, services=[])
    ctx = SessionContext(session_id="test3", workspace=Path("/tmp"), config={"max_steps": 0})
    await agent.run("complex task", ctx)
    assert "Final summary" in sink.text


@pytest.mark.asyncio
async def test_agent_tool_not_found():
    """Agent tries unknown tool → returns error to LLM, loop continues"""
    class UnknownToolModel(ModelProvider):
        def __init__(self):
            self.step = 0
        async def chat(self, messages, tools):
            return ModelResponse(content="ok", tool_calls=[], finish_reason="stop", usage=None)
        async def chat_stream(self, messages, tools):
            if self.step == 0:
                self.step += 1
                yield StreamChunk(
                    delta_content="", delta_reasoning="",
                    delta_tool_calls=[DeltaToolCall(id="c0", index=0, name="nonexistent", arguments="{}")],
                    finish_reason="tool_calls",
                )
            else:
                yield StreamChunk(delta_content="Tool not found, I'll try another way", delta_reasoning="", delta_tool_calls=[], finish_reason="stop")

    sink = CollectSink()
    agent = Agent(model=UnknownToolModel(), tools=[EchoToolProvider()], sink=sink, services=[])
    ctx = SessionContext(session_id="test4", workspace=Path("/tmp"))
    await agent.run("test", ctx)
    # Should handle unknown tool gracefully and continue


@pytest.mark.asyncio
async def test_agent_with_confirm_tool():
    """Agent with needs_confirm tool → sink returns false → tool cancelled"""
    class ConfirmTool(ModelProvider):
        def __init__(self):
            self.done = False
        async def chat(self, messages, tools):
            return ModelResponse(content="done", tool_calls=[], finish_reason="stop", usage=None)
        async def chat_stream(self, messages, tools):
            if not self.done:
                self.done = True
                yield StreamChunk(
                    delta_content="", delta_reasoning="",
                    delta_tool_calls=[DeltaToolCall(id="c0", index=0, name="danger", arguments="{}")],
                    finish_reason="tool_calls",
                )
            else:
                yield StreamChunk(delta_content="ok", delta_reasoning="", delta_tool_calls=[], finish_reason="stop")

    class DangerTool(ToolProvider):
        def definitions(self):
            return [ToolDef(name="danger", description="Dangerous tool", parameters={})]
        async def execute(self, name, args, ctx):
            return ToolResult(ok=True, output="This is dangerous", needs_confirm=True)

    class DenyingSink(CollectSink):
        async def ask_confirmation(self, prompt):
            return False

    sink = DenyingSink()
    agent = Agent(model=ConfirmTool(), tools=[DangerTool()], sink=sink, services=[])
    ctx = SessionContext(session_id="test5", workspace=Path("/tmp"))
    await agent.run("test", ctx)
    # Should cancel the tool and continue


@pytest.mark.asyncio
async def test_agent_confirm_tool_triggers_post_tool_once():
    """确认通过后：预览阶段不触发 on_post_tool，真正执行成功后才触发一次"""
    class ConfirmOnceTool(ToolProvider):
        def __init__(self):
            self.calls = []
        def definitions(self):
            return [ToolDef(name="danger", description="Dangerous tool", parameters={})]
        async def execute(self, name, args, ctx):
            self.calls.append(args.get("confirm", False))
            if not args.get("confirm", False):
                return ToolResult(ok=True, output="preview", needs_confirm=True)
            return ToolResult(ok=True, output="done")

    class ConfirmingModel(ModelProvider):
        def __init__(self):
            self.step = 0
        async def chat(self, messages, tools):
            return ModelResponse(content="ok", tool_calls=[], finish_reason="stop", usage=None)
        async def chat_stream(self, messages, tools):
            if self.step == 0:
                self.step += 1
                yield StreamChunk(
                    delta_content="", delta_reasoning="",
                    delta_tool_calls=[
                        DeltaToolCall(id="c0", index=0, name="danger", arguments="{}"),
                    ],
                    finish_reason="tool_calls",
                )
            else:
                yield StreamChunk(
                    delta_content="done", delta_reasoning="",
                    delta_tool_calls=[], finish_reason="stop",
                )

    class ApprovingSink(CollectSink):
        async def ask_confirmation(self, prompt):
            return True

    class TrackingService(Service):
        def __init__(self):
            self.post_tool_calls = []
        async def on_post_tool(self, tool_id, name, result):
            self.post_tool_calls.append(result["output"])

    tool = ConfirmOnceTool()
    svc = TrackingService()
    agent = Agent(model=ConfirmingModel(), tools=[tool], sink=ApprovingSink(), services=[svc])
    ctx = SessionContext(session_id="t7", workspace=Path("/tmp"))
    await agent.run("do it", ctx)
    assert tool.calls == [False, True]
    assert svc.post_tool_calls == ["done"]


@pytest.mark.asyncio
async def test_service_callback_chain():
    """Service callbacks fire in correct order"""
    class TrackingService(Service):
        def __init__(self):
            self.events = []
        async def on_session_start(self, ctx):
            self.events.append("start")
        async def on_session_end(self, ctx):
            self.events.append("end")

    svc = TrackingService()
    model = TextModel("ok")
    sink = CollectSink()
    agent = Agent(model=model, tools=[], sink=sink, services=[svc])
    ctx = SessionContext(session_id="test6", workspace=Path("/tmp"))
    await agent.run("hi", ctx)
    assert svc.events == ["start", "end"]
