"""
CodeMate Repo Map — 项目结构感知

设计思路（来自 Aider 的 repomap.py）：
  核心问题：AI 不知道怎么项目里有什么文件。
  解决方案：自动扫描项目结构，生成紧凑摘要注入 Prompt。

  这样 AI 第一次就能看到"项目里有什么"，不用试错才知道。

  与 Aider 的差异：
  - Aider 用 tree-sitter 提取函数/类符号做 PageRank（~500行）
  - 我保持轻量，只输出目录树 + 文件名（~60行）
  - 未来可以用 tree-sitter 升级，但当前目标是在小代码量内解决问题
"""

import os
from pathlib import Path

from .constants import IGNORE_DIRS, IGNORE_FILES

MAX_DEPTH = 3
MAX_CHARS = 1000  # Repo Map 硬截断上限，防止撑爆上下文


def build_repo_map(cwd: str = ".", max_depth: int = MAX_DEPTH) -> str | None:
    """
    扫描项目目录，生成紧凑的结构概览。

    如果项目文件太多，只显示前 N 个条目并标注截断。
    """
    cwd = os.path.abspath(cwd)
    lines = []
    entry_count = 0
    max_entries = 80

    for root, dirs, files in os.walk(cwd):
        # 跳过忽略目录
        dirs[:] = [d for d in dirs if d not in IGNORE_DIRS and not d.startswith(".")]

        rel = os.path.relpath(root, cwd)
        if rel == ".":
            depth = 0
            display = os.path.basename(cwd) + "/"
        else:
            depth = rel.count(os.sep) + 1
            if depth > max_depth:
                dirs.clear()
                continue
            display = rel + "/"

        indent = "  " * depth

        # 限制总条目数
        if entry_count >= max_entries:
            lines.append(f"{indent}... (项目较大，仅显示前 {max_entries} 条)")
            break

        lines.append(f"{indent}{display}")
        entry_count += 1

        # 显示文件
        for f in sorted(files):
            if f in IGNORE_FILES or f.startswith("."):
                continue

            if entry_count >= max_entries:
                lines.append(f"{indent}  ... (超出显示上限)")
                break

            # 显示文件名 + 大小
            fpath = os.path.join(root, f)
            try:
                size = os.path.getsize(fpath)
                if size > 1024 * 1024:
                    suffix = f"  [{size//1024//1024}MB]"
                elif size > 10 * 1024:
                    suffix = f"  [{size//1024}KB]"
                else:
                    suffix = f"  [{size}B]"
                lines.append(f"{indent}  {f}{suffix}")
            except OSError:
                lines.append(f"{indent}  {f}")
            entry_count += 1

    if not lines:
        return None

    result = "\n".join(lines)

    # 硬截断
    if len(result) > MAX_CHARS:
        result = result[:MAX_CHARS] + "\n... (repo map 已截断)"

    return result


def generate_repo_map(workspace: Path | str) -> str | None:
    return build_repo_map(str(workspace))
