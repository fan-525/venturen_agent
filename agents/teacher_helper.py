from typing import Any, Dict, List, Tuple

from common.prompt_loader import render_prompt


ABILITY_LABELS = ["问题洞察力", "证据论证力", "商业推演力", "商业闭环力", "公益闭环力", "模式构建力", "执行迭代力", "答辩表达力"]


def is_student_ability_question(question: str) -> bool:
    q = str(question or "").strip()
    if not q:
        return False
    keys = ["能力五维", "五维能力", "学生能力", "能力图", "画像", "能力分析", "能力解析"]
    if any(k in q for k in keys):
        return True
    return ("能力" in q and "五维" in q)


def _ability_rows(profile: Dict[str, Any]) -> List[Tuple[str, float, str]]:
    labels = profile.get("labels", [])
    values = profile.get("values", [])
    reasons = profile.get("reasons", [])
    rows: List[Tuple[str, float, str]] = []
    for idx, name in enumerate(labels):
        if str(name) not in ABILITY_LABELS:
            continue
        score = 0.0
        try:
            score = float(values[idx]) if idx < len(values) else 0.0
        except Exception:
            score = 0.0
        reason = str(reasons[idx]).strip() if idx < len(reasons) else ""
        rows.append((str(name), round(score, 2), reason))
    rows.sort(key=lambda item: item[1])
    return rows


def format_student_ability_summary(profile: Dict[str, Any], student_name: str = "", student_id: str = "") -> str:
    rows = _ability_rows(profile if isinstance(profile, dict) else {})
    if not rows:
        sid = f"（学号: {student_id}）" if student_id else ""
        return f"### 学生能力五维解析\n当前未找到 {student_name or '该学生'}{sid} 的能力五维数据。"
    avg_10 = round(sum(score for _, score, _ in rows) / max(1, len(rows)), 2)
    sid = f"（学号: {student_id}）" if student_id else ""
    lines = [
        "### 学生能力五维解析",
        f"{student_name or '该学生'}{sid} 当前五维能力均值为 **{avg_10}/10**。",
        "### 维度结论（从弱到强）",
    ]
    for name, score, reason in rows:
        reason_text = reason or "建议结合近期提交质量与课堂表现做补充判断。"
        lines.append(f"- {name}：{score}/10；{reason_text}")
    weak = rows[:2]
    strong = rows[-2:]
    lines.append("### 教学关注建议（仅针对学生能力）")
    lines.append(
        f"- 优先补强：{weak[0][0]}、{weak[1][0]}（先做“能力补短”）。"
    )
    lines.append(
        f"- 保持优势：{strong[0][0]}、{strong[1][0]}（保持输出稳定性）。"
    )
    round_diagnoses = [
        str(profile.get("round_1_diagnosis", "")).strip(),
        str(profile.get("round_2_diagnosis", "")).strip(),
        str(profile.get("round_3_diagnosis", "")).strip(),
    ]
    valid_rounds = [item for item in round_diagnoses if item]
    if valid_rounds:
        lines.append("### 三轮对话行为诊断")
        for item in valid_rounds:
            lines.append(f"- {item}")
    project_type_mix = profile.get("project_type_mix", {})
    if isinstance(project_type_mix, dict) and str(project_type_mix.get("summary", "")).strip():
        lines.append("### 项目类型口径")
        lines.append(f"- {str(project_type_mix.get('summary', '')).strip()}")
    type_specific_breakdown = profile.get("type_specific_breakdown", [])
    if isinstance(type_specific_breakdown, list) and type_specific_breakdown:
        lines.append("### 类型分轨表现")
        for item in type_specific_breakdown[:2]:
            if not isinstance(item, dict):
                continue
            label = str(item.get("label", "")).strip() or "项目类型"
            mode_label = str(item.get("mode_dimension_label", "")).strip() or "类型专属能力"
            mode_score = float(item.get("mode_dimension_score_10", 0.0) or 0.0)
            summary = str(item.get("summary", "")).strip()
            lines.append(f"- {label}：{mode_label} {mode_score:.2f}/10；{summary or '暂无分轨摘要。'}")
    quoted_evidence = profile.get("quoted_evidence", [])
    if isinstance(quoted_evidence, list) and quoted_evidence:
        lines.append("### 学生原话引用")
        for item in quoted_evidence[:3]:
            if not isinstance(item, dict):
                continue
            round_name = str(item.get("round", "")).strip() or "对话轮次"
            quote = str(item.get("quote", "")).strip()
            version = str(item.get("version", "")).strip()
            turn_index = str(item.get("turn_index", "")).strip()
            if not quote:
                continue
            lines.append(f"- {round_name}（V{version} / Turn {turn_index}）：“{quote}”")
    lines.append("- 说明：以上结论只解释学生能力画像，不替代项目版本评分。")
    return "\n".join(lines)


def _trim_text(value: Any, limit: int = 120) -> str:
    text = " ".join(str(value or "").split())
    if len(text) <= limit:
        return text
    return text[: max(0, limit - 1)].rstrip() + "…"


def _compact_history(history: List[Dict[str, str]], max_turns: int = 8) -> str:
    if not history:
        return "无历史对话"
    rows = []
    for row in history[-max_turns:]:
        role = str(row.get("role", "user")).strip()
        content = _trim_text(row.get("content", ""), 90)
        if content:
            rows.append(f"- {role}: {content}")
    return "\n".join(rows) if rows else "无历史对话"


