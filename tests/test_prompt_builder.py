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
    assert str(ctx.workspace) in result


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


def test_build_includes_repo_map_by_default(tmp_path):
    builder = PromptBuilder()
    ctx = SessionContext(session_id="s1", workspace=tmp_path)
    result = builder.build(ctx, [], [])
    assert "项目结构概览" in result


def test_build_skips_repo_map_when_disabled(tmp_path):
    builder = PromptBuilder()
    ctx = SessionContext(
        session_id="s1", workspace=tmp_path, config={"use_repo_map": False},
    )
    result = builder.build(ctx, [], [])
    assert "项目结构概览" not in result
