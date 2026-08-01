"""配置加载 —— 四层优先级合并"""
from __future__ import annotations

import os
from pathlib import Path

try:
    import yaml
except ImportError:
    yaml = None  # type: ignore[assignment]

DEFAULTS: dict = {
    "model": "deepseek-chat",
    "max_steps": 10,
    "max_turns": 10,
    "tool_timeout": 30,
    "memory": {"enabled": False},
    "git": {"auto_commit": False, "auto_push": False},
    "mcp_servers": {},
}


def _deep_merge(base: dict, override: dict) -> dict:
    for key, value in override.items():
        if key in base and isinstance(base[key], dict) and isinstance(value, dict):
            _deep_merge(base[key], value)
        else:
            base[key] = value
    return base


def load_config(cli_args: dict | None = None) -> dict:
    config = {k: v.copy() if isinstance(v, dict) else v for k, v in DEFAULTS.items()}
    cli_args = cli_args or {}

    # 1. 全局配置 ~/.codemate/config.yaml
    global_path = Path("~/.codemate/config.yaml").expanduser()
    if yaml and global_path.exists():
        _deep_merge(config, yaml.safe_load(global_path.read_text()) or {})

    # 2. 项目级配置 ./.codemate/config.yaml
    local_path = Path(".codemate/config.yaml")
    if yaml and local_path.exists():
        _deep_merge(config, yaml.safe_load(local_path.read_text()) or {})

    # 3. 环境变量（仅顶层 key）
    if val := os.environ.get("DEEPSEEK_MODEL"):
        config["model"] = val
    if os.environ.get("CODEMENT_EMBEDDINGS") == "1":
        config["memory"]["enabled"] = True

    # 4. CLI 参数最高优先级
    if cli_args.get("model"):
        config["model"] = cli_args["model"]
    if cli_args.get("max_steps"):
        config["max_steps"] = cli_args["max_steps"]

    return config
