### Task 13: MCPToolProvider — 完成

**文件**: `codemate/mcp/client.py` (新建)

**实现**: `MCPToolProvider` 类实现 `ToolProvider` 协议，通过 `McpTransport` 与 MCP 服务器通信。

**关键点**:
- `start()`: 发送 `initialize`/`tools/list` 请求，提取 server name 并构建工具定义列表
- `execute()`: 通过 `tools/call` 发送工具调用，**id 使用 `str(uuid.uuid4())`**
- `_convert()`: 将 MCP 工具描述转为 `ToolDef` 格式
- `close()`: 关闭传输连接

**验证**: `python -c "from codemate.mcp.client import MCPToolProvider; print('OK')"` — OK

**提交**: `6452f8a` — `feat(mcp): add MCPToolProvider mapping MCP servers to ToolProvider`
