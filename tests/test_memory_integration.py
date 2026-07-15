"""记忆子系统集成测试 —— Agent + MemoryService + MemoryTool 完整链路"""
import pytest
from pathlib import Path
from codemate.core.types import SessionContext, ModelResponse, StreamChunk, DeltaToolCall
from codemate.core.protocols import ModelProvider, OutputSink
from codemate.core.agent import Agent
from codemate.memory.manager import MemoryManager
from codemate.memory.repository import SqliteRepository
from codemate.memory.embedder import DummyEmbedder
from codemate.services.memory_service import MemoryService
from codemate.tools.builtin import BuiltinToolProvider


class RecallModel(ModelProvider):
    def __init__(self):
        self.step = 0

    async def chat(self, messages, tools):
        return ModelResponse(
            content="done", tool_calls=[], finish_reason="stop", usage=None
        )

    async def chat_stream(self, messages, tools):
        if self.step == 0:
            self.step += 1
            yield StreamChunk(
                delta_content="Let me check memory",
                delta_reasoning="",
                delta_tool_calls=[
                    DeltaToolCall(
                        id="call_0",
                        index=0,
                        name="memory",
                        arguments='{"action":"recall","query":"test"}',
                    )
                ],
                finish_reason="tool_calls",
            )
        else:
            yield StreamChunk(
                delta_content="Done",
                delta_reasoning="",
                delta_tool_calls=[],
                finish_reason="stop",
            )


class CollectSink(OutputSink):
    def __init__(self):
        self.text = ""

    def on_text(self, chunk):
        self.text += chunk

    def on_reasoning(self, chunk):
        pass

    def on_tool_start(self, tid, name, args):
        pass

    def on_tool_result(self, tid, name, result):
        pass

    def on_tool_error(self, tid, name, error):
        pass

    def on_error(self, error):
        pass

    def on_finish(self, usage):
        pass


@pytest.mark.asyncio
async def test_memory_full_chain():
    repo = SqliteRepository(":memory:")
    embedder = DummyEmbedder()
    manager = MemoryManager(repo, embedder)
    await manager.remember("important decision: use option A", "prev_session", "/p")
    sink = CollectSink()

    tools = [BuiltinToolProvider()]

    agent = Agent(
        model=RecallModel(),
        tools=tools,
        sink=sink,
        services=[MemoryService(manager, RecallModel(), "/p")],
        memory_manager=manager,
    )
    ctx = SessionContext(session_id="test", workspace=Path("/p"))
    await agent.run("what was decided?", ctx)
    assert "Done" in sink.text
