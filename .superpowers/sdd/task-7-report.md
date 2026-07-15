### Task 7 完成报告

**状态**: ✅ 已完成

**创建文件**:
- `codemate/models/__init__.py` — 空文件，标记为 Python 包
- `codemate/models/openai_compatible.py` — OpenAI 兼容接口模型适配器 (141 行)

**实现**:
- `OpenAiCompatibleProvider` 类实现 `ModelProvider` 协议
- `chat()` — 同步返回完整 `ModelResponse`，含 tool_calls 解析与 usage 提取
- `chat_stream()` — 异步流式返回 `StreamChunk`，支持 reasoning_content 与 delta tool calls
- 内置 3 次指数退避重试 (500+ 状态码和网络错误)
- 通过 `httpx.AsyncClient` 复用连接，支持自定义 base_url/api_key/model/timeout

**与 brief 的差异**:
- TypedDict 不支持构造函数实例化，改用 dict 字面量实例化 `ToolCall`, `DeltaToolCall`, `Usage`, `ModelResponse`, `StreamChunk`

**验证**:
- `python -c "from codemate.models.openai_compatible import OpenAiCompatibleProvider; print('OK')"` → OK
- 无 import 错误

**提交**: `8f0e4fe` — `feat(models): add OpenAiCompatibleProvider for DeepSeek/OpenAI/Ollama`
