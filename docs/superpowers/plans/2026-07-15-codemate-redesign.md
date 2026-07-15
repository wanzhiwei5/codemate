# CodeMate 2.0 重构实施计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 将 CodeMate 从 ~570 行单体架构重构为协议导向分层架构，新增流式输出、MCP 协议、Git 集成和通用模型适配。

**Architecture:** 定义 4 个核心协议 (ModelProvider, ToolProvider, OutputSink, Service)，Agent 主循环通过协议与各实现通信。MCP 工具和内置工具通过 ToolProvider 统一，多模型通过 ModelProvider 统一。

**Tech Stack:** Python 3.12+, httpx, asyncio, pytest, mypy, ruff

## Global Constraints

- 唯一直接依赖：`httpx>=0.28.0`
- 所有协议为 `async` (MCP 生态要求)
- `safe_resolve_path` 必须使用 `Path.relative_to()` 而非字符串前缀检查
- MCP `tools/call` 的 `id` 使用唯一 UUID
- `ToolResult.needs_confirm` 默认 `False`
- 工具执行超时默认 30 秒 (`asyncio.wait_for`)
- YAGNI: 不在 spec 范围内的功能坚决不留接口

---

### Task 1: 核心类型定义

**Files:**
- Create: `codemate/core/__init__.py`
- Create: `codemate/core/types.py`
- Test: `tests/test_core_types.py`

**Interfaces:**
- Produces: `ToolCall`, `Usage`, `ModelResponse`, `DeltaToolCall`, `StreamChunk`, `ToolResult`, `ToolDef`, `ToolContext`, `SessionContext`

- [ ] **Step 1: 创建 `codemate/core/__init__.py` 空文件**

```bash
New-Item -ItemType File -Path "codemate\core\__init__.py"
```

- [ ] **Step 2: 编写 `codemate/core/types.py`**

```python
"""CodeMate 核心类型定义 —— 所有 TypedDict 和 dataclass"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional, TypedDict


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
    security: Optional[object]    # SecurityContext，MCP 工具可为 None


@dataclass
class SessionContext:
    session_id: str
    workspace: Path
    config: dict = field(default_factory=dict)
    memory: dict = field(default_factory=dict)
```

- [ ] **Step 3: 编写测试 `tests/test_core_types.py`**

```python
"""测试核心类型定义的构造和默认值"""
import json
from pathlib import Path

from codemate.core.types import (
    ToolCall, ToolResult, ToolDef, ToolContext,
    ModelResponse, StreamChunk, DeltaToolCall,
    Usage, SessionContext,
)


def test_tool_result_default_needs_confirm():
    r = ToolResult(ok=True, output="done")
    assert r["ok"] is True
    assert r["output"] == "done"
    assert r["needs_confirm"] is False


def test_tool_result_with_confirm():
    r = ToolResult(ok=True, output="danger", needs_confirm=True)
    assert r["needs_confirm"] is True


def test_tool_call_structure():
    tc = ToolCall(id="call_1", name="read_file", arguments='{"path": "src/main.py"}')
    assert tc["id"] == "call_1"
    assert tc["name"] == "read_file"
    args = json.loads(tc["arguments"])
    assert args["path"] == "src/main.py"


def test_delta_tool_call():
    dtc = DeltaToolCall(id=None, index=0, name="read_file", arguments='{"path":')
    assert dtc["index"] == 0
    assert dtc["name"] == "read_file"
    assert dtc["id"] is None


def test_stream_chunk():
    chunk = StreamChunk(
        delta_content="Hello",
        delta_reasoning="Let me think...",
        delta_tool_calls=[],
        finish_reason=None,
    )
    assert chunk["delta_content"] == "Hello"
    assert chunk["delta_reasoning"] == "Let me think..."
    assert chunk["finish_reason"] is None


def test_model_response():
    response = ModelResponse(
        content="Final answer",
        tool_calls=[],
        finish_reason="stop",
        usage=Usage(prompt_tokens=100, completion_tokens=50, total_tokens=150),
    )
    assert response["content"] == "Final answer"
    assert response["finish_reason"] == "stop"
    assert response["usage"]["total_tokens"] == 150


def test_session_context_defaults():
    ctx = SessionContext(session_id="abc123", workspace=Path("/tmp"))
    assert ctx.session_id == "abc123"
    assert ctx.workspace == Path("/tmp")
    assert ctx.config == {}
    assert ctx.memory == {}


def test_tool_context():
    ctx = ToolContext(workspace="/tmp", session_id="s1", security=None)
    assert ctx["workspace"] == "/tmp"
    assert ctx["security"] is None


def test_tool_def():
    td = ToolDef(
        name="read_file",
        description="Read file content",
        parameters={"type": "object", "properties": {"path": {"type": "string"}}},
    )
    assert td["name"] == "read_file"
    assert "path" in td["parameters"]["properties"]
```

- [ ] **Step 4: 运行测试确认通过**

```bash
pytest tests/test_core_types.py -v
```
Expected: 9 PASS

- [ ] **Step 5: 提交**

```bash
git add codemate/core/__init__.py codemate/core/types.py tests/test_core_types.py
git commit -m "feat(core): add core type definitions (TypedDict + SessionContext)"
```

---

### Task 2: 自定义异常体系

**Files:**
- Create: `codemate/core/exceptions.py`
- Test: `tests/test_exceptions.py`

**Interfaces:**
- Produces: `CodeMateError`, `ModelError(retryable)`, `ToolError`, `PathTraversalError`, `ConfigError`

- [ ] **Step 1: 编写 `codemate/core/exceptions.py`**

```python
"""CodeMate 异常体系"""

from __future__ import annotations


class CodeMateError(Exception):
    """所有 CodeMate 异常的基类"""
    pass


class ModelError(CodeMateError):
    """LLM 模型调用失败"""
    def __init__(self, message: str, retryable: bool = True) -> None:
        super().__init__(message)
        self.retryable = retryable


class ToolError(CodeMateError):
    """工具执行异常"""
    pass


class PathTraversalError(CodeMateError):
    """路径穿越 / 越界访问"""
    pass


class ConfigError(CodeMateError):
    """配置错误"""
    pass
```

- [ ] **Step 2: 编写测试 `tests/test_exceptions.py`**

```python
"""测试异常体系的构造和属性"""

import pytest
from codemate.core.exceptions import (
    CodeMateError, ModelError, ToolError, PathTraversalError, ConfigError,
)


def test_code_mate_error_is_standard_exception():
    assert issubclass(CodeMateError, Exception)


def test_model_error_default_retryable():
    e = ModelError("API timeout")
    assert e.retryable is True
    assert str(e) == "API timeout"


def test_model_error_non_retryable():
    e = ModelError("Invalid API key", retryable=False)
    assert e.retryable is False


def test_all_exceptions_inherit_from_base():
    assert issubclass(ModelError, CodeMateError)
    assert issubclass(ToolError, CodeMateError)
    assert issubclass(PathTraversalError, CodeMateError)
    assert issubclass(ConfigError, CodeMateError)


def test_exceptions_can_be_caught():
    with pytest.raises(PathTraversalError):
        raise PathTraversalError("../secret is forbidden")


def test_config_error_with_message():
    e = ConfigError("Missing DEEPSEEK_API_KEY")
    assert "DEEPSEEK_API_KEY" in str(e)
```

- [ ] **Step 3: 运行测试确认通过**

```bash
pytest tests/test_exceptions.py -v
```
Expected: 6 PASS

- [ ] **Step 4: 提交**

```bash
git add codemate/core/exceptions.py tests/test_exceptions.py
git commit -m "feat(core): add exception hierarchy (CodeMateError, ModelError, ToolError)"
```

---

### Task 3: 核心协议定义 (ABC)

**Files:**
- Create: `codemate/core/protocols.py`
- Test: `tests/test_protocols.py`

**Interfaces:**
- Consumes: `ToolResult`, `ToolDef`, `ToolContext`, `ModelResponse`, `StreamChunk`, `Usage`, `SessionContext` (from Task 1)
- Produces: `ModelProvider(ABC)`, `ToolProvider(ABC)`, `OutputSink(ABC)`, `Service(ABC)`

- [ ] **Step 1: 编写 `codemate/core/protocols.py`**

