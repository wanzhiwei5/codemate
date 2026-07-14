"""edit_file — SEARCH/REPLACE 文件编辑

设计思路（来自 Aider 的 editblock_coder.py）：
  SEARCH/REPLACE 是 Aider 最核心的编辑格式。
  LLM 输出：要改的文件 + 要搜的原文 + 要替换的内容。
  这样比全文件重写更精确，比 diff 格式更少幻觉。
  
  如果 SEARCH 文本在文件中出现多次，返回错误让 LLM 重试。
  如果没找到 SEARCH 文本，返回错误让 LLM 确认当前文件内容。
"""
import os

from ..constants import safe_resolve_path
from ..tool_registry import ToolDefinition, ToolResult


def edit_file(path: str, search: str, replace: str) -> ToolResult:
    """SEARCH/REPLACE 文件编辑"""
    safe_path = safe_resolve_path(path)
    if safe_path is None:
        return ToolResult(ok=False, output=f"路径被拒绝: {path}（文件编辑限制在工作目录内）")

    try:
        if not os.path.isfile(safe_path):
            return ToolResult(ok=False, output=f"文件不存在: {safe_path}")

        with open(safe_path, encoding="utf-8") as f:
            content = f.read()

        # 统计 SEARCH 文本出现次数
        count = content.count(search)

        if count == 0:
            # 没找到原文，让 LLM 重新确认文件内容
            return ToolResult(
                ok=False,
                output=f"【编辑失败】在 {safe_path} 中未找到指定的 SEARCH 文本。\n"
                       f"请先用 read_file 确认文件的当前内容，然后重试。\n"
                       f"SEARCH 文本前50字符: {search[:50]}"
            )

        if count > 1:
            return ToolResult(
                ok=False,
                output=f"【编辑失败】SEARCH 文本在 {safe_path} 中出现 {count} 次，不唯一。\n"
                       f"请提供更多上下文使 SEARCH 文本唯一。"
            )

        # 执行替换
        new_content = content.replace(search, replace, 1)

        # 写回文件
        with open(safe_path, "w", encoding="utf-8") as f:
            f.write(new_content)

        return ToolResult(ok=True, output=f"✅ 已修改 {safe_path}")

    except PermissionError:
        return ToolResult(ok=False, output=f"无权限写入: {safe_path}")
    except Exception as e:
        return ToolResult(ok=False, output=f"编辑失败: {e}")


edit_file_tool = ToolDefinition(
    name="edit_file",
    description=(
        "编辑文件：在文件中找到精确匹配的 SEARCH 文本，替换为 REPLACE 文本。"
        "SEARCH 必须唯一匹配文件中的一段原文，否则会失败并提示原因。"
        "修改前建议先用 read_file 确认文件当前内容。"
    ),
    parameters={
        "type": "object",
        "properties": {
            "path": {
                "type": "string",
                "description": "要编辑的文件路径",
            },
            "search": {
                "type": "string",
                "description": "要查找的原文（必须唯一匹配）",
            },
            "replace": {
                "type": "string",
                "description": "替换后的新内容",
            },
        },
        "required": ["path", "search", "replace"],
    },
    fn=edit_file,
)
