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
