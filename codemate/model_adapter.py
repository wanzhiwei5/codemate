"""
CodeMate 模型适配器 — DeepSeek API 封装

设计思路（来自 MiniCode 的 src/anthropic-adapter.ts）：
  ModelAdapter 是 Agent 循环和 LLM API 之间的翻译层。
  它把内部消息格式转为 API 格式，解析响应，处理重试和上下文管理。
  
  为什么不用 OpenAI SDK？
  因为核心就是 POST 一个 JSON 再解析返回的 JSON，httpx 就够了。
  自己写反而能精确控制每次请求的 payload，方便调试和扩展。
  
  关键决策：
  - 使用 OpenAI 兼容格式（DeepSeek / 很多国产模型都支持）
  - 重试策略：指数退避 + jitter，最大 4 次
  - 滑动窗口裁剪：保留 system prompt + 最近 N 轮对话
"""
from __future__ import annotations

import json
import logging
import os
import random
import time

import httpx

logger = logging.getLogger(__name__)

DEEPSEEK_BASE_URL = "https://api.deepseek.com"
DEEPSEEK_MODEL = "deepseek-chat"
MAX_RETRIES = 4
BASE_RETRY_DELAY = 1.0  # 秒
MAX_RETRY_DELAY = 16.0

# 滑动窗口配置：保留 system + 最近 N 条消息
MAX_HISTORY_MESSAGES = 20
# 单条消息内容截断：防止一次文件读取就把上下文撑爆
MAX_MESSAGE_CHARS = 30000
# Token 估算：中文约 1.5 字符/token，英文约 4 字符/token
# 按混合文本 2.0 估算
CHARS_PER_TOKEN = 2.0
MAX_CONTEXT_TOKENS = 32000
TARGET_TOKENS = 28000


def estimate_tokens(text: str) -> int:
    """粗略估算 token 数"""
    return int(len(text) / CHARS_PER_TOKEN)


def trim_messages(messages: list[dict]) -> list[dict]:
    """
    滑动窗口消息裁剪。
    
    策略：
    1. 单条消息内容超长时直接截断
    2. 保留 system prompt + 最近 N 轮对话
    3. 如果仍然超长，丢弃最早的历史
    """
    # 第一步：逐条截断超长消息
    for m in messages:
        content = m.get("content", "")
        if isinstance(content, str) and len(content) > MAX_MESSAGE_CHARS:
            m["content"] = content[:MAX_MESSAGE_CHARS] + (
                f"\n... (内容截断，共 {len(content)} 字符)"
            )

    # 分离 system message
    system_msgs = [m for m in messages if m["role"] == "system"]
    other_msgs = [m for m in messages if m["role"] != "system"]

    # 保留最近 N 条
    if len(other_msgs) > MAX_HISTORY_MESSAGES:
        other_msgs = other_msgs[-MAX_HISTORY_MESSAGES:]

    result = system_msgs + other_msgs

    # 如果仍然超长，丢弃最早的历史
    while (
        estimate_tokens(json.dumps(result, ensure_ascii=False)) > TARGET_TOKENS
        and len(result) > len(system_msgs) + 2
    ):
        for i, m in enumerate(result):
            if m["role"] != "system":
                result.pop(i)
                break

    return result


