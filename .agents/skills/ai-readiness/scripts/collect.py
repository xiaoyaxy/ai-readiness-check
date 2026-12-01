#!/usr/bin/env python3
"""Deterministic, read-only evidence collector for ai-readiness.

Uses only the Python 3 standard library (Python 3.9+ compatible).
Never executes any code, scripts, builds, or tests inside the target repository.
"""

from __future__ import annotations

import argparse
import datetime
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from common import normalize_repo_url, slugify_repo  # noqa: E402
from detectors import (  # noqa: E402
    LOCKFILE_NAMES,
    MANIFEST_NAMES,
    ROOT_AGENT_INSTRUCTION_CANDIDATES,
    ROOT_AGENT_INSTRUCTION_DIRS,
    TOOLCHAIN_PIN_FILES,
    build_script_checks,
    count_lines_fast,
    detect_multimodule,
    extract_commands,
    extract_mentioned_commands,
    find_line_matching,
    first_non_empty_line,
    make_hit,
    read_text_lines,
    scan_prompt_injections,
)

SKIP_DIRS = {
    ".git",
    "node_modules",
    ".next",
    ".nuxt",
    ".output",
    "dist",
    "build",
    "target",
    "out",
    "vendor",
    "third_party",
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    ".venv",
    "venv",
    "env",
    ".tox",
    ".gradle",
    ".idea",
    ".cache",
    "coverage",
    ".turbo",
    ".yarn",
    "Pods",
    "DerivedData",
}

SOURCE_EXT_LANG: Dict[str, str] = {
    ".py": "Python",
    ".pyi": "Python",
    ".js": "JavaScript",
    ".mjs": "JavaScript",
    ".cjs": "JavaScript",
    ".jsx": "JavaScript",
    ".ts": "TypeScript",
    ".tsx": "TypeScript",
    ".mts": "TypeScript",
    ".cts": "TypeScript",
    ".vue": "Vue",
    ".svelte": "Svelte",
    ".java": "Java",
    ".kt": "Kotlin",
    ".kts": "Kotlin",
    ".scala": "Scala",
    ".groovy": "Groovy",
    ".go": "Go",
    ".rs": "Rust",
    ".c": "C",
    ".h": "C/C++",
    ".cc": "C++",
    ".cpp": "C++",
    ".cxx": "C++",
    ".hpp": "C++",
    ".cs": "C#",
    ".rb": "Ruby",
    ".php": "PHP",
    ".swift": "Swift",
    ".m": "Objective-C",
    ".dart": "Dart",
    ".ex": "Elixir",
    ".exs": "Elixir",
    ".sh": "Shell",
    ".bash": "Shell",
    ".zsh": "Shell",
    ".sql": "SQL",
}

TEST_DIR_NAMES = {"test", "tests", "__tests__", "spec", "specs", "e2e", "integration_tests"}

TEST_FILE_PATTERNS = [
    re.compile(r"(^|/)test_[^/]+\.[^/]+$", re.IGNORECASE),
    re.compile(r"(_test|\.test|\.spec|Test|Tests|Spec|IT)\.[^/]+$"),
    re.compile(r"(^|/)conftest\.py$"),
]


def is_git_url(value: str) -> bool:
    return bool(re.match(r"^(https?://|ssh://|git@)", value.strip()))


