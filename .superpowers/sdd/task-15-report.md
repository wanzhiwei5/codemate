# Task 15 Report: 清理旧代码 + 更新包导入

## 完成情况

### 1. 搜索残留导入
- 搜索 `agent_loop|model_adapter|tool_registry` 在整个代码库中的引用
- 结果：只有旧文件自身内部互相引用，无外部导入
- 也确认了 `prompt_builder` 无外部引用（`core/agent.py` 引用的是 `core/prompt_builder.py`，不是旧的根级文件）

### 2. 删除旧文件
已删除以下 4 个文件：
- `codemate/agent_loop.py`
- `codemate/model_adapter.py`
- `codemate/tool_registry.py`
- `codemate/prompt_builder.py` (旧的根级文件)

### 3. 简化 constants.py
- 移除 `filter_dirs()`、`is_sensitive_file()`、`safe_resolve_path()` 函数
- 移除 `SENSITIVE_FILE_PATTERNS` 常量
- 移除 `import fnmatch`、`import os`
- `IGNORE_DIRS` 从 frozenset 改为 set（纯数据）
- `TEXT_EXTENSIONS` 从 tuple 改为 set，移除 `*` 前缀（纯扩展名）
- `IGNORE_FILES` 从 frozenset 改为 set（纯数据）
- 修复了因 `filter_dirs` 移除而受影响的 3 个文件：
  - `codemate/repo_map.py` — 内联过滤逻辑 + 更新导入
  - `codemate/tools/_list_files.py` — 内联过滤逻辑 + 更新导入
  - `codemate/tools/_search_code.py` — 内联过滤逻辑 + 更新导入 + 适配新的扩展名格式

### 4. 测试结果
```
============================= 50 passed in 0.88s ==============================
```
全部 50 个测试通过，无失败。

### 5. Lint 结果
```
ruff check codemate/constants.py codemate/repo_map.py codemate/tools/_list_files.py codemate/tools/_search_code.py
All checks passed!
```
修改的文件全部通过 ruff 检查（包括 3 处预存的 W293 空白行均已修复）。

### 6. 提交
```
commit 5b330d2: chore: remove old files, simplify constants, update imports
45 files changed, 4084 insertions(+), 668 deletions(-)
```
