### Task 6: StreamCollator + Agent 主循环

**Files:**
- Create: `codemate/core/agent.py`
- Test: `tests/test_agent.py`

**Interfaces:**
- Consumes: `ModelProvider`, `ToolProvider`, `OutputSink`, `Service`, `SessionContext`, `ToolContext`, `StreamChunk`, `ToolCall`, `ToolResult` (all from core), `PromptBuilder` (Task 5)
- Produces: `StreamCollator`, `Agent`

### Part A: StreamCollator

Write this in `codemate/core/agent.py`:

```python
"""Agent 核心循环 + 流式收集器"""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator
from typing import Optional

from .types import (
    ModelResponse, StreamChunk, ToolCall, ToolResult,
    ToolContext, SessionContext,
)
from .protocols import ModelProvider, ToolProvider, OutputSink, Service
from .prompt_builder import PromptBuilder


class StreamCollator:
    """将流式 StreamChunk 累积为完整的 content + tool_calls"""

    def __init__(self) -> None:
        self.content_parts: list[str] = []
        self.reasoning_parts: list[str] = []
        self.tool_bufs: dict[int, dict] = {}
        self.finish_reason: Optional[str] = None
        self.usage: Optional[dict] = None

    def feed(self, chunk: StreamChunk) -> None:
        if chunk["delta_reasoning"]:
            self.reasoning_parts.append(chunk["delta_reasoning"])
        if chunk["delta_content"]:
            self.content_parts.append(chunk["delta_content"])
        for dtc in chunk.get("delta_tool_calls", []):
            idx = dtc["index"]
            if idx not in self.tool_bufs:
                self.tool_bufs[idx] = {"id": None, "name": None, "arguments": ""}
            buf = self.tool_bufs[idx]
            if dtc.get("id"):
                buf["id"] = dtc["id"]
            if dtc.get("name"):
                buf["name"] = dtc["name"]
            buf["arguments"] += dtc.get("arguments", "")
        if chunk.get("finish_reason"):
            self.finish_reason = chunk["finish_reason"]

    def result(self) -> tuple[str, dict[int, dict], Optional[str], Optional[dict]]:
        content = "".join(self.content_parts)
        return (content, dict(self.tool_bufs), self.finish_reason, self.usage)
```

### Part B: StreamCollator tests

```python
"""测试 Agent 核心循环和 StreamCollator"""

import pytest
from codemate.core.agent import StreamCollator
from codemate.core.types import StreamChunk, DeltaToolCall


class TestStreamCollator:
    def test_single_text_chunk(self):
        c = StreamCollator()
        c.feed(StreamChunk(
            delta_content="Hello, ", delta_reasoning="",
            delta_tool_calls=[], finish_reason=None,
        ))
        c.feed(StreamChunk(
            delta_content="world!", delta_reasoning="",
            delta_tool_calls=[], finish_reason="stop",
        ))
        content, bufs, finish, _ = c.result()
        assert content == "Hello, world!"
        assert finish == "stop"
        assert bufs == {}

    def test_stream_with_reasoning(self):
        c = StreamCollator()
        c.feed(StreamChunk(
            delta_content="", delta_reasoning="Let me think",
            delta_tool_calls=[], finish_reason=None,
        ))
        assert "".join(c.reasoning_parts) == "Let me think"

    def test_parallel_tool_calls(self):
        c = StreamCollator()
        c.feed(StreamChunk(
            delta_content="", delta_reasoning="",
            delta_tool_calls=[
                DeltaToolCall(id="call_0", index=0, name="read_file", arguments='{"path": '),
                DeltaToolCall(id="call_1", index=1, name="read_file", arguments='{"path": '),
            ],
            finish_reason=None,
        ))
        c.feed(StreamChunk(
            delta_content="", delta_reasoning="",
            delta_tool_calls=[
                DeltaToolCall(id=None, index=0, name=None, arguments='"a.py"}'),
                DeltaToolCall(id=None, index=1, name=None, arguments='"b.py"}'),
            ],
            finish_reason="tool_calls",
        ))
        _, bufs, finish, _ = c.result()
        assert finish == "tool_calls"
        assert len(bufs) == 2
        assert bufs[0]["name"] == "read_file"
        assert bufs[0]["id"] == "call_0"
        assert '"a.py"}' in bufs[0]["arguments"]
        assert bufs[1]["name"] == "read_file"
        assert bufs[1]["id"] == "call_1"
        assert '"b.py"}' in bufs[1]["arguments"]

    def test_tool_call_without_id_uses_none(self):
        c = StreamCollator()
        c.feed(StreamChunk(
            delta_content="", delta_reasoning="",
            delta_tool_calls=[
                DeltaToolCall(id=None, index=0, name="search", arguments='{"q":"test"}'),
            ],
            finish_reason=None,
        ))
        _, bufs, _, _ = c.result()
        assert bufs[0]["id"] is None

    def test_empty_stream(self):
        c = StreamCollator()
        content, bufs, finish, _ = c.result()
        assert content == ""
        assert bufs == {}
        assert finish is None
```