```python
"""CodeMate 核心协议 —— 4 个抽象基类"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import AsyncIterator
from typing import Optional

from .types import (
    ModelResponse, StreamChunk, ToolContext, ToolDef,
    ToolResult, Usage, SessionContext,
)


class ModelProvider(ABC):
    """LLM 模型适配器"""

    @abstractmethod
    async def chat(
        self, messages: list[dict], tools: list[dict],
    ) -> ModelResponse:
        """同步返回完整响应"""
        ...

    @abstractmethod
    async def chat_stream(
        self, messages: list[dict], tools: list[dict],
    ) -> AsyncIterator[StreamChunk]:
        """流式返回响应块"""
        ...


class ToolProvider(ABC):
    """工具来源 —— 内置工具和 MCP 工具统一接口"""

    prefix: str = ""

    @abstractmethod
    def definitions(self) -> list[ToolDef]:
        """返回不带前缀的原始工具定义列表"""
        ...

    @abstractmethod
    async def execute(
        self, name: str, args: dict, ctx: ToolContext,
    ) -> ToolResult:
        """执行工具，name 为不带前缀的原始名"""
        ...


class OutputSink(ABC):
    """输出目标 —— 解耦 Agent 循环和终端输出"""

    def on_reasoning(self, chunk: str) -> None:
        ...

    def on_text(self, chunk: str) -> None:
        ...

    def on_tool_start(self, tool_id: str, name: str, args: dict) -> None:
        ...

    def on_tool_result(self, tool_id: str, name: str, result: ToolResult) -> None:
        ...

    def on_tool_error(self, tool_id: str, name: str, error: Exception) -> None:
        ...

    def on_error(self, error: str) -> None:
        ...

    def on_finish(self, usage: Usage) -> None:
        ...


class Service(ABC):
    """生命周期钩子 —— 在 Agent Loop 的关键节点注入行为"""

    def on_session_start(self, ctx: SessionContext) -> None:
        ...

    def on_session_end(self, ctx: SessionContext) -> None:
        ...

    def on_pre_llm(
        self, messages: list[dict], tools: list[dict],
    ) -> Optional[list[dict]]:
        """可修改 prompt 或返回消息以短路 LLM 调用"""
        return None

    def on_post_llm(
        self, response: ModelResponse,
    ) -> Optional[ModelResponse]:
        """可替换响应用于校验/重试"""
        return None

    def on_pre_tool(self, tool_id: str, name: str, args: dict) -> None:
        ...

    def on_post_tool(self, tool_id: str, name: str, result: ToolResult) -> None:
        ...

    def on_tool_error(self, tool_id: str, name: str, error: Exception) -> None:
        ...

    def describe(self) -> str:
        """返回服务能力描述，由 PromptBuilder 注入 system prompt"""
        return ""
```

- [ ] **Step 2: 编写测试 `tests/test_protocols.py`**

```python
"""测试核心协议的抽象方法签名和默认实现"""

import pytest
from codemate.core.protocols import ModelProvider, ToolProvider, OutputSink, Service
from codemate.core.types import (
    ToolResult, ToolDef, ToolContext, ModelResponse,
    StreamChunk, Usage, SessionContext,
)


class TestModelProvider:
    def test_cannot_instantiate_directly(self):
        with pytest.raises(TypeError):
            ModelProvider()

    def test_subclass_must_implement_chat(self):
        class Incomplete(ModelProvider):
            pass
        with pytest.raises(TypeError):
            Incomplete()


class TestToolProvider:
    def test_default_prefix_is_empty(self):
        class MyProvider(ToolProvider):
            def definitions(self):
                return []
            async def execute(self, name, args, ctx):
                return ToolResult(ok=True, output="ok")
        p = MyProvider()
        assert p.prefix == ""

    def test_definitions_must_be_implemented(self):
        with pytest.raises(TypeError):
            ToolProvider()


class TestOutputSink:
    def test_default_methods_do_not_raise(self):
        class MySink(OutputSink):
            pass
        sink = MySink()
        sink.on_reasoning("think")
        sink.on_text("hello")
        sink.on_tool_start("id1", "read", {"path": "x"})
        sink.on_tool_result("id1", "read", ToolResult(ok=True, output="ok"))
        sink.on_tool_error("id1", "read", Exception("fail"))
        sink.on_error("general error")
        sink.on_finish(Usage(prompt_tokens=1, completion_tokens=1, total_tokens=2))


class TestService:
    def test_default_describe_returns_empty(self):
        class MyService(Service):
            pass
        svc = MyService()
        assert svc.describe() == ""

    def test_default_on_pre_llm_returns_none(self):
        svc = Service()
        assert svc.on_pre_llm([], []) is None

    def test_default_on_post_llm_returns_none(self):
        svc = Service()
        resp = ModelResponse(content="ok", tool_calls=[], finish_reason="stop", usage=None)
        assert svc.on_post_llm(resp) is None
```

- [ ] **Step 3: 运行测试确认通过**

```bash
pytest tests/test_protocols.py -v
```
Expected: 8 PASS

- [ ] **Step 4: 提交**

```bash
git add codemate/core/protocols.py tests/test_protocols.py
git commit -m "feat(core): add core protocol ABCs (ModelProvider, ToolProvider, OutputSink, Service)"
```

---

### Task 4: 安全模块

**Files:**
- Create: `codemate/core/security.py`
- Test: `tests/test_security.py`

**Interfaces:**
- Consumes: `PathTraversalError` (from Task 2)
- Produces: `SecurityContext` 类，包含 `safe_resolve_path`, `is_sensitive`, `check_command`, `sanitize_output`

- [ ] **Step 1: 编写 `codemate/core/security.py`**

```python
"""CodeMate 安全模块 —— 路径沙箱、命令检查、输出脱敏"""

from __future__ import annotations

import re
from pathlib import Path

from .exceptions import PathTraversalError


class CommandVerdict:
    """命令安全检查结果"""

    def __init__(self, allowed: bool, needs_confirm: bool, reason: str = "") -> None:
        self.allowed = allowed
        self.needs_confirm = needs_confirm
        self.reason = reason


class SecurityContext:
    """每个 Session 实例化一个，绑定 workspace"""

    SENSITIVE_PATTERNS = [
        re.compile(p)
        for p in [
            r"\.env$", r"\.env\..*", r"^credentials",
            r"secrets?", r"id_rsa", r"id_ed25519",
            r"\.pem$", r"\.key$",
        ]
    ]

    BLOCKED_COMMANDS = [
        "rm -rf /", "sudo rm", "mkfs", "chmod 777",
        "> /dev/sda", "dd if=",
    ]

    DANGEROUS_COMMANDS = [
        "rm ", "git push --force", "pip install",
        "npm install -g", "docker rm", "shutdown", "reboot",
    ]

    MAX_CMD_LENGTH = 10_000

    _SECRET_RE = re.compile(
        r'\b(api_?key|apikey|secret|token|password|passwd)\s*[:=]\s*\S+',
        re.IGNORECASE,
    )

    def __init__(self, workspace: Path) -> None:
        self.workspace = workspace.resolve()

    def safe_resolve_path(self, path: str) -> Path:
        candidate = (self.workspace / path).resolve()
        try:
            candidate.relative_to(self.workspace)
        except ValueError:
            raise PathTraversalError(f"路径越界: {path}")
        if candidate.is_symlink():
            real = candidate.resolve()
            try:
                real.relative_to(self.workspace)
            except ValueError:
                raise PathTraversalError(f"符号链接越界: {path} -> {real}")
            return real
        return candidate

    def is_sensitive(self, path: Path) -> bool:
        name = path.name
        return any(p.search(name) for p in self.SENSITIVE_PATTERNS)

    def check_command(self, cmd: str) -> CommandVerdict:
        if len(cmd) > self.MAX_CMD_LENGTH:
            return CommandVerdict(False, False, "命令超长，拒绝执行")
        for pattern in self.BLOCKED_COMMANDS:
            if pattern in cmd:
                return CommandVerdict(False, False, f"危险命令被拦截: {pattern}")
        for pattern in self.DANGEROUS_COMMANDS:
            if pattern in cmd:
                return CommandVerdict(True, True, f"中风险命令需确认: {pattern}")
        return CommandVerdict(True, False, "")

    def sanitize_output(self, text: str) -> str:
        return self._SECRET_RE.sub(r'\1=***REDACTED***', text)
```

- [ ] **Step 2: 编写测试 `tests/test_security.py`**

```python
"""测试 SecurityContext 的路径沙箱、命令检查和输出脱敏"""

import tempfile
from pathlib import Path

import pytest
from codemate.core.security import SecurityContext, CommandVerdict
from codemate.core.exceptions import PathTraversalError


@pytest.fixture
def tmp_workspace():
    with tempfile.TemporaryDirectory() as d:
        yield Path(d)


class TestSafeResolvePath:
    def test_normal_path_inside_workspace(self, tmp_workspace):
        sec = SecurityContext(tmp_workspace)
        result = sec.safe_resolve_path("src/main.py")
        assert result == (tmp_workspace / "src/main.py").resolve()

    def test_path_traversal_with_dotdot(self, tmp_workspace):
        sec = SecurityContext(tmp_workspace)
        with pytest.raises(PathTraversalError):
            sec.safe_resolve_path("../../../etc/passwd")

    def test_path_traversal_sibling_directory(self, tmp_workspace):
        parent = tmp_workspace.parent
        sibling = parent / "sibling_dir"
        sibling.mkdir(parents=True, exist_ok=True)
        sec = SecurityContext(tmp_workspace)
        with pytest.raises(PathTraversalError):
            sec.safe_resolve_path(f"../{sibling.name}/secret.txt")

    def test_absolute_path_rejected(self, tmp_workspace):
        sec = SecurityContext(tmp_workspace)
        with pytest.raises(PathTraversalError):
            sec.safe_resolve_path(str(Path("/etc/passwd")))


class TestIsSensitive:
    def test_env_file_is_sensitive(self, tmp_workspace):
        sec = SecurityContext(tmp_workspace)
        assert sec.is_sensitive(Path(".env")) is True

    def test_id_rsa_is_sensitive(self, tmp_workspace):
        sec = SecurityContext(tmp_workspace)
        assert sec.is_sensitive(Path("id_rsa")) is True

    def test_pem_is_sensitive(self, tmp_workspace):
        sec = SecurityContext(tmp_workspace)
        assert sec.is_sensitive(Path("cert.pem")) is True

    def test_normal_py_file_is_not_sensitive(self, tmp_workspace):
        sec = SecurityContext(tmp_workspace)
        assert sec.is_sensitive(Path("main.py")) is False


class TestCheckCommand:
    def test_normal_command_allowed(self, tmp_workspace):
        sec = SecurityContext(tmp_workspace)
        v = sec.check_command("ls -la")
        assert v.allowed is True
        assert v.needs_confirm is False

    def test_blocked_command_rm_rf_root(self, tmp_workspace):
        sec = SecurityContext(tmp_workspace)
        v = sec.check_command("rm -rf /")
        assert v.allowed is False

    def test_dangerous_command_needs_confirm(self, tmp_workspace):
        sec = SecurityContext(tmp_workspace)
        v = sec.check_command("rm temp.txt")
        assert v.allowed is True
        assert v.needs_confirm is True

    def test_too_long_command_rejected(self, tmp_workspace):
        sec = SecurityContext(tmp_workspace)
        v = sec.check_command("x" * 10_001)
        assert v.allowed is False

    def test_pip_install_needs_confirm(self, tmp_workspace):
        sec = SecurityContext(tmp_workspace)
        v = sec.check_command("pip install requests")
        assert v.needs_confirm is True


class TestSanitizeOutput:
    def test_api_key_redacted(self, tmp_workspace):
        sec = SecurityContext(tmp_workspace)
        result = sec.sanitize_output("api_key=sk-abc123")
        assert "sk-abc123" not in result
        assert "***REDACTED***" in result

    def test_token_redacted(self, tmp_workspace):
        sec = SecurityContext(tmp_workspace)
        result = sec.sanitize_output('token: "ghp_secret123"')
        assert "ghp_secret123" not in result
        assert "***REDACTED***" in result

    def test_normal_text_unchanged(self, tmp_workspace):
        sec = SecurityContext(tmp_workspace)
        text = "Hello, this is normal output"
        assert sec.sanitize_output(text) == text
```