def run_git(repo_dir: Path, args: Sequence[str]) -> str:
    try:
        proc = subprocess.run(
            ["git", "-C", str(repo_dir), *args],
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
        if proc.returncode == 0:
            return proc.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        pass
    return ""


def clone_repo(url: str) -> Path:
    tmp_dir = Path(tempfile.mkdtemp(prefix="ai-readiness-repo-"))
    target = tmp_dir / "repo"
    proc = subprocess.run(
        ["git", "clone", "--depth", "1", "--no-recurse-submodules", url, str(target)],
        capture_output=True,
        text=True,
        timeout=180,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"git clone failed ({proc.returncode}): {proc.stderr.strip()}")
    return target


def infer_repo_name(repo_dir: Path, raw_input: str, remote_url: str, override_name: Optional[str]) -> str:
    if override_name:
        return override_name.strip()
    candidate_url = normalize_repo_url(remote_url or (raw_input if is_git_url(raw_input) else ""))
    if candidate_url:
        m = re.search(r"https?://[^/]+/([^/]+/[^/]+?)(?:/.*)?$", candidate_url)
        if m:
            return m.group(1)
    return repo_dir.name


def is_test_file(rel_path: str) -> bool:
    parts = [p.lower() for p in rel_path.split("/")]
    if any(p in TEST_DIR_NAMES for p in parts[:-1]):
        return True
    return any(pat.search(rel_path) for pat in TEST_FILE_PATTERNS)


def walk_repo_files(root: Path) -> List[str]:
    all_files: List[str] = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
        base = Path(dirpath)
        for fname in sorted(filenames):
            fpath = base / fname
            if fpath.is_symlink():
                continue
            all_files.append(fpath.relative_to(root).as_posix())
    return all_files


def build_tree(root: Path, max_depth: int = 3, max_entries_per_dir: int = 25, max_total_lines: int = 180) -> str:
    lines: List[str] = [f"{root.name}/"]

    def _walk(current: Path, prefix: str, depth: int) -> None:
        if depth > max_depth or len(lines) >= max_total_lines:
            return
        try:
            entries = sorted(
                [p for p in current.iterdir() if p.name != ".git"],
                key=lambda p: (not p.is_dir(), p.name.lower()),
            )
        except OSError:
            return
        shown = entries[:max_entries_per_dir]
        hidden = len(entries) - len(shown)
        for idx, entry in enumerate(shown):
            if len(lines) >= max_total_lines:
                return
            is_last = idx == len(shown) - 1 and hidden == 0
            connector = "└── " if is_last else "├── "
            is_dir = entry.is_dir() and not entry.is_symlink()
            lines.append(f"{prefix}{connector}{entry.name}{'/' if is_dir else ''}")
            if is_dir and entry.name not in SKIP_DIRS and depth < max_depth:
                _walk(entry, prefix + ("    " if is_last else "│   "), depth + 1)
        if hidden > 0 and len(lines) < max_total_lines:
            lines.append(f"{prefix}└── ... ({hidden} more)")

    _walk(root, "", 1)
    if len(lines) >= max_total_lines:
        lines.append("... (truncated)")
    return "\n".join(lines)


def build_excerpts(root: Path, paths: Sequence[Tuple[str, int]], max_total_chars: int = 24000) -> List[Dict[str, Any]]:
    excerpts: List[Dict[str, Any]] = []
    used_chars = 0
    seen = set()
    for rel, max_lines in paths:
        if rel in seen:
            continue
        seen.add(rel)
        fpath = root / rel
        if not fpath.is_file():
            continue
        lines = read_text_lines(fpath)
        if lines is None:
            continue
        selected = lines[:max_lines]
        text = "\n".join(f"{i}: {l}" for i, l in enumerate(selected, start=1))
        if used_chars + len(text) > max_total_chars:
            remaining = max_total_chars - used_chars
            if remaining < 400:
                break
            text = text[:remaining] + "\n... (truncated)"
        used_chars += len(text)
        excerpts.append(
            {
                "path": rel,
                "start": 1,
                "end": min(len(lines), max_lines),
                "total_lines": len(lines),
                "text": text,
            }
        )
    return excerpts


def collect_evidence(repo_input: str, out_dir: Path, repo_name_override: Optional[str] = None) -> Tuple[Path, Path, Dict[str, Any]]:
    cloned = False
    if is_git_url(repo_input):
        repo_dir = clone_repo(repo_input)
        cloned = True
        remote_url = normalize_repo_url(repo_input)
    else:
        repo_dir = Path(repo_input).expanduser().resolve()
        if not repo_dir.is_dir():
            raise FileNotFoundError(f"Repository directory does not exist: {repo_dir}")
        remote_url = normalize_repo_url(run_git(repo_dir, ["remote", "get-url", "origin"]))

    commit = run_git(repo_dir, ["rev-parse", "HEAD"]) or "unknown"
    repo_name = infer_repo_name(repo_dir, repo_input, remote_url, repo_name_override)
    slug = slugify_repo(repo_name)
    collected_at = datetime.datetime.now().astimezone().isoformat(timespec="seconds")

    all_files = walk_repo_files(repo_dir)
    all_files_set = set(all_files)

    # Stats
    source_files = test_files = large_source_files = 0
    lang_counts: Dict[str, int] = {}
    file_line_counts: List[Tuple[int, str]] = []
    sample_tests: List[Dict[str, Any]] = []

    for rel in all_files:
        ext = Path(rel).suffix.lower()
        if ext in SOURCE_EXT_LANG:
            lcount = count_lines_fast(repo_dir / rel)
            if is_test_file(rel):
                test_files += 1
                if len(sample_tests) < 10:
                    ln, qt = first_non_empty_line(repo_dir / rel)
                    sample_tests.append({"path": rel, "lines": lcount, "line": ln, "quote": qt})
            else:
                source_files += 1
                lang = SOURCE_EXT_LANG[ext]
                lang_counts[lang] = lang_counts.get(lang, 0) + 1
                file_line_counts.append((lcount, rel))
                if lcount > 1000:
                    large_source_files += 1

    file_line_counts.sort(reverse=True)
    largest_files = []
    for lc, rel in file_line_counts[:5]:
        ln, qt = first_non_empty_line(repo_dir / rel)
        largest_files.append({"path": rel, "lines": lc, "line": ln, "quote": qt})
    total_lang = sum(lang_counts.values())
    languages = (
        {k: round(v / total_lang, 3) for k, v in sorted(lang_counts.items(), key=lambda kv: kv[1], reverse=True)[:8]}
        if total_lang > 0
        else {}
    )
    stats = {
        "files": len(all_files),
        "source_files": source_files,
        "test_files": test_files,
        "test_to_source_ratio": round(test_files / source_files, 4) if source_files > 0 else 0.0,
        "large_source_files_over_1000": large_source_files,
        "large_source_ratio": round(large_source_files / source_files, 4) if source_files > 0 else 0.0,
        "languages": languages,
        "largest_files": largest_files,
        "sample_test_files": sample_tests,
    }

    # A1: agent instructions (project-level)
    agent_instructions: List[Dict[str, Any]] = []
    for cand in ROOT_AGENT_INSTRUCTION_CANDIDATES:
        if cand in all_files_set:
            ln, qt = first_non_empty_line(repo_dir / cand)
            agent_instructions.append({"path": cand, "lines": count_lines_fast(repo_dir / cand), "line": ln, "quote": qt})
    for dprefix in ROOT_AGENT_INSTRUCTION_DIRS:
        for rel in all_files:
            if rel.startswith(dprefix + "/") and rel.endswith((".md", ".mdc", ".txt")):
                ln, qt = first_non_empty_line(repo_dir / rel)
                agent_instructions.append({"path": rel, "lines": count_lines_fast(repo_dir / rel), "line": ln, "quote": qt})

    commands = extract_commands(repo_dir)
    command_verification = extract_mentioned_commands(repo_dir, [x["path"] for x in agent_instructions], commands)
    multimodule = detect_multimodule(repo_dir, all_files)

    # B4: static analysis
    static_regexes = [
        re.compile(p, re.IGNORECASE)
        for p in [
            r"(^|/)\.eslintrc(\..+)?$", r"(^|/)eslint\.config\.(js|mjs|cjs|ts)$", r"(^|/)biome\.jsonc?$",
            r"(^|/)oxlint.*\.json$", r"(^|/)\.?ruff\.toml$", r"(^|/)\.flake8$", r"(^|/)\.?mypy\.ini$",
            r"(^|/)pyrightconfig\.json$", r"(^|/)\.?pylintrc$", r"(^|/)\.golangci\.(yml|yaml|toml)$",
            r"(^|/)\.?clippy\.toml$", r"(^|/)\.clang-tidy$", r"(^|/)\.rubocop\.yml$",
            r"(^|/)phpstan\.neon(\.dist)?$", r"(^|/)psalm\.xml$", r"(^|/).*checkstyle.*\.xml$",
            r"(^|/).*spotbugs.*\.xml$", r"(^|/).*pmd.*\.xml$", r"(^|/).*detekt.*\.ya?ml$",
        ]
    ]
    static_analysis = [make_hit(repo_dir, rel) for rel in all_files if any(rx.search(rel) for rx in static_regexes)]
    for rel in all_files:
        if Path(rel).name == "tsconfig.json" and rel.count("/") <= 1:
            hit = find_line_matching(repo_dir / rel, re.compile(r'"(strict|noImplicitAny)"\s*:\s*true'))
            if hit:
                static_analysis.append({"path": rel, "line": hit[0], "quote": hit[1]})
    for fname, rx in [
        ("pyproject.toml", re.compile(r"^\s*\[tool\.(ruff|mypy|pyright|flake8|pylint)\b")),
        ("setup.cfg", re.compile(r"^\s*\[(flake8|mypy|pylint)\]")),
        ("pom.xml", re.compile(r"(checkstyle|spotbugs|pmd|errorprone)", re.IGNORECASE)),
        ("build.gradle", re.compile(r"(checkstyle|spotbugs|pmd|ktlint|detekt)", re.IGNORECASE)),
        ("build.gradle.kts", re.compile(r"(checkstyle|spotbugs|pmd|ktlint|detekt)", re.IGNORECASE)),
    ]:
        if fname in all_files_set:
            hit = find_line_matching(repo_dir / fname, rx)
            if hit:
                static_analysis.append({"path": fname, "line": hit[0], "quote": hit[1]})

    # B5: formatters
    fmt_regexes = [
        re.compile(p, re.IGNORECASE)
        for p in [
            r"(^|/)\.prettierrc(\..+)?$", r"(^|/)prettier\.config\.(js|mjs|cjs|ts)$", r"(^|/)biome\.jsonc?$",
            r"(^|/)\.editorconfig$", r"(^|/)\.?rustfmt\.toml$", r"(^|/)\.clang-format$", r"(^|/)\.stylelintrc(\..+)?$",
        ]
    ]
    formatters = [make_hit(repo_dir, rel) for rel in all_files if any(rx.search(rel) for rx in fmt_regexes)]
    for fname, rx in [
        ("pyproject.toml", re.compile(r"^\s*\[tool\.(black|isort|ruff\.format)\b")),
        ("package.json", re.compile(r'"prettier"\s*:')),
        (".pre-commit-config.yaml", re.compile(r"(ruff-format|mirrors-prettier|\bblack\b|id:\s*prettier)")),
        (".pre-commit-config.yml", re.compile(r"(ruff-format|mirrors-prettier|\bblack\b|id:\s*prettier)")),
        ("pom.xml", re.compile(r"(spotless|google-java-format|spring-javaformat)", re.IGNORECASE)),
        ("build.gradle", re.compile(r"(spotless|google-java-format|ktfmt)", re.IGNORECASE)),
        ("build.gradle.kts", re.compile(r"(spotless|google-java-format|ktfmt)", re.IGNORECASE)),
    ]:
        if fname in all_files_set:
            hit = find_line_matching(repo_dir / fname, rx)
            if hit:
                formatters.append({"path": fname, "line": hit[0], "quote": hit[1]})

    # B6: local hooks
    local_hooks = [
        make_hit(repo_dir, rel)
        for rel in all_files
        if (rel in (".pre-commit-config.yaml", ".pre-commit-config.yml", "lefthook.yml", ".lefthook.yml", "overcommit.yml", "prek.toml") or rel.startswith(".husky/") or rel.startswith(".git-hooks/"))
        and not rel.endswith(".gitignore")
        and "/_/" not in rel
    ]
    if "package.json" in all_files_set:
        hit = find_line_matching(repo_dir / "package.json", re.compile(r'"(husky|lint-staged|simple-git-hooks)"'))
        if hit:
            local_hooks.append({"path": "package.json", "line": hit[0], "quote": hit[1]})

    # C1/C2: CI
    ci_files = [
        {"path": rel, "lines": count_lines_fast(repo_dir / rel)}
        for rel in all_files
        if (rel.startswith(".github/workflows/") and rel.endswith((".yml", ".yaml")))
        or rel in (".gitlab-ci.yml", "Jenkinsfile", ".circleci/config.yml", ".travis.yml", "azure-pipelines.yml", ".buildkite/pipeline.yml", "bitbucket-pipelines.yml")
    ]

    # C3: coverage thresholds (must indicate an actual threshold/gate, not just reporting plugin)
    cov_re = re.compile(
        r"(coverageThreshold|fail_under|--cov-fail-under|thresholds\s*:|violationRules|"
        r"jacocoTestCoverageVerification|<minimum>\s*0?\.\d+|target\s*:\s*\d+%)",
        re.IGNORECASE,
    )
    coverage_thresholds: List[Dict[str, Any]] = []
    for rel in all_files:
        if rel in ("codecov.yml", ".codecov.yml", ".github/codecov.yml", ".coveragerc", "pyproject.toml", "package.json", "pom.xml", "build.gradle", "build.gradle.kts") or re.match(r"^(jest|vitest)\.config\.(js|mjs|cjs|ts)$", rel) or (rel.startswith(".github/workflows/") and rel.endswith((".yml", ".yaml"))):
            hit = find_line_matching(repo_dir / rel, cov_re)
            if hit:
                coverage_thresholds.append({"path": rel, "line": hit[0], "quote": hit[1]})

    # C4: security scanners + .gitignore .env
    security_scanners: List[Dict[str, Any]] = []
    for rel in all_files:
        if rel in (".github/dependabot.yml", ".github/dependabot.yaml", "renovate.json", ".renovaterc", ".renovaterc.json", ".gitleaks.toml", ".trufflehog.yaml", ".secrets.baseline"):
            security_scanners.append(make_hit(repo_dir, rel))
        elif rel.startswith(".github/workflows/") and rel.endswith((".yml", ".yaml")):
            hit = find_line_matching(repo_dir / rel, re.compile(r"(github/codeql-action|gitleaks|trufflehog|trivy|snyk|dependency-review-action)", re.IGNORECASE))
            if hit:
                security_scanners.append({"path": rel, "line": hit[0], "quote": hit[1]})
    gitignore_env: List[Dict[str, Any]] = []
    if ".gitignore" in all_files_set:
        hit = find_line_matching(repo_dir / ".gitignore", re.compile(r"^\s*\.env(\b|\.|[*])"))
        if hit:
            gitignore_env.append({"path": ".gitignore", "line": hit[0], "quote": hit[1]})

    # C5: review rules
    review_rules = [
        make_hit(repo_dir, rel)
        for rel in all_files
        if rel.lower() in ("codeowners", ".github/codeowners", "docs/codeowners", ".gitlab/codeowners")
        or "pull_request_template" in rel.lower()
        or "merge_request_templates/" in rel.lower()
    ]

    # C6: agent permissions
    agent_permissions: List[Dict[str, Any]] = []
    for rel, pat in [
        (".claude/settings.json", re.compile(r'"(permissions|hooks|deny|allow)"')),
        (".claude/settings.local.json", re.compile(r'"(permissions|hooks|deny|allow)"')),
        (".codex/config.toml", re.compile(r"(sandbox_mode|approval_policy|permissions)")),
        (".gemini/settings.json", re.compile(r'"(permissions|hooks|tools|sandbox)"')),
        ("opencode.json", re.compile(r'"permission"')),
        (".opencode/config.json", re.compile(r'"permission"')),
    ]:
        if rel in all_files_set:
            hit = find_line_matching(repo_dir / rel, pat)
            if hit:
                agent_permissions.append({"path": rel, "line": hit[0], "quote": hit[1]})

    # D1, D2, D5, D6
    readmes = [{"path": rel, "lines": count_lines_fast(repo_dir / rel)} for rel in all_files if "/" not in rel and re.match(r"^readme(\.(md|rst|txt|adoc))?$", rel, re.IGNORECASE)]
    arch_docs = [
        {"path": rel, "lines": count_lines_fast(repo_dir / rel)}
        for rel in all_files
        if rel.lower() in ("architecture.md", "design.md", "docs/architecture.md", "docs/design.md")
        or ((rel.lower().startswith("docs/") or rel.lower().startswith("adr/") or rel.lower().startswith("rfcs/")) and rel.lower().endswith((".md", ".rst", ".adoc")))
    ]
    arch_docs.sort(key=lambda d: (0 if any(k in d["path"].lower() for k in ("arch", "design", "adr")) else 1, -d["lines"]))

    generated_markers: List[Dict[str, Any]] = []
    if ".gitattributes" in all_files_set:
        hit = find_line_matching(repo_dir / ".gitattributes", re.compile(r"(linguist-generated|linguist-vendored|linguist-documentation)", re.IGNORECASE))
        if hit:
            generated_markers.append({"path": ".gitattributes", "line": hit[0], "quote": hit[1]})
    for ign in (".cursorignore", ".claudeignore", ".aiignore", ".eslintignore", ".prettierignore"):
        if ign in all_files_set:
            generated_markers.append(make_hit(repo_dir, ign))

    generated_or_vendor_signals = [
        rel for rel in all_files if re.search(r"(\.pb\.go|_pb2\.py|\.generated\.|\.g\.dart|(^|/)generated/|(^|/)migrations/)", rel)
    ][:10]
    for top_dir in ("vendor", "third_party", "generated", "gen"):
        if (repo_dir / top_dir).is_dir():
            generated_or_vendor_signals.append(f"{top_dir}/")

    contributing_docs = [
        {"path": rel, "lines": count_lines_fast(repo_dir / rel)}
        for rel in all_files
        if rel.lower() in ("contributing.md", "contributing.rst", ".github/contributing.md", "docs/contributing.md")
    ]

    # E1, E2, E4, E5
    lockfiles = [make_hit(repo_dir, rel) for rel in all_files if rel.count("/") <= 1 and Path(rel).name in LOCKFILE_NAMES]
    manifests = [rel for rel in all_files if rel.count("/") <= 1 and Path(rel).name in MANIFEST_NAMES]
    toolchain_pins = [make_hit(repo_dir, rel) for rel in all_files if rel in TOOLCHAIN_PIN_FILES]
    for fname, rx in [
        ("package.json", re.compile(r'"(engines|packageManager)"\s*:')),
        ("pyproject.toml", re.compile(r"(requires-python|python\s*=\s*[\"'])")),
        ("go.mod", re.compile(r"^go\s+\d+\.\d+")),
        ("pom.xml", re.compile(r"<(java\.version|maven\.compiler\.source|maven\.compiler\.release)>")),
    ]:
        if fname in all_files_set:
            hit = find_line_matching(repo_dir / fname, rx)
            if hit:
                toolchain_pins.append({"path": fname, "line": hit[0], "quote": hit[1]})

    containers = [
        make_hit(repo_dir, rel)
        for rel in all_files
        if rel in (".devcontainer/devcontainer.json", ".devcontainer.json", "docker-compose.yml", "docker-compose.yaml", "compose.yml", "compose.yaml", "Dockerfile", "Dockerfile.dev", "docker/Dockerfile", "flake.nix")
        or rel.startswith(".devcontainer/")
    ]
    config_examples = [
        make_hit(repo_dir, rel)
        for rel in all_files
        if Path(rel).name.lower() in (".env.example", ".env.sample", ".env.template", ".env.dist", "env.example", "config.example.yml", "config.example.yaml", "config.example.json", "config.example.toml", "application-example.yml", "application-example.properties", "application-local.yml", "settings.example.py")
        or ".example." in Path(rel).name.lower()
        or Path(rel).name.lower().endswith(".sample")
    ]

    # F1–F5
    reusable_skills = [
        make_hit(repo_dir, rel)
        for rel in all_files
        if (
            rel.startswith(".agents/skills/")
            or (rel.startswith("skills/") and Path(rel).name == "SKILL.md")
            or rel.startswith(".claude/skills/")
            or rel.startswith(".claude/commands/")
            or rel.startswith(".codex/skills/")
            or rel.startswith(".gemini/skills/")
            or rel.startswith(".cursor/commands/")
            or rel.startswith(".github/prompts/")
            or rel.startswith("prompts/")
        )
        and rel.endswith((".md", ".txt", ".prompt.md"))
    ]
    scoped_rules = [make_hit(repo_dir, x["path"]) for x in multimodule["sub_instructions"]] + [
        make_hit(repo_dir, rel)
        for rel in all_files
        if (rel.startswith(".cursor/rules/") and rel.endswith((".mdc", ".md")))
        or (rel.startswith(".github/instructions/") and rel.endswith(".instructions.md"))
        or (rel.startswith(".claude/rules/") and rel.endswith(".md"))
    ]
    agent_hooks: List[Dict[str, Any]] = []
    for rel in (".claude/settings.json", ".claude/settings.local.json", ".gemini/settings.json", ".cursor/hooks.json"):
        if rel in all_files_set:
            hit = find_line_matching(repo_dir / rel, re.compile(r'"hooks"\s*:'))
            if hit:
                agent_hooks.append({"path": rel, "line": hit[0], "quote": hit[1]})
    mcp_configs = [make_hit(repo_dir, rel) for rel in (".mcp.json", ".cursor/mcp.json", ".vscode/mcp.json", ".claude/mcp.json") if rel in all_files_set]
    for rel, rx in ((".codex/config.toml", re.compile(r"\[mcp_servers")), (".gemini/settings.json", re.compile(r'"mcpServers"\s*:'))):
        if rel in all_files_set:
            hit = find_line_matching(repo_dir / rel, rx)
            if hit:
                mcp_configs.append({"path": rel, "line": hit[0], "quote": hit[1]})
    spec_templates = [
        make_hit(repo_dir, rel)
        for rel in all_files
        if rel.startswith(("specs/", "openspec/", ".spec/", ".github/ISSUE_TEMPLATE/", ".gitlab/issue_templates/"))
        or rel == ".github/ISSUE_TEMPLATE.md"
    ]

    found: Dict[str, Any] = {
        "agent_instructions": agent_instructions,
        "commands": commands,
        "command_verification": command_verification,
        "multimodule": multimodule,
        "static_analysis": static_analysis[:20],
        "formatters": formatters[:20],
        "local_hooks": local_hooks[:20],
        "ci": ci_files[:20],
        "coverage_thresholds": coverage_thresholds[:20],
        "security_scanners": security_scanners[:20],
        "gitignore_env": gitignore_env,
        "review_rules": review_rules[:20],
        "agent_permissions": agent_permissions[:20],
        "readmes": readmes,
        "arch_docs": arch_docs[:20],
        "generated_markers": generated_markers[:20],
        "generated_or_vendor_signals": generated_or_vendor_signals[:10],
        "contributing_docs": contributing_docs,
        "manifests": manifests,
        "lockfiles": lockfiles[:20],
        "toolchain_pins": toolchain_pins[:20],
        "containers": containers[:20],
        "config_examples": config_examples[:20],
        "reusable_skills": reusable_skills[:20],
        "scoped_rules": scoped_rules[:20],
        "agent_hooks": agent_hooks[:20],
        "mcp_configs": mcp_configs[:20],
        "spec_templates": spec_templates[:20],
    }

    searched: Dict[str, List[str]] = {
        "agent_instructions": ROOT_AGENT_INSTRUCTION_CANDIDATES + [d + "/" for d in ROOT_AGENT_INSTRUCTION_DIRS],
        "static_analysis": ["eslint*", "biome.json", "tsconfig.json(strict)", "ruff.toml", ".flake8", "mypy.ini", "pyrightconfig.json", "pyproject.toml", ".golangci.yml", "checkstyle.xml", "spotbugs"],
        "formatters": [".prettierrc*", "biome.json", ".editorconfig", "pyproject.toml(black/isort/ruff.format)", "rustfmt.toml", "spotless"],
        "local_hooks": [".pre-commit-config.yaml", ".husky/*", "lefthook.yml", "package.json(husky/lint-staged)"],
        "ci": [".github/workflows/*.yml", ".gitlab-ci.yml", "Jenkinsfile", ".circleci/config.yml", "azure-pipelines.yml"],
        "coverage_thresholds": ["codecov.yml", ".coveragerc", "pyproject.toml", "jest/vitest.config.*", "pom.xml/build.gradle(jacoco)", ".github/workflows/*"],
        "security_scanners": [".github/dependabot.yml", "renovate.json", "codeql", ".gitleaks.toml", ".gitignore(.env)"],
        "review_rules": ["CODEOWNERS", ".github/CODEOWNERS", ".github/pull_request_template.md", ".github/PULL_REQUEST_TEMPLATE/*"],
        "agent_permissions": [".claude/settings.json", ".codex/config.toml", ".gemini/settings.json", "opencode.json"],
        "arch_docs": ["ARCHITECTURE.md", "DESIGN.md", "docs/**/*.md", "adr/**", "rfcs/**"],
        "generated_markers": [".gitattributes", ".cursorignore", ".claudeignore", ".aiignore"],
        "contributing_docs": ["CONTRIBUTING.md", ".github/CONTRIBUTING.md", "docs/CONTRIBUTING.md"],
        "lockfiles": sorted(LOCKFILE_NAMES),
        "toolchain_pins": sorted(TOOLCHAIN_PIN_FILES) + ["package.json(engines/packageManager)", "pyproject.toml(requires-python)", "go.mod", "pom.xml"],
        "containers": [".devcontainer/", "docker-compose.yml", "compose.yml", "Dockerfile", "flake.nix"],
        "config_examples": [".env.example", ".env.sample", ".env.template", "config.example.*", "application-example.*"],
        "reusable_skills": [".agents/skills/", "skills/*/SKILL.md", ".claude/skills/", ".claude/commands/", ".codex/skills/", ".gemini/skills/", ".cursor/commands/", ".github/prompts/"],
        "scoped_rules": ["**/AGENTS.md", "**/CLAUDE.md", ".cursor/rules/*.mdc", ".github/instructions/*.instructions.md", ".claude/rules/"],
        "agent_hooks": [".claude/settings.json(hooks)", ".gemini/settings.json(hooks)", ".cursor/hooks.json"],
        "mcp_configs": [".mcp.json", ".cursor/mcp.json", ".vscode/mcp.json", ".claude/mcp.json", ".codex/config.toml(mcp_servers)", ".gemini/settings.json(mcpServers)"],
        "spec_templates": ["specs/", "openspec/", ".spec/", ".github/ISSUE_TEMPLATE/", ".gitlab/issue_templates/"],
    }

    excerpt_targets: List[Tuple[str, int]] = []
    for item in agent_instructions[:4]:
        excerpt_targets.append((item["path"], 140))
    for item in readmes[:1]:
        excerpt_targets.append((item["path"], 140))
    for item in contributing_docs[:1]:
        excerpt_targets.append((item["path"], 100))
    for item in ci_files[:3]:
        excerpt_targets.append((item["path"], 90))
    for item in arch_docs[:2]:
        excerpt_targets.append((item["path"], 80))

    excerpts = build_excerpts(repo_dir, excerpt_targets)
    security_notices = scan_prompt_injections(repo_dir, [p for p, _ in excerpt_targets])
    script_checks = build_script_checks(stats, found, searched)

    evidence: Dict[str, Any] = {
        "schema_version": "1.0",
        "repo": {"name": repo_name, "slug": slug, "url": remote_url, "commit": commit, "collected_at": collected_at},
        "stats": stats,
        "found": found,
        "searched": searched,
        "script_checks": script_checks,
        "tree": build_tree(repo_dir),
        "excerpts": excerpts,
        "security_notices": security_notices,
    }

    report_dir = out_dir.expanduser().resolve() / slug
    try:
        report_dir.relative_to(repo_dir)
        raise ValueError(f"Output directory ({report_dir}) must not be inside target repository ({repo_dir}).")
    except ValueError as err:
        if "must not be inside" in str(err):
            raise

    report_dir.mkdir(parents=True, exist_ok=True)
    evidence_path = report_dir / "evidence.json"
    evidence_path.write_text(json.dumps(evidence, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return repo_dir, evidence_path, {"cloned": cloned, "slug": slug, "commit": commit}


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Collect deterministic AI-readiness evidence from a repository.")
    parser.add_argument("repo", help="Local repository path or public Git URL.")
    parser.add_argument("--out", default="./ai-readiness-reports", help="Output base directory (outside target repo).")
    parser.add_argument("--name", default=None, help="Override repository display name (e.g. owner/repo).")
    args = parser.parse_args(argv)

    try:
        repo_dir, evidence_path, meta = collect_evidence(args.repo, Path(args.out), args.name)
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    print(
        json.dumps(
            {
                "evidence_path": str(evidence_path),
                "repo_path": str(repo_dir),
                "cloned": meta["cloned"],
                "slug": meta["slug"],
                "commit": meta["commit"],
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
