# 记忆子系统 实施计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 为 CodeMate 添加跨会话记忆子系统：短期内存对话历史 + 长期持久化语义记忆（SQLite + Chroma）+ LLM 可调用的记忆工具。

**Architecture:** MemoryManager 协调 SQLite（结构化）和 Chroma（向量）双仓储，MemoryService 作为 Service 钩子在 session 生命周期注入/压缩记忆，MemoryTool 让 LLM 显式操控记忆。

**Tech Stack:** Python 3.12+, asyncio, sqlite3 (stdlib), chromadb (optional), httpx (existing)

## Global Constraints

- 所有 Repository / Embedder 方法均为 `async def`
- `get_many()` 批量查询，禁止 N+1
- 无 embedding API 时整个子系统优雅降级（MemoryTool 返回"记忆未启用"）
- chromadb 和 sqlite-utils 为可选依赖
- MemoryManager 自身不调 LLM；摘要由 MemoryService 调用 model 生成后传入

---

### Task 1: 记忆类型定义

**Files:**
- Create: `codemate/memory/__init__.py`
- Create: `codemate/memory/types.py`
- Test: `tests/test_memory_types.py`

**Interfaces:**
- Produces: `MemoryEntry(dataclass)`, `MemoryQuery(TypedDict)`

- [ ] **Step 1: 创建目录和 __init__.py**

```bash
New-Item -ItemType Directory -Force -Path "codemate\memory"
New-Item -ItemType File -Path "codemate\memory\__init__.py"
```

- [ ] **Step 2: 编写 `codemate/memory/types.py`**

```python
"""记忆子系统类型定义"""
from __future__ import annotations
from dataclasses import dataclass, field
from datetime import datetime
from typing import TypedDict


@dataclass
class MemoryEntry:
    id: str
    session_id: str
    project: str
    content: str
    embedding: list[float] | None = None
    source: str = "conversation"
    tags: list[str] = field(default_factory=list)
    created_at: datetime = field(default_factory=datetime.now)
    access_count: int = 0


class MemoryQuery(TypedDict, total=False):
    text: str
    embedding: list[float] | None
    top_k: int
    project: str | None
    source: str | None
    min_score: float
```

- [ ] **Step 3: 编写测试 `tests/test_memory_types.py`**

```python
"""测试 MemoryEntry 和 MemoryQuery 的构造"""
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
```

- [ ] **Step 4: 运行测试**

```bash
pytest tests/test_memory_types.py -v
```
Expected: 3 PASS

- [ ] **Step 5: 提交**

```bash
git add codemate/memory/ tests/test_memory_types.py
git commit -m "feat(memory): add MemoryEntry and MemoryQuery types"
```

---

### Task 2: Embedder 接口 + Dummy 实现

**Files:**
- Create: `codemate/memory/embedder.py`
- Test: `tests/test_embedder.py`

**Interfaces:**
- Produces: `Embedder(ABC)`, `OpenAIEmbedder`, `DummyEmbedder`

- [ ] **Step 1: 编写 `codemate/memory/embedder.py`**

```python
"""Embedder 接口 —— 将文本转为向量"""
from __future__ import annotations
from abc import ABC, abstractmethod


class Embedder(ABC):
    @abstractmethod
    async def embed(self, text: str) -> list[float]: ...

    @abstractmethod
    async def batch_embed(self, texts: list[str]) -> list[list[float]]: ...


class DummyEmbedder(Embedder):
    """零向量降级实现"""
    async def embed(self, text: str) -> list[float]:
        return [0.0] * 128

    async def batch_embed(self, texts: list[str]) -> list[list[float]]:
        return [[0.0] * 128] * len(texts)


class OpenAIEmbedder(Embedder):
    """通过 OpenAI /v1/embeddings 接口生成向量"""
    def __init__(self, base_url: str, api_key: str, model: str = "text-embedding-3-small"):
        self._base_url = base_url.rstrip("/")
        self._api_key = api_key
        self._model = model

    async def embed(self, text: str) -> list[float]:
        import httpx
        async with httpx.AsyncClient() as client:
            resp = await client.post(
                f"{self._base_url}/embeddings",
                headers={"Authorization": f"Bearer {self._api_key}"},
                json={"model": self._model, "input": text},
                timeout=30,
            )
            resp.raise_for_status()
            return resp.json()["data"][0]["embedding"]

    async def batch_embed(self, texts: list[str]) -> list[list[float]]:
        import httpx
        async with httpx.AsyncClient() as client:
            resp = await client.post(
                f"{self._base_url}/embeddings",
                headers={"Authorization": f"Bearer {self._api_key}"},
                json={"model": self._model, "input": texts},
                timeout=60,
            )
            resp.raise_for_status()
            return [d["embedding"] for d in resp.json()["data"]]
```

