#!/usr/bin/env python3
"""Deterministic validator for assessment.json and drafts/AGENTS.md.

Verifies:
1. Schema completeness (all 34 checks A1-F5, valid enums, predictions, top_fixes).
2. 100% evidence truthfulness against the actual repository files (path, line range, quote match).
3. Rubric invariants (A1 fallback cap, deterministic script_checks alignment, security notice propagation).
4. Optional AGENTS.md draft quality (<=150 lines, command traceability, source citations).
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from common import (  # noqa: E402
    CHECK_MAP,
    CHECKS,
    VALID_CONFIDENCES,
    VALID_EFFORTS,
    VALID_METHODS,
    VALID_STATUSES,
    compute_scores,
)

# Pure script checks whose status must stay aligned with collect.py's deterministic output
STRICT_SCRIPT_CHECKS = {
    "A1",
    "A6",
    "B1",
    "B4",
    "B5",
    "B6",
    "C3",
    "C4",
    "C5",
    "C6",
    "D4",
    "F1",
    "F2",
    "F3",
    "F4",
    "F5",
}


def normalize_ws(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip())


def load_repo_lines(repo_dir: Path, rel_path: str, cache: Dict[str, Optional[List[str]]]) -> Optional[List[str]]:
    if rel_path in cache:
        return cache[rel_path]
    if not rel_path or rel_path.startswith("/") or ".." in Path(rel_path).parts:
        cache[rel_path] = None
        return None
    full = (repo_dir / rel_path).resolve()
    try:
        full.relative_to(repo_dir.resolve())
    except ValueError:
        cache[rel_path] = None
        return None
    if not full.is_file():
        cache[rel_path] = None
        return None
    try:
        lines = full.read_bytes().decode("utf-8", errors="replace").splitlines()
    except OSError:
        cache[rel_path] = None
        return None
    cache[rel_path] = lines
    return lines


def verify_evidence_item(
    repo_dir: Path,
    cid: str,
    item: Any,
    cache: Dict[str, Optional[List[str]]],
) -> List[str]:
    errors: List[str] = []
    if not isinstance(item, dict):
        return [f"[{cid}] evidence item must be an object"]
    rel_path = item.get("path")
    line_no = item.get("line")
    quote = item.get("quote", "")

    if not isinstance(rel_path, str) or not rel_path.strip():
        return [f"[{cid}] evidence.path must be a non-empty relative path"]
    if not isinstance(line_no, int) or isinstance(line_no, bool) or line_no < 1:
        return [f"[{cid}] evidence.line for {rel_path} must be a positive integer (got {line_no!r})"]

    lines = load_repo_lines(repo_dir, rel_path, cache)
    if lines is None:
        return [f"[{cid}] evidence.path does not exist or is not a readable file in repo: {rel_path}"]
    if len(lines) == 0:
        if line_no != 1:
            return [f"[{cid}] evidence.line {line_no} out of bounds for empty file {rel_path}"]
        return []
    if line_no > len(lines):
        return [f"[{cid}] evidence.line {line_no} exceeds line count ({len(lines)}) of {rel_path}"]

    if isinstance(quote, str) and quote.strip():
        norm_quote = normalize_ws(quote)
        # Allow matching exact line or +/- 1 neighbor line to tolerate minor line shifts
        window_start = max(0, line_no - 2)
        window_end = min(len(lines), line_no + 1)
        window_lines = [normalize_ws(l) for l in lines[window_start:window_end]]
        joined_window = " ".join(window_lines)
        if norm_quote not in joined_window and not any(norm_quote in wl for wl in window_lines):
            # Also handle truncated quotes with trailing "..."
            trimmed = norm_quote.rstrip(".").strip()
            if not trimmed or (trimmed not in joined_window and not any(trimmed in wl for wl in window_lines)):
                actual_preview = lines[line_no - 1].strip()[:120]
                errors.append(
                    f"[{cid}] quote mismatch at {rel_path}:{line_no} — quoted {quote!r}, actual line: {actual_preview!r}"
                )
    return errors


def validate_assessment(
    repo_dir: Path,
    evidence: Dict[str, Any],
    assessment: Dict[str, Any],
) -> Tuple[List[str], List[str]]:
    """Return (errors, warnings)."""
    errors: List[str] = []
    warnings: List[str] = []
    file_cache: Dict[str, Optional[List[str]]] = {}

    if not isinstance(assessment, dict):
        return (["assessment.json root must be a JSON object"], [])

    # 1. Repo identity match
    ev_repo = evidence.get("repo", {})
    as_repo = assessment.get("repo", {})
    if not isinstance(as_repo, dict):
        errors.append("assessment.repo must be an object")
    else:
        if as_repo.get("name") != ev_repo.get("name"):
            errors.append(f"repo.name mismatch: assessment={as_repo.get('name')!r}, evidence={ev_repo.get('name')!r}")
        if as_repo.get("commit") != ev_repo.get("commit"):
            errors.append(f"repo.commit mismatch: assessment={as_repo.get('commit')!r}, evidence={ev_repo.get('commit')!r}")

    # Guard: scores/grade must not be hand-written by agent
    for forbidden in ("score", "total_score", "grade", "dimensions"):
        if forbidden in assessment:
            warnings.append(f"assessment.json contains '{forbidden}' — scores are always computed by render.py")

    # 2. Checks completeness & schema
    checks = assessment.get("checks")
    if not isinstance(checks, list):
        errors.append("assessment.checks must be a list")
        return (errors, warnings)

    seen_ids: Set[str] = set()
    by_id: Dict[str, Dict[str, Any]] = {}
    for idx, ch in enumerate(checks):
        if not isinstance(ch, dict):
            errors.append(f"checks[{idx}] must be an object")
            continue
        cid = ch.get("id")
        if cid not in CHECK_MAP:
            errors.append(f"checks[{idx}] has unknown check id: {cid!r}")
            continue
        if cid in seen_ids:
            errors.append(f"duplicate check id: {cid}")
            continue
        seen_ids.add(cid)
        by_id[cid] = ch

        status = ch.get("status")
        method = ch.get("method")
        confidence = ch.get("confidence")
        note = ch.get("note")
        ev_list = ch.get("evidence")
        searched = ch.get("searched")

        if status not in VALID_STATUSES:
            errors.append(f"[{cid}] invalid status: {status!r}")
        if method not in VALID_METHODS:
            errors.append(f"[{cid}] invalid method: {method!r}")
        if confidence not in VALID_CONFIDENCES:
            errors.append(f"[{cid}] invalid confidence: {confidence!r}")
        if not isinstance(note, str) or not note.strip():
            errors.append(f"[{cid}] note must be a non-empty string")
        if not isinstance(ev_list, list):
            errors.append(f"[{cid}] evidence must be a list")
            ev_list = []
        if not isinstance(searched, list):
            errors.append(f"[{cid}] searched must be a list")
            searched = []

        # Evidence presence requirements
        if status in ("pass", "partial") and len(ev_list) == 0:
            errors.append(f"[{cid}] status='{status}' requires at least one verified evidence entry")
        if status in ("fail", "na") and len(ev_list) == 0 and len(searched) == 0:
            errors.append(f"[{cid}] status='{status}' without evidence must list searched paths")

        # Verify every evidence entry against real repo files
        for eitem in ev_list:
            errors.extend(verify_evidence_item(repo_dir, cid, eitem, file_cache))

    expected_ids = {c["id"] for c in CHECKS}
    missing = sorted(expected_ids - seen_ids)
    if missing:
        errors.append(f"missing check IDs ({len(missing)}): {', '.join(missing)}")

    # 3. Rubric invariants
    if "A1" in by_id and by_id["A1"].get("status") == "fail":
        for dep_id in ("A2", "A4", "A5"):
            if dep_id in by_id and by_id[dep_id].get("status") == "pass":
                errors.append(f"[{dep_id}] cannot be 'pass' when A1 is 'fail' (max allowed is 'partial')")

    script_checks = evidence.get("script_checks", {})
    if isinstance(script_checks, dict):
        for cid in sorted(STRICT_SCRIPT_CHECKS):
            if cid in by_id and cid in script_checks:
                expected_status = script_checks[cid].get("status")
                actual_status = by_id[cid].get("status")
                if actual_status != expected_status:
                    errors.append(
                        f"[{cid}] pure-script check status mismatch: assessment={actual_status!r}, collect.py={expected_status!r}"
                    )

    # 4. Predictions
    preds = assessment.get("prediction")
    check_id_re = re.compile(r"\b([A-F][1-6])\b")
    if not isinstance(preds, list) or len(preds) != 3:
        errors.append("prediction must be a list of exactly 3 items")
    else:
        for i, p in enumerate(preds):
            if not isinstance(p, str) or not p.strip():
                errors.append(f"prediction[{i}] must be a non-empty string")
                continue
            refs = [m for m in check_id_re.findall(p) if m in CHECK_MAP]
            if not refs:
                errors.append(f"prediction[{i}] must reference at least one valid check ID (e.g. A1, B2)")

    # 5. Top fixes
    fixes = assessment.get("top_fixes")
    has_non_pass = any(by_id[c].get("status") in ("fail", "partial") for c in by_id)
    if not isinstance(fixes, list):
        errors.append("top_fixes must be a list")
    else:
        if has_non_pass and len(fixes) == 0:
            errors.append("top_fixes cannot be empty when there are failed or partial checks")
        if len(fixes) > 5:
            errors.append(f"top_fixes should have at most 5 items (got {len(fixes)})")
        for i, fx in enumerate(fixes):
            if not isinstance(fx, dict):
                errors.append(f"top_fixes[{i}] must be an object")
                continue
            for field in ("title", "why", "how"):
                if not isinstance(fx.get(field), str) or not fx.get(field, "").strip():
                    errors.append(f"top_fixes[{i}].{field} must be a non-empty string")
            if fx.get("effort") not in VALID_EFFORTS:
                errors.append(f"top_fixes[{i}].effort must be one of {VALID_EFFORTS}")
            fchecks = fx.get("checks")
            if not isinstance(fchecks, list) or not fchecks or any(c not in CHECK_MAP for c in fchecks):
                errors.append(f"top_fixes[{i}].checks must be a non-empty list of valid check IDs")

    # 6. Security notices propagation
    ev_notices = evidence.get("security_notices", [])
    as_notices = assessment.get("security_notices", [])
    if ev_notices and (not isinstance(as_notices, list) or len(as_notices) < len(ev_notices)):
        errors.append(
            f"evidence.json flagged {len(ev_notices)} security_notices (prompt-injection risk), "
            f"but assessment.json recorded {len(as_notices) if isinstance(as_notices, list) else 0}"
        )

    return errors, warnings


def validate_draft(draft_path: Path, evidence: Dict[str, Any]) -> Tuple[List[str], List[str]]:
    errors: List[str] = []
    warnings: List[str] = []
    if not draft_path.is_file():
        return ([f"draft file does not exist: {draft_path}"], [])

    text = draft_path.read_text(encoding="utf-8")
    lines = text.splitlines()
    if len(lines) == 0:
        return (["draft file is empty"], [])
    if len(lines) > 150:
        errors.append(f"draft exceeds 150-line limit ({len(lines)} lines)")

    # Check source attribution comments or 待补充 markers on bullet items
    source_re = re.compile(r"<!--\s*来源[:：].+?-->")
    tbd_re = re.compile(r"待补充")
    unattributed: List[int] = []
    in_code = False
    for idx, line in enumerate(lines, start=1):
        stripped = line.strip()
        if stripped.startswith("```"):
            in_code = not in_code
            continue
        if in_code:
            continue
        if re.match(r"^[-*]\s+", stripped):
            if not source_re.search(stripped) and not tbd_re.search(stripped):
                unattributed.append(idx)

    if unattributed:
        errors.append(
            f"draft has {len(unattributed)} bullet line(s) without '<!-- 来源：... -->' or '待补充' (lines: {unattributed[:8]})"
        )

    # Check fenced code commands are traceable to evidence commands or files
    commands_map = evidence.get("found", {}).get("commands", {})
    known_tokens: Set[str] = set()
    if isinstance(commands_map, dict):
        for src_name, val in commands_map.items():
            known_tokens.add(src_name.lower())
            if isinstance(val, dict):
                for k, v in val.items():
                    known_tokens.add(str(k).lower())
                    if isinstance(v, dict):
                        for sk in v.keys():
                            known_tokens.add(str(sk).lower())
                    elif isinstance(v, list):
                        for item in v:
                            known_tokens.add(str(item).lower())
                    else:
                        known_tokens.add(str(v).lower())
            elif isinstance(val, list):
                for item in val:
                    known_tokens.add(str(item).lower())

    in_code = False
    code_lines: List[Tuple[int, str]] = []
    for idx, line in enumerate(lines, start=1):
        stripped = line.strip()
        if stripped.startswith("```"):
            in_code = not in_code
            continue
        if in_code and stripped and not stripped.startswith("#"):
            code_lines.append((idx, stripped))

    if code_lines and not known_tokens:
        # Check if commands mention scripts that actually exist in repo tree or have explicit source
        for idx, cline in code_lines:
            if not tbd_re.search(cline) and "python3" not in cline and "git " not in cline:
                warnings.append(f"draft code line {idx} ({cline!r}) has no build config in evidence.json — verify manually")

    return errors, warnings


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Validate assessment.json (and optional AGENTS.md draft) against repo.")
    parser.add_argument("--repo", required=True, help="Path to target repository used for read-only line verification.")
    parser.add_argument("--evidence", required=True, help="Path to evidence.json.")
    parser.add_argument("--assessment", required=True, help="Path to assessment.json.")
    parser.add_argument("--draft", default=None, help="Optional path to drafts/AGENTS.md.")
    args = parser.parse_args(argv)

    repo_dir = Path(args.repo).expanduser().resolve()
    if not repo_dir.is_dir():
        print(f"ERROR: repo directory not found: {repo_dir}", file=sys.stderr)
        return 1

    try:
        evidence = json.loads(Path(args.evidence).read_text(encoding="utf-8"))
        assessment = json.loads(Path(args.assessment).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"ERROR: failed to read JSON: {exc}", file=sys.stderr)
        return 1

    errors, warnings = validate_assessment(repo_dir, evidence, assessment)
    if args.draft:
        d_err, d_warn = validate_draft(Path(args.draft), evidence)
        errors.extend(d_err)
        warnings.extend(d_warn)

    scores = compute_scores(assessment.get("checks", [])) if isinstance(assessment.get("checks"), list) else {}

    result = {
        "valid": len(errors) == 0,
        "error_count": len(errors),
        "warning_count": len(warnings),
        "errors": errors,
        "warnings": warnings,
        "computed_scores": scores,
    }
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if len(errors) == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
