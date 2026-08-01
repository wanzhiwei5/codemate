import asyncio
import json
import os
from abc import ABC, abstractmethod

import httpx


class McpTransport(ABC):
    @abstractmethod
    async def start(self) -> None: ...
    @abstractmethod
    async def send(self, message: dict) -> dict: ...
    @abstractmethod
    async def close(self) -> None: ...

class StdioTransport(McpTransport):
    def __init__(self, command: list[str], env: dict | None = None):
        self.command = command; self.env = env
        self._process: asyncio.subprocess.Process | None = None
        self._request_id = 0
        self._lock = asyncio.Lock()

    async def start(self) -> None:
        self._process = await asyncio.create_subprocess_exec(
            *self.command, stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
            env={**os.environ, **(self.env or {})},
        )

    async def send(self, message: dict) -> dict:
        if not self._process or not self._process.stdin: raise RuntimeError("Transport not started")
        async with self._lock:
            self._request_id += 1; message["id"] = self._request_id
            payload = json.dumps(message) + "\n"
            self._process.stdin.write(payload.encode()); await self._process.stdin.drain()
            assert self._process.stdout is not None
            raw = await self._process.stdout.readline()
            return json.loads(raw.decode())

    async def close(self) -> None:
        if self._process: self._process.terminate(); await self._process.wait()

class SseTransport(McpTransport):
    """MCP SSE 传输（2024-11-05 协议）：

    GET {url} 打开事件流，服务端先推送 ``endpoint`` 事件给出消息端点，
    客户端随后向该端点 POST JSON-RPC 请求，响应经事件流按 ``id`` 匹配返回。
    """

    def __init__(self, url: str, headers: dict | None = None, timeout: float = 30.0):
        self.url = url
        self.headers = headers or {}
        self.timeout = timeout
        self._client: httpx.AsyncClient | None = None
        self._request_id = 0
        self._endpoint: str | None = None
        self._session_id: str | None = None
        self._pending: dict[int, asyncio.Future] = {}
        self._endpoint_event: asyncio.Event | None = None
        self._task: asyncio.Task | None = None

    async def start(self) -> None:
        self._client = httpx.AsyncClient(timeout=self.timeout)
        self._endpoint_event = asyncio.Event()
        self._task = asyncio.create_task(self._consume())
        try:
            await asyncio.wait_for(self._endpoint_event.wait(), timeout=self.timeout)
        except TimeoutError:
            await self.close()
            raise RuntimeError(f"SSE endpoint 事件超时: {self.url}")

    async def _consume(self) -> None:
        """后台消费 SSE 事件流。"""
        assert self._client is not None
        try:
            async with self._client.stream("GET", self.url, headers=self.headers) as resp:
                resp.raise_for_status()
                event: str | None = None
                data_lines: list[str] = []
                async for line in resp.aiter_lines():
                    if not line:
                        await self._dispatch_event(event, data_lines)
                        event = None
                        data_lines = []
                    elif line.startswith("event:"):
                        event = line[6:].strip()
                    elif line.startswith("data:"):
                        data_lines.append(line[5:].strip())
                if event or data_lines:
                    await self._dispatch_event(event, data_lines)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            for future in self._pending.values():
                if not future.done():
                    future.set_exception(RuntimeError(f"SSE 流中断: {exc}"))

    async def _dispatch_event(self, event: str | None, data_lines: list[str]) -> None:
        if not data_lines:
            return
        data = "\n".join(data_lines)
        if event == "endpoint":
            self._handle_endpoint(data)
            return
        if event not in (None, "message"):
            return
        try:
            payload = json.loads(data)
        except json.JSONDecodeError:
            return
        req_id = payload.get("id")
        future = self._pending.get(req_id)
        if future is not None and not future.done():
            future.set_result(payload)

    def _handle_endpoint(self, data: str) -> None:
        """解析 endpoint 事件：兼容裸 URL 与 JSON 两种格式。"""
        endpoint = data
        session_id = None
        try:
            payload = json.loads(data)
            if isinstance(payload, dict):
                endpoint = (
                    payload.get("uri")
                    or payload.get("endpoint")
                    or payload.get("url")
                    or data
                )
                session_id = payload.get("sessionId") or payload.get("session_id")
        except json.JSONDecodeError:
            pass
        self._endpoint = endpoint
        self._session_id = session_id
        if self._endpoint_event is not None:
            self._endpoint_event.set()

    async def send(self, message: dict) -> dict:
        if not self._client or not self._endpoint:
            raise RuntimeError("SSE transport 未启动")
        self._request_id += 1
        message["id"] = self._request_id
        loop = asyncio.get_running_loop()
        future: asyncio.Future = loop.create_future()
        self._pending[self._request_id] = future
        headers = {"Content-Type": "application/json"}
        if self._session_id:
            headers["mcp-session-id"] = self._session_id
        try:
            resp = await self._client.post(self._endpoint, json=message, headers=headers)
            resp.raise_for_status()
            content_type = resp.headers.get("content-type", "")
            if "application/json" in content_type:
                return resp.json()
            return await asyncio.wait_for(future, timeout=self.timeout)
        finally:
            self._pending.pop(self._request_id, None)

    async def close(self) -> None:
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except (asyncio.CancelledError, RuntimeError):
                pass
            self._task = None
        if self._client is not None:
            await self._client.aclose()
            self._client = None
        self._endpoint = None
