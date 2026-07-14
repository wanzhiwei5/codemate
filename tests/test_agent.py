"""
CodeMate 测试 — 覆盖核心组件

测试策略（参考 Aider 的测试设计）：
  - ToolRegistry：注册/查找/执行/错误处理
  - 工具函数：正常路径 + 错误路径
  - Agent Loop：mock httpx 模拟 3 种场景
"""

import sys
import tempfile
from pathlib import Path

# 确保能导入 codemate
sys.path.insert(0, str(Path(__file__).parent.parent))

from codemate.tool_registry import ToolDefinition, ToolRegistry, ToolResult

# ═══════════════════ ToolRegistry 测试 ═══════════════════

def test_tool_registry_register_and_list():
    """注册工具 → list() 能返回"""
    registry = ToolRegistry()

    tool = ToolDefinition(
        name="test_tool",
        description="测试工具",
        parameters={"type": "object", "properties": {}},
        fn=lambda: ToolResult(ok=True, output="ok"),
    )
    registry.register(tool)

    assert len(registry.list()) == 1
    assert registry.list()[0].name == "test_tool"


def test_tool_registry_find():
    """按名称查找工具"""
    registry = ToolRegistry()
    tool = ToolDefinition(
        name="find_me",
        description="能被找到",
        parameters={"type": "object", "properties": {}},
        fn=lambda: ToolResult(ok=True, output="found"),
    )
    registry.register(tool)

    assert registry.find("find_me") is not None
    assert registry.find("nonexistent") is None


def test_tool_registry_duplicate_name():
    """重复注册应报错"""
    registry = ToolRegistry()
    tool = ToolDefinition(
        name="dup", description="", parameters={"type": "object", "properties": {}},
        fn=lambda: ToolResult(ok=True, output=""),
    )
    registry.register(tool)

    try:
        registry.register(tool)
        assert False, "应该抛出 ValueError"
    except ValueError:
        pass


def test_tool_execute_unknown():
    """执行不存在的工具应返回错误，不抛异常"""
    registry = ToolRegistry()
    result = registry.execute("no_such_tool", {})
    assert not result.ok
    assert "未知工具" in result.output


def test_tool_execute_runtime_error():
    """工具执行时抛异常应被 catch 并返回 ToolResult(ok=False)"""
    registry = ToolRegistry()

    def failing_fn():
        raise RuntimeError("模拟错误")

    tool = ToolDefinition(
        name="fail_tool", description="", parameters={"type": "object", "properties": {}},
        fn=failing_fn,
    )
    registry.register(tool)

    result = registry.execute("fail_tool", {})
    assert not result.ok
    assert "模拟错误" in result.output
    assert "RuntimeError" in result.output


# ═══════════════════ 工具函数测试 ═══════════════════

def test_list_files(tmp_path, monkeypatch):
    """list_files 应返回目录结构"""
    monkeypatch.chdir(tmp_path)
    from codemate.tools.list_files import list_files

    # 创建测试文件
    (tmp_path / "hello.py").write_text("print('hello')")
    (tmp_path / "sub").mkdir()
    (tmp_path / "sub" / "world.py").write_text("print('world')")

    # 跳过隐藏目录
    (tmp_path / "__pycache__").mkdir()

    result = list_files(str(tmp_path), max_depth=2)
    assert result.ok
    assert "hello.py" in result.output
    assert "world.py" in result.output
    assert "__pycache__" not in result.output  # 应该被跳过


def test_read_file(tmp_path, monkeypatch):
    """read_file 应返回文件内容"""
    monkeypatch.chdir(tmp_path)
    from codemate.tools.read_file import read_file

    f = tmp_path / "test.txt"
    f.write_text("hello\nworld\n")

    result = read_file(str(f))
    assert result.ok
    assert "hello" in result.output


def test_read_file_not_found():
    """读取不存在的文件应返回错误"""
    from codemate.tools.read_file import read_file

    result = read_file("/nonexistent/file.txt")
    assert not result.ok
    assert "路径被拒绝" in result.output or "不存在" in result.output


