from __future__ import annotations

import json
from pathlib import Path

from ..core.protocols import Service
from ..core.types import SessionContext
from ..memory.manager import MemoryManager


class MemoryService(Service):
    def __init__(self, manager: MemoryManager, model, project: str, max_turns: int = 20) -> None:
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
        block = "\n\n## 相关历史记忆\n" + "\n".join(f"- [{e.created_at:%m-%d}] {e.content[:200]}" for e in entries)
        messages[0]["content"] += block
        self._injected = True
        return None

    async def _llm_summarize(self, messages: list[dict]) -> str:
        try:
            lines = [m.get("content", "")[:300] for m in messages[-6:]]
            prompt = "用50字以内摘要以下对话的关键决策：\n" + "\n---\n".join(lines)
            resp = await self._model.chat([{"role": "user", "content": prompt}], [])
            return resp.get("content", "") or ""
        except Exception:
            return ""

    def _save_snapshot(self, session_id: str, messages: list[dict]) -> None:
        path = Path(self._project) / ".codemate" / "sessions" / f"{session_id}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(messages, ensure_ascii=False, default=str))