- [ ] **Step 2: 编写测试 `tests/test_embedder.py`**

```python
"""测试 Embedder 接口"""
import pytest
from codemate.memory.embedder import DummyEmbedder, OpenAIEmbedder, Embedder

@pytest.mark.asyncio
async def test_dummy_embedder_returns_zeros():
    e = DummyEmbedder()
    v = await e.embed("hello")
    assert len(v) == 128
    assert all(x == 0.0 for x in v)

@pytest.mark.asyncio
async def test_dummy_batch_embed():
    e = DummyEmbedder()
    vs = await e.batch_embed(["a", "b"])
    assert len(vs) == 2
    assert all(len(v) == 128 for v in vs)

@pytest.mark.asyncio
async def test_openai_embedder_cannot_instantiate_abstract():
    with pytest.raises(TypeError):
        Embedder()
```

- [ ] **Step 3: 运行测试**

```bash
pytest tests/test_embedder.py -v
```
Expected: 3 PASS

- [ ] **Step 4: 提交**

```bash
git add codemate/memory/embedder.py tests/test_embedder.py
git commit -m "feat(memory): add Embedder interface, DummyEmbedder and OpenAIEmbedder"
```

---

### Task 3: SqliteRepository

**Files:**
- Create: `codemate/memory/repository.py` (partial: ABC + SqliteRepo)
- Test: `tests/test_sqlite_repo.py`

**Interfaces:**
- Consumes: `MemoryEntry`, `MemoryQuery` (Task 1)
- Produces: `MemoryRepository(ABC)`, `SqliteRepository`

- [ ] **Step 1: 编写 repository.py（ABC + SqliteRepo）**

