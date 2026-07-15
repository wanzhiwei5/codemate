### Task 6 完成报告

**状态**: 完成

**创建的文件**:
- `codemate/core/agent.py` — StreamCollator + Agent 主循环（339行替换旧测试文件）
- `tests/test_agent.py` — 5 个 StreamCollator 单元测试

**验证结果**:
- `pytest tests/test_agent.py -v -k "StreamCollator"` → 5 PASS
- `python -c "from codemate.core.agent import StreamCollator, Agent; print('OK')"` → OK
- 已提交: `67f4cc7 feat(core): add StreamCollator and Agent main loop`

**实现细节**:
- StreamCollator: 累积流式 chunk 为完整 content + tool_calls，支持 reasoning、并行工具调用
- Agent: 协议导向主循环，含 pre/post LLM 钩子、工具执行（超时保护）、消息裁剪、步数限制
- 依赖: types, protocols, prompt_builder（Task 1-5 已完成）
