"""测试 MemoryTool"""
import pytest
from codemate.tools._memory import memory
from codemate.core.types import ToolResult, ToolContext


class MockMgr:
    async def remember(self, content, sid, proj, source="manual", tags=None):
        return "mock_id_12345678"

    async def recall(self, text, top_k=5):
        return []

    async def forget(self, eid):
        return True


@pytest.mark.asyncio
async def test_memory_remember():
    ctx = ToolContext(workspace="/p", session_id="s1", security=None, memory_manager=MockMgr())
    result = await memory({"action": "remember", "content": "important note"}, ctx)
    assert result["ok"] is True
    assert "mock_id" in result["output"]


@pytest.mark.asyncio
async def test_memory_recall_empty():
    ctx = ToolContext(workspace="/p", session_id="s1", security=None, memory_manager=MockMgr())
    result = await memory({"action": "recall", "query": "nothing"}, ctx)
    assert result["ok"] is True
    assert "未找到" in result["output"]


@pytest.mark.asyncio
async def test_memory_not_enabled():
    ctx = ToolContext(workspace="/p", session_id="s1", security=None, memory_manager=None)
    result = await memory({"action": "remember", "content": "x"}, ctx)
    assert result["ok"] is False
    assert "未启用" in result["output"]