```python
"""记忆仓储 —— SQLite + Chroma 后端"""
from __future__ import annotations
import json
import sqlite3
from abc import ABC, abstractmethod
from datetime import datetime
from pathlib import Path

from .types import MemoryEntry, MemoryQuery


class MemoryRepository(ABC):
    @abstractmethod
    async def add(self, entry: MemoryEntry) -> None: ...
    @abstractmethod
    async def get(self, entry_id: str) -> MemoryEntry | None: ...
    @abstractmethod
    async def get_many(self, ids: list[str]) -> list[MemoryEntry]: ...
    @abstractmethod
    async def list(self, session_id: str | None = None,
                   project: str | None = None, limit: int = 50) -> list[MemoryEntry]: ...
    @abstractmethod
    async def delete(self, entry_id: str) -> bool: ...
    @abstractmethod
    async def search(self, query: MemoryQuery) -> list[MemoryEntry]: ...


class SqliteRepository(MemoryRepository):
    def __init__(self, db_path: str | Path) -> None:
        self._path = str(db_path)
        self._init_db()

    def _init_db(self) -> None:
        Path(self._path).parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(self._path) as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS memories (
                    id TEXT PRIMARY KEY, session_id TEXT, project TEXT,
                    content TEXT, source TEXT, tags TEXT,
                    created_at TEXT, access_count INTEGER DEFAULT 0
                )
            """)
            conn.execute("CREATE INDEX IF NOT EXISTS idx_project ON memories(project)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_session ON memories(session_id)")

    async def add(self, entry: MemoryEntry) -> None:
        with sqlite3.connect(self._path) as conn:
            conn.execute(
                "INSERT OR REPLACE INTO memories VALUES (?,?,?,?,?,?,?,?)",
                (entry.id, entry.session_id, entry.project, entry.content,
                 entry.source, json.dumps(entry.tags),
                 entry.created_at.isoformat(), entry.access_count),
            )

    async def get(self, entry_id: str) -> MemoryEntry | None:
        with sqlite3.connect(self._path) as conn:
            row = conn.execute("SELECT * FROM memories WHERE id=?", (entry_id,)).fetchone()
        return self._row_to_entry(row) if row else None

    async def get_many(self, ids: list[str]) -> list[MemoryEntry]:
        if not ids:
            return []
        placeholders = ",".join("?" * len(ids))
        with sqlite3.connect(self._path) as conn:
            rows = conn.execute(
                f"SELECT * FROM memories WHERE id IN ({placeholders})", ids,
            ).fetchall()
        return [self._row_to_entry(r) for r in rows if r]

    async def list(self, session_id: str | None = None,
                   project: str | None = None, limit: int = 50) -> list[MemoryEntry]:
        where = []; params = []
        if session_id: where.append("session_id=?"); params.append(session_id)
        if project: where.append("project=?"); params.append(project)
        sql = "SELECT * FROM memories"
        if where: sql += " WHERE " + " AND ".join(where)
        sql += " ORDER BY created_at DESC LIMIT ?"
        params.append(limit)
        with sqlite3.connect(self._path) as conn:
            rows = conn.execute(sql, params).fetchall()
        return [self._row_to_entry(r) for r in rows]

    async def delete(self, entry_id: str) -> bool:
        with sqlite3.connect(self._path) as conn:
            c = conn.execute("DELETE FROM memories WHERE id=?", (entry_id,))
            return c.rowcount > 0

    async def search(self, query: MemoryQuery) -> list[MemoryEntry]:
        text = query.get("text", "")
        project = query.get("project")
        with sqlite3.connect(self._path) as conn:
            params: list = [f"%{text}%"]
            sql = "SELECT * FROM memories WHERE content LIKE ?"
            if project: sql += " AND project=?"; params.append(project)
            sql += " ORDER BY created_at DESC LIMIT ?"
            params.append(query.get("top_k", 5))
            rows = conn.execute(sql, params).fetchall()
        return [self._row_to_entry(r) for r in rows]

    def _row_to_entry(self, row) -> MemoryEntry:
        return MemoryEntry(
            id=row[0], session_id=row[1], project=row[2], content=row[3],
            source=row[4], tags=json.loads(row[5]) if row[5] else [],
            created_at=datetime.fromisoformat(row[6]), access_count=row[7] or 0,
        )
```

- [ ] **Step 2: 编写测试**

```python
"""测试 SqliteRepository"""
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
```

- [ ] **Step 3: 运行测试**

```bash
pytest tests/test_sqlite_repo.py -v
```
Expected: 5 PASS

- [ ] **Step 4: 提交**

```bash
git add codemate/memory/repository.py tests/test_sqlite_repo.py
git commit -m "feat(memory): add MemoryRepository ABC and SqliteRepository"
```

---

### Task 4: MemoryManager

**Files:**
- Create: `codemate/memory/manager.py`
- Test: `tests/test_memory_manager.py`

**Interfaces:**
- Consumes: `MemoryRepository`, `Embedder`, `MemoryEntry`, `MemoryQuery`
- Produces: `MemoryManager`

- [ ] **Step 1: 编写 `codemate/memory/manager.py`**

