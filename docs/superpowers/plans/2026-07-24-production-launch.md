# 生产落地 实施计划

> **For agentic workers:** 4 tasks, mostly file creation with exact code

**Goal:** CI/CD pipeline + Docker + config system + roadmap doc

**Architecture:** GitHub Actions for CI/CD, Docker multi-stage for containerization, YAML config with 4-layer priority, roadmap as documentation

**Tech Stack:** GitHub Actions, Docker, PyYAML, pytest, ruff, mypy, bandit

## Global Constraints

- Config priority: CLI args > env vars > project-level > global > defaults
- Docker WORKDIR must match mount point (/workspace)
- CI matrix: Python 3.12+3.13 × ubuntu+macos+windows
- No real API keys in CI, tests mock all HTTP calls

---

### Task 1: GitHub Actions CI/CD

**Files:**
- Create: `.github/workflows/ci.yml`
- Create: `.github/workflows/release.yml`
- Modify: `pyproject.toml` (add pytest-cov config)

- [ ] **Step 1: 创建 CI workflow**

```yaml
# .github/workflows/ci.yml
name: CI

on:
  push:
    branches: [main]
  pull_request:
    branches: [main]

jobs:
  test:
    runs-on: ${{ matrix.os }}
    strategy:
      fail-fast: false
      matrix:
        os: [ubuntu-latest, macos-latest, windows-latest]
        python: ["3.12", "3.13"]

    steps:
      - uses: actions/checkout@v4

      - name: Install uv
        uses: astral-sh/setup-uv@v5

      - name: Install dependencies
        run: uv sync --frozen

      - name: Lint
        run: uv run ruff check codemate/ --output-format=github

      - name: Type check
        run: uv run mypy codemate/

      - name: Security scan
        run: uv run bandit -r codemate/ -ll

      - name: Test
        run: uv run pytest tests/ -v --cov=codemate --cov-report=xml

      - name: Upload coverage
        if: matrix.os == 'ubuntu-latest' && matrix.python == '3.13'
        uses: codecov/codecov-action@v5
        with:
          files: coverage.xml
```

- [ ] **Step 2: 创建 Release workflow**

```yaml
# .github/workflows/release.yml
name: Release

on:
  push:
    tags: ["v*"]

jobs:
  ci:
    uses: ./.github/workflows/ci.yml

  pypi:
    needs: ci
    runs-on: ubuntu-latest
    environment: release
    steps:
      - uses: actions/checkout@v4
      - uses: astral-sh/setup-uv@v5
      - run: uv build
      - run: uv publish --trusted-publishing
```

- [ ] **Step 3: 更新 pyproject.toml 添加 pytest-cov 和 bandit 到 dev 依赖**

```bash
uv add --dev pytest-cov bandit
```

- [ ] **Step 4: 提交**

```bash
git add .github/ pyproject.toml uv.lock
git commit -m "ci: add GitHub Actions CI matrix (3 OS x 2 Python) + release workflow"
```

---

### Task 2: Docker 容器化

**Files:**
- Create: `Dockerfile`
- Create: `docker-compose.yml`
- Create: `.dockerignore`

- [ ] **Step 1: 编写 Dockerfile**

```dockerfile
FROM python:3.12-slim AS builder
RUN pip install uv
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev
RUN uv pip install -e .

FROM python:3.12-slim
WORKDIR /workspace
COPY --from=builder /app/.venv /workspace/.venv
COPY codemate/ /workspace/codemate/
ENV PATH="/workspace/.venv/bin:$PATH"
ENV PYTHONUNBUFFERED=1
ENTRYPOINT ["python", "-m", "codemate"]
CMD ["--help"]
```

- [ ] **Step 2: 编写 docker-compose.yml**

```yaml
services:
  codemate:
    build: .
    working_dir: /workspace
    volumes:
      - .:/workspace
      - ~/.codemate/config.yaml:/root/.codemate/config.yaml:ro
    environment:
      - DEEPSEEK_API_KEY=${DEEPSEEK_API_KEY}
      - DEEPSEEK_BASE_URL=${DEEPSEEK_BASE_URL:-https://api.deepseek.com}
      - CODEMENT_EMBEDDINGS=${CODEMENT_EMBEDDINGS:-0}
    stdin_open: true
    tty: true
```

- [ ] **Step 3: .dockerignore**

```
.venv
__pycache__
.pytest_cache
.mypy_cache
.ruff_cache
.codemate
.git
node_modules
```

- [ ] **Step 4: 提交**

```bash
git add Dockerfile docker-compose.yml .dockerignore
git commit -m "feat: add Docker multi-stage build + docker-compose"
```

---

### Task 3: 配置系统

**Files:**
- Create: `codemate/config.py` (load_config + _deep_merge)
- Create: `config.example.yaml` (模板)
- Modify: `codemate/cli.py` (使用 load_config)

- [ ] **Step 1: 编写 codemate/config.py**