def test_edit_file(tmp_path, monkeypatch):
    """SEARCH/REPLACE 编辑文件"""
    monkeypatch.chdir(tmp_path)
    from codemate.tools.edit_file import edit_file

    f = tmp_path / "test.py"
    f.write_text("print('old')\nprint('keep')\n")

    result = edit_file(str(f), "print('old')", "print('new')")
    assert result.ok

    content = f.read_text()
    assert "print('new')" in content
    assert "print('keep')" in content


def test_edit_file_not_found(tmp_path, monkeypatch):
    """SEARCH 文本不存在时应返回错误"""
    monkeypatch.chdir(tmp_path)
    from codemate.tools.edit_file import edit_file

    f = tmp_path / "test.py"
    f.write_text("original content")

    result = edit_file(str(f), "nonexistent", "replacement")
    assert not result.ok
    assert "未找到" in result.output


def test_run_command_basic():
    """基础命令执行"""
    from codemate.tools.run_command import run_command

    result = run_command("echo hello")
    assert result.ok
    assert "hello" in result.output


def test_run_command_dangerous_blocked():
    """危险命令应被拦截"""
    from codemate.tools.run_command import run_command

    result = run_command("rm -rf /")
    assert not result.ok
    assert "安全拦截" in result.output


def test_search_code(tmp_path, monkeypatch):
    """search_code 应能找到匹配的文本"""
    monkeypatch.chdir(tmp_path)
    from codemate.tools.search_code import search_code

    (tmp_path / "hello.py").write_text("def greet():\n    print('hello')")
    (tmp_path / "ignored.txt").write_text("hello world")

    result = search_code("greet", str(tmp_path), include="*.py")
    assert result.ok
    assert "greet" in result.output


# ═══════════════════ Agent Loop 测试 ═══════════════════

def test_agent_loop_assistant_response():
    """Agent Loop 应能处理模型直接返回文本"""
    from codemate.agent_loop import run_agent_loop

    class MockModel:
        def __init__(self):
            self.call_count = 0

        def next(self, messages):
            self.call_count += 1
            return {"type": "assistant", "content": "任务完成"}

    class MockRegistry:
        def list(self):
            return []

        def execute(self, name, args, context=None):
            return ToolResult(ok=True, output="")

    result = run_agent_loop(MockModel(), MockRegistry(), [
        {"role": "system", "content": "你是一个助手"},
        {"role": "user", "content": "hi"},
    ])

    assert result[-1]["role"] == "assistant"
    assert "任务完成" in result[-1]["content"]


def test_agent_loop_tool_then_assistant():
    """Agent Loop 应能处理 调工具 → 再回答 的流程"""
    from codemate.agent_loop import run_agent_loop

    class MockModel:
        def __init__(self):
            self.step = 0

        def next(self, messages):
            self.step += 1
            if self.step == 1:
                return {
                    "type": "tool_calls",
                    "content": "让我查一下...",
                    "tool_calls": [
                        {
                            "id": "call_1",
                            "type": "function",
                            "function": {"name": "my_tool", "arguments": '{"x": 1}'},
                        }
                    ],
                }
            return {"type": "assistant", "content": "查到了结果是42"}

    class MockRegistry:
        def execute(self, name, args, context=None):
            return ToolResult(ok=True, output="42")

    result = run_agent_loop(MockModel(), MockRegistry(), [
        {"role": "system", "content": "你是一个助手"},
        {"role": "user", "content": "查一下"},
    ])

    assert result[-1]["role"] == "assistant"
    assert "42" in result[-1]["content"]

    # 工具结果应在消息中
    tool_msgs = [m for m in result if m["role"] == "tool"]
    assert len(tool_msgs) == 1
    assert tool_msgs[0]["content"] == "42"


