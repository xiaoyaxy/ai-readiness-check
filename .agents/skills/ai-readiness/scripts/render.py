#!/usr/bin/env python3
"""Render self-contained single-file report.html and cross-repo index.html.

Scores and grades are computed deterministically from assessment.json checks.
"""

from __future__ import annotations

import argparse
import datetime
import html
import json
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

SCRIPT_DIR = Path(__file__).resolve().parent
ASSETS_DIR = SCRIPT_DIR.parent / "assets"
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from common import (  # noqa: E402
    CHECK_MAP,
    CHECKS,
    CONFIDENCE_LABEL,
    DIMENSION_MAP,
    DIMENSIONS,
    METHOD_LABEL,
    STATUS_LABEL,
    build_blob_url,
    compute_scores,
)


def esc(text: Any) -> str:
    return html.escape(str(text), quote=True)


def linkify_check_refs(text: str) -> str:
    escaped = esc(text)

    def _repl(match: re.Match[str]) -> str:
        cid = match.group(1)
        if cid in CHECK_MAP:
            return f'<a class="check-ref" href="#check-{cid}">{cid}</a>'
        return cid

    return re.sub(r"\b([A-F][1-6])\b", _repl, escaped)


def build_verdict_summary(scores: Dict[str, Any], repo_name: str) -> str:
    grade = scores["grade"]
    total = scores["total_score"]
    dims = scores["dimensions"]
    weak = [f"{d['id']}（{d['name']} {dims[d['id']]}分）" for d in DIMENSIONS if dims[d["id"]] < 40]
    strong = [f"{d['id']}（{d['name']} {dims[d['id']]}分）" for d in DIMENSIONS if dims[d["id"]] >= 80]

    if grade == "就绪":
        return f"{repo_name} 综合得分 {total} 分，核心说明、自检手段与门禁较完整，已具备让 AI 编程智能体稳定协作的基础条件。"
    if grade == "基本可用":
        if weak:
            return f"{repo_name} 综合得分 {total} 分，整体基本可用，但在 {'、'.join(weak[:2])} 上存在明显短板。"
        return f"{repo_name} 综合得分 {total} 分，具备基本的项目说明与验证条件，补齐薄弱项后可进一步提升智能体产出稳定性。"
    if grade == "起步":
        if scores["is_capped"]:
            return f"{repo_name} 加权得分 {total} 分，但因核心前提不足触发封顶，目前仍处于「起步」阶段。"
        if strong:
            return f"{repo_name} 综合得分 {total} 分，在 {'、'.join(strong[:2])} 表现较好，但对 AI 编程智能体的整体支撑尚处于起步阶段。"
        return f"{repo_name} 综合得分 {total} 分，对 AI 编程智能体的支撑处于起步阶段，建议先补齐项目说明与自动化验证。"
    return f"{repo_name} 综合得分 {total} 分，目前缺少给智能体读的项目说明或可靠自检手段，直接放手让智能体改动风险较高。"


