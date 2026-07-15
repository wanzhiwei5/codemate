# Task 8 完成报告：内置工具迁移为 BuiltinToolProvider

## 状态：已完成

## 验证结果
```
python -c "from codemate.tools.builtin import BuiltinToolProvider; p = BuiltinToolProvider(); print(len(p.definitions()), 'tools'); print('OK')"
```
输出：`5 tools` / `OK`

## 变更清单

### 新建文件
| 文件 | 说明 |
|------|------|
| `codemate/tools/_read_file.py` | 读取文件 — `async def read_file(args, ctx)` + SecurityContext |
| `codemate/tools/_edit_file.py` | SEARCH/REPLACE 编辑 — `async def edit_file(args, ctx)` + SecurityContext |
| `codemate/tools/_search_code.py` | grep 搜索 — `async def search_code(args, ctx)` + SecurityContext |
| `codemate/tools/_list_files.py` | 目录列表 — `async def list_files(args, ctx)` + SecurityContext |
| `codemate/tools/_run_command.py` | Shell 命令 — `async def run_command(args, ctx)` + `check_command()` |
| `codemate/tools/builtin.py` | BuiltinToolProvider 实现 ToolProvider 协议 |

### 删除文件
| 文件 | 原因 |
|------|------|
| `codemate/tools/read_file.py` | 重命名为 `_read_file.py` |
| `codemate/tools/edit_file.py` | 重命名为 `_edit_file.py` |
| `codemate/tools/search_code.py` | 重命名为 `_search_code.py` |
| `codemate/tools/list_files.py` | 重命名为 `_list_files.py` |
| `codemate/tools/run_command.py` | 重命名为 `_run_command.py` |

### 重写文件
| 文件 | 变更 |
|------|------|
| `codemate/tools/__init__.py` | 仅导出 `BuiltinToolProvider` |

## 各工具适配详情

### 1. `_read_file.py`
- 签名：`async def read_file(args: dict, ctx: ToolContext) -> ToolResult`
- 路径解析：`security.safe_resolve_path(path)` → `Path`，异常捕获
- 敏感过滤：`security.is_sensitive(resolved)`
- 移除旧 `ToolDefinition(...)` 注册对象

### 2. `_edit_file.py`
- 签名：`async def edit_file(args: dict, ctx: ToolContext) -> ToolResult`
- 路径解析同 read_file
- 使用 `Path.read_text/write_text` 替代 `open()`
- 保留 SEARCH/REPLACE 语义（唯一匹配、未找到提示）

### 3. `_search_code.py`
- 签名：`async def search_code(args: dict, ctx: ToolContext) -> ToolResult`
- 路径解析 + 敏感文件跳过
- 保留 `TEXT_EXTENSIONS`、`filter_dirs` 从 `constants` 引用
- 结果截断 50 条

### 4. `_list_files.py`
- 签名：`async def list_files(args: dict, ctx: ToolContext) -> ToolResult`
- 路径解析 + 目录深度控制
- 保留 `filter_dirs` 从 `constants` 引用

### 5. `_run_command.py`
- 签名：`async def run_command(args: dict, ctx: ToolContext) -> ToolResult`
- **安全变更**：使用 `security.check_command(command)` → `CommandVerdict`
  - `allowed=False` → 返回 `ToolResult(ok=False, ...)`
  - `needs_confirm=True` → 返回 `ToolResult(ok=False, ..., needs_confirm=True)`
- 输出脱敏：`security.sanitize_output(output)`
- 工作目录：默认 `security.workspace`
- 移除独立的 `is_dangerous/is_medium_risk` 函数（统一由 SecurityContext 处理）

## BuiltinToolProvider (`builtin.py`)
- 实现 `ToolProvider` 协议（`prefix`、`definitions()`、`execute()`）
- 5 个工具通过 `_REGISTRY` 字典注册，包含 `ToolDef` 和异步函数引用
- `execute()` 通过 name 路由到对应的 `async fn(args, ctx)`，返回 `ToolResult`
- 未知道具名返回 `ToolResult(ok=False, ...)`
