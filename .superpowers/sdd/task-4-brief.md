### Task 4: 安全模块

**Files:**
- Create: `codemate/core/security.py`
- Test: `tests/test_security.py`

**Interfaces:**
- Consumes: `PathTraversalError` (from Task 2)
- Produces: `SecurityContext` class with `safe_resolve_path`, `is_sensitive`, `check_command`, `sanitize_output`, `CommandVerdict`

**IMPORTANT**: `safe_resolve_path` MUST use `Path.relative_to()` for path traversal detection, NOT `str.startswith()`.

Complete code for `codemate/core/security.py`:

```python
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
            r"\.pem$", r"\.key$",
        ]
    ]

    BLOCKED_COMMANDS = [
        "rm -rf /", "sudo rm", "mkfs", "chmod 777",
        "> /dev/sda", "dd if=",
    ]

    DANGEROUS_COMMANDS = [
        "rm ", "git push --force", "pip install",
        "npm install -g", "docker rm", "shutdown", "reboot",
    ]

    MAX_CMD_LENGTH = 10_000

    _SECRET_RE = re.compile(
        r'\b(api_?key|apikey|secret|token|password|passwd)\s*[:=]\s*\S+',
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
        for pattern in self.BLOCKED_COMMANDS:
            if pattern in cmd:
                return CommandVerdict(False, False, f"危险命令被拦截: {pattern}")
        for pattern in self.DANGEROUS_COMMANDS:
            if pattern in cmd:
                return CommandVerdict(True, True, f"中风险命令需确认: {pattern}")
        return CommandVerdict(True, False, "")

    def sanitize_output(self, text: str) -> str:
        return self._SECRET_RE.sub(r'\1=***REDACTED***', text)
```

Complete tests for `tests/test_security.py`:

```python
"""测试 SecurityContext 的路径沙箱、命令检查和输出脱敏"""

import tempfile
from pathlib import Path

import pytest
from codemate.core.security import SecurityContext, CommandVerdict
from codemate.core.exceptions import PathTraversalError


@pytest.fixture
def tmp_workspace():
    with tempfile.TemporaryDirectory() as d:
        yield Path(d)


class TestSafeResolvePath:
    def test_normal_path_inside_workspace(self, tmp_workspace):
        sec = SecurityContext(tmp_workspace)
        result = sec.safe_resolve_path("src/main.py")
        assert result == (tmp_workspace / "src/main.py").resolve()

    def test_path_traversal_with_dotdot(self, tmp_workspace):
        sec = SecurityContext(tmp_workspace)
        with pytest.raises(PathTraversalError):
            sec.safe_resolve_path("../../../etc/passwd")

    def test_path_traversal_sibling_directory(self, tmp_workspace):
        parent = tmp_workspace.parent
        sibling = parent / "sibling_dir"
        sibling.mkdir(parents=True, exist_ok=True)
        sec = SecurityContext(tmp_workspace)
        with pytest.raises(PathTraversalError):
            sec.safe_resolve_path(f"../{sibling.name}/secret.txt")

    def test_absolute_path_rejected(self, tmp_workspace):
        sec = SecurityContext(tmp_workspace)
        with pytest.raises(PathTraversalError):
            sec.safe_resolve_path(str(Path("/etc/passwd")))


class TestIsSensitive:
    def test_env_file_is_sensitive(self, tmp_workspace):
        sec = SecurityContext(tmp_workspace)
        assert sec.is_sensitive(Path(".env")) is True

    def test_id_rsa_is_sensitive(self, tmp_workspace):
        sec = SecurityContext(tmp_workspace)
        assert sec.is_sensitive(Path("id_rsa")) is True

    def test_pem_is_sensitive(self, tmp_workspace):
        sec = SecurityContext(tmp_workspace)
        assert sec.is_sensitive(Path("cert.pem")) is True

    def test_normal_py_file_is_not_sensitive(self, tmp_workspace):
        sec = SecurityContext(tmp_workspace)
        assert sec.is_sensitive(Path("main.py")) is False


class TestCheckCommand:
    def test_normal_command_allowed(self, tmp_workspace):
        sec = SecurityContext(tmp_workspace)
        v = sec.check_command("ls -la")
        assert v.allowed is True
        assert v.needs_confirm is False

    def test_blocked_command_rm_rf_root(self, tmp_workspace):
        sec = SecurityContext(tmp_workspace)
        v = sec.check_command("rm -rf /")
        assert v.allowed is False

    def test_dangerous_command_needs_confirm(self, tmp_workspace):
        sec = SecurityContext(tmp_workspace)
        v = sec.check_command("rm temp.txt")
        assert v.allowed is True
        assert v.needs_confirm is True

    def test_too_long_command_rejected(self, tmp_workspace):
        sec = SecurityContext(tmp_workspace)
        v = sec.check_command("x" * 10_001)
        assert v.allowed is False

    def test_pip_install_needs_confirm(self, tmp_workspace):
        sec = SecurityContext(tmp_workspace)
        v = sec.check_command("pip install requests")
        assert v.needs_confirm is True


class TestSanitizeOutput:
    def test_api_key_redacted(self, tmp_workspace):
        sec = SecurityContext(tmp_workspace)
        result = sec.sanitize_output("api_key=sk-abc123")
        assert "sk-abc123" not in result
        assert "***REDACTED***" in result

    def test_token_redacted(self, tmp_workspace):
        sec = SecurityContext(tmp_workspace)
        result = sec.sanitize_output('token: "ghp_secret123"')
        assert "ghp_secret123" not in result
        assert "***REDACTED***" in result

    def test_normal_text_unchanged(self, tmp_workspace):
        sec = SecurityContext(tmp_workspace)
        text = "Hello, this is normal output"
        assert sec.sanitize_output(text) == text
```

Steps:
1. Write `codemate/core/security.py` with the code above
2. Write `tests/test_security.py` with the code above
3. Run `pytest tests/test_security.py -v` (Expected: 15 PASS)
4. Commit: `git add codemate/core/security.py tests/test_security.py` then `git commit -m "feat(core): add SecurityContext (path sandbox, command check, output sanitize)"`
