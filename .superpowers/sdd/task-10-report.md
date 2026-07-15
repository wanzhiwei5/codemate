### Task 10: GitService — DONE

- 创建 `codemate/services/__init__.py`（空文件）
- 创建 `codemate/services/git.py`，实现 `GitService(Service)`：
  - `auto_commit`（默认 True）和 `auto_push`（默认 False）
  - `on_session_start`：记录 workspace 路径
  - `on_post_tool`：检测 `edit_file` 成功时标记变更
  - `on_session_end`：若有变更且 auto_commit 开启，执行 `git add -A && git commit`；若 auto_push 开启还执行 `git push`
  - `describe()`：返回服务能力描述字符串

- 验证通过：`from codemate.services.git import GitService; s = GitService(); print(s.describe())` → 输出正常
- 已提交：`feat(services): add GitService for auto-commit`