- [ ] **Step 3: 运行测试确认通过**

```bash
pytest tests/test_security.py -v
```
Expected: 15 PASS

- [ ] **Step 4: 提交**

```bash
git add codemate/core/security.py tests/test_security.py
git commit -m "feat(core): add SecurityContext (path sandbox, command check, output sanitize)"
```

---

### Task 5: PromptBuilder 迁移

**Files:**
- Create: `codemate/core/prompt_builder.py`
- Modify: `codemate/prompt_builder.py` (之后删除)
- Test: `tests/test_prompt_builder.py`

**Interfaces:**
- Consumes: `Service.describe()`, `SessionContext`, `ToolDef`, `repo_map.generate_repo_map()`
- Produces: `PromptBuilder.build(ctx, tool_defs, services) -> str`

- [ ] **Step 1: 读取原 `codemate/prompt_builder.py` 理解现有逻辑**

```bash
# 查看现有 prompt_builder.py 的结构
```

- [ ] **Step 2: 编写 `codemate/core/prompt_builder.py`**

```python
"""System prompt 构建器 —— 从多个来源组装 system prompt"""

from __future__ import annotations

import platform
from pathlib import Path
from typing import TYPE_CHECKING

from ..repo_map import generate_repo_map

if TYPE_CHECKING:
    from .protocols import Service
    from .types import SessionContext, ToolDef


class PromptBuilder:

    def build(
        self,
        ctx: SessionContext,
        tool_defs: list[ToolDef],
        services: list[Service],
    ) -> str:
        parts: list[str] = []
        parts.append(self._identity_rules())
        parts.append(self._workspace_info(ctx.workspace))
        repo_map = generate_repo_map(ctx.workspace)
        if repo_map:
            parts.append(f"## 项目结构概览\n\n{repo_map}")
        parts.append(self._tool_list(tool_defs))
        hints = self._service_hints(services)
        if hints:
            parts.append(hints)
        parts.append(self._response_protocol())
        return "\n\n".join(parts)

    def _identity_rules(self) -> str:
        return (
            "你是一个终端 AI 编码助手。\n"
            "规则：\n"
            "- 简洁回复，不输出冗长解释\n"
            "- 不猜测或生造 URL\n"
            "- 遵循项目现有代码风格\n"
            "- 永远不要在代码中添加注释（除非被要求）\n"
            "- 不暴露密钥、token 等敏感信息\n"
            "- 修改文件前先读取文件内容\n"
            "- 使用 SEARCH/REPLACE 模式编辑文件"
        )

    def _workspace_info(self, workspace: Path) -> str:
        return (
            f"当前工作目录: {workspace}\n"
            f"操作系统: {platform.system()} {platform.release()}"
        )

    def _tool_list(self, tool_defs: list[ToolDef]) -> str:
        lines = ["## 可用工具\n"]
        for td in tool_defs:
            lines.append(f"- **{td['name']}**: {td['description']}")
        return "\n".join(lines)

    def _service_hints(self, services: list[Service]) -> str:
        hints = [svc.describe() for svc in services if svc.describe()]
        if not hints:
            return ""
        return "## 启用的服务\n\n" + "\n".join(f"- {h}" for h in hints)

    def _response_protocol(self) -> str:
        return (
            "回复格式：\n"
            "- 不要用 markdown 代码块包裹代码输出\n"
            "- 工具调用时使用 JSON 格式参数\n"
            "- 遇到不确定的情况主动提问"
        )
```

- [ ] **Step 3: 编写测试 `tests/test_prompt_builder.py`**

```python
"""测试 PromptBuilder 的正确组装"""

from pathlib import Path

from codemate.core.prompt_builder import PromptBuilder
from codemate.core.types import SessionContext
from codemate.core.protocols import Service


class FakeGitService(Service):
    def describe(self) -> str:
        return "auto-commit after session"


class SilentService(Service):
    pass


def test_build_includes_workspace():
    builder = PromptBuilder()
    ctx = SessionContext(session_id="s1", workspace=Path("/tmp/project"))
    result = builder.build(ctx, [], [])
    assert "/tmp/project" in result


def test_build_includes_tool_definitions():
    builder = PromptBuilder()
    ctx = SessionContext(session_id="s1", workspace=Path("/tmp"))
    tools = [{"name": "read_file", "description": "Read a file", "parameters": {}}]
    result = builder.build(ctx, tools, [])
    assert "read_file" in result
    assert "Read a file" in result


def test_build_includes_service_hints():
    builder = PromptBuilder()
    ctx = SessionContext(session_id="s1", workspace=Path("/tmp"))
    result = builder.build(ctx, [], [FakeGitService()])
    assert "auto-commit" in result


def test_silent_service_not_included():
    builder = PromptBuilder()
    ctx = SessionContext(session_id="s1", workspace=Path("/tmp"))
    result = builder.build(ctx, [], [SilentService()])
    assert "启用的服务" not in result


def test_build_includes_identity_rules():
    builder = PromptBuilder()
    ctx = SessionContext(session_id="s1", workspace=Path("/tmp"))
    result = builder.build(ctx, [], [])
    assert "AI 编码助手" in result


def test_build_includes_response_protocol():
    builder = PromptBuilder()
    ctx = SessionContext(session_id="s1", workspace=Path("/tmp"))
    result = builder.build(ctx, [], [])
    assert "markdown 代码块" in result
```

- [ ] **Step 4: 运行测试确认通过**

```bash
pytest tests/test_prompt_builder.py -v
```
Expected: 6 PASS

- [ ] **Step 5: 提交**

```bash
git add codemate/core/prompt_builder.py tests/test_prompt_builder.py
git commit -m "feat(core): add PromptBuilder with multi-source system prompt assembly"
```

---

### Task 6: StreamCollator + Agent 主循环

**Files:**
- Create: `codemate/core/agent.py`
- Test: `tests/test_agent.py` (重写)

**Interfaces:**
- Consumes: `ModelProvider`, `ToolProvider`, `OutputSink`, `Service`, `SessionContext`, `ToolContext`, `StreamChunk`, `ToolCall`, `ToolResult`, `PromptBuilder`
- Produces: `StreamCollator`, `Agent`

- [ ] **Step 1: 编写 `codemate/core/agent.py` — StreamCollator**

```python
"""Agent 核心循环 + 流式收集器"""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator
from typing import Optional

from .types import (
    ModelResponse, StreamChunk, ToolCall, ToolResult,
    ToolContext, SessionContext,
)
from .protocols import ModelProvider, ToolProvider, OutputSink, Service
from .prompt_builder import PromptBuilder


class StreamCollator:
    """将流式 StreamChunk 累积为完整的 content + tool_calls"""

    def __init__(self) -> None:
        self.content_parts: list[str] = []
        self.reasoning_parts: list[str] = []
        self.tool_bufs: dict[int, dict] = {}
        self.finish_reason: Optional[str] = None
        self.usage: Optional[dict] = None

    def feed(self, chunk: StreamChunk) -> None:
        if chunk["delta_reasoning"]:
            self.reasoning_parts.append(chunk["delta_reasoning"])
        if chunk["delta_content"]:
            self.content_parts.append(chunk["delta_content"])
        for dtc in chunk.get("delta_tool_calls", []):
            idx = dtc["index"]
            if idx not in self.tool_bufs:
                self.tool_bufs[idx] = {"id": None, "name": None, "arguments": ""}
            buf = self.tool_bufs[idx]
            if dtc.get("id"):
                buf["id"] = dtc["id"]
            if dtc.get("name"):
                buf["name"] = dtc["name"]
            buf["arguments"] += dtc.get("arguments", "")
        if chunk.get("finish_reason"):
            self.finish_reason = chunk["finish_reason"]

    def result(self) -> tuple[str, dict[int, dict], Optional[str], Optional[dict]]:
        content = "".join(self.content_parts)
        return (content, dict(self.tool_bufs), self.finish_reason, self.usage)
```

