"""记忆仓储 —— SQLite 后端"""
from __future__ import annotations

import asyncio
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


def _escape_like(text: str) -> str:
    return text.replace("%", r"\%").replace("_", r"\_")


def _cosine_sim(a: list[float], b: list[float]) -> float:
    """余弦相似度（零向量视为无相似度）。"""
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    norm_a = sum(x * x for x in a) ** 0.5
    norm_b = sum(x * x for x in b) ** 0.5
    if norm_a == 0 or norm_b == 0:
        return 0.0
    return dot / (norm_a * norm_b)


class SqliteRepository(MemoryRepository):
    _MAX_IDS = 200

    def __init__(self, db_path: str | Path) -> None:
        self._path = str(db_path)
        self._lock = asyncio.Lock()
        self._conn: sqlite3.Connection | None = None

    def _ensure_conn(self) -> sqlite3.Connection:
        if self._conn is None:
            path = self._path
            if path != ":memory:":
                Path(path).parent.mkdir(parents=True, exist_ok=True)
            self._conn = sqlite3.connect(path, check_same_thread=False)
            self._conn.execute("PRAGMA journal_mode=WAL")
            self._conn.execute(
                "CREATE TABLE IF NOT EXISTS memories ("
                "id TEXT PRIMARY KEY, session_id TEXT, project TEXT, "
                "content TEXT, source TEXT, tags TEXT, "
                "created_at TEXT, access_count INTEGER DEFAULT 0)"
            )
            self._conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_project ON memories(project)"
            )
            self._conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_session ON memories(session_id)"
            )
            # 兼容旧库：缺失 embedding 列时补列（迁移）
            cols = [row[1] for row in self._conn.execute("PRAGMA table_info(memories)")]
            if "embedding" not in cols:
                self._conn.execute("ALTER TABLE memories ADD COLUMN embedding TEXT")
        return self._conn

    async def add(self, entry: MemoryEntry) -> None:
        async with self._lock:
            conn = self._ensure_conn()
            conn.execute(
                "INSERT OR REPLACE INTO memories VALUES (?,?,?,?,?,?,?,?,?)",
                (entry.id, entry.session_id, entry.project,
                 entry.content, entry.source, json.dumps(entry.tags),
                 entry.created_at.isoformat(), entry.access_count,
                 json.dumps(entry.embedding) if entry.embedding else None),
            )
            conn.commit()

    async def get(self, entry_id: str) -> MemoryEntry | None:
        conn = self._ensure_conn()
        row = conn.execute(
            "SELECT * FROM memories WHERE id=?", (entry_id,)
        ).fetchone()
        if row:
            conn.execute(
                "UPDATE memories SET access_count=access_count+1 WHERE id=?",
                (entry_id,),
            )
            conn.commit()
        return self._row_to_entry(row) if row else None

    async def get_many(self, ids: list[str]) -> list[MemoryEntry]:
        if not ids:
            return []
        ids = ids[:self._MAX_IDS]
        placeholders = ",".join("?" * len(ids))
        conn = self._ensure_conn()
        rows = conn.execute(
            f"SELECT * FROM memories WHERE id IN ({placeholders})", ids
        ).fetchall()
        return [self._row_to_entry(r) for r in rows if r]

    async def list(
        self, session_id: str | None = None,
        project: str | None = None, limit: int = 50,
    ) -> list[MemoryEntry]:
        where = []
        params = []
        if session_id:
            where.append("session_id=?")
            params.append(session_id)
        if project:
            where.append("project=?")
            params.append(project)
        sql = "SELECT * FROM memories"
        if where:
            sql += " WHERE " + " AND ".join(where)
        sql += " ORDER BY created_at DESC LIMIT ?"
        params.append(limit)
        conn = self._ensure_conn()
        rows = conn.execute(sql, params).fetchall()
        return [self._row_to_entry(r) for r in rows]

    async def delete(self, entry_id: str) -> bool:
        async with self._lock:
            conn = self._ensure_conn()
            c = conn.execute("DELETE FROM memories WHERE id=?", (entry_id,))
            conn.commit()
            return c.rowcount > 0

    async def search(self, query: MemoryQuery) -> list[MemoryEntry]:
        """混合检索：向量余弦相似度 + LIKE 文本兜底，去重后按分数排序。"""
        text = query.get("text", "")
        project = query.get("project")
        top_k = query.get("top_k", 5)
        min_score = query.get("min_score", 0.0)
        conn = self._ensure_conn()

        # 1. 向量检索（真正使用 embedding）
        vec_hits: list[tuple[MemoryEntry, float]] = []
        embedding = query.get("embedding")
        if embedding:
            sql = "SELECT * FROM memories WHERE embedding IS NOT NULL AND embedding != ''"
            params: list = []
            if project:
                sql += " AND project=?"
                params.append(project)
            for row in conn.execute(sql, params).fetchall():
                entry = self._row_to_entry(row)
                if not entry.embedding:
                    continue
                score = _cosine_sim(embedding, entry.embedding)
                if score >= min_score:
                    vec_hits.append((entry, score))
            vec_hits.sort(key=lambda t: t[1], reverse=True)

        # 2. 文本 LIKE 兜底（兼容无 embedding 的旧数据 / 零向量 Embedder）
        text_hits: list[tuple[MemoryEntry, float]] = []
        if text:
            params = [f"%{_escape_like(text)}%"]
            sql = "SELECT * FROM memories WHERE content LIKE ? ESCAPE '\\'"
            if project:
                sql += " AND project=?"
                params.append(project)
            sql += " ORDER BY created_at DESC LIMIT ?"
            params.append(max(top_k * 3, top_k))
            for row in conn.execute(sql, params).fetchall():
                text_hits.append((self._row_to_entry(row), 0.6))

        # 3. 合并去重（同 id 取更高分），按分数降序
        merged: dict[str, tuple[MemoryEntry, float]] = {}
        for entry, score in vec_hits:
            merged[entry.id] = (entry, score)
        for entry, score in text_hits:
            if entry.id in merged:
                merged[entry.id] = (entry, max(merged[entry.id][1], score))
            else:
                merged[entry.id] = (entry, score)

        ranked = sorted(merged.values(), key=lambda t: t[1], reverse=True)
        return [entry for entry, _ in ranked[:top_k]]

    def close(self) -> None:
        if self._conn:
            self._conn.close()
            self._conn = None

    def _row_to_entry(self, row) -> MemoryEntry:
        raw_embedding = row[8] if len(row) > 8 else None
        return MemoryEntry(
            id=row[0], session_id=row[1], project=row[2],
            content=row[3], source=row[4],
            tags=json.loads(row[5]) if row[5] else [],
            created_at=datetime.fromisoformat(row[6]),
            access_count=row[7] or 0,
            embedding=json.loads(raw_embedding) if raw_embedding else None,
        )
