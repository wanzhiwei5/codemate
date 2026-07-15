### Task 15: 清理旧代码 + 更新包导入

1. Delete old files that are no longer used:
   - `codemate/agent_loop.py`
   - `codemate/model_adapter.py`
   - `codemate/tool_registry.py`
   - `codemate/prompt_builder.py` (old one at root, not core/)

2. Simplify `codemate/constants.py` to pure data (remove functions, keep only constants):

```python
"""CodeMate 配置常量（纯数据）"""
IGNORE_DIRS = {".git", "__pycache__", ".venv", "venv", "node_modules", ".tox", ".mypy_cache", ".pytest_cache", ".ruff_cache", "dist", "build", ".egg-info"}
TEXT_EXTENSIONS = {".py", ".js", ".ts", ".jsx", ".tsx", ".rs", ".go", ".java", ".html", ".css", ".json", ".yaml", ".yml", ".toml", ".md", ".txt", ".cfg", ".ini", ".env", ".sh", ".bat", ".ps1"}
IGNORE_FILES = {"uv.lock", "package-lock.json", "yarn.lock", "Cargo.lock", "poetry.lock", "Pipfile.lock"}
```

3. Run full test suite: `pytest tests/ -v --tb=short`
4. Run lint: `ruff check codemate/`
5. Fix any test failures or lint issues
6. Commit: `git add -A && git commit -m "chore: remove old files, simplify constants, update imports"`

IMPORTANT: Before deleting files, check each one is NOT imported anywhere else. Run `rg "import.*agent_loop|import.*model_adapter|import.*tool_registry|from.*prompt_builder" codemate/` to find any remaining imports.