- [ ] **Step 2: 编写测试 `tests/test_agent.py` — StreamCollator 部分**

```python
"""测试 Agent 核心循环和 StreamCollator"""

import pytest
from codemate.core.agent import StreamCollator
from codemate.core.types import StreamChunk, DeltaToolCall


class TestStreamCollator:
    def test_single_text_chunk(self):
        c = StreamCollator()
        c.feed(StreamChunk(
            delta_content="Hello, ",
            delta_reasoning="",
            delta_tool_calls=[],
            finish_reason=None,
        ))
        c.feed(StreamChunk(
            delta_content="world!",
            delta_reasoning="",
            delta_tool_calls=[],
            finish_reason="stop",
        ))
        content, bufs, finish, _ = c.result()
        assert content == "Hello, world!"
        assert finish == "stop"
        assert bufs == {}

    def test_stream_with_reasoning(self):
        c = StreamCollator()
        c.feed(StreamChunk(
            delta_content="",
            delta_reasoning="Let me think",
            delta_tool_calls=[],
            finish_reason=None,
        ))
        assert "".join(c.reasoning_parts) == "Let me think"

    def test_parallel_tool_calls(self):
        c = StreamCollator()
        c.feed(StreamChunk(
            delta_content="",
            delta_reasoning="",
            delta_tool_calls=[
                DeltaToolCall(id="call_0", index=0, name="read_file", arguments='{"path": '),
                DeltaToolCall(id="call_1", index=1, name="read_file", arguments='{"path": '),
            ],
            finish_reason=None,
        ))
        c.feed(StreamChunk(
            delta_content="",
            delta_reasoning="",
            delta_tool_calls=[
                DeltaToolCall(id=None, index=0, name=None, arguments='"a.py"}'),
                DeltaToolCall(id=None, index=1, name=None, arguments='"b.py"}'),
            ],
            finish_reason="tool_calls",
        ))
        _, bufs, finish, _ = c.result()
        assert finish == "tool_calls"
        assert len(bufs) == 2
        assert bufs[0]["name"] == "read_file"
        assert bufs[0]["id"] == "call_0"
        assert '"a.py"}' in bufs[0]["arguments"]
        assert bufs[1]["name"] == "read_file"
        assert bufs[1]["id"] == "call_1"
        assert '"b.py"}' in bufs[1]["arguments"]

    def test_tool_call_without_id_uses_none(self):
        c = StreamCollator()
        c.feed(StreamChunk(
            delta_content="",
            delta_reasoning="",
            delta_tool_calls=[
                DeltaToolCall(id=None, index=0, name="search", arguments='{"q":"test"}'),
            ],
            finish_reason=None,
        ))
        _, bufs, _, _ = c.result()
        assert bufs[0]["id"] is None
        assert bufs[0]["name"] == "search"

    def test_empty_stream(self):
        c = StreamCollator()
        content, bufs, finish, _ = c.result()
        assert content == ""
        assert bufs == {}
        assert finish is None
```

- [ ] **Step 3: 运行 StreamCollator 测试确认通过**

```bash
pytest tests/test_agent.py -v -k "StreamCollator"
```
Expected: 5 PASS

- [ ] **Step 4: 编写 Agent 主类（接续 `codemate/core/agent.py`）**

```python
class Agent:
    """协议导向 Agent 主循环"""

    def __init__(
        self,
        model: ModelProvider,
        tools: list[ToolProvider],
        sink: OutputSink,
        services: list[Service],
    ) -> None:
        self.model = model
        self.tools = tools
        self.sink = sink
        self.services = services
        self.prompt_builder = PromptBuilder()

    async def run(self, user_input: str, ctx: SessionContext) -> None:
        system_prompt = self.prompt_builder.build(ctx, self._merge_tool_defs(), self.services)
        messages: list[dict] = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_input},
        ]
        steps = 0
        max_steps = ctx.config.get("max_steps", 10)

        for svc in self.services:
            svc.on_session_start(ctx)

        while steps < max_steps:
            steps += 1
            tool_defs = self._merge_tool_defs()

            # Pre-LLM hooks
            for svc in self.services:
                result = svc.on_pre_llm(messages, tool_defs)
                if result is not None:
                    messages.append({"role": "assistant", "content": result})
                    break
            else:
                # Stream LLM call
                collator = StreamCollator()
                async for chunk in self.model.chat_stream(messages, tool_defs):
                    if chunk["delta_reasoning"]:
                        self.sink.on_reasoning(chunk["delta_reasoning"])
                    if chunk["delta_content"]:
                        self.sink.on_text(chunk["delta_content"])
                    collator.feed(chunk)

                content, tool_bufs, finish, usage = collator.result()

                if not tool_bufs:
                    # Final answer — no tool calls
                    response = ModelResponse(
                        content=content, tool_calls=[], finish_reason=finish, usage=usage,
                    )
                    for svc in self.services:
                        modified = svc.on_post_llm(response)
                        if modified:
                            response = modified
                    messages.append({"role": "assistant", "content": content})
                    self.sink.on_finish(response.get("usage", {}))
                    break

                # Build tool calls
                tool_calls: list[ToolCall] = []
                for index in sorted(tool_bufs.keys()):
                    buf = tool_bufs[index]
                    tool_calls.append(ToolCall(
                        id=buf["id"] or f"call_{index}",
                        name=buf["name"] or "",
                        arguments=buf["arguments"],
                    ))

                # Post-LLM hooks
                response = ModelResponse(
                    content=content, tool_calls=tool_calls, finish_reason=finish, usage=usage,
                )
                for svc in self.services:
                    modified = svc.on_post_llm(response)
                    if modified:
                        response = modified
                        tool_calls = modified.get("tool_calls", tool_calls)

                # Write assistant message
                messages.append({
                    "role": "assistant",
                    "content": content or None,
                    "tool_calls": [
                        {
                            "id": tc["id"],
                            "type": "function",
                            "function": {"name": tc["name"], "arguments": tc["arguments"]},
                        }
                        for tc in tool_calls
                    ],
                })

                # Execute tools concurrently
                results = await self._execute_tools(tool_calls, ctx)

                # User confirmation
                for i, (tc, result) in enumerate(results):
                    if result["needs_confirm"]:
                        approved = await self.sink.ask_confirmation(
                            f"执行 {tc['name']}？\n{result['output']}\n[y/n]: "
                        )
                        if not approved:
                            results[i] = (tc, ToolResult(ok=False, output="用户取消操作"))
                            self.sink.on_tool_error(tc["id"], tc["name"], Exception("用户取消"))

                # Write tool results back
                for tc, result in results:
                    messages.append({
                        "role": "tool",
                        "tool_call_id": tc["id"],
                        "content": result["output"],
                    })

            # Trim messages to avoid context overflow
            messages = self._trim_messages(messages, ctx)

        else:
            # Max steps exceeded
            messages.append({
                "role": "user",
                "content": "已达到最大步数限制，请基于已有信息给出最终答案。",
            })
            for svc in self.services:
                svc.on_pre_llm(messages, [])
            final_response = await self.model.chat(messages, [])
            for svc in self.services:
                svc.on_post_llm(final_response)
            self.sink.on_text(final_response["content"] or "")
            self.sink.on_finish(final_response.get("usage", {}))

        for svc in self.services:
            svc.on_session_end(ctx)

    def _merge_tool_defs(self) -> list[dict]:
        result = []
        for tp in self.tools:
            for d in tp.definitions():
                name = f"{tp.prefix}/{d['name']}" if tp.prefix else d["name"]
                result.append({
                    "name": name,
                    "description": d["description"],
                    "parameters": d["parameters"],
                })
        return result

    async def _execute_tools(
        self, tool_calls: list[ToolCall], ctx: SessionContext,
    ) -> list[tuple[ToolCall, ToolResult]]:
        async def execute_one(tc: ToolCall) -> tuple[ToolCall, ToolResult]:
            tool_id = tc["id"]
            name = tc["name"]
            args = json.loads(tc["arguments"]) if tc["arguments"] else {}
            tool_ctx = ToolContext(
                workspace=str(ctx.workspace),
                session_id=ctx.session_id,
                security=None,  # 由 CLI 注入
            )
            self.sink.on_tool_start(tool_id, name, args)
            for svc in self.services:
                svc.on_pre_tool(tool_id, name, args)

            try:
                result = await asyncio.wait_for(
                    self._dispatch_tool(name, args, tool_ctx),
                    timeout=ctx.config.get("tool_timeout", 30),
                )
                if result["ok"]:
                    self.sink.on_tool_result(tool_id, name, result)
                    for svc in self.services:
                        svc.on_post_tool(tool_id, name, result)
                else:
                    self.sink.on_tool_error(tool_id, name, Exception(result["output"]))
                    for svc in self.services:
                        svc.on_tool_error(tool_id, name, Exception(result["output"]))
                return (tc, result)
            except asyncio.TimeoutError:
                error_result = ToolResult(ok=False, output=f"工具 {name} 执行超时")
                self.sink.on_tool_error(tool_id, name, TimeoutError("执行超时"))
                for svc in self.services:
                    svc.on_tool_error(tool_id, name, TimeoutError("执行超时"))
                return (tc, error_result)
            except Exception as e:
                error_result = ToolResult(ok=False, output=str(e))
                self.sink.on_tool_error(tool_id, name, e)
                for svc in self.services:
                    svc.on_tool_error(tool_id, name, e)
                return (tc, error_result)

        raw_results = await asyncio.gather(*[execute_one(tc) for tc in tool_calls])
        return list(raw_results)

    async def _dispatch_tool(self, name: str, args: dict, ctx: ToolContext) -> ToolResult:
        prefix, _, bare_name = name.rpartition("/")

        if prefix:
            for tp in self.tools:
                if tp.prefix == prefix:
                    return await tp.execute(bare_name, args, ctx)
        else:
            for tp in self.tools:
                if not tp.prefix:
                    return await tp.execute(bare_name, args, ctx)

        return ToolResult(ok=False, output=f"未找到工具: {name}")

    def _trim_messages(self, messages: list[dict], ctx: SessionContext) -> list[dict]:
        max_turns = ctx.config.get("max_turns", 10)
        max_chars = 30_000

        result = list(messages)
        for i in range(len(result)):
            if isinstance(result[i].get("content"), str) and len(result[i]["content"]) > max_chars:
                result[i] = {**result[i], "content": result[i]["content"][:max_chars] + "...(截断)"}

        non_system = [m for m in result if m["role"] != "system"]
        if len(non_system) > max_turns * 2:
            to_keep = max_turns * 2
            system_msgs = [m for m in result if m["role"] == "system"]
            result = system_msgs + non_system[-to_keep:]

        return result
```