```python
"""记忆管理器 —— 业务语义层"""
from __future__ import annotations
import uuid
from datetime import datetime, timedelta

from .types import MemoryEntry, MemoryQuery
from .repository import MemoryRepository
from .embedder import Embedder


class MemoryManager:
    def __init__(self, repo: MemoryRepository, embedder: Embedder) -> None:
        self._repo = repo
        self._embedder = embedder

    async def remember(self, content: str, session_id: str, project: str,
                       source: str = "conversation", tags: list[str] | None = None) -> str:
        eid = uuid.uuid4().hex
        entry = MemoryEntry(
            id=eid, session_id=session_id, project=project,
            content=content, source=source, tags=tags or [],
        )
        entry.embedding = await self._embedder.embed(content)
        await self._repo.add(entry)
        return eid

    async def summarize_session(self, summary: str, session_id: str, project: str) -> str:
        eid = uuid.uuid4().hex
        entry = MemoryEntry(
            id=eid, session_id=session_id, project=project,
            content=summary, source="summary",
        )
        entry.embedding = await self._embedder.embed(summary)
        await self._repo.add(entry)
        return eid

    async def recall(self, text: str, project: str | None = None,
                     top_k: int = 5) -> list[MemoryEntry]:
        vec = await self._embedder.embed(text)
        return await self._repo.search(MemoryQuery(
            text=text, embedding=vec, top_k=top_k, project=project, min_score=0.3,
        ))

    async def recent(self, project: str, limit: int = 10) -> list[MemoryEntry]:
        entries = await self._repo.list(project=project, limit=limit)
        return sorted(entries, key=lambda e: e.created_at, reverse=True)[:limit]

    async def forget(self, entry_id: str) -> bool:
        return await self._repo.delete(entry_id)

    async def decay(self, project: str, days: int = 30) -> int:
        entries = await self._repo.list(project=project, limit=1000)
        cutoff = datetime.now() - timedelta(days=days)
        deleted = 0
        for e in entries:
            if e.access_count == 0 and e.created_at < cutoff:
                if await self._repo.delete(e.id):
                    deleted += 1
        return deleted
```

- [ ] **Step 2: 编写测试（mock Repository）**

```python
"""测试 MemoryManager"""
import pytest
from codemate.memory.manager import MemoryManager
from codemate.memory.types import MemoryEntry
from codemate.memory.repository import MemoryRepository

class MockRepo(MemoryRepository):
    def __init__(self):
        self.entries: dict[str, MemoryEntry] = {}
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
```

- [ ] **Step 3: 运行测试**

```bash
pytest tests/test_memory_manager.py -v
```
Expected: 5 PASS

- [ ] **Step 4: 提交**

```bash
git add codemate/memory/manager.py tests/test_memory_manager.py
git commit -m "feat(memory): add MemoryManager (remember, recall, summarize, forget, decay)"
```

---

### Task 5: MemoryTool + BuiltinToolProvider 注册

**Files:**
- Create: `codemate/tools/_memory.py`
- Modify: `codemate/tools/builtin.py`
- Test: `tests/test_memory_tool.py`

**Interfaces:**
- Consumes: `MemoryManager`, `ToolContext`, `ToolResult`
- Produces: `memory(args, ctx) -> ToolResult`

- [ ] **Step 1: 编写 `codemate/tools/_memory.py`**

```python
"""记忆工具 —— LLM 可调用的记忆操作"""
from ..core.types import ToolResult, ToolContext


async def memory(args: dict, ctx: ToolContext) -> ToolResult:
    manager = ctx.get("memory_manager")
    if manager is None:
        return ToolResult(ok=False, output="记忆服务未启用")

    action = args.get("action", "recall")

    if action == "remember":
        eid = await manager.remember(
            args["content"], ctx["session_id"], ctx["workspace"],
            source="manual", tags=args.get("tags", []),
        )
        return ToolResult(ok=True, output=f"已记住 (id={eid[:8]})")
    elif action == "recall":
        entries = await manager.recall(
            args.get("query", args.get("content", "")), top_k=5,
        )
        if not entries:
            return ToolResult(ok=True, output="未找到相关记忆")
        lines = [f"[{e.created_at:%m-%d}] {e.content}" for e in entries]
        return ToolResult(ok=True, output="\n".join(lines))
    elif action == "forget":
        ok = await manager.forget(args["id"])
        return ToolResult(ok=True, output="已忘记" if ok else "未找到")

    return ToolResult(ok=False, output=f"未知操作: {action}")
```

