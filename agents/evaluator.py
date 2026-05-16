import json
from typing import Any, Dict, List

from common.prompt_loader import render_prompt


def build_evaluator_prompt(context: Dict[str, Any], history: List[Dict[str, str]], question: str) -> str:
    dim_scores = context.get("dimension_scores", {}) if isinstance(context.get("dimension_scores", {}), dict) else {}
    dim_details = context.get("dimension_details", []) if isinstance(context.get("dimension_details", []), list) else []
    top_issues = context.get("top_issues", []) if isinstance(context.get("top_issues", []), list) else []
    score_total = float(context.get("score_total_100", 0) or 0)
    project_name = str(context.get("project_name", "当前项目"))
    student_name = str(context.get("student_name", "该学生"))

    weakest_lines = []
    for detail in dim_details[:6]:
        if not isinstance(detail, dict):
            continue
        name = str(detail.get("name", "")).strip()
        if not name:
            continue
        score_10 = float(detail.get("score", 0) or 0)
        missing = [str(v).strip() for v in (detail.get("missing_evidence", []) or detail.get("display_missing_evidence", []))[:3] if str(v).strip()]
        fix_24h = str(detail.get("fix_24h", "") or detail.get("display_fix_24h", "")).strip()
        rationale = str(detail.get("display_rationale", "") or detail.get("llm_reason", "")).strip()
        quote = str(detail.get("evidence_anchor_quote", "")).strip()
        weakest_lines.append(
            f"- 维度「{name}」：{score_10:.2f}/10"
            + (f"；缺失证据：{'、'.join(missing)}" if missing else "")
            + (f"；修复建议：{fix_24h[:80]}" if fix_24h else "")
            + (f"；评分理由：{rationale[:100]}" if rationale else "")
            + (f"；原文锚点：{quote[:60]}" if quote else "")
        )

    issue_lines = []
    for issue in top_issues[:5]:
        if not isinstance(issue, dict):
            continue
        rule_id = str(issue.get("rule_id", "")).strip()
        issue_name = str(issue.get("name", "")).strip()
        severity = str(issue.get("severity", "")).strip()
        reason = str(issue.get("reason", "") or issue.get("llm_reason", "")).strip()[:150]
        fix_direction = str(issue.get("fix_direction", "")).strip()[:80]
        anchor = str(issue.get("problem_anchor", "") or issue.get("llm_evidence_quote", "")).strip()[:100]
        issue_lines.append(
            f"- 规则 {rule_id}（{severity}）：{issue_name}"
            + (f"；原因：{reason}" if reason else "")
            + (f"；定位：{anchor}" if anchor else "")
            + (f"；修复方向：{fix_direction}" if fix_direction else "")
        )

    dim_section = "\n".join(weakest_lines) if weakest_lines else "暂无逐维评分明细。"
    issue_section = "\n".join(issue_lines) if issue_lines else "暂无规则命中。"

    return render_prompt(
        "evaluator_prompt.txt",
        project_name=project_name,
        student_name=student_name,
        score_total=f"{score_total:.2f}",
        dim_section=dim_section,
        issue_section=issue_section,
        context_json=json.dumps(context, ensure_ascii=False),
        history_json=json.dumps(history[-12:], ensure_ascii=False),
        question=question,
    )
