import pytest
from codemate.memory.manager import MemoryManager
from codemate.memory.types import MemoryEntry
from codemate.memory.repository import MemoryRepository

class MockRepo(MemoryRepository):
    def __init__(self): self.entries: dict[str, MemoryEntry] = {}
    async def add(self, e): self.entries[e.id] = e
    async def get(self, eid): return self.entries.get(eid)
    async def get_many(self, ids): return [self.entries[i] for i in ids if i in self.entries]
    async def list(self, **kw): return list(self.entries.values())
    async def delete(self, eid): return self.entries.pop(eid, None) is not None
    async def search(self, q): return list(self.entries.values())[:q.get("top_k", 5)]

class MockEmbedder:
    async def embed(self, text): return [0.0] * 128
    async def batch_embed(self, texts): return [[0.0] * 128] * len(texts)

@pytest.fixture
def mgr():
    return MemoryManager(MockRepo(), MockEmbedder())

@pytest.mark.asyncio
async def test_remember(mgr):
    eid = await mgr.remember("test content", "s1", "/p")
    assert eid
    assert mgr._repo.entries[eid].content == "test content"

@pytest.mark.asyncio
async def test_summarize_session(mgr):
    eid = await mgr.summarize_session("summary text", "s1", "/p")
    e = await mgr._repo.get(eid)
    assert e.source == "summary"

@pytest.mark.asyncio
async def test_recall(mgr):
    await mgr.remember("hello world", "s1", "/p")
    results = await mgr.recall("hello")
    assert len(results) >= 1

@pytest.mark.asyncio
async def test_forget(mgr):
    eid = await mgr.remember("test", "s1", "/p")
    assert await mgr.forget(eid) is True
    assert await mgr._repo.get(eid) is None

@pytest.mark.asyncio
async def test_recent(mgr):
    await mgr.remember("first", "s1", "/p")
    await mgr.remember("second", "s1", "/p")
    results = await mgr.recent("/p", limit=2)
    assert len(results) == 2