- [ ] **Step 2: 在 BuiltinToolProvider 注册**

```python
# builtin.py _REGISTRY 中添加:
"memory": {
    "def": ToolDef(
        name="memory",
        description="管理跨会话记忆：remember(记住)/recall(回忆)/forget(忘记)",
        parameters={
            "type": "object",
            "properties": {
                "action": {"type": "string", "enum": ["remember", "recall", "forget"]},
                "content": {"type": "string", "description": "要记住的内容或查询文本"},
                "query": {"type": "string", "description": "recall 时的查询文本"},
                "id": {"type": "string", "description": "forget 时要删除的记忆 ID"},
                "tags": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["action"],
        },
    ),
    "fn": _memory.memory,
},
```

- [ ] **Step 3: 编写测试**

```python
"""测试 MemoryTool"""
import pytest
from codemate.tools._memory import memory
from codemate.core.types import ToolResult, ToolContext
from codemate.memory.manager import MemoryManager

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
```

- [ ] **Step 4: 运行测试**

```bash
pytest tests/test_memory_tool.py -v
```
Expected: 3 PASS

- [ ] **Step 5: 提交**

```bash
git add codemate/tools/_memory.py codemate/tools/builtin.py tests/test_memory_tool.py
git commit -m "feat(memory): add MemoryTool with remember/recall/forget actions"
```

---

### Task 6: MemoryService（Service 钩子）

**Files:**
- Create: `codemate/services/memory_service.py`
- Test: `tests/test_memory_service.py`

**Interfaces:**
- Consumes: `Service`, `MemoryManager`, `ModelProvider`, `SessionContext`
- Produces: `MemoryService`

- [ ] **Step 1: 编写 `codemate/services/memory_service.py`**

```python
"""记忆服务 —— Service 生命周期钩子"""
from __future__ import annotations
import json
from pathlib import Path

from ..core.protocols import Service, ModelProvider
from ..core.types import SessionContext, ModelResponse, ToolResult
from ..memory.manager import MemoryManager


class MemoryService(Service):
    def __init__(self, manager: MemoryManager, model: ModelProvider,
                 project: str, max_turns: int = 20) -> None:
        self.manager = manager
        self._model = model
        self._project = project
        self._max_turns = max_turns
        self._injected = False

    def describe(self) -> str:
        return "跨会话记忆：自动记录和检索历史对话摘要"

    async def on_session_start(self, ctx: SessionContext) -> None:
        pass

    async def on_session_end(self, ctx: SessionContext) -> None:
        messages = ctx.memory.get("messages", [])
        if len(messages) < self._max_turns:
            return
        old = messages[:-self._max_turns]
        summary = await self._llm_summarize(old)
        await self.manager.summarize_session(summary, ctx.session_id, self._project)
        self._save_snapshot(ctx.session_id, messages)

    async def on_pre_llm(self, messages: list[dict], tools: list[dict]) -> list[dict] | None:
        if self._injected:
            return None
        user_msg = messages[-1]["content"] if messages else ""
        if not isinstance(user_msg, str) or not user_msg:
            return None

        entries = await self.manager.recall(user_msg, project=self._project, top_k=3)
        if not entries:
            return None

        block = "\n\n## 相关历史记忆\n" + "\n".join(
            f"- [{e.created_at:%m-%d}] {e.content[:200]}" for e in entries
        )
        messages[0]["content"] += block
        self._injected = True
        return None

    async def _llm_summarize(self, messages: list[dict]) -> str:
        lines = [m.get("content", "")[:300] for m in messages[-6:]]
        prompt = "用50字以内摘要以下对话的关键决策：\n" + "\n---\n".join(lines)
        resp = await self._model.chat([{"role": "user", "content": prompt}], [])
        return resp["content"] or ""

    def _save_snapshot(self, session_id: str, messages: list[dict]) -> None:
        path = Path.cwd() / ".codemate" / "sessions" / f"{session_id}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(messages, ensure_ascii=False, default=str))
```

