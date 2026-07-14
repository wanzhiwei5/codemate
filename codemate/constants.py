"""共享常量 — 避免三份重复定义"""

import fnmatch
import os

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


# 敏感文件黑名单：LLM 读取/搜索这些文件时会被拦截
SENSITIVE_FILE_PATTERNS = [
    ".env", ".env.*",
    "*secret*", "*secrets*",
    "*credential*", "*credentials*",
    "*password*", "*passwd*",
    "*token*", "*tokens*",
    "*.pem", "*.key", "*.cert", "*.p12", "*.pfx",
    "id_rsa", "id_ed25519", "id_dsa",
    "*.htpasswd",
    ".netrc", "_netrc",
    "*vault*",
]


def is_sensitive_file(filepath: str) -> bool:
    """
    检查文件路径是否匹配敏感文件黑名单。
    用于阻止 LLM 读取 .env、私钥等敏感文件。
    """
    fname = os.path.basename(filepath)
    for pattern in SENSITIVE_FILE_PATTERNS:
        if fnmatch.fnmatch(fname, pattern):
            return True
    return False


def safe_resolve_path(target_path: str, base_dir: str | None = None) -> str | None:
    """
    路径沙箱：确保目标路径在 base_dir 内，防止路径穿越。
    
    返回安全的绝对路径，若路径非法则返回 None。
    """
    base = os.path.realpath(base_dir or os.getcwd())
    candidate = os.path.realpath(os.path.join(base, target_path))
    try:
        if os.path.commonpath([candidate, base]) != base:
            return None
    except ValueError:
        return None
    return candidate
