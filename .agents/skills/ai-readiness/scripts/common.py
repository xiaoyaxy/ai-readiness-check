#!/usr/bin/env python3
"""Shared rubric definitions, scoring logic, and utilities for ai-readiness."""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Tuple

DIMENSIONS: List[Dict[str, Any]] = [
    {
        "id": "A",
        "name": "给 AI 的项目说明",
        "weight": 25,
        "question": "智能体进来第一眼，能不能知道这个项目怎么构建、怎么测、有什么规矩",
    },
    {
        "id": "B",
        "name": "可验证性",
        "weight": 25,
        "question": "智能体改完代码，能不能自己检查改对了没有",
    },
    {
        "id": "C",
        "name": "门禁与安全边界",
        "weight": 15,
        "question": "智能体改错了，有没有东西拦住",
    },
    {
        "id": "D",
        "name": "可理解性",
        "weight": 15,
        "question": "仓库的结构和文档，是否让智能体容易找到该改的地方",
    },
    {
        "id": "E",
        "name": "环境可复现",
        "weight": 10,
        "question": "智能体能不能把环境搭起来",
    },
    {
        "id": "F",
        "name": "可复用的规则与技能",
        "weight": 10,
        "question": "团队有没有把做法沉淀成智能体能直接用的资产",
    },
]

DIMENSION_MAP: Dict[str, Dict[str, Any]] = {d["id"]: d for d in DIMENSIONS}

# mode: "script" | "judgment" | "hybrid" (script locates, agent judges)
CHECKS: List[Dict[str, str]] = [
    # A: 给 AI 的项目说明
    {"id": "A1", "dim": "A", "mode": "script", "title": "是否有给智能体读的说明文件"},
    {"id": "A2", "dim": "A", "mode": "hybrid", "title": "是否写明构建、测试、运行的命令"},
    {"id": "A3", "dim": "A", "mode": "script", "title": "写的命令是否对得上"},
    {"id": "A4", "dim": "A", "mode": "judgment", "title": "是否说明架构和各目录的职责"},
    {"id": "A5", "dim": "A", "mode": "judgment", "title": "是否写明约定和禁区"},
    {"id": "A6", "dim": "A", "mode": "script", "title": "多模块仓库是否有分目录的说明"},
    # B: 可验证性
    {"id": "B1", "dim": "B", "mode": "script", "title": "是否有自动化测试"},
    {"id": "B2", "dim": "B", "mode": "hybrid", "title": "是否有一条写在文档里的命令能跑全部测试"},
    {"id": "B3", "dim": "B", "mode": "judgment", "title": "是否说明怎么只跑一个或一部分测试"},
    {"id": "B4", "dim": "B", "mode": "script", "title": "是否配置了静态检查或类型检查"},
    {"id": "B5", "dim": "B", "mode": "script", "title": "是否配置了代码格式化"},
    {"id": "B6", "dim": "B", "mode": "script", "title": "是否有提交前的本地钩子"},
    # C: 门禁与安全边界
    {"id": "C1", "dim": "C", "mode": "hybrid", "title": "持续集成是否在合并请求上跑测试"},
    {"id": "C2", "dim": "C", "mode": "hybrid", "title": "持续集成是否跑静态检查"},
    {"id": "C3", "dim": "C", "mode": "script", "title": "覆盖率是否有门槛"},
    {"id": "C4", "dim": "C", "mode": "script", "title": "是否有依赖和密钥扫描"},
    {"id": "C5", "dim": "C", "mode": "script", "title": "是否有评审规则"},
    {"id": "C6", "dim": "C", "mode": "script", "title": "是否给智能体设了权限边界"},
    # D: 可理解性
    {"id": "D1", "dim": "D", "mode": "judgment", "title": "README 是否说明项目是什么、怎么跑起来"},
    {"id": "D2", "dim": "D", "mode": "hybrid", "title": "是否有架构或设计文档"},
    {"id": "D3", "dim": "D", "mode": "judgment", "title": "目录结构是否清晰、模块边界是否明确"},
    {"id": "D4", "dim": "D", "mode": "script", "title": "超大源码文件的占比"},
    {"id": "D5", "dim": "D", "mode": "script", "title": "生成代码和第三方代码是否有标记"},
    {"id": "D6", "dim": "D", "mode": "hybrid", "title": "是否有贡献指南"},
    # E: 环境可复现
    {"id": "E1", "dim": "E", "mode": "script", "title": "依赖是否锁定"},
    {"id": "E2", "dim": "E", "mode": "script", "title": "工具链版本是否固定"},
    {"id": "E3", "dim": "E", "mode": "judgment", "title": "是否有一条命令完成环境准备"},
    {"id": "E4", "dim": "E", "mode": "script", "title": "是否有容器化的开发环境"},
    {"id": "E5", "dim": "E", "mode": "script", "title": "是否有配置样例"},
    # F: 可复用的规则与技能
    {"id": "F1", "dim": "F", "mode": "script", "title": "是否有可复用的技能或命令"},
    {"id": "F2", "dim": "F", "mode": "script", "title": "是否有按目录或文件类型生效的规则"},
    {"id": "F3", "dim": "F", "mode": "script", "title": "是否配置了钩子"},
    {"id": "F4", "dim": "F", "mode": "script", "title": "是否接入了外部工具"},
    {"id": "F5", "dim": "F", "mode": "script", "title": "是否有规格或任务模板"},
]

