import json
import os
import re
from typing import Any, Dict, List

from dotenv import load_dotenv

from common.deepseek_client import deepseek_generate_json
from kg.vector_retrieval import search_kg_semantic, search_project_semantic

load_dotenv()


def _env_int(name: str, default: int, lower: int, upper: int) -> int:
    raw = str(os.getenv(name, str(default))).strip()
    try:
        value = int(raw)
    except Exception:
        value = default
    return max(lower, min(value, upper))


def _safe_text(value: Any) -> str:
    return str(value or "").strip()


def _trim_text(value: Any, limit: int = 120) -> str:
    text = re.sub(r"\s+", " ", _safe_text(value))
    if len(text) <= limit:
        return text
    return text[: max(0, limit - 1)].rstrip() + "…"


def _clamp_score_5(value: Any) -> float:
    try:
        score = float(value)
    except Exception:
        score = 0.0
    return max(0.0, min(score, 5.0))


def _dedupe_lines(rows: List[str], limit: int) -> List[str]:
    result: List[str] = []
    seen = set()
    for row in rows:
        clean = _trim_text(row, 220)
        norm = re.sub(r"\s+", "", clean)
        if not clean or norm in seen:
            continue
        result.append(clean)
        seen.add(norm)
        if len(result) >= limit:
            break
    return result


def _format_project_snippet(label: str, text: str, max_chars: int = 120) -> str:
    snippet = _trim_text(text, max_chars)
    tag = _safe_text(label)
    if tag:
        return f"[{tag}] {snippet}"
    return snippet


def _project_quotes(
    artifact_content: str,
    query: str,
    *,
    extra_keywords: List[str],
    top_k: int = 2,
) -> List[str]:
    hits = search_project_semantic(
        artifact_content,
        query,
        extra_keywords=[item for item in extra_keywords if _safe_text(item)],
        top_k=top_k,
    )
    rows = [
        _format_project_snippet(str(item.get("label", "")).strip(), str(item.get("text", "")).strip(), 120)
        for item in hits
        if _safe_text(item.get("text"))
    ]
    return _dedupe_lines(rows, top_k)


def _issue_reason(issue: Dict[str, Any]) -> str:
    return (
        _safe_text(issue.get("llm_reason"))
        or _safe_text(issue.get("reason"))
        or _safe_text(issue.get("description"))
        or "当前规则命中说明不足"
    )


def _target_score(current_score: float) -> float:
    target = max(current_score + 0.8, 3.5)
    return round(min(5.0, target), 1)


