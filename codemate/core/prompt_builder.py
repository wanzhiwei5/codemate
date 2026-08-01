"""System prompt 构建器 —— 从多个来源组装 system prompt"""

from __future__ import annotations

import platform
from pathlib import Path
from typing import TYPE_CHECKING

from ..repo_map import generate_repo_map

if TYPE_CHECKING:
    from .protocols import Service
    from .types import SessionContext, ToolDef


class PromptBuilder:

    def build(
        self,
        ctx: SessionContext,
        tool_defs: list[ToolDef],
        services: list[Service],
    ) -> str:
        parts: list[str] = []
        parts.append(self._identity_rules())
        parts.append(self._workspace_info(ctx.workspace))
        repo_map = (
            generate_repo_map(ctx.workspace)
            if ctx.config.get("use_repo_map", True)
            else None
        )
        if repo_map:
            parts.append(f"## 项目结构概览\n\n{repo_map}")
        parts.append(self._tool_list(tool_defs))
        hints = self._service_hints(services)
        if hints:
            parts.append(hints)
        parts.append(self._response_protocol())
        return "\n\n".join(parts)

    def _identity_rules(self) -> str:
        return (
            "你是一个终端 AI 编码助手。\n"
            "规则：\n"
            "- 简洁回复，不输出冗长解释\n"
            "- 不猜测或生造 URL\n"
            "- 遵循项目现有代码风格\n"
            "- 永远不要在代码中添加注释（除非被要求）\n"
            "- 不暴露密钥、token 等敏感信息\n"
            "- 修改文件前先读取文件内容\n"
            "- 使用 SEARCH/REPLACE 模式编辑文件"
        )

    def _workspace_info(self, workspace: Path) -> str:
        return (
            f"当前工作目录: {workspace}\n"
            f"操作系统: {platform.system()} {platform.release()}"
        )

    def _tool_list(self, tool_defs: list[ToolDef]) -> str:
        lines = ["## 可用工具\n"]
        for td in tool_defs:
            lines.append(f"- **{td['name']}**: {td['description']}")
        return "\n".join(lines)

    def _service_hints(self, services: list[Service]) -> str:
        hints = [svc.describe() for svc in services if svc.describe()]
        if not hints:
            return ""
        return "## 启用的服务\n\n" + "\n".join(f"- {h}" for h in hints)

    def _response_protocol(self) -> str:
        return (
            "回复格式：\n"
            "- 不要用 markdown 代码块包裹代码输出\n"
            "- 工具调用时使用 JSON 格式参数\n"
            "- 遇到不确定的情况主动提问"
        )