CHECK_MAP: Dict[str, Dict[str, str]] = {c["id"]: c for c in CHECKS}
VALID_STATUSES = ("pass", "partial", "fail", "na")
VALID_METHODS = ("script", "judgment")
VALID_CONFIDENCES = ("high", "medium", "low")
VALID_EFFORTS = ("小", "中", "大")

STATUS_SCORE: Dict[str, Optional[float]] = {
    "pass": 1.0,
    "partial": 0.5,
    "fail": 0.0,
    "na": None,
}

STATUS_LABEL: Dict[str, str] = {
    "pass": "通过",
    "partial": "部分通过",
    "fail": "不通过",
    "na": "不适用",
}

METHOD_LABEL: Dict[str, str] = {
    "script": "脚本取证",
    "judgment": "智能体判断",
}

CONFIDENCE_LABEL: Dict[str, str] = {
    "high": "高",
    "medium": "中",
    "low": "低",
}


def round_half_up(value: float) -> int:
    return int(value + 0.5)


def grade_from_score(score: int) -> Tuple[str, str]:
    """Return (grade_label, grade_code)."""
    if score >= 80:
        return ("就绪", "ready")
    if score >= 60:
        return ("基本可用", "usable")
    if score >= 40:
        return ("起步", "starter")
    return ("未就绪", "not-ready")


def compute_scores(checks: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Deterministically compute dimension scores, weighted total score, and capped grade."""
    by_dim: Dict[str, List[float]] = {d["id"]: [] for d in DIMENSIONS}
    counts: Dict[str, int] = {s: 0 for s in VALID_STATUSES}

    for item in checks:
        cid = item.get("id", "")
        status = item.get("status", "")
        if cid not in CHECK_MAP or status not in STATUS_SCORE:
            continue
        counts[status] += 1
        val = STATUS_SCORE[status]
        if val is not None:
            by_dim[CHECK_MAP[cid]["dim"]].append(val)

    dim_scores: Dict[str, int] = {}
    weighted_sum = 0.0
    total_weight = 0.0
    for dim in DIMENSIONS:
        did = dim["id"]
        vals = by_dim[did]
        if vals:
            score = round_half_up((sum(vals) / len(vals)) * 100.0)
        else:
            score = 0
        dim_scores[did] = score
        weighted_sum += score * dim["weight"]
        total_weight += dim["weight"]

    total_score = round_half_up(weighted_sum / total_weight) if total_weight > 0 else 0
    raw_grade, raw_code = grade_from_score(total_score)

    capped_by: List[str] = []
    if dim_scores.get("A", 0) < 40:
        capped_by.append("A")
    if dim_scores.get("B", 0) < 40:
        capped_by.append("B")

    final_grade, final_code = raw_grade, raw_code
    is_capped = False
    if capped_by and raw_code in ("ready", "usable"):
        final_grade, final_code = "起步", "starter"
        is_capped = True

    return {
        "dimensions": dim_scores,
        "total_score": total_score,
        "raw_grade": raw_grade,
        "raw_grade_code": raw_code,
        "grade": final_grade,
        "grade_code": final_code,
        "is_capped": is_capped,
        "capped_by": capped_by,
        "status_counts": counts,
    }


def slugify_repo(repo_name: str) -> str:
    """Convert owner/repo or local name into a safe directory slug."""
    cleaned = repo_name.strip().replace("\\", "/")
    cleaned = re.sub(r"\.git$", "", cleaned)
    cleaned = cleaned.replace("/", "-")
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "-", cleaned)
    cleaned = re.sub(r"-{2,}", "-", cleaned).strip("-.")
    return cleaned or "repository"


def normalize_repo_url(raw_url: str) -> str:
    """Convert git remote URL into clean HTTPS URL when possible."""
    if not raw_url:
        return ""
    url = raw_url.strip()
    ssh_match = re.match(r"^git@([^:]+):(.+?)(?:\.git)?$", url)
    if ssh_match:
        host, path = ssh_match.group(1), ssh_match.group(2)
        return f"https://{host}/{path}"
    https_match = re.match(r"^(https?://.+?)(?:\.git)?/?$", url)
    if https_match:
        return https_match.group(1)
    return url


def build_blob_url(repo_url: str, commit: str, rel_path: str, line: Optional[int] = None) -> str:
    """Build clickable source link on GitHub/GitLab/Gitee for a specific commit and line."""
    base = normalize_repo_url(repo_url)
    if not base or not commit or commit == "unknown":
        return ""
    clean_path = rel_path.lstrip("/")
    if "gitlab." in base:
        anchor = f"#L{line}" if line and line > 0 else ""
        return f"{base}/-/blob/{commit}/{clean_path}{anchor}"
    anchor = f"#L{line}" if line and line > 0 else ""
    return f"{base}/blob/{commit}/{clean_path}{anchor}"
