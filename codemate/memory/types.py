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
