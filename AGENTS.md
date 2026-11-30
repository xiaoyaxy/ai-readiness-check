# AGENTS.md

本项目是「项目AI就绪度体检」跨 Agent 通用技能与报告生成工具。

## 目录职责
- `.agents/skills/ai-readiness/SKILL.md`：通用技能入口（遵循 Agent Skills 开放标准，禁止写入特定 Agent 专属字段） <!-- 来源：.agents/skills/ai-readiness/SKILL.md:1 -->
- `.agents/skills/ai-readiness/references/rubric.md`：6 维度 34 项评分标准 <!-- 来源：.agents/skills/ai-readiness/references/rubric.md:1 -->
- `.agents/skills/ai-readiness/scripts/`：采集、校验、草稿生成、渲染脚本（仅允许使用 Python 3.9+ 标准库） <!-- 来源：.agents/skills/ai-readiness/scripts/collect.py:1 -->
- `.agents/skills/ai-readiness/assets/`：零外部依赖的单文件 HTML 模板 <!-- 来源：.agents/skills/ai-readiness/assets/report.html:1 -->
- `tests/`：标准库 `unittest` 测试套件 <!-- 来源：tests/test_pipeline.py:1 -->
- `reports/`：展示仓库的体检产物与汇总页 <!-- 来源：目录结构 -->
- `eval/`：工具评测结果与 Bad Case 记录 <!-- 来源：目录结构 -->
- `docs/`：案例说明文档 <!-- 来源：目录结构 -->

## 常用命令
- 运行全部测试：`python3 -m unittest discover -s tests -v` <!-- 来源：tests/test_pipeline.py:1 -->
- 运行单个测试类：`python3 -m unittest tests.test_pipeline.TestScoring -v` <!-- 来源：tests/test_pipeline.py:72 -->
- 采集仓库证据：`python3 .agents/skills/ai-readiness/scripts/collect.py <REPO> --out <OUT_DIR>` <!-- 来源：.agents/skills/ai-readiness/scripts/collect.py:1 -->
- 校验评估与草稿：`python3 .agents/skills/ai-readiness/scripts/validate.py --repo <REPO> --evidence <E> --assessment <A> --draft <D>` <!-- 来源：.agents/skills/ai-readiness/scripts/validate.py:1 -->
- 渲染报告与汇总页：`python3 .agents/skills/ai-readiness/scripts/render.py --out <OUT_DIR> --slug <SLUG>` <!-- 来源：.agents/skills/ai-readiness/scripts/render.py:1 -->

## 约定与禁区
- 脚本仅使用 Python 3 标准库并兼容 Python 3.9+，不引入第三方依赖。 <!-- 来源：.agents/skills/ai-readiness/SKILL.md:15 -->
- 报告 HTML 必须为单文件，所有样式与脚本内联，不引用外部 CDN 或字体。 <!-- 来源：.agents/skills/ai-readiness/assets/report.html:1 -->
- 绝不运行被体检目标仓库中的任何代码、测试或安装脚本，绝不修改目标仓库。 <!-- 来源：.agents/skills/ai-readiness/SKILL.md:21 -->
- 仓库与公开报告中禁止写入个人联系方式、本机用户名路径或任何雇主内部信息。 <!-- 来源：.agents/skills/ai-readiness/SKILL.md:24 -->

## 提交前检查
- 修改脚本或模板后，必须运行 `python3 -m unittest discover -s tests -v` 并全部通过。 <!-- 来源：tests/test_pipeline.py:1 -->
