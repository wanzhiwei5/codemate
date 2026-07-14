"""
CodeMate 工具注册表 — 统一工具定义、校验、执行

设计思路（来自 MiniCode 的 src/tool.ts）：
  ToolDefinition 封装了 LLM 需要的"接口描述"（name/description/parameters）
  和运行时需要的"执行逻辑"（fn）。
  ToolRegistry 把两者连接起来：LLM 通过 list() 看到工具，
  Agent Loop 通过 execute() 调用工具。
  
  关键决策：不用 LangChain 的 Tool 类，自己定义这个数据结构，
  因为核心就是 name + description + JSON Schema + 一个函数。
"""
from __future__ import annotations

from collections.abc import Callable


class ToolResult:
    """工具执行结果，统一格式供 Agent Loop 消费"""

    def __init__(
        self, ok: bool, output: str,
        await_user: bool = False,
        pending_args: dict | None = None,
    ):
        self.ok = ok
        self.output = output
        self.await_user = await_user
        self.pending_args = pending_args or {}

    def to_tool_message(self, tool_call_id: str) -> dict:
        """格式化为 OpenAI 兼容的 tool message，供回塞 messages 使用"""
        return {
            "role": "tool",
            "tool_call_id": tool_call_id,
            "content": self.output,
        }


class ToolDefinition:
    """
    一个工具的完整定义。
    
    parameters 是 JSON Schema 格式，会被直接传给 LLM 作为 function definition。
    LLM 根据这个 schema 生成结构化的 tool_calls。
    """

    def __init__(
        self,
        name: str,
        description: str,
        parameters: dict,
        fn: Callable[..., ToolResult],
    ):
        self.name = name
        self.description = description
        self.parameters = parameters  # JSON Schema
        self.fn = fn

    def to_openai_function(self) -> dict:
        """转为 OpenAI functions 格式，供 API 调用使用"""
        return {
            "name": self.name,
            "description": self.description,
            "parameters": self.parameters,
        }


class ToolRegistry:
    """
    工具注册表。
    
    职责：
    - register(): 注册工具
    - list(): 返回所有工具定义（给 LLM 看）
    - find(): 按名称查找
    - execute(): 校验参数 + 执行 + 统一错误处理
    """

    def __init__(self):
        self._tools: dict[str, ToolDefinition] = {}

    def register(self, tool: ToolDefinition):
        if tool.name in self._tools:
            raise ValueError(f"工具 '{tool.name}' 已注册")
        self._tools[tool.name] = tool

    def list(self) -> list[ToolDefinition]:
        return list(self._tools.values())

    def find(self, name: str) -> ToolDefinition | None:
        return self._tools.get(name)

    def to_openai_tools(self) -> list[dict]:
        """转为 OpenAI tools 格式，直接塞给 API"""
        return [
            {"type": "function", "function": t.to_openai_function()}
            for t in self._tools.values()
        ]

    def execute(self, name: str, args: dict, context: dict | None = None) -> ToolResult:
        """
        执行工具。
        
        三步：
        1. find → 找不到返回错误（不抛异常）
        2. 不校验 JSON Schema（让 LLM 自己去保证，减少复杂度）
        3. run → catch 所有异常，统一返回 ToolResult
        
        这样 Agent Loop 不需要 try/except，统一处理 ToolResult.ok 即可。
        """
        tool = self.find(name)
        if not tool:
            return ToolResult(ok=False, output=f"未知工具: {name}")

        try:
            return tool.fn(**args)
        except Exception as e:
            err_msg = f"工具 '{name}' 执行失败: {type(e).__name__}: {e}"
            return ToolResult(ok=False, output=err_msg)
