"""search_code — 在文件中搜索文本（grep）"""
import fnmatch
import os
from pathlib import Path

from ..constants import IGNORE_DIRS, TEXT_EXTENSIONS
from ..core.types import ToolContext, ToolResult


async def search_code(args: dict, ctx: ToolContext) -> ToolResult:
    pattern = args.get("pattern", "")
    path = args.get("path", ".")
    include = args.get("include", None)

    security = ctx.get("security")
    try:
        resolved = security.safe_resolve_path(path) if security else Path(ctx["workspace"]) / path
    except Exception as e:
        return ToolResult(ok=False, output=str(e))

    if include is None:
        include = ";".join("*" + ext for ext in TEXT_EXTENSIONS)

    try:
        extensions = [e.strip() for e in include.split(";") if e.strip()]
        matches = []
        resolved_str = str(resolved)

        for root, dirs, files in os.walk(resolved_str):
            dirs[:] = [d for d in dirs if d not in IGNORE_DIRS and not d.startswith(".")]

            for f in files:
                if not any(fnmatch.fnmatch(f, ext) for ext in extensions):
                    continue

                fpath = os.path.join(root, f)
                if security and security.is_sensitive(Path(fpath)):
                    continue
                try:
                    with open(fpath, encoding="utf-8", errors="replace") as fp:
                        for lineno, line in enumerate(fp, 1):
                            if pattern in line:
                                rel = os.path.relpath(fpath, resolved_str)
                                matches.append(f"{rel}:{lineno}: {line.rstrip()[:200]}")
                except (OSError, UnicodeDecodeError):
                    continue

                if len(matches) > 50:
                    matches.append("... (结果超过50条，已截断)")
                    break

        if not matches:
            return ToolResult(ok=True, output=f"未找到包含 '{pattern}' 的代码。")

        return ToolResult(ok=True, output="\n".join(matches))

    except Exception as e:
        return ToolResult(ok=False, output=f"搜索失败: {e}")
