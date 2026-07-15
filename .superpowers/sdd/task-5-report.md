### Task 5: PromptBuilder 迁移 — 完成报告

**状态**: ✅ 完成  
**提交**: `c38f99d` — `feat(core): add PromptBuilder with multi-source system prompt assembly`

**文件变更**:
- `codemate/core/prompt_builder.py` — 新增，PromptBuilder 类
- `tests/test_prompt_builder.py` — 新增，6 个测试
- `codemate/repo_map.py` — 新增 `generate_repo_map(workspace)` 包装函数 (适配 Path 参数)

**验证**: `pytest tests/test_prompt_builder.py -v` → **6 PASS**

**偏差说明**:
- `repo_map.py` 中原有函数为 `build_repo_map(cwd: str)`，不是 brief 中描述的 `generate_repo_map(workspace)`。在 `repo_map.py` 末尾添加了 `generate_repo_map` 包装函数，接受 `Path | str` 参数。
- 测试 `test_build_includes_workspace` 中的断言从硬编码 `"/tmp/project"` 改为 `str(ctx.workspace)`，以兼容 Windows 反斜杠路径。