def _summarize_teacher_context(context: Dict[str, Any]) -> str:
    ctx = context if isinstance(context, dict) else {}
    lines: List[str] = []
    overview = ctx.get("overview", {}) if isinstance(ctx.get("overview", {}), dict) else {}
    if overview:
        lines.append(
            f"班级概览：记录{int(overview.get('records', 0) or 0)}条，项目{int(overview.get('projects', 0) or 0)}个，"
            f"学生{int(overview.get('students', 0) or 0)}人，平均分{float(overview.get('avg_score_100', 0) or 0):.2f}/100"
        )
    managed_classes = ctx.get("managed_classes", [])
    if isinstance(managed_classes, list) and managed_classes:
        lines.append("当前班级权限：" + "、".join([str(item).strip() for item in managed_classes if str(item).strip()][:6]))
    if str(ctx.get("project_id", "")).strip():
        lines.append(
            f"当前项目：{str(ctx.get('project_name', '')).strip()} / 学生：{str(ctx.get('student_name', '')).strip()} / "
            f"总分：{float(ctx.get('score_total_100', 0) or 0):.2f}/100"
        )
        dim_scores = ctx.get("dimension_scores", {}) if isinstance(ctx.get("dimension_scores", {}), dict) else {}
        dim_details = ctx.get("dimension_details", []) if isinstance(ctx.get("dimension_details", []), list) else []
        detail_map = {
            str(item.get("name", "")).strip(): item
            for item in dim_details
            if isinstance(item, dict) and str(item.get("name", "")).strip()
        }
        weakest = sorted(
            [(str(name).strip(), float(value or 0.0)) for name, value in dim_scores.items() if str(name).strip()],
            key=lambda item: item[1],
        )[:3]
        if weakest:
            lines.append("最低分维度：" + "、".join([f"{name}({value:.2f}/10)" for name, value in weakest]))
        for name, score in weakest:
            detail = detail_map.get(name, {})
            rationale = str(detail.get("display_rationale", "") or detail.get("llm_reason", "")).strip()
            missing = [str(v).strip() for v in (detail.get("missing_evidence", []) or detail.get("display_missing_evidence", []))[:2] if str(v).strip()]
            fix_24h = str(detail.get("fix_24h", "") or detail.get("display_fix_24h", "")).strip()
            quote = str(detail.get("evidence_anchor_quote", "")).strip()
            if rationale:
                lines.append(f"  ↳ {name} 评分理由：{rationale[:120]}")
            if missing:
                lines.append(f"  ↳ {name} 缺失证据：{'、'.join(missing)}")
            if fix_24h:
                lines.append(f"  ↳ {name} 24h修复：{fix_24h[:100]}")
            if quote:
                lines.append(f"  ↳ {name} 原文锚点：{quote[:80]}")
        top_issues = ctx.get("top_issues", []) if isinstance(ctx.get("top_issues", []), list) else []
        for idx, item in enumerate(top_issues[:3], start=1):
            if not isinstance(item, dict):
                continue
            rule_id = str(item.get("rule_id", "")).strip()
            issue_name = str(item.get("name", "")).strip()
            severity = str(item.get("severity", "")).strip()
            reason = _trim_text(item.get("reason", "") or item.get("llm_reason", "") or item.get("description", ""), 100)
            anchor = _trim_text(item.get("problem_anchor", "") or item.get("llm_evidence_quote", ""), 80)
            fix_dir = _trim_text(item.get("fix_direction", ""), 80)
            lines.append(
                f"P{idx}: {rule_id}（{severity}）{issue_name} | {reason}"
            )
            if anchor:
                lines.append(f"  ↳ 定位：{anchor}")
            if fix_dir:
                lines.append(f"  ↳ 修复方向：{fix_dir}")
        next_step = str(ctx.get("next_step", "")).strip()
        if next_step:
            lines.append(f"下一步建议（摘要）：{next_step[:200]}")
    highest_risk = ctx.get("highest_risk_project", {}) if isinstance(ctx.get("highest_risk_project", {}), dict) else {}
    if highest_risk:
        lines.append(
            f"当前高风险项目：{str(highest_risk.get('project_name') or highest_risk.get('project_id') or '-').strip()} | "
            f"风险指数 {str(highest_risk.get('risk_index', '-')).strip()}"
        )
        risk_reasons = highest_risk.get("reasons", [])
        if isinstance(risk_reasons, list) and risk_reasons:
            lines.append(f"  ↳ 风险原因：{'、'.join([str(v).strip() for v in risk_reasons[:3] if str(v).strip()])}")
    ability_profile = ctx.get("student_ability_profile", {}) if isinstance(ctx.get("student_ability_profile", {}), dict) else {}
    if ability_profile:
        labels = ability_profile.get("labels", []) if isinstance(ability_profile.get("labels", []), list) else []
        values = ability_profile.get("values", []) if isinstance(ability_profile.get("values", []), list) else []
        reasons = ability_profile.get("reasons", []) if isinstance(ability_profile.get("reasons", []), list) else []
        ability_rows = []
        for idx, name in enumerate(labels[:5]):
            try:
                score = float(values[idx]) if idx < len(values) else 0.0
            except Exception:
                score = 0.0
            reason = str(reasons[idx]).strip() if idx < len(reasons) else ""
            ability_rows.append(f"{str(name).strip()}({score:.2f}/10)")
            if reason:
                ability_rows.append(f"  ↳ {str(name).strip()}：{reason[:80]}")
        if ability_rows:
            lines.append("学生能力画像：" + "、".join([r for r in ability_rows if not r.startswith("  ↳")]))
            lines.extend([r for r in ability_rows if r.startswith("  ↳")])
    return "\n".join(lines[:30]) if lines else "无上下文摘要"


def build_teacher_helper_prompt(context: Dict[str, Any], history: List[Dict[str, str]], question: str) -> str:
    return render_prompt(
        "teacher_helper_prompt.txt",
        teacher_context_summary=_summarize_teacher_context(context),
        history=_compact_history(history),
        question=question,
    )
