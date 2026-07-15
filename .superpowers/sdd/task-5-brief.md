### Task 5: PromptBuilder 迁移

**Files:**
- Create: `codemate/core/prompt_builder.py`
- Test: `tests/test_prompt_builder.py`

**Interfaces:**
- Consumes: `Service.describe()`, `SessionContext`, `ToolDef`, `repo_map.generate_repo_map()` from `codemate/repo_map.py`
- Produces: `PromptBuilder.build(ctx, tool_defs, services) -> str`

Note: The `repo_map` module already exists at `codemate/repo_map.py` with function `generate_repo_map(workspace)`. Import it with `from ..repo_map import generate_repo_map`.

Complete code for `codemate/core/prompt_builder.py`:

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

Complete tests for `tests/test_prompt_builder.py`:

```python
"""测试 PromptBuilder 的正确组装"""

from pathlib import Path

from codemate.core.prompt_builder import PromptBuilder
from codemate.core.types import SessionContext


class FakeGitService:
    def describe(self) -> str:
        return "auto-commit after session"
    def on_session_start(self, ctx): pass
    def on_session_end(self, ctx): pass
    def on_pre_llm(self, m, t): return None
    def on_post_llm(self, r): return None
    def on_pre_tool(self, i, n, a): pass
    def on_post_tool(self, i, n, r): pass
    def on_tool_error(self, i, n, e): pass


class SilentService:
    def describe(self) -> str:
        return ""
    def on_session_start(self, ctx): pass
    def on_session_end(self, ctx): pass
    def on_pre_llm(self, m, t): return None
    def on_post_llm(self, r): return None
    def on_pre_tool(self, i, n, a): pass
    def on_post_tool(self, i, n, r): pass
    def on_tool_error(self, i, n, e): pass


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

Steps:
1. Read `codemate/repo_map.py` first to verify the `generate_repo_map` function exists
2. Write `codemate/core/prompt_builder.py`
3. Write `tests/test_prompt_builder.py`
4. Run `pytest tests/test_prompt_builder.py -v` (Expected: 6 PASS)
5. Commit: `git add codemate/core/prompt_builder.py tests/test_prompt_builder.py` then `git commit -m "feat(core): add PromptBuilder with multi-source system prompt assembly"`
