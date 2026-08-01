"""run_command — 执行 shell 命令"""
import os
import shlex
import subprocess

from ..core.types import ToolContext, ToolResult

SENSITIVE_ENV_KEYS = frozenset({
    "DEEPSEEK_API_KEY", "OPENAI_API_KEY", "ANTHROPIC_API_KEY",
    "AWS_SECRET_ACCESS_KEY", "GITHUB_TOKEN", "GITLAB_TOKEN",
    "SLACK_TOKEN", "DOCKER_API_KEY",
    "DATABASE_URL", "REDIS_URL", "JWT_SECRET", "PRIVATE_KEY",
    "PASSWORD", "SECRET_KEY",
})

MAX_TIMEOUT = 120


def clean_env() -> dict[str, str]:
    env = dict(os.environ)
    for key in list(env.keys()):
        upper = key.upper()
        if key in SENSITIVE_ENV_KEYS or any(
            kw in upper for kw in ("SECRET", "TOKEN", "PASSWORD", "API_KEY", "PRIVATE_KEY")
        ):
            env.pop(key, None)
    return env


async def run_command(args: dict, ctx: ToolContext) -> ToolResult:
    command = args.get("command", "")
    cwd = args.get("cwd", None)
    timeout = min(args.get("timeout", 30), MAX_TIMEOUT)
    confirmed = bool(args.get("confirm", False))

    security = ctx.get("security")
    if security:
        verdict = security.check_command(command)
        if not verdict.allowed:
            return ToolResult(ok=False, output=f"安全拦截: {verdict.reason}")
        if verdict.needs_confirm and not confirmed:
            return ToolResult(ok=False, output=verdict.reason, needs_confirm=True)

    if cwd and security:
        try:
            security.safe_resolve_path(cwd)
        except Exception:
            return ToolResult(ok=False, output=f"工作目录越界: {cwd}")

    effective_cwd = cwd or (str(security.workspace) if security else os.getcwd())

    try:
        if security is None:
            argv: str | list[str] = command
            use_shell = True
        elif os.name == "nt":
            # Windows: CreateProcess 直接解析命令行，避免 POSIX shlex 破坏反斜杠路径
            argv = command
            use_shell = False
        else:
            argv = shlex.split(command)
            use_shell = False
        result = subprocess.run(
            argv,
            shell=use_shell,
            cwd=effective_cwd,
            capture_output=True,
            text=True,
            timeout=timeout,
            env=clean_env(),
        )

        output_parts = []
        if result.stdout:
            output_parts.append(result.stdout)
        if result.stderr:
            output_parts.append(f"[stderr]\n{result.stderr}")
        if result.returncode != 0:
            output_parts.append(f"\n[退出码: {result.returncode}]")

        output = "\n".join(output_parts).strip() or "(无输出)"

        if security:
            output = security.sanitize_output(output)

        if len(output) > 3000:
            output = output[:3000] + f"\n... (输出已截断，共 {len(output)} 字符)"

        return ToolResult(ok=result.returncode == 0, output=output)

    except subprocess.TimeoutExpired:
        return ToolResult(ok=False, output=f"命令执行超时（{timeout}秒）")
    except Exception as e:
        return ToolResult(ok=False, output=f"命令执行失败: {e}")
