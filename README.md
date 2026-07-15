# CodeMate — 轻量终端 AI 编码助手

> **自实现 Agent Loop + Tool Calling 的编码助手，纯 Python + httpx，零框架依赖。**
>
> 设计思路源自 MiniCode（轻量 Claude Code 实现）和 Aider（AI 结对编程工具）的源码阅读，
> 但用 Python 重写核心架构，去掉外部框架封装，每一行都自己实现。

---

## 项目动机

我用过 LangChain 的 `create_agent()` 和 LangGraph，但在调试时发现：
消息结构被中间件改来改去，出了错很难定位。
后来我读了 MiniCode 的 `agent-loop.ts`——核心就是一个 `model→tool→model` 循环，不到 80 行。

这让我意识到：**Agent 的本质是"消息列表的状态机"**。
于是决定用纯 Python + httpx 重写一个编码助手，彻底理解 tool calling 的每个细节。

---

## 架构设计

```
用户输入 "帮我改一下 main.py"
    │
    ▼
┌──────────────────────────────────────────────────────┐
│  CLI 入口 (cli.py)                                    │
│   → 隐私提示 / 日志配置                               │
│   → 构建 system prompt（含 Repo Map 项目结构感知）     │
│   → 初始化 ToolRegistry + ModelAdapter                │
└──────────────────┬───────────────────────────────────┘
                   │ messages: list[dict]
                   ▼
┌──────────────────────────────────────────────────────┐
│  Agent Loop (agent_loop.py)          model→tool→model │
│                                                       │
│  Step 0..N:                                           │
│    ① model_adapter.next(messages)                    │
│    ② 返回 "assistant" → 结束，输出最终回答             │
│    ③ 返回 "tool_calls" → 执行工具 → 结果塞回 → 回到①  │
│    ④ 工具报错 → 错误塞回 messages，让模型自我纠错      │
│    ⑤ 超过 max_steps → 自动终止                        │
└──────────────────┬───────────────────────────────────┘
                   │
    ┌──────────────┼──────────────┐
    ▼              ▼              ▼
┌──────────┐ ┌──────────┐ ┌──────────────┐
│  工具     │ │ 模型适配器 │ │  安全层       │
│  Registry │ │ DeepSeek │ │               │
│  5 个工具  │ │ API      │ │  路径沙箱     │
│          │ │ 重试/裁剪 │ │  敏感文件拦截  │
│          │ │ 连接池    │ │  命令黑名单    │
│          │ │ Token管理 │ │  输出截断     │
│          │ │          │ │  环境清理      │
└──────────┘ └──────────┘ └──────────────┘
```

---

## 核心组件

| 组件 | 文件 | 行数 | 职责 |
|------|------|:----:|------|
| **Agent Loop** | `agent_loop.py` | 150 | model→tool→model 循环，工具错误重试，用户确认 |
| **ToolRegistry** | `tool_registry.py` | 120 | 工具注册/查找/校验/执行 |
| **ModelAdapter** | `model_adapter.py` | 240 | DeepSeek API 封装，指数退避重试，连接池复用 |
| **PromptBuilder** | `prompt_builder.py` | 66 | 多源 system prompt 组装 |
| **Repo Map** | `repo_map.py` | 93 | 项目目录结构扫描，注入 LLM 上下文 |
| **5 个工具** | `tools/*.py` | 420 | read_file / edit_file / search_code / list_files / run_command |
| **CLI** | `cli.py` | 240 | 入口 + verbose 调试模式 + 隐私提示 |
| **安全层** | `constants.py` | 100 | 路径沙箱 / 敏感文件黑名单 / 命令黑名单 / 环境清理 |

---

## 关键设计决策

### 1. 为什么不用 LangChain？

> 核心 loop 只有 60 行，框架反而让调试变难。
> 自己实现可以精确控制每一次 API 调用的 payload，
> 理解 tool calling 消息格式的每个字段。

### 2. 工具报错怎么处理？

