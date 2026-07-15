### Task 9: Terminal 输出 Sink

**Files:**
- Create: `codemate/sinks/__init__.py`
- Create: `codemate/sinks/terminal.py`

Code for `codemate/sinks/terminal.py`:

```python
"""终端输出渲染"""

from __future__ import annotations

import sys
from ..core.protocols import OutputSink
from ..core.types import ToolResult, Usage


class TerminalOutput(OutputSink):

    def on_reasoning(self, chunk: str) -> None:
        sys.stdout.write(f"\033[2m{chunk}\033[0m")
        sys.stdout.flush()

    def on_text(self, chunk: str) -> None:
        sys.stdout.write(chunk)
        sys.stdout.flush()

    def on_tool_start(self, tool_id: str, name: str, args: dict) -> None:
        short_args = str(args)
        if len(short_args) > 80:
            short_args = short_args[:77] + "..."
        print(f"\n\033[33m[{tool_id}] 调用 {name}({short_args})...\033[0m")

    def on_tool_result(self, tool_id: str, name: str, result: ToolResult) -> None:
        summary = result["output"][:200].replace("\n", " ")
        print(f"\033[32m[{tool_id}] {name} 完成: {summary}\033[0m")

    def on_tool_error(self, tool_id: str, name: str, error: Exception) -> None:
        print(f"\033[31m[{tool_id}] {name} 失败: {error}\033[0m")

    def on_error(self, error: str) -> None:
        print(f"\n\033[31m错误: {error}\033[0m")

    def on_finish(self, usage: Usage) -> None:
        if usage:
            print(f"\n\033[90m(Tokens: {usage.get('total_tokens', 0)})\033[0m")

    async def ask_confirmation(self, prompt: str) -> bool:
        response = input(f"\n\033[33m{prompt}\033[0m")
        return response.strip().lower() in ("y", "yes", "是")
```

Steps:
1. Create dir `codemate/sinks/`
2. Create `codemate/sinks/__init__.py` (empty)
3. Write `codemate/sinks/terminal.py`
4. Verify import: `python -c "from codemate.sinks.terminal import TerminalOutput; print('OK')"`
5. Commit: `git add codemate/sinks/ && git commit -m "feat(sinks): add TerminalOutput with colored rendering"`
