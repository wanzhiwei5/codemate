# Task 14: CLI 重设计 — 完成报告

## 状态: ✅ 完成

## 变更摘要

### codemate/cli.py
完全重写，从旧的 agent_loop/model_adapter/tool_registry 架构迁移到新的协议导向架构：

- 移除依赖: `agent_loop`, `model_adapter`, `prompt_builder`, `repo_map`, `tool_registry`, `tools`
- 新增依赖: `core.types.SessionContext`, `core.agent.Agent`, `models.openai_compatible.OpenAiCompatibleProvider`, `tools.builtin.BuiltinToolProvider`, `sinks.terminal.TerminalOutput`, `services.telemetry.TelemetryService`
- `main()`: 解析参数 → 构建 SessionContext → 初始化 Provider/Sink/Service → 创建 Agent → 运行
- `interactive_loop()`: 异步循环，每轮创建新的 SessionContext，复用 workspace 和 config

### codemate/__init__.py
- `"""CodeMate — 轻量终端 AI 编码助手"""` → `"""CodeMate - 终端 AI 编码助手"""`

### codemate/__main__.py
- 无需修改（已指向 `cli.main`）

## 验证
```
$env:DEEPSEEK_API_KEY="fake"; python -c "from codemate.cli import main; print('OK')"
OK
```

## 提交
- `22b5a46` feat(cli): rewrite CLI with new protocol-based architecture
