# AGENTS.md（spring-projects/spring-petclinic 草稿）

> 基于提交 `6b2ad3e` 自动生成的初始草稿。凡标有「待补充」之处需由维护者核实填写。

## 1. 项目简介
- 仓库名称：`spring-projects/spring-petclinic`，主要语言：Java(81%)、SQL(19%) <!-- 来源：仓库静态文件统计 -->
- 详细背景与业务目标请先阅读 `README.md` <!-- 来源：README.md:1 -->

## 2. 目录地图
- `.devcontainer/`：职责待补充 <!-- 来源：目录树 -->
- `.github/`：职责待补充 <!-- 来源：目录树 -->
- `.mvn/`：职责待补充 <!-- 来源：目录树 -->
- `gradle/`：职责待补充 <!-- 来源：目录树 -->
- `k8s/`：职责待补充 <!-- 来源：目录树 -->
- `src/`：职责待补充 <!-- 来源：目录树 -->

## 3. 构建、测试与检查命令
- `./mvnw test` <!-- 来源：pom.xml -->
- `./mvnw verify` <!-- 来源：pom.xml -->
- `./gradlew test` <!-- 来源：build.gradle -->
- `./gradlew check` <!-- 来源：build.gradle -->

## 4. 代码约定与工具配置
- 静态/类型检查配置：`src/checkstyle/nohttp-checkstyle-suppressions.xml`、`src/checkstyle/nohttp-checkstyle.xml`、`pom.xml` <!-- 来源：src/checkstyle/nohttp-checkstyle-suppressions.xml:1 -->
- 代码格式化配置：`.editorconfig`、`pom.xml` <!-- 来源：.editorconfig:1 -->
- 提交信息与分支规范：待补充

## 5. 不要随意修改的区域
- 不可修改的迁移脚本、生产配置或敏感目录：待补充

## 6. 提交前检查清单
- 对齐 CI 流水线（`.github/workflows/deploy-and-test-cluster.yml`、`.github/workflows/gradle-build.yml`）中的测试与静态检查步骤 <!-- 来源：.github/workflows/deploy-and-test-cluster.yml:1 -->
- 确认不提交本地密钥或 `.env` 文件 <!-- 来源：通用安全规范 -->
