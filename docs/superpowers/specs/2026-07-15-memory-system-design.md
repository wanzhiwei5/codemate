# CodeMate 记忆子系统设计文档

> 日期: 2026-07-15
> 方案: MemoryManager + MemoryService + MemoryTool (方案 C)

---

## 1. 类型与存储接口

### 核心类型

```python
@dataclass
class MemoryEntry:
    id: str                          # UUID
    session_id: str
    project: str                     # workspace 路径
    content: str                     # 对话摘要 / 记忆片段
    embedding: list[float] | None    # 向量
    source: str                      # "summary" | "manual" | "conversation"
    tags: list[str]
    created_at: datetime
    access_count: int = 0


class MemoryQuery(TypedDict, total=False):
    text: str
    embedding: list[float] | None    # 调用方可预传入向量
    top_k: int                       # 默认 5
    project: str | None
    source: str | None
    min_score: float                 # 默认 0.3
```

### Repository（全部 async）

```python
class MemoryRepository(ABC):
    async def add(self, entry: MemoryEntry) -> None: ...
    async def get(self, entry_id: str) -> MemoryEntry | None: ...
    async def get_many(self, ids: list[str]) -> list[MemoryEntry]: ...
    async def list(self, session_id=None, project=None, limit=50) -> list[MemoryEntry]: ...
    async def delete(self, entry_id: str) -> bool: ...
    async def search(self, query: MemoryQuery) -> list[MemoryEntry]: ...
```

### Embedder（全部 async）

```python
class Embedder(ABC):
    async def embed(self, text: str) -> list[float]: ...
    async def batch_embed(self, texts: list[str]) -> list[list[float]]: ...
```

### HybridMemoryRepository

联合 SQLite（结构化元数据）+ Chroma（向量搜索）。`search()` 使用 `get_many` 批量取回，避免 N+1 查询。

---

## 2. MemoryManager + 会话生命周期

### MemoryManager

```python
class MemoryManager:
    async def remember(content, session_id, project, source="conversation", tags=None) -> str
    async def summarize_session(summary, session_id, project) -> str  # 接收预生成摘要
    async def recall(text, project=None, top_k=5) -> list[MemoryEntry]
    async def recent(project, limit=10) -> list[MemoryEntry]
    async def forget(entry_id) -> bool
    async def decay(project, days=30) -> int
```

- MemoryManager 自身不调 LLM；摘要由 MemoryService 调用 LLM 生成后传入
- `decay` 清理 N 天未访问的记忆

### 压缩与 _trim_messages 关系

| 机制 | 触发时机 | 行为 |
|------|---------|------|
| `Agent._trim_messages` | 每轮工具执行后 | 截断单条 >30K 字符、限制最近 10 轮 |
| MemoryManager 压缩 | `on_session_end` | 超出 20 轮的旧轮次 → LLM 摘要 → 存入记忆 |

两者互补，不是替代。

### ctx.memory["messages"] 维护契约

`Agent.run()` 在以下位置同步写入 `ctx.memory["messages"] = list(messages)`：
- 每轮迭代末尾（`_trim_messages` 之后）
- `max_steps` 超限分支（追加终止消息后）
- `on_session_end` 调用前（最终状态）

---

## 3. MemoryService + MemoryTool

### MemoryService（实现 Service 协议）

```python
class MemoryService(Service):
    def __init__(manager, model, project, max_turns=20)

    async def on_pre_llm(messages, tools) -> None:
        # 用户提问 → MemoryManager.recall() → 追加到 messages[0]["content"] 末尾
        # 使用 _injected 标志防重复注入
        # 格式: "## 相关历史记忆\n- [mm-dd] 摘要..."

    async def on_session_end(ctx) -> None:
        # ctx.memory["messages"] → 超出 max_turns 的旧轮次 → LLM 摘要
        # → MemoryManager.summarize_session(summary) → JSON 快照持久化
```

### MemoryTool（LLM 可调用）

```python
async def memory(args: dict, ctx: ToolContext) -> ToolResult:
    # action: "remember" → MemoryManager.remember()
    # action: "recall"  → MemoryManager.recall()
    # action: "forget"  → MemoryManager.forget()
    # memory_manager 为空时返回 "记忆服务未启用"
```

通过 `ctx["memory_manager"]` 获取 MemoryManager，由 Agent 在构造 ToolContext 时注入。

### 完整调用链

```
用户: "上次我们讨论过 URL 解析方案，是什么来着？"
  ├─ on_pre_llm → MemoryManager.recall("URL 解析方案")
  │   └→ Chroma 语义检索 → SQLite 取原文 → 注入 system 消息末尾
  ├─ LLM: (看到历史记忆)"根据历史记录，方案A：正则先行..."
  ├─ LLM: 调用 memory({action: "remember", content: "用户确认方案A"})
  │   └→ MemoryManager.remember() → SQLite + Chroma
  └─ on_session_end → LLM 压缩旧轮次 → MemoryManager.summarize_session()
```

---

## 4. 目录结构与集成

### 目录

```
codemate/memory/
├── __init__.py
├── types.py          # MemoryEntry, MemoryQuery
├── repository.py     # MemoryRepository(ABC), SqliteRepo, ChromaRepo, HybridRepo
├── manager.py        # MemoryManager
└── embedder.py       # Embedder(ABC), OpenAIEmbedder, LocalEmbedder, DummyEmbedder

codemate/services/memory_service.py   # MemoryService
codemate/tools/_memory.py             # MemoryTool
```

### Agent 改造

| 改动 | 说明 |
|------|------|
| `Agent.__init__` + `memory_manager` | 可选参数，默认 None |
| `ToolContext.memory_manager` | 新增字段 |
| `_execute_tools` | 注入 `memory_manager` 到 ToolContext |
| `ctx.memory["messages"]` 同步 | 每轮迭代 + max_steps 分支 + 最终 |

### CLI 集成

```python
if os.environ.get("CODEMENT_EMBEDDINGS"):
    manager = MemoryManager(
        HybridMemoryRepository(
            SqliteRepo(".codemate/memory.db"),
            ChromaRepo("codemate_memories"),
        ),
        OpenAIEmbedder(base_url, api_key),
    )
    services.insert(0, MemoryService(manager, model, str(workspace)))
else:
    manager = None

agent = Agent(model, tools, sink, services,
              security_context=security, memory_manager=manager)
```

无 embedding API 时整个记忆子系统优雅降级，不影响核心功能。

### 依赖

```toml
[project.optional-dependencies]
memory = ["chromadb>=0.5.0", "sqlite-utils>=3.0"]
```

### 测试策略

| 层级 | 内容 | 数量 |
|------|------|:---:|
| 单元 — SqliteRepo | add/get/get_many/list/delete | 6 |
| 单元 — MemoryManager | remember/recall/forget/recent/decay | 6 |
| 单元 — MemoryTool | 三个 action 正常/异常/降级 | 5 |
| 单元 — MemoryService | 注入/去重/空结果/摘要 | 4 |
| 集成 — Agent+Memory | 完整演练：提问→recall→注入→回答→remember→压缩 | 2 |