> 不抛异常，不终止循环。工具错误格式化为 `tool` 消息塞回 messages，
> 让 LLM 看到错误后自行修正重试。
> 这体现了 "让模型自我纠错" 的设计理念。

### 3. 多工具调用是串行还是并发？

> 当前为串行执行。ToolRegistry.execute() 设计为可扩展，
> 未来可改用 asyncio.gather 并发执行互不依赖的调用。

### 4. 怎么防止危险命令？

> 四层防护：
> 1. **命令长度限制**：超 10K 字符直接拒绝
> 2. **黑名单拦截**：`rm -rf /`、`sudo`、`mkfs` 等直接拒绝
> 3. **环境清理**：子进程自动移除 `DEEPSEEK_API_KEY` 等敏感环境变量
> 4. **执行前确认**：高风险命令要求用户输入 y/n，非 TTY 环境自动拒绝

### 5. 怎么保护隐私？

> - **路径沙箱**：所有文件工具限定工作目录内，防止路径穿越
> - **敏感文件拦截**：`.env`、私钥、凭据文件等自动阻止读取
> - **输出脱敏**：命令输出中 API Key、密码、私钥被 `****` 替换
> - **启动提示**：首次运行打印隐私警告，用户知情

### 6. 上下文窗口怎么管理？

> 滑动窗口裁剪：保留 system prompt + 最近 20 条消息。
> 单条消息超 30K 字符时自动截断。
> 如果仍然超长，继续丢弃最早的历史消息。

---

## 快速开始

```bash
# 1. 复制环境变量模板
cp .env.example .env
# 编辑 .env，填入 DEEPSEEK_API_KEY

# 2. 运行
uv run --directory codemate python -m codemate "帮我看看这个项目"

# 3. 详细模式（显示每次 API 调用）
uv run --directory codemate python -m codemate --verbose "搜索所有 Python 文件"
```

---

## 项目结构

```
codemate/
├── pyproject.toml              # 唯一依赖: httpx
├── .env.example                # 环境变量模板
├── codemate/
│   ├── cli.py                  # CLI 入口 + 参数解析 + 隐私提示
│   ├── agent_loop.py           # ⭐ 核心 Agent 循环（非 TTY 保护）
│   ├── tool_registry.py        # ⭐ 工具注册表
│   ├── model_adapter.py        # DeepSeek API 封装（连接池复用）
│   ├── prompt_builder.py       # System Prompt 组装
│   ├── repo_map.py             # 项目结构感知
│   ├── constants.py            # 路径沙箱 / 敏感文件黑名单 / 共享常量
│   ├── py.typed                # PEP 561 类型标记
│   └── tools/
│       ├── read_file.py        # 读文件（沙箱 + 敏感拦截 + 截断）
│       ├── edit_file.py        # SEARCH/REPLACE 编辑（沙箱保护）
│       ├── search_code.py      # 代码搜索（沙箱 + 敏感跳过）
│       ├── list_files.py       # 目录浏览（沙箱保护）
│       └── run_command.py      # 命令执行（4 层安全防护 + 输出脱敏）
├── tests/
│   └── test_agent.py           # 20 个测试用例
└── README.md
```

**总代码量：约 1300 行**（含测试约 1700 行）

---

## 测试

```bash
pytest tests/ -v
# 20 passed
```

---

## 后续扩展方向

- [ ] **并发工具调用** — 用 asyncio.gather 并行执行独立工具
- [ ] **tree-sitter 符号映射** — 升级 Repo Map，提取函数/类签名
- [ ] **Git 集成** — 修改后自动 commit（参考 Aider）
- [ ] **MCP 协议支持** — 接入外部工具生态（参考 MiniCode）
- [ ] **流式输出** — 逐 token 显示模型生成内容

---

## 参考项目

- [MiniCode](https://github.com/LiuMengxuan04/MiniCode) — 轻量 Claude Code 实现（TypeScript）
- [Aider](https://github.com/Aider-AI/aider) — AI 结对编程工具（Python）

## Test
