"""read_file — 读取文件内容"""
from pathlib import Path
from ..core.types import ToolResult, ToolContext

MAX_OUTPUT_CHARS = 50000


async def read_file(args: dict, ctx: ToolContext) -> ToolResult:
    path = args.get("path", "")
    offset = args.get("offset", 0)
    limit = args.get("limit", -1)

    security = ctx.get("security")
    try:
        resolved = security.safe_resolve_path(path) if security else Path(ctx["workspace"]) / path
    except Exception as e:
        return ToolResult(ok=False, output=str(e))

    if security and security.is_sensitive(resolved):
        return ToolResult(ok=False, output=f"敏感文件，拒绝读取: {resolved.name}")

    try:
        if not resolved.is_file():
            return ToolResult(ok=False, output=f"文件不存在: {resolved}")
        with open(resolved, encoding="utf-8", errors="replace") as f:
            lines = f.readlines()
        if offset > 0:
            lines = lines[offset:]
        if limit > 0:
            lines = lines[:limit]
        content = "".join(lines)
        if len(content) > MAX_OUTPUT_CHARS:
            content = content[:MAX_OUTPUT_CHARS] + f"\n... (输出已截断)"
        return ToolResult(ok=True, output=content)
    except Exception as e:
        return ToolResult(ok=False, output=f"读取文件失败: {e}")