def _build_grounding_package(
    artifact_content: str,
    issues: List[Dict[str, Any]],
    initial_score: Dict[str, Any],
    fix_suggestions_detail: List[Dict[str, Any]],
    text_digest: Dict[str, Any],
) -> Dict[str, Any]:
    dim_details = initial_score.get("dimension_details", []) if isinstance(initial_score, dict) else []
    weakest_dimensions: List[Dict[str, Any]] = []
    if isinstance(dim_details, list):
        sorted_details = sorted(
            [
                item for item in dim_details
                if isinstance(item, dict) and _safe_text(item.get("name"))
            ],
            key=lambda item: (
                _clamp_score_5(item.get("estimated_score_5", item.get("estimated_score", item.get("score", 0.0)))),
                _clamp_score_5(item.get("score", 0.0)),
            ),
        )
        for detail in sorted_details[:3]:
            name = _safe_text(detail.get("name"))
            missing_evidence = [
                _safe_text(item) for item in detail.get("missing_evidence", [])
                if _safe_text(item)
            ][:3]
            evidence_trace = [
                _safe_text(item) for item in detail.get("evidence_trace", [])
                if _safe_text(item)
            ][:2]
            matched_keywords = [
                _safe_text(item) for item in detail.get("matched_keywords", [])
                if _safe_text(item)
            ][:3]
            quotes = _project_quotes(
                artifact_content,
                " ".join([name] + missing_evidence[:2] + evidence_trace[:1]),
                extra_keywords=matched_keywords + missing_evidence[:2] + [name],
                top_k=2,
            )
            weakest_dimensions.append(
                {
                    "name": name,
                    "estimated_score_5": round(
                        _clamp_score_5(detail.get("estimated_score_5", detail.get("estimated_score", detail.get("score", 0.0)))),
                        2,
                    ),
                    "target_score_5": _target_score(
                        _clamp_score_5(detail.get("estimated_score_5", detail.get("estimated_score", detail.get("score", 0.0))))
                    ),
                    "missing_evidence": missing_evidence,
                    "fix_24h": _safe_text(detail.get("fix_24h") or detail.get("minimal_fix_24h")),
                    "fix_72h": _safe_text(detail.get("fix_72h") or detail.get("minimal_fix_72h")),
                    "evidence_trace": evidence_trace,
                    "project_quotes": quotes,
                }
            )

    top_issues: List[Dict[str, Any]] = []
    top_issue_rows = (issues or [])[:3]
    fix_rows = (fix_suggestions_detail or [])[:3]
    for idx, issue in enumerate(top_issue_rows):
        fix = fix_rows[idx] if idx < len(fix_rows) and isinstance(fix_rows[idx], dict) else {}
        rule_id = _safe_text(issue.get("rule_id")) or _safe_text(fix.get("rule_id"))
        reason = _issue_reason(issue)
        issue_name = _safe_text(issue.get("name") or fix.get("rule_name"))
        quotes = _project_quotes(
            artifact_content,
            " ".join([rule_id, issue_name, reason]),
            extra_keywords=[
                issue_name,
                rule_id,
                reason,
                _safe_text(issue.get("problem_anchor")),
                _safe_text(issue.get("problem_quote")),
            ],
            top_k=1,
        )
        top_issues.append(
            {
                "rule_id": rule_id,
                "name": issue_name,
                "severity": _safe_text(issue.get("severity") or fix.get("severity")) or "中",
                "reason": reason,
                "problem_anchor": _safe_text(issue.get("problem_anchor") or issue.get("problem_quote") or fix.get("problem_anchor")),
                "fix_direction": _safe_text(fix.get("fix_direction") or issue.get("fix_direction")),
                "actions_24h": [
                    _safe_text(item) for item in fix.get("actions_24h", [])
                    if _safe_text(item)
                ][:2],
                "actions_72h": [
                    _safe_text(item) for item in fix.get("actions_72h", [])
                    if _safe_text(item)
                ][:2],
                "project_quote": quotes[0] if quotes else "",
            }
        )

    query_terms: List[str] = []
    for item in weakest_dimensions:
        query_terms.extend(
            [
                _safe_text(item.get("name")),
                *[_safe_text(v) for v in item.get("missing_evidence", [])[:2]],
            ]
        )
    for item in top_issues:
        query_terms.extend(
            [
                _safe_text(item.get("rule_id")),
                _safe_text(item.get("name")),
                _safe_text(item.get("fix_direction")),
            ]
        )
    query_text = " ".join([item for item in query_terms if item][:16])
    kg_hits = search_kg_semantic(
        query_text,
        track="所有赛道",
        top_k=6,
        allowed_types=["concept", "method", "case", "rule", "evidence", "rubricitem"],
    ) if query_text else []
    project_hits = search_project_semantic(
        artifact_content,
        query_text,
        extra_keywords=[item for item in query_terms if item][:18],
        top_k=4,
    ) if query_text else []

    return {
        "competition_name": _safe_text(initial_score.get("competition_name") or initial_score.get("competition_template_name")),
        "weighted_total_100": round(float(initial_score.get("weighted_total_100", 0.0) or 0.0), 2) if isinstance(initial_score, dict) else 0.0,
        "weakest_dimensions": weakest_dimensions,
        "top_issues": top_issues,
        "kg_hits": [
            {
                "type": _safe_text(item.get("type")),
                "name": _safe_text(item.get("name")),
                "summary": _trim_text(item.get("summary"), 100),
                "score": round(float(item.get("score", 0.0) or 0.0), 4),
            }
            for item in kg_hits[:6]
        ],
        "project_hits": [
            {
                "label": _safe_text(item.get("label")),
                "quote": _format_project_snippet(_safe_text(item.get("label")), _safe_text(item.get("text")), 120),
            }
            for item in project_hits[:4]
            if _safe_text(item.get("text"))
        ],
        "headings": [
            _safe_text(item) for item in ((text_digest or {}).get("headings", []) if isinstance(text_digest, dict) else [])
            if _safe_text(item)
        ][:8],
    }


