# Task 3 Report: 核心协议定义 (ABC)

**Status:** 完成

**Commit:** `9d13ecf` — `feat(core): add core protocol ABCs (ModelProvider, ToolProvider, OutputSink, Service)`

**Test Summary:** 8/8 通过

| 类 | 测试 | 结果 |
|---|---|---|
| TestModelProvider | test_cannot_instantiate_directly | PASS |
| TestModelProvider | test_subclass_must_implement_chat | PASS |
| TestToolProvider | test_default_prefix_is_empty | PASS |
| TestToolProvider | test_definitions_must_be_implemented | PASS |
| TestOutputSink | test_default_methods_do_not_raise | PASS |
| TestService | test_default_describe_returns_empty | PASS |
| TestService | test_default_on_pre_llm_returns_none | PASS |
| TestService | test_default_on_post_llm_returns_none | PASS |

**Concerns:** 无

**Files:**
- `codemate/core/protocols.py` — 4 个抽象基类：ModelProvider, ToolProvider, OutputSink, Service
- `tests/test_protocols.py` — 8 项测试覆盖抽象约束和默认行为验证
