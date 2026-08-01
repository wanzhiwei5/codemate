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


@pytest.mark.asyncio
async def test_add_and_get_roundtrips_embedding(repo):
    e = MemoryEntry(id="1", session_id="s", project="/p", content="x", embedding=[0.1, 0.2, 0.3])
    await repo.add(e)
    got = await repo.get("1")
    assert got is not None
    assert got.embedding == [0.1, 0.2, 0.3]


@pytest.mark.asyncio
async def test_search_vector_ranking(repo):
    # 查询向量与第 1 条高度相似，与第 2 条正交
    await repo.add(MemoryEntry(
        id="1", session_id="s", project="/p",
        content="apple banana", embedding=[1.0, 0.0, 0.0],
    ))
    await repo.add(MemoryEntry(
        id="2", session_id="s", project="/p",
        content="carrot dog", embedding=[0.0, 1.0, 0.0],
    ))
    results = await repo.search({
        "text": "", "embedding": [1.0, 0.0, 0.0],
        "top_k": 5, "min_score": 0.0,
    })
    assert [r.id for r in results] == ["1", "2"]


@pytest.mark.asyncio
async def test_search_hybrid_dedup(repo):
    entry = MemoryEntry(
        id="1", session_id="s", project="/p",
        content="unique keyword", embedding=[1.0, 0.0],
    )
    await repo.add(entry)
    results = await repo.search({
        "text": "unique", "embedding": [1.0, 0.0],
        "top_k": 5, "min_score": 0.3,
    })
    # 向量与文本同时命中同一条，不应重复
    assert [r.id for r in results] == ["1"]


@pytest.mark.asyncio
async def test_search_zero_vector_falls_back_to_text(repo):
    # 零向量（如 DummyEmbedder）不应报错，且应回退到文本匹配
    await repo.add(MemoryEntry(
        id="1", session_id="s", project="/p",
        content="hello world", embedding=[0.0, 0.0],
    ))
    results = await repo.search({
        "text": "hello", "embedding": [0.0, 0.0],
        "top_k": 5, "min_score": 0.3,
    })
    assert [r.id for r in results] == ["1"]
