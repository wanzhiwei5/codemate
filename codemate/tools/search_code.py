"""search_code — 在文件中搜索文本（grep）"""
import fnmatch
import os

from ..constants import TEXT_EXTENSIONS, filter_dirs, is_sensitive_file, safe_resolve_path
from ..tool_registry import ToolDefinition, ToolResult


def search_code(pattern: str, path: str = ".", include: str | None = None) -> ToolResult:
    """在文件中搜索文本模式"""
    safe_path = safe_resolve_path(path)
    if safe_path is None:
        return ToolResult(ok=False, output=f"路径被拒绝: {path}（搜索限制在工作目录内）")

    if include is None:
        include = ";".join(TEXT_EXTENSIONS)
    try:
        extensions = [e.strip() for e in include.split(";") if e.strip()]
        matches = []

        for root, dirs, files in os.walk(safe_path):
            dirs[:] = filter_dirs(dirs)

            for f in files:
                if not any(fnmatch.fnmatch(f, ext) for ext in extensions):
                    continue

                fpath = os.path.join(root, f)
                if is_sensitive_file(fpath):
                    continue
                try:
                    with open(fpath, encoding="utf-8", errors="replace") as fp:
                        for lineno, line in enumerate(fp, 1):
                            if pattern in line:
                                rel = os.path.relpath(fpath, safe_path)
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


search_code_tool = ToolDefinition(
    name="search_code",
    description="在项目文件中搜索文本。支持通配符扩展名过滤，自动跳过 node_modules 等目录。",
    parameters={
        "type": "object",
        "properties": {
            "pattern": {
                "type": "string",
                "description": "要搜索的文本",
            },
            "path": {
                "type": "string",
                "description": "搜索根目录，默认当前目录",
            },
            "include": {
                "type": "string",
                "description": "文件扩展名过滤，分号分隔，"
                               "默认 *.py;*.md;*.txt;*.json;*.yaml;*.yml;*.toml",
            },
        },
        "required": ["pattern"],
    },
    fn=search_code,
)
