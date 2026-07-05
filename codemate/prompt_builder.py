"""
CodeMate 系统提示词构建器 — 多源拼装 system prompt

设计思路（来自 MiniCode 的 src/prompt.ts）：
  System Prompt 是 AI 的"人格设定"。
  它告诉 AI：你是谁、能干什么、有什么工具、项目结构是什么。
  
  多源拼装让提示词可以根据上下文动态变化，
  比如加入项目结构信息（Repo Map）后 AI 就知道项目里有什么文件。
"""

from .tool_registry import ToolRegistry


def build_system_prompt(
    cwd: str,
    tool_registry: ToolRegistry,
    repo_map: str | None = None,
) -> str:
    """
    构建系统提示词。
    
    组件：
    1. 身份与行为准则
    2. 当前目录
    3. 可用工具列表（从 ToolRegistry 动态获取）
    4. 项目结构感知（Repo Map）
    5. 协议规则（<progress>/<final> 标记）
    """
    parts = [
        "你是一个终端 AI 编码助手 CodeMate。",
        "",
        "你的工作方式：",
        "- 先阅读项目文件，理解需求后再动手",
        "- 需要信息时调用工具获取",
        "- 修改代码前先阅读文件确认当前内容",
        "- 修改后建议运行验证命令",
        "",
        f"当前工作目录: {cwd}",
    ]

    # 可用工具
    tools = tool_registry.list()
    if tools:
        parts.append("")
        parts.append(f"你共有 {len(tools)} 个可用工具:")
        for t in tools:
            parts.append(f"  - {t.name}: {t.description}")
    else:
        parts.append("\n当前没有可用工具。")

    # 协议规则
    parts.append("")
    parts.append("响应协议:")
    parts.append("- 当你还需要继续调用工具时，正常输出文字说明即可")
    parts.append("- 当任务完全完成时，给出最终回答")
    parts.append("- 如果工具执行报错，检查错误信息并尝试修复后重试")
    parts.append("- 不要猜测文件内容，先用 read_file 确认")

    # Repo Map
    if repo_map:
        parts.append("")
        parts.append("项目结构参考:")
        parts.append(repo_map)

    return "\n".join(parts)
