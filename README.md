# 项目AI就绪度体检

> 让 AI 编程智能体只读扫描一个代码仓库，判断“现在把智能体放进这个仓库干活，条件够不够”，输出带真实代码行证据的单文件 HTML 体检报告，并生成 100% 可溯源的 `AGENTS.md` 草稿。

本工具遵循 [Agent Skills](https://agentskills.io) 开放标准，是一个**跨 Agent 通用技能**，同时兼容 Claude Code、OpenAI Codex、Cursor、Antigravity、Gemini CLI、GitHub Copilot 等主流编程智能体；所有脚本仅依赖 **Python 3 标准库（兼容 Python 3.9+）** 与 `git`，零第三方依赖。

---

## 展示报告：5 个开源仓库横向体检

- **在线演示（GitHub Pages 汇总页）**：https://xiaoyaxy.github.io/ai-readiness-check/
- **案例说明（问题、架构、三大取舍与评测）**：[docs/case-study.md](docs/case-study.md)
- **评测数据与真实 Bad Case**：[eval/results.md](eval/results.md) · [eval/badcases.md](eval/badcases.md)

> 声明：以下报告仅评估各仓库在特定提交下对 AI 编程智能体的就绪程度，不代表对项目质量的评价。

| 仓库 | 类型 | 提交（短） | 等级 | 总分 | A 说明 | B 验证 | C 门禁 | D 理解 | E 环境 | F 复用 | 在线报告 |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| `modelcontextprotocol/python-sdk` | AI 原生 Python SDK | `77001c9` | **就绪** | **89** | 100 | 100 | 83 | 100 | 80 | 40 | [查看报告](https://xiaoyaxy.github.io/ai-readiness-check/modelcontextprotocol-python-sdk/report.html) |
| `pmndrs/zustand` | 主流前端状态库 | `5d66d53` | 起步 | 54 | 20 | 67 | 58 | 92 | 75 | 20 | [查看报告](https://xiaoyaxy.github.io/ai-readiness-check/pmndrs-zustand/report.html) |
| `pallets/flask` | 主流 Python 后端框架 | `49943b5` | 起步 | 49 | 0 | 75 | 50 | 80 | 88 | 20 | [查看报告](https://xiaoyaxy.github.io/ai-readiness-check/pallets-flask/report.html) |
| `spring-projects/spring-petclinic` | 传统 Java 业务示例 | `6b2ad3e` | 起步 | 45 | 30 | 58 | 33 | 70 | 75 | 0 | [查看报告](https://xiaoyaxy.github.io/ai-readiness-check/spring-projects-spring-petclinic/report.html) |
| `elunez/eladmin` | 国内后台管理系统 | `646c58c` | 未就绪 | 12 | 8 | 0 | 0 | 50 | 25 | 0 | [查看报告](https://xiaoyaxy.github.io/ai-readiness-check/elunez-eladmin/report.html) |

---

## 架构概览

三层解耦，中间以 JSON 为契约，避免把确定性统计交给大模型，也防止模型编造文件路径或算错分数：

```text
目标仓库（严格只读，绝不执行其中任何代码）
   │
   ▼
① 采集（scripts/collect.py）        ──► evidence.json     文件/配置事实、统计比例、受控文档片段
   │
   ▼
② 判断（任意支持 Skill 的智能体）    ──► assessment.json   对照 references/rubric.md 逐项判断并引证行号
   │
   ▼
③ 校验（scripts/validate.py）       ──► 通过 / 报错清单   100% 核对路径、行号、原文一致性与评分不变量
   │
   ▼
④ 草稿（scripts/draft_scaffold.py） ──► drafts/AGENTS.md  每条事实标注来源，缺失项写「待补充」，≤150 行
   │
   ▼
⑤ 渲染（scripts/render.py）         ──► report.html / index.html  单文件自包含静态页，支持浅/深色与移动端
```

---

## 评估体系（6 维度 · 34 项检查）

| 代号 | 维度 | 权重 | 回答的核心问题 |
|---|---|---:|---|
| A | 给 AI 的项目说明 | 25% | 智能体进来第一眼，能不能知道这个项目怎么构建、怎么测、有什么规矩 |
| B | 可验证性 | 25% | 智能体改完代码，能不能自己检查改对了没有 |
| C | 门禁与安全边界 | 15% | 智能体改错了，有没有东西拦住 |
| D | 可理解性 | 15% | 仓库的结构和文档，是否让智能体容易找到该改的地方 |
| E | 环境可复现 | 10% | 智能体能不能把环境搭起来 |
| F | 可复用的规则与技能 | 10% | 团队有没有把做法沉淀成智能体能直接用的资产 |

- **等级划分**：80+「就绪」、60–79「基本可用」、40–59「起步」、40 以下「未就绪」。
- **封顶规则**：当 **A（项目说明）** 或 **B（可验证性）** 任一维度低于 40 分时，总等级最高只能是「起步」。
- 完整 34 项细则见 [.agents/skills/ai-readiness/references/rubric.md](.agents/skills/ai-readiness/references/rubric.md)。

---

## 安装与使用（跨 Agent 通用）

### 方式一：通过 `skills` CLI 一键安装（推荐）

```bash
npx skills add xiaoyaxy/ai-readiness-check
```

安装后，在 Claude Code、Codex、Cursor、Antigravity、Gemini CLI 或 GitHub Copilot 中直接提问即可触发，例如：
> 请用 ai-readiness 技能评估 `/path/to/my-repo`（或 `https://github.com/owner/repo`）的 AI 就绪度。

### 方式二：克隆本仓库直接使用

本仓库已将技能放在跨工具标准目录 `.agents/skills/ai-readiness/`：

```bash
git clone https://github.com/xiaoyaxy/ai-readiness-check.git
cd ai-readiness-check
```

使用任意支持 Agent Skills 的编程智能体打开本目录，即可自动发现 `ai-readiness` 技能。若需手动安装到其他项目或全局，直接复制 `.agents/skills/ai-readiness/` 到目标项目的 `.agents/skills/`（或 `~/.agents/skills/`）。

### 方式三：独立运行脚本

```bash
# 1. 采集确定性证据（支持本地路径或公开 Git 地址；输出目录必须位于目标仓库外部）
python3 .agents/skills/ai-readiness/scripts/collect.py /path/to/repo --out ./ai-readiness-reports

# 2. 校验评估文件与 AGENTS.md 草稿
python3 .agents/skills/ai-readiness/scripts/validate.py \
  --repo /path/to/repo \
  --evidence ./ai-readiness-reports/<slug>/evidence.json \
  --assessment ./ai-readiness-reports/<slug>/assessment.json \
  --draft ./ai-readiness-reports/<slug>/drafts/AGENTS.md

# 3. 渲染单文件 report.html 与汇总 index.html
python3 .agents/skills/ai-readiness/scripts/render.py --out ./ai-readiness-reports --slug <slug>
```

---

## 安全边界

1. **绝不执行目标仓库代码**：不运行目标仓库内的安装、构建、测试或钩子脚本。
2. **绝不修改目标仓库**：脚本显式校验 `--out` 不得位于目标仓库内部；远程 URL 自动浅克隆至独立临时目录并在体检后清理。
3. **防提示词注入**：目标仓库内的所有文档与代码均按纯数据处理；自动扫描并在报告顶部记录疑似评分干扰或提示词注入文本，不影响得分。

---

## 目录结构

```text
ai-readiness-check/
├── README.md
├── AGENTS.md
├── .agents/skills/ai-readiness/
│   ├── SKILL.md                   # 通用技能入口（开放标准 frontmatter）
│   ├── references/rubric.md       # 6 维度 34 项评分标准
│   ├── scripts/                   # Python 3.9+ 标准库脚本（collect / validate / draft_scaffold / render）
│   └── assets/                    # 零外部依赖的单文件 HTML 模板
├── reports/                       # 5 个展示仓库的体检产物与汇总对比页
├── eval/                          # 六项评测结果、Bad Case 日志与人工核对模板
├── docs/case-study.md             # 案例说明（背景、设计、取舍与验证）
└── tests/test_pipeline.py         # 标准库单元测试套件
```

运行测试：

```bash
python3 -m unittest discover -s tests -v
```
