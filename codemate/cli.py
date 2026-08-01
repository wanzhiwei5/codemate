"""CodeMate CLI 入口"""
from __future__ import annotations

import argparse
import asyncio
import logging
import os
import sys
from pathlib import Path

from .config import load_config
from .core.agent import Agent
from .core.protocols import ToolProvider
from .core.security import SecurityContext
from .core.types import SessionContext
from .mcp.client import MCPToolProvider
from .mcp.transport import McpTransport, SseTransport, StdioTransport
from .memory.embedder import OpenAIEmbedder
from .memory.manager import MemoryManager
from .memory.repository import SqliteRepository
from .models.openai_compatible import OpenAiCompatibleProvider
from .services.git import GitService
from .services.memory_service import MemoryService
from .services.telemetry import TelemetryService
from .sinks.terminal import TerminalOutput
from .tools.builtin import BuiltinToolProvider

logger = logging.getLogger("codemate")

def setup_logging(verbose: bool) -> None:
    level = logging.DEBUG if verbose else logging.WARNING
    logging.basicConfig(level=level, format="[%(levelname)s] %(name)s: %(message)s", stream=sys.stderr)

def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="CodeMate - 终端 AI 编码助手")
    p.add_argument("prompt", nargs="*", help="用户提示（省略则进入交互模式）")
    p.add_argument("--verbose", "-v", action="store_true", help="输出调试信息")
    p.add_argument("--model", default="deepseek-chat", help="模型名称")
    p.add_argument("--max-steps", type=int, default=10, help="最大步数")
    p.add_argument("--no-repo-map", action="store_true", help="禁用项目结构扫描")
    return p.parse_args()

def main() -> None:
    args = parse_args()
    setup_logging(args.verbose)
    asyncio.run(_run(args))


def build_mcp_provider(name: str, cfg: dict) -> MCPToolProvider:
    """根据配置构造 MCP 工具提供者（stdio / sse 两种传输）。"""
    transport_type = cfg.get("transport", "stdio")
    transport: McpTransport
    if transport_type == "sse":
        url = cfg.get("url")
        if not url:
            raise ValueError(f"MCP 服务 {name}: SSE 传输需要 url 配置")
        transport = SseTransport(url, headers=cfg.get("headers", {}))
    else:
        command = cfg.get("command")
        if not command:
            raise ValueError(f"MCP 服务 {name}: stdio 传输需要 command 配置")
        transport = StdioTransport(command, env=cfg.get("env"))
    return MCPToolProvider(transport)


async def _run(args: argparse.Namespace) -> None:
    workspace = Path.cwd()
    session_id = os.urandom(4).hex()

    config = load_config({"model": args.model, "max_steps": args.max_steps})
    config["use_repo_map"] = not args.no_repo_map

    ctx = SessionContext(
        session_id=session_id, workspace=workspace,
        config=config,
    )

    api_key = os.environ.get("DEEPSEEK_API_KEY")
    if not api_key:
        print("错误: 请设置环境变量 DEEPSEEK_API_KEY")
        sys.exit(1)

    base_url = os.environ.get("DEEPSEEK_BASE_URL", "https://api.deepseek.com")

    model = OpenAiCompatibleProvider(base_url=base_url, api_key=api_key, model=config["model"])
    tools: list[ToolProvider] = [BuiltinToolProvider()]
    sink = TerminalOutput()
    services: list = [TelemetryService()]
    if config["git"]["auto_commit"]:
        services.append(GitService(
            auto_commit=True,
            auto_push=config["git"].get("auto_push", False),
        ))
    security = SecurityContext(workspace)

    # MCP 服务接线：启动失败仅告警，不阻塞主流程
    mcp_providers: list[MCPToolProvider] = []
    for name, cfg in (config.get("mcp_servers") or {}).items():
        try:
            provider = build_mcp_provider(name, cfg)
            await provider.start()
            tools.append(provider)
            mcp_providers.append(provider)
            logger.info("MCP 服务 %s 已连接（%d 个工具）", name, len(provider.definitions()))
        except Exception as exc:
            print(f"警告: MCP 服务 {name} 启动失败: {exc}")

    memory_enabled = (
        os.environ.get("CODEMENT_EMBEDDINGS") == "1"
        or config.get("memory", {}).get("enabled", False)
    )
    if memory_enabled:
        repo = SqliteRepository(".codemate/memory.db")
        embedder = OpenAIEmbedder(base_url, api_key)
        manager = MemoryManager(repo, embedder)
        services.insert(0, MemoryService(manager, model, str(workspace)))
    else:
        manager = None

    agent = Agent(model, tools, sink, services, security_context=security, memory_manager=manager)

    prompt = " ".join(args.prompt) if args.prompt else None
    try:
        if prompt:
            await agent.run(prompt, ctx)
        else:
            await interactive_loop(agent, ctx)
    finally:
        for provider in mcp_providers:
            try:
                await provider.close()
            except Exception:
                pass


async def interactive_loop(agent: Agent, base_ctx: SessionContext) -> None:
    print("CodeMate 2.0 — 输入 /help 查看帮助，/exit 退出, /clear 清除记忆")
    while True:
        try:
            user_input = input("\n> ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\n再见！"); break
        if not user_input: continue
        if user_input == "/exit": break
        if user_input == "/help":
            print("命令: /exit 退出 | /help 帮助 | /clear 清除记忆"); continue
        if user_input == "/clear":
            base_ctx.memory.pop("messages", None)
            print("记忆已清除")
            continue
        await agent.run(user_input, base_ctx)


if __name__ == "__main__":
    main()
