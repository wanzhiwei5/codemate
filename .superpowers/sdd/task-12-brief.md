### Task 12: MCP Transport Layer

Create `codemate/mcp/__init__.py` and `codemate/mcp/transport.py`:

```python
import asyncio, json, os
from abc import ABC, abstractmethod
from typing import Optional

class McpTransport(ABC):
    @abstractmethod
    async def start(self) -> None: ...
    @abstractmethod
    async def send(self, message: dict) -> dict: ...
    @abstractmethod
    async def close(self) -> None: ...

class StdioTransport(McpTransport):
    def __init__(self, command: list[str], env: Optional[dict] = None):
        self.command = command; self.env = env
        self._process = None; self._request_id = 0

    async def start(self) -> None:
        self._process = await asyncio.create_subprocess_exec(
            *self.command, stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
            env={**os.environ, **(self.env or {})},
        )

    async def send(self, message: dict) -> dict:
        if not self._process or not self._process.stdin: raise RuntimeError("Transport not started")
        self._request_id += 1; message["id"] = self._request_id
        payload = json.dumps(message) + "\n"
        self._process.stdin.write(payload.encode()); await self._process.stdin.drain()
        raw = await self._process.stdout.readline()
        return json.loads(raw.decode())

    async def close(self) -> None:
        if self._process: self._process.terminate(); await self._process.wait()

class SseTransport(McpTransport):
    def __init__(self, url: str, headers: Optional[dict] = None):
        self.url = url; self.headers = headers or {}
    async def start(self) -> None: pass
    async def send(self, message: dict) -> dict: raise NotImplementedError("SSE not yet implemented")
    async def close(self) -> None: pass
```

Verify: `python -c "from codemate.mcp.transport import StdioTransport; print('OK')"`
Commit: `feat(mcp): add MCP transport layer (stdio + SSE stub)`
