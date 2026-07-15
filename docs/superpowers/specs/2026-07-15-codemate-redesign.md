# CodeMate 2.0 重构设计文档

> 日期: 2026-07-15
> 方案: 协议导向分层架构 (方案 C)

---

## 1. 核心协议定义

### 前置类型定义

```python
class ToolCall(TypedDict):
    id: str
    name: str
    arguments: str                 # JSON 字符串

class Usage(TypedDict):
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int

class ModelResponse(TypedDict):
    content: Optional[str]
    tool_calls: list[ToolCall]
    finish_reason: Optional[str]
    usage: Optional[Usage]

class DeltaToolCall(TypedDict):
    id: Optional[str]
    index: int                    # 区分同一轮中的多个并行工具调用
    name: Optional[str]           # 首帧出现
    arguments: str                # 增量 JSON 片段

class StreamChunk(TypedDict):
    delta_content: str
    delta_reasoning: str
    delta_tool_calls: list[DeltaToolCall]
    finish_reason: Optional[str]

class ToolResult(TypedDict):
    ok: bool
    output: str
    needs_confirm: bool           # 默认 False

class ToolDef(TypedDict):
    name: str
    description: str
    parameters: dict              # JSON Schema

class ToolContext(TypedDict):
    workspace: str
    session_id: str
    security: "SecurityContext"   # 内置工具使用，MCP 工具可忽略
```

### 1.1 ModelProvider

```python
class ModelProvider(ABC):
    @abstractmethod
    async def chat(self, messages: list[dict], tools: list[dict]) -> ModelResponse: ...

    @abstractmethod
    async def chat_stream(self, messages: list[dict], tools: list[dict]) -> AsyncIterator[StreamChunk]: ...
```

- `chat` / `chat_stream` 严格二分，无 `stream` 参数
- 全面 `async`，适配 MCP 官方 SDK 的异步生态

### 1.2 ToolProvider

```python
class ToolProvider(ABC):
    prefix: str = ""

    @abstractmethod
    def definitions(self) -> list[ToolDef]: ...

    @abstractmethod
    async def execute(self, name: str, args: dict, ctx: ToolContext) -> ToolResult: ...
```

- `prefix` 解决多 provider 名称冲突，Agent 合并 definitions 时自动加 `{prefix}/`
- `execute` 接收 `ToolContext` 获取 workspace、session、安全上下文
- 工具永远不抛未捕获异常，错误通过 `ToolResult(ok=False)` 返回

### 1.3 OutputSink

```python
class OutputSink(ABC):
    def on_reasoning(self, chunk: str) -> None: ...
    def on_text(self, chunk: str) -> None: ...
    def on_tool_start(self, tool_id: str, name: str, args: dict) -> None: ...
    def on_tool_result(self, tool_id: str, name: str, result: ToolResult) -> None: ...
    def on_tool_error(self, tool_id: str, name: str, error: Exception) -> None: ...
    def on_error(self, error: str) -> None: ...
    def on_finish(self, usage: Usage) -> None: ...
```

- `tool_id` 支持并行工具调用的独立进度追踪
- `on_reasoning` 支持 DeepSeek-R1 / o1 推理痕迹渲染

### 1.4 Service

```python
class Service(ABC):
    def on_session_start(self, ctx: "SessionContext") -> None: ...
    def on_session_end(self, ctx: "SessionContext") -> None: ...
    def on_pre_llm(self, messages: list[dict], tools: list[dict]) -> Optional[list[dict]]: ...
    def on_post_llm(self, response: ModelResponse) -> Optional[ModelResponse]: ...
    def on_pre_tool(self, tool_id: str, name: str, args: dict) -> None: ...
    def on_post_tool(self, tool_id: str, name: str, result: ToolResult) -> None: ...
    def on_tool_error(self, tool_id: str, name: str, error: Exception) -> None: ...

    def describe(self) -> str:
        """返回服务能力描述，由 PromptBuilder 注入 system prompt"""
        return ""
```

- `on_pre_llm` 可修改 prompt 或短路返回缓存结果
- `on_post_llm` 可替换响应用于校验/重试

### 1.5 SessionContext + Agent

```python
@dataclass
class SessionContext:
    session_id: str
    workspace: Path
    config: dict
    memory: dict

class Agent:
    def __init__(
        self,
        model: ModelProvider,
        tools: list[ToolProvider],
        sink: OutputSink,
        services: list[Service],
    ): ...

    async def run(self, user_input: str, ctx: SessionContext) -> None: ...
```

