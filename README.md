# CodeMate — 轻量终端 AI 编码助手

> **协议导向分层架构 — 自实现 Agent Loop + Tool Calling，纯 Python + httpx，零框架依赖。**
>
> 支持流式输出、异步并发工具调用、MCP 协议、跨会话记忆、多模型适配。

---

## 架构

```
                    ┌──────────────┐
                    │     CLI      │
                    └──────┬───────┘
                           │
                    ┌──────▼───────┐
                    │    Agent     │  ← 只依赖 4 个协议，不依赖实现
                    └──┬───┬───┬───┘
                       │   │   │
          ┌────────────┼───┼───┼────────────┐
          ▼            ▼   ▼   ▼            ▼
   ┌──────────┐ ┌──────────┐ ┌──────────┐ ┌──────────┐
   │  Model   │ │   Tool   │ │  Output  │ │ Service  │
   │ Provider │ │ Provider │ │   Sink   │ │  (hooks) │
   ├──────────┤ ├──────────┤ ├──────────┤ ├──────────┤
   │ DeepSeek │ │ 内置 5件 │ │ Terminal │ │  Git     │
   │ OpenAI   │ │ MCP 扩展 │ │  (ANSI)  │ │Telemetry │
   │ Ollama   │ │ Memory   │ │          │ │ Memory   │
   └──────────┘ └──────────┘ └──────────┘ └──────────┘
```

**四个核心协议**：`ModelProvider` | `ToolProvider` | `OutputSink` | `Service`

## 功能

| 功能 | 状态 |
|------|:--:|
| 流式输出（逐 token + 推理过程暗色显示）| 已完成 |
| 异步并发工具调用（asyncio.gather + 30s 超时）| 已完成 |
| 多模型适配（DeepSeek / OpenAI / Ollama）| 已完成 |
| 危险命令确认（编辑预览 / rm 二次确认）| 已完成 |
| 路径沙箱（`Path.relative_to()` 防穿越）| 已完成 |
| 敏感文件拦截（.env / id_rsa / .pem 拒绝读写）| 已完成 |
| Git 自动提交（session 结束 git add + commit）| 已完成 |
| Token 用量统计（`--verbose` 模式）| 已完成 |
| MCP 协议（stdio / SSE transport，CLI 按配置接入）| 已完成 |
| 跨会话记忆（SQLite + 向量余弦 + 文本混合检索 + LLM 摘要压缩）| 已完成 |
| 交互模式多轮对话记忆 | 已完成 |

## 快速开始

```bash
# 1. 设置 API Key
export DEEPSEEK_API_KEY="sk-xxx"

# 2. 单次模式
python -m codemate "列出当前目录的文件"

# 3. 交互模式（多轮对话，/clear 清除记忆）
python -m codemate

# 4. 详细模式（显示 token 用量）
python -m codemate --verbose "读取 README.md"

# 5. 用 Ollama 本地模型
export DEEPSEEK_BASE_URL="http://localhost:11434/v1"
export DEEPSEEK_API_KEY="ollama"
python -m codemate --model "qwen2.5:7b" "hello"
```

### 启用记忆子系统

```bash
export CODEMENT_EMBEDDINGS=1
python -m codemate "记住：项目使用方案 A 解析 URL"
# 下次启动自动注入相关记忆到上下文
```

也可以在 `.codemate/config.yaml` 中开启：`memory.enabled: true`。

### 接入 MCP 服务

在 `.codemate/config.yaml` 中配置 `mcp_servers`，支持 stdio 与 SSE 两种传输，
启动时自动握手并合并工具列表（详见 `config.example.yaml`）。

## 项目结构

```
codemate/
├── pyproject.toml                  # 核心依赖: httpx
├── codemate/
│   ├── cli.py                      # CLI 入口 + 依赖组装
│   ├── core/
│   │   ├── protocols.py            # 4 个 ABC 协议
│   │   ├── types.py                # 所有 TypedDict + SessionContext
│   │   ├── agent.py                # Agent 主循环 + StreamCollator
│   │   ├── prompt_builder.py       # System prompt 多来源拼装
│   │   ├── security.py             # SecurityContext (路径沙箱 + 命令检查)
│   │   └── exceptions.py           # 异常体系
│   ├── models/
│   │   └── openai_compatible.py    # DeepSeek / OpenAI / Ollama 统一适配
│   ├── tools/
│   │   ├── builtin.py              # BuiltinToolProvider (6工具)
│   │   ├── _read_file.py           # 读文件
│   │   ├── _edit_file.py           # SEARCH/REPLACE 编辑（预览→确认）
│   │   ├── _search_code.py         # 代码搜索
│   │   ├── _list_files.py          # 目录浏览
│   │   ├── _run_command.py         # 命令执行（4层安全）
│   │   └── _memory.py              # 记忆工具（remember/recall/forget）
│   ├── memory/                     # 记忆子系统
│   │   ├── types.py                # MemoryEntry, MemoryQuery
│   │   ├── repository.py           # MemoryRepository(ABC) + SqliteRepository（向量+文本混合检索）
│   │   ├── manager.py              # MemoryManager
│   │   └── embedder.py             # Embedder(ABC) + OpenAI/Dummy
│   ├── mcp/                        # MCP 协议
│   │   ├── transport.py            # StdioTransport, SseTransport（均已实现）
│   │   └── client.py               # MCPToolProvider
│   ├── sinks/
│   │   └── terminal.py             # TerminalOutput (ANSI 彩色渲染)
│   ├── services/
│   │   ├── git.py                  # GitService (auto-commit)
│   │   ├── telemetry.py            # TelemetryService (token 统计)
│   │   └── memory_service.py       # MemoryService (记忆注入/压缩)
│   ├── constants.py                # 纯数据配置
│   └── repo_map.py                 # 项目结构扫描
└── tests/                          # 102 个测试
```

## 测试

```bash
pytest tests/ -v
# 102 passed
```

## 配置

四层优先级：CLI 参数 > 环境变量 > 项目级 `.codemate/config.yaml` > 全局 `~/.codemate/config.yaml` > 默认值。详见 `config.example.yaml`。

## Docker

```bash
docker compose run --rm codemate "列出文件"
```

镜像大小 ~150MB，工作目录统一为 `/workspace`。详见 `Dockerfile`。

## 生产落地

CI/CD 流水线、版本规划、安全体系、发布检查清单详见 [PRODUCTION_ROADMAP.md](PRODUCTION_ROADMAP.md)。

## 参考

- [MiniCode](https://github.com/LiuMengxuan04/MiniCode) — 轻量 Claude Code 实现
- [Aider](https://github.com/Aider-AI/aider) — AI 结对编程工具
