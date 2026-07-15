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
    async def list(
        self, session_id: str | None = None, project: str | None = None, limit: int = 50
    ) -> list[MemoryEntry]: ...

    @abstractmethod
    async def delete(self, entry_id: str) -> bool: ...

    @abstractmethod
    async def search(self, query: MemoryQuery) -> list[MemoryEntry]: ...


class SqliteRepository(MemoryRepository):
    def __init__(self, db_path: str | Path) -> None:
        self._path = str(db_path)
        self._conn = self._init_db()

    def _init_db(self) -> sqlite3.Connection:
        path = self._path
        if path != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(path, check_same_thread=False)
        conn.execute(
            "CREATE TABLE IF NOT EXISTS memories ("
            "id TEXT PRIMARY KEY, "
            "session_id TEXT, "
            "project TEXT, "
            "content TEXT, "
            "source TEXT, "
            "tags TEXT, "
            "created_at TEXT, "
            "access_count INTEGER DEFAULT 0)"
        )
        conn.execute("CREATE INDEX IF NOT EXISTS idx_project ON memories(project)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_session ON memories(session_id)")
        return conn

    async def add(self, entry: MemoryEntry) -> None:
        self._conn.execute(
            "INSERT OR REPLACE INTO memories VALUES (?,?,?,?,?,?,?,?)",
            (
                entry.id,
                entry.session_id,
                entry.project,
                entry.content,
                entry.source,
                json.dumps(entry.tags),
                entry.created_at.isoformat(),
                entry.access_count,
            ),
        )

    async def get(self, entry_id: str) -> MemoryEntry | None:
        row = self._conn.execute("SELECT * FROM memories WHERE id=?", (entry_id,)).fetchone()
        return self._row_to_entry(row) if row else None

    async def get_many(self, ids: list[str]) -> list[MemoryEntry]:
        if not ids:
            return []
        placeholders = ",".join("?" * len(ids))
        rows = self._conn.execute(f"SELECT * FROM memories WHERE id IN ({placeholders})", ids).fetchall()
        return [self._row_to_entry(r) for r in rows if r]

    async def list(
        self, session_id: str | None = None, project: str | None = None, limit: int = 50
    ) -> list[MemoryEntry]:
        where = []
        params: list = []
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
        rows = self._conn.execute(sql, params).fetchall()
        return [self._row_to_entry(r) for r in rows]

    async def delete(self, entry_id: str) -> bool:
        c = self._conn.execute("DELETE FROM memories WHERE id=?", (entry_id,))
        return c.rowcount > 0

    async def search(self, query: MemoryQuery) -> list[MemoryEntry]:
        text = query.get("text", "")
        project = query.get("project")
        params = [f"%{text}%"]
        sql = "SELECT * FROM memories WHERE content LIKE ?"
        if project:
            sql += " AND project=?"
            params.append(project)
        sql += " ORDER BY created_at DESC LIMIT ?"
        params.append(query.get("top_k", 5))
        rows = self._conn.execute(sql, params).fetchall()
        return [self._row_to_entry(r) for r in rows]

    def _row_to_entry(self, row) -> MemoryEntry:
        return MemoryEntry(
            id=row[0],
            session_id=row[1],
            project=row[2],
            content=row[3],
            source=row[4],
            tags=json.loads(row[5]) if row[5] else [],
            created_at=datetime.fromisoformat(row[6]),
            access_count=row[7] or 0,
        )
