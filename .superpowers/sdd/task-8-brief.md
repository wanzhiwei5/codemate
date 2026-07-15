### Task 8: 内置工具迁移为 BuiltinToolProvider

**Files to create:**
- `codemate/tools/builtin.py`
- Rewrite `codemate/tools/__init__.py`

**Files to modify (rename + adapt):**
- `codemate/tools/read_file.py` → `codemate/tools/_read_file.py`
- `codemate/tools/edit_file.py` → `codemate/tools/_edit_file.py`
- `codemate/tools/search_code.py` → `codemate/tools/_search_code.py`
- `codemate/tools/list_files.py` → `codemate/tools/_list_files.py`
- `codemate/tools/run_command.py` → `codemate/tools/_run_command.py`

**Context:** The existing 5 tools use `ToolDefinition` from `tool_registry.py` and `ToolResult` from there. They use sync functions with positional args like `read_file(path, offset, limit)`. We need to adapt them to the new protocol.

**Required changes for each tool file:**

1. Rename file: `read_file.py` → `_read_file.py` (same for all 5)
2. Change signature from sync positional to `async def fn(args: dict, ctx: ToolContext) -> ToolResult`
3. Replace imports from `..constants` (safe_resolve_path, is_sensitive_file) with SecurityContext from `ctx.get("security")`
4. Replace imports from `..tool_registry` with `..core.types` (ToolContext, ToolResult)
5. Remove the `*_tool = ToolDefinition(...)` definition at bottom — definitions now live in BuiltinToolProvider

**Detailed adaptation for _read_file.py:**

```python
"""read_file — 读取文件内容"""
import os
from pathlib import Path
from ..core.types import ToolResult, ToolContext

MAX_OUTPUT_CHARS = 50000

async def read_file(args: dict, ctx: ToolContext) -> ToolResult:
    path = args.get("path", "")
    offset = args.get("offset", 0)
    limit = args.get("limit", -1)

    security = ctx.get("security")
    try:
        resolved = security.safe_resolve_path(path) if security else Path(ctx["workspace"]) / path
    except Exception as e:
        return ToolResult(ok=False, output=str(e))

    if security and security.is_sensitive(resolved):
        return ToolResult(ok=False, output=f"敏感文件，拒绝读取: {resolved.name}")

    try:
        if not resolved.is_file():
            return ToolResult(ok=False, output=f"文件不存在: {resolved}")
        with open(resolved, encoding="utf-8", errors="replace") as f:
            lines = f.readlines()
        if offset > 0:
            lines = lines[offset:]
        if limit > 0:
            lines = lines[:limit]
        content = "".join(lines)
        if len(content) > MAX_OUTPUT_CHARS:
            content = content[:MAX_OUTPUT_CHARS] + f"\n... (输出已截断)"
        return ToolResult(ok=True, output=content)
    except Exception as e:
        return ToolResult(ok=False, output=f"读取文件失败: {e}")
```

**Similarly adapt _edit_file.py**, _search_code.py, _list_files.py, and _run_command.py. For _run_command.py, use `security.check_command(cmd)` to produce CommandVerdict, and set `needs_confirm=True` when dangerous.

**Create BuiltinToolProvider in `codemate/tools/builtin.py`:**

```python
"""内置工具提供器"""
from ..core.protocols import ToolProvider
from ..core.types import ToolDef, ToolResult, ToolContext
from . import _read_file, _edit_file, _search_code, _list_files, _run_command

class BuiltinToolProvider(ToolProvider):
    prefix: str = ""

    _REGISTRY = {
        "read_file": {
            "def": ToolDef(
                name="read_file",
                description="读取文件内容，支持 offset 和 limit 参数",
                parameters={
                    "type": "object",
                    "properties": {
                        "path": {"type": "string", "description": "文件路径"},
                        "offset": {"type": "integer", "description": "起始行号"},
                        "limit": {"type": "integer", "description": "最大行数"},
                    },
                    "required": ["path"],
                },
            ),
            "fn": _read_file.read_file,
        },
        "edit_file": {
            "def": ToolDef(
                name="edit_file",
                description="通过 SEARCH/REPLACE 模式编辑文件",
                parameters={
                    "type": "object",
                    "properties": {
                        "path": {"type": "string", "description": "文件路径"},
                        "search": {"type": "string", "description": "要查找的文本"},
                        "replace": {"type": "string", "description": "替换后的文本"},
                    },
                    "required": ["path", "search", "replace"],
                },
            ),
            "fn": _edit_file.edit_file,
        },
        "search_code": {
            "def": ToolDef(
                name="search_code", description="在项目中搜索代码（正则表达式）",
                parameters={"type": "object", "properties": {"pattern": {"type": "string"}, "path": {"type": "string"}}, "required": ["pattern"]},
            ),
            "fn": _search_code.search_code,
        },
        "list_files": {
            "def": ToolDef(
                name="list_files", description="列出目录结构",
                parameters={"type": "object", "properties": {"path": {"type": "string"}}, "required": []},
            ),
            "fn": _list_files.list_files,
        },
        "run_command": {
            "def": ToolDef(
                name="run_command", description="执行 shell 命令（有安全限制）",
                parameters={"type": "object", "properties": {"command": {"type": "string"}}, "required": ["command"]},
            ),
            "fn": _run_command.run_command,
        },
    }

    def definitions(self) -> list[ToolDef]:
        return [info["def"] for info in self._REGISTRY.values()]

    async def execute(self, name: str, args: dict, ctx: ToolContext) -> ToolResult:
        entry = self._REGISTRY.get(name)
        if not entry:
            return ToolResult(ok=False, output=f"未知工具: {name}")
        return await entry["fn"](args, ctx)
```

**Rewrite `codemate/tools/__init__.py`:**

```python
from .builtin import BuiltinToolProvider
__all__ = ["BuiltinToolProvider"]
```

**Steps:**
1. Read all 5 existing tool files to understand their logic
2. Rename each to _ prefix (edit_file.py → _edit_file.py, etc.)
3. Adapt each to async fn(args, ctx) signature + SecurityContext
4. Create `codemate/tools/builtin.py` with BuiltinToolProvider
5. Rewrite `codemate/tools/__init__.py`
6. Run `python -c "from codemate.tools.builtin import BuiltinToolProvider; p = BuiltinToolProvider(); print(len(p.definitions()), 'tools'); print('OK')"` → 5 tools, OK
7. Commit: `git add codemate/tools/ && git commit -m "refactor(tools): migrate tools to BuiltinToolProvider with ToolProvider protocol"`