```python
"""配置加载 —— 四层优先级合并"""
from __future__ import annotations
import os
from pathlib import Path

try:
    import yaml
except ImportError:
    yaml = None

DEFAULTS = {
    "model": "deepseek-chat",
    "max_steps": 10,
    "max_turns": 10,
    "tool_timeout": 30,
    "memory": {"enabled": False},
    "git": {"auto_commit": False, "auto_push": False},
}

def _deep_merge(base: dict, override: dict) -> dict:
    for key, value in override.items():
        if key in base and isinstance(base[key], dict) and isinstance(value, dict):
            _deep_merge(base[key], value)
        else:
            base[key] = value
    return base

def load_config(cli_args: dict) -> dict:
    config = dict(DEFAULTS)

    # 1. 全局配置
    global_path = Path("~/.codemate/config.yaml").expanduser()
    if yaml and global_path.exists():
        _deep_merge(config, yaml.safe_load(global_path.read_text()))

    # 2. 项目级配置
    local_path = Path(".codemate/config.yaml")
    if yaml and local_path.exists():
        _deep_merge(config, yaml.safe_load(local_path.read_text()))

    # 3. 环境变量
    if val := os.environ.get("DEEPSEEK_MODEL"): config["model"] = val
    if os.environ.get("CODEMENT_EMBEDDINGS") == "1": config["memory"]["enabled"] = True

    # 4. CLI 参数最高优先级
    if cli_args.get("model"): config["model"] = cli_args["model"]
    if cli_args.get("max_steps"): config["max_steps"] = cli_args["max_steps"]

    return config
```

- [ ] **Step 2: 编写 config.example.yaml**

```yaml
# CodeMate 配置文件模板
# 全局: ~/.codemate/config.yaml
# 项目: ./.codemate/config.yaml

model: deepseek-chat
max_steps: 10
max_turns: 10
tool_timeout: 30

memory:
  enabled: false

git:
  auto_commit: false
  auto_push: false
```

- [ ] **Step 3: 修改 cli.py 使用 load_config**

```python
# 在 main() 中，替换硬编码的 config dict:
from .config import load_config

config = load_config({"model": args.model, "max_steps": args.max_steps})
ctx = SessionContext(session_id=session_id, workspace=workspace, config=config)
```

- [ ] **Step 4: 添加 pyyaml 依赖**

```bash
uv add pyyaml
```

- [ ] **Step 5: 测试 + 提交**

```bash
pytest tests/ -q && ruff check codemate/
git add codemate/config.py config.example.yaml codemate/cli.py pyproject.toml uv.lock
git commit -m "feat: add 4-layer config system (global > project > env > CLI)"
```

---

### Task 4: PRODUCTION_ROADMAP.md

**Files:**
- Create: `PRODUCTION_ROADMAP.md`

Complete content:

```markdown
# CodeMate 生产落地路线图

## 分发方式
- PyPI: `pip install codemate`
- Docker: `docker pull ghcr.io/wanzhiwei5/codemate`
- Homebrew: `brew install codemate`（规划 v1.0+）

## 运行环境
- 本地: Python 3.12+, `pip/uv install`
- 容器: `docker run` / `docker compose`
- CI: GitHub Actions 中嵌入 Agent

## CI/CD (已落地)
- 矩阵: 3 OS × 2 Python, 并行执行
- 质量门: ruff + mypy + bandit + pytest 79 tests
- 覆盖率上报 Codecov
- Release: tag push → 审批 → PyPI + GHCR

## 安全体系
- 命令: `shell=False` + `shlex` + 正则词边界黑名单 + cwd 沙箱 + timeout 上限
- 路径: `Path.relative_to()` 防穿越 + 12 种敏感文件模式拦截
- 信息: JWT/私钥/API key 输出脱敏 + 环境变量关键字清理
- 记忆: 本地存储，不上传

## 质量保障
- 79 测试 (73 单元 + 6 集成)
- ruff 零容忍 + mypy 严格模式
- P0 安全审计全部修复 (shell injection, SQLite concurrency 等)

## 可观测性
- TelemetryService: token + tool_call 计数
- --verbose: 完整 API 链路
- 日志: DEBUG/INFO/WARNING/ERROR

## 版本规划
- v0.1: 核心 Agent Loop + 5 工具
- v0.2: 协议重构 + 流式 + MCP + 记忆
- v1.0: 安全审计 + CI/CD 全通 + PyPI 首发
- v1.x: SSE MCP + Homebrew + 更多模型

## 发布检查清单 (v1.0 Gate)
- [ ] P0 安全问题全部修复并回归
- [ ] 文档 README + --help 与实现一致
- [ ] 3 OS 手工冒烟测试通过
- [ ] Docker 镜像构建并推送 GHCR
- [ ] CHANGELOG.md 更新 Release Notes
- [ ] PyPI API Token 有效
```

Commit: `docs: add PRODUCTION_ROADMAP.md`
