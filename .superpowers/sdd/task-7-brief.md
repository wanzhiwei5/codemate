### Task 7: OpenAI 兼容模型适配器

**Files:**
- Create: `codemate/models/__init__.py`
- Create: `codemate/models/openai_compatible.py`

**Interfaces:**
- Consumes: `ModelProvider`, `ModelResponse`, `StreamChunk`, `DeltaToolCall`, `ToolCall`, `Usage`, `ModelError` (all from core)
- Produces: `OpenAiCompatibleProvider`

Complete code for `codemate/models/openai_compatible.py`:

```python
"""OpenAI 兼容接口模型适配器 — 支持 DeepSeek, OpenAI, Ollama 等"""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator
from typing import Optional

import httpx

from ..core.protocols import ModelProvider
from ..core.types import (
    ModelResponse, StreamChunk, DeltaToolCall,
    ToolCall, Usage,
)
from ..core.exceptions import ModelError


class OpenAiCompatibleProvider(ModelProvider):

    def __init__(
        self,
        base_url: str,
        api_key: str,
        model: str = "deepseek-chat",
        timeout: float = 120.0,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model = model
        self.client = httpx.AsyncClient(
            base_url=self.base_url,
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
            },
            timeout=httpx.Timeout(timeout),
        )

    async def chat(
        self, messages: list[dict], tools: list[dict],
    ) -> ModelResponse:
        body = {
            "model": self.model,
            "messages": messages,
            "stream": False,
        }
        if tools:
            body["tools"] = [{"type": "function", "function": t} for t in tools]

        for attempt in range(3):
            try:
                resp = await self.client.post("/chat/completions", json=body)
                resp.raise_for_status()
                data = resp.json()
                choice = data["choices"][0]
                msg = choice.get("message", {})

                tool_calls: list[ToolCall] = []
                for tc in msg.get("tool_calls", []):
                    tool_calls.append(ToolCall(
                        id=tc["id"],
                        name=tc["function"]["name"],
                        arguments=tc["function"]["arguments"],
                    ))

                return ModelResponse(
                    content=msg.get("content"),
                    tool_calls=tool_calls,
                    finish_reason=choice.get("finish_reason"),
                    usage=self._extract_usage(data.get("usage")),
                )
            except httpx.HTTPStatusError as e:
                if e.response.status_code >= 500 and attempt < 2:
                    await asyncio.sleep(2 ** attempt)
                    continue
                raise ModelError(f"API 请求失败: {e}", retryable=e.response.status_code >= 500)
            except httpx.RequestError as e:
                if attempt < 2:
                    await asyncio.sleep(2 ** attempt)
                    continue
                raise ModelError(f"网络请求失败: {e}", retryable=True)

        raise ModelError("超过最大重试次数")

    async def chat_stream(
        self, messages: list[dict], tools: list[dict],
    ) -> AsyncIterator[StreamChunk]:
        body = {
            "model": self.model,
            "messages": messages,
            "stream": True,
        }
        if tools:
            body["tools"] = [{"type": "function", "function": t} for t in tools]

        for attempt in range(3):
            try:
                async with self.client.stream("POST", "/chat/completions", json=body) as resp:
                    resp.raise_for_status()
                    async for line in resp.aiter_lines():
                        if not line.startswith("data: "):
                            continue
                        data_str = line[6:]
                        if data_str == "[DONE]":
                            break
                        data = json.loads(data_str)
                        choice = data["choices"][0]
                        delta = choice.get("delta", {})

                        delta_tool_calls: list[DeltaToolCall] = []
                        for dtc in delta.get("tool_calls", []):
                            delta_tool_calls.append(DeltaToolCall(
                                id=dtc.get("id"),
                                index=dtc.get("index", 0),
                                name=dtc.get("function", {}).get("name"),
                                arguments=dtc.get("function", {}).get("arguments", ""),
                            ))

                        yield StreamChunk(
                            delta_content=delta.get("content", "") or "",
                            delta_reasoning=delta.get("reasoning_content", "") or "",
                            delta_tool_calls=delta_tool_calls,
                            finish_reason=choice.get("finish_reason"),
                        )
                return
            except (httpx.HTTPStatusError, httpx.RequestError) as e:
                if attempt < 2:
                    await asyncio.sleep(2 ** attempt)
                    continue
                raise ModelError(f"流式请求失败: {e}", retryable=True)

    def _extract_usage(self, usage: Optional[dict]) -> Optional[Usage]:
        if not usage:
            return None
        return Usage(
            prompt_tokens=usage.get("prompt_tokens", 0),
            completion_tokens=usage.get("completion_tokens", 0),
            total_tokens=usage.get("total_tokens", 0),
        )
```

Steps:
1. Create `codemate/models/__init__.py` (empty)
2. Write `codemate/models/openai_compatible.py` with the code above
3. Verify no import errors: `python -c "from codemate.models.openai_compatible import OpenAiCompatibleProvider; print('OK')"`
4. Commit: `git add codemate/models/ && git commit -m "feat(models): add OpenAiCompatibleProvider for DeepSeek/OpenAI/Ollama"`