def _fallback_next_step(grounding: Dict[str, Any]) -> str:
    weakest = grounding.get("weakest_dimensions", []) if isinstance(grounding, dict) else []
    top_issues = grounding.get("top_issues", []) if isinstance(grounding, dict) else []
    kg_hits = grounding.get("kg_hits", []) if isinstance(grounding, dict) else []
    project_hits = grounding.get("project_hits", []) if isinstance(grounding, dict) else []
    headings = grounding.get("headings", []) if isinstance(grounding, dict) else []
    competition_name = _safe_text(grounding.get("competition_name"))
    total_score = float(grounding.get("weighted_total_100", 0) or 0)

    next_lines = []
    if top_issues:
        issue = top_issues[0]
        issue_rule = _safe_text(issue.get("rule_id"))
        issue_name = _safe_text(issue.get("name"))
        issue_reason = _trim_text(issue.get("reason"), 80)
        issue_fix = _safe_text(issue.get("fix_direction"))
        next_lines.append(
            f"1. 先处理规则 `{issue_rule}`（{issue_name}）：{issue_reason}。"
            + (f"修复方向：{issue_fix}。" if issue_fix else "")
        )
        actions_24h = issue.get("actions_24h", [])
        if isinstance(actions_24h, list) and actions_24h:
            next_lines.append(f"2. 具体动作：{'；'.join([_safe_text(a) for a in actions_24h[:2]])}。")
            dim_start = 3
        else:
            dim_start = 2
    else:
        dim_start = 1

    for idx, item in enumerate(weakest[:2], start=dim_start):
        dim_name = _safe_text(item.get("name"))
        missing = item.get("missing_evidence", []) if isinstance(item.get("missing_evidence", []), list) else []
        missing_names = "、".join([_safe_text(v) for v in missing[:2] if _safe_text(v)])
        if missing_names:
            next_lines.append(f"{idx}. 维度「{dim_name}」缺失{missing_names}，先补齐这些证据以支撑结论。")
        else:
            fix_24h = _safe_text(item.get("fix_24h"))
            if fix_24h:
                next_lines.append(f"{idx}. 维度「{dim_name}」：{fix_24h}。")
            else:
                quotes = item.get("project_quotes", [])
                if isinstance(quotes, list) and quotes:
                    next_lines.append(f"{idx}. 维度「{dim_name}」：基于现有内容「{_trim_text(quotes[0], 60)}」，需要补充量化数据或来源引用。")
                else:
                    next_lines.append(f"{idx}. 维度「{dim_name}」：检查该维度下所有结论是否有对应的数据、样本或页码支撑。")

    if len(next_lines) < 3:
        for heading in headings[:1]:
            next_lines.append(f"{len(next_lines) + 1}. 检查「{heading}」章节中的表述，删除无法被数据或事实验证的定性描述。")
    while len(next_lines) < 3:
        next_lines.append(f"{len(next_lines) + 1}. 对照评分规则逐条排查，将无来源支撑的结论改写为可验证的定量表述。")

    estimated_lines = []
    missing_lines = []
    plan24_lines = []
    plan72_lines = []
    evidence_lines = []
    risk_lines = []

    for idx, item in enumerate(weakest[:3], start=1):
        dim_name = _safe_text(item.get("name")) or f"维度{idx}"
        current = _clamp_score_5(item.get("estimated_score_5"))
        target = _clamp_score_5(item.get("target_score_5"))
        gap_detail = ""
        missing = item.get("missing_evidence", []) if isinstance(item.get("missing_evidence", []), list) else []
        missing_names = "、".join([_safe_text(v) for v in missing[:2] if _safe_text(v)])
        if missing_names:
            gap_detail = f"，因为缺少{missing_names}"
        elif current < 2.5:
            gap_detail = "，因为当前几乎没有可支撑结论的证据"
        estimated_lines.append(f"- {dim_name}：当前 {current:.1f}/5，下一版目标 {target:.1f}/5{gap_detail}。")

        missing_text = "；".join([_safe_text(v) for v in missing[:3] if _safe_text(v)])
        if missing_text:
            missing_lines.append(f"- {dim_name}：{missing_text}")
        else:
            quotes = item.get("project_quotes", []) if isinstance(item.get("project_quotes", []), list) else []
            if quotes:
                missing_lines.append(f"- {dim_name}：当前有内容「{_trim_text(quotes[0], 50)}」，但缺少量化数据来源和页码索引")
            else:
                missing_lines.append(f"- {dim_name}：该维度在项目文本中缺乏可引用的证据段落")

        fix_24h = _safe_text(item.get("fix_24h"))
        if fix_24h:
            plan24_lines.append(f"- P{idx}：{dim_name}：{fix_24h}")
        else:
            if missing_names:
                plan24_lines.append(f"- P{idx}：{dim_name}：在项目文本的对应章节中补充{missing_names}的具体内容，并标注来源")
            else:
                plan24_lines.append(f"- P{idx}：{dim_name}：将现有定性结论改写为带数据来源的定量表述")

        fix_72h = _safe_text(item.get("fix_72h"))
        if fix_72h:
            plan72_lines.append(f"- D{idx}：{dim_name}：{fix_72h}")
        else:
            plan72_lines.append(f"- D{idx}：{dim_name}：整理完整的原始附件、数据表和页码索引，确保每个结论可溯源")

        for quote in item.get("project_quotes", []) if isinstance(item.get("project_quotes", []), list) else []:
            evidence_lines.append(f"- {dim_name}已有内容：{quote}")

    for issue in top_issues[:3]:
        rule_id = _safe_text(issue.get("rule_id"))
        issue_name = _safe_text(issue.get("name"))
        reason = _trim_text(issue.get("reason"), 80)
        anchor = _safe_text(issue.get("problem_anchor"))
        risk_text = f"- 规则 `{rule_id}`（{issue_name}）"
        if anchor:
            risk_text += f"：项目文本中「{anchor}」部分{reason}，如不修复评审将认定该问题缺少可信支撑。"
        else:
            risk_text += f"：{reason}，如不修复评审将认定该问题缺少可信支撑。"
        risk_lines.append(risk_text)
        actions_24h = issue.get("actions_24h", []) if isinstance(issue.get("actions_24h", []), list) else []
        for action in actions_24h[:1]:
            risk_lines.append(f"  ↳ 24h内可执行：{_safe_text(action)}")

    for hit in kg_hits[:3]:
        hit_name = _safe_text(hit.get("name"))
        hit_type = _safe_text(hit.get("type"))
        hit_summary = _safe_text(hit.get("summary"))
        if hit_name and hit_summary:
            evidence_lines.append(f"- {hit_type}参考：「{hit_name}」— {hit_summary}")
        elif hit_name:
            evidence_lines.append(f"- {hit_type}参考：「{hit_name}」")

    for hit in project_hits[:2]:
        quote = _safe_text(hit.get("quote"))
        if quote:
            evidence_lines.append(f"- 项目原文片段：{quote}")

    evidence_lines = _dedupe_lines(evidence_lines, 8)
    risk_lines = _dedupe_lines(risk_lines, 6)

    header = "### 下一步建议"
    if competition_name:
        header += f"（{competition_name}，当前总分 {total_score:.1f}/100）"

    return (
        header + "\n"
        + "\n".join(next_lines)
        + "\n\n### Estimated Score\n"
        + ("\n".join(estimated_lines) if estimated_lines else "- 暂无逐维度评分预测，请先完成评分")
        + "\n\n### Missing Evidence\n"
        + ("\n".join(missing_lines) if missing_lines else "- 暂无证据缺口分析，请先完成评分")
        + "\n\n### 24小时执行计划\n"
        + ("\n".join(plan24_lines) if plan24_lines else "- P1：对照最低分维度，在对应章节补充数据来源和页码索引")
        + "\n\n### 72小时执行计划\n"
        + ("\n".join(plan72_lines) if plan72_lines else "- D1：整理完整原始附件和数据表，确保每个结论可溯源")
        + "\n\n### 关键证据清单\n"
        + ("\n".join(evidence_lines) if evidence_lines else "- 暂无证据清单，请先完成评分以获取具体建议")
        + "\n\n### 风险提醒\n"
        + ("\n".join(risk_lines) if risk_lines else "- 如不补齐证据链，低分维度在下一轮复评中仍会被持续扣分。")
    )


