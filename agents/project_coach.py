import json
import os
import re
import time
from typing import Any, Dict, List, Tuple

from dotenv import load_dotenv
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, StateGraph

from agents.agent_state import AgentState
from agents.local_knowledge import build_local_knowledge_context, build_trace_local_case_examples, extract_local_query_terms
from common.deepseek_client import deepseek_generate_json
from common.monitoring import logger
from common.prompt_loader import render_prompt
from kg.kg_query import query_client
from kg.vector_retrieval import search_project_semantic

load_dotenv()

_RELATION_LABELS = {
    "PREREQ": "前置条件",
    "USES": "使用",
    "PRODUCES": "产出",
    "MEASURED_BY": "衡量指标",
    "EVIDENCED_BY": "证据支撑",
    "EVALUATED_BY": "评估口径",
    "COMMON_MISTAKE": "常见误区",
    "FIX_STRATEGY": "修正策略",
    "EXEMPLIFIED_BY": "案例映射",
    "RELATED_TO": "相关节点",
    "HAS_SECTION": "包含章节",
    "HAS_CHUNK": "包含片段",
    "MENTIONS": "提及",
    "SUPPORTS": "支撑维度",
    "HAS_HYPERNODE": "命中语义节点",
    "HAS_HYPEREDGE": "命中超边",
    "USES_HYPERNODE": "由语义节点构成",
    "COVERS": "覆盖规则",
    "CHECKS": "检查超边",
    "IMPACTS_DIMENSION": "影响评分维度",
    "OWNED_BY": "归属学生",
    "BELONGS_TO": "属于班级",
    "MANAGED_BY": "由教师管理",
    "TRIGGERS": "触发问题",
}


def _clean_env_value(value: str) -> str:
    text = (value or "").strip()
    if len(text) >= 2 and text[0] == text[-1] and text[0] in {"'", '"'}:
        text = text[1:-1].strip()
    return text


def _resolve_deepseek_key() -> str:
    key = _clean_env_value(os.getenv("DEEPSEEK_API_KEY", ""))
    if not key:
        key = _clean_env_value(os.getenv("OPENAI_API_KEY", ""))
    return key


def _resolve_deepseek_model() -> str:
    model = _clean_env_value(os.getenv("DEEPSEEK_MODEL", "deepseek-chat"))
    return model or "deepseek-chat"


def _resolve_timeout() -> int:
    default_timeout = max(int(os.getenv("DEEPSEEK_TIMEOUT", "180")), 180)
    raw = _clean_env_value(
        os.getenv("PROJECT_COACH_TIMEOUT", os.getenv("DEEPSEEK_TIMEOUT", str(default_timeout)))
    )
    try:
        timeout = int(raw)
    except Exception:
        timeout = default_timeout
    return max(5, min(timeout, 300))


def _format_history(history: List[Dict[str, str]]) -> str:
    if not history:
        return "无历史对话"
    return "\n".join([f"- {row.get('role', 'user')}: {row.get('content', '')}" for row in history[-12:]])


def _trim_text(text: Any, limit: int) -> str:
    value = re.sub(r"\s+", " ", str(text or "")).strip()
    if len(value) <= limit:
        return value
    return value[: max(0, limit - 1)].rstrip() + "…"


def _clean_runtime_noise(text: Any, fallback: str = "") -> str:
    value = re.sub(r"\s+", " ", str(text or "")).strip()
    if not value:
        return fallback
    noise_tokens = [
        "LLM判定不可用",
        "DeepSeek",
        "未解析到合法JSON对象",
        "attempt=1",
        "workflow_invalid_output",
        "fallback",
    ]
    if any(token in value for token in noise_tokens):
        return fallback
    return value


def _focus_terms(question: str, issues: List[Dict[str, Any]], score: Dict[str, Any]) -> List[str]:
    terms: List[str] = list(extract_local_query_terms(question, issues, limit=24))
    for item in issues[:3]:
        if not isinstance(item, dict):
            continue
        for key in ("rule_id", "name", "description", "reason"):
            for token in re.findall(r"[\u4e00-\u9fffA-Za-z0-9]{2,24}", str(item.get(key, "") or "")):
                if token not in terms:
                    terms.append(token)
    dim_scores = score.get("dimension_scores", {}) if isinstance(score, dict) else {}
    if isinstance(dim_scores, dict):
        for name, _value in sorted(dim_scores.items(), key=lambda item: float(item[1] or 0.0))[:3]:
            name_text = str(name).strip()
            if name_text and name_text not in terms:
                terms.append(name_text)
    return terms[:20]


def _safe_strings(values: Any, limit: int = 4) -> List[str]:
    rows: List[str] = []
    for item in values if isinstance(values, list) else []:
        value = str(item or "").strip()
        if value and value not in rows:
            rows.append(value)
        if len(rows) >= limit:
            break
    return rows


def _normalize_name_key(value: Any) -> str:
    return re.sub(r"[^0-9A-Za-z\u4e00-\u9fff]+", "", str(value or "")).lower()


def _contains_term(text: Any, term: str) -> bool:
    content = str(text or "").lower()
    token = str(term or "").strip().lower()
    if not content or not token:
        return False
    if token in content:
        return True
    normalized_token = _normalize_name_key(token)
    return bool(normalized_token and normalized_token in _normalize_name_key(content))


def _matched_focus_terms(text: Any, terms: List[str], limit: int = 4) -> List[str]:
    rows: List[str] = []
    for term in terms or []:
        token = str(term or "").strip()
        if not token or token in rows:
            continue
        if _contains_term(text, token):
            rows.append(token)
        if len(rows) >= limit:
            break
    return rows


def _format_page_span(page_start: Any, page_end: Any) -> str:
    try:
        start = int(page_start or 0)
    except Exception:
        start = 0
    try:
        end = int(page_end or 0)
    except Exception:
        end = 0
    if start > 0 and end > 0:
        if end <= start:
            return f"第{start}页"
        return f"第{start}-{end}页"
    if start > 0:
        return f"第{start}页"
    if end > 0:
        return f"第{end}页"
    return ""


def _relation_label(value: Any) -> str:
    key = str(value or "").strip().upper()
    return _RELATION_LABELS.get(key, key or "关联")


def _build_relation_paths(node_name: str, track: str = "所有赛道", limit: int = 2) -> List[Dict[str, str]]:
    name = str(node_name or "").strip()
    if not name:
        return []
    rows: List[Dict[str, str]] = []
    seen = set()
    for item in query_client.query_relation(name, None, track)[:8]:
        if not isinstance(item, dict):
            continue
        target = str(item.get("target", "")).strip()
        relation_type = str(item.get("relation_type", "")).strip()
        if not target:
            continue
        if _normalize_name_key(target) == _normalize_name_key(name):
            continue
        unique = (relation_type, target)
        if unique in seen:
            continue
        seen.add(unique)
        summary = f"{name} -[{_relation_label(relation_type)}]-> {target}"
        rows.append(
            {
                "relation_type": relation_type,
                "target": target,
                "summary": summary,
            }
        )
        if len(rows) >= limit:
            break
    return rows


def _build_project_match_reasoning(
    *,
    query_terms: List[str],
    kg_hits: List[Dict[str, Any]],
    local_knowledge: Dict[str, Any],
    project_snippets: List[Dict[str, Any]],
) -> List[str]:
    rows: List[str] = []
    terms = _safe_strings(query_terms, 6)
    if terms:
        rows.append(f"先收敛问题词：{'、'.join(terms)}，再同时做图谱命中和原文片段检索。")
    primary_hit = next((item for item in kg_hits if str(item.get("name", "")).strip()), None)
    if primary_hit:
        hit_type = str(primary_hit.get("type", "")).strip() or "知识节点"
        hit_name = str(primary_hit.get("name", "")).strip()
        details: List[str] = []
        matched_terms = _safe_strings(primary_hit.get("matched_terms", []), 4)
        if matched_terms:
            details.append(f"命中词：{'、'.join(matched_terms)}")
        relation_paths = primary_hit.get("relation_paths", []) if isinstance(primary_hit.get("relation_paths", []), list) else []
        if relation_paths:
            details.append(str((relation_paths[0] or {}).get("summary", "")).strip())
        source_file = os.path.basename(str(primary_hit.get("source_file", "")).strip())
        if source_file:
            details.append(f"来源文件：{source_file}")
        rows.append(f"图谱补充命中 {hit_type}「{hit_name}」" + (f"（{'；'.join(details)}）" if details else "。"))
    primary_local_hit = next((item for item in local_knowledge.get("hits", []) if isinstance(item, dict) and str(item.get("name", "")).strip()), None)
    if primary_local_hit:
        local_type = str(primary_local_hit.get("type", "")).strip() or "本地节点"
        local_name = str(primary_local_hit.get("name", "")).strip()
        details: List[str] = []
        match_source = str(primary_local_hit.get("match_source", "")).strip()
        if match_source:
            details.append(f"命中方式：{match_source}")
        matched_terms = _safe_strings(primary_local_hit.get("matched_terms", []), 4)
        if matched_terms:
            details.append(f"关键词：{'、'.join(matched_terms)}")
        mapping_origin = str(primary_local_hit.get("mapping_origin", "")).strip()
        if mapping_origin:
            details.append(f"数据来源：{mapping_origin}")
        rows.append(f"再补查本地知识 {local_type}「{local_name}」" + (f"（{'；'.join(details)}）" if details else "。"))
    primary_snippet = next((item for item in project_snippets if str(item.get("quote", "")).strip()), None)
    if primary_snippet:
        snippet_label = str(primary_snippet.get("label", "")).strip() or "原文片段"
        location = _format_page_span(primary_snippet.get("page_start"), primary_snippet.get("page_end"))
        details = []
        snippet_terms = _safe_strings(primary_snippet.get("matched_terms", []), 4)
        if location:
            details.append(location)
        if snippet_terms:
            details.append(f"命中词：{'、'.join(snippet_terms)}")
        chunk_type = str(primary_snippet.get("chunk_type", "")).strip()
        if chunk_type:
            details.append(f"片段类型：{chunk_type}")
        rows.append(
            f"最后在当前项目版本的{snippet_label}定位到“{_trim_text(primary_snippet.get('quote'), 56)}”"
            + (f"（{'；'.join(details)}）" if details else "。")
        )
        rows.append("因此本轮回答先锚定当前项目版本，图谱和本地知识只作为补充交叉验证，而不是反过来主导回答。")
    return rows[:5]