- [ ] **Step 2: 编写测试**

```python
"""测试 MemoryService"""
import pytest
from pathlib import Path
from codemate.services.memory_service import MemoryService
from codemate.core.types import SessionContext, ModelResponse
from codemate.memory.manager import MemoryManager
from codemate.memory.types import MemoryEntry

class MockManager:
    def __init__(self):
        self.entries = []
    async def recall(self, text, project=None, top_k=5):
        return self.entries[:top_k]
    async def summarize_session(self, summary, session_id, project):
        return "mock_summary_id"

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
    await svc.on_pre_llm(msgs, [])  # first call
    result = await svc.on_pre_llm(msgs, [])  # second call - should not inject
    assert result is None
    assert msgs[0]["content"].count("相关历史记忆") == 1
```

- [ ] **Step 3: 运行测试**

```bash
pytest tests/test_memory_service.py -v
```
Expected: 3 PASS

- [ ] **Step 4: 提交**

```bash
git add codemate/services/memory_service.py tests/test_memory_service.py
git commit -m "feat(memory): add MemoryService with on_pre_llm injection and on_session_end compression"
```

---

### Task 7: Agent + ToolContext 集成

**Files:**
- Modify: `codemate/core/types.py` — ToolContext.memory_manager
- Modify: `codemate/core/agent.py` — memory_manager 参数 + 注入

- [ ] **Step 1: ToolContext 新增字段**

```python
class ToolContext(TypedDict):
    workspace: str
    session_id: str
    security: object | None
    memory_manager: object | None
```

- [ ] **Step 2: Agent 新增 memory_manager 参数**

```python
class Agent:
    def __init__(self, model, tools, sink, services,
                 security_context=None, memory_manager=None):
        ...
        self._memory_manager = memory_manager
```

- [ ] **Step 3: _execute_tools 中注入**

```python
tool_ctx = ToolContext(
    workspace=str(ctx.workspace),
    session_id=ctx.session_id,
    security=self.security_context,
    memory_manager=self._memory_manager,
)
```

- [ ] **Step 4: 运行全量测试确认无回归**

```bash
pytest tests/ -q
```
Expected: 56+15 = 71 PASS

- [ ] **Step 5: 提交**

```bash
git add codemate/core/types.py codemate/core/agent.py
git commit -m "feat(memory): integrate MemoryManager into Agent and ToolContext"
```

---

### Task 8: CLI 集成

**Files:**
- Modify: `codemate/cli.py`

- [ ] **Step 1: 条件启用记忆子系统**

```python
from .memory.manager import MemoryManager
from .memory.repository import SqliteRepository
from .memory.embedder import DummyEmbedder, OpenAIEmbedder
from .services.memory_service import MemoryService

# 在 main() 中 model 组装之后:
if os.environ.get("CODEMENT_EMBEDDINGS"):
    repo = SqliteRepository(".codemate/memory.db")
    embedder = OpenAIEmbedder(base_url, api_key)
    manager = MemoryManager(repo, embedder)
    services.insert(0, MemoryService(manager, model, str(workspace)))
else:
    manager = None

agent = Agent(model, tools, sink, services,
              security_context=security, memory_manager=manager)
```

- [ ] **Step 2: 运行全量测试 + ruff**

```bash
pytest tests/ -q && ruff check codemate/
```
Expected: all PASS, ruff clean

- [ ] **Step 3: 提交**

```bash
git add codemate/cli.py
git commit -m "feat(memory): wire memory subsystem into CLI with CODEMENT_EMBEDDINGS flag"
```