def test_agent_loop_max_steps():
    """超步数时应自动终止"""
    from codemate.agent_loop import run_agent_loop

    class AlwaysCallTool:
        def next(self, messages):
            return {
                "type": "tool_calls",
                "content": "",
                "tool_calls": [
                    {
                        "id": "call_x",
                        "type": "function",
                        "function": {"name": "my_tool", "arguments": "{}"},
                    }
                ],
            }

    result = run_agent_loop(
        AlwaysCallTool(),
        ToolRegistry(),  # 空注册表，任何工具调用都会失败
        [{"role": "system", "content": "x"}, {"role": "user", "content": "x"}],
        max_steps=3,
    )

    assert "最大工具调用步数限制" in result[-1]["content"]


# ═══════════════════ Repo Map 测试 ═══════════════════

def test_repo_map(tmp_path):
    """Repo Map 应能生成目录结构"""
    from codemate.repo_map import build_repo_map

    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "main.py").write_text("")
    (tmp_path / "src" / "utils.py").write_text("")
    (tmp_path / "node_modules").mkdir()  # 应被忽略
    (tmp_path / "node_modules" / "dep").mkdir()

    result = build_repo_map(str(tmp_path))
    assert result is not None
    assert "main.py" in result
    assert "node_modules" not in result  # 应被跳过


# ═══════════════════ cli.pop_max_steps_message 测试 ═══════════════════

def test_pop_max_steps_message_removes_termination():
    """超步数终止消息应被移除"""
    from codemate.cli import pop_max_steps_message
    msgs = [
        {"role": "user", "content": "hi"},
        {"role": "assistant", "content": "已达到最大工具调用步数限制 (10)，已停止当前任务。"},
    ]
    result = pop_max_steps_message(msgs)
    assert len(result) == 1
    assert result[0]["role"] == "user"


def test_pop_max_steps_message_keeps_normal():
    """正常消息不应被移除"""
    from codemate.cli import pop_max_steps_message
    msgs = [
        {"role": "user", "content": "hi"},
        {"role": "assistant", "content": "任务完成"},
    ]
    result = pop_max_steps_message(msgs)
    assert len(result) == 2


def test_pop_max_steps_message_empty():
    """空列表和单条消息不应报错"""
    from codemate.cli import pop_max_steps_message
    assert pop_max_steps_message([]) == []
    result = pop_max_steps_message([{"role": "user", "content": "hi"}])
    assert result == [{"role": "user", "content": "hi"}]


# ═══════════════════ 入口 ═══════════════════

if __name__ == "__main__":
    # 简单手动运行
    test_tool_registry_register_and_list()
    print("✅ test_tool_registry_register_and_list")

    test_tool_registry_find()
    print("✅ test_tool_registry_find")

    test_tool_registry_duplicate_name()
    print("✅ test_tool_registry_duplicate_name")

    test_tool_execute_unknown()
    print("✅ test_tool_execute_unknown")

    test_tool_execute_runtime_error()
    print("✅ test_tool_execute_runtime_error")

    import tempfile
    from pathlib import Path
    with tempfile.TemporaryDirectory() as tmp:
        test_list_files(Path(tmp))
    print("✅ test_list_files")

    with tempfile.TemporaryDirectory() as tmp:
        test_read_file(Path(tmp))
    print("✅ test_read_file")

    test_read_file_not_found()
    print("✅ test_read_file_not_found")

    test_edit_file_not_found(Path(tempfile.mkdtemp()))
    print("✅ test_edit_file_not_found")

    test_run_command_basic()
    print("✅ test_run_command_basic")

    test_run_command_dangerous_blocked()
    print("✅ test_run_command_dangerous_blocked")

    test_agent_loop_assistant_response()
    print("✅ test_agent_loop_assistant_response")

    test_agent_loop_tool_then_assistant()
    print("✅ test_agent_loop_tool_then_assistant")

    test_agent_loop_max_steps()
    print("✅ test_agent_loop_max_steps")

    test_pop_max_steps_message_removes_termination()
    print("✅ test_pop_max_steps_message_removes_termination")

    test_pop_max_steps_message_keeps_normal()
    print("✅ test_pop_max_steps_message_keeps_normal")

    test_pop_max_steps_message_empty()
    print("✅ test_pop_max_steps_message_empty")

    print("\n🎉 所有测试通过！")
