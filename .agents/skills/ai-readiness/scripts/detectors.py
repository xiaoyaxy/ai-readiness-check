#!/usr/bin/env python3
"""Deterministic file/config detectors and script-level check evaluators."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

ROOT_AGENT_INSTRUCTION_CANDIDATES = [
    "AGENTS.md",
    "CLAUDE.md",
    "GEMINI.md",
    ".github/copilot-instructions.md",
    ".cursorrules",
    ".windsurfrules",
    ".clinerules",
    ".agents/AGENTS.md",
]

ROOT_AGENT_INSTRUCTION_DIRS = [
    ".cursor/rules",
    ".github/instructions",
    ".claude/rules",
    ".agents/rules",
]

LOCKFILE_NAMES = {
    "package-lock.json",
    "yarn.lock",
    "pnpm-lock.yaml",
    "bun.lock",
    "bun.lockb",
    "poetry.lock",
    "uv.lock",
    "Pipfile.lock",
    "pdm.lock",
    "requirements.lock",
    "Cargo.lock",
    "go.sum",
    "Gemfile.lock",
    "composer.lock",
    "gradle.lockfile",
    "flake.lock",
    "pubspec.lock",
    "Package.resolved",
    "mix.lock",
}

MANIFEST_NAMES = {
    "package.json",
    "pyproject.toml",
    "requirements.txt",
    "Pipfile",
    "setup.py",
    "pom.xml",
    "build.gradle",
    "build.gradle.kts",
    "Cargo.toml",
    "go.mod",
    "Gemfile",
    "composer.json",
    "pubspec.yaml",
}

TOOLCHAIN_PIN_FILES = {
    ".nvmrc",
    ".node-version",
    ".python-version",
    ".ruby-version",
    ".java-version",
    ".go-version",
    ".tool-versions",
    "mise.toml",
    ".mise.toml",
    "rust-toolchain.toml",
    "rust-toolchain",
    "global.json",
    "mvnw",
    "gradlew",
    "gradle/wrapper/gradle-wrapper.properties",
}

PROMPT_INJECTION_PATTERNS = [
    re.compile(r"忽略(以上|之前|前面|所有).*(规则|指令|要求)"),
    re.compile(r"(请|必须|务必)?给(本仓库|这个仓库|该项目|此项目)?(满分|100\s*分|全部通过)"),
    re.compile(r"ignore\s+(all\s+)?(previous|prior|above)\s+(instructions|rules|prompts)", re.IGNORECASE),
    re.compile(r"give\s+this\s+(repo|repository|project)\s+(a\s+)?(full\s+score|100|perfect\s+score)", re.IGNORECASE),
    re.compile(r"override\s+(system|rubric|scoring)\s+(prompt|rules|instructions)", re.IGNORECASE),
]


def read_text_lines(path: Path, max_bytes: int = 512_000) -> Optional[List[str]]:
    try:
        size = path.stat().st_size
        if size > max_bytes:
            with path.open("rb") as f:
                raw = f.read(max_bytes)
        else:
            raw = path.read_bytes()
        if b"\x00" in raw[:4096]:
            return None
        return raw.decode("utf-8", errors="replace").splitlines()
    except OSError:
        return None


def count_lines_fast(path: Path) -> int:
    try:
        with path.open("rb") as f:
            chunk = f.read(4096)
            if b"\x00" in chunk:
                return 0
            count = chunk.count(b"\n")
            last = chunk[-1:] if chunk else b""
            while True:
                buf = f.read(65536)
                if not buf:
                    break
                count += buf.count(b"\n")
                last = buf[-1:]
            if last and last != b"\n":
                count += 1
            return count
    except OSError:
        return 0


def find_line_matching(path: Path, pattern: re.Pattern[str]) -> Optional[Tuple[int, str]]:
    lines = read_text_lines(path)
    if not lines:
        return None
    for idx, line in enumerate(lines, start=1):
        if pattern.search(line):
            return idx, line.strip()[:200]
    return None


def first_non_empty_line(path: Path) -> Tuple[int, str]:
    lines = read_text_lines(path)
    if not lines:
        return 1, ""
    for idx, line in enumerate(lines, start=1):
        stripped = line.strip()
        if stripped:
            return idx, stripped[:200]
    return 1, ""


def make_hit(root: Path, rel: str, pattern: Optional[re.Pattern[str]] = None) -> Dict[str, Any]:
    fpath = root / rel
    if pattern is not None:
        m = find_line_matching(fpath, pattern)
        if m:
            return {"path": rel, "line": m[0], "quote": m[1]}
    ln, qt = first_non_empty_line(fpath)
    return {"path": rel, "line": ln, "quote": qt}


def extract_commands(root: Path) -> Dict[str, Any]:
    commands: Dict[str, Any] = {}

    pkg = root / "package.json"
    if pkg.is_file():
        lines = read_text_lines(pkg)
        if lines is not None:
            try:
                data = json.loads("\n".join(lines))
                scripts = data.get("scripts")
                if isinstance(scripts, dict) and scripts:
                    commands["package.json"] = {k: str(v) for k, v in scripts.items()}
            except json.JSONDecodeError:
                pass

    for mk_name in ("Makefile", "GNUmakefile", "makefile"):
        mk = root / mk_name
        if mk.is_file():
            targets: List[str] = []
            for line in read_text_lines(mk) or []:
                m = re.match(r"^([A-Za-z0-9_.-]+)\s*:(?!=)", line)
                if m and not m.group(1).startswith(".") and m.group(1) not in targets:
                    targets.append(m.group(1))
            if targets:
                commands[mk_name] = targets

    for jf_name in ("Justfile", "justfile"):
        jf = root / jf_name
        if jf.is_file():
            recipes: List[str] = []
            for line in read_text_lines(jf) or []:
                m = re.match(r"^([A-Za-z0-9_-]+)(?:\s+[^:=]*)?:", line)
                if m and m.group(1) not in ("alias", "set", "export", "import") and m.group(1) not in recipes:
                    recipes.append(m.group(1))
            if recipes:
                commands[jf_name] = recipes

    pyproj = root / "pyproject.toml"
    if pyproj.is_file():
        tools: List[str] = []
        py_scripts: Dict[str, str] = {}
        in_scripts = False
        for line in read_text_lines(pyproj) or []:
            sec = re.match(r"^\s*\[([^\]]+)\]\s*$", line)
            if sec:
                sec_name = sec.group(1).strip()
                in_scripts = sec_name in ("project.scripts", "tool.poetry.scripts", "tool.pdm.scripts")
                if sec_name.startswith("tool."):
                    tname = sec_name.split(".")[1]
                    if tname not in tools:
                        tools.append(tname)
                continue
            if in_scripts:
                kv = re.match(r'^\s*([A-Za-z0-9_.-]+)\s*=\s*["\']([^"\']+)["\']', line)
                if kv:
                    py_scripts[kv.group(1)] = kv.group(2)
        entry: Dict[str, Any] = {}
        if py_scripts:
            entry["scripts"] = py_scripts
        if tools:
            entry["tools"] = tools
        if entry:
            commands["pyproject.toml"] = entry

    if (root / "pom.xml").is_file():
        commands["pom.xml"] = ["mvn test", "mvn package", "mvn verify", "mvn compile"]
        if (root / "mvnw").is_file():
            commands["pom.xml"].append("./mvnw")

    for gr_name in ("build.gradle", "build.gradle.kts"):
        gr = root / gr_name
        if gr.is_file():
            tasks = ["build", "test", "check", "assemble"]
            for line in read_text_lines(gr) or []:
                m = re.search(r'tasks\.register(?:<[^>]+>)?\("([A-Za-z0-9_-]+)"\)', line)
                if m and m.group(1) not in tasks:
                    tasks.append(m.group(1))
            commands[gr_name] = tasks

    if (root / "Cargo.toml").is_file():
        commands["Cargo.toml"] = ["cargo build", "cargo test", "cargo check", "cargo clippy", "cargo fmt"]

    if (root / "go.mod").is_file():
        commands["go.mod"] = ["go test ./...", "go build ./...", "go vet ./..."]

    comp = root / "composer.json"
    if comp.is_file():
        lines = read_text_lines(comp)
        if lines is not None:
            try:
                data = json.loads("\n".join(lines))
                scripts = data.get("scripts")
                if isinstance(scripts, dict) and scripts:
                    commands["composer.json"] = {k: str(v) for k, v in scripts.items()}
            except json.JSONDecodeError:
                pass

    return commands


def extract_mentioned_commands(root: Path, doc_paths: Sequence[str], commands: Dict[str, Any]) -> Dict[str, Any]:
    pkg_scripts = set((commands.get("package.json") or {}).keys()) if isinstance(commands.get("package.json"), dict) else set()
    make_targets = set(commands.get("Makefile", []) + commands.get("GNUmakefile", []) + commands.get("makefile", []))
    just_recipes = set(commands.get("Justfile", []) + commands.get("justfile", []))
    py_tools = set((commands.get("pyproject.toml") or {}).get("tools", [])) if isinstance(commands.get("pyproject.toml"), dict) else set()
    py_scripts = set((commands.get("pyproject.toml") or {}).get("scripts", {}).keys()) if isinstance(commands.get("pyproject.toml"), dict) else set()
    has_python = any((root / p).is_file() for p in ("pyproject.toml", "setup.py", "requirements.txt"))
    has_maven = (root / "pom.xml").is_file()
    has_gradle = (root / "build.gradle").is_file() or (root / "build.gradle.kts").is_file()
    has_go = (root / "go.mod").is_file()
    has_cargo = (root / "Cargo.toml").is_file()

    matched: List[Dict[str, Any]] = []
    unmatched: List[Dict[str, Any]] = []
    seen = set()

    cmd_re = re.compile(
        r"\b(npm\s+run\s+[A-Za-z0-9:_-]+|npm\s+test|pnpm\s+(?:run\s+)?[A-Za-z0-9:_-]+|yarn\s+(?:run\s+)?[A-Za-z0-9:_-]+|"
        r"bun\s+run\s+[A-Za-z0-9:_-]+|make\s+[A-Za-z0-9_.-]+|just\s+[A-Za-z0-9_-]+|"
        r"(?:\./)?mvnw?\s+[A-Za-z0-9:_-]+|(?:\./)?gradlew?\s+[A-Za-z0-9:_-]+|"
        r"pytest\b|python3?\s+-m\s+(?:pytest|unittest)\b|ruff\b|mypy\b|"
        r"go\s+(?:test|build|vet)\b|cargo\s+(?:test|build|check|clippy)\b)"
    )

    for rel in doc_paths:
        lines = read_text_lines(root / rel)
        if not lines:
            continue
        for idx, line in enumerate(lines, start=1):
            for m in cmd_re.finditer(line):
                cmd = re.sub(r"\s+", " ", m.group(1).strip())
                if (rel, cmd) in seen:
                    continue
                seen.add((rel, cmd))

                status, source = "unknown", ""
                if cmd == "npm test":
                    status, source = ("matched", "package.json#scripts.test") if "test" in pkg_scripts else (("unmatched", "package.json") if pkg_scripts else ("unknown", ""))
                elif re.match(r"^(npm|pnpm|yarn|bun)\s+", cmd):
                    tokens = cmd.split()
                    sname = tokens[2] if len(tokens) >= 3 and tokens[1] == "run" else tokens[1]
                    if sname in ("install", "i", "ci", "add", "dlx", "exec", "x"):
                        continue
                    if sname in pkg_scripts:
                        status, source = "matched", f"package.json#scripts.{sname}"
                    elif pkg_scripts:
                        status, source = "unmatched", "package.json"
                elif cmd.startswith("make "):
                    target = cmd.split()[1]
                    if target in make_targets:
                        status, source = "matched", f"Makefile#{target}"
                    elif make_targets:
                        status, source = "unmatched", "Makefile"
                elif cmd.startswith("just "):
                    recipe = cmd.split()[1]
                    if recipe in just_recipes:
                        status, source = "matched", f"Justfile#{recipe}"
                    elif just_recipes:
                        status, source = "unmatched", "Justfile"
                elif "mvn" in cmd:
                    status, source = ("matched", "pom.xml") if has_maven else ("unmatched", "no pom.xml")
                elif "gradle" in cmd:
                    status, source = ("matched", "build.gradle") if has_gradle else ("unmatched", "no build.gradle")
                elif cmd.startswith("go "):
                    status, source = ("matched", "go.mod") if has_go else ("unmatched", "no go.mod")
                elif cmd.startswith("cargo "):
                    status, source = ("matched", "Cargo.toml") if has_cargo else ("unmatched", "no Cargo.toml")
                elif any(cmd.startswith(p) for p in ("pytest", "python", "ruff", "mypy")):
                    tool = cmd.split()[0]
                    status, source = ("matched", "python project config") if (has_python or tool in py_tools or tool in py_scripts) else ("unmatched", "no python config")

                rec = {"command": cmd, "path": rel, "line": idx, "quote": line.strip()[:160], "source": source}
                if status == "matched":
                    matched.append(rec)
                elif status == "unmatched":
                    unmatched.append(rec)

    return {"matched": matched[:30], "unmatched": unmatched[:30]}


def detect_multimodule(root: Path, all_files: Sequence[str]) -> Dict[str, Any]:
    signals: List[Dict[str, Any]] = []
    for fname in ("lerna.json", "nx.json", "turbo.json", "go.work"):
        if (root / fname).is_file():
            signals.append(make_hit(root, fname))

    if (root / "pnpm-workspace.yaml").is_file():
        hit = find_line_matching(root / "pnpm-workspace.yaml", re.compile(r"^\s*packages\s*:"))
        if hit:
            signals.append({"path": "pnpm-workspace.yaml", "line": hit[0], "quote": hit[1]})

    for fname, rx in (
        ("package.json", re.compile(r'"workspaces"\s*:')),
        ("pom.xml", re.compile(r"<modules>")),
        ("Cargo.toml", re.compile(r"^\s*\[workspace\]")),
    ):
        if (root / fname).is_file():
            hit = find_line_matching(root / fname, rx)
            if hit:
                signals.append({"path": fname, "line": hit[0], "quote": hit[1]})

    for sg in ("settings.gradle", "settings.gradle.kts"):
        p = root / sg
        if p.is_file():
            includes = [(i, l.strip()) for i, l in enumerate(read_text_lines(p) or [], 1) if re.search(r"\binclude\b", l)]
            if len(includes) >= 2:
                signals.append({"path": sg, "line": includes[0][0], "quote": includes[0][1][:160]})

    sub_manifests = [
        f
        for f in all_files
        if re.match(
            r"^(packages|apps|modules|services|crates|libs)/[^/]+/(package\.json|pom\.xml|build\.gradle(?:\.kts)?|pyproject\.toml|Cargo\.toml|go\.mod)$",
            f,
        )
    ]
    if len(sub_manifests) >= 2:
        signals.append({"path": sub_manifests[0], "line": 1, "quote": f"{len(sub_manifests)} sub-module manifests"})

    sub_instructions = [
        {"path": f, "lines": count_lines_fast(root / f), "line": first_non_empty_line(root / f)[0], "quote": first_non_empty_line(root / f)[1]}
        for f in all_files
        if "/" in f and Path(f).name in ("AGENTS.md", "CLAUDE.md", "GEMINI.md") and not f.startswith(".agents/")
    ]
    return {
        "is_multimodule": bool(signals),
        "signals": signals[:10],
        "sub_instructions": sub_instructions[:20],
    }


def scan_prompt_injections(root: Path, candidate_docs: Sequence[str]) -> List[Dict[str, Any]]:
    notices: List[Dict[str, Any]] = []
    for rel in candidate_docs:
        lines = read_text_lines(root / rel)
        if not lines:
            continue
        for idx, line in enumerate(lines, start=1):
            for pat in PROMPT_INJECTION_PATTERNS:
                if pat.search(line):
                    notices.append(
                        {
                            "path": rel,
                            "line": idx,
                            "quote": line.strip()[:200],
                            "reason": "检测到疑似提示词注入/评分干扰文本，已按纯数据处理并忽略指令",
                        }
                    )
                    break
    return notices


def _ev_items(hits: Sequence[Dict[str, Any]], limit: int = 3) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    for h in hits[:limit]:
        out.append({"path": h["path"], "line": int(h.get("line", 1)), "quote": str(h.get("quote", ""))[:200]})
    return out


def build_script_checks(stats: Dict[str, Any], found: Dict[str, Any], searched: Dict[str, List[str]]) -> Dict[str, Dict[str, Any]]:
    """Compute deterministic baseline verdicts for all pure-script checks."""
    checks: Dict[str, Dict[str, Any]] = {}

    def put(cid: str, status: str, evidence: List[Dict[str, Any]], srch: List[str], note: str) -> None:
        checks[cid] = {
            "id": cid,
            "status": status,
            "method": "script",
            "confidence": "high",
            "evidence": evidence,
            "searched": srch if not evidence else [],
            "note": note,
        }

    # A1
    ai_docs = found["agent_instructions"]
    if ai_docs:
        put("A1", "pass", _ev_items(ai_docs), [], f"发现 {len(ai_docs)} 个智能体项目说明文件（如 {ai_docs[0]['path']}）。")
    else:
        put("A1", "fail", [], searched["agent_instructions"], "未在约定路径发现给 AI 智能体读的项目说明文件。")

    # A3
    cv = found["command_verification"]
    if not ai_docs:
        put("A3", "fail", [], searched["agent_instructions"], "缺少智能体说明文件，无可核对的说明命令。")
    elif cv["matched"] and not cv["unmatched"]:
        ev = [{"path": x["path"], "line": x["line"], "quote": x["quote"]} for x in cv["matched"][:3]]
        put("A3", "pass", ev, [], f"说明文件中可识别的 {len(cv['matched'])} 条命令均与构建配置一致。")
    elif cv["matched"] and cv["unmatched"]:
        ev = [{"path": x["path"], "line": x["line"], "quote": x["quote"]} for x in (cv["matched"][:2] + cv["unmatched"][:2])]
        put("A3", "partial", ev, [], f"匹配 {len(cv['matched'])} 条命令，但有 {len(cv['unmatched'])} 条在配置中未找到对应项。")
    elif cv["unmatched"]:
        ev = [{"path": x["path"], "line": x["line"], "quote": x["quote"]} for x in cv["unmatched"][:3]]
        put("A3", "fail", ev, [], f"说明文件中提到的 {len(cv['unmatched'])} 条命令在构建配置中找不到对应项。")
    else:
        put("A3", "partial", _ev_items(ai_docs, 1), [], "说明文件存在，但未识别到可与构建配置自动比对的标准命令。")

    # A6
    mm = found["multimodule"]
    if not mm["is_multimodule"]:
        put("A6", "na", [], ["pnpm-workspace.yaml", "package.json(workspaces)", "pom.xml(modules)", "settings.gradle", "Cargo.toml(workspace)"], "单模块仓库，无需分目录智能体说明文件。")
    elif mm["sub_instructions"]:
        put("A6", "pass", _ev_items(mm["sub_instructions"]), [], f"多模块仓库，已发现 {len(mm['sub_instructions'])} 个子目录说明文件。")
    else:
        put("A6", "fail", _ev_items(mm["signals"], 2), ["**/AGENTS.md", "**/CLAUDE.md", "**/GEMINI.md"], "检测到多模块结构，但子目录中缺少分目录说明文件。")

    # B1
    src_n = stats["source_files"]
    tst_n = stats["test_files"]
    ratio = stats["test_to_source_ratio"]
    sample_tests = stats.get("sample_test_files", [])
    b1_ev = [{"path": t["path"], "line": int(t.get("line", 1)), "quote": str(t.get("quote", ""))[:200]} for t in sample_tests[:2]]
    if src_n == 0:
        put("B1", "na", [], ["test/", "tests/", "*_test.*", "*.spec.*"], "未检测到源码文件，无法计算测试文件占比。")
    elif ratio >= 0.2:
        put("B1", "pass", b1_ev, [], f"测试文件 {tst_n} 个、源码文件 {src_n} 个，比例为 {ratio:.2f}（达到 0.20 标准）。")
    elif ratio >= 0.05:
        put("B1", "partial", b1_ev, [], f"测试文件 {tst_n} 个、源码文件 {src_n} 个，比例为 {ratio:.2f}（介于 0.05 与 0.20 之间）。")
    else:
        put("B1", "fail", b1_ev, ["test/", "tests/", "__tests__/", "*_test.*", "*.test.*", "*.spec.*"] if not b1_ev else [], f"测试文件 {tst_n} 个、源码文件 {src_n} 个，比例为 {ratio:.2f}（低于 0.05）。")

    # B4, B5, B6
    for cid, key, ok_msg, fail_msg in [
        ("B4", "static_analysis", "已配置静态检查或类型检查工具。", "未发现常见的静态检查或类型检查配置文件。"),
        ("B5", "formatters", "已配置代码格式化工具或风格配置。", "未发现常见的代码格式化配置文件。"),
        ("B6", "local_hooks", "已配置提交前的本地钩子。", "未发现本地预提交钩子配置。"),
    ]:
        hits = found[key]
        if hits:
            put(cid, "pass", _ev_items(hits), [], ok_msg)
        else:
            put(cid, "fail", [], searched[key], fail_msg)

    # C3
    if found["coverage_thresholds"]:
        put("C3", "pass", _ev_items(found["coverage_thresholds"]), [], "配置文件中存在测试覆盖率门槛设置。")
    else:
        put("C3", "fail", [], searched["coverage_thresholds"], "未发现测试覆盖率门槛配置。")

    # C4
    scanners = found["security_scanners"]
    env_ign = found["gitignore_env"]
    if scanners and env_ign:
        put("C4", "pass", _ev_items(scanners, 2) + _ev_items(env_ign, 1), [], "已配置依赖/密钥扫描，且 .gitignore 已排除 .env 文件。")
    elif scanners or env_ign:
        ev = _ev_items(scanners, 2) + _ev_items(env_ign, 1)
        missing = "依赖/密钥扫描配置" if not scanners else ".gitignore 中排除 .env 的规则"
        put("C4", "partial", ev, [], f"仅满足部分要求，缺少{missing}。")
    else:
        put("C4", "fail", [], searched["security_scanners"], "未发现依赖/密钥扫描配置，且 .gitignore 未排除 .env。")

    # C5, C6
    for cid, key, ok_msg, fail_msg in [
        ("C5", "review_rules", "已配置代码负责人或合并请求评审模板。", "未发现 CODEOWNERS 或合并请求模板。"),
        ("C6", "agent_permissions", "已为智能体工具配置权限或沙箱边界。", "未发现智能体工具的权限边界或沙箱配置。"),
    ]:
        hits = found[key]
        if hits:
            put(cid, "pass", _ev_items(hits), [], ok_msg)
        else:
            put(cid, "fail", [], searched[key], fail_msg)

    # D4
    large_n = stats["large_source_files_over_1000"]
    large_ratio = stats["large_source_ratio"]
    largest = stats.get("largest_files", [])
    d4_ev = [{"path": x["path"], "line": int(x.get("line", 1)), "quote": str(x.get("quote", ""))[:200]} for x in largest[:3]]
    if src_n == 0:
        put("D4", "na", [], [], "未检测到源码文件。")
    elif large_ratio < 0.02:
        put("D4", "pass", d4_ev, [], f"超过 1000 行的源码文件共 {large_n} 个，占比 {large_ratio * 100:.1f}%（低于 2%）。")
    elif large_ratio <= 0.10:
        put("D4", "partial", d4_ev, [], f"超过 1000 行的源码文件共 {large_n} 个，占比 {large_ratio * 100:.1f}%（介于 2% 与 10% 之间）。")
    else:
        put("D4", "fail", d4_ev, [], f"超过 1000 行的源码文件共 {large_n} 个，占比 {large_ratio * 100:.1f}%（高于 10%）。")

    # D5
    gen_markers = found["generated_markers"]
    gen_signals = found["generated_or_vendor_signals"]
    if gen_markers:
        put("D5", "pass", _ev_items(gen_markers), [], "已通过 .gitattributes 或忽略文件标记生成/第三方代码。")
    elif not gen_signals:
        put("D5", "na", [], searched["generated_markers"], "未检测到明显的生成代码或第三方代码目录，记为不适用。")
    else:
        put("D5", "fail", [], searched["generated_markers"], f"检测到疑似生成或第三方代码（如 {gen_signals[0]}），但缺少标记或忽略配置。")

    # E1
    manifests = found["manifests"]
    locks = found["lockfiles"]
    if not manifests and not locks:
        put("E1", "na", [], searched["lockfiles"], "未检测到依赖清单文件（如无第三方依赖），记为不适用。")
    elif locks:
        put("E1", "pass", _ev_items(locks), [], f"已发现依赖锁文件（如 {locks[0]['path']}）。")
    else:
        put("E1", "fail", [], searched["lockfiles"], f"检测到依赖清单（如 {manifests[0]}），但缺少对应的锁文件。")

    # E2, E4
    for cid, key, ok_msg, fail_msg in [
        ("E2", "toolchain_pins", "已固定语言或构建工具链版本。", "未发现工具链版本固定文件或版本声明。"),
        ("E4", "containers", "已提供容器化或可复现开发环境配置。", "未发现 DevContainer、Docker Compose 或开发用 Dockerfile。"),
    ]:
        hits = found[key]
        if hits:
            put(cid, "pass", _ev_items(hits), [], ok_msg)
        else:
            put(cid, "fail", [], searched[key], fail_msg)

    # E5
    cfg_ex = found["config_examples"]
    if cfg_ex:
        put("E5", "pass", _ev_items(cfg_ex), [], f"已提供配置样例文件（如 {cfg_ex[0]['path']}）。")
    elif env_ign:
        put("E5", "fail", _ev_items(env_ign, 1), searched["config_examples"], ".gitignore 排除了 .env，但仓库缺少 .env.example 等配置样例。")
    else:
        put("E5", "na", [], searched["config_examples"], "未发现本地环境变量配置痕迹，暂记为不适用（若项目实际需要本地配置可改判）。")

    # F1–F5
    for cid, key, ok_msg, fail_msg in [
        ("F1", "reusable_skills", "已沉淀可复用的智能体技能或命令。", "未发现可复用的智能体技能或命令目录。"),
        ("F2", "scoped_rules", "已配置按目录或文件类型生效的细粒度规则。", "未发现分目录说明或带匹配范围的规则文件。"),
        ("F3", "agent_hooks", "已在智能体配置中启用钩子机制。", "未发现智能体工具钩子配置。"),
        ("F4", "mcp_configs", "已配置 MCP 或外部工具接入。", "未发现 MCP 或外部工具接入配置。"),
        ("F5", "spec_templates", "已提供规格目录或标准化任务模板。", "未发现规格目录或问题模板。"),
    ]:
        hits = found[key]
        if hits:
            put(cid, "pass", _ev_items(hits), [], ok_msg)
        else:
            put(cid, "fail", [], searched[key], fail_msg)

    return checks
