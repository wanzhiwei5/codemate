### Task 12: MCP Transport Layer — 完成报告

**状态**: 已完成

**创建文件**:
- `codemate/mcp/__init__.py` — 包初始化
- `codemate/mcp/transport.py` — 传输层实现

**实现内容**:
- `McpTransport(ABC)` — 抽象基类，定义 `start()`、`send(message)`、`close()` 接口
- `StdioTransport(McpTransport)` — 基于 asyncio subprocess 的 stdio JSON-RPC 传输，支持自定义 env
- `SseTransport(McpTransport)` — SSE 传输桩，方法暂未实现

**验证**:
- 导入验证通过：`python -c "from codemate.mcp.transport import StdioTransport; print('OK')"` → OK

**提交**:
- Commit: `feat(mcp): add MCP transport layer (stdio + SSE stub)`
- Hash: `d1b26b2`
