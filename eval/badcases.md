# Bad Case 记录与修复日志

本文件记录在真实开源仓库运行体检时暴露出的误判、漏判与工程边界问题，以及对应的根因分析、修复方式与回归验证结果。

---

## BC-01：仅引入 JaCoCo 插件被误判为「有覆盖率门槛」（C3 误报）

- **发现仓库**：`spring-projects/spring-petclinic`（`6b2ad3e`）
- **现象**：C3（覆盖率是否有门槛）初版被脚本判为 `pass`，证据指向 `build.gradle:3`（`id 'jacoco'`）与 `pom.xml:31`（`<jacoco.version>0.8.16</jacoco.version>`）。
- **原因**：初版正则直接匹配了 `jacoco` 关键字，但引入 JaCoCo 插件仅代表能生成覆盖率报告，并不代表配置了强制门槛（`violationRules` / `jacocoTestCoverageVerification` / `<minimum>`）。
- **修复**：收紧 `scripts/collect.py` 中 C3 的匹配正则，移除泛化的 `jacoco` / `codecov` 词条，改为精确匹配真实阈值声明（`coverageThreshold`、`fail_under`、`--cov-fail-under`、`thresholds:`、`violationRules`、`jacocoTestCoverageVerification`、`<minimum>0.x`、`target: XX%`）。
- **验证**：重跑 `spring-petclinic` 后 C3 修正为 `fail`；`modelcontextprotocol/python-sdk`（`pyproject.toml:318` 有 `fail_under = 100`）仍准确判为 `pass`；已加入 `tests/test_pipeline.py` 回归测试。

---

## BC-02：pnpm v10 单包仓库的 `pnpm-workspace.yaml` 被误判为多模块仓库（A6 误报）

- **发现仓库**：`pmndrs/zustand`（`5d66d53`）
- **现象**：单包前端库 `zustand` 被识别为多模块仓库，导致 A6（多模块分目录说明）从应得的 `na` 误判为 `fail`。
- **原因**：pnpm v10 起允许在单包仓库中使用 `pnpm-workspace.yaml` 仅声明 `allowBuilds:` 等安全策略而不定义 `packages:` 工作区列表；初版 `detect_multimodule` 只判断了文件存在，未检查文件内容。
- **修复**：修改 `scripts/detectors.py` 中 `detect_multimodule`，仅当 `pnpm-workspace.yaml` 内实际包含 `packages:` 键时才计为多模块信号。
- **验证**：重跑 `pmndrs/zustand` 后 A6 修正为 `na`；真实多模块仓库 `elunez/eladmin`（`pom.xml:10` 有 `<modules>`）仍准确识别为多模块；已加入 `tests/test_pipeline.py` 回归测试。

---

## BC-03：内嵌在 `package.json` 或 `.pre-commit-config.yaml` 中的格式化工具被漏判（B5 漏报）

- **发现仓库**：`pmndrs/zustand`（`5d66d53`）、`modelcontextprotocol/python-sdk`（`77001c9`）
- **现象**：两个仓库实际上均配置了严格代码格式化（`zustand` 在 `package.json:92` 配置了 `"prettier": {...}`，`mcp-python-sdk` 在 `.pre-commit-config.yaml:31` 配置了 `id: ruff-format` 与 `prettier`），但初版 B5 均误判为 `fail`。
- **原因**：初版格式化器检测仅扫描独立配置文件（如 `.prettierrc*`）及 `pyproject.toml` 中的 `[tool.ruff.format]`，忽略了前端常见的 `package.json` 内联 `"prettier"` 字段和 Python 生态常见的 `.pre-commit-config.yaml` 钩子声明。
- **修复**：扩展 `scripts/collect.py` 的 B5 检测规则，增加对 `package.json` 内 `"prettier":` 键以及 `.pre-commit-config.yaml` 中 `ruff-format` / `mirrors-prettier` / `black` 钩子的识别。
- **验证**：重跑后 `zustand` 与 `mcp-python-sdk` 的 B5 均准确判为 `pass`，证据精确定位到对应配置行号；已加入 `tests/test_pipeline.py` 回归测试。

---

## BC-04：脚本类文件统计证据使用拼接描述导致无法做严格原文校对

- **发现阶段**：阶段 2 集成 `validate.py` 期间
- **现象**：初版 `detectors.py` 为 B1（测试占比）和 D4（超大文件占比）生成的 `evidence.quote` 是人工拼接的中文摘要（如 `"共 684 行"`），不是源码文件中的真实文本，导致 `validate.py` 无法用统一规则做 100% 原文匹配。
- **原因**：把统计说明写进了 `quote` 字段，混淆了“原文引用（`quote`）”与“检查说明（`note`）”的职责边界。
- **修复**：改造 `collect.py` 与 `detectors.py`，B1 和 D4 的 `quote` 改为引用目标文件的真实首条非空代码行，行数与比例统一放入 `note` 字段。
- **验证**：`validate.py` 无需为任何检查项开白名单豁免，全部 154 条代码行证据通过同一套严格原文校对逻辑。

---

## BC-05：`.agents/skills/` 技能目录易与项目说明文件（A1）混淆

- **发现阶段**：阶段 1 在本仓库自测期间
- **现象**：初版将整个 `.agents/` 目录视为 A1（项目说明文件）命中条件，导致一个仅存放了 `.agents/skills/<name>/SKILL.md` 但缺少根目录 `AGENTS.md` 的仓库会误通过 A1。
- **原因**：未区分“项目级说明/规则”（A1）与“可复用技能包”（F1）。
- **修复**：A1 仅匹配 `.agents/AGENTS.md` 和 `.agents/rules/`，将 `.agents/skills/` 严格归入 F1 检测。
- **验证**：验证缺少根目录 `AGENTS.md` 但含 `.agents/skills/` 的仓库时，A1 为 `fail`、F1 为 `pass`，语义清晰无串扰。