def _coerce_section_list(payload: Dict[str, Any], key: str, limit: int) -> List[str]:
    value = payload.get(key, [])
    if not isinstance(value, list):
        return []
    rows = [_safe_text(item) for item in value if _safe_text(item)]
    return _dedupe_lines(rows, limit)


def _render_markdown_sections(payload: Dict[str, Any]) -> str:
    next_lines = _coerce_section_list(payload, "next_step", 4)
    estimated_lines = _coerce_section_list(payload, "estimated_score", 4)
    missing_lines = _coerce_section_list(payload, "missing_evidence", 4)
    plan24_lines = _coerce_section_list(payload, "plan_24h", 5)
    plan72_lines = _coerce_section_list(payload, "plan_72h", 5)
    evidence_lines = _coerce_section_list(payload, "evidence_checklist", 6)
    risk_lines = _coerce_section_list(payload, "risk_alert", 4)

    if len(next_lines) < 2 or not plan24_lines or not plan72_lines or not evidence_lines:
        return ""

    numbered_next = [
        line if re.match(r"^\d+\.", line) else f"{idx}. {line}"
        for idx, line in enumerate(next_lines, start=1)
    ]
    bullet_24 = [line if line.startswith("-") else f"- {line}" for line in plan24_lines]
    bullet_72 = [line if line.startswith("-") else f"- {line}" for line in plan72_lines]
    bullet_est = [line if line.startswith("-") else f"- {line}" for line in estimated_lines]
    bullet_missing = [line if line.startswith("-") else f"- {line}" for line in missing_lines]
    bullet_evidence = [line if line.startswith("-") else f"- {line}" for line in evidence_lines]
    bullet_risk = [line if line.startswith("-") else f"- {line}" for line in risk_lines]

    blocks = ["### 下一步建议", "\n".join(numbered_next)]
    if bullet_est:
        blocks.extend(["", "### Estimated Score", "\n".join(bullet_est)])
    if bullet_missing:
        blocks.extend(["", "### Missing Evidence", "\n".join(bullet_missing)])
    blocks.extend(
        [
            "",
            "### 24小时执行计划",
            "\n".join(bullet_24),
            "",
            "### 72小时执行计划",
            "\n".join(bullet_72),
            "",
            "### 关键证据清单",
            "\n".join(bullet_evidence),
            "",
            "### 风险提醒",
            "\n".join(bullet_risk or ["- 如不补齐证据链，下一轮复评仍会持续扣分。"]),
        ]
    )
    return "\n".join(blocks).strip()


