### Task 13: MCPToolProvider

Create `codemate/mcp/client.py`:

```python
"""MCP 工具提供器"""
from __future__ import annotations
import uuid
from ..core.protocols import ToolProvider
from ..core.types import ToolDef, ToolResult, ToolContext
from .transport import McpTransport

class MCPToolProvider(ToolProvider):
    def __init__(self, transport: McpTransport):
        self.transport = transport; self.prefix = ""
        self._tools: list[ToolDef] = []; self._connected = False

    async def start(self) -> None:
        await self.transport.start()
        init_resp = await self.transport.send({
            "jsonrpc": "2.0", "method": "initialize",
            "params": {"protocolVersion": "2024-11-05", "capabilities": {},
                       "clientInfo": {"name": "codemate", "version": "2.0"}},
        })
        server_name = init_resp.get("result", {}).get("serverInfo", {}).get("name", "unknown")
        self.prefix = f"mcp_{server_name}"
        tools_resp = await self.transport.send({"jsonrpc": "2.0", "method": "tools/list"})
        self._tools = self._convert(tools_resp.get("result", {}).get("tools", []))
        self._connected = True

    def _convert(self, mcp_tools: list[dict]) -> list[ToolDef]:
        return [ToolDef(name=t["name"], description=t.get("description", ""),
                parameters=t.get("inputSchema", {"type": "object", "properties": {}})) for t in mcp_tools]

    def definitions(self) -> list[ToolDef]:
        return list(self._tools)

    async def execute(self, name: str, args: dict, ctx: ToolContext) -> ToolResult:
        if not self._connected: return ToolResult(ok=False, output="MCP 服务未连接")
        resp = await self.transport.send({
            "jsonrpc": "2.0", "id": str(uuid.uuid4()), "method": "tools/call",
            "params": {"name": name, "arguments": args},
        })
        if "error" in resp: return ToolResult(ok=False, output=f"MCP 错误: {resp['error']}")
        content = resp.get("result", {}).get("content", [])
        text = "\n".join(c.get("text", "") for c in content if isinstance(c, dict) and c.get("type") == "text")
        return ToolResult(ok=True, output=text)

    async def close(self) -> None:
        if self._connected: await self.transport.close(); self._connected = False
```

IMPORTANT: MCP `tools/call` id MUST use `str(uuid.uuid4())` (not just session_id).

Verify: `python -c "from codemate.mcp.client import MCPToolProvider; print('OK')"`
Commit: `feat(mcp): add MCPToolProvider mapping MCP servers to ToolProvider`
