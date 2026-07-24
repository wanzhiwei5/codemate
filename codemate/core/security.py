"""CodeMate 安全模块 —— 路径沙箱、命令检查、输出脱敏"""

from __future__ import annotations

import re
from pathlib import Path

from .exceptions import PathTraversalError


class CommandVerdict:
    """命令安全检查结果"""

    def __init__(self, allowed: bool, needs_confirm: bool, reason: str = "") -> None:
        self.allowed = allowed
        self.needs_confirm = needs_confirm
        self.reason = reason


class SecurityContext:
    """每个 Session 实例化一个，绑定 workspace"""

    SENSITIVE_PATTERNS = [
        re.compile(p)
        for p in [
            r"\.env$", r"\.env\..*", r"^credentials",
            r"secrets?", r"id_rsa", r"id_ed25519",
            r"\.pem$", r"\.p12$", r"\.pfx$",
            r"\.key$", r"\.htpasswd$", r"\.netrc$",
            r"\.npmrc$", r"\.git-credentials$",
        ]
    ]

    _BLOCKED_RE = [re.compile(r, re.IGNORECASE) for r in [
        r"\brm\s+-rf\s+/",
        r"\bsudo\s+rm\b",
        r"\bmkfs\b",
        r"\bchmod\s+777\b",
        r">\s*/dev/sda",
        r"\bdd\s+if=",
        r":\(\)\s*\{\s*:\s*\|\s*:\s*&\s*\}",
    ]]

    _DANGEROUS_RE = [re.compile(r, re.IGNORECASE) for r in [
        r"\brm\b",
        r"\bgit\s+push\s+--force\b",
        r"\bpip\s+install\b",
        r"\bnpm\s+install\s+-g\b",
        r"\bdocker\s+rm\b",
        r"\bshutdown\b",
        r"\breboot\b",
    ]]

    MAX_CMD_LENGTH = 10_000

    _SECRET_RE = re.compile(
        r'(api_?key|apikey|secret|token|password|passwd)\s*[:=]\s*[^\s]+'
        r'|-----BEGIN (RSA |EC |DSA |OPENSSH )?PRIVATE KEY-----[\s\S]*?-----END'
        r'|eyJ[A-Za-z0-9\-_]+\.[A-Za-z0-9\-_]+\.[A-Za-z0-9\-_]+',
        re.IGNORECASE,
    )

    def __init__(self, workspace: Path) -> None:
        self.workspace = workspace.resolve()

    def safe_resolve_path(self, path: str) -> Path:
        candidate = (self.workspace / path).resolve()
        try:
            candidate.relative_to(self.workspace)
        except ValueError:
            raise PathTraversalError(f"路径越界: {path}")
        if candidate.is_symlink():
            real = candidate.resolve()
            try:
                real.relative_to(self.workspace)
            except ValueError:
                raise PathTraversalError(f"符号链接越界: {path} -> {real}")
            return real
        return candidate

    def is_sensitive(self, path: Path) -> bool:
        name = path.name
        return any(p.search(name) for p in self.SENSITIVE_PATTERNS)

    def check_command(self, cmd: str) -> CommandVerdict:
        if len(cmd) > self.MAX_CMD_LENGTH:
            return CommandVerdict(False, False, "命令超长，拒绝执行")
        for pattern in self._BLOCKED_RE:
            if pattern.search(cmd):
                return CommandVerdict(False, False, f"危险命令被拦截: {pattern.pattern}")
        for pattern in self._DANGEROUS_RE:
            if pattern.search(cmd):
                return CommandVerdict(True, True, f"中风险命令需确认: {pattern.pattern}")
        return CommandVerdict(True, False, "")

    def sanitize_output(self, text: str) -> str:
        return self._SECRET_RE.sub("***REDACTED***", text)
