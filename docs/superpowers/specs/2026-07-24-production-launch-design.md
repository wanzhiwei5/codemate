# CodeMate 生产落地设计文档

> **目标**: 从原型到可交付的 CLI 工具，覆盖 CI/CD、容器化、配置管理、版本规划
> **面试场景**: 展示全栈工程化能力

---

## 1. CI/CD 流水线

### GitHub Actions 矩阵

```
触发: push/PR 到 main
矩阵: Python [3.12, 3.13] × OS [ubuntu, macos, windows]

Step 1: Checkout + 安装 uv
Step 2: uv sync
Step 3: ruff check --output-format=github
Step 4: mypy codemate/
Step 5: bandit -r codemate/ -ll
Step 6: pytest tests/ -v --cov=codemate --cov-report=xml
Step 7: 上传覆盖率到 Codecov (仅 ubuntu + 3.13)
```

### Release 流水线

```
触发: tag push (v*)
Step 1: CI 全量通过 (复用上述矩阵)
Step 2: 人工审批门禁 (workflow_dispatch)
        → 确认 CHANGELOG.md 已更新
        → 确认 bandit 无 High/Critical 漏洞
Step 3: 构建并发布 PyPI
Step 4: 构建并推送 Docker 镜像到 GHCR
Step 5: 创建 GitHub Release + Release Notes
```

---

## 2. Docker 容器化

### Dockerfile (多阶段构建)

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
ENTRYPOINT ["python", "-m", "codemate"]
CMD ["--help"]
```

### docker-compose.yml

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

---

## 3. 配置体系

### 四层优先级

`命令行参数 > 环境变量 > 项目级(.codemate/config.yaml) > 全局级(~/.codemate/config.yaml) > 代码默认值`

### 环境变量映射

```
DEEPSEEK_API_KEY     → api_key (必填)
DEEPSEEK_BASE_URL    → provider 的 base_url
DEEPSEEK_MODEL       → model
CODEMENT_EMBEDDINGS  → memory.enabled (1 或空)
CODEMENT_CONFIG      → 自定义配置文件路径
```

### load_config 逻辑

```python
def load_config(args) -> dict:
    config = 默认值
    _deep_merge(config, 全局配置 ~/.codemate/config.yaml)
    _deep_merge(config, 项目配置 ./.codemate/config.yaml)
    for env_var in ENV_MAP: config[key] = os.environ[env_var]  # 仅顶层
    if args.model: config["model"] = args.model  # CLI 最高优
    return config
```

`_deep_merge`: 递归合并 dict，列表和标量直接覆盖。环境变量只覆盖顶层 key。

---

## 4. PRODUCTION_ROADMAP.md 结构

```
## 分发方式
  PyPI / Docker GHCR / Homebrew (规划中)

## 运行环境
  本地: Python 3.12+ / pip install
  容器: docker run / docker compose
  CI: GitHub Actions 嵌入 Agent

## CI/CD 流水线 (已落地)
  矩阵: 3 OS × 2 Python
  质量门: ruff + mypy + bandit + pytest + Codecov

## 安全体系
  命令: shell=False + shlex + 正则词边界黑名单 + cwd 沙箱
  路径: Path.relative_to() + 敏感文件拦截
  信息: API key/JWT/私钥脱敏 + 环境清理 + 快照隔离

## 质量保障
  79 测试 (73 单元 + 6 集成), 目标 85%+
  ruff 零容忍 + mypy 严格模式
  P0 安全问题全部修复

## 可观测性
  TelemetryService: token 用量统计
  --verbose: 完整 API 调用链路
  日志: DEBUG/INFO/WARNING/ERROR 分级

## 版本规划
  v0.1: 核心 Agent + 5 工具
  v0.2: 协议重构 + 流式 + MCP + 记忆
  v1.0: 安全审计通过 + CI/CD 全通 + PyPI 首发

## 发布检查清单 (v1.0 Gate)
  - [ ] P0 安全问题全部修复并回归
  - [ ] 文档与实现一致
  - [ ] 3 OS 手工冒烟测试
  - [ ] Docker 镜像构建 + GHCR 推送
  - [ ] CHANGELOG.md 更新
```

---

## 5. 面试追问应对

| 追问 | 核心话术 |
|------|---------|
| CI 成本？ | GitHub 免费额度 2000min/月，uv 缓存命中 90%+，第二次构建 45s |
| 人工审批？ | Maintainer 确认 CHANGELOG 更新 + bandit 无 High/Critical |
| 测试不触发计费？ | 集成测试全 Mock，CI 不注入真实 API Key |
| 配置升级迁移？ | `codemate migrate` 命令 + CHANGELOG BREAKING CHANGE |
| 为什么 Homebrew？ | macOS 开发者第一入口，Formula 指向 GitHub Release tarball |
