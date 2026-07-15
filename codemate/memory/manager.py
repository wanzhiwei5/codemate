from __future__ import annotations

import uuid
from datetime import datetime, timedelta

from .embedder import Embedder
from .repository import MemoryRepository
from .types import MemoryEntry, MemoryQuery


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
        entry = MemoryEntry(id=eid, session_id=session_id, project=project, content=summary, source="summary")
        entry.embedding = await self._embedder.embed(summary)
        await self._repo.add(entry)
        return eid
    async def recall(self, text: str, project: str | None = None, top_k: int = 5) -> list[MemoryEntry]:
        vec = await self._embedder.embed(text)
        return await self._repo.search(
            MemoryQuery(text=text, embedding=vec, top_k=top_k,
                       project=project, min_score=0.3),
        )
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