- [ ] **Step 5: 编写 Agent 集成测试（Mock Providers）**

```python
class MockModel(ModelProvider):
    def __init__(self, responses: list[ModelResponse]):
        self.responses = responses
        self.call_count = 0

    async def chat(self, messages, tools):
        resp = self.responses[self.call_count % len(self.responses)]
        self.call_count += 1
        return resp

    async def chat_stream(self, messages, tools):
        resp = self.responses[self.call_count % len(self.responses)]
        self.call_count += 1
        if resp["tool_calls"]:
            # Simulate streaming tool call
            yield StreamChunk(
                delta_content="",
                delta_reasoning="",
                delta_tool_calls=[
                    DeltaToolCall(
                        id=tc["id"], index=i, name=tc["name"],
                        arguments=tc["arguments"],
                    )
                    for i, tc in enumerate(resp["tool_calls"])
                ],
                finish_reason="tool_calls",
            )
        else:
            yield StreamChunk(
                delta_content=resp["content"] or "",
                delta_reasoning="",
                delta_tool_calls=[],
                finish_reason=resp["finish_reason"],
            )

# ... tests for agent .run() ...
```

(This part will be completed in Task 16 with full integration tests.)

- [ ] **Step 6: 提交**

```bash
git add codemate/core/agent.py tests/test_agent.py
git commit -m "feat(core): add StreamCollator and Agent main loop"
```

---

### Task 7: OpenAI 兼容模型适配器

**Files:**
- Create: `codemate/models/__init__.py`
- Create: `codemate/models/openai_compatible.py`
- Test: `tests/test_model_adapter.py`

**Interfaces:**
- Consumes: `ModelProvider`, `ModelResponse`, `StreamChunk`, `DeltaToolCall` (all from core)
- Produces: `OpenAiCompatibleProvider`

- [ ] **Step 1: 创建 `codemate/models/__init__.py`**

```bash
New-Item -ItemType File -Path "codemate\models\__init__.py"
```

- [ ] **Step 2: 编写 `codemate/models/openai_compatible.py`**

```python
"""OpenAI 兼容接口模型适配器 — 支持 DeepSeek, OpenAI, Ollama 等"""

from __future__ import annotations

import json
from collections.abc import AsyncIterator
from typing import Optional

import httpx

from ..core.protocols import ModelProvider
from ..core.types import (
    ModelResponse, StreamChunk, DeltaToolCall,
    ToolCall, Usage,
)
from ..core.exceptions import ModelError


class OpenAiCompatibleProvider(ModelProvider):

    def __init__(
        self,
        base_url: str,
        api_key: str,
        model: str = "deepseek-chat",
        timeout: float = 120.0,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model = model
        self.client = httpx.AsyncClient(
            base_url=self.base_url,
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
            },
            timeout=httpx.Timeout(timeout),
        )

    async def chat(
        self, messages: list[dict], tools: list[dict],
    ) -> ModelResponse:
        return await self._chat(messages, tools, stream=False)

    async def chat_stream(
        self, messages: list[dict], tools: list[dict],
    ) -> AsyncIterator[StreamChunk]:
        async for chunk in self._chat_stream(messages, tools):
            yield chunk

    async def _chat(
        self, messages: list[dict], tools: list[dict], stream: bool,
    ) -> ModelResponse:
        body = {
            "model": self.model,
            "messages": messages,
            "stream": stream,
        }
        if tools:
            body["tools"] = [{"type": "function", "function": t} for t in tools]

        for attempt in range(3):
            try:
                resp = await self.client.post("/chat/completions", json=body)
                resp.raise_for_status()
                data = resp.json()
                choice = data["choices"][0]
                msg = choice.get("message", {})

                tool_calls: list[ToolCall] = []
                for tc in msg.get("tool_calls", []):
                    tool_calls.append(ToolCall(
                        id=tc["id"],
                        name=tc["function"]["name"],
                        arguments=tc["function"]["arguments"],
                    ))

                return ModelResponse(
                    content=msg.get("content"),
                    tool_calls=tool_calls,
                    finish_reason=choice.get("finish_reason"),
                    usage=self._extract_usage(data.get("usage")),
                )
            except httpx.HTTPStatusError as e:
                if e.response.status_code >= 500 and attempt < 2:
                    await asyncio.sleep(2 ** attempt)
                    continue
                raise ModelError(f"API 请求失败: {e}", retryable=e.response.status_code >= 500)
            except httpx.RequestError as e:
                if attempt < 2:
                    await asyncio.sleep(2 ** attempt)
                    continue
                raise ModelError(f"网络请求失败: {e}", retryable=True)

        raise ModelError("超过最大重试次数")

    async def _chat_stream(
        self, messages: list[dict], tools: list[dict],
    ) -> AsyncIterator[StreamChunk]:
        body = {
            "model": self.model,
            "messages": messages,
            "stream": True,
        }
        if tools:
            body["tools"] = [{"type": "function", "function": t} for t in tools]

        for attempt in range(3):
            try:
                async with self.client.stream("POST", "/chat/completions", json=body) as resp:
                    resp.raise_for_status()
                    async for line in resp.aiter_lines():
                        if not line.startswith("data: "):
                            continue
                        data_str = line[6:]
                        if data_str == "[DONE]":
                            break
                        data = json.loads(data_str)
                        choice = data["choices"][0]
                        delta = choice.get("delta", {})

                        delta_tool_calls: list[DeltaToolCall] = []
                        for dtc in delta.get("tool_calls", []):
                            delta_tool_calls.append(DeltaToolCall(
                                id=dtc.get("id"),
                                index=dtc.get("index", 0),
                                name=dtc.get("function", {}).get("name"),
                                arguments=dtc.get("function", {}).get("arguments", ""),
                            ))

                        yield StreamChunk(
                            delta_content=delta.get("content", "") or "",
                            delta_reasoning=delta.get("reasoning_content", "") or "",
                            delta_tool_calls=delta_tool_calls,
                            finish_reason=choice.get("finish_reason"),
                        )
                return
            except (httpx.HTTPStatusError, httpx.RequestError) as e:
                if attempt < 2:
                    await asyncio.sleep(2 ** attempt)
                    continue
                raise ModelError(f"流式请求失败: {e}", retryable=True)

    def _extract_usage(self, usage: Optional[dict]) -> Optional[Usage]:
        if not usage:
            return None
        return Usage(
            prompt_tokens=usage.get("prompt_tokens", 0),
            completion_tokens=usage.get("completion_tokens", 0),
            total_tokens=usage.get("total_tokens", 0),
        )
```

Since this file references `asyncio`, add the import:
```
import asyncio
```

- [ ] **Step 3: 提交**

```bash
git add codemate/models/__init__.py codemate/models/openai_compatible.py
git commit -m "feat(models): add OpenAiCompatibleProvider for DeepSeek/OpenAI/Ollama"
```

---

### Task 8: 内置工具迁移为 BuiltinToolProvider

**Files:**
- Create: `codemate/tools/__init__.py` (重写)
- Create: `codemate/tools/builtin.py`
- Modify: `codemate/tools/_read_file.py` (原 read_file.py 重命名)
- Modify: `codemate/tools/_edit_file.py` (原 edit_file.py 重命名)
- Modify: `codemate/tools/_search_code.py` (原 search_code.py 重命名)
- Modify: `codemate/tools/_list_files.py` (原 list_files.py 重命名)
- Modify: `codemate/tools/_run_command.py` (原 run_command.py 重命名)
- Test: `tests/test_builtin_tools.py`

