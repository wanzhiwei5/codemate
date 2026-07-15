import pytest

from codemate.memory.repository import SqliteRepository
from codemate.memory.types import MemoryEntry


@pytest.fixture
def repo():
    return SqliteRepository(":memory:")


@pytest.mark.asyncio
async def test_add_and_get(repo):
    e = MemoryEntry(id="1", session_id="s1", project="/p", content="test")
    await repo.add(e)
    got = await repo.get("1")
    assert got is not None
    assert got.content == "test"


@pytest.mark.asyncio
async def test_get_many(repo):
    await repo.add(MemoryEntry(id="a", session_id="s", project="/p", content="x"))
    await repo.add(MemoryEntry(id="b", session_id="s", project="/p", content="y"))
    rows = await repo.get_many(["a", "b"])
    assert len(rows) == 2


@pytest.mark.asyncio
async def test_list_filtered(repo):
    await repo.add(MemoryEntry(id="1", session_id="s", project="/p", content="x"))
    await repo.add(MemoryEntry(id="2", session_id="s", project="/q", content="y"))
    rows = await repo.list(project="/p")
    assert len(rows) == 1


@pytest.mark.asyncio
async def test_delete(repo):
    await repo.add(MemoryEntry(id="1", session_id="s", project="/p", content="x"))
    assert await repo.delete("1") is True
    assert await repo.get("1") is None


@pytest.mark.asyncio
async def test_search_keyword(repo):
    await repo.add(MemoryEntry(id="1", session_id="s", project="/p", content="hello world"))
    results = await repo.search({"text": "hello", "top_k": 5})
    assert len(results) >= 1
