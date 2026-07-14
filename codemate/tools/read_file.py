"""read_file — 读取文件内容"""
import os

from ..constants import is_sensitive_file, safe_resolve_path
from ..tool_registry import ToolDefinition, ToolResult

# 单次读取硬截断：防止超大文件撑爆上下文窗口
MAX_OUTPUT_CHARS = 50000


def read_file(path: str, offset: int = 0, limit: int = -1) -> ToolResult:
    """读取文件内容，支持偏移和限制行数"""
    safe_path = safe_resolve_path(path)
    if safe_path is None:
        return ToolResult(ok=False, output=f"路径被拒绝: {path}（文件读取限制在工作目录内）")

    if is_sensitive_file(safe_path):
        msg = (
            f"⛔ 隐私保护: 文件 '{os.path.basename(safe_path)}' "
            "可能包含敏感信息，已自动拦截。\n"
            "如需读取，请在本地手动打开该文件。"
        )
        return ToolResult(ok=False, output=msg)

    try:
        if not os.path.isfile(safe_path):
            return ToolResult(ok=False, output=f"文件不存在: {safe_path}")

        with open(safe_path, encoding="utf-8", errors="replace") as f:
            lines = f.readlines()

        if offset > 0:
            lines = lines[offset:]
        if limit > 0:
            lines = lines[:limit]

        content = "".join(lines)
        if len(content) > MAX_OUTPUT_CHARS:
            content = content[:MAX_OUTPUT_CHARS] + f"\n... (输出已截断，共 {len(content)} 字符)"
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
