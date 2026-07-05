"""read_file — 读取文件内容"""
import os
from ..tool_registry import ToolDefinition, ToolResult


def read_file(path: str, offset: int = 0, limit: int = -1) -> ToolResult:
    """读取文件内容，支持偏移和限制行数"""
    try:
        if not os.path.isfile(path):
            return ToolResult(ok=False, output=f"文件不存在: {path}")
        
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            lines = f.readlines()
        
        if offset > 0:
            lines = lines[offset:]
        if limit > 0:
            lines = lines[:limit]
        
        content = "".join(lines)
        return ToolResult(ok=True, output=content)
    except Exception as e:
        return ToolResult(ok=False, output=f"读取文件失败: {e}")


read_file_tool = ToolDefinition(
    name="read_file",
    description="读取文件内容。返回文件文本，或文件不存在的错误信息。",
    parameters={
        "type": "object",
        "properties": {
            "path": {
                "type": "string",
                "description": "文件路径（相对或绝对路径）",
            },
            "offset": {
                "type": "integer",
                "description": "起始行号（从0开始），默认0",
            },
            "limit": {
                "type": "integer",
                "description": "最大读取行数，默认-1（全部）",
            },
        },
        "required": ["path"],
    },
    fn=read_file,
)
