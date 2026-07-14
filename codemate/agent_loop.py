"""
CodeMate Agent Loop — model→tool→model 核心循环

设计思路（来自 MiniCode 的 src/agent-loop.ts）：
  Agent Loop 是整个系统的"心脏"。它管理一个消息列表，
  反复让模型决定"下一步做什么"，直到模型给出最终回答。
  
  本质是：messages 是一个 LLM 可读写的"黑板"。
  模型读黑板（上下文）→ 写黑板（追加 assistant message）→ 
  工具执行结果 → 写黑板（追加 tool message）→ 模型再读...
  
  为什么不用 LangChain 的 AgentExecutor？
  核心循环就只有 60 行核心逻辑，框架反而让调试变难。
  自己实现可以精确控制每一步的消息结构。
"""
from __future__ import annotations

import json
import sys
from collections.abc import Callable

from .tool_registry import ToolRegistry, ToolResult


def run_agent_loop(
    model_adapter,
    tool_registry: ToolRegistry,
    messages: list[dict],
    max_steps: int = 10,
    on_tool_start: Callable | None = None,
    on_tool_result: Callable | None = None,
    on_step: Callable | None = None,
) -> list[dict]:
    """
    核心循环：model→tool→model
    
    参数：
      model_adapter: 模型适配器，必须有 next(messages) 方法
      tool_registry: 工具注册表
      messages: 初始消息列表（含 system prompt）
      max_steps: 最大工具调用步数，防止无限循环
      on_tool_start: 回调，工具开始执行时触发
      on_tool_result: 回调，工具执行完毕时触发
      on_step: 回调，每一步结束时触发
    
    返回：最终的 messages 列表，最后一条是模型回答
    
    错误处理策略：
    - 工具执行失败 → 把错误塞回 messages 让模型自我纠错
    - API 调用失败 → 抛异常（由上层处理）
    - 超步数 → 追加终止消息
    """
    for step in range(max_steps):
        # 步骤 1：让模型决定下一步
        # 返回 "assistant"（最终回答）或 "tool_calls"（需要调工具）
        if on_step:
            on_step(step, len(messages), "调用模型...")

        step_result = model_adapter.next(messages)

        # ── 情况 A：模型给出最终回答 ──
        if step_result["type"] == "assistant":
            messages.append({
                "role": "assistant",
                "content": step_result["content"],
            })
            return messages

        # ── 情况 B：模型要求调用工具 ──
        if step_result["type"] == "tool_calls":
            tool_calls = step_result["tool_calls"]
            content = step_result.get("content") or ""

            # 先把模型的工具调用请求追加到消息列表
            messages.append({
                "role": "assistant",
                "content": content,
                "tool_calls": [
                    {
                        "id": tc["id"],
                        "type": "function",
                        "function": {
                            "name": tc["function"]["name"],
                            "arguments": tc["function"]["arguments"],
                        },
                    }
                    for tc in tool_calls
                ],
            })

            # 遍历执行每个工具（串行执行，保持简单）
            # 扩展点：未来可改为 asyncio.gather 并发执行
            for tc in tool_calls:
                tool_name = tc["function"]["name"]
                tool_id = tc["id"]

                # 解析参数（LLM 返回的是 JSON 字符串）
                try:
                    args = json.loads(tc["function"]["arguments"])
                except json.JSONDecodeError as e:
                    messages.append({
                        "role": "tool",
                        "tool_call_id": tool_id,
                        "content": f"参数解析失败: {e}",
                    })
                    if on_tool_result:
                        on_tool_result(tool_name, f"参数解析失败: {e}", True)
                    continue

                if on_tool_start:
                    on_tool_start(tool_name, args)

                # 执行工具
                result: ToolResult = tool_registry.execute(tool_name, args)

                if on_tool_result:
                    on_tool_result(tool_name, result.output, not result.ok)

                # 如果工具要求用户介入（如确认中风险命令），在线询问用户
                if result.await_user:
                    print(f"\n⚠️  需要确认: {tool_name}")
                    cmd = result.pending_args.get("command", "")
                    print(f"   操作: {cmd}")
                    if not sys.stdin.isatty():
                        confirm = "n"
                    else:
                        try:
                            confirm = input("   确认执行? [y/N] ").strip().lower()
                        except (EOFError, KeyboardInterrupt):
                            confirm = "n"
                    if confirm in ("y", "yes"):
                        # 用户确认，重新执行
                        confirmed = tool_registry.execute(tool_name, result.pending_args)
                        confirmed.await_user = False
                        messages.append(confirmed.to_tool_message(tool_id))
                    else:
                        messages.append({
                            "role": "tool",
                            "tool_call_id": tool_id,
                            "content": "用户取消了此操作",
                        })
                    continue  # 继续下一轮循环，不中断

                # 工具结果塞回消息列表，模型会在下一轮看到
                # — 即使出错也不中断循环，让模型自己决定怎么处理错误
                messages.append(result.to_tool_message(tool_id))

            # 继续下一轮循环，模型会看到工具调用结果并决定下一步

    # 超过最大步数
    messages.append({
        "role": "assistant",
        "content": f"已达到最大工具调用步数限制 ({max_steps})，已停止当前任务。"
                    "你可以让我继续，或者简化请求。",
    })
    return messages
