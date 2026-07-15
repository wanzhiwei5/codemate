### Task 14: CLI 重设计

Rewrite `codemate/cli.py` completely. The old cli.py uses agent_loop, model_adapter, tool_registry — all now deleted/replaced. New cli.py must wire up the new architecture.

```python
"""CodeMate CLI 入口"""
from __future__ import annotations
import argparse, asyncio, logging, os, sys, uuid
from pathlib import Path
from .core.types import SessionContext
from .core.agent import Agent
from .models.openai_compatible import OpenAiCompatibleProvider
from .tools.builtin import BuiltinToolProvider
from .sinks.terminal import TerminalOutput
from .services.telemetry import TelemetryService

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
    workspace = Path.cwd()
    session_id = os.urandom(4).hex()

    ctx = SessionContext(
        session_id=session_id, workspace=workspace,
        config={"max_steps": args.max_steps, "model": args.model, "use_repo_map": not args.no_repo_map},
    )

    api_key = os.environ.get("DEEPSEEK_API_KEY")
    if not api_key:
        print("错误: 请设置环境变量 DEEPSEEK_API_KEY"); sys.exit(1)

    base_url = os.environ.get("DEEPSEEK_BASE_URL", "https://api.deepseek.com")

    model = OpenAiCompatibleProvider(base_url=base_url, api_key=api_key, model=args.model)
    tools = [BuiltinToolProvider()]
    sink = TerminalOutput()
    services = [TelemetryService()]
    agent = Agent(model, tools, sink, services)

    prompt = " ".join(args.prompt) if args.prompt else None
    if prompt:
        asyncio.run(agent.run(prompt, ctx))
    else:
        asyncio.run(interactive_loop(agent, ctx))


async def interactive_loop(agent: Agent, base_ctx: SessionContext) -> None:
    print("CodeMate 2.0 — 输入 /help 查看帮助，/exit 退出")
    while True:
        try:
            user_input = input("\n> ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\n再见！"); break
        if not user_input: continue
        if user_input == "/exit": break
        if user_input == "/help":
            print("命令: /exit 退出 | /help 帮助"); continue
        ctx = SessionContext(
            session_id=uuid.uuid4().hex[:8], workspace=base_ctx.workspace,
            config=base_ctx.config, memory=dict(base_ctx.memory),
        )
        await agent.run(user_input, ctx)


if __name__ == "__main__":
    main()
```

Steps:
1. Read existing `codemate/cli.py` to understand current structure (then overwrite)
2. Write new `codemate/cli.py`
3. Verify import: `python -c "from codemate.cli import main; print('OK')"` — may need DEEPSEEK_API_KEY set
4. Update `codemate/__init__.py` to: `"""CodeMate - 终端 AI 编码助手"""`
5. Update `codemate/__main__.py` if needed to point to new cli
6. Commit: `feat(cli): rewrite CLI with new protocol-based architecture`