def generate_next_step_advice(
    artifact_content: str,
    issues: List[Dict[str, Any]],
    initial_score: Dict[str, Any],
    fix_suggestions_detail: List[Dict[str, Any]],
    text_digest: Dict[str, Any],
) -> Dict[str, Any]:
    timeout = _env_int("NEXT_STEP_TIMEOUT", 180, 20, 300)
    grounding = _build_grounding_package(
        artifact_content=artifact_content,
        issues=issues,
        initial_score=initial_score,
        fix_suggestions_detail=fix_suggestions_detail,
        text_digest=text_digest,
    )
    fallback_markdown = _fallback_next_step(grounding)

    prompt = (
        "你是创业项目修复教练。现在不要重新阅读全文，只能基于给定的 grounding JSON 输出 JSON。\n"
        "你的任务是把规则/评分/检索结果整理成更像老师的修复建议，但不能杜撰事实。\n"
        "只输出 JSON 对象，不要输出任何额外说明。\n"
        "JSON 格式：\n"
        "{"
        "\"next_step\":[\"...\"],"
        "\"estimated_score\":[\"...\"],"
        "\"missing_evidence\":[\"...\"],"
        "\"plan_24h\":[\"...\"],"
        "\"plan_72h\":[\"...\"],"
        "\"evidence_checklist\":[\"...\"],"
        "\"risk_alert\":[\"...\"]"
        "}\n"
        "要求：\n"
        "1) next_step 固定 3 条，写明先修什么、为什么先修。\n"
        "2) estimated_score 按最低分维度给 2-3 条，格式类似“痛点发现：当前 2.1/5，下一版目标 3.4/5，因为……”\n"
        "3) missing_evidence 按最低分维度给 2-3 条，必须具体到缺什么材料或数据。\n"
        "4) plan_24h 写 3-4 条，必须能在 24 小时内完成，尽量带 P0/P1/P2。\n"
        "5) plan_72h 写 3-4 条，必须按 D1/D2/D3 排序。\n"
        "6) evidence_checklist 写 3-6 条，只能列真正需要补的证据或最相关的方法/案例。\n"
        "7) risk_alert 写 2-4 条，明确“不修会怎样”。\n"
        "8) 全部内容必须引用 grounding 中出现过的维度、规则、证据或图谱命中。\n"
        f"grounding={json.dumps(grounding, ensure_ascii=False)}"
    )

    parsed, error = deepseek_generate_json(
        prompt=prompt,
        timeout=timeout,
    )
    if parsed is None:
        return {"content": fallback_markdown, "llm_error": error, "grounding": grounding}

    output = _render_markdown_sections(parsed)
    if not output:
        return {"content": fallback_markdown, "llm_error": "结构不完整，已回退", "grounding": grounding}
    return {"content": output, "llm_error": "", "grounding": grounding}