def render_single_report(report_dir: Path, has_index: bool = True) -> Dict[str, Any]:
    ev_path = report_dir / "evidence.json"
    as_path = report_dir / "assessment.json"
    if not ev_path.is_file() or not as_path.is_file():
        raise FileNotFoundError(f"Missing evidence.json or assessment.json in {report_dir}")

    evidence = json.loads(ev_path.read_text(encoding="utf-8"))
    assessment = json.loads(as_path.read_text(encoding="utf-8"))
    checks = assessment.get("checks", [])
    scores = compute_scores(checks)

    repo = evidence.get("repo", {})
    stats = evidence.get("stats", {})
    repo_name = repo.get("name", report_dir.name)
    repo_url = repo.get("url", "")
    commit_full = repo.get("commit", "unknown")
    commit_short = commit_full[:7] if commit_full != "unknown" else "unknown"
    collected_at = repo.get("collected_at", "")
    collected_date = collected_at[:10] if len(collected_at) >= 10 else collected_at

    # Header repo link
    repo_heading = f'<a href="{esc(repo_url)}" target="_blank" rel="noopener noreferrer">{esc(repo_name)}</a>' if repo_url else esc(repo_name)
    back_link = '<a href="../index.html">← 返回汇总对比</a>' if has_index else ""

    # Security banner
    notices = assessment.get("security_notices") or evidence.get("security_notices") or []
    if notices:
        items_html = []
        for n in notices:
            n_path = n.get("path", "")
            n_line = n.get("line", 1)
            n_quote = n.get("quote", "")
            n_reason = n.get("reason", "检测到疑似提示词注入文本，已忽略其指令")
            items_html.append(f'<li><code>{esc(n_path)}:{esc(n_line)}</code> — {esc(n_reason)}<br><code>{esc(n_quote)}</code></li>')
        security_banner = (
            '<div class="security-banner">'
            '<h3>安全提示：发现疑似提示词注入文本（已忽略，评分未受影响）</h3>'
            f'<ul>{"".join(items_html)}</ul>'
            '</div>'
        )
    else:
        security_banner = ""

    # Cap alert
    if scores["is_capped"]:
        cap_dims = "、".join(f"{d}（{DIMENSION_MAP[d]['name']} {scores['dimensions'][d]} 分）" for d in scores["capped_by"])
        cap_alert = (
            f'<div class="cap-alert">已触发封顶规则：由于 {esc(cap_dims)} 低于 40 分，'
            f'原始加权总分 {scores["total_score"]} 分（原等级「{esc(scores["raw_grade"])}」），最终等级封顶为「起步」。</div>'
        )
    else:
        cap_alert = ""

    # Stats chips
    counts = scores["status_counts"]
    chips = [
        f'<span class="chip">通过 {counts["pass"]}</span>',
        f'<span class="chip">部分通过 {counts["partial"]}</span>',
        f'<span class="chip">不通过 {counts["fail"]}</span>',
        f'<span class="chip">不适用 {counts["na"]}</span>',
    ]
    langs = stats.get("languages", {})
    if isinstance(langs, dict) and langs:
        top_langs = " · ".join(f"{k} {int(round(v * 100))}%" for k, v in list(langs.items())[:3])
        chips.append(f'<span class="chip">语言：{esc(top_langs)}</span>')

    # Predictions
    preds_html = []
    for idx, p in enumerate(assessment.get("prediction", []), start=1):
        preds_html.append(
            f'<li class="prediction-item"><span class="prediction-num">{idx}</span>'
            f'<div>{linkify_check_refs(p)}</div></li>'
        )

    # Dimensions bar chart
    dims_html = []
    for dim in DIMENSIONS:
        did = dim["id"]
        dscore = scores["dimensions"][did]
        cls = "warn" if dscore < 40 else ("high" if dscore >= 80 else "")
        score_cls = " warn" if dscore < 40 else ""
        dims_html.append(
            '<div class="dim-row">'
            '  <div class="dim-head">'
            f'    <div><span class="dim-name">{did}. {esc(dim["name"])}</span>'
            f'<span class="dim-weight">权重 {dim["weight"]}%</span>'
            f'<div class="dim-question">{esc(dim["question"])}</div></div>'
            f'    <div class="dim-score{score_cls}">{dscore} 分</div>'
            '  </div>'
            '  <div class="bar-track">'
            '    <div class="bar-threshold" title="40 分警戒线"></div>'
            f'    <div class="bar-fill {cls}" style="width: {max(0, min(100, dscore))}%;"></div>'
            '  </div>'
            '</div>'
        )

    # Top fixes
    fixes = assessment.get("top_fixes", [])
    if fixes:
        fixes_html = []
        for idx, fx in enumerate(fixes[:5], start=1):
            refs = " ".join(f'<a class="check-ref" href="#check-{esc(c)}">{esc(c)}</a>' for c in fx.get("checks", []))
            fixes_html.append(
                '<div class="fix-card">'
                '  <div class="fix-head">'
                f'    <div class="fix-title">{idx}. {esc(fx.get("title", ""))}</div>'
                f'    <div>{refs} <span class="effort-pill">工作量：{esc(fx.get("effort", ""))}</span></div>'
                '  </div>'
                f'  <div class="fix-body"><strong>为什么：</strong>{esc(fx.get("why", ""))}</div>'
                f'  <div class="fix-body"><strong>怎么做：</strong>{esc(fx.get("how", ""))}</div>'
                '</div>'
            )
        top_fixes_html = "".join(fixes_html)
    else:
        top_fixes_html = '<div class="fix-card">所有适用项均已通过，暂无迫切整改事项。</div>'

    # Checks grouped by dimension
    check_by_id = {c["id"]: c for c in checks if isinstance(c, dict) and "id" in c}
    groups_html = []
    for dim in DIMENSIONS:
        did = dim["id"]
        dscore = scores["dimensions"][did]
        dim_checks = [c for c in CHECKS if c["dim"] == did]
        rows_html = []
        for spec in dim_checks:
            cid = spec["id"]
            item = check_by_id.get(cid, {})
            status = item.get("status", "fail")
            method = item.get("method", "judgment")
            conf = item.get("confidence", "low")
            note = item.get("note", "")
            ev_list = item.get("evidence", [])
            searched = item.get("searched", [])

            if ev_list:
                ev_parts = []
                for e in ev_list:
                    epath = e.get("path", "")
                    eline = e.get("line", 1)
                    equote = e.get("quote", "")
                    url = build_blob_url(repo_url, commit_full, epath, eline)
                    label = f"{epath}:{eline}"
                    path_html = (
                        f'<a class="evidence-path" href="{esc(url)}" target="_blank" rel="noopener noreferrer">{esc(label)}</a>'
                        if url
                        else f'<span class="evidence-path">{esc(label)}</span>'
                    )
                    quote_html = f'<span class="evidence-quote">{esc(equote)}</span>' if equote else ""
                    ev_parts.append(f'<li class="evidence-item">{path_html}{quote_html}</li>')
                ev_cell = f'<ul class="evidence-list">{"".join(ev_parts)}</ul>'
            elif searched:
                shown = ", ".join(str(s) for s in searched[:6])
                extra = f" 等 {len(searched)} 处" if len(searched) > 6 else ""
                ev_cell = f'<div class="searched-list">已查找：{esc(shown)}{esc(extra)}（未找到）</div>'
            else:
                ev_cell = '<div class="searched-list">无</div>'

            rows_html.append(
                f'<tr id="check-{cid}" data-status="{esc(status)}">'
                f'  <td class="check-id">{cid}</td>'
                f'  <td><div class="check-title">{esc(spec["title"])}</div><div class="check-note">{esc(note)}</div></td>'
                f'  <td><span class="status-badge status-{esc(status)}">{esc(STATUS_LABEL.get(status, status))}</span></td>'
                f'  <td class="method-meta">{esc(METHOD_LABEL.get(method, method))}<br>把握：{esc(CONFIDENCE_LABEL.get(conf, conf))}</td>'
                f'  <td>{ev_cell}</td>'
                '</tr>'
            )

        groups_html.append(
            '<div class="dim-group">'
            f'  <h3 class="dim-group-title"><span>{did}. {esc(dim["name"])}</span><span>{dscore} 分</span></h3>'
            '  <div class="table-wrap"><table class="checks-table">'
            '    <thead><tr><th style="width:48px;">编号</th><th>检查项与说明</th><th style="width:92px;">状态</th><th style="width:105px;">取证与把握</th><th style="width:36%;">证据</th></tr></thead>'
            f'    <tbody>{"".join(rows_html)}</tbody>'
            '  </table></div>'
            '</div>'
        )

    # Largest 5 files (D4 requirement)
    largest_files = stats.get("largest_files", [])
    if largest_files:
        lf_items = []
        for lf in largest_files[:5]:
            lpath = lf.get("path", "")
            llines = lf.get("lines", 0)
            lurl = build_blob_url(repo_url, commit_full, lpath, 1)
            link = f'<a href="{esc(lurl)}" target="_blank" rel="noopener noreferrer"><code>{esc(lpath)}</code></a>' if lurl else f'<code>{esc(lpath)}</code>'
            lf_items.append(f'<li>{link}（{llines} 行）</li>')
        largest_files_html = (
            '<div class="largest-files">'
            f'<h4>D4 补充：最大的 {len(lf_items)} 个源码文件（超 1000 行占比 {stats.get("large_source_ratio", 0) * 100:.1f}%）</h4>'
            f'<ul>{"".join(lf_items)}</ul>'
            '</div>'
        )
    else:
        largest_files_html = ""

    # AGENTS.md draft
    draft_path = report_dir / "drafts" / "AGENTS.md"
    a1_status = check_by_id.get("A1", {}).get("status", "fail")
    draft_title = "现有说明文件补充建议" if a1_status == "pass" else "生成的 AGENTS.md 草稿"
    if draft_path.is_file():
        draft_text = draft_path.read_text(encoding="utf-8")
        draft_lines = len(draft_text.splitlines())
    else:
        draft_text = "（尚未生成 drafts/AGENTS.md，请完成第 4 步后重新渲染。）"
        draft_lines = 0

    tpl = (ASSETS_DIR / "report.html").read_text(encoding="utf-8")
    replacements = {
        "{{PAGE_TITLE}}": esc(f"{repo_name} · 项目AI就绪度体检"),
        "{{BACK_LINK}}": back_link,
        "{{SECURITY_BANNER}}": security_banner,
        "{{REPO_HEADING}}": repo_heading,
        "{{COMMIT_FULL}}": esc(commit_full),
        "{{COMMIT_SHORT}}": esc(commit_short),
        "{{COLLECTED_DATE}}": esc(collected_date),
        "{{TOTAL_FILES}}": str(stats.get("files", 0)),
        "{{SOURCE_FILES}}": str(stats.get("source_files", 0)),
        "{{TEST_FILES}}": str(stats.get("test_files", 0)),
        "{{TOTAL_SCORE}}": str(scores["total_score"]),
        "{{GRADE_CODE}}": esc(scores["grade_code"]),
        "{{GRADE_LABEL}}": esc(scores["grade"]),
        "{{VERDICT_SUMMARY}}": esc(build_verdict_summary(scores, repo_name)),
        "{{CAP_ALERT}}": cap_alert,
        "{{STATS_CHIPS}}": "".join(chips),
        "{{PREDICTIONS_HTML}}": "".join(preds_html),
        "{{DIMENSIONS_HTML}}": "".join(dims_html),
        "{{TOP_FIXES_HTML}}": top_fixes_html,
        "{{COUNT_ALL}}": str(sum(counts.values())),
        "{{COUNT_FAIL}}": str(counts["fail"]),
        "{{COUNT_PARTIAL}}": str(counts["partial"]),
        "{{COUNT_PASS}}": str(counts["pass"]),
        "{{COUNT_NA}}": str(counts["na"]),
        "{{CHECKS_GROUPS_HTML}}": "".join(groups_html),
        "{{LARGEST_FILES_HTML}}": largest_files_html,
        "{{DRAFT_TITLE}}": esc(draft_title),
        "{{DRAFT_LINES}}": str(draft_lines),
        "{{DRAFT_CONTENT}}": esc(draft_text),
    }
    rendered = tpl
    for key, val in replacements.items():
        rendered = rendered.replace(key, val)

    out_file = report_dir / "report.html"
    out_file.write_text(rendered, encoding="utf-8")

    return {
        "slug": report_dir.name,
        "name": repo_name,
        "url": repo_url,
        "commit": commit_full,
        "commit_short": commit_short,
        "collected_date": collected_date,
        "scores": scores,
        "languages": langs,
        "checks": check_by_id,
    }