**Interfaces:**
- Consumes: `ToolProvider`, `ToolDef`, `ToolResult`, `ToolContext`, `SecurityContext`
- Produces: `BuiltinToolProvider`

- [ ] **Step 1: 将 5 个工具文件重命名为 `_` 前缀**

```bash
Move-Item "codemate\tools\read_file.py" "codemate\tools\_read_file.py"
Move-Item "codemate\tools\edit_file.py" "codemate\tools\_edit_file.py"
Move-Item "codemate\tools\search_code.py" "codemate\tools\_search_code.py"
Move-Item "codemate\tools\list_files.py" "codemate\tools\_list_files.py"
Move-Item "codemate\tools\run_command.py" "codemate\tools\_run_command.py"
```

- [ ] **Step 2: 修改每个工具文件支持 ToolProvider 协议签名**

Each tool function needs to adapt to: `async def fn(args: dict, ctx: ToolContext) -> ToolResult`

修改 `_read_file.py`：
```python
"""文件读取工具"""
import os
from pathlib import Path
from codemate.core.types import ToolResult, ToolContext

async def read_file(args: dict, ctx: ToolContext) -> ToolResult:
    path = args.get("path", "")
    offset = args.get("offset", 0)
    limit = args.get("limit", 2000)

    security = ctx.get("security")
    try:
        resolved = security.safe_resolve_path(path) if security else Path(ctx["workspace"]) / path
    except Exception as e:
        return ToolResult(ok=False, output=str(e))

    if security and security.is_sensitive(resolved):
        return ToolResult(ok=False, output="敏感文件，拒绝读取")

    if not resolved.exists():
        return ToolResult(ok=False, output=f"文件不存在: {path}")
    if not resolved.is_file():
        return ToolResult(ok=False, output=f"不是文件: {path}")

    try:
        with open(resolved, encoding="utf-8", errors="replace") as f:
            lines = f.readlines()
        total = len(lines)
        sliced = lines[offset:offset + limit] if limit else lines[offset:]
        content = "".join(sliced)
        if len(content) > 50_000:
            content = content[:50_000] + "\n...(内容被截断)"
        return ToolResult(ok=True, output=content)
    except Exception as e:
        return ToolResult(ok=False, output=f"读取失败: {e}")
```

Similar adaptations for other 4 tools (edit_file, search_code, list_files, run_command), adding:
- `async def` signature
- `ToolContext` parameter
- `SecurityContext` usage via `ctx.get("security")`
- `needs_confirm=True` for run_command when command is dangerous

- [ ] **Step 3: 编写 `codemate/tools/builtin.py`**

```python
"""内置工具提供器"""

from __future__ import annotations

from ..core.protocols import ToolProvider
from ..core.types import ToolDef, ToolResult, ToolContext
from . import _read_file, _edit_file, _search_code, _list_files, _run_command


class BuiltinToolProvider(ToolProvider):
    prefix: str = ""

    _REGISTRY = {
        "read_file": {
            "def": ToolDef(
                name="read_file",
                description="读取文件内容，支持 offset 和 limit 参数",
                parameters={
                    "type": "object",
                    "properties": {
                        "path": {"type": "string", "description": "文件路径"},
                        "offset": {"type": "integer", "description": "起始行号"},
                        "limit": {"type": "integer", "description": "最大行数"},
                    },
                    "required": ["path"],
                },
            ),
            "fn": _read_file.read_file,
        },
        "edit_file": {
            "def": ToolDef(
                name="edit_file",
                description="通过 SEARCH/REPLACE 模式编辑文件",
                parameters={
                    "type": "object",
                    "properties": {
                        "path": {"type": "string", "description": "文件路径"},
                        "search": {"type": "string", "description": "要查找的文本"},
                        "replace": {"type": "string", "description": "替换后的文本"},
                    },
                    "required": ["path", "search", "replace"],
                },
            ),
            "fn": _edit_file.edit_file,
        },
        "search_code": {
            "def": ToolDef(
                name="search_code",
                description="在项目中搜索代码（支持正则表达式）",
                parameters={
                    "type": "object",
                    "properties": {
                        "pattern": {"type": "string", "description": "搜索模式"},
                        "path": {"type": "string", "description": "搜索目录"},
                    },
                    "required": ["pattern"],
                },
            ),
            "fn": _search_code.search_code,
        },
        "list_files": {
            "def": ToolDef(
                name="list_files",
                description="列出目录结构",
                parameters={
                    "type": "object",
                    "properties": {
                        "path": {"type": "string", "description": "目录路径"},
                    },
                    "required": [],
                },
            ),
            "fn": _list_files.list_files,
        },
        "run_command": {
            "def": ToolDef(
                name="run_command",
                description="执行 shell 命令（有安全限制）",
                parameters={
                    "type": "object",
                    "properties": {
                        "command": {"type": "string", "description": "要执行的命令"},
                    },
                    "required": ["command"],
                },
            ),
            "fn": _run_command.run_command,
        },
    }

    def definitions(self) -> list[ToolDef]:
        return [info["def"] for info in self._REGISTRY.values()]

    async def execute(
        self, name: str, args: dict, ctx: ToolContext,
    ) -> ToolResult:
        entry = self._REGISTRY.get(name)
        if not entry:
            return ToolResult(ok=False, output=f"未知工具: {name}")
        return await entry["fn"](args, ctx)
```

- [ ] **Step 4: 更新 `codemate/tools/__init__.py`**

```python
from .builtin import BuiltinToolProvider
__all__ = ["BuiltinToolProvider"]
```

- [ ] **Step 5: 编写测试**

```bash
pytest tests/test_builtin_tools.py -v
```

