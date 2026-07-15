### Task 10: GitService

Create `codemate/services/__init__.py` and `codemate/services/git.py`:

```python
"""Git 集成服务 —— session 结束自动提交"""
from __future__ import annotations
import subprocess
from ..core.protocols import Service
from ..core.types import SessionContext, ToolResult

class GitService(Service):
    def __init__(self, auto_commit: bool = True, auto_push: bool = False) -> None:
        self.auto_commit = auto_commit
        self.auto_push = auto_push
        self._workspace: str | None = None
        self._changes_detected: bool = False

    def describe(self) -> str:
        parts = []
        if self.auto_commit: parts.append("每次 session 结束后自动执行 git add -A && git commit")
        if self.auto_push: parts.append("commit 后自动 git push")
        return "；".join(parts) if parts else ""

    def on_session_start(self, ctx: SessionContext) -> None:
        self._workspace = str(ctx.workspace)
        self._changes_detected = False

    def on_post_tool(self, tool_id: str, name: str, result: ToolResult) -> None:
        if name in ("edit_file",) and result["ok"]:
            self._changes_detected = True

    def on_session_end(self, ctx: SessionContext) -> None:
        if not self.auto_commit or not self._changes_detected or not self._workspace:
            return
        try:
            subprocess.run(["git", "add", "-A"], cwd=self._workspace, capture_output=True, timeout=30)
            subprocess.run(["git", "commit", "-m", "codemate: auto-commit"], cwd=self._workspace, capture_output=True, timeout=30)
            if self.auto_push: subprocess.run(["git", "push"], cwd=self._workspace, capture_output=True, timeout=30)
        except Exception:
            pass
```

Verify: `python -c "from codemate.services.git import GitService; s = GitService(); print(s.describe()); print('OK')"`
Commit: `feat(services): add GitService for auto-commit`
