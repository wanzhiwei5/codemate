"""run_command — 执行 shell 命令

设计思路（参考 MiniCode 的 permissions.ts + Aider 的 shell.py）：
  命令执行是"最有用的工具"，也是"最危险的工具"。
  三层防护：
  1. 危险命令黑名单：匹配到直接拒绝，不给确认的机会
  2. 命令长度限制 + 环境清理：防止注入和凭据泄露
  3. 执行前确认：await_user=True 让 Agent Loop 停下来等用户确认
  
  面试官必问："怎么防止 rm -rf / ？"
  答案：黑名单拦截 + 人机协同确认 + 环境隔离。
"""
import os
import re
import subprocess

from ..tool_registry import ToolDefinition, ToolResult

# 输出敏感信息过滤：命令输出中匹配这些模式的内容会被 *** 替换
OUTPUT_REDACT_PATTERNS = [
    (re.compile(r"(API_KEY|API_SECRET|ACCESS_KEY|SECRET_KEY)\s*[=:]\s*\S+", re.IGNORECASE),
     r"\1=****"),
    (re.compile(r"(password|passwd|pwd)\s*[=:]\s*\S+", re.IGNORECASE),
     r"\1=****"),
    (re.compile(
        r"-----BEGIN (RSA |EC |DSA |OPENSSH )?PRIVATE KEY-----"
        r".*?-----END \1?PRIVATE KEY-----", re.DOTALL),
     "-----BEGIN PRIVATE KEY-----****-----END PRIVATE KEY-----"),
    (re.compile(r"ghp_[a-zA-Z0-9]{36}"),  # GitHub token
     "ghp_****"),
    (re.compile(r"sk-[a-zA-Z0-9]{20,50}"),  # API key pattern
     "sk-****"),
]

# 命令长度限制（防止注入超长 payload）
MAX_COMMAND_LENGTH = 10000

# 中风险命令：不直接拒，需要用户确认
MEDIUM_RISK_COMMANDS = frozenset({
    "rm", "mv", "cp",
    "git push", "git merge", "git reset",
    "pip install", "pip uninstall",
    "npm install", "npm uninstall", "npm publish",
    "yarn add", "yarn remove",
    "pnpm add", "pnpm remove",
    "docker rm", "docker rmi", "docker stop",
})


def is_medium_risk(command: str) -> bool:
    """检查命令是否中风险。中风险命令需要用户确认才能执行。"""
    cmd_lower = command.strip().lower()
    for risky in MEDIUM_RISK_COMMANDS:
        if cmd_lower.startswith(risky):
            return True
    return False


# 危险命令关键词黑名单（匹配命令本身）
DANGEROUS_KEYWORDS = [
    "rm -rf /", "rm -rf ~", "rm -rf .",
    "mkfs", "dd if=", "format ",
    ":(){ :|:& };:",  # fork bomb
    "sudo", "su ",
    "chmod 777", "chown ",
]

# 危险命令前缀黑名单（匹配命令的 basename）
DANGEROUS_COMMANDS = {
    "sudo", "su", "passwd", "adduser", "useradd",
    "reboot", "shutdown", "poweroff", "halt",
    "fdisk", "mkfs", "dd",
}

# 敏感环境变量 keys（子进程执行时移除，防止凭据泄露）
SENSITIVE_ENV_KEYS = frozenset({
    "DEEPSEEK_API_KEY", "OPENAI_API_KEY", "ANTHROPIC_API_KEY",
    "AWS_SECRET_ACCESS_KEY", "GITHUB_TOKEN", "GITLAB_TOKEN",
    "SLACK_TOKEN", "DOCKER_API_KEY",
})


def clean_env() -> dict[str, str]:
    """返回清理后的环境变量（移除敏感 key）"""
    env = dict(os.environ)
    for key in SENSITIVE_ENV_KEYS:
        env.pop(key, None)
    return env


def is_dangerous(command: str) -> str | None:
    """检查命令是否危险，返回危险原因或 None"""
    cmd_lower = command.strip().lower()

    for keyword in DANGEROUS_KEYWORDS:
        if keyword in cmd_lower:
            return f"命令包含危险操作: '{keyword}'"

    cmd_base = os.path.basename(cmd_lower.split()[0]) if cmd_lower.split() else ""
    if cmd_base in DANGEROUS_COMMANDS:
        return f"命令 '{cmd_base}' 被禁止执行"

    return None


def redact_output(text: str) -> str:
    """对命令输出中的敏感模式进行 *** 替换"""
    for pattern, replacement in OUTPUT_REDACT_PATTERNS:
        text = pattern.sub(replacement, text)
    return text


def run_command(command: str, cwd: str | None = None, timeout: int = 30) -> ToolResult:
    """执行 shell 命令，带安全防护"""
    # 第零层：命令长度限制
    if len(command) > MAX_COMMAND_LENGTH:
        return ToolResult(
            ok=False,
            output=f"⛔ 安全拦截: 命令长度 {len(command)} 超过限制 {MAX_COMMAND_LENGTH} 字符",
        )

    # 第一层：黑名单拦截 — 直接拒绝，不给确认机会
    danger = is_dangerous(command)
    if danger:
        return ToolResult(
            ok=False,
            output=f"⛔ 安全拦截: {danger}\n此命令已自动拒绝。如有必要，请手动执行。",
        )

    # 第二层：中风险检测 — 需要用户确认
    if is_medium_risk(command):
        return ToolResult(
            ok=False,
            output=f"⚠️  需要确认: {command}\n输入 y 执行，n 取消",
            await_user=True,
            pending_args={"command": command, "cwd": cwd, "timeout": timeout},
        )

    # 第三层：执行（清理环境变量，防止子进程窃取凭据）
    try:
        result = subprocess.run(
            command,
            shell=True,
            cwd=cwd or os.getcwd(),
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

        # 过滤敏感信息（API Key、密码等）
        output = redact_output(output)

        # 截断过长输出（超过 3000 字符）
        if len(output) > 3000:
            output = output[:3000] + f"\n... (输出已截断，共 {len(output)} 字符)"

        return ToolResult(ok=result.returncode == 0, output=output)

    except subprocess.TimeoutExpired:
        return ToolResult(ok=False, output=f"命令执行超时（{timeout}秒）")
    except Exception as e:
        return ToolResult(ok=False, output=f"命令执行失败: {e}")


run_command_tool = ToolDefinition(
    name="run_command",
    description=(
        "在终端执行 shell 命令。返回命令的标准输出和错误输出。"
        "支持管道、重定向等 shell 特性。"
        "危险命令（sudo、rm -rf / 等）会被自动拦截。"
        "超时限制默认30秒，输出限制3000字符。"
    ),
    parameters={
        "type": "object",
        "properties": {
            "command": {
                "type": "string",
                "description": "要执行的 shell 命令",
            },
            "cwd": {
                "type": "string",
                "description": "工作目录，默认当前目录",
            },
            "timeout": {
                "type": "integer",
                "description": "超时秒数，默认30",
                "default": 30,
            },
        },
        "required": ["command"],
    },
    fn=run_command,
)
