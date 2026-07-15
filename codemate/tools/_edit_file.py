"""edit_file — SEARCH/REPLACE 文件编辑"""
from pathlib import Path

from ..core.types import ToolContext, ToolResult


async def edit_file(args: dict, ctx: ToolContext) -> ToolResult:
    path = args.get("path", "")
    search = args.get("search", "")
    replace = args.get("replace", "")

    security = ctx.get("security")
    try:
        resolved = security.safe_resolve_path(path) if security else Path(ctx["workspace"]) / path
    except Exception as e:
        return ToolResult(ok=False, output=str(e))

    if security and security.is_sensitive(resolved):
        return ToolResult(ok=False, output=f"敏感文件，拒绝编辑: {resolved.name}")

    try:
        if not resolved.is_file():
            return ToolResult(ok=False, output=f"文件不存在: {resolved}")

        content = resolved.read_text(encoding="utf-8")

        count = content.count(search)

        if count == 0:
            return ToolResult(
                ok=False,
                output=f"【编辑失败】在 {resolved} 中未找到指定的 SEARCH 文本。\n"
                       f"请先用 read_file 确认文件的当前内容，然后重试。\n"
                       f"SEARCH 文本前50字符: {search[:50]}"
            )

        if count > 1:
            return ToolResult(
                ok=False,
                output=f"【编辑失败】SEARCH 文本在 {resolved} 中出现 {count} 次，不唯一。\n"
                       f"请提供更多上下文使 SEARCH 文本唯一。"
            )

        confirm = args.get("confirm", False)
        if not confirm:
            return ToolResult(
                ok=True,
                output=f"即将修改 {resolved}\nSEARCH: {search[:100]}\nREPLACE: {replace[:100]}",
                needs_confirm=True,
            )

        new_content = content.replace(search, replace, 1)
        resolved.write_text(new_content, encoding="utf-8")

        return ToolResult(ok=True, output=f"已修改 {resolved}")

    except PermissionError:
        return ToolResult(ok=False, output=f"无权限写入: {resolved}")
    except Exception as e:
        return ToolResult(ok=False, output=f"编辑失败: {e}")