---

## 2. 目录结构

```
codemate/
├── __init__.py
├── __main__.py
├── cli.py                          # async main() 入口 + 交互循环 + 配置加载
│
├── core/                           # 零外部依赖
│   ├── __init__.py
│   ├── protocols.py                # ModelProvider, ToolProvider, OutputSink, Service (ABC)
│   ├── types.py                    # 所有 TypedDict + SessionContext dataclass
│   ├── exceptions.py               # CodeMateError, ModelError, ToolError, PathTraversalError
│   ├── agent.py                    # Agent + StreamCollator + _trim_messages
│   ├── prompt_builder.py           # 多来源 system prompt 拼装
│   └── security.py                 # SecurityContext: 路径沙箱、命令检查、输出脱敏
│
├── models/
│   ├── __init__.py
│   └── openai_compatible.py        # DeepSeek / OpenAI / Ollama 统一适配
│
├── tools/
│   ├── __init__.py
│   ├── builtin.py                  # BuiltinToolProvider: 注册 5 个工具
│   ├── _read_file.py
│   ├── _edit_file.py
│   ├── _search_code.py
│   ├── _list_files.py
│   └── _run_command.py
│
├── mcp/
│   ├── __init__.py
│   ├── transport.py                # StdioTransport, SseTransport
│   └── client.py                   # MCPToolProvider (实现 ToolProvider)
│
├── sinks/
│   ├── __init__.py
│   └── terminal.py                 # TerminalOutput (富文本终端渲染)
│
├── services/
│   ├── __init__.py
│   ├── git.py                      # GitService: auto-commit
│   └── telemetry.py                # TelemetryService: token 用量统计
│
├── repo_map.py                     # 项目结构扫描 (不变)
├── constants.py                    # 纯数据常量: IGNORE_DIRS, TEXT_EXTENSIONS 等
└── py.typed
```

---

## 3. Agent 核心循环 + 流式输出

### StreamCollator

输入 `AsyncIterator[StreamChunk]`，按 `index` 累积增量 JSON 碎片，输出完整 content + tool_calls + finish_reason + usage。

### Agent.run() 核心循环

```
初始化 → on_session_start → while steps < max_steps:
  1. 合并所有 ToolProvider.definitions()（加 prefix）
  2. on_pre_llm (可短路缓存)
  3. model.chat_stream → StreamCollator → sink.on_reasoning / on_text
  4. 无 tool_calls → on_post_llm → sink.on_finish → break
  5. 构建 ToolCall 列表
  6. on_post_llm (接收修改)
  7. 写入 assistant 消息
  8. asyncio.gather 并发执行工具（asyncio.wait_for 超时 30s）
  9. 用户确认流程 (needs_confirm 检查)
  10. 工具结果写回消息列表 → _trim_messages → 继续循环
超出 max_steps → 追加终止消息 → 最后一次 LLM 调用 → 输出 → on_session_end
```

关键设计点：
- 工具执行带超时保护 (`asyncio.wait_for`)
- 用户确认流程直接修改 `results` 列表元素（非局部变量）
- 最大步数超限后的 LLM 调用同样经过 `on_pre_llm` / `on_post_llm` 钩子

---

## 4. Prompt 构建 + 安全层

### PromptBuilder

```
build(ctx, tool_defs, services) → system_prompt
  ├── _identity_rules()          # 固定身份 + 行为规则
  ├── _workspace_info(workspace) # 动态工作区信息
  ├── repo_map 生成              # 项目结构感知
  ├── _tool_list(tool_defs)      # 已合并前缀的工具清单
  ├── _service_hints(services)   # 各 Service.describe() 汇总
  └── _response_protocol()       # 固定响应协议
```

- 工具定义由 Agent.run() 在每次迭代前动态传入（支持 MCP 热变更）
- 服务描述由各 Service 实例自行提供 (`describe()`)

### SecurityContext

- `safe_resolve_path(path)` — 使用 `Path.relative_to()` 检测路径穿越（禁止字符串前缀检查）
- `is_sensitive(path)` — 敏感文件拦截（.env, id_rsa, .pem 等）
- `check_command(cmd)` — 三层命令安全（黑名单拦截 / 中风险确认 / 通过）
- `sanitize_output(text)` — 输出脱敏（隐藏 API key、token 等）

### 安全集成

- `SecurityContext` 通过 `ToolContext.security` 传给内置工具
- MCP 工具通过不注入 `security` 字段实现隔离
- `constants.py` 缩减为纯数据配置文件（~20 行）

