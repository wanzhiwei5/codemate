"""内置工具提供器"""
from ..core.protocols import ToolProvider
from ..core.types import ToolContext, ToolDef, ToolResult
from . import _edit_file, _list_files, _memory, _read_file, _run_command, _search_code


class BuiltinToolProvider(ToolProvider):
    prefix: str = ""

    _REGISTRY = {
        "memory": {
            "def": ToolDef(
                name="memory",
                description="管理跨会话记忆：remember(记住)/recall(回忆)/forget(忘记)",
                parameters={
                    "type": "object",
                    "properties": {
                        "action": {"type": "string", "enum": ["remember", "recall", "forget"]},
                        "content": {"type": "string", "description": "要记住的内容或查询文本"},
                        "query": {"type": "string", "description": "recall 时的查询文本"},
                        "id": {"type": "string", "description": "forget 时要删除的记忆 ID"},
                        "tags": {"type": "array", "items": {"type": "string"}},
                    },
                    "required": ["action"],
                },
            ),
            "fn": _memory.memory,
        },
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
                description="在项目中搜索代码（正则表达式）",
                parameters={
                    "type": "object",
                    "properties": {
                        "pattern": {"type": "string", "description": "搜索模式"},
                        "path": {"type": "string", "description": "搜索根目录"},
                        "include": {"type": "string", "description": "文件扩展名过滤"},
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
                        "max_depth": {"type": "integer", "description": "最大递归深度"},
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
                        "command": {"type": "string", "description": "要执行的 shell 命令"},
                        "cwd": {"type": "string", "description": "工作目录"},
                        "timeout": {"type": "integer", "description": "超时秒数"},
                    },
                    "required": ["command"],
                },
            ),
            "fn": _run_command.run_command,
        },
    }

    def definitions(self) -> list[ToolDef]:
        return [info["def"] for info in self._REGISTRY.values()]

    async def execute(self, name: str, args: dict, ctx: ToolContext) -> ToolResult:
        entry = self._REGISTRY.get(name)
        if not entry:
            return ToolResult(ok=False, output=f"未知工具: {name}")
        return await entry["fn"](args, ctx)
