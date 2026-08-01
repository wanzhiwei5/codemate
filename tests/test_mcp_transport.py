import asyncio
import json
import sys

import pytest

from codemate.cli import build_mcp_provider
from codemate.mcp.client import MCPToolProvider
from codemate.mcp.transport import SseTransport, StdioTransport


class FakeSseServer:
    """最小 MCP SSE 服务端：GET /sse 事件流 + POST /messages 响应。"""

    def __init__(self) -> None:
        self.sse_writers: list[asyncio.StreamWriter] = []
        self._server: asyncio.AbstractServer | None = None
        self.port = 0

    async def start(self) -> "FakeSseServer":
        self._server = await asyncio.start_server(self._handle, "127.0.0.1", 0)
        self.port = self._server.sockets[0].getsockname()[1]
        return self

    def _respond(self, req: dict) -> dict:
        method = req.get("method")
        if method == "initialize":
            return {
                "protocolVersion": "2024-11-05",
                "capabilities": {},
                "serverInfo": {"name": "fake", "version": "1.0"},
            }
        if method == "tools/list":
            return {"tools": [{
                "name": "echo",
                "description": "echo input",
                "inputSchema": {"type": "object", "properties": {}},
            }]}
        return {"ok": True}

    async def _handle(
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter,
    ) -> None:
        request_line = await reader.readline()
        if not request_line:
            writer.close()
            return
        method, path, _ = request_line.decode().split(" ", 2)
        headers: dict[str, str] = {}
        while True:
            line = await reader.readline()
            if line in (b"\r\n", b"\n", b""):
                break
            if b":" in line:
                key, _, value = line.decode().partition(":")
                headers[key.strip().lower()] = value.strip()

        if method == "GET" and path.startswith("/sse"):
            self.sse_writers.append(writer)
            writer.write(
                b"HTTP/1.1 200 OK\r\n"
                b"Content-Type: text/event-stream\r\n"
                b"Cache-Control: no-cache\r\n\r\n"
            )
            endpoint = f"http://127.0.0.1:{self.port}/messages"
            writer.write(f"event: endpoint\ndata: {endpoint}\n\n".encode())
            await writer.drain()
            return

        if method == "POST" and path.startswith("/messages"):
            length = int(headers.get("content-length", "0") or 0)
            body = await reader.readexactly(length) if length else b""
            req = json.loads(body)
            response = {
                "jsonrpc": "2.0",
                "id": req.get("id"),
                "result": self._respond(req),
            }
            for w in self.sse_writers:
                w.write(f"event: message\ndata: {json.dumps(response)}\n\n".encode())
                await w.drain()
            writer.write(b"HTTP/1.1 202 Accepted\r\nContent-Length: 0\r\n\r\n")
            await writer.drain()
            writer.close()
            return

        writer.write(b"HTTP/1.1 404 Not Found\r\nContent-Length: 0\r\n\r\n")
        await writer.drain()
        writer.close()

    async def stop(self) -> None:
        for w in self.sse_writers:
            w.close()
        if self._server:
            self._server.close()
            await self._server.wait_closed()


@pytest.fixture
async def sse_server():
    server = FakeSseServer()
    await server.start()
    yield server
    await server.stop()


@pytest.mark.asyncio
async def test_sse_roundtrip(sse_server):
    transport = SseTransport(f"http://127.0.0.1:{sse_server.port}/sse")
    await transport.start()
    try:
        resp = await transport.send({"jsonrpc": "2.0", "method": "ping"})
        assert resp["result"] == {"ok": True}
    finally:
        await transport.close()


@pytest.mark.asyncio
async def test_mcp_provider_over_sse(sse_server):
    transport = SseTransport(f"http://127.0.0.1:{sse_server.port}/sse")
    provider = MCPToolProvider(transport)
    await provider.start()
    try:
        assert provider.prefix == "mcp_fake"
        names = [t["name"] for t in provider.definitions()]
        assert "echo" in names
        result = await provider.execute("echo", {}, {})
        assert result["ok"] is True
    finally:
        await provider.close()


def test_sse_endpoint_json_format():
    transport = SseTransport("http://x/sse")
    transport._handle_endpoint(json.dumps({"uri": "http://x/messages", "sessionId": "abc"}))
    assert transport._endpoint == "http://x/messages"
    assert transport._session_id == "abc"
    transport._handle_endpoint("http://x/messages")
    assert transport._endpoint == "http://x/messages"


@pytest.mark.asyncio
async def test_sse_send_before_start_raises():
    transport = SseTransport("http://x/sse")
    with pytest.raises(RuntimeError):
        await transport.send({"jsonrpc": "2.0"})


def test_build_mcp_provider_stdio():
    provider = build_mcp_provider("fs", {"command": ["node", "server.js"]})
    assert isinstance(provider.transport, StdioTransport)


def test_build_mcp_provider_sse():
    provider = build_mcp_provider(
        "remote", {"transport": "sse", "url": "https://x/sse", "headers": {"A": "b"}}
    )
    assert isinstance(provider.transport, SseTransport)
    assert provider.transport.url == "https://x/sse"


def test_build_mcp_provider_missing_url():
    with pytest.raises(ValueError):
        build_mcp_provider("bad", {"transport": "sse"})


@pytest.mark.asyncio
async def test_stdio_concurrent_sends_are_serialized():
    """并发发送时响应按请求 id 正确匹配（不串线）"""
    server_code = (
        "import sys,json\n"
        "for line in sys.stdin:\n"
        "    line=line.strip()\n"
        "    if not line: continue\n"
        "    req=json.loads(line)\n"
        "    sys.stdout.write(json.dumps("
        "{'jsonrpc':'2.0','id':req['id'],'result':req.get('method')})+'\\n')\n"
        "    sys.stdout.flush()\n"
    )
    transport = StdioTransport([sys.executable, "-c", server_code])
    await transport.start()
    try:
        async def one(i):
            resp = await transport.send({"jsonrpc": "2.0", "method": f"m{i}"})
            assert resp["id"] == i + 1
            assert resp["result"] == f"m{i}"
        await asyncio.gather(*[one(i) for i in range(5)])
    finally:
        await transport.close()