def _split_artifact_chunks(text: str) -> List[Tuple[str, str]]:
    content = str(text or "").strip()
    if not content:
        return []
    if "[第" in content and "页]" in content:
        parts = re.split(r"(\[第\d+页\])", content)
        chunks: List[Tuple[str, str]] = []
        current_label = "正文"
        current_body: List[str] = []
        for part in parts:
            raw = str(part or "").strip()
            if not raw:
                continue
            if re.fullmatch(r"\[第\d+页\]", raw):
                if current_body:
                    chunks.append((current_label, "\n".join(current_body).strip()))
                    current_body = []
                current_label = raw
                continue
            current_body.append(raw)
        if current_body:
            chunks.append((current_label, "\n".join(current_body).strip()))
        return chunks
    blocks = [item.strip() for item in re.split(r"\n\s*\n+", content) if item.strip()]
    return [(f"片段{idx}", block) for idx, block in enumerate(blocks, start=1)]


def _select_relevant_artifact_excerpt(text: str, question: str, issues: List[Dict[str, Any]], score: Dict[str, Any]) -> str:
    focus_terms = _focus_terms(question, issues, score)
    semantic_hits = search_project_semantic(
        text,
        question,
        extra_keywords=focus_terms,
        top_k=6,
    )
    selected: List[str] = []
    total_chars = 0
    for row in semantic_hits:
        label = str(row.get("label", "")).strip()
        body = str(row.get("text", "")).strip()
        if not body:
            continue
        snippet = _trim_text(body, 620)
        block = f"{label}\n{snippet}"
        if total_chars + len(block) > 3200 and selected:
            break
        selected.append(block)
        total_chars += len(block)
    if not selected:
        chunks = _split_artifact_chunks(text)
        for label, body in chunks[:4]:
            snippet = _trim_text(body, 520)
            block = f"{label}\n{snippet}"
            if total_chars + len(block) > 2200 and selected:
                break
            selected.append(block)
            total_chars += len(block)
    if not selected:
        return _trim_text(text, 2200)
    return "\n\n".join(selected)


def _compact_history(history: List[Dict[str, str]], max_turns: int = 8) -> str:
    if not history:
        return "无历史对话"
    rows = []
    for row in history[-max_turns:]:
        role = str(row.get("role", "user")).strip()
        content = _trim_text(row.get("content", ""), 110)
        if content:
            rows.append(f"- {role}: {content}")
    return "\n".join(rows) if rows else "无历史对话"


def _load_analysis_payload(text: str) -> Dict[str, Any]:
    raw = str(text or "").strip()
    if not raw:
        return {}
    try:
        parsed = json.loads(raw)
    except Exception:
        return {}
    return parsed if isinstance(parsed, dict) else {}


