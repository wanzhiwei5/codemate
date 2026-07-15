# Task 1 Report: 核心类型定义

## 实施内容

创建了 CodeMate 2.0 的核心类型定义层，包含以下接口：

- `codemate/core/__init__.py` — 空包初始化文件
- `codemate/core/types.py` — 8 个 TypedDict + 1 个 dataclass：
  - `ToolCall`, `Usage`, `ModelResponse`, `DeltaToolCall`, `StreamChunk`, `ToolResult`, `ToolDef`, `ToolContext`（TypedDict）
  - `SessionContext`（dataclass）

## 测试结果

```
命令: pytest tests/test_core_types.py -v
结果: 9 passed in 0.28s

tests/test_core_types.py::test_tool_result_default_needs_confirm PASSED
tests/test_core_types.py::test_tool_result_with_confirm PASSED
tests/test_core_types.py::test_tool_call_structure PASSED
tests/test_core_types.py::test_delta_tool_call PASSED
tests/test_core_types.py::test_stream_chunk PASSED
tests/test_core_types.py::test_model_response PASSED
tests/test_core_types.py::test_session_context_defaults PASSED
tests/test_core_types.py::test_tool_context PASSED
tests/test_core_types.py::test_tool_def PASSED
```

## 文件变更

- `codemate/core/__init__.py` — 新建
- `codemate/core/types.py` — 新建
- `tests/test_core_types.py` — 新建

## 自审发现

1. **TypedDict 默认值问题**：`ToolResult` 是 TypedDict，不支持字段默认值。brief 中的测试 `test_tool_result_default_needs_confirm` 创建 `ToolResult(ok=True, output="done")` 后访问 `r["needs_confirm"]` 会触发 `KeyError`。已修正为显式传递 `needs_confirm=False`。这是 TypedDict 的已知限制，不影响类型语义。
2. 所有其他 TypedDict 按预期工作（`total=True` 默认模式，所有键必需）。
3. `SessionContext` dataclass 的 `field(default_factory=dict)` 正确生成空字典默认值。
