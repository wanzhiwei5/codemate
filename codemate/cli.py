"""
CodeMate CLI 入口 — 把一切串起来

设计思路（来自 MiniCode 的 src/index.ts）：
  CLI 是组装所有组件的"胶水层"：
  
  1. 解析参数（--verbose）
  2. 初始化组件（ToolRegistry / ModelAdapter / RepoMap）
  3. 构建 system prompt
  4. 进入用户输入循环
  5. 调 Agent Loop → 打印结果
  
  --verbose 模式展示每一步的 API 调用细节，方便演示和调试。
"""

import argparse
import logging
import os
import re
import sys

from .agent_loop import run_agent_loop
from .model_adapter import ModelAdapter
from .prompt_builder import build_system_prompt
from .repo_map import build_repo_map
from .tool_registry import ToolRegistry
from .tools import BUILTIN_TOOLS

logging.basicConfig(
    level=logging.WARNING,
    format="[%(levelname)s] %(message)s",
    stream=sys.stderr,
)
logger = logging.getLogger(__name__)

# 匹配 max_steps 终止消息的正则
MAX_STEPS_PATTERN = re.compile(r"已达到最大工具调用步数限制")


def pop_max_steps_message(messages: list[dict]) -> list[dict]:
    """移除上一轮超步数的终止消息，防止 LLM 看到混乱上下文"""
    if (len(messages) >= 2
            and messages[-1]["role"] == "assistant"
            and MAX_STEPS_PATTERN.search(messages[-1].get("content", ""))):
        return messages[:-1]
    return messages


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="CodeMate — 轻量终端 AI 编码助手",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
使用示例:
  codemate "帮我看看这个项目有什么Python文件"
  codemate --verbose "帮我改一下 main.py 里的 bug"
  codemate --model deepseek-chat "搜索所有包含 'TODO' 的代码"
        """,
    )
    parser.add_argument(
        "message",
        nargs="?",
        help="要执行的指令。不传则进入交互模式。",
    )
    parser.add_argument(
        "--verbose", "-v",
        action="store_true",
        help="显示详细的 API 调用信息（含 payload 脱敏）",
    )
    parser.add_argument(
        "--model",
        default="deepseek-chat",
        help="模型名称，默认 deepseek-chat",
    )
    parser.add_argument(
        "--max-steps",
        type=int,
        default=10,
        help="最大工具调用步数，默认 10",
    )
    parser.add_argument(
        "--no-repo-map",
        action="store_true",
        help="不注入 Repo Map（项目结构感知）",
    )
    return parser.parse_args()


def print_banner(verbose: bool):
    """打印启动横幅"""
    print(f"{'='*50}")
    print("  CodeMate — 轻量终端 AI 编码助手")
    print("  Agent Loop | Tool Calling | DeepSeek API")
    print(f"{'='*50}")
    print(f"  模式: {'详细模式' if verbose else '普通模式'}")
    print()


def main():
    args = parse_args()

    # 0. 配置日志级别
    if args.verbose:
        logging.getLogger().setLevel(logging.INFO)

    print("⚠️  隐私提示: 文件内容和命令输出将被发送至 LLM API，"
          "请勿处理包含敏感信息的项目。", file=sys.stderr)
    print("     .env、密钥文件等敏感文件已被自动拦截。\n", file=sys.stderr)

    # 1. 初始化工具注册表
    tool_registry = ToolRegistry()
    for tool in BUILTIN_TOOLS:
        tool_registry.register(tool)

    # 2. 初始化 ModelAdapter
    try:
        model_adapter = ModelAdapter(
            model=args.model,
            tools_schema=tool_registry.to_openai_tools(),
            verbose=args.verbose,
        )
    except ValueError as e:
        print(f"❌ {e}", file=sys.stderr)
        sys.exit(1)

    # 3. 构建 Repo Map（项目结构感知）
    cwd = os.getcwd()
    repo_map = None if args.no_repo_map else build_repo_map(cwd)

    # 4. 构建 system prompt
    system_prompt = build_system_prompt(cwd, tool_registry, repo_map)

    if args.verbose:
        logger.info("System Prompt 长度: %d 字符", len(system_prompt))
        if repo_map:
            logger.info("Repo Map: 已注入 (%d 字符)", len(repo_map))
        else:
            logger.info("Repo Map: 已跳过")

    # 5. 获取用户输入
    if args.message:
        user_messages = [args.message]
    else:
        # 交互模式
        print_banner(args.verbose)
        print("输入你的指令（输入 /exit 退出）:")
        user_messages = []
        while True:
            try:
                line = input("> ").strip()
                if not line:
                    continue
                if line == "/exit":
                    return
                user_messages.append(line)
                break
            except (EOFError, KeyboardInterrupt):
                print()
                return

    # 6. 执行 Agent Loop
    for user_msg in user_messages:
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_msg},
        ]

        def on_tool_start(name, args_dict):
            logger.info("🔧 调用工具: %s  参数: %s", name, args_dict)

        def on_tool_result(name, output, is_error):
            status = "❌" if is_error else "✅"
            preview = output[:200].replace("\n", " ")
            if len(output) > 200:
                preview += "..."
            logger.info("   %s %s → %s", status, name, preview)

        def on_step(step, msg_count, status):
            if args.verbose:
                logger.info("[步 %d] 消息数=%d, %s", step + 1, msg_count, status)

        messages = run_agent_loop(
            model_adapter=model_adapter,
            tool_registry=tool_registry,
            messages=messages,
            max_steps=args.max_steps,
            on_tool_start=on_tool_start,
            on_tool_result=on_tool_result,
            on_step=on_step,
        )

        # 7. 输出最终回答
        final = messages[-1]
        if final["role"] == "assistant":
            print(f"\n{'='*50}")
            print("💡 CodeMate:\n")
            print(final["content"])
            print(f"\n{'='*50}")

    # 交互模式的后续轮次
    if not args.message:
        while True:
            try:
                line = input("\n> ").strip()
                if not line:
                    continue
                if line == "/exit":
                    break

                messages.append({"role": "user", "content": line})

                if args.verbose:
                    print(f"\n{'─'*50}")
                    print(f"用户: {line}")

                # 清理上一轮 max_steps 终止消息，避免 LLM 看到混乱上下文
                messages = pop_max_steps_message(messages)

                messages = run_agent_loop(
                    model_adapter=model_adapter,
                    tool_registry=tool_registry,
                    messages=messages,
                    max_steps=args.max_steps,
                    on_tool_start=on_tool_start,
                    on_tool_result=on_tool_result,
                    on_step=on_step,
                )

                final = messages[-1]
                if final["role"] == "assistant":
                    print(f"\n💡 CodeMate:\n{final['content']}")

            except (EOFError, KeyboardInterrupt):
                print("\n\n再见 👋")
                break


if __name__ == "__main__":
    main()
