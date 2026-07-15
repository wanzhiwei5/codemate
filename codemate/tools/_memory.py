"""记忆工具 —— LLM 可调用的记忆操作"""
from ..core.types import ToolContext, ToolResult


async def memory(args: dict, ctx: ToolContext) -> ToolResult:
    manager = ctx.get("memory_manager")
    if manager is None:
        return ToolResult(ok=False, output="记忆服务未启用")
    action = args.get("action", "recall")
    if action == "remember":
        eid = await manager.remember(
            args["content"], ctx["session_id"], ctx["workspace"],
            source="manual", tags=args.get("tags", []),
        )
        return ToolResult(ok=True, output=f"已记住 (id={eid[:8]})")
    elif action == "recall":
        entries = await manager.recall(args.get("query", args.get("content", "")), top_k=5)
        if not entries:
            return ToolResult(ok=True, output="未找到相关记忆")
        lines = [f"[{e.created_at:%m-%d}] {e.content}" for e in entries]
        return ToolResult(ok=True, output="\n".join(lines))
    elif action == "forget":
        ok = await manager.forget(args["id"])
        return ToolResult(ok=True, output="已忘记" if ok else "未找到")
    return ToolResult(ok=False, output=f"未知操作: {action}")
