"""共享常量 — 避免三份重复定义"""

# 所有文件扫描共用的忽略目录
IGNORE_DIRS = frozenset({
    ".git", ".github", ".idea", ".vscode",
    "node_modules", "__pycache__", ".venv", "venv", ".env",
    "dist", "build", ".ruff_cache", ".pytest_cache",
    ".mypy_cache", ".egg-info", ".mini-code", ".aider",
})

# 列表、搜索、repo_map 都支持的默认文件扩展
TEXT_EXTENSIONS = ("*.py", "*.md", "*.txt", "*.json", "*.yaml", "*.yml", "*.toml")

# 文件级别的忽略（非目录）
IGNORE_FILES = frozenset({
    ".DS_Store", "Thumbs.db", ".gitignore",
    "package-lock.json", "uv.lock", "poetry.lock",
})


def filter_dirs(dirs: list[str]) -> list[str]:
    """过滤掉应跳过的目录（忽略目录 + 隐藏目录）"""
    return [d for d in dirs if d not in IGNORE_DIRS and not d.startswith(".")]
