"""CodeMate 配置常量（纯数据）"""
IGNORE_DIRS = {
    ".git", "__pycache__", ".venv", "venv", "node_modules",
    ".tox", ".mypy_cache", ".pytest_cache", ".ruff_cache",
    "dist", "build", ".egg-info",
}
TEXT_EXTENSIONS = {
    ".py", ".js", ".ts", ".jsx", ".tsx", ".rs", ".go", ".java",
    ".html", ".css", ".json", ".yaml", ".yml", ".toml", ".md",
    ".txt", ".cfg", ".ini", ".env", ".sh", ".bat", ".ps1",
}
IGNORE_FILES = {
    "uv.lock", "package-lock.json", "yarn.lock",
    "Cargo.lock", "poetry.lock", "Pipfile.lock",
}