Run step: `pytest tests/test_agent.py -v -k "StreamCollator"` → Expected: 5 PASS

### Part C: Agent main loop

Continue in `codemate/core/agent.py` after StreamCollator:

```python
class Agent:
    """协议导向 Agent 主循环"""

    def __init__(
        self,
        model: ModelProvider,
        tools: list[ToolProvider],
        sink: OutputSink,
        services: list[Service],
    ) -> None:
        self.model = model
        self.tools = tools
        self.sink = sink
        self.services = services
        self.prompt_builder = PromptBuilder()

    async def run(self, user_input: str, ctx: SessionContext) -> None:
        system_prompt = self.prompt_builder.build(ctx, self._merge_tool_defs(), self.services)
        messages: list[dict] = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_input},
        ]
        steps = 0
        max_steps = ctx.config.get("max_steps", 10)

        for svc in self.services:
            svc.on_session_start(ctx)

        while steps < max_steps:
            steps += 1
            tool_defs = self._merge_tool_defs()

            # Pre-LLM hooks (cache shortcut)
            cached = False
            for svc in self.services:
                result = svc.on_pre_llm(messages, tool_defs)
                if result is not None:
                    messages.append({"role": "assistant", "content": result})
                    cached = True
                    break
            if cached:
                continue

            # Stream LLM call
            collator = StreamCollator()
            async for chunk in self.model.chat_stream(messages, tool_defs):
                if chunk["delta_reasoning"]:
                    self.sink.on_reasoning(chunk["delta_reasoning"])
                if chunk["delta_content"]:
                    self.sink.on_text(chunk["delta_content"])
                collator.feed(chunk)

            content, tool_bufs, finish, usage = collator.result()

            if not tool_bufs:
                response = ModelResponse(
                    content=content, tool_calls=[], finish_reason=finish, usage=usage,
                )
                for svc in self.services:
                    modified = svc.on_post_llm(response)
                    if modified:
                        response = modified
                messages.append({"role": "assistant", "content": content})
                self.sink.on_finish(response.get("usage", {}))
                break

            # Build tool calls
            tool_calls: list[ToolCall] = []
            for index in sorted(tool_bufs.keys()):
                buf = tool_bufs[index]
                tool_calls.append(ToolCall(
                    id=buf["id"] or f"call_{index}",
                    name=buf["name"] or "",
                    arguments=buf["arguments"],
                ))

            response = ModelResponse(
                content=content, tool_calls=tool_calls, finish_reason=finish, usage=usage,
            )
            for svc in self.services:
                modified = svc.on_post_llm(response)
                if modified:
                    response = modified
                    tool_calls = modified.get("tool_calls", tool_calls)

            messages.append({
                "role": "assistant",
                "content": content or None,
                "tool_calls": [
                    {
                        "id": tc["id"],
                        "type": "function",
                        "function": {"name": tc["name"], "arguments": tc["arguments"]},
                    }
                    for tc in tool_calls
                ],
            })

            results = await self._execute_tools(tool_calls, ctx)

            for i, (tc, result) in enumerate(results):
                if result["needs_confirm"]:
                    approved = await self.sink.ask_confirmation(
                        f"执行 {tc['name']}？\n{result['output']}\n[y/n]: "
                    )
                    if not approved:
                        results[i] = (tc, ToolResult(ok=False, output="用户取消操作"))
                        self.sink.on_tool_error(tc["id"], tc["name"], Exception("用户取消"))

            for tc, result in results:
                messages.append({
                    "role": "tool",
                    "tool_call_id": tc["id"],
                    "content": result["output"],
                })

            messages = self._trim_messages(messages, ctx)

        else:
            messages.append({
                "role": "user",
                "content": "已达到最大步数限制，请基于已有信息给出最终答案。",
            })
            for svc in self.services:
                svc.on_pre_llm(messages, [])
            final_response = await self.model.chat(messages, [])
            for svc in self.services:
                svc.on_post_llm(final_response)
            self.sink.on_text(final_response["content"] or "")
            self.sink.on_finish(final_response.get("usage", {}))

        for svc in self.services:
            svc.on_session_end(ctx)

    def _merge_tool_defs(self) -> list[dict]:
        result = []
        for tp in self.tools:
            for d in tp.definitions():
                name = f"{tp.prefix}/{d['name']}" if tp.prefix else d["name"]
                result.append({
                    "name": name,
                    "description": d["description"],
                    "parameters": d["parameters"],
                })
        return result

    async def _execute_tools(
        self, tool_calls: list[ToolCall], ctx: SessionContext,
    ) -> list[tuple[ToolCall, ToolResult]]:
        async def execute_one(tc: ToolCall) -> tuple[ToolCall, ToolResult]:
            tool_id = tc["id"]
            name = tc["name"]
            args = json.loads(tc["arguments"]) if tc["arguments"] else {}
            tool_ctx = ToolContext(
                workspace=str(ctx.workspace),
                session_id=ctx.session_id,
                security=None,
            )
            self.sink.on_tool_start(tool_id, name, args)
            for svc in self.services:
                svc.on_pre_tool(tool_id, name, args)

            try:
                result = await asyncio.wait_for(
                    self._dispatch_tool(name, args, tool_ctx),
                    timeout=ctx.config.get("tool_timeout", 30),
                )
                if result["ok"]:
                    self.sink.on_tool_result(tool_id, name, result)
                    for svc in self.services:
                        svc.on_post_tool(tool_id, name, result)
                else:
                    self.sink.on_tool_error(tool_id, name, Exception(result["output"]))
                    for svc in self.services:
                        svc.on_tool_error(tool_id, name, Exception(result["output"]))
                return (tc, result)
            except asyncio.TimeoutError:
                error_result = ToolResult(ok=False, output=f"工具 {name} 执行超时")
                self.sink.on_tool_error(tool_id, name, TimeoutError("执行超时"))
                for svc in self.services:
                    svc.on_tool_error(tool_id, name, TimeoutError("执行超时"))
                return (tc, error_result)
            except Exception as e:
                error_result = ToolResult(ok=False, output=str(e))
                self.sink.on_tool_error(tool_id, name, e)
                for svc in self.services:
                    svc.on_tool_error(tool_id, name, e)
                return (tc, error_result)

        raw_results = await asyncio.gather(*[execute_one(tc) for tc in tool_calls])
        return list(raw_results)

    async def _dispatch_tool(self, name: str, args: dict, ctx: ToolContext) -> ToolResult:
        prefix, _, bare_name = name.rpartition("/")
        for tp in self.tools:
            if tp.prefix == prefix:
                return await tp.execute(bare_name, args, ctx)
        return ToolResult(ok=False, output=f"未找到工具: {name}")

    def _trim_messages(self, messages: list[dict], ctx: SessionContext) -> list[dict]:
        max_turns = ctx.config.get("max_turns", 10)
        max_chars = 30_000

        result = list(messages)
        for i in range(len(result)):
            content = result[i].get("content")
            if isinstance(content, str) and len(content) > max_chars:
                result[i] = {**result[i], "content": content[:max_chars] + "...(截断)"}

        non_system = [m for m in result if m["role"] != "system"]
        if len(non_system) > max_turns * 2:
            system_msgs = [m for m in result if m["role"] == "system"]
            result = system_msgs + non_system[-max_turns * 2:]

        return result
```

Steps:
1. Write `codemate/core/agent.py` with StreamCollator + Agent classes (both parts above)
2. Write `tests/test_agent.py` with StreamCollator tests
3. Run `pytest tests/test_agent.py -v -k "StreamCollator"` → 5 PASS
4. Run `python -c "from codemate.core.agent import StreamCollator, Agent; print('OK')"` → verify no import errors
5. Commit with message "feat(core): add StreamCollator and Agent main loop"