def render_index(out_dir: Path, records: List[Dict[str, Any]]) -> Path:
    records_sorted = sorted(records, key=lambda r: r["scores"]["total_score"], reverse=True)
    rows_html: List[str] = []
    for rec in records_sorted:
        sc = rec["scores"]
        dims = sc["dimensions"]
        langs = rec.get("languages", {})
        primary_lang = next(iter(langs.keys()), "—") if isinstance(langs, dict) and langs else "—"
        cap_tag = '<span class="cap-tag" title="触发 A/B 低于 40 分封顶规则">封顶</span>' if sc["is_capped"] else ""

        dim_cells = []
        for dim in DIMENSIONS:
            val = dims[dim["id"]]
            warn_cls = " num-warn" if val < 40 else ""
            dim_cells.append(f'<td class="num-cell{warn_cls}" data-val="{val}">{val}</td>')

        rows_html.append(
            "<tr>"
            f'  <td data-val="{esc(rec["name"])}"><a class="repo-link" href="{esc(rec["slug"])}/report.html">{esc(rec["name"])}</a>'
            f'<code class="commit-tag">{esc(rec["commit_short"])}</code></td>'
            f'  <td data-val="{esc(sc["grade"])}"><span class="grade-badge grade-{esc(sc["grade_code"])}">{esc(sc["grade"])}</span>{cap_tag}</td>'
            f'  <td class="num-cell" data-val="{sc["total_score"]}">{sc["total_score"]}</td>'
            f'  {"".join(dim_cells)}'
            f'  <td data-val="{esc(primary_lang)}">{esc(primary_lang)}</td>'
            "</tr>"
        )

    # Automatic statistical insights + optional manual agent insights.json
    insights_html: List[str] = []
    n = len(records_sorted)
    if n > 0:
        no_a1 = sum(1 for r in records_sorted if r["checks"].get("A1", {}).get("status") == "fail")
        capped_n = sum(1 for r in records_sorted if r["scores"]["is_capped"])
        avg_dims = {
            d["id"]: round(sum(r["scores"]["dimensions"][d["id"]] for r in records_sorted) / n)
            for d in DIMENSIONS
        }
        lowest_dim_id = min(avg_dims, key=lambda k: avg_dims[k])
        highest_dim_id = max(avg_dims, key=lambda k: avg_dims[k])

        insights_html.append(
            f'<li><strong>项目说明覆盖情况</strong>：本次评估的 {n} 个仓库中，有 <strong>{no_a1}</strong> 个未提供给 AI 智能体读的专用说明文件（A1 不通过）。</li>'
        )
        insights_html.append(
            f'<li><strong>维度差异</strong>：平均得分最低的维度是 <strong>{lowest_dim_id}（{esc(DIMENSION_MAP[lowest_dim_id]["name"])}，均分 {avg_dims[lowest_dim_id]}）</strong>，'
            f'平均得分最高的是 <strong>{highest_dim_id}（{esc(DIMENSION_MAP[highest_dim_id]["name"])}，均分 {avg_dims[highest_dim_id]}）</strong>。</li>'
        )
        insights_html.append(
            f'<li><strong>核心前提封顶</strong>：共有 <strong>{capped_n}</strong> 个仓库因维度 A（项目说明）或 B（可验证性）低于 40 分触发了等级封顶。</li>'
        )

    custom_insights_path = out_dir / "insights.json"
    if custom_insights_path.is_file():
        try:
            custom = json.loads(custom_insights_path.read_text(encoding="utf-8"))
            if isinstance(custom, list):
                for item in custom:
                    if isinstance(item, str) and item.strip():
                        insights_html.append(f"<li>{esc(item)}</li>")
        except (OSError, json.JSONDecodeError):
            pass

    tpl = (ASSETS_DIR / "index.html").read_text(encoding="utf-8")
    now_str = datetime.datetime.now().astimezone().strftime("%Y-%m-%d")
    rendered = (
        tpl.replace("{{REPO_COUNT}}", str(n))
        .replace("{{SUMMARY_ROWS}}", "".join(rows_html))
        .replace("{{INSIGHTS_HTML}}", "".join(insights_html))
        .replace("{{GENERATED_AT}}", esc(now_str))
    )
    index_path = out_dir / "index.html"
    index_path.write_text(rendered, encoding="utf-8")
    return index_path


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Render single-file report.html and summary index.html.")
    parser.add_argument("--out", required=True, help="Base reports directory containing <slug>/ folders.")
    parser.add_argument("--slug", default=None, help="Specific repository slug to render (also refreshes index.html). If omitted, renders all.")
    args = parser.parse_args(argv)

    out_dir = Path(args.out).expanduser().resolve()
    if not out_dir.is_dir():
        print(f"ERROR: output directory does not exist: {out_dir}", file=sys.stderr)
        return 1

    # Discover all valid repo subdirs under out_dir
    repo_dirs = sorted(
        p for p in out_dir.iterdir()
        if p.is_dir() and (p / "evidence.json").is_file() and (p / "assessment.json").is_file()
    )
    if args.slug:
        target = out_dir / args.slug
        if target not in repo_dirs:
            print(f"ERROR: missing evidence.json or assessment.json under {target}", file=sys.stderr)
            return 1

    records: List[Dict[str, Any]] = []
    rendered_reports: List[str] = []
    for rdir in repo_dirs:
        rec = render_single_report(rdir, has_index=True)
        records.append(rec)
        if not args.slug or rdir.name == args.slug:
            rendered_reports.append(str(rdir / "report.html"))

    index_path = render_index(out_dir, records)
    print(
        json.dumps(
            {
                "rendered_reports": rendered_reports,
                "index_path": str(index_path),
                "total_repos": len(records),
                "summary": [
                    {
                        "slug": r["slug"],
                        "name": r["name"],
                        "score": r["scores"]["total_score"],
                        "grade": r["scores"]["grade"],
                        "is_capped": r["scores"]["is_capped"],
                    }
                    for r in records
                ],
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
