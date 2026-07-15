### Task 4 完成报告

**状态**: PASS

**模块**: `codemate/core/security.py` — SecurityContext

**实现的组件**:
- `CommandVerdict` — 命令安全检查结果（allowed / needs_confirm / reason）
- `SecurityContext` — 安全上下文（绑定 workspace，提供路径沙箱、命令检查、输出脱敏）

**方法清单**:
- `safe_resolve_path(path: str) -> Path` — 使用 `Path.relative_to()` 检测路径穿越，同时检查符号链接越界
- `is_sensitive(path: Path) -> bool` — 基于正则模式匹配敏感文件（.env、密钥等）
- `check_command(cmd: str) -> CommandVerdict` — 命令风险分级（拦截/需确认/放行），含长度检查
- `sanitize_output(text: str) -> str` — 正则脱敏 API key、token 等凭证

**测试结果**: `pytest tests/test_security.py -v` → **16 PASS**（超过预期的 15 个）

**Commit**: `8bbc2e4` — `feat(core): add SecurityContext (path sandbox, command check, output sanitize)`

**创建的 files**:
- `codemate/core/security.py`
- `tests/test_security.py`
