# AGENTS.md（pallets/flask 草稿）

> 基于提交 `49943b5` 自动生成的初始草稿。凡标有「待补充」之处需由维护者核实填写。

## 1. 项目简介
- 仓库名称：`pallets/flask`，主要语言：Python(95%)、Shell(3%)、SQL(3%) <!-- 来源：仓库静态文件统计 -->
- 详细背景与业务目标请先阅读 `README.md` <!-- 来源：README.md:1 -->

## 2. 目录地图
- `.devcontainer/`：职责待补充 <!-- 来源：目录树 -->
- `.github/`：职责待补充 <!-- 来源：目录树 -->
- `docs/`：职责待补充 <!-- 来源：目录树 -->
- `examples/`：职责待补充 <!-- 来源：目录树 -->
- `src/`：职责待补充 <!-- 来源：目录树 -->
- `tests/`：职责待补充 <!-- 来源：目录树 -->

## 3. 构建、测试与检查命令
- `pytest` <!-- 来源：pyproject.toml 的 tool.pytest -->
- `ruff check .` <!-- 来源：pyproject.toml 的 tool.ruff -->
- `mypy .` <!-- 来源：pyproject.toml 的 tool.mypy -->

## 4. 代码约定与工具配置
- 静态/类型检查配置：`pyproject.toml` <!-- 来源：pyproject.toml:126 -->
- 代码格式化配置：`.editorconfig`、`.pre-commit-config.yaml` <!-- 来源：.editorconfig:1 -->
- 提交信息与分支规范：待补充

## 5. 不要随意修改的区域
- 依赖锁文件（如 `uv.lock`）：除非明确变更依赖，否则勿手改 <!-- 来源：uv.lock:1 -->
- 不可修改的迁移脚本、生产配置或敏感目录：待补充

## 6. 提交前检查清单
- 已配置本地预提交钩子 `.pre-commit-config.yaml`，提交前请确保通过 <!-- 来源：.pre-commit-config.yaml:1 -->
- 对齐 CI 流水线（`.github/workflows/lock.yaml`、`.github/workflows/pre-commit.yaml`）中的测试与静态检查步骤 <!-- 来源：.github/workflows/lock.yaml:1 -->
- 确认不提交本地密钥或 `.env` 文件 <!-- 来源：通用安全规范 -->
