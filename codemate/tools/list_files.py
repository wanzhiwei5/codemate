"""list_files — 列出目录内容"""
import os

from ..constants import filter_dirs, safe_resolve_path
from ..tool_registry import ToolDefinition, ToolResult


def list_files(path: str = ".", max_depth: int = 2) -> ToolResult:
    """列出目录结构"""
    safe_path = safe_resolve_path(path)
    if safe_path is None:
        return ToolResult(ok=False, output=f"路径被拒绝: {path}（文件浏览限制在工作目录内）")

    try:
        if not os.path.isdir(safe_path):
            return ToolResult(ok=False, output=f"目录不存在: {safe_path}")

        lines = []

        for root, dirs, files in os.walk(safe_path):
            dirs[:] = filter_dirs(dirs)

            rel = os.path.relpath(root, safe_path)
            depth = 0 if rel == "." else rel.count(os.sep) + 1

            if depth > max_depth:
                continue

            indent = "  " * depth
            if depth == 0:
                lines.append(f"📁 {os.path.basename(root)}/")
            else:
                lines.append(f"{indent}📁 {os.path.basename(root)}/")

            for f in sorted(files):
                if f.startswith("."):
                    continue
                f_indent = "  " * (depth + 1)
                fpath = os.path.join(root, f)
                try:
                    size = os.path.getsize(fpath)
                    if size < 1024:
                        size_str = f"{size}B"
                    elif size < 1024 * 1024:
                        size_str = f"{size // 1024}KB"
                    else:
                        size_str = f"{size // 1024 // 1024}MB"
                except OSError:
                    size_str = "?"
                lines.append(f"{f_indent}📄 {f}  ({size_str})")

        return ToolResult(ok=True, output="\n".join(lines))

    except Exception as e:
        return ToolResult(ok=False, output=f"列出目录失败: {e}")


list_files_tool = ToolDefinition(
    name="list_files",
    description="列出目录中的文件和子目录。默认深度2层，跳过隐藏目录和依赖目录。",
    parameters={
        "type": "object",
        "properties": {
            "path": {
                "type": "string",
                "description": "要列出的目录路径，默认当前目录",
            },
            "max_depth": {
                "type": "integer",
                "description": "最大递归深度，默认2",
            },
        },
    },
    fn=list_files,
)
