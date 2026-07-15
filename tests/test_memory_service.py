import pytest
from pathlib import Path
from codemate.services.memory_service import MemoryService
from codemate.core.types import SessionContext, ModelResponse
from codemate.memory.types import MemoryEntry

class MockManager:
    def __init__(self): self.entries = []
    async def recall(self, text, project=None, top_k=5): return self.entries[:top_k]
    async def summarize_session(self, summary, session_id, project): return "mock_id"

class MockModel:
    async def chat(self, messages, tools):
        return ModelResponse(content="mock summary", tool_calls=[], finish_reason="stop", usage=None)

@pytest.fixture
def svc():
    return MemoryService(MockManager(), MockModel(), "/p")

@pytest.mark.asyncio
async def test_on_pre_llm_no_entries():
    svc = MemoryService(MockManager(), MockModel(), "/p")
    result = await svc.on_pre_llm([{"role": "system", "content": "base"}], [])
    assert result is None

@pytest.mark.asyncio
async def test_on_pre_llm_injects_memory():
    mgr = MockManager()
    mgr.entries = [MemoryEntry(id="1", session_id="s", project="/p", content="past discussion")]
    svc = MemoryService(mgr, MockModel(), "/p")
    msgs = [{"role": "system", "content": "base"}, {"role": "user", "content": "what was that?"}]
    result = await svc.on_pre_llm(msgs, [])
    assert "相关历史记忆" in msgs[0]["content"]
    assert result is None

@pytest.mark.asyncio
async def test_on_pre_llm_no_duplicate_inject():
    mgr = MockManager()
    mgr.entries = [MemoryEntry(id="1", session_id="s", project="/p", content="test")]
    svc = MemoryService(mgr, MockModel(), "/p")
    msgs = [{"role": "system", "content": "base"}, {"role": "user", "content": "hello"}]
    await svc.on_pre_llm(msgs, [])
    result = await svc.on_pre_llm(msgs, [])
    assert result is None
    assert msgs[0]["content"].count("相关历史记忆") == 1
