from codemate.memory.types import MemoryEntry, MemoryQuery

def test_memory_entry_defaults():
    e = MemoryEntry(id="a", session_id="s1", project="/tmp", content="test")
    assert e.access_count == 0
    assert e.source == "conversation"
    assert e.tags == []

def test_memory_entry_with_tags():
    e = MemoryEntry(id="b", session_id="s2", project="/p", content="x", tags=["tag1"])
    assert "tag1" in e.tags

def test_memory_query_defaults():
    q: MemoryQuery = {"text": "hello", "top_k": 5}
    assert q["top_k"] == 5
    assert q["text"] == "hello"