---

### Task 9: 集成测试（完整记忆链路）

**Files:**
- Create: `tests/test_memory_integration.py`

- [ ] **Step 1: 编写集成测试**

```python
"""记忆子系统集成测试 —— Agent + MemoryService + MemoryTool 完整链路"""
import pytest
from pathlib import Path
from codemate.core.types import (
    SessionContext, ModelResponse, StreamChunk, DeltaToolCall,
)
from codemate.core.protocols import ModelProvider, OutputSink
from codemate.core.agent import Agent
from codemate.memory.manager import MemoryManager
from codemate.memory.repository import SqliteRepository
from codemate.memory.embedder import DummyEmbedder
from codemate.services.memory_service import MemoryService
from codemate.tools._memory import memory
from codemate.tools.builtin import BuiltinToolProvider


class RecallModel(ModelProvider):
    def __init__(self):
        self.step = 0
    async def chat(self, messages, tools):
        return ModelResponse(content="done", tool_calls=[], finish_reason="stop", usage=None)
    async def chat_stream(self, messages, tools):
        if self.step == 0:
            self.step += 1
            yield StreamChunk(
                delta_content="Let me check memory", delta_reasoning="",
                delta_tool_calls=[
                    DeltaToolCall(id="call_0", index=0, name="memory",
                                  arguments='{"action":"recall","query":"test"}'),
                ],
                finish_reason="tool_calls",
            )
        else:
            yield StreamChunk(delta_content="Done", delta_reasoning="",
                              delta_tool_calls=[], finish_reason="stop")


class CollectSink(OutputSink):
    def __init__(self):
        self.text = ""
    def on_text(self, chunk):
        self.text += chunk
    def on_reasoning(self, chunk): pass
    def on_tool_start(self, tid, name, args): pass
    def on_tool_result(self, tid, name, result): pass
    def on_tool_error(self, tid, name, error): pass
    def on_error(self, error): pass
    def on_finish(self, usage): pass


@pytest.mark.asyncio
async def test_memory_full_chain():
    repo = SqliteRepository(":memory:")
    embedder = DummyEmbedder()
    manager = MemoryManager(repo, embedder)

    # pre-populate a memory
    await manager.remember("important decision: use option A", "prev_session", "/p")

    sink = CollectSink()
    tools = [
        type("MemoryToolProvider", (object,), {
            "prefix": "",
            "definitions": lambda self: [{
                "name": "memory", "description": "memory tool",
                "parameters": {"type": "object", "properties": {"action": {"type": "string"}}, "required": ["action"]},
            }],
            "execute": lambda self, name, args, ctx: memory(args, ctx),
        })()
    ]

    agent = Agent(
        model=RecallModel(), tools=tools, sink=sink,
        services=[MemoryService(manager, RecallModel(), "/p")],
        memory_manager=manager,
    )
    ctx = SessionContext(session_id="test", workspace=Path("/p"))
    await agent.run("what was decided?", ctx)

    # Should have completed without error, sink captured output
    assert "Done" in sink.text
```

- [ ] **Step 2: 运行集成测试**

```bash
pytest tests/test_memory_integration.py -v --tb=short
```
Expected: 1 PASS

- [ ] **Step 3: 运行全量测试**

```bash
pytest tests/ -q
```
Expected: ~72 PASS

- [ ] **Step 4: 提交**

```bash
git add tests/test_memory_integration.py
git commit -m "test(memory): add full-chain integration test (Agent + MemoryService + MemoryTool)"
```

---

### 里程碑

| Phase | Tasks | 可测试交付物 |
|-------|-------|-------------|
| 1. 基础 | 1-4 | MemoryEntry、Embedder、SqliteRepo、MemoryManager 可通过 mock 测试 |
| 2. 集成 | 5-8 | MemoryTool、MemoryService、Agent 注入、CLI 组装完成 |
| 3. 验证 | 9 | 全链路集成测试通过，所有已有测试无回归 |
