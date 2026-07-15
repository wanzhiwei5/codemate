"""list_files — 列出目录内容"""
import os
from pathlib import Path

from ..constants import IGNORE_DIRS
from ..core.types import ToolContext, ToolResult


async def list_files(args: dict, ctx: ToolContext) -> ToolResult:
    path = args.get("path", ".")
    max_depth = args.get("max_depth", 2)

    security = ctx.get("security")
    try:
        resolved = security.safe_resolve_path(path) if security else Path(ctx["workspace"]) / path
    except Exception as e:
        return ToolResult(ok=False, output=str(e))

    try:
        resolved_str = str(resolved)
        if not os.path.isdir(resolved_str):
            return ToolResult(ok=False, output=f"目录不存在: {resolved_str}")

        lines = []

        for root, dirs, files in os.walk(resolved_str):
            dirs[:] = [d for d in dirs if d not in IGNORE_DIRS and not d.startswith(".")]

            rel = os.path.relpath(root, resolved_str)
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