---

## 5. MCP 协议模块

### 传输层 (transport.py)

- `McpTransport(ABC)` — `start/send/close`
- `StdioTransport(command, env)` — 子进程 stdio 通信
- `SseTransport(url, headers)` — HTTP SSE 通信

### MCPToolProvider (client.py)

- 实现 `ToolProvider` 协议
- `start()` → 执行 initialize 握手 + tools/list
- `prefix` 由 server name 决定（如 `mcp_filesystem`）
- `execute()` → 调用 `tools/call`（id 使用唯一 UUID，不只用 session_id）
- 工具超时使用 `asyncio.wait_for`

### CLI 配置 (codemate.yaml)

```yaml
mcp_servers:
  filesystem:
    command: ["npx", "-y", "@anthropic/mcp-server-filesystem", "."]
  remote:
    transport: sse
    url: "https://mcp.example.com/sse"
```

---

## 6. 服务层

### GitService

- `on_session_start` — 记录 workspace + 初始状态
- `on_post_tool` — 检测 `edit_file` 成功 → 标记 `_changes_detected`
- `on_session_end` — `git add -A` + `git commit`（可选 `git push`）
- `describe()` — 返回 auto-commit 行为描述

### TelemetryService

- `on_session_start` — 初始化 session 统计
- `on_post_llm` — 累计 token 数
- `on_pre_tool` — 累计工具调用数
- `on_session_end` — 输出用量摘要
- `describe()` — 返回空字符串

---

## 7. 错误处理与日志

### 三层错误策略

| 层级 | 策略 |
|------|------|
| 协议层 | `ModelError(可重试/不可重试)` / `ToolResult(ok=False)` |
| Agent 循环 | 指数退避重试 (3次) / `asyncio.wait_for` 超时 / `_trim_messages` 防溢出 |
| CLI 兜底 | 打印错误摘要 + 建议 → 退出码 1 |

### 自定义异常

- `CodeMateError` — 基类
- `ModelError(retryable)` — LLM 调用失败
- `ToolError` — 工具执行异常
- `PathTraversalError` — 路径穿越
- `ConfigError` — 配置错误

### 日志

- `logging.getLogger("codemate")`
- `--verbose` 控制级别 (`DEBUG` vs `WARNING`)

---

## 8. CLI 设计

```python
def main():
    config = load_config()           # codemate.yaml → dict
    config.update(vars(args))        # 命令行覆盖
    setup_logging(config["verbose"])

    ctx = SessionContext(...)
    security = SecurityContext(ctx.workspace)

    model = OpenAiCompatibleProvider(base_url, api_key, model)

    tools = [BuiltinToolProvider()]
    for name, cfg in config.get("mcp_servers", {}).items():
        provider = MCPToolProvider(transport)
        asyncio.run(provider.start(ctx))
        tools.append(provider)

    sink = TerminalOutput()

    services = []
    if config.get("git_auto_commit"): services.append(GitService())
    if config.get("telemetry"): services.append(TelemetryService())

    agent = Agent(model, tools, sink, services)

    if args.prompt:
        asyncio.run(agent.run(args.prompt, ctx))
    else:
        asyncio.run(interactive_loop(agent, ctx))

    for p in mcp_providers:
        asyncio.run(p.close())
```

---

## 9. 测试策略

| 层级 | 内容 | 目标覆盖率 |
|------|------|:---:|
| 单元 — 协议 | StreamCollator, Chunk 合并, ToolResult | 100% |
| 单元 — 工具 | 5 个内置工具正常/异常/边界 + 路径穿越测试 | 90% |
| 单元 — 安全 | safe_resolve_path 穿越, check_command 黑白名单, sanitize_output | 100% |
| 单元 — Agent | Mock Provider 验证循环状态转换 | 85% |
| 集成 | 真实 API 调用 (`@pytest.mark.integration`) | 2-3 场景 |
| E2E | CLI → Agent → 文件修改 | 1-2 happy path |

关键测试场景：
- `test_stream_collator_parallel_tools` — 两个 index 同时累加
- `test_safe_resolve_path_traversal` — `../sibling_dir` 被拒绝
- `test_safe_resolve_path_symlink_bypass` — symlink→../secret 被拒绝
- `test_agent_run_tool_error_recovery` — 工具失败 → LLM 自行纠正
- `test_agent_run_max_steps` — 超步数 → 正常退出
- `test_agent_run_user_cancel_tool` — needs_confirm → 拒绝 → 结果写回
