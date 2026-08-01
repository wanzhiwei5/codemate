import sys

import pytest

from codemate.core.security import SecurityContext
from codemate.core.types import ToolContext
from codemate.tools._run_command import run_command


def make_ctx(tmp_path):
    return ToolContext(
        workspace=str(tmp_path),
        session_id="s1",
        security=SecurityContext(tmp_path),
        memory_manager=None,
    )


@pytest.mark.asyncio
async def test_normal_command_executes(tmp_path):
    result = await run_command(
        {"command": f'{sys.executable} -c "print(42)"'}, make_ctx(tmp_path),
    )
    assert result["ok"] is True
    assert "42" in result["output"]


@pytest.mark.asyncio
async def test_dangerous_command_requires_confirm(tmp_path):
    result = await run_command(
        {"command": f"{sys.executable} -m pip install"}, make_ctx(tmp_path),
    )
    assert result.get("needs_confirm", False) is True


@pytest.mark.asyncio
async def test_dangerous_command_executes_after_confirm(tmp_path):
    result = await run_command(
        {"command": f"{sys.executable} -m pip install", "confirm": True},
        make_ctx(tmp_path),
    )
    # 确认后不再要求二次确认（执行本身可能因无参数失败，但走的是真实执行路径）
    assert result.get("needs_confirm", False) is False


@pytest.mark.asyncio
async def test_blocked_command_rejected(tmp_path):
    result = await run_command({"command": "rm -rf /"}, make_ctx(tmp_path))
    assert result["ok"] is False
    assert "安全拦截" in result["output"]


@pytest.mark.asyncio
async def test_command_output_sanitized(tmp_path):
    result = await run_command(
        {"command": f'{sys.executable} -c "print(\'api_key=sk-1234567890abcdef\')"'},
        make_ctx(tmp_path),
    )
    assert result["ok"] is True
    assert "sk-1234567890abcdef" not in result["output"]
    assert "REDACTED" in result["output"]
