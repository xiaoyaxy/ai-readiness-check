#!/usr/bin/env python3
"""Generate a strictly traceable drafts/AGENTS.md (or supplement advice if A1 passes).

Every bullet cites a concrete repository source via HTML comment or writes '待补充'.
Commands are extracted exclusively from evidence.json['found']['commands'].
Output is strictly capped at 150 lines.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence


def format_commands(commands: Dict[str, Any]) -> List[str]:
    lines: List[str] = []
    if not commands:
        return ["- 构建与测试命令：待补充（仓库根目录未识别到标准构建脚本配置）"]

    pkg = commands.get("package.json")
    if isinstance(pkg, dict):
        for k, v in list(pkg.items())[:8]:
            lines.append(f"- `npm run {k}`（实际执行 `{v}`） <!-- 来源：package.json 的 scripts.{k} -->")

    for mk in ("Makefile", "GNUmakefile", "makefile"):
        targets = commands.get(mk)
        if isinstance(targets, list):
            for t in targets[:6]:
                lines.append(f"- `make {t}` <!-- 来源：{mk} 目标 {t} -->")

    for jf in ("Justfile", "justfile"):
        recipes = commands.get(jf)
        if isinstance(recipes, list):
            for r in recipes[:6]:
                lines.append(f"- `just {r}` <!-- 来源：{jf} 命令 {r} -->")

    py = commands.get("pyproject.toml")
    if isinstance(py, dict):
        tools = py.get("tools", [])
        if "pytest" in tools:
            lines.append("- `pytest` <!-- 来源：pyproject.toml 的 tool.pytest -->")
        if "ruff" in tools:
            lines.append("- `ruff check .` <!-- 来源：pyproject.toml 的 tool.ruff -->")
        if "mypy" in tools:
            lines.append("- `mypy .` <!-- 来源：pyproject.toml 的 tool.mypy -->")

    if isinstance(commands.get("pom.xml"), list):
        has_mvnw = "./mvnw" in commands["pom.xml"]
        prefix = "./mvnw" if has_mvnw else "mvn"
        lines.append(f"- `{prefix} test` <!-- 来源：pom.xml -->")
        lines.append(f"- `{prefix} verify` <!-- 来源：pom.xml -->")

    for gr in ("build.gradle", "build.gradle.kts"):
        if isinstance(commands.get(gr), list):
            lines.append(f"- `./gradlew test` <!-- 来源：{gr} -->")
            lines.append(f"- `./gradlew check` <!-- 来源：{gr} -->")

    if isinstance(commands.get("Cargo.toml"), list):
        lines.append("- `cargo test` <!-- 来源：Cargo.toml -->")
        lines.append("- `cargo clippy` <!-- 来源：Cargo.toml -->")

    if isinstance(commands.get("go.mod"), list):
        lines.append("- `go test ./...` <!-- 来源：go.mod -->")
        lines.append("- `go vet ./...` <!-- 来源：go.mod -->")

    return lines[:12] if lines else ["- 构建与测试命令：待补充"]


def extract_top_dirs(tree_text: str) -> List[str]:
    dirs: List[str] = []
    for line in tree_text.splitlines()[1:]:
        if line.startswith(("├── ", "└── ")) and line.endswith("/"):
            name = line[4:].strip()
            dirs.append(name)
    return dirs[:10]


def generate_new_draft(evidence: Dict[str, Any]) -> str:
    repo = evidence.get("repo", {})
    stats = evidence.get("stats", {})
    found = evidence.get("found", {})
    name = repo.get("name", "本项目")
    commit = str(repo.get("commit", "unknown"))[:7]

    langs = stats.get("languages", {})
    lang_str = "、".join(f"{k}({int(round(v * 100))}%)" for k, v in list(langs.items())[:3]) if langs else "待补充"

    out: List[str] = [
        f"# AGENTS.md（{name} 草稿）",
        "",
        f"> 基于提交 `{commit}` 自动生成的初始草稿。凡标有「待补充」之处需由维护者核实填写。",
        "",
        "## 1. 项目简介",
        f"- 仓库名称：`{name}`，主要语言：{lang_str} <!-- 来源：仓库静态文件统计 -->",
    ]
    if found.get("readmes"):
        rpath = found["readmes"][0]["path"]
        out.append(f"- 详细背景与业务目标请先阅读 `{rpath}` <!-- 来源：{rpath}:1 -->")
    else:
        out.append("- 项目业务目标与核心入口：待补充")

    out.extend(["", "## 2. 目录地图"])
    top_dirs = extract_top_dirs(evidence.get("tree", ""))
    if top_dirs:
        for d in top_dirs[:8]:
            out.append(f"- `{d}`：职责待补充 <!-- 来源：目录树 -->")
    else:
        out.append("- 主要目录与模块职责：待补充")

    out.extend(["", "## 3. 构建、测试与检查命令"])
    out.extend(format_commands(found.get("commands", {})))

    out.extend(["", "## 4. 代码约定与工具配置"])
    if found.get("static_analysis"):
        paths = "、".join(f"`{x['path']}`" for x in found["static_analysis"][:3])
        out.append(f"- 静态/类型检查配置：{paths} <!-- 来源：{found['static_analysis'][0]['path']}:{found['static_analysis'][0]['line']} -->")
    else:
        out.append("- 静态检查与类型约束：待补充")
    if found.get("formatters"):
        paths = "、".join(f"`{x['path']}`" for x in found["formatters"][:3])
        out.append(f"- 代码格式化配置：{paths} <!-- 来源：{found['formatters'][0]['path']}:{found['formatters'][0]['line']} -->")
    else:
        out.append("- 代码格式风格约定：待补充")
    if found.get("contributing_docs"):
        cpath = found["contributing_docs"][0]["path"]
        out.append(f"- 贡献与提交规范见 `{cpath}` <!-- 来源：{cpath}:1 -->")
    else:
        out.append("- 提交信息与分支规范：待补充")

    out.extend(["", "## 5. 不要随意修改的区域"])
    if found.get("lockfiles"):
        lpath = found["lockfiles"][0]["path"]
        out.append(f"- 依赖锁文件（如 `{lpath}`）：除非明确变更依赖，否则勿手改 <!-- 来源：{lpath}:1 -->")
    if found.get("generated_or_vendor_signals"):
        gpath = found["generated_or_vendor_signals"][0]
        out.append(f"- 疑似生成代码或第三方目录（如 `{gpath}`）：修改前先确认生成方式 <!-- 来源：仓库文件扫描 -->")
    out.append("- 不可修改的迁移脚本、生产配置或敏感目录：待补充")

    out.extend(["", "## 6. 提交前检查清单"])
    if found.get("local_hooks"):
        h = found["local_hooks"][0]
        out.append(f"- 已配置本地预提交钩子 `{h['path']}`，提交前请确保通过 <!-- 来源：{h['path']}:{h['line']} -->")
    if found.get("ci"):
        ci_list = "、".join(f"`{x['path']}`" for x in found["ci"][:2])
        out.append(f"- 对齐 CI 流水线（{ci_list}）中的测试与静态检查步骤 <!-- 来源：{found['ci'][0]['path']}:1 -->")
    if not found.get("local_hooks") and not found.get("ci"):
        out.append("- 提交前必跑的验证命令：待补充")
    out.append("- 确认不提交本地密钥或 `.env` 文件 <!-- 来源：通用安全规范 -->")

    return "\n".join(out[:148]) + "\n"


def generate_supplement_advice(evidence: Dict[str, Any], assessment: Dict[str, Any]) -> str:
    repo = evidence.get("repo", {})
    found = evidence.get("found", {})
    name = repo.get("name", "本项目")
    commit = str(repo.get("commit", "unknown"))[:7]
    ai_docs = found.get("agent_instructions", [])
    existing = "、".join(f"`{x['path']}`" for x in ai_docs[:4]) or "已有说明文件"

    checks_by_id = {c["id"]: c for c in assessment.get("checks", []) if isinstance(c, dict) and "id" in c}
    out: List[str] = [
        f"# 现有智能体说明文件补充建议（{name}）",
        "",
        f"> 仓库在提交 `{commit}` 下已存在说明文件（{existing}），因此不覆盖生成新文件，仅列出可补充项。",
        "",
        "## 1. 已有说明文件",
    ]
    for doc in ai_docs[:5]:
        out.append(f"- `{doc['path']}`（{doc.get('lines', 0)} 行） <!-- 来源：{doc['path']}:{doc.get('line', 1)} -->")

    out.extend(["", "## 2. 建议补充的内容"])
    gap_ids = ("A2", "A3", "A4", "A5", "A6", "B2", "B3", "E3")
    added = 0
    for cid in gap_ids:
        ch = checks_by_id.get(cid)
        if ch and ch.get("status") in ("fail", "partial"):
            out.append(f"- [{cid}] {ch.get('note', '建议补充对应说明')} <!-- 来源：本次体检检查项 {cid} -->")
            added += 1
    if added == 0:
        out.append("- 核心说明与验证命令相关检查项均已通过，暂无迫切补充项 <!-- 来源：本次体检维度 A/B/E -->")

    out.extend(["", "## 3. 仓库内可核对的现有命令"])
    out.extend(format_commands(found.get("commands", {})))
    return "\n".join(out[:148]) + "\n"


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Generate a traceable drafts/AGENTS.md scaffold.")
    parser.add_argument("--evidence", required=True, help="Path to evidence.json.")
    parser.add_argument("--assessment", required=True, help="Path to assessment.json.")
    parser.add_argument("--output", default=None, help="Output path (default: <evidence_dir>/drafts/AGENTS.md).")
    args = parser.parse_args(argv)

    ev_path = Path(args.evidence).expanduser().resolve()
    as_path = Path(args.assessment).expanduser().resolve()
    evidence = json.loads(ev_path.read_text(encoding="utf-8"))
    assessment = json.loads(as_path.read_text(encoding="utf-8"))

    checks_by_id = {c["id"]: c for c in assessment.get("checks", []) if isinstance(c, dict) and "id" in c}
    a1_pass = checks_by_id.get("A1", {}).get("status") == "pass"

    content = generate_supplement_advice(evidence, assessment) if a1_pass else generate_new_draft(evidence)
    out_path = Path(args.output).expanduser().resolve() if args.output else ev_path.parent / "drafts" / "AGENTS.md"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(content, encoding="utf-8")

    print(
        json.dumps(
            {
                "draft_path": str(out_path),
                "mode": "supplement" if a1_pass else "new_draft",
                "lines": len(content.splitlines()),
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