def _top_issue_briefs(issues: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    for item in issues[:3]:
        if not isinstance(item, dict):
            continue
        rows.append(
            {
                "rule_id": str(item.get("rule_id", "")).strip(),
                "name": str(item.get("name", "")).strip(),
                "severity": str(item.get("severity", "")).strip(),
                "reason": _trim_text(item.get("reason") or item.get("description") or item.get("problem_anchor"), 120),
                "problem_anchor": _trim_text(item.get("problem_anchor") or item.get("problem_quote"), 120),
            }
        )
    return rows


def _grounding_weakest_dimensions(payload: Dict[str, Any], score: Dict[str, Any]) -> List[Dict[str, Any]]:
    grounding = payload.get("next_step_grounding", {}) if isinstance(payload.get("next_step_grounding", {}), dict) else {}
    rows = grounding.get("weakest_dimensions", []) if isinstance(grounding.get("weakest_dimensions", []), list) else []
    result: List[Dict[str, Any]] = []
    for item in rows[:3]:
        if not isinstance(item, dict):
            continue
        name = str(item.get("name", "")).strip()
        if not name:
            continue
        result.append(
            {
                "name": name,
                "estimated_score_5": round(float(item.get("estimated_score_5", 0.0) or 0.0), 2),
                "target_score_5": round(float(item.get("target_score_5", 0.0) or 0.0), 2),
                "missing_evidence": [str(v).strip() for v in item.get("missing_evidence", [])[:2] if str(v).strip()],
                "fix_24h": _trim_text(item.get("fix_24h"), 100),
                "project_quotes": [str(v).strip() for v in item.get("project_quotes", [])[:1] if str(v).strip()],
            }
        )
    if result:
        return result
    dim_scores = score.get("dimension_scores", {}) if isinstance(score, dict) else {}
    if not isinstance(dim_scores, dict):
        return []
    weakest = sorted(
        [(str(name).strip(), float(value or 0.0)) for name, value in dim_scores.items() if str(name).strip()],
        key=lambda item: item[1],
    )[:3]
    return [
        {
            "name": name,
            "estimated_score_5": round(value / 2.0, 2),
            "target_score_5": max(3.5, round(min(5.0, value / 2.0 + 0.8), 1)),
            "missing_evidence": [],
            "fix_24h": "",
            "project_quotes": [],
        }
        for name, value in weakest
    ]


def _grounding_kg_hits(
    payload: Dict[str, Any],
    kg_strategies: List[Dict[str, Any]],
    local_knowledge: Dict[str, Any],
    query_terms: List[str],
    track: str = "所有赛道",
) -> List[Dict[str, Any]]:
    grounding = payload.get("next_step_grounding", {}) if isinstance(payload.get("next_step_grounding", {}), dict) else {}
    rows = grounding.get("kg_hits", []) if isinstance(grounding.get("kg_hits", []), list) else []
    result: List[Dict[str, Any]] = []
    for item in rows[:4]:
        if not isinstance(item, dict):
            continue
        name = str(item.get("name", "")).strip()
        if not name:
            continue
        matched_terms = _safe_strings(item.get("matched_terms", []), 4) or _matched_focus_terms(
            f"{name} {str(item.get('summary', '')).strip()}",
            query_terms,
            limit=4,
        )
        result.append(
            {
                "type": str(item.get("type", "")).strip(),
                "name": name,
                "summary": _trim_text(item.get("summary"), 100),
                "matched_terms": matched_terms,
                "relation_paths": _build_relation_paths(name, track, limit=2),
            }
        )
    for item in kg_strategies[:2]:
        if not isinstance(item, dict):
            continue
        name = _trim_text(item.get("fix_strategy") or item.get("common_mistake"), 80)
        if not name:
            continue
        result.append(
            {
                "type": "Strategy",
                "name": name,
                "summary": _trim_text(item.get("common_mistake"), 100),
                "matched_terms": _matched_focus_terms(
                    f"{name} {str(item.get('common_mistake', '')).strip()}",
                    query_terms,
                    limit=4,
                ),
                "relation_paths": [],
            }
        )
    for item in local_knowledge.get("hits", [])[:2]:
        if not isinstance(item, dict):
            continue
        name = str(item.get("name", "")).strip()
        if not name:
            continue
        matched_terms = _safe_strings(item.get("matched_terms", []), 4) or _matched_focus_terms(
            f"{name} {str(item.get('summary', '')).strip()}",
            query_terms,
            limit=4,
        )
        score = round(float(item.get("score", 0.0) or 0.0), 6)
        result.append(
            {
                "type": str(item.get("type", "")).strip(),
                "name": name,
                "summary": (
                    f"match={str(item.get('match_source', '')).strip() or '-'}"
                    + (f"; terms={'/'.join(matched_terms)}" if matched_terms else "")
                ).strip(),
                "source_file": str(item.get("source_file", "")).strip(),
                "mapping_origin": str(item.get("mapping_origin", "")).strip(),
                "match_source": str(item.get("match_source", "")).strip(),
                "matched_terms": matched_terms,
                "relation_paths": _build_relation_paths(name, track, limit=2),
                "score": score,
            }
        )
    deduped: List[Dict[str, Any]] = []
    seen = set()
    for item in result:
        unique = (item.get("type", ""), item.get("name", ""))
        if unique in seen or not str(item.get("name", "")).strip():
            continue
        seen.add(unique)
        deduped.append(item)
        if len(deduped) >= 5:
            break
    return deduped


def _build_chat_grounding(
    *,
    artifact_content: str,
    user_question: str,
    issues: List[Dict[str, Any]],
    score: Dict[str, Any],
    analysis_context: str,
    kg_strategies: List[Dict[str, Any]],
    local_knowledge: Dict[str, Any],
    conversation_history: List[Dict[str, str]],
    track: str = "所有赛道",
) -> Dict[str, Any]:
    payload = _load_analysis_payload(analysis_context)
    top_issues = _top_issue_briefs(issues)
    weakest_dimensions = _grounding_weakest_dimensions(payload, score)
    focus_terms = _focus_terms(user_question, issues, score)
    extra_keywords = list(focus_terms)
    for item in top_issues:
        extra_keywords.extend(
            [
                str(item.get("rule_id", "")).strip(),
                str(item.get("name", "")).strip(),
                str(item.get("reason", "")).strip(),
            ]
        )
    for item in weakest_dimensions:
        extra_keywords.extend(
            [
                str(item.get("name", "")).strip(),
                *[str(v).strip() for v in item.get("missing_evidence", [])[:2]],
            ]
        )
    semantic_hits = search_project_semantic(
        artifact_content,
        user_question or " ".join(extra_keywords[:8]),
        extra_keywords=[item for item in extra_keywords if item][:18],
        top_k=4,
    )
    project_snippets: List[Dict[str, Any]] = []
    for item in semantic_hits[:4]:
        quote = _trim_text(item.get("text"), 140)
        if not quote:
            continue
        matched_terms = _matched_focus_terms(item.get("text"), focus_terms, limit=4)
        score = round(float(item.get("score", 0.0) or 0.0), 6)
        page_start = int(item.get("page_start", 0) or 0)
        page_end = int(item.get("page_end", 0) or 0)
        chunk_type = str(item.get("chunk_type", "")).strip()
        reason_tags: List[str] = []
        page_span = _format_page_span(page_start, page_end)
        if page_span:
            reason_tags.append(page_span)
        if matched_terms:
            reason_tags.append(f"命中词：{'、'.join(matched_terms)}")
        if chunk_type:
            reason_tags.append(f"片段类型：{chunk_type}")
        if score > 0:
            reason_tags.append(f"相关度：{score:.3f}")
        project_snippets.append(
            {
                "label": str(item.get("label", "")).strip(),
                "quote": quote,
                "score": score,
                "page_start": page_start,
                "page_end": page_end,
                "chunk_type": chunk_type,
                "matched_terms": matched_terms,
                "reason_tags": reason_tags,
            }
        )
    kg_hits = _grounding_kg_hits(payload, kg_strategies, local_knowledge, focus_terms, track)
    local_case_examples, local_case_reasoning = build_trace_local_case_examples(
        question=user_question,
        query_terms=focus_terms,
        kg_hits=kg_hits,
        limit=4,
    )
    return {
        "user_question": _trim_text(user_question, 120),
        "query_terms": _safe_strings(focus_terms, 8),
        "conversation_history": _compact_history(conversation_history, max_turns=6),
        "top_issues": top_issues,
        "weakest_dimensions": weakest_dimensions,
        "kg_hits": kg_hits,
        "local_case_examples": local_case_examples,
        "local_case_reasoning": local_case_reasoning,
        "project_snippets": project_snippets,
        "project_match_reasoning": _build_project_match_reasoning(
            query_terms=focus_terms,
            kg_hits=kg_hits,
            local_knowledge=local_knowledge,
            project_snippets=project_snippets,
        ),
        "current_plan": _trim_text(payload.get("next_step_advice"), 260),
    }


def _build_project_trace_payload(grounding: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "query_terms": _safe_strings(grounding.get("query_terms", []), 8),
        "project_match_reasoning": _safe_strings(grounding.get("project_match_reasoning", []), 5),
        "project_snippets": [
            {
                "label": str(item.get("label", "")).strip(),
                "quote": str(item.get("quote", "")).strip(),
                "score": round(float(item.get("score", 0.0) or 0.0), 6),
                "page_start": int(item.get("page_start", 0) or 0),
                "page_end": int(item.get("page_end", 0) or 0),
                "chunk_type": str(item.get("chunk_type", "")).strip(),
                "matched_terms": _safe_strings(item.get("matched_terms", []), 4),
                "reason_tags": _safe_strings(item.get("reason_tags", []), 4),
            }
            for item in (grounding.get("project_snippets", []) if isinstance(grounding.get("project_snippets", []), list) else [])[:3]
            if str(item.get("quote", "")).strip()
        ],
        "kg_hits": [
            {
                "type": str(item.get("type", "")).strip(),
                "name": str(item.get("name", "")).strip(),
                "summary": str(item.get("summary", "")).strip(),
                "source_file": str(item.get("source_file", "")).strip(),
                "mapping_origin": str(item.get("mapping_origin", "")).strip(),
                "match_source": str(item.get("match_source", "")).strip(),
                "matched_terms": _safe_strings(item.get("matched_terms", []), 4),
                "score": round(float(item.get("score", 0.0) or 0.0), 6),
                "relation_paths": [
                    {
                        "relation_type": str(path.get("relation_type", "")).strip(),
                        "target": str(path.get("target", "")).strip(),
                        "summary": str(path.get("summary", "")).strip(),
                    }
                    for path in (item.get("relation_paths", []) if isinstance(item.get("relation_paths", []), list) else [])[:2]
                    if str(path.get("target", "")).strip()
                ],
            }
            for item in (grounding.get("kg_hits", []) if isinstance(grounding.get("kg_hits", []), list) else [])[:4]
            if str(item.get("name", "")).strip()
        ],
        "local_case_examples": [
            {
                "case_title": str(item.get("case_title", "")).strip(),
                "material_label": str(item.get("material_label", "")).strip(),
                "summary": str(item.get("summary", "")).strip(),
                "name": str(item.get("name", "")).strip(),
                "source_file": str(item.get("source_file", "")).strip(),
                "matched_terms": _safe_strings(item.get("matched_terms", []), 4),
                "relation_summary": str(item.get("relation_summary", "")).strip(),
                "source_kind": str(item.get("source_kind", "")).strip(),
            }
            for item in (grounding.get("local_case_examples", []) if isinstance(grounding.get("local_case_examples", []), list) else [])[:4]
            if str(item.get("case_title", "")).strip() and str(item.get("summary", "")).strip()
        ],
        "local_case_reasoning": _safe_strings(grounding.get("local_case_reasoning", []), 4),
        "weakest_dimensions": [
            {
                "name": str(item.get("name", "")).strip(),
                "missing_evidence": [str(v).strip() for v in item.get("missing_evidence", [])[:2] if str(v).strip()],
            }
            for item in (grounding.get("weakest_dimensions", []) if isinstance(grounding.get("weakest_dimensions", []), list) else [])[:3]
            if str(item.get("name", "")).strip()
        ],
    }


def _compact_analysis_context(text: str) -> str:
    raw = str(text or "").strip()
    if not raw:
        return "无分析快照"
    try:
        payload = json.loads(raw)
    except Exception:
        return _trim_text(raw, 800)
    if not isinstance(payload, dict):
        return _trim_text(raw, 800)
    top_issues = payload.get("top_issues", []) if isinstance(payload.get("top_issues", []), list) else []
    dim_scores = payload.get("dimension_scores", {}) if isinstance(payload.get("dimension_scores", {}), dict) else {}
    weakest_dims = sorted(
        [(str(name).strip(), float(value or 0.0)) for name, value in dim_scores.items() if str(name).strip()],
        key=lambda item: item[1],
    )[:4]
    next_step = _trim_text(payload.get("next_step_advice", ""), 320)
    rows = ["分析摘要："]
    if weakest_dims:
        rows.append("最低分维度：" + "、".join([f"{name}({value:.2f}/10)" for name, value in weakest_dims]))
    for idx, item in enumerate(top_issues[:3], start=1):
        if not isinstance(item, dict):
            continue
        rows.append(
            f"P{idx}: {str(item.get('rule_id', '')).strip()} {str(item.get('name', '')).strip()} | "
            f"{_trim_text(item.get('reason', '') or item.get('description', ''), 120)}"
        )
    if next_step:
        rows.append("当前执行建议：" + next_step)
    return _trim_text("\n".join(rows), 800)


def _compact_kg_strategies(strategies: List[Dict[str, Any]]) -> str:
    if not strategies:
        return "无明确图谱修复候选"
    rows = []
    for item in strategies[:3]:
        if not isinstance(item, dict):
            continue
        case_names = []
        for case in item.get("cases", []):
            if isinstance(case, dict):
                name = str(case.get("name", "")).strip()
                if name:
                    case_names.append(name)
        rows.append(
            f"- {str(item.get('rule_id', '')).strip()} | 修复策略：{_trim_text(item.get('fix_strategy', ''), 80)}"
            + (f" | 案例：{'、'.join(case_names[:2])}" if case_names else "")
        )
    return "\n".join(rows) if rows else "无明确图谱修复候选"


def _compact_score_snapshot(score: Dict[str, Any]) -> str:
    if not isinstance(score, dict):
        return "无评分快照"
    dim_scores = score.get("dimension_scores", {}) if isinstance(score.get("dimension_scores", {}), dict) else {}
    weakest_dims = sorted(
        [(str(name).strip(), float(value or 0.0)) for name, value in dim_scores.items() if str(name).strip()],
        key=lambda item: item[1],
    )[:4]
    total = float(score.get("weighted_total_100", 0.0) or 0.0)
    parts = [f"总分：{total:.2f}/100"]
    if weakest_dims:
        parts.append("最低分维度：" + "、".join([f"{name}({value:.2f}/10)" for name, value in weakest_dims]))
    return "\n".join(parts)


def _normalize_output_rows(payload: Dict[str, Any], key: str, limit: int) -> List[str]:
    value = payload.get(key, [])
    if not isinstance(value, list):
        return []
    rows = [_trim_text(item, 160) for item in value if _trim_text(item, 160)]
    deduped: List[str] = []
    for row in rows:
        if row not in deduped:
            deduped.append(row)
    return deduped[:limit]


def _clean_output_line(value: Any) -> str:
    text = str(value or "").strip()
    if not text:
        return ""
    text = re.sub(r"^\s*[-*]\s*", "", text)
    text = re.sub(r"^\s*\d+[.)、．]\s*", "", text)
    return text.rstrip("；。!！?？ ").strip()


def _summary_rows(rows: List[str], limit: int = 2) -> str:
    cleaned: List[str] = []
    for row in rows or []:
        current = _clean_output_line(row)
        if current and current not in cleaned:
            cleaned.append(current)
        if len(cleaned) >= limit:
            break
    return "；".join(cleaned)


def _numbered_block(lead: str, rows: List[str], limit: int = 3) -> str:
    cleaned: List[str] = []
    for row in rows or []:
        current = _clean_output_line(row)
        if current and current not in cleaned:
            cleaned.append(current)
        if len(cleaned) >= limit:
            break
    if not cleaned:
        return ""
    return f"{lead}\n" + "\n".join([f"{idx}. {row}" for idx, row in enumerate(cleaned, start=1)])


def _bullet_block(lead: str, rows: List[str], limit: int = 2) -> str:
    cleaned: List[str] = []
    for row in rows or []:
        current = _clean_output_line(row)
        if current and current not in cleaned:
            cleaned.append(current)
        if len(cleaned) >= limit:
            break
    if not cleaned:
        return ""
    return f"{lead}\n" + "\n".join([f"- {row}" for row in cleaned])


def _coach_response_style(question: str) -> str:
    text = str(question or "").strip()
    if not text:
        return "default"
    if _wants_full_coach_diagnosis(text):
        return "full"
    if any(token in text for token in ["还是", "取舍", "比较", "哪一个更重要"]):
        return "compare"
    if any(token in text for token in ["这段", "这段话", "这一段", "这页", "这一页", "逻辑", "矛盾", "因果", "自洽", "打架"]):
        return "review"
    if any(token in text for token in ["先修", "优先", "先改", "下一步", "怎么改", "怎么写", "先补", "最该", "哪里最危险"]):
        return "action"
    return "default"


def _coach_direct_answer_default(grounding: Dict[str, Any], question: str) -> str:
    style = _coach_response_style(question)
    weakest = grounding.get("weakest_dimensions", []) if isinstance(grounding.get("weakest_dimensions", []), list) else []
    top_issues = grounding.get("top_issues", []) if isinstance(grounding.get("top_issues", []), list) else []
    weakest_name = ""
    weakest_missing = ""
    if weakest and isinstance(weakest[0], dict):
        weakest_name = str(weakest[0].get("name", "")).strip()
        missing_rows = [str(v).strip() for v in weakest[0].get("missing_evidence", [])[:2] if str(v).strip()]
        weakest_missing = "、".join(missing_rows)
    issue_reason = ""
    issue_name = ""
    if top_issues and isinstance(top_issues[0], dict):
        issue_name = str(top_issues[0].get("name", "")).strip() or str(top_issues[0].get("rule_id", "")).strip()
        issue_reason = str(top_issues[0].get("reason", "")).strip() or issue_name

    if style == "compare" and weakest_name:
        return f"先说结论：当前更该先修“{weakest_name}”，因为它会直接放大后续版本里的 {issue_name or '核心风险'}。"
    if style == "review" and weakest_name:
        return f"先说判断：这部分当前最主要的问题不是表面表达，而是“{weakest_name}”这条链路还没闭合。"
    if weakest_name and weakest_missing:
        return f"先说结论：当前最该先修的是“{weakest_name}”，现在最缺的是 {weakest_missing}。"
    if weakest_name:
        return f"先说结论：当前最该先修的是“{weakest_name}”，因为这部分最影响评委对版本可信度的判断。"
    if issue_reason:
        return f"先说结论：当前最该先处理的问题是 {issue_reason}。"
    return "先说结论：这轮应该先回到最容易被追问穿的证据缺口，而不是继续堆更多大词。"


def _append_section(lines: List[str], title: str, rows: List[str], limit: int = 0) -> None:
    current = rows[:limit] if limit > 0 else rows
    if not current:
        return
    lines.append(f"### {title}")
    lines.extend([row if row.startswith("-") else f"- {row}" for row in current])


def _render_coach_output(payload: Dict[str, Any], question: str = "") -> str:
    if not isinstance(payload, dict):
        return ""

    diagnosis = _normalize_output_rows(payload, "diagnosis", 3)
    risks = _normalize_output_rows(payload, "risks", 3)
    questions = _normalize_output_rows(payload, "questions", 6)
    plan = _normalize_output_rows(payload, "plan", 6)
    knowledge = _normalize_output_rows(payload, "knowledge", 4)
    direct_answer = _trim_text(payload.get("direct_answer", ""), 160)
    if not direct_answer:
        direct_answer = _trim_text(_clean_output_line((diagnosis or risks or [""])[0]), 160)
    if not direct_answer or not plan:
        return ""

    style = _coach_response_style(question)
    evidence_rows = diagnosis + [item for item in risks if item not in diagnosis]
    direct_answer = direct_answer if str(direct_answer).strip().endswith(("。", "！", "？")) else f"{str(direct_answer).strip()}。"
    evidence_summary = _summary_rows(evidence_rows, 4)
    risk_summary = _summary_rows(risks, 3)
    knowledge_summary = _summary_rows(knowledge, 2)
    blocks: List[str] = [direct_answer]

    if style == "full":
        if evidence_summary:
            blocks.append(f"完整看下来，最关键的问题集中在：{evidence_summary}。")
        if risk_summary:
            blocks.append(f"如果这些地方不补，最直接的后果是：{risk_summary}。")
        blocks.append(_numbered_block("建议按这个顺序推进：", plan, 4))
        blocks.append(_bullet_block("为了把判断再收紧，我还想确认：", questions, 3))
        if knowledge_summary:
            blocks.append(f"如果要借参考，先补看这两条就够了：{knowledge_summary}。")
        return "\n\n".join([item for item in blocks if str(item).strip()]).strip()

    if style == "compare":
        if evidence_summary:
            blocks.append(f"我这样排先后，主要因为：{evidence_summary}。")
        if risk_summary:
            blocks.append(f"再提醒一句，拖着不改的风险主要是：{risk_summary}。")
        blocks.append(_numbered_block("建议先这么推进：", plan, 3))
        blocks.append(_bullet_block("如果要把结论再压实，我还想确认：", questions, 2))
        if knowledge_summary:
            blocks.append(f"需要对照时，再补看这两条就够了：{knowledge_summary}。")
        return "\n\n".join([item for item in blocks if str(item).strip()]).strip()

    if style == "review":
        if evidence_summary:
            blocks.append(f"我这样判断，不是因为表面措辞，而是因为：{evidence_summary}。")
        if risk_summary:
            blocks.append(f"如果这一段继续按现在的写法往下走，最容易被追问的就是：{risk_summary}。")
        blocks.append(_numbered_block("更稳的改法可以直接按这个顺序来：", plan, 4))
        blocks.append(_bullet_block("为了把这段改准，我还想补确认：", questions, 2))
        if knowledge_summary:
            blocks.append(f"如果你要借一个补充参考，我会优先看：{knowledge_summary}。")
        return "\n\n".join([item for item in blocks if str(item).strip()]).strip()

    if evidence_summary:
        blocks.append(f"我这样判断，主要依据是：{evidence_summary}。")
    if risk_summary:
        blocks.append(f"如果这块继续空着，最直接的风险是：{risk_summary}。")
    blocks.append(_numbered_block("现在先做这几件事：", plan, 4 if style == "action" else 3))
    blocks.append(_bullet_block("我还想补确认的信息：", questions, 2))
    if knowledge_summary:
        blocks.append(f"如果你想顺手借一个补充参考，可以先看：{knowledge_summary}。")
    return "\n\n".join([item for item in blocks if str(item).strip()]).strip()


def _wants_full_coach_diagnosis(question: str) -> bool:
    text = str(question or "").strip()
    if not text:
        return False
    tokens = ["完整诊断", "完整分析", "系统分析", "全面分析", "详细诊断", "完整五段", "全部问题", "全量"]
    return any(token in text for token in tokens)


def _coach_risk_defaults(grounding: Dict[str, Any]) -> List[str]:
    rows: List[str] = []
    for item in grounding.get("top_issues", [])[:3]:
        if not isinstance(item, dict):
            continue
        rows.append(
            f"{str(item.get('rule_id', '')).strip() or '当前问题'} 若不修复，评委会继续质疑 "
            f"{str(item.get('name', '')).strip() or '该项'} 的可信度。"
        )
    return rows[:3]


def _coach_diagnosis_defaults(grounding: Dict[str, Any]) -> List[str]:
    rows: List[str] = []
    weakest = grounding.get("weakest_dimensions", []) if isinstance(grounding.get("weakest_dimensions", []), list) else []
    for item in weakest[:2]:
        if not isinstance(item, dict):
            continue
        name = str(item.get("name", "")).strip()
        missing = [str(v).strip() for v in item.get("missing_evidence", [])[:2] if str(v).strip()]
        if name:
            rows.append(
                f"优先修复维度“{name}”，当前主要缺口是{('、'.join(missing) if missing else '可复核证据不足')}。"
            )
    for item in grounding.get("top_issues", [])[:2]:
        if not isinstance(item, dict):
            continue
        rule_id = str(item.get("rule_id", "")).strip()
        reason = str(item.get("reason", "")).strip() or str(item.get("name", "")).strip()
        if rule_id or reason:
            rows.append(f"{rule_id or '当前规则'}：{reason}")
    deduped: List[str] = []
    for row in rows:
        if row not in deduped:
            deduped.append(row)
    return deduped[:3]


def _coach_question_defaults(grounding: Dict[str, Any]) -> List[str]:
    rows: List[str] = []
    for item in grounding.get("weakest_dimensions", [])[:3]:
        if not isinstance(item, dict):
            continue
        name = str(item.get("name", "")).strip()
        for miss in item.get("missing_evidence", [])[:2]:
            miss_text = str(miss).strip()
            if name and miss_text:
                rows.append(f"{name} 这一项的“{miss_text}”现在有吗？如果有，请给页码或附件名。")
    for item in grounding.get("project_snippets", [])[:2]:
        if not isinstance(item, dict):
            continue
        label = str(item.get("label", "")).strip()
        if label:
            rows.append(f"{label} 这一页里，哪一句最能证明你的核心结论？请直接贴原句。")
    return rows[:6]


def _coach_plan_defaults(grounding: Dict[str, Any]) -> List[str]:
    rows: List[str] = []
    for idx, item in enumerate(grounding.get("weakest_dimensions", [])[:3], start=0):
        if not isinstance(item, dict):
            continue
        action = str(item.get("fix_24h", "")).strip()
        name = str(item.get("name", "")).strip()
        prefix = f"P{idx}" if idx <= 2 else f"D{idx - 2}"
        if action:
            rows.append(f"{prefix}：{name}：{action}")
        elif name:
            rows.append(f"{prefix}：{name}：先补 1 条可复核证据并绑定到页码。")
    for item in grounding.get("top_issues", [])[:2]:
        if not isinstance(item, dict):
            continue
        direction = str(item.get("fix_direction", "")).strip()
        rule_id = str(item.get("rule_id", "")).strip()
        if direction:
            rows.append(f"D{len(rows) + 1}：{rule_id or '当前问题'}：{direction}")
    return rows[:6]


def _coach_knowledge_defaults(grounding: Dict[str, Any]) -> List[str]:
    rows: List[str] = []
    for item in grounding.get("kg_hits", [])[:3]:
        if not isinstance(item, dict):
            continue
        name = str(item.get("name", "")).strip()
        if not name:
            continue
        summary = str(item.get("summary", "")).strip()
        rows.append(f"{name}：现在有用，因为{summary or '它正好对应当前最低分维度'}。")
    return rows[:3]


def _fill_coach_payload(parsed: Dict[str, Any], grounding: Dict[str, Any], question: str = "") -> Dict[str, Any]:
    payload = dict(parsed or {}) if isinstance(parsed, dict) else {}
    if not isinstance(payload.get("diagnosis", []), list) or not payload.get("diagnosis"):
        payload["diagnosis"] = _coach_diagnosis_defaults(grounding)
    if not isinstance(payload.get("questions", []), list) or not payload.get("questions"):
        payload["questions"] = _coach_question_defaults(grounding)
    if not isinstance(payload.get("plan", []), list) or not payload.get("plan"):
        payload["plan"] = _coach_plan_defaults(grounding)
    if not isinstance(payload.get("risks", []), list) or not payload.get("risks"):
        payload["risks"] = _coach_risk_defaults(grounding)
    if not isinstance(payload.get("knowledge", []), list) or not payload.get("knowledge"):
        payload["knowledge"] = _coach_knowledge_defaults(grounding)
    direct_answer = str(payload.get("direct_answer", "")).strip()
    if not direct_answer:
        payload["direct_answer"] = _coach_direct_answer_default(grounding, question)
    return payload


def _friendly_short_content_hint() -> str:
    return "你的商业计划书内容较少，建议补充用户痛点、市场规模、商业模式和单位经济后再提交，我会给你更精准的诊断。"


def _select_top_issues(issues: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    if not issues:
        return []
    severity_rank = {"高": 0, "中高": 1, "中": 2, "低": 3}
    sorted_issues = sorted(issues, key=lambda item: severity_rank.get(item.get("severity", "中"), 9))
    unique: List[Dict[str, Any]] = []
    seen = set()
    for item in sorted_issues:
        rule_id = str(item.get("rule_id", "")).strip()
        if rule_id and rule_id in seen:
            continue
        if rule_id:
            seen.add(rule_id)
        unique.append(item)
    return unique[:3]


def _load_kg_strategies(issues: List[Dict[str, Any]], track: str) -> List[Dict[str, Any]]:
    strategies = []
    for issue in issues:
        rule_id = issue.get("rule_id", "")
        relation = query_client.query_common_mistake_and_fix(rule_id=rule_id)
        cases = query_client.query_case(rule_id, track)[:2]
        strategies.append(
            {
                "rule_id": rule_id,
                "common_mistake": relation.get("common_mistake", ""),
                "fix_strategy": relation.get("fix_strategy", issue.get("fix_direction", "")),
                "cases": cases
            }
        )
    return strategies


def _issue_anchor(issue: Dict[str, Any]) -> str:
    return (
        str(issue.get("problem_anchor", "")).strip()
        or str(issue.get("problem_quote", "")).strip()
        or str(issue.get("reason", "")).strip()
        or "未提取到稳定定位依据"
    )


def _build_retrieved_subgraph(issues: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    for issue in issues[:3]:
        hypergraph_info = issue.get("hypergraph_info", {}) if isinstance(issue.get("hypergraph_info", {}), dict) else {}
        rows.append(
            {
                "rule_id": str(issue.get("rule_id", "")).strip(),
                "fallacy_label": str(issue.get("name", "")).strip() or str(issue.get("description", "")).strip()[:40],
                "edge_type": str(hypergraph_info.get("hyperedge_type", "")).strip(),
                "related_nodes": hypergraph_info.get("related_nodes", []) if isinstance(hypergraph_info.get("related_nodes", []), list) else [],
                "abnormal_nodes": hypergraph_info.get("abnormal_nodes", []) if isinstance(hypergraph_info.get("abnormal_nodes", []), list) else [],
            }
        )
    return rows


def _extract_generated_questions(text: str) -> List[str]:
    raw = str(text or "").strip()
    if not raw:
        return []
    rows: List[str] = []
    in_question_section = False
    for line in raw.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        if stripped.startswith("### "):
            in_question_section = stripped == "### 启发式追问"
            continue
        if in_question_section:
            cleaned = re.sub(r"^[-*\d\.\s]+", "", stripped).strip()
            if cleaned:
                rows.append(cleaned)
    if rows:
        dedup: List[str] = []
        for item in rows:
            if item not in dedup:
                dedup.append(item)
        return dedup[:6]

    fallback = re.findall(r"[^。！？\n]*[？?]", raw)
    dedup = []
    for item in fallback:
        clean = item.strip()
        if clean and clean not in dedup:
            dedup.append(clean)
    return dedup[:6]


def _log_pressure_test_trace(
    *,
    track: str,
    issues: List[Dict[str, Any]],
    strategies: List[Dict[str, Any]],
    response: str,
    source: str,
) -> None:
    retrieved_subgraph = _build_retrieved_subgraph(issues)
    fallacy_labels = [item.get("fallacy_label", "") for item in retrieved_subgraph if str(item.get("fallacy_label", "")).strip()]
    selected_strategy = [str(item.get("fix_strategy", "")).strip() for item in strategies if str(item.get("fix_strategy", "")).strip()]
    generated_questions = _extract_generated_questions(response)
    logger.info(
        "项目教练压力测试链路",
        agent_name="project_coach",
        track=track,
        source=source,
        fallacy_label=fallacy_labels[:3],
        retrieved_heterogeneous_subgraph=retrieved_subgraph,
        selected_strategy=selected_strategy[:3],
        generated_question=generated_questions[0] if generated_questions else "",
        generated_questions=generated_questions[:6],
    )


def _build_fallback_output(issues: List[Dict[str, Any]], score: Dict[str, Any], strategies: List[Dict[str, Any]], track: str) -> str:
    top_issues = _select_top_issues(issues)
    dim_scores = score.get("dimension_scores", {}) if isinstance(score, dict) and isinstance(score.get("dimension_scores", {}), dict) else {}
    dim_details = score.get("dimension_details", []) if isinstance(score, dict) and isinstance(score.get("dimension_details", []), list) else []
    detail_map = {
        str(item.get("name", "")).strip(): item
        for item in dim_details
        if isinstance(item, dict) and str(item.get("name", "")).strip()
    }
    weakest_dims = sorted(dim_scores.items(), key=lambda x: float(x[1] or 0))[:3]
    weakest_text = "、".join([f"{name}({float(value or 0):.1f}/10)" for name, value in weakest_dims]) if weakest_dims else "证据强度"
    total_score = float(score.get("weighted_total_100", 0) or 0) if isinstance(score, dict) else 0

    if not top_issues:
        top_issues = [
            {
                "rule_id": "H15",
                "severity": "中高",
                "description": "评分项证据不足",
                "hypergraph_info": {"hyperedge_type": "项目落地闭环超边"},
                "problem_anchor": "未检测到完整证据链，请先补齐调研数据与指标说明。",
                "name": "评分项证据不足",
                "reason": "未检测到完整证据链",
            }
        ]

    diagnosis_lines = []
    for idx, item in enumerate(top_issues[:3], start=1):
        rule_id = str(item.get("rule_id", "")).strip()
        severity = str(item.get("severity", "")).strip()
        name = str(item.get("name", "") or item.get("description", "")).strip()
        anchor = _issue_anchor(item)
        edge_type = str(item.get("hypergraph_info", {}).get("hyperedge_type", "项目落地闭环超边")).strip() if isinstance(item.get("hypergraph_info"), dict) else "项目落地闭环超边"
        reason = str(item.get("reason", "") or item.get("description", "")).strip()
        diagnosis_lines.append(
            f"- [{rule_id}|{severity}] {name}；"
            f"断裂点：{edge_type}；"
            f"定位依据：{anchor}；"
            + (f"原因：{reason[:80]}；" if reason else "")
            + f"优先级：P{idx}"
        )

    for dim_name, dim_score in weakest_dims[:2]:
        detail = detail_map.get(dim_name.strip(), {})
        rationale = str(detail.get("display_rationale", "") or detail.get("llm_reason", "")).strip()
        missing = [str(v).strip() for v in (detail.get("missing_evidence", []) or detail.get("display_missing_evidence", []))[:2] if str(v).strip()]
        fix_24h = str(detail.get("fix_24h", "") or detail.get("minimal_fix_24h", "")).strip()
        if len(diagnosis_lines) >= 4:
            break
        line = f"- 维度「{dim_name.strip()}」得分 {float(dim_score or 0):.1f}/10"
        if missing:
            line += f"，缺失证据：{'、'.join(missing)}"
        if rationale:
            line += f"；评分理由：{rationale[:80]}"
        if fix_24h:
            line += f"；24h修复：{fix_24h[:60]}"
        diagnosis_lines.append(line)

    risk_lines = []
    for item in top_issues[:3]:
        rule_id = str(item.get("rule_id", "")).strip()
        name = str(item.get("name", "") or item.get("rule_id", "证据强度")).strip()
        anchor = _issue_anchor(item)
        fix_dir = str(item.get("fix_direction", "") or item.get("description", "")).strip()
        risk_text = f"- 规则 `{rule_id}`（{name}）："
        if anchor and anchor != "未提取到稳定定位依据":
            risk_text += f"项目文本中「{anchor[:60]}」部分存在问题，"
        risk_text += f"如不修复，评审将认定{name}缺少可信支撑"
        if fix_dir:
            risk_text += f"。修复方向：{fix_dir[:60]}"
        risk_lines.append(risk_text)

    for dim_name, dim_score in weakest_dims[:1]:
        s = float(dim_score or 0)
        if s < 3.0:
            detail = detail_map.get(dim_name.strip(), {})
            missing = [str(v).strip() for v in (detail.get("missing_evidence", []) or [])[:2] if str(v).strip()]
            risk_text = f"- 维度「{dim_name.strip()}」仅 {s:.1f}/10"
            if missing:
                risk_text += f"，缺失{('、'.join(missing))}，"
            else:
                risk_text += "，证据支撑不足，"
            risk_text += "如不补齐该维度将持续压制总分"
            if len(risk_lines) < 4:
                risk_lines.append(risk_text)

    questions = []
    for dim_name, dim_score in weakest_dims[:2]:
        detail = detail_map.get(dim_name.strip(), {})
        missing = [str(v).strip() for v in (detail.get("missing_evidence", []) or [])[:2] if str(v).strip()]
        quote = str(detail.get("evidence_anchor_quote", "")).strip()
        for miss in missing[:1]:
            questions.append(f"- 维度「{dim_name.strip()}」的「{miss}」现在有具体数据吗？如果有，请给出数值和来源。")
        if quote:
            questions.append(f"- 维度「{dim_name.strip()}」中「{quote[:50]}」这句结论，能附上原始数据或页码吗？")
        elif float(dim_score or 0) < 3.0:
            questions.append(f"- 维度「{dim_name.strip()}」当前仅 {float(dim_score or 0):.1f}/10，你能列出哪些已完成的验证动作？请给数量。")

    for issue in top_issues[:3]:
        rule_id = str(issue.get("rule_id", "")).strip()
        name = str(issue.get("name", "")).strip()
        anchor = _issue_anchor(issue)
        if anchor and anchor != "未提取到稳定定位依据":
            questions.append(f"- 规则 `{rule_id}`（{name}）定位在「{anchor[:50]}」，你打算怎么修改这段？请给出具体改写方向。")
        else:
            questions.append(f"- 针对规则 `{rule_id}`（{name}），你能在24小时内补齐什么证据？请给文件名。")

    dedup_questions: List[str] = []
    for line in questions:
        if line not in dedup_questions:
            dedup_questions.append(line)
    questions = dedup_questions[:8]

    plan_lines = []
    first_rule_id = str(top_issues[0].get("rule_id", "")).strip() if top_issues else ""
    first_rule_name = str(top_issues[0].get("name", "")).strip() if top_issues else ""
    plan_lines.append(f"- 任务目标：72小时内优先修复 `{first_rule_id}`（{first_rule_name}），并提升 {weakest_text} 的证据强度")

    strategy = strategies[0] if strategies else {}
    fix_strategy = str(strategy.get("fix_strategy", "")).strip()
    common_mistake = str(strategy.get("common_mistake", "")).strip()
    if fix_strategy:
        plan_lines.append(f"- 方法支撑：{fix_strategy}")
    if common_mistake:
        plan_lines.append(f"- 常见误区：{common_mistake[:80]}")

    for idx, (dim_name, dim_score) in enumerate(weakest_dims[:3], start=1):
        detail = detail_map.get(dim_name.strip(), {})
        fix_24h = str(detail.get("fix_24h", "") or detail.get("minimal_fix_24h", "")).strip()
        fix_72h = str(detail.get("fix_72h", "") or detail.get("minimal_fix_72h", "")).strip()
        missing = [str(v).strip() for v in (detail.get("missing_evidence", []) or [])[:2] if str(v).strip()]
        if idx == 1:
            if fix_24h:
                plan_lines.append(f"- D1：{dim_name.strip()} — {fix_24h}")
            elif missing:
                plan_lines.append(f"- D1：{dim_name.strip()} — 补充{('、'.join(missing))}，标注来源和页码")
            else:
                plan_lines.append(f"- D1：{dim_name.strip()} — 将定性结论改写为带数据来源的定量表述，统一口径")
        elif idx == 2:
            if fix_72h:
                plan_lines.append(f"- D2：{dim_name.strip()} — {fix_72h}")
            elif missing:
                plan_lines.append(f"- D2：{dim_name.strip()} — 补充{('、'.join(missing))}并形成指标看板")
            else:
                plan_lines.append(f"- D2：{dim_name.strip()} — 形成指标看板（至少3个核心指标），给出当前值和目标值")
        else:
            if fix_72h:
                plan_lines.append(f"- D3：{dim_name.strip()} — {fix_72h}")
            else:
                plan_lines.append(f"- D3：{dim_name.strip()} — 整理完整附件包，确保每条结论可溯源")

    for issue in top_issues[:2]:
        rule_id = str(issue.get("rule_id", "")).strip()
        fix_dir = str(issue.get("fix_direction", "")).strip()
        if fix_dir:
            plan_lines.append(f"- 规则 `{rule_id}` 修复：{fix_dir}")

    verification_items = []
    for dim_name, dim_score in weakest_dims[:2]:
        detail = detail_map.get(dim_name.strip(), {})
        missing = [str(v).strip() for v in (detail.get("missing_evidence", []) or [])[:1] if str(v).strip()]
        if missing:
            verification_items.append(f"{dim_name.strip()}的{missing[0]}")
    if verification_items:
        plan_lines.append(f"- 验收标准：{'、'.join(verification_items[:3])}均已补齐且可溯源；总分从 {total_score:.1f} 提升至 {min(total_score + 8, 100):.1f} 以上")
    else:
        plan_lines.append(f"- 验收标准：最低分维度证据补齐且可溯源；总分从 {total_score:.1f} 提升至 {min(total_score + 8, 100):.1f} 以上")

    knowledge_lines = []
    case_names: List[str] = []
    for st in strategies:
        for row in st.get("cases", []):
            if isinstance(row, dict):
                cname = str(row.get("name", "")).strip()
                if cname and cname not in case_names:
                    case_names.append(cname)
    case_names = case_names[:2]

    for idx, (dim_name, _) in enumerate(weakest_dims[:2], start=1):
        plan_lines_prefix = f"- 概念{idx}：「{dim_name.strip()}证据标准」（原因：直连当前最低分维度 {dim_name.strip()}）"
        knowledge_lines.append(plan_lines_prefix)

    if fix_strategy:
        knowledge_lines.append(f"- 方法：「{fix_strategy}」（原因：直接修复 `{first_rule_id}`）")
    knowledge_lines.append("- 方法：证据链反推法（原因：把结论映射到原始证据）")

    for idx, cname in enumerate(case_names[:2], start=1):
        knowledge_lines.append(f"- 案例{idx}：「{cname}」（原因：可复用其证据组织结构）")

    if track and track != "所有赛道":
        knowledge_lines.append(f"- 赛道适配：{track}")

    return (
        "### 核心瓶颈诊断\n"
        + "\n".join(diagnosis_lines)
        + "\n\n### 风险预警\n"
        + "\n".join(risk_lines)
        + "\n\n### 启发式追问\n"
        + "\n".join(questions)
        + "\n\n### 修复任务规划\n"
        + "\n".join(plan_lines)
        + "\n\n### 知识推送\n"
        + "\n".join(knowledge_lines)
    )


def _is_detailed_output(output: str) -> bool:
    if len(output.strip()) < 500:
        return False
    bullets = [line for line in output.splitlines() if line.strip().startswith("-")]
    if len(bullets) < 12:
        return False
    required_keywords = ["D1", "D2", "D3", "验收标准", "定位依据"]
    return all(keyword in output for keyword in required_keywords)


def _is_actionable_chat_output(output: str) -> bool:
    text = str(output or "").strip()
    if len(text) < 120:
        return False
    markers = ["- ", "1.", "2.", "建议", "问题", "参考答案", "下一步", "可执行"]
    return any(marker in text for marker in markers)


def _enforce_sections(text: str, fallback: str, user_question: str = "") -> str:
    required_sections = ["### 核心瓶颈诊断", "### 风险预警", "### 启发式追问", "### 修复任务规划", "### 知识推送"]
    output = str(text)
    if str(user_question or "").strip():
        if _is_actionable_chat_output(output):
            return output
        return fallback
    if all(section in output for section in required_sections) and _is_detailed_output(output):
        return output
    return fallback


def _llm_to_text(response: Any) -> str:
    return str(getattr(response, "content", response))


def validate_input(state: AgentState) -> AgentState:
    artifact = state["artifact_content"].strip()
    warning = ""
    if len(artifact) < 100:
        warning = _friendly_short_content_hint()
    return {**state, "short_content_warning": warning}


def generate_response(state: AgentState) -> AgentState:
    start_time = time.time()
    warning_prefix = state.get("short_content_warning", "").strip()

    top_issues = _select_top_issues(state["consistency_issues"])
    track = state.get("track", "所有赛道")
    kg_strategies = _load_kg_strategies(top_issues, track)
    local_knowledge = build_local_knowledge_context(
        question=str(state.get("user_question", "")).strip(),
        track=track,
        consistency_issues=top_issues,
        top_k=4,
    )
    strategy_names = [str(item.get("fix_strategy", "")).strip() for item in kg_strategies if str(item.get("fix_strategy", "")).strip()]
    local_hit_names = [str(item.get("name", "")).strip() for item in local_knowledge.get("hits", []) if isinstance(item, dict) and str(item.get("name", "")).strip()]
    logger.debug(
        "项目教练上下文已组装",
        selected_rule_ids=[str(item.get("rule_id", "")).strip() for item in top_issues],
        selected_strategy=strategy_names[:6],
        local_knowledge_hits=local_hit_names[:6],
        local_knowledge_hit_count=len(local_hit_names),
    )
    grounding = _build_chat_grounding(
        artifact_content=state["artifact_content"],
        user_question=str(state.get("user_question", "")).strip(),
        issues=top_issues,
        score=state["initial_score"],
        analysis_context=str(state.get("analysis_context", "")).strip(),
        kg_strategies=kg_strategies,
        local_knowledge=local_knowledge,
        conversation_history=state["conversation_history"],
        track=track,
    )
    user_question = str(state.get("user_question", "")).strip()
    fallback = _render_coach_output(_fill_coach_payload({}, grounding, user_question), user_question) or _build_fallback_output(top_issues, state["initial_score"], kg_strategies, track)

    deepseek_key = _resolve_deepseek_key()
    if not deepseek_key or deepseek_key == "your_deepseek_api_key":
        logger.warning("项目教练：API Key未配置，使用兜底回复")
        response = fallback
        _log_pressure_test_trace(
            track=track,
            issues=top_issues,
            strategies=kg_strategies,
            response=response,
            source="fallback_no_api_key",
        )
        if warning_prefix:
            response = f"### 输入质量提醒\n- {warning_prefix}\n\n{response}"
        return {
            **state,
            "response": response,
            "trace_payload": _build_project_trace_payload(grounding),
            "llm_status": {
                "configured": False,
                "attempted": False,
                "used": False,
                "source": "fallback_no_api_key",
                "model": _resolve_deepseek_model(),
                "error": "DEEPSEEK_API_KEY未配置",
            },
        }

    try:
        # 添加超时处理
        import signal
        from contextlib import contextmanager

        @contextmanager
        def timeout_context(seconds):
            def timeout_handler(signum, frame):
                raise TimeoutError("LLM调用超时")
            
            signal.signal(signal.SIGALRM, timeout_handler)
            signal.alarm(seconds)
            try:
                yield
            finally:
                signal.alarm(0)

        # Windows无SIGALRM，避免触发无意义异常导致总是走兜底
        supports_alarm = hasattr(signal, "SIGALRM")

        def _run_llm() -> str:
            grounding_json = json.dumps(grounding, ensure_ascii=False)
            full_prompt = render_prompt(
                "project_coach_grounded_full_prompt.txt",
                grounding_json=grounding_json,
            )
            lite_prompt = render_prompt(
                "project_coach_grounded_lite_prompt.txt",
                grounding_json=grounding_json,
            )
            prefer_full = _wants_full_coach_diagnosis(str(state.get("user_question", "")).strip())
            attempts = [
                ("llm_grounded_json", full_prompt, _resolve_timeout()),
                ("llm_grounded_json_lite", lite_prompt, max(20, min(_resolve_timeout(), 75))),
            ] if prefer_full else [
                ("llm_grounded_json_lite", lite_prompt, max(20, min(_resolve_timeout(), 75))),
                ("llm_grounded_json", full_prompt, _resolve_timeout()),
            ]
            parsed = None
            errors: List[str] = []
            source_tag = ""
            for current_source, current_prompt, current_timeout in attempts:
                parsed, current_error = deepseek_generate_json(
                    prompt=current_prompt,
                    model=_resolve_deepseek_model(),
                    timeout=current_timeout,
                )
                if parsed is not None:
                    source_tag = current_source
                    break
                errors.append(f"{current_source}: {current_error or 'unknown'}")
            if parsed is None:
                raise RuntimeError(" || ".join(errors) or "DeepSeek生成失败")
            normalized = _fill_coach_payload(parsed, grounding, str(state.get("user_question", "")).strip())
            result = _render_coach_output(normalized, str(state.get("user_question", "")).strip())
            if not result:
                raise RuntimeError("项目教练结构化输出不完整")
            state["coach_llm_source"] = source_tag
            return result

        if supports_alarm:
            with timeout_context(_resolve_timeout() + 20):
                response = _run_llm()
        else:
            response = _run_llm()
        
        latency = round(time.time() - start_time, 3)
        logger.info(
            "项目教练LLM调用成功",
            model=_resolve_deepseek_model(),
            track=track,
            issue_count=len(top_issues),
            selected_rule_ids=[str(item.get("rule_id", "")).strip() for item in top_issues],
            selected_strategy=strategy_names[:6],
            local_knowledge_hit_count=len(local_hit_names),
            has_user_question=bool(str(state.get("user_question", "")).strip()),
            grounding_issue_count=len(grounding.get("top_issues", [])),
            grounding_snippet_count=len(grounding.get("project_snippets", [])),
            latency=latency
        )
        _log_pressure_test_trace(
            track=track,
            issues=top_issues,
            strategies=kg_strategies,
            response=response,
            source="llm",
        )
        llm_status = {
            "configured": True,
            "attempted": True,
            "used": True,
            "source": str(state.get("coach_llm_source", "llm_grounded_json")).strip() or "llm_grounded_json",
            "model": _resolve_deepseek_model(),
            "error": "",
        }
    except Exception as e:
        latency = round(time.time() - start_time, 3)
        logger.error(
            "项目教练LLM调用异常",
            error=str(e)[:200],
            track=track,
            grounding_issue_count=len(grounding.get("top_issues", [])),
            grounding_snippet_count=len(grounding.get("project_snippets", [])),
            latency=latency
        )
        response = fallback
        _log_pressure_test_trace(
            track=track,
            issues=top_issues,
            strategies=kg_strategies,
            response=response,
            source="fallback_exception",
        )
        llm_status = {
            "configured": True,
            "attempted": True,
            "used": False,
            "source": "fallback_exception",
            "model": _resolve_deepseek_model(),
            "error": str(e)[:240],
        }
    if warning_prefix:
        response = f"### 输入质量提醒\n- {warning_prefix}\n\n{response}"
    return {**state, "response": response, "trace_payload": _build_project_trace_payload(grounding), "llm_status": llm_status}


workflow = StateGraph(AgentState)
workflow.add_node("validate_input", validate_input)
workflow.add_node("generate_response", generate_response)
workflow.set_entry_point("validate_input")
workflow.add_edge("validate_input", "generate_response")
workflow.add_edge("generate_response", END)

memory = MemorySaver()
app = workflow.compile(checkpointer=memory)


def run_project_coach_with_meta(
    artifact_content: str,
    consistency_issues: List[Dict[str, Any]],
    initial_score: Dict[str, Any],
    conversation_history: List[Dict[str, str]],
    project_id: str,
    track: str = "所有赛道",
    analysis_context: str = "",
    user_question: str = "",
) -> Dict[str, Any]:
    state = {
        "artifact_content": artifact_content,
        "consistency_issues": consistency_issues,
        "initial_score": initial_score,
        "conversation_history": conversation_history,
        "short_content_warning": "",
        "track": track,
        "analysis_context": analysis_context,
        "user_question": user_question,
        "response": "",
        "trace_payload": {},
        "llm_status": {},
    }
    return app.invoke(state, config={"configurable": {"thread_id": project_id}})


def run_project_coach(
    artifact_content: str,
    consistency_issues: List[Dict[str, Any]],
    initial_score: Dict[str, Any],
    conversation_history: List[Dict[str, str]],
    project_id: str,
    track: str = "所有赛道",
    analysis_context: str = "",
    user_question: str = "",
) -> str:
    result = run_project_coach_with_meta(
        artifact_content=artifact_content,
        consistency_issues=consistency_issues,
        initial_score=initial_score,
        conversation_history=conversation_history,
        project_id=project_id,
        track=track,
        analysis_context=analysis_context,
        user_question=user_question,
    )
    return str(result.get("response", "")).strip()


PROJECT_COACH_WORKFLOW_SECTIONS: Dict[str, List[str]] = {
    "idea_validation": ["创意定义", "伪需求风险", "竞品或替代方案", "下一步验证建议"],
    "business_canvas": ["客户与付费方", "触达渠道", "收入来源", "核心资源", "当前最大逻辑风险"],
    "logic_check": ["发现的矛盾点", "对应依据", "为什么矛盾", "修改建议"],
    "research_retro": ["本轮调研结论", "结论依据", "哪些属于推断", "还缺什么证据", "下一轮调研任务"],
    "strategy_council": ["市场分析 Agent", "财务分析 Agent", "文案润色 Agent", "主持结论", "下一步分工"],
}

COUNCIL_ROLE_META: Dict[str, Dict[str, str]] = {
    "market": {"title": "市场分析 Agent", "label": "市场分析"},
    "finance": {"title": "财务分析 Agent", "label": "财务分析"},
    "copy": {"title": "文案润色 Agent", "label": "文案润色"},
}


def _normalize_council_roles(roles: List[str]) -> List[str]:
    alias_map = {
        "market": "market",
        "市场": "market",
        "市场分析": "market",
        "finance": "finance",
        "财务": "finance",
        "财务分析": "finance",
        "copy": "copy",
        "文案": "copy",
        "文案润色": "copy",
    }
    selected: List[str] = []
    for raw in roles or []:
        key = alias_map.get(str(raw or "").strip().lower(), alias_map.get(str(raw or "").strip(), ""))
        if key and key not in selected:
            selected.append(key)
    return selected or ["market", "finance", "copy"]


def _workflow_sections(workflow_mode: str, council_roles: List[str] = None) -> List[str]:
    mode = str(workflow_mode or "").strip()
    if mode != "strategy_council":
        return list(PROJECT_COACH_WORKFLOW_SECTIONS.get(mode, []))
    sections = [COUNCIL_ROLE_META[role]["title"] for role in _normalize_council_roles(council_roles or [])]
    sections.extend(["主持结论", "下一步分工"])
    return sections


def _render_workflow_response(opening: str, sections: List[str], content: Dict[str, Any], bullet_limit: int) -> str:
    parts: List[str] = []
    intro = str(opening or "").strip()
    if intro:
        parts.extend([intro, ""])
    for title in sections:
        raw = content.get(title, content.get(title.replace("或", "/"), []))
        rows = raw if isinstance(raw, list) else [raw]
        normalized = [f"- {str(item).strip()}" for item in rows if str(item).strip()]
        if not normalized:
            continue
        parts.append(f"### {title}")
        parts.extend(normalized[: max(1, bullet_limit)])
        parts.append("")
    return "\n".join(parts).strip()


def _project_workflow_fallback(workflow_mode: str, grounding: Dict[str, Any], council_roles: List[str] = None) -> str:
    weakest = grounding.get("weakest_dimensions", []) if isinstance(grounding.get("weakest_dimensions", []), list) else []
    snippets = grounding.get("project_snippets", []) if isinstance(grounding.get("project_snippets", []), list) else []
    top_issues = grounding.get("top_issues", []) if isinstance(grounding.get("top_issues", []), list) else []
    quote = str((snippets[0] or {}).get("quote", "")).strip() if snippets else ""
    quote_label = str((snippets[0] or {}).get("label", "")).strip() if snippets else ""
    quote_line = f"原文线索：{quote_label} {quote}".strip() if quote or quote_label else ""
    if workflow_mode == "idea_validation":
        risk = _clean_runtime_noise(
            str((top_issues[0] or {}).get("reason", "")).strip() if top_issues else "",
            "当前创意还缺少足够验证，不适合直接下结论。",
        )
        return _render_workflow_response(
            "先别急着证明创意有多大，当前更重要的是把问题边界和第一性验证补齐。",
            _workflow_sections(workflow_mode),
            {
                "创意定义": [f"先把创意收敛成一句话定义，不要同时混入产品、渠道和盈利叙述。{(' ' + quote_line) if quote_line else ''}"],
                "伪需求风险": [f"当前最大风险是：{risk}"],
                "竞品或替代方案": ["先写清用户现在不用你时会怎么解决，这一步比直接讲优势更重要。"],
                "下一步验证建议": ["先验证用户是否真的反复遇到这个问题，以及是否愿意为结果付出时间、金钱或切换成本。"],
            },
            3,
        )
    if workflow_mode == "business_canvas":
        return _render_workflow_response(
            "这类问题不需要把商业模式一次讲满，先把最小成交闭环讲顺更关键。",
            _workflow_sections(workflow_mode),
            {
                "客户与付费方": ["先分清谁使用、谁决策、谁付款，避免三者混成同一类人。"],
                "触达渠道": ["现阶段只保留你最真实可达的一条渠道，不要同时写很多想象渠道。"],
                "收入来源": ["把一次交易怎么发生、谁付费、如何复购写清楚。"],
                "核心资源": ["重点回答你们现在手里已经有的资源，而不是未来可能会有的资源。"],
                "当前最大逻辑风险": [f"当前最大风险集中在：{_clean_runtime_noise(str((top_issues[0] or {}).get('reason', '')).strip() if top_issues else '', '商业链条还没有闭环。')}"],
            },
            3,
        )
    if workflow_mode == "research_retro":
        weakest_name = str((weakest[0] or {}).get("name", "")).strip() if weakest else ""
        return _render_workflow_response(
            "这轮复盘先区分哪些已经能成立，哪些还只是顺手写上去的判断。",
            _workflow_sections(workflow_mode),
            {
                "本轮调研结论": [f"先把这一轮真正能站住的结论收敛成 1-2 句，不要把猜测和已验证结果混在一起。{(' 当前薄弱维度：' + weakest_name) if weakest_name else ''}"],
                "结论依据": [f"当前最值得回看的依据是：{quote_line or '访谈原话、问卷结果、样本记录或外部数据来源。'}"],
                "哪些属于推断": ["只要结论后面暂时接不上样本、数字、来源或原话，就先标成推断，不要写成已验证事实。"],
                "还缺什么证据": [f"优先补：{str((weakest[0] or {}).get('missing', '')).strip() if weakest else '能直接支撑本轮结论的样本、页码和原始记录。'}"],
                "下一轮调研任务": ["下一轮只围绕 1 个关键疑问补样本，形成“问题-样本-证据-结论”闭环。"],
            },
            3,
        )
    if workflow_mode == "strategy_council":
        top_reason = _clean_runtime_noise(
            str((top_issues[0] or {}).get("reason", "")).strip() if top_issues else "",
            "当前版本需要多视角会商后再决定先修哪一块。",
        )
        selected_roles = _normalize_council_roles(council_roles or [])
        council_content: Dict[str, Any] = {}
        if "market" in selected_roles:
            council_content["市场分析 Agent"] = [f"先确认目标用户、场景和市场切口是否真实，不要在大市场叙事里跳过可触达范围。{(' ' + quote_line) if quote_line else ''}"]
        if "finance" in selected_roles:
            council_content["财务分析 Agent"] = ["先把收入、成本和回本路径收成一条最小闭环，再讨论扩大规模。"]
        if "copy" in selected_roles:
            council_content["文案润色 Agent"] = ["当前表达要减少大词堆叠，把结论、数字和证据位置写在同一段里。"]
        council_content["主持结论"] = [f"当前优先级最高的是：{top_reason}"]
        council_content["下一步分工"] = ["先补一页最关键证据，再重写对应叙事段落，最后回来看财务与市场是否对齐。"]
        return _render_workflow_response(
            "这一轮会商先不追求面面俱到，先收敛出最该先修的一处。",
            _workflow_sections(workflow_mode, selected_roles),
            council_content,
            3,
        )
    return _render_workflow_response(
        "先找最容易被评委追问穿的一处矛盾，再回头调整整条叙事链。",
        _workflow_sections(workflow_mode),
        {
            "发现的矛盾点": [f"当前最值得先查的一处矛盾是：{_clean_runtime_noise(str((top_issues[0] or {}).get('name', '')).strip() if top_issues else '', '用户、渠道和收费路径之间是否一致。')}"],
            "对应依据": [f"可优先回看：{quote_line or '如果用户贴了单段文本，就先对着这段文本本身；否则回看当前版本中涉及用户、渠道和收费表述的页面。'}"],
            "为什么矛盾": ["如果单段文本内部出现因果跳步、结论先行、证据不足，或者项目层面的目标客群、成交路径和证据口径对不上，评委会都会直接怀疑逻辑可靠性。"],
            "修改建议": ["先保留最成立的一条链路；如果是段落问题，就把“结论-依据-限定条件”补齐后再写判断。"],
        },
        3,
    )


def _valid_project_workflow_output(workflow_mode: str, text: str, council_roles: List[str] = None) -> bool:
    output = str(text or "").strip()
    sections = _workflow_sections(workflow_mode, council_roles)
    if not output:
        return False
    matches = sum(1 for title in sections if f"### {title}" in output)
    minimum = max(2, min(len(sections), 3))
    return matches >= minimum and len(output) >= 120


def run_project_coach_workflow_with_meta(
    artifact_content: str,
    consistency_issues: List[Dict[str, Any]],
    initial_score: Dict[str, Any],
    conversation_history: List[Dict[str, str]],
    project_id: str,
    workflow_mode: str,
    track: str = "所有赛道",
    analysis_context: str = "",
    user_question: str = "",
    council_roles: List[str] = None,
    council_depth: str = "deep",
) -> Dict[str, Any]:
    mode = str(workflow_mode or "").strip()
    if mode not in PROJECT_COACH_WORKFLOW_SECTIONS:
        return run_project_coach_with_meta(
            artifact_content=artifact_content,
            consistency_issues=consistency_issues,
            initial_score=initial_score,
            conversation_history=conversation_history,
            project_id=project_id,
            track=track,
            analysis_context=analysis_context,
            user_question=user_question,
        )
    selected_roles = _normalize_council_roles(council_roles or [])
    depth = "quick" if str(council_depth or "").strip() == "quick" else "deep"
    top_issues = _select_top_issues(consistency_issues)
    kg_strategies = _load_kg_strategies(top_issues, track)
    local_knowledge = build_local_knowledge_context(
        question=str(user_question or "").strip(),
        track=track,
        consistency_issues=top_issues,
        top_k=4,
    )
    grounding = _build_chat_grounding(
        artifact_content=artifact_content,
        user_question=str(user_question or "").strip(),
        issues=top_issues,
        score=initial_score,
        analysis_context=str(analysis_context or "").strip(),
        kg_strategies=kg_strategies,
        local_knowledge=local_knowledge,
        conversation_history=conversation_history,
        track=track,
    )
    fallback = _project_workflow_fallback(mode, grounding, selected_roles)
    deepseek_key = _resolve_deepseek_key()
    if not deepseek_key or deepseek_key == "your_deepseek_api_key":
        return {
            "response": fallback,
            "trace_payload": _build_project_trace_payload(grounding),
            "llm_status": {
                "configured": False,
                "attempted": False,
                "used": False,
                "source": "fallback_no_api_key",
                "model": _resolve_deepseek_model(),
                "error": "DEEPSEEK_API_KEY未配置",
            },
        }
    workflow_sections = _workflow_sections(mode, selected_roles)
    sections = "、".join([f"### {title}" for title in workflow_sections])
    council_note = ""
    if mode == "strategy_council":
        role_labels = "、".join([COUNCIL_ROLE_META[role]["label"] for role in selected_roles])
        council_note = (
            f"8) 本轮启用角色只有：{role_labels}；未启用角色不要硬写。\n"
            f"9) 每个已启用角色至少引用 1 条项目原文或检索片段，格式可写成“原文：……”或“依据：……”\n"
            f"10) 当前会商深度为：{depth}。quick 模式每节 1-2 条；deep 模式每节 2-4 条，且要先判断优先级。\n"
        )
    prompt = render_prompt(
        "project_coach_workflow_prompt.txt",
        workflow_mode=mode,
        user_question=user_question,
        grounding_json=json.dumps(grounding, ensure_ascii=False),
        section_titles=sections,
        workflow_extra_note=council_note.strip() or "无",
    )
    content, llm_error = deepseek_generate_json(
        prompt=(
            prompt
            + "\n请只返回 JSON。可包含 opening 字段作为开头判断；其余章节名分别映射为键，值为字符串数组或单个字符串。"
        ),
        model=_resolve_deepseek_model(),
        timeout=max(20, min(_resolve_timeout(), 90)),
    )
    if content is not None and isinstance(content, dict):
        response = _render_workflow_response(
            str(content.get("opening", "")).strip(),
            workflow_sections,
            content,
            2 if depth == "quick" else 4,
        )
        if _valid_project_workflow_output(mode, response, selected_roles):
            return {
                "response": response,
                "trace_payload": _build_project_trace_payload(grounding),
                "llm_status": {
                    "configured": True,
                    "attempted": True,
                    "used": True,
                    "source": f"workflow_{mode}",
                    "model": _resolve_deepseek_model(),
                    "error": "",
                },
            }
    return {
        "response": fallback,
        "trace_payload": _build_project_trace_payload(grounding),
        "llm_status": {
            "configured": True,
            "attempted": True,
            "used": False,
            "source": f"workflow_{mode}_fallback",
            "model": _resolve_deepseek_model(),
            "error": str(llm_error or "workflow_invalid_output")[:160],
        },
    }
