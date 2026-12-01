# AGENTS.md（pmndrs/zustand 草稿）

> 基于提交 `5d66d53` 自动生成的初始草稿。凡标有「待补充」之处需由维护者核实填写。

## 1. 项目简介
- 仓库名称：`pmndrs/zustand`，主要语言：TypeScript(56%)、JavaScript(44%) <!-- 来源：仓库静态文件统计 -->
- 详细背景与业务目标请先阅读 `README.md` <!-- 来源：README.md:1 -->

## 2. 目录地图
- `.github/`：职责待补充 <!-- 来源：目录树 -->
- `docs/`：职责待补充 <!-- 来源：目录树 -->
- `examples/`：职责待补充 <!-- 来源：目录树 -->
- `src/`：职责待补充 <!-- 来源：目录树 -->
- `tests/`：职责待补充 <!-- 来源：目录树 -->

## 3. 构建、测试与检查命令
- `npm run prebuild`（实际执行 `shx rm -rf dist`） <!-- 来源：package.json 的 scripts.prebuild -->
- `npm run build`（实际执行 `pnpm run prebuild && pnpm run "/^build:.*/" && pnpm run postbuild`） <!-- 来源：package.json 的 scripts.build -->
- `npm run build-watch`（实际执行 `pnpm run "/^build:.*/" --watch`） <!-- 来源：package.json 的 scripts.build-watch -->
- `npm run build:base`（实际执行 `rollup -c`） <!-- 来源：package.json 的 scripts.build:base -->
- `npm run build:vanilla`（实际执行 `rollup -c --config-vanilla`） <!-- 来源：package.json 的 scripts.build:vanilla -->
- `npm run build:react`（实际执行 `rollup -c --config-react`） <!-- 来源：package.json 的 scripts.build:react -->
- `npm run build:middleware`（实际执行 `rollup -c --config-middleware`） <!-- 来源：package.json 的 scripts.build:middleware -->
- `npm run build:middleware:immer`（实际执行 `rollup -c --config-middleware_immer`） <!-- 来源：package.json 的 scripts.build:middleware:immer -->

## 4. 代码约定与工具配置
- 静态/类型检查配置：`eslint.config.mjs`、`examples/demo/eslint.config.js`、`tsconfig.json` <!-- 来源：eslint.config.mjs:1 -->
- 代码格式化配置：`package.json` <!-- 来源：package.json:92 -->
- 贡献与提交规范见 `CONTRIBUTING.md` <!-- 来源：CONTRIBUTING.md:1 -->

## 5. 不要随意修改的区域
- 依赖锁文件（如 `pnpm-lock.yaml`）：除非明确变更依赖，否则勿手改 <!-- 来源：pnpm-lock.yaml:1 -->
- 疑似生成代码或第三方目录（如 `docs/reference/migrations/migrating-to-v4.md`）：修改前先确认生成方式 <!-- 来源：仓库文件扫描 -->
- 不可修改的迁移脚本、生产配置或敏感目录：待补充

## 6. 提交前检查清单
- 对齐 CI 流水线（`.github/workflows/compressed-size.yml`、`.github/workflows/docs.yml`）中的测试与静态检查步骤 <!-- 来源：.github/workflows/compressed-size.yml:1 -->
- 确认不提交本地密钥或 `.env` 文件 <!-- 来源：通用安全规范 -->
