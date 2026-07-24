# CodeMate 生产落地路线图

## 分发方式
- PyPI: `pip install codemate`
- Docker: `docker pull ghcr.io/wanzhiwei5/codemate`
- Homebrew: `brew install codemate`（规划 v1.0+）

## 运行环境
- 本地终端: Python 3.12+, `pip/uv install`
- 容器化: `docker run` / `docker compose`，一行启动
- CI/CD Runner: GitHub Actions 中嵌入 Agent

## CI/CD 流水线 (已落地)
- 矩阵构建: 3 OS × 2 Python (ubuntu/macos/windows + 3.12/3.13)
- 质量门: ruff lint + mypy 类型检查 + bandit 安全扫描 + pytest 79 tests
- 覆盖率上报 Codecov
- Release: tag push → CI 全通 → 人工审批 → PyPI + GHCR

## 安全体系
- 命令执行: `shell=False` + `shlex` + 正则词边界黑名单 + cwd 沙箱 + timeout 上限
- 路径安全: `Path.relative_to()` 防穿越 + 12 种敏感文件模式拦截
- 信息保护: JWT/私钥/API key 输出脱敏 + 环境变量关键字清理 + 快照路径隔离
- 记忆安全: 持久化数据不上传，仅本地 `.codemate/` 存储

## 质量保障
- 79 个测试 (73 单元 + 6 集成)
- 代码覆盖率目标: 85%+
- ruff 零容忍 + mypy 严格模式
- 安全审计: P0 全部修复，P1/P2 持续跟进

## 可观测性
- TelemetryService: token 用量 + 工具调用次数统计
- `--verbose` 模式: 完整 API 调用链路输出
- 日志分级: DEBUG / INFO / WARNING / ERROR

## 扩展生态 (部分已落地)
- MCP 协议: stdio transport 已完成
- 记忆系统: SQLite + embedding 向量检索，`CODEMENT_EMBEDDINGS=1` 启用
- 多模型: DeepSeek / OpenAI / Ollama 已支持

## 版本规划
- v0.1: 核心 Agent Loop + 5 工具
- v0.2: 协议导向重构 + 流式输出 + MCP + 跨会话记忆
- v1.0: 安全审计通过 + CI/CD 全通 + PyPI 首发
- v1.x: SSE MCP + Homebrew Formula + 更多模型 Provider

## 发布前检查清单 (v1.0 Gate)
- [ ] P0 安全问题全部修复并回归测试
- [ ] 文档 (README + CLI --help) 与当前实现完全一致
- [ ] 3 OS (Linux/macOS/Windows) 手工冒烟测试通过
- [ ] Docker 镜像构建成功并推送 GHCR
- [ ] CHANGELOG.md 更新 Release Notes
- [ ] PyPI API Token 有效，权限未过期