(At minimum: test each tool's definition presence, test read_file with valid/invalid path, test edit_file search/replace, test search_code, test list_files, test run_command safety check)

- [ ] **Step 6: 提交**

```bash
git add codemate/tools/
git commit -m "refactor(tools): migrate tools to BuiltinToolProvider with ToolProvider protocol"
```

---

### Task 9: Terminal 输出 Sink

**Files:**
- Create: `codemate/sinks/__init__.py`
- Create: `codemate/sinks/terminal.py`
- Test: `tests/test_sink.py`

**Interfaces:**
- Consumes: `OutputSink`, `ToolResult`, `Usage`
- Produces: `TerminalOutput`

- [ ] **Step 1: 创建目录和 `__init__.py`**

```bash
New-Item -ItemType Directory -Force -Path "codemate\sinks"
New-Item -ItemType File -Path "codemate\sinks\__init__.py"
```

- [ ] **Step 2: 编写 `codemate/sinks/terminal.py`**

```python
"""终端输出渲染"""

from __future__ import annotations

import sys
from ..core.protocols import OutputSink
from ..core.types import ToolResult, Usage


class TerminalOutput(OutputSink):

    def on_reasoning(self, chunk: str) -> None:
        sys.stdout.write(f"\033[2m{chunk}\033[0m")
        sys.stdout.flush()

    def on_text(self, chunk: str) -> None:
        sys.stdout.write(chunk)
        sys.stdout.flush()

    def on_tool_start(self, tool_id: str, name: str, args: dict) -> None:
        short_args = str(args)
        if len(short_args) > 80:
            short_args = short_args[:77] + "..."
        print(f"\n\033[33m[{tool_id}] 调用 {name}({short_args})...\033[0m")

    def on_tool_result(self, tool_id: str, name: str, result: ToolResult) -> None:
        summary = result["output"][:200].replace("\n", " ")
        print(f"\033[32m[{tool_id}] {name} 完成: {summary}\033[0m")

    def on_tool_error(self, tool_id: str, name: str, error: Exception) -> None:
        print(f"\033[31m[{tool_id}] {name} 失败: {error}\033[0m")

    def on_error(self, error: str) -> None:
        print(f"\n\033[31m错误: {error}\033[0m")

    def on_finish(self, usage: Usage) -> None:
        if usage:
            print(f"\n\033[90m(Tokens: {usage.get('total_tokens', 0)})\033[0m")

    async def ask_confirmation(self, prompt: str) -> bool:
        response = input(f"\n\033[33m{prompt}\033[0m")
        return response.strip().lower() in ("y", "yes", "是")
```

- [ ] **Step 3: 提交**

```bash
git add codemate/sinks/
git commit -m "feat(sinks): add TerminalOutput with colored rendering"
```

---

### Task 10: GitService

**Files:**
- Create: `codemate/services/__init__.py`
- Create: `codemate/services/git.py`
- Test: `tests/test_git_service.py`

**Interfaces:**
- Consumes: `Service`, `SessionContext`, `ToolResult`
- Produces: `GitService`

- [ ] **Step 1: 创建目录和文件**

```bash
New-Item -ItemType Directory -Force -Path "codemate\services"
New-Item -ItemType File -Path "codemate\services\__init__.py"
```

- [ ] **Step 2: 编写 `codemate/services/git.py`**

```python
"""Git 集成服务 —— session 结束自动提交"""

from __future__ import annotations

import subprocess
from ..core.protocols import Service
from ..core.types import SessionContext, ToolResult


class GitService(Service):

    def __init__(self, auto_commit: bool = True, auto_push: bool = False) -> None:
        self.auto_commit = auto_commit
        self.auto_push = auto_push
        self._workspace: str | None = None
        self._changes_detected: bool = False

    def describe(self) -> str:
        parts = []
        if self.auto_commit:
            parts.append("每次 session 结束后自动执行 git add -A && git commit")
        if self.auto_push:
            parts.append("commit 后自动 git push")
        return "；".join(parts) if parts else ""

    def on_session_start(self, ctx: SessionContext) -> None:
        self._workspace = str(ctx.workspace)
        self._changes_detected = False

    def on_post_tool(self, tool_id: str, name: str, result: ToolResult) -> None:
        if name in ("edit_file",) and result["ok"]:
            self._changes_detected = True

    def on_session_end(self, ctx: SessionContext) -> None:
        if not self.auto_commit or not self._changes_detected or not self._workspace:
            return
        try:
            subprocess.run(
                ["git", "add", "-A"], cwd=self._workspace,
                capture_output=True, timeout=30,
            )
            subprocess.run(
                ["git", "commit", "-m", "codemate: auto-commit"],
                cwd=self._workspace, capture_output=True, timeout=30,
            )
            if self.auto_push:
                subprocess.run(
                    ["git", "push"], cwd=self._workspace,
                    capture_output=True, timeout=30,
                )
        except Exception:
            pass  # 静默失败，不影响 Agent
```

- [ ] **Step 3: 提交**

```bash
git add codemate/services/ tests/test_git_service.py
git commit -m "feat(services): add GitService for auto-commit"
```

---

### Task 11: TelemetryService

**Files:**
- Create: `codemate/services/telemetry.py`
- Test: `tests/test_telemetry_service.py`

**Interfaces:**
- Consumes: `Service`, `SessionContext`, `ModelResponse`
- Produces: `TelemetryService`

- [ ] **Step 1: 编写 `codemate/services/telemetry.py`**

```python
"""遥测服务 —— Token 用量统计"""

from __future__ import annotations

import logging
import time

from ..core.protocols import Service
from ..core.types import SessionContext, ModelResponse

logger = logging.getLogger("codemate.telemetry")


class TelemetryService(Service):

    def __init__(self, enabled: bool = True) -> None:
        self.enabled = enabled
        self._session: dict = {}

    def describe(self) -> str:
        return ""

    def on_session_start(self, ctx: SessionContext) -> None:
        self._session = {
            "session_id": ctx.session_id,
            "start_time": time.time(),
            "total_prompt_tokens": 0,
            "total_completion_tokens": 0,
            "tool_calls": 0,
            "steps": 0,
        }

    def on_post_llm(self, response: ModelResponse) -> None:
        usage = response.get("usage")
        if usage:
            self._session["total_prompt_tokens"] += usage.get("prompt_tokens", 0)
            self._session["total_completion_tokens"] += usage.get("completion_tokens", 0)
        self._session["steps"] += 1
        return None

    def on_pre_tool(self, tool_id: str, name: str, args: dict) -> None:
        self._session["tool_calls"] += 1

    def on_session_end(self, ctx: SessionContext) -> None:
        elapsed = time.time() - self._session["start_time"]
        logger.info(
            f"[telemetry] session={self._session['session_id']} "
            f"steps={self._session['steps']} "
            f"tools={self._session['tool_calls']} "
            f"tokens_in={self._session['total_prompt_tokens']} "
            f"tokens_out={self._session['total_completion_tokens']} "
            f"elapsed={elapsed:.1f}s"
        )
```

- [ ] **Step 2: 提交**

```bash
git add codemate/services/telemetry.py tests/test_telemetry_service.py
git commit -m "feat(services): add TelemetryService for token usage tracking"
```

---

### Task 12: MCP 传输层

**Files:**
- Create: `codemate/mcp/__init__.py`
- Create: `codemate/mcp/transport.py`
- Test: `tests/test_mcp_transport.py`

**Interfaces:**
- Produces: `McpTransport(ABC)`, `StdioTransport`, `SseTransport`

- [ ] **Step 1: 创建目录和文件**

```bash
New-Item -ItemType Directory -Force -Path "codemate\mcp"
New-Item -ItemType File -Path "codemate\mcp\__init__.py"
```

- [ ] **Step 2: 编写 `codemate/mcp/transport.py`**

```python
"""MCP 传输层 — stdio 和 SSE"""

from __future__ import annotations

import asyncio
import json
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

    def __init__(self, command: list[str], env: Optional[dict] = None) -> None:
        self.command = command
        self.env = env
        self._process: Optional[asyncio.subprocess.Process] = None
        self._request_id = 0

    async def start(self) -> None:
        self._process = await asyncio.create_subprocess_exec(
            *self.command,
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            env={**__import__("os").environ, **(self.env or {})},
        )

    async def send(self, message: dict) -> dict:
        if not self._process or not self._process.stdin:
            raise RuntimeError("Transport not started")
        self._request_id += 1
        message["id"] = self._request_id
        payload = json.dumps(message) + "\n"
        self._process.stdin.write(payload.encode())
        await self._process.stdin.drain()
        raw = await self._process.stdout.readline()  # type: ignore
        return json.loads(raw.decode())

    async def close(self) -> None:
        if self._process:
            self._process.terminate()
            await self._process.wait()


class SseTransport(McpTransport):

    def __init__(self, url: str, headers: Optional[dict] = None) -> None:
        self.url = url
        self.headers = headers or {}

    async def start(self) -> None:
        # SSE transport implementation placeholder
        pass

    async def send(self, message: dict) -> dict:
        raise NotImplementedError("SSE transport not yet implemented")

    async def close(self) -> None:
        pass
```

- [ ] **Step 3: 提交**

```bash
git add codemate/mcp/
git commit -m "feat(mcp): add MCP transport layer (stdio + SSE stub)"
```

---

### Task 13: MCPToolProvider

**Files:**
- Create: `codemate/mcp/client.py`
- Test: `tests/test_mcp_client.py`

**Interfaces:**
- Consumes: `ToolProvider`, `ToolDef`, `ToolResult`, `ToolContext`, `McpTransport`
- Produces: `MCPToolProvider`

- [ ] **Step 1: 编写 `codemate/mcp/client.py`**

```python
"""MCP 工具提供器 — 将 MCP server 映射为 ToolProvider"""

from __future__ import annotations

import uuid

from ..core.protocols import ToolProvider
from ..core.types import ToolDef, ToolResult, ToolContext
from .transport import McpTransport


class MCPToolProvider(ToolProvider):

    def __init__(self, transport: McpTransport) -> None:
        self.transport = transport
        self.prefix = ""
        self._tools: list[ToolDef] = []
        self._connected = False

    async def start(self) -> None:
        await self.transport.start()
        init_resp = await self.transport.send({
            "jsonrpc": "2.0",
            "method": "initialize",
            "params": {
                "protocolVersion": "2024-11-05",
                "capabilities": {},
                "clientInfo": {"name": "codemate", "version": "2.0"},
            },
        })
        server_name = init_resp.get("result", {}).get("serverInfo", {}).get("name", "unknown")
        self.prefix = f"mcp_{server_name}"

        tools_resp = await self.transport.send({
            "jsonrpc": "2.0",
            "method": "tools/list",
        })
        raw_tools = tools_resp.get("result", {}).get("tools", [])
        self._tools = self._convert(raw_tools)
        self._connected = True

    def _convert(self, mcp_tools: list[dict]) -> list[ToolDef]:
        result: list[ToolDef] = []
        for t in mcp_tools:
            result.append(ToolDef(
                name=t["name"],
                description=t.get("description", ""),
                parameters=t.get("inputSchema", {"type": "object", "properties": {}}),
            ))
        return result

    def definitions(self) -> list[ToolDef]:
        return list(self._tools)

    async def execute(
        self, name: str, args: dict, ctx: ToolContext,
    ) -> ToolResult:
        if not self._connected:
            return ToolResult(ok=False, output="MCP 服务未连接")
        resp = await self.transport.send({
            "jsonrpc": "2.0",
            "id": str(uuid.uuid4()),
            "method": "tools/call",
            "params": {"name": name, "arguments": args},
        })
        if "error" in resp:
            return ToolResult(ok=False, output=f"MCP 错误: {resp['error']}")
        content = resp.get("result", {}).get("content", [])
        text = "\n".join(
            c.get("text", "") for c in content
            if isinstance(c, dict) and c.get("type") == "text"
        )
        return ToolResult(ok=True, output=text)

    async def close(self) -> None:
        if self._connected:
            await self.transport.close()
            self._connected = False
```

- [ ] **Step 2: 提交**

```bash
git add codemate/mcp/client.py tests/test_mcp_client.py
git commit -m "feat(mcp): add MCPToolProvider mapping MCP servers to ToolProvider"
```

---

### Task 14: CLI 重设计

**Files:**
- Modify: `codemate/cli.py` (重写)
- Modify: `codemate/__main__.py` (更新)
- Create: `codemate.yaml` (示例配置)

**Interfaces:**
- Consumes: `Agent`, `SessionContext`, `SecurityContext`, `OpenAiCompatibleProvider`, `BuiltinToolProvider`, `TerminalOutput`, `GitService`, `TelemetryService`, `MCPToolProvider`

- [ ] **Step 1: 重写 `codemate/cli.py`**

```python
"""CodeMate CLI 入口"""

from __future__ import annotations

import argparse
import asyncio
import logging
import os
import sys
from pathlib import Path

from .core.types import SessionContext
from .core.security import SecurityContext
from .core.agent import Agent
from .models.openai_compatible import OpenAiCompatibleProvider
from .tools.builtin import BuiltinToolProvider
from .sinks.terminal import TerminalOutput
from .services.git import GitService
from .services.telemetry import TelemetryService

logger = logging.getLogger("codemate")


def setup_logging(verbose: bool) -> None:
    level = logging.DEBUG if verbose else logging.WARNING
    logging.basicConfig(
        level=level,
        format="[%(levelname)s] %(name)s: %(message)s",
        stream=sys.stderr,
    )


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="CodeMate - 终端 AI 编码助手")
    p.add_argument("prompt", nargs="*", help="用户提示（省略则进入交互模式）")
    p.add_argument("--verbose", "-v", action="store_true", help="输出调试信息")
    p.add_argument("--model", default="deepseek-chat", help="模型名称")
    p.add_argument("--max-steps", type=int, default=10, help="最大步数")
    p.add_argument("--no-repo-map", action="store_true", help="禁用项目结构扫描")
    return p.parse_args()


def main() -> None:
    args = parse_args()
    setup_logging(args.verbose)

    workspace = Path.cwd()
    session_id = os.urandom(4).hex()

    ctx = SessionContext(
        session_id=session_id,
        workspace=workspace,
        config={
            "max_steps": args.max_steps,
            "model": args.model,
            "use_repo_map": not args.no_repo_map,
        },
    )

    api_key = os.environ.get("DEEPSEEK_API_KEY")
    if not api_key:
        print("错误: 请设置环境变量 DEEPSEEK_API_KEY")
        sys.exit(1)

    base_url = os.environ.get("DEEPSEEK_BASE_URL", "https://api.deepseek.com")

    model = OpenAiCompatibleProvider(
        base_url=base_url,
        api_key=api_key,
        model=args.model,
    )

    tools = [BuiltinToolProvider()]
    sink = TerminalOutput()
    services = [TelemetryService()]

    agent = Agent(model, tools, sink, services)

    prompt = " ".join(args.prompt) if args.prompt else None

    if prompt:
        asyncio.run(agent.run(prompt, ctx))
    else:
        asyncio.run(interactive_loop(agent, ctx))


async def interactive_loop(agent: Agent, base_ctx: SessionContext) -> None:
    import uuid
    print("CodeMate 2.0 — 输入 /help 查看帮助，/exit 退出")
    while True:
        try:
            user_input = input("\n> ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\n再见！")
            break
        if not user_input:
            continue
        if user_input == "/exit":
            break
        if user_input == "/help":
            print("命令: /exit 退出 | /help 帮助")
            continue
        ctx = SessionContext(
            session_id=uuid.uuid4().hex[:8],
            workspace=base_ctx.workspace,
            config=base_ctx.config,
            memory=dict(base_ctx.memory),
        )
        await agent.run(user_input, ctx)


if __name__ == "__main__":
    main()
```

- [ ] **Step 2: 提交**

```bash
git add codemate/cli.py codemate/__main__.py
git commit -m "feat(cli): rewrite CLI with new protocol-based architecture"
```

---

### Task 15: 清理旧代码 + 更新包导入

**Files:**
- Delete: `codemate/agent_loop.py`, `codemate/model_adapter.py`, `codemate/tool_registry.py`, `codemate/prompt_builder.py` (旧)
- Modify: `codemate/__init__.py`
- Modify: `codemate/constants.py` (简化)

- [ ] **Step 1: 删除旧文件**

```bash
Remove-Item "codemate\agent_loop.py"
Remove-Item "codemate\model_adapter.py"
Remove-Item "codemate\tool_registry.py"
Remove-Item "codemate\prompt_builder.py"
```

- [ ] **Step 2: 简化 `codemate/constants.py`**

```python
"""CodeMate 配置常量（纯数据）"""

IGNORE_DIRS = {
    ".git", "__pycache__", ".venv", "venv", "node_modules",
    ".tox", ".mypy_cache", ".pytest_cache", ".ruff_cache",
    "dist", "build", ".egg-info",
}

TEXT_EXTENSIONS = {
    ".py", ".js", ".ts", ".jsx", ".tsx", ".rs", ".go", ".java",
    ".html", ".css", ".json", ".yaml", ".yml", ".toml", ".md",
    ".txt", ".cfg", ".ini", ".env", ".sh", ".bat", ".ps1",
}

IGNORE_FILES = {
    "uv.lock", "package-lock.json", "yarn.lock", "Cargo.lock",
    "poetry.lock", "Pipfile.lock",
}
```

- [ ] **Step 3: 更新 `codemate/__init__.py`**

```python
"""CodeMate - 终端 AI 编码助手"""
```

- [ ] **Step 4: 运行完整测试套件确保无回归**

```bash
pytest tests/ -v
```

- [ ] **Step 5: 运行 lint + type check**

```bash
ruff check codemate/
mypy codemate/
```

- [ ] **Step 6: 提交**

```bash
git add -A
git commit -m "chore: remove old files, simplify constants, update package imports"
```

---

### Task 16: 集成 & E2E 测试

**Files:**
- Create: `tests/test_integration.py`
- Create: `tests/test_e2e.py`

**Interfaces:**
- Consumes: All components from Tasks 1-15

- [ ] **Step 1: 编写集成测试 `tests/test_integration.py`**（Mock 模式）

```python
"""Agent 集成测试（Mock ModelProvider + ToolProvider）"""
import pytest
from pathlib import Path
from codemate.core.types import (
    SessionContext, ModelResponse, StreamChunk,
    DeltaToolCall, ToolCall, ToolResult, ToolDef,
    ToolContext,
)
from codemate.core.protocols import ModelProvider, ToolProvider, OutputSink, Service
from codemate.core.agent import Agent


class EchoToolProvider(ToolProvider):
    def definitions(self):
        return [ToolDef(
            name="echo", description="Echo back",
            parameters={"type": "object", "properties": {}},
        )]
    async def execute(self, name, args, ctx):
        return ToolResult(ok=True, output=args.get("msg", ""))


class TextModel(ModelProvider):
    def __init__(self, response: str):
        self.response = response
        self.calls = 0
    async def chat(self, messages, tools):
        self.calls += 1
        return ModelResponse(content=self.response, tool_calls=[], finish_reason="stop", usage=None)
    async def chat_stream(self, messages, tools):
        self.calls += 1
        yield StreamChunk(delta_content=self.response, delta_reasoning="", delta_tool_calls=[], finish_reason="stop")


class CollectSink(OutputSink):
    def __init__(self):
        self.text = ""
        self.errors = []
    def on_text(self, chunk):
        self.text += chunk
    def on_error(self, error):
        self.errors.append(error)


@pytest.mark.asyncio
async def test_agent_simple_response():
    model = TextModel("Hello, World!")
    sink = CollectSink()
    agent = Agent(model=model, tools=[], sink=sink, services=[])
    ctx = SessionContext(session_id="test1", workspace=Path("/tmp"))
    await agent.run("say hello", ctx)
    assert "Hello, World!" in sink.text


@pytest.mark.asyncio
async def test_agent_with_tool_call():
    # Test agent loop: user asks → LLM calls tool → tool result → LLM gets final answer
    class ToolThenTextModel(ModelProvider):
        def __init__(self):
            self.step = 0
        async def chat(self, messages, tools):
            return ModelResponse(content="done", tool_calls=[], finish_reason="stop", usage=None)
        async def chat_stream(self, messages, tools):
            if self.step == 0:
                self.step += 1
                yield StreamChunk(
                    delta_content="",
                    delta_reasoning="let me think",
                    delta_tool_calls=[
                        DeltaToolCall(id="call_1", index=0, name="echo", arguments='{"msg":"hello"}'),
                    ],
                    finish_reason="tool_calls",
                )
            else:
                yield StreamChunk(delta_content="I got: hello", delta_reasoning="", delta_tool_calls=[], finish_reason="stop")

    agent = Agent(
        model=ToolThenTextModel(),
        tools=[EchoToolProvider()],
        sink=CollectSink(),
        services=[],
    )
    ctx = SessionContext(session_id="test2", workspace=Path("/tmp"))
    await agent.run("echo test", ctx)
    # Should have completed without error
```

- [ ] **Step 2: 运行集成测试**

```bash
pytest tests/test_integration.py -v
```
Expected: 2 PASS

- [ ] **Step 3: 运行所有测试**

```bash
pytest tests/ -v --tb=short
```

- [ ] **Step 4: 提交**

```bash
git add tests/
git commit -m "test: add integration tests for Agent loop with mock providers"
```

---

## 里程碑总览

| Phase | Tasks | 描述 | 可测试交付物 |
|-------|-------|------|-------------|
| 1. 基础层 | 1-4 | 类型 + 异常 + 协议 + 安全 | 所有 TypedDict 可构造，SecurityContext 通过 15 个单元测试 |
| 2. Agent 核心 | 5-6 | Prompt 构建 + Agent 循环 | StreamCollator 通过 5 个测试，Agent 可通过 mock 运行 |
| 3. Provider 层 | 7-9 | 模型 + 工具 + 输出 | OpenAI 适配器可发起真实请求；终端渲染可显示彩色输出 |
| 4. 扩展层 | 10-13 | Git + 遥测 + MCP | MCPToolProvider 可连接 server 并调用工具 |
| 5. 集成层 | 14-16 | CLI + 清理 + 集成测试 | CLI 可交互运行；全量测试通过；ruff + mypy 无错误 |