class ModelAdapter:
    """
    模型适配器：封装 DeepSeek API 调用 + 消息格式转换 + 重试 + 上下文管理。
    
    next() 是核心方法，Agent Loop 在每一步调用它。
    """

    def __init__(
        self,
        api_key: str | None = None,
        model: str = DEEPSEEK_MODEL,
        base_url: str = DEEPSEEK_BASE_URL,
        tools_schema: list[dict] | None = None,
        verbose: bool = False,
    ):
        self.api_key = api_key or os.environ.get("DEEPSEEK_API_KEY", "")
        if not self.api_key:
            raise ValueError(
                "未配置 API Key。请设置环境变量 DEEPSEEK_API_KEY\n"
                "  export DEEPSEEK_API_KEY=sk-xxx  (Linux/Mac)\n"
                "  set DEEPSEEK_API_KEY=sk-xxx     (Windows)"
            )
        self.model = model
        self.base_url = base_url
        self.tools_schema = tools_schema or []
        self.verbose = verbose
        self._client = httpx.Client(timeout=60.0)

    def close(self):
        if self._client:
            self._client.close()

    @property
    def masked_key(self) -> str:
        k = self.api_key
        return k[:6] + "****" + k[-4:] if len(k) > 12 else "****"

    def _build_payload(self, messages: list[dict]) -> dict:
        """构建 API 请求 payload"""
        payload = {
            "model": self.model,
            "messages": messages,
            "stream": False,
        }
        if self.tools_schema:
            payload["tools"] = self.tools_schema
        return payload

    def _call_api(self, payload: dict) -> dict:
        """
        发送 API 请求，带指数退避重试。
        
        重试策略（参考 MiniCode 的 anthropic-adapter.ts）：
        - 429（限流）和 5xx（服务端错误）重试
        - 最大 4 次
        - 指数退避 + 随机 jitter，防止惊群效应
        """
        url = f"{self.base_url}/chat/completions"
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }

        if self.verbose:
            tool_names = [t['function']['name'] for t in payload.get('tools', [])]
            logger.info("POST %s | model=%s | messages=%d | tools=%s",
                        url, self.model, len(payload['messages']), tool_names)

        last_error = None
        for attempt in range(MAX_RETRIES + 1):
            try:
                response = self._client.post(url, json=payload, headers=headers)

                if response.status_code == 200:
                    return response.json()

                # 可重试的状态码
                if response.status_code in (429,) or 500 <= response.status_code < 600:
                    last_error = f"HTTP {response.status_code}: {response.text[:200]}"
                    delay = min(BASE_RETRY_DELAY * (2 ** attempt), MAX_RETRY_DELAY)
                    delay = delay * (0.75 + random.random() * 0.5)
                    logger.warning("重试 #%d: %s，%.1fs 后重试...", attempt + 1, last_error, delay)
                    time.sleep(delay)
                    continue

                # 不可重试的错误（400/401/403/404）
                msg = f"API 请求失败: HTTP {response.status_code}\n{response.text[:300]}"
                raise RuntimeError(msg)

            except httpx.TimeoutException:
                last_error = "请求超时"
                delay = min(BASE_RETRY_DELAY * (2 ** attempt), MAX_RETRY_DELAY) * 2
                logger.warning("超时重试 #%d，%.1fs 后重试...", attempt + 1, delay)
                time.sleep(delay)
                continue

        raise RuntimeError(f"API 请求失败（已重试 {MAX_RETRIES} 次）: {last_error}")

    def next(self, messages: list[dict]) -> dict:
        """
        核心方法：给模型发消息，返回下一步指令。
        
        返回格式（discriminated union）：
        { "type": "assistant", "content": "最终回答" }
        { "type": "tool_calls", "content": "思考过程（可选）", "tool_calls": [...] }
        
        tool_calls 格式（OpenAI 兼容）：
        [{
            "id": "call_xxx",
            "type": "function",
            "function": { "name": "read_file", "arguments": '{"path":"..."}' }
        }]
        """
        # 1. 裁剪上下文（滑动窗口）
        trimmed = trim_messages(messages)

        # 2. 构建 payload 并调用 API
        payload = self._build_payload(trimmed)
        data = self._call_api(payload)

        # 3. 解析响应
        choice = data["choices"][0]
        message = choice["message"]
        content = message.get("content") or ""
        tool_calls = message.get("tool_calls")

        usage = data.get("usage", {})
        if self.verbose:
            logger.info("Token 输入=%s  输出=%s  总计=%s",
                        usage.get('prompt_tokens', '?'),
                        usage.get('completion_tokens', '?'),
                        usage.get('total_tokens', '?'))

        # 4. 判断返回类型
        if tool_calls:
            return {
                "type": "tool_calls",
                "content": content or None,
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
            }

        return {
            "type": "assistant",
            "content": content,
        }
