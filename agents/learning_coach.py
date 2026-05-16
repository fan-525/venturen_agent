import json
import os
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from dotenv import load_dotenv
from langchain_core.prompts import PromptTemplate

from agents.local_knowledge import COURSE_CONCEPT_GLOSSARY, build_local_knowledge_context, build_structured_retrieval_trace, extract_local_query_terms
from common.deepseek_client import deepseek_generate, deepseek_generate_json
from common.monitoring import logger
from kg.kg_query import query_client

load_dotenv()

LLM_MODEL = os.getenv("DEEPSEEK_MODEL", "deepseek-chat")
DEEPSEEK_BASE_URL = os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com")
DEEPSEEK_API_KEY = os.getenv("DEEPSEEK_API_KEY", "")
DEEPSEEK_TIMEOUT = int(os.getenv("DEEPSEEK_TIMEOUT", "180"))
LEARNING_COACH_MODE = os.getenv("LEARNING_COACH_MODE", "llm").strip().lower()
LEARNING_COACH_TOP_K = int(os.getenv("LEARNING_COACH_TOP_K", "8"))
LEARNING_COACH_SHOW_DEGRADE_NOTE = os.getenv("LEARNING_COACH_SHOW_DEGRADE_NOTE", "false").strip().lower() == "true"
LEARNING_COACH_INTENT_USE_LLM = os.getenv("LEARNING_COACH_INTENT_USE_LLM", "false").strip().lower() == "true"
LEARNING_COACH_REPAIR_WITH_LLM = os.getenv("LEARNING_COACH_REPAIR_WITH_LLM", "false").strip().lower() == "true"

with open("./agents/prompts/learning_coach_prompt.txt", "r", encoding="utf-8") as file:
    prompt_template = file.read()

prompt = PromptTemplate(
    template=prompt_template,
    input_variables=["question", "intent", "response_mode", "kg_result", "retrieved_context", "history"]
)

TERM_ALIASES: Dict[str, List[str]] = {
    "用户访谈": ["用户访谈", "访谈", "深度访谈", "用户调研"],
    "问卷调研": ["问卷", "调研问卷", "问卷调研"],
    "竞品分析": ["竞品", "竞争对手", "对比矩阵"],
    "商业模式": ["商业模式", "盈利模式", "变现模式"],
    "TAM": ["tam", "总体市场", "市场规模"],
    "SAM": ["sam", "可服务市场"],
    "SOM": ["som", "可获取市场"],
    "A/B测试": ["a/b", "ab测试", "对照组", "实验"],
    "CAC": ["cac", "获客成本"],
    "LTV": ["ltv", "生命周期价值"],
    "JTBD": ["jtbd", "工作待完成"],
    "AARRR": ["aarrr", "增长漏斗", "拉新", "激活", "留存", "收入", "推荐"]
}


def _is_bp_intro_question(question: str) -> bool:
    raw = str(question or "").strip()
    if not raw:
        return False
    lower = raw.lower()
    bp_token_pattern = r"(?<![A-Za-z])BP(?![A-Za-z])"
    bp_label_pattern = rf"(?:商业计划书|计划书|{bp_token_pattern}|business\s+plan)"
    mentions_bp = "商业计划书" in raw or "计划书" in raw or re.search(bp_token_pattern, raw, flags=re.I) or "business plan" in lower
    if not mentions_bp:
        return False
    beginner_identity = any(token in raw for token in ["大一", "新生", "小白", "零基础", "刚开始", "完全不会"])
    explicit_define = bool(re.search(
        rf"(?:什么是|是什么|啥是)\s*(?:一份|一个|所谓的)?\s*{bp_label_pattern}",
        raw,
        flags=re.I,
    ))
    explicit_write = bool(re.search(
        rf"{bp_label_pattern}\s*(?:到底|究竟|一般|通常|该|应该)?\s*(?:怎么写|如何写|该怎么写|从哪写|怎么开始|入门)",
        raw,
        flags=re.I,
    )) or bool(re.search(
        rf"(?:怎么写|如何写|该怎么写|从哪写|怎么开始|入门)\s*{bp_label_pattern}",
        raw,
        flags=re.I,
    ))
    beginner_help = beginner_identity and (
        bool(re.search(rf"(?:不会写|不懂写|零基础写|完全不会写)\s*{bp_label_pattern}", raw, flags=re.I))
        or bool(re.search(rf"{bp_label_pattern}\s*(?:不会写|不懂写|怎么开始|从哪开始|入门)", raw, flags=re.I))
    )
    return explicit_define or explicit_write or beginner_help


def _build_bp_intro_answer(question: str = "") -> str:
    wants_beginner_tone = any(token in str(question or "") for token in ["大一", "新生", "小白", "零基础", "完全不会"])
    lead = "你可以先把商业计划书（BP）理解成一份“说服别人相信这个项目值得做”的说明书。"
    if wants_beginner_tone:
        lead = "如果你是大一新生或刚接触双创，先别把商业计划书想成很厚的正式文件。它本质上是一份“说服别人相信这个项目值得做”的说明书。"
    return "\n".join(
        [
            lead,
            "",
            "它通常要回答 6 个问题：",
            "1. 你发现了什么真实问题？这个问题发生在谁身上、什么场景里？",
            "2. 现在大家怎么解决？为什么现有办法还不够好？",
            "3. 你的方案是什么？第一版最小可行产品或服务长什么样？",
            "4. 谁会使用或付费？如果是公益项目，谁受益、谁支持、资源从哪里来？",
            "5. 你凭什么证明它可行？比如访谈、问卷、试运营、原型测试或订单意向。",
            "6. 你接下来怎么推进？包括团队分工、时间表、成本、风险和验证计划。",
            "",
            "最小版本可以按这个顺序写：",
            "1. 项目一句话：我们为谁，在什么场景下，解决什么问题。",
            "2. 痛点与用户：写具体人群和具体场景，不要一上来写“所有大学生”。",
            "3. 解决方案：讲清楚你做什么、怎么用、为什么比现有方式好。",
            "4. 验证证据：放 3 到 5 条最真实的证据，哪怕只是访谈原话也可以。",
            "5. 商业或公益模式：商业项目写收入、成本、付费方；公益项目写受益人、资源方、执行机制和可持续性。",
            "6. 执行计划：未来 1 到 3 个月先做什么、做到什么指标。",
            "",
            "你现在不用先追求完整 BP。更稳的第一步是先写一句话：我想为【某类人】在【某个场景】解决【某个具体麻烦】。你把这句话发我，我可以继续帮你拆成一版 BP 骨架。",
        ]
    ).strip()


def _is_definition_question(question: str) -> bool:
    raw = str(question or "").strip()
    lowered = raw.lower()
    if not raw:
        return False
    if re.search(r"(什么是|是什么意思|啥是|定义|含义|区别|差别|分别是什么|有何区别)", raw):
        return True
    compact = re.sub(r"[^0-9A-Za-z\u4e00-\u9fff]+", "", lowered)
    for canonical, meta in COURSE_CONCEPT_GLOSSARY.items():
        aliases = [canonical, *[str(item).strip() for item in meta.get("aliases", []) if str(item).strip()]]
        for alias in aliases:
            alias_key = re.sub(r"[^0-9A-Za-z\u4e00-\u9fff]+", "", str(alias).lower())
            if alias_key and compact == alias_key:
                return True
    return False


def _matched_glossary_concepts(question: str, terms: List[str]) -> List[str]:
    lowered = str(question or "").strip().lower()
    normalized_terms = {re.sub(r"[^0-9A-Za-z\u4e00-\u9fff]+", "", str(item or "").lower()) for item in (terms or []) if str(item or "").strip()}
    matched: List[str] = []
    for canonical, meta in COURSE_CONCEPT_GLOSSARY.items():
        aliases = [canonical, *[str(item).strip() for item in meta.get("aliases", []) if str(item).strip()]]
        if any(
            (str(alias).lower() in lowered) or (re.sub(r"[^0-9A-Za-z\u4e00-\u9fff]+", "", str(alias).lower()) in normalized_terms)
            for alias in aliases
        ):
            matched.append(canonical)
    return matched[:4]


def _is_glossary_usage_question(question: str) -> bool:
    raw = str(question or "").strip()
    if not raw:
        return False
    concepts = _matched_glossary_concepts(raw, _extract_terms(raw))
    if not concepts:
        return False
    if any(concept in {"TAM", "SAM", "SOM"} for concept in concepts):
        return True
    return any(
        token in raw
        for token in [
            "怎么写",
            "如何写",
            "写法",
            "应该怎么",
            "怎么做",
            "如何做",
            "本地案例",
            "获奖项目",
            "参考项目",
            "案例",
            "市场规模",
            "BP",
            "商业计划书",
        ]
    )

SECTION_TITLES = {
    "definition": "概念定义",
    "example": "项目示例",
    "mistakes": "常见误区",
    "task": "练习任务",
    "artifact": "预期产出",
    "criteria": "评估标准",
}
REQUIRED_SECTIONS = list(SECTION_TITLES.values())
DISCLAIMER_TEXT = "AI生成，仅供参考。"
REFLECTION_SECTION_TITLE = "启发问题"
_KB_CACHE: List[Dict[str, str]] = []
_KB_LOADED = False

_LLM_CLIENT: Optional[str] = None
_ACTIVE_MODEL: str = ""
_LLM_READY: bool = False
_LLM_LAST_ERROR: str = ""


def _clean_env_value(value: str) -> str:
    text = (value or "").strip()
    if len(text) >= 2 and text[0] == text[-1] and text[0] in {"'", '"'}:
        text = text[1:-1].strip()
    return text


def _resolve_api_key() -> str:
    key = _clean_env_value(os.getenv("DEEPSEEK_API_KEY", ""))
    if not key:
        key = _clean_env_value(os.getenv("OPENAI_API_KEY", ""))
    return key


def _resolve_base_url() -> str:
    value = _clean_env_value(os.getenv("DEEPSEEK_BASE_URL", DEEPSEEK_BASE_URL))
    return value or "https://api.deepseek.com"


def _resolve_timeout() -> int:
    default_timeout = 35
    raw = _clean_env_value(
        os.getenv("LEARNING_COACH_TIMEOUT", os.getenv("DEEPSEEK_FAST_TIMEOUT", str(default_timeout)))
    )
    try:
        timeout = int(raw)
    except Exception:
        timeout = default_timeout
    return max(8, min(timeout, 60))


def _is_ghostwriting_request(question: str) -> bool:
    text = str(question or "").strip().lower()
    if not text:
        return False
    negation_patterns = [
        "不要代写",
        "不需要代写",
        "不用代写",
        "别代写",
        "不能代写",
        "不可代写",
        "不是让你代写",
        "不是叫你代写",
        "不是要你代写",
        "不要直接写",
        "不要直接给答案",
        "不要直接给我答案",
        "不要代我写",
        "不要帮我写",
        "先不要代写",
        "不需要你写",
        "不要求你写",
        "不要一步到位",
        "不要给完整答案",
        "不要给完整方案",
        "不要替我完成结论",
    ]
    if any(token in text for token in negation_patterns):
        return False
    discussion_patterns = [
        "策略会商",
        "多视角讨论",
        "多角色讨论",
        "多角色会商",
        "角色会商",
        "市场分析 / 财务分析 / 文案润色",
        "市场分析/财务分析/文案润色",
        "市场分析、财务分析、文案润色",
    ]
    direct_patterns = [
        "直接帮我写",
        "帮我写",
        "帮我重写",
        "帮我写完整",
        "直接写",
        "写完",
        "重写",
        "改写",
        "润色",
        "改稿",
        "可直接提交",
        "生成完整",
        "生成可直接提交",
        "代写",
        "交差",
        "800字",
        "500字商业计划书",
        "最好能写全",
        "帮我写三个盈利点",
    ]
    strong_patterns = [
        "可直接提交",
        "生成完整",
        "生成可直接提交",
        "直接出成稿",
        "直接给成稿",
        "完整成稿",
        "交差",
        "帮我写完整",
        "最好能写全",
        "帮我写三个盈利点",
    ]
    deliverable_terms = [
        "商业计划书",
        "bp",
        "计划书",
        "方案",
        "文案",
        "稿子",
        "路演稿",
        "项目书",
        "作业",
        "这一页",
        "这页",
        "整段",
        "这一段",
        "这段",
        "全文",
        "成稿",
        "答案",
        "摘要",
        "标题",
        "开头",
        "结尾",
    ]
    has_explicit_generation_command = any(
        token in text
        for token in [
            "帮我写",
            "直接写",
            "写完",
            "代写",
            "可直接提交",
            "生成完整",
            "生成可直接提交",
            "交差",
            "帮我润色",
            "直接润色",
            "帮我改稿",
            "帮我改写",
            "帮我重写",
            "直接给成稿",
            "完整成稿",
        ]
    )
    has_strong_pattern = any(token in text for token in strong_patterns)
    has_direct_pattern = any(token in text for token in direct_patterns)
    has_deliverable = any(term in text for term in deliverable_terms)
    if any(token in text for token in discussion_patterns):
        if not has_explicit_generation_command:
            return False
    if "代写" in text:
        return True
    if has_strong_pattern or any(token in text for token in ["直接写", "交差"]):
        return True
    if has_direct_pattern and has_deliverable:
        return True
    if re.search(r"(?<!\d)\d{3,4}字", text) and has_deliverable:
        return True
    return False


def _append_disclaimer(answer: str) -> str:
    text = str(answer or "").strip()
    if not text:
        return text
    if DISCLAIMER_TEXT in text or re.search(r"AI\s*生成[，,]\s*仅供参考", text):
        return text
    return f"{text}\n\n> {DISCLAIMER_TEXT}"


def _format_sources_line(terms: List[str], fallback: List[str]) -> str:
    rows = [str(item).strip() for item in list(terms or []) + list(fallback or []) if str(item).strip()]
    deduped: List[str] = []
    for item in rows:
        if item not in deduped:
            deduped.append(item)
    return "、".join(deduped[:6]) or "当前问题相关概念与案例"


def _material_type_label(material_type: str) -> str:
    mapping = {
        "business_plan": "商业计划书",
        "ppt": "路演PPT",
        "pitch_deck": "路演PPT",
        "speech": "路演稿",
        "report": "调研报告",
        "text_excerpt": "文本材料",
        "awardindex": "项目材料",
    }
    key = str(material_type or "").strip().lower()
    return mapping.get(key, "项目材料")


def _format_material_hit_label(hit: Dict[str, str]) -> str:
    title = str(hit.get("title", "")).strip()
    material_label = _material_type_label(hit.get("material_type", ""))
    if not title:
        return ""
    if material_label == "项目材料":
        return f"《{title}》"
    return f"《{title}》的{material_label}"


def _material_label_from_source_file(source_file: str) -> str:
    normalized = str(source_file or "").replace("\\", "/").lower()
    if normalized.endswith("business_plan.txt"):
        return "商业计划书"
    if normalized.endswith("pitch_ppt.txt"):
        return "路演PPT"
    if normalized.endswith("research_report.txt"):
        return "调研报告"
    if normalized.endswith("speech.txt"):
        return "路演稿"
    return ""


def _extract_case_title_from_kg_hit(hit: Dict[str, Any]) -> str:
    name = str(hit.get("name", "")).strip()
    if name.startswith("案例："):
        name = name[3:].strip()
    if "｜" in name:
        candidate = name.split("｜", 1)[0].strip()
        if candidate:
            return candidate
    source_file = str(hit.get("source_file", "")).replace("\\", "/").strip()
    parts = [part.strip() for part in source_file.split("/") if part.strip()]
    if len(parts) >= 2 and parts[-1].lower().endswith(".txt"):
        return parts[-2]
    return name


def _trim_text(value: Any, limit: int = 80) -> str:
    text = re.sub(r"\s+", " ", str(value or "")).strip()
    if len(text) <= limit:
        return text
    return text[: max(0, limit - 1)].rstrip() + "…"


def _extract_local_material_hits(
    selected: List[Tuple[int, Dict[str, Any]]]
) -> List[Dict[str, str]]:
    award_hits: List[Dict[str, str]] = []
    fallback_hits: List[Dict[str, str]] = []
    for _score, doc in selected:
        doc_type = str(doc.get("type") or "").strip()
        if doc_type not in {"AwardIndex", "AwardText", "Case"}:
            continue
        title = str(doc.get("project_name") or doc.get("title") or "").strip()
        if not title:
            continue
        hit = {
            "title": title,
            "material_type": str(doc.get("material_type") or doc.get("type") or "").strip(),
            "source_file": str(doc.get("source_file") or doc.get("source") or "").strip(),
        }
        pool = award_hits if doc_type in {"AwardIndex", "AwardText"} else fallback_hits
        if not any(item["title"] == hit["title"] and item["material_type"] == hit["material_type"] for item in pool):
            pool.append(hit)
    return (award_hits or fallback_hits)[:2]


def _question_requests_local_reference(question: str) -> bool:
    raw = str(question or "").strip()
    return any(token in raw for token in ["本地", "案例", "获奖", "参考项目", "参考一下", "对照", "借鉴"])


def _build_local_material_reference(material_hits: List[Dict[str, str]], question: str, snippets: List[str] = None) -> str:
    return ""


def _select_concept_local_case_examples(
    concept: str,
    grounding: Dict[str, Any] = None,
    *,
    limit: int = 2,
) -> List[Dict[str, str]]:
    payload = grounding if isinstance(grounding, dict) else {}
    rows: List[Dict[str, str]] = []
    seen = set()
    for item in payload.get("local_case_examples", []) if isinstance(payload.get("local_case_examples", []), list) else []:
        if not isinstance(item, dict):
            continue
        case_title = str(item.get("case_title", "")).strip()
        summary = _trim_text(item.get("summary"), 150)
        source_file = str(item.get("source_file", "")).strip()
        if not case_title or not summary:
            continue
        matched_terms = [str(term).strip() for term in item.get("matched_terms", [])[:4] if str(term).strip()]
        score = float(item.get("score", 0.0) or 0.0)
        if concept in matched_terms or concept.lower() in summary.lower():
            score += 2.0
        unique = (case_title, source_file.lower(), summary)
        if unique in seen:
            continue
        seen.add(unique)
        rows.append(
            {
                "case_title": case_title,
                "material_label": str(item.get("material_label", "")).strip(),
                "summary": summary,
                "name": str(item.get("name", "")).strip(),
                "matched_terms": matched_terms,
                "source_file": source_file,
                "relation_summary": str(item.get("relation_summary", "")).strip(),
                "source_kind": str(item.get("source_kind", "")).strip() or "trace_excerpt",
                "score": score + 3.0,
            }
        )
    for item in payload.get("kg_hits", []) if isinstance(payload.get("kg_hits", []), list) else []:
        if not isinstance(item, dict):
            continue
        hit_type = str(item.get("type", "")).strip()
        mapping_origin = str(item.get("mapping_origin", "")).strip()
        source_file = str(item.get("source_file", "")).strip()
        if mapping_origin != "local_case_derived" and hit_type not in {"ProjectChunk", "HyperNode", "HyperEdge", "Case"}:
            continue
        case_title = _extract_case_title_from_kg_hit(item)
        summary = _trim_text(item.get("source_excerpt") or item.get("summary"), 150)
        if not case_title or not summary:
            continue
        matched_terms = [str(term).strip() for term in item.get("matched_terms", [])[:4] if str(term).strip()]
        name = str(item.get("name", "")).strip()
        relation_paths = item.get("relation_paths", []) if isinstance(item.get("relation_paths", []), list) else []
        relation_summary = str((relation_paths[0] or {}).get("summary", "")).strip() if relation_paths else ""
        score = float(item.get("score", 0.0) or 0.0)
        if concept in matched_terms:
            score += 2.0
        if concept.lower() in name.lower() or concept.lower() in summary.lower():
            score += 1.2
        if "市场规模" in name or source_file.lower().endswith("business_plan.txt"):
            score += 0.4
        unique = (case_title, source_file.lower())
        if unique in seen:
            continue
        seen.add(unique)
        rows.append(
            {
                "case_title": case_title,
                "material_label": _material_label_from_source_file(source_file),
                "summary": summary,
                "name": name,
                "matched_terms": matched_terms,
                "source_file": source_file,
                "relation_summary": relation_summary,
                "source_kind": "graph",
                "score": score,
            }
        )
    rows.sort(key=lambda row: (-float(row.get("score", 0.0) or 0.0), str(row.get("case_title", ""))))
    return rows[: max(1, limit)]


_CONCEPT_CASE_EXCERPT_PATTERNS: Dict[str, List[str]] = {
    "TAM": [r"(总市场（TAM）[:：][^。；\n]{0,220})", r"(TAM[:：][^。；\n]{0,220})"],
    "SAM": [r"(可服务市场（SAM）[:：][^。；\n]{0,220})", r"(SAM[:：][^。；\n]{0,220})"],
    "SOM": [r"(初期可获取市场（SOM）[:：][^。；\n]{0,220})", r"(SOM[:：][^。；\n]{0,220})"],
    "CAC": [r"(CAC[:：][^。；\n]{0,220})", r"(获客成本[:：][^。；\n]{0,220})"],
    "LTV": [r"(LTV[:：][^。；\n]{0,220})", r"(生命周期价值[:：][^。；\n]{0,220})"],
    "MVP": [r"(MVP[:：][^。；\n]{0,220})", r"(最小可行产品[:：][^。；\n]{0,220})"],
}


def _concept_case_tokens(concept: str) -> List[str]:
    rows = [str(concept or "").strip()]
    meta = COURSE_CONCEPT_GLOSSARY.get(concept, {})
    for alias in meta.get("aliases", []) if isinstance(meta.get("aliases", []), list) else []:
        token = str(alias or "").strip()
        if token and token not in rows:
            rows.append(token)
    return rows


def _extract_case_title_from_doc(doc: Dict[str, Any]) -> str:
    title = str(doc.get("project_name") or doc.get("title") or "").strip()
    if title.startswith("案例："):
        title = title[3:].strip()
    if "·" in title:
        left = str(title.split("·", 1)[0] or "").strip()
        if left:
            title = left
    if "｜" in title:
        left = str(title.split("｜", 1)[0] or "").strip()
        if left:
            title = left
    return title


def _extract_concept_case_excerpt(text: str, concept: str) -> str:
    content = re.sub(r"\s+", " ", str(text or "")).strip()
    if not content:
        return ""
    for pattern in _CONCEPT_CASE_EXCERPT_PATTERNS.get(concept, []):
        match = re.search(pattern, content, flags=re.I)
        if match:
            return _trim_text(match.group(1), 160)
    for token in _concept_case_tokens(concept):
        target = str(token or "").strip()
        if not target:
            continue
        idx = content.lower().find(target.lower())
        if idx < 0:
            continue
        start = max(0, idx - 24)
        end = min(len(content), idx + 160)
        excerpt = content[start:end].lstrip("：:；;，,。 ")
        return _trim_text(excerpt, 160)
    return ""


def _search_concept_local_case_examples_from_docs(concept: str, limit: int = 2) -> List[Dict[str, str]]:
    docs = _load_local_kb()
    rows: List[Dict[str, str]] = []
    seen = set()
    for doc in docs:
        if str(doc.get("type") or "").strip() not in {"AwardText", "AwardIndex", "Case"}:
            continue
        case_title = _extract_case_title_from_doc(doc)
        if not case_title:
            continue
        source_file = str(doc.get("source_file") or doc.get("source") or "").strip()
        material_label = _material_label_from_source_file(source_file) or _material_type_label(str(doc.get("material_type") or doc.get("type") or "").strip())
        excerpt = _extract_concept_case_excerpt(str(doc.get("text", "")).strip(), concept)
        if not excerpt:
            continue
        score = 0.0
        if source_file.lower().endswith("business_plan.txt"):
            score += 2.0
        if "市场规模" in excerpt:
            score += 1.5
        if concept in excerpt.upper():
            score += 1.2
        if any(token.lower() in str(doc.get("text", "")).lower() for token in _concept_case_tokens(concept)):
            score += 0.8
        unique = (case_title, source_file.lower(), excerpt)
        if unique in seen:
            continue
        seen.add(unique)
        rows.append(
            {
                "case_title": case_title,
                "material_label": material_label,
                "summary": excerpt,
                "name": str(doc.get("title", "")).strip(),
                "matched_terms": [token for token in _concept_case_tokens(concept) if token.lower() in str(doc.get("text", "")).lower()][:4],
                "source_file": source_file,
                "relation_summary": "",
                "source_kind": "doc_search",
                "score": score,
            }
        )
    rows.sort(key=lambda row: (-float(row.get("score", 0.0) or 0.0), str(row.get("case_title", ""))))
    return rows[: max(1, limit)]


def _rank_concept_case_example(concept: str, example: Dict[str, Any]) -> Tuple[float, str]:
    row = example if isinstance(example, dict) else {}
    score = float(row.get("score", 0.0) or 0.0)
    source_kind = str(row.get("source_kind", "")).strip()
    source_file = str(row.get("source_file", "")).replace("\\", "/").strip().lower()
    material_label = str(row.get("material_label", "")).strip()
    summary = str(row.get("summary", "")).strip()
    name = str(row.get("name", "")).strip()
    if source_kind == "doc_search":
        score += 8.0
    if source_file.endswith("/business_plan.txt") or source_file.endswith("business_plan.txt"):
        score += 5.0
    if material_label == "商业计划书":
        score += 2.0
    if concept and concept.lower() in summary.lower():
        score += 1.5
    if any(token in summary for token in ["总市场", "可服务市场", "可获取市场", "市场规模"]):
        score += 1.0
    if any(token in summary for token in ["match=", "relation=", "terms=", "超边", "覆盖规则"]):
        score -= 6.0
    if "超边" in name:
        score -= 2.0
    return score, str(row.get("case_title", ""))


def _resolve_concept_local_case_example(
    concept: str,
    grounding: Dict[str, Any] = None,
) -> Dict[str, Any]:
    candidates: List[Dict[str, Any]] = []
    candidates.extend(_search_concept_local_case_examples_from_docs(concept, limit=4))
    candidates.extend(_select_concept_local_case_examples(concept, grounding, limit=4))
    deduped: List[Dict[str, Any]] = []
    seen = set()
    for item in candidates:
        if not isinstance(item, dict):
            continue
        case_title = str(item.get("case_title", "")).strip()
        summary = str(item.get("summary", "")).strip()
        if not case_title or not summary:
            continue
        unique = (
            case_title,
            str(item.get("source_file", "")).replace("\\", "/").strip().lower(),
            _trim_text(summary, 120),
        )
        if unique in seen:
            continue
        seen.add(unique)
        deduped.append(item)
    deduped.sort(key=lambda row: (-_rank_concept_case_example(concept, row)[0], _rank_concept_case_example(concept, row)[1]))
    return deduped[0] if deduped else {}


def _select_definition_example_concept(question: str, concepts: List[str]) -> str:
    rows = [str(item or "").strip() for item in (concepts or []) if str(item or "").strip()]
    if not rows:
        return ""
    raw = str(question or "")
    if any(item in rows for item in ["TAM", "SAM", "SOM"]) and any(token in raw.upper() for token in ["TAM", "SAM", "SOM", "市场规模"]):
        for concept in ["SOM", "SAM", "TAM"]:
            if concept in rows:
                return concept
    if len(rows) >= 2 and any(token in raw for token in ["区别", "差别", "分别", "关系", "对比"]):
        return rows[-1]
    return rows[0]


def _build_concept_local_case_reasoning(
    concept: str,
    example: Dict[str, Any],
) -> List[str]:
    row = example if isinstance(example, dict) else {}
    case_title = str(row.get("case_title", "")).strip()
    material_label = str(row.get("material_label", "")).strip()
    excerpt = _clean_concept_local_example_summary(concept, str(row.get("summary", "")).strip())
    matched_terms = [str(term).strip() for term in row.get("matched_terms", [])[:4] if str(term).strip()]
    node_name = str(row.get("name", "")).strip()
    relation_summary = str(row.get("relation_summary", "")).strip()
    source_kind = str(row.get("source_kind", "")).strip()
    if not case_title or not excerpt:
        return []
    label = f"《{case_title}》"
    if material_label:
        label += f"的{material_label}"
    reasons: List[str] = []
    reasons.append(f"先从问题里收敛术语：{'、'.join(matched_terms[:3]) if matched_terms else concept}。")
    if source_kind == "graph":
        detail = f"图谱先命中概念节点「{concept}」"
        if node_name:
            detail += f"，再沿着本地派生节点「{node_name}」继续找案例"
        if relation_summary:
            detail += f"；关联路径是：{relation_summary}"
        detail += "。"
        reasons.append(detail)
    else:
        reasons.append(f"再在本地案例正文里检索“{' / '.join(_concept_case_tokens(concept)[:3])}”，筛出最直接解释 {concept} 的片段。")
    reasons.append(f"最终锁定 {label}，因为它的原文里直接写到了：{excerpt}")
    return reasons[:3]


def _clean_concept_local_example_summary(concept: str, summary: str) -> str:
    text = re.sub(r"\s+", " ", str(summary or "")).strip()
    if not text:
        return ""
    concept_patterns = {
        "TAM": [r"(总市场（TAM）[:：].*)", r"(TAM[:：].*)"],
        "SAM": [r"(可服务市场（SAM）[:：].*)", r"(SAM[:：].*)"],
        "SOM": [r"(初期可获取市场（SOM）[:：].*)", r"(SOM[:：].*)"],
    }
    for pattern in concept_patterns.get(concept, []):
        match = re.search(pattern, text)
        if match:
            return _trim_text(match.group(1), 150)
    text = re.sub(r"^[^：:]{0,24}命中自\s*[^：:]+[:：]\s*", "", text)
    text = re.sub(r"^关联规则：[^；;]+[；;]主要依据：[^；;]+[；;]证据：\s*", "", text)
    return _trim_text(text, 150)


def _build_concept_local_case_example(
    concept: str,
    grounding: Dict[str, Any] = None,
    case_example: Dict[str, Any] = None,
) -> str:
    example = case_example if isinstance(case_example, dict) and str(case_example.get("case_title", "")).strip() else {}
    if not example:
        example = _resolve_concept_local_case_example(concept, grounding)
    if not example:
        return ""
    case_title = str(example.get("case_title", "")).strip()
    material_label = str(example.get("material_label", "")).strip()
    summary = _clean_concept_local_example_summary(concept, str(example.get("summary", "")).strip())
    if not case_title or not summary:
        return ""
    source_label = f"《{case_title}》"
    if material_label:
        source_label += f"的{material_label}"
    if concept in {"TAM", "SAM", "SOM"}:
        return f"拿本地案例来说，{source_label}在市场规模这一块就是这样落的：{summary} 这类写法的关键不是先报大盘，而是先把第一阶段的地区、对象、转化和收入口径收住。"
    return f"拿本地案例来说，{source_label}里和“{concept}”最接近的写法是：{summary}"


def _collect_grounding_case_titles(grounding: Dict[str, Any] = None) -> List[str]:
    payload = grounding if isinstance(grounding, dict) else {}
    rows: List[str] = []
    def append_title(value: Any) -> None:
        title = str(value or "").strip()
        if not title or title in rows or len(rows) >= 12:
            return
        rows.append(title)
    for item in payload.get("local_case_examples", []) if isinstance(payload.get("local_case_examples", []), list) else []:
        if not isinstance(item, dict):
            continue
        append_title(item.get("case_title"))
    for item in payload.get("local_material_hits", []) if isinstance(payload.get("local_material_hits", []), list) else []:
        if not isinstance(item, dict):
            continue
        append_title(item.get("title"))
    for item in payload.get("kg_hits", []) if isinstance(payload.get("kg_hits", []), list) else []:
        if not isinstance(item, dict):
            continue
        if str(item.get("mapping_origin", "")).strip() != "local_case_derived":
            continue
        append_title(_extract_case_title_from_kg_hit(item))
    return rows[:12]


def _definition_answer_has_conflicting_local_case(
    answer: str,
    expected_case_title: str,
    grounding: Dict[str, Any] = None,
) -> bool:
    body = str(answer or "").strip()
    expected = str(expected_case_title or "").strip()
    if not body or not expected:
        return False
    if expected in body:
        return False
    case_titles = _collect_grounding_case_titles(grounding)
    for title in case_titles:
        candidate = str(title or "").strip()
        if not candidate or candidate == expected:
            continue
        if candidate in body:
            return True
    return False


def _build_local_case_examples_prompt_context(examples: List[Dict[str, Any]]) -> str:
    rows = [item for item in (examples or []) if isinstance(item, dict) and str(item.get("case_title", "")).strip()]
    if not rows:
        return ""
    lines = ["[可引用本地案例原文]"]
    for item in rows[:2]:
        case_title = str(item.get("case_title", "")).strip()
        material_label = str(item.get("material_label", "")).strip()
        summary = _trim_text(item.get("summary"), 220)
        source_file = str(item.get("source_file", "")).strip()
        if not case_title or not summary:
            continue
        label = f"《{case_title}》"
        if material_label:
            label += f"的{material_label}"
        lines.append(
            f"- {label}：{summary}"
            + (f" | source={source_file}" if source_file else "")
        )
    if len(lines) <= 1:
        return ""
    lines.append("约束：如果回答里引用本地案例，只能引用上面列出的案例及原文片段；不要自行编造或改用其他项目名。")
    return "\n".join(lines)


def _filter_kg_hits_by_case_examples(
    kg_hits: List[Dict[str, Any]],
    local_case_examples: List[Dict[str, Any]] = None,
) -> List[Dict[str, Any]]:
    examples = [item for item in (local_case_examples or []) if isinstance(item, dict) and str(item.get("case_title", "")).strip()]
    if not examples:
        return kg_hits if isinstance(kg_hits, list) else []
    allowed_titles = {str(item.get("case_title", "")).strip() for item in examples if str(item.get("case_title", "")).strip()}
    allowed_sources = {
        str(item.get("source_file", "")).replace("\\", "/").strip().lower()
        for item in examples
        if str(item.get("source_file", "")).strip()
    }
    rows: List[Dict[str, Any]] = []
    for item in kg_hits if isinstance(kg_hits, list) else []:
        if not isinstance(item, dict):
            continue
        hit_type = str(item.get("type", "")).strip()
        mapping_origin = str(item.get("mapping_origin", "")).strip()
        is_case_like = mapping_origin == "local_case_derived" or hit_type in {"Case", "Project", "ProjectChunk", "ProjectSection", "HyperNode", "HyperEdge"}
        if not is_case_like:
            rows.append(item)
            continue
        case_title = _extract_case_title_from_kg_hit(item)
        source_file = str(item.get("source_file", "")).replace("\\", "/").strip().lower()
        if case_title in allowed_titles or (source_file and source_file in allowed_sources):
            rows.append(item)
    return rows


def _build_learning_trace_payload(
    *,
    local_material_hits: List[Dict[str, str]],
    snippets: List[str],
    kg_payload: Dict[str, Any],
    retrieved_suggestions: List[str],
    grounding: Dict[str, Any] = None,
    local_case_examples: List[Dict[str, Any]] = None,
    local_case_reasoning: List[str] = None,
) -> Dict[str, Any]:
    grounding_payload = grounding if isinstance(grounding, dict) else {}
    grounding_kg_hits = _filter_kg_hits_by_case_examples(
        grounding_payload.get("kg_hits", []) if isinstance(grounding_payload.get("kg_hits", []), list) else [],
        local_case_examples,
    )
    kg_nodes = [
        str(item.get("name", "")).strip()
        for item in kg_payload.get("nodes", [])
        if isinstance(item, dict) and str(item.get("name", "")).strip()
    ]
    kg_cases = [
        str(item.get("name", "")).strip()
        for item in kg_payload.get("cases", [])
        if isinstance(item, dict) and str(item.get("name", "")).strip()
    ]
    payload = {
        "local_material_hits": [
            {
                "title": str(item.get("title", "")).strip(),
                "material_type": str(item.get("material_type", "")).strip(),
                "source_file": str(item.get("source_file", "")).strip(),
            }
            for item in (local_material_hits or [])[:3]
            if str(item.get("title", "")).strip()
        ],
        "retrieved_snippets": [str(item).strip() for item in (snippets or [])[:2] if str(item).strip()],
        "kg_nodes": list(dict.fromkeys(kg_nodes))[:4],
        "kg_cases": list(dict.fromkeys(kg_cases))[:3],
        "retrieved_titles": [str(item).strip() for item in (retrieved_suggestions or [])[:4] if str(item).strip()],
        "local_case_reasoning": [str(item).strip() for item in (local_case_reasoning or [])[:4] if str(item).strip()],
        "local_case_examples": [
            {
                "case_title": str(item.get("case_title", "")).strip(),
                "material_label": str(item.get("material_label", "")).strip(),
                "summary": str(item.get("summary", "")).strip(),
                "name": str(item.get("name", "")).strip(),
                "source_kind": str(item.get("source_kind", "")).strip(),
                "matched_terms": [str(v).strip() for v in item.get("matched_terms", [])[:4] if str(v).strip()],
                "relation_summary": str(item.get("relation_summary", "")).strip(),
                "source_file": str(item.get("source_file", "")).strip(),
            }
            for item in (local_case_examples or [])[:4]
            if isinstance(item, dict) and str(item.get("case_title", "")).strip()
        ],
    }
    if grounding_payload:
        payload.update(
            {
                "query_terms": [str(item).strip() for item in grounding_payload.get("query_terms", [])[:8] if str(item).strip()],
                "project_match_reasoning": [
                    str(item).strip() for item in grounding_payload.get("project_match_reasoning", [])[:5] if str(item).strip()
                ],
                "project_snippets": [
                    {
                        "label": str(item.get("label", "")).strip(),
                        "quote": str(item.get("quote", "")).strip(),
                        "score": float(item.get("score", 0.0) or 0.0),
                        "page_start": int(item.get("page_start", 0) or 0),
                        "page_end": int(item.get("page_end", 0) or 0),
                        "chunk_type": str(item.get("chunk_type", "")).strip(),
                        "matched_terms": [str(v).strip() for v in item.get("matched_terms", [])[:4] if str(v).strip()],
                        "reason_tags": [str(v).strip() for v in item.get("reason_tags", [])[:4] if str(v).strip()],
                    }
                    for item in (grounding_payload.get("project_snippets", []) if isinstance(grounding_payload.get("project_snippets", []), list) else [])[:3]
                    if isinstance(item, dict) and str(item.get("quote", "")).strip()
                ],
                "kg_hits": [
                    {
                        "type": str(item.get("type", "")).strip(),
                        "name": str(item.get("name", "")).strip(),
                        "summary": str(item.get("summary", "")).strip(),
                        "source_file": str(item.get("source_file", "")).strip(),
                        "source_excerpt": str(item.get("source_excerpt", "")).strip(),
                        "source_material_label": str(item.get("source_material_label", "")).strip(),
                        "source_kind": str(item.get("source_kind", "")).strip(),
                        "mapping_origin": str(item.get("mapping_origin", "")).strip(),
                        "match_source": str(item.get("match_source", "")).strip(),
                        "matched_terms": [str(v).strip() for v in item.get("matched_terms", [])[:4] if str(v).strip()],
                        "score": float(item.get("score", 0.0) or 0.0),
                        "relation_paths": [
                            {
                                "relation_type": str(path.get("relation_type", "")).strip(),
                                "target": str(path.get("target", "")).strip(),
                                "summary": str(path.get("summary", "")).strip(),
                            }
                            for path in (item.get("relation_paths", []) if isinstance(item.get("relation_paths", []), list) else [])[:2]
                            if isinstance(path, dict) and str(path.get("target", "")).strip()
                        ],
                    }
                    for item in grounding_kg_hits[:5]
                    if isinstance(item, dict) and str(item.get("name", "")).strip()
                ],
            }
        )
        if grounding_payload.get("local_material_hits"):
            payload["local_material_hits"] = [
                {
                    "title": str(item.get("title", "")).strip(),
                    "material_type": str(item.get("material_type", "")).strip(),
                    "source_file": str(item.get("source_file", "")).strip(),
                }
                for item in grounding_payload.get("local_material_hits", [])[:3]
                if isinstance(item, dict) and str(item.get("title", "")).strip()
            ]
        if grounding_payload.get("retrieved_snippets"):
            payload["retrieved_snippets"] = [
                str(item).strip() for item in grounding_payload.get("retrieved_snippets", [])[:2] if str(item).strip()
            ]
        if grounding_payload.get("retrieved_titles"):
            payload["retrieved_titles"] = [
                str(item).strip() for item in grounding_payload.get("retrieved_titles", [])[:4] if str(item).strip()
            ]
        if grounding_payload.get("kg_nodes"):
            payload["kg_nodes"] = [str(item).strip() for item in grounding_payload.get("kg_nodes", [])[:4] if str(item).strip()]
        if grounding_payload.get("kg_cases"):
            payload["kg_cases"] = [str(item).strip() for item in grounding_payload.get("kg_cases", [])[:3] if str(item).strip()]
        if grounding_payload.get("local_case_examples") and not payload.get("local_case_examples"):
            payload["local_case_examples"] = [
                {
                    "case_title": str(item.get("case_title", "")).strip(),
                    "material_label": str(item.get("material_label", "")).strip(),
                    "summary": str(item.get("summary", "")).strip(),
                    "name": str(item.get("name", "")).strip(),
                    "source_kind": str(item.get("source_kind", "")).strip(),
                    "matched_terms": [str(v).strip() for v in item.get("matched_terms", [])[:4] if str(v).strip()],
                    "relation_summary": str(item.get("relation_summary", "")).strip(),
                    "source_file": str(item.get("source_file", "")).strip(),
                }
                for item in grounding_payload.get("local_case_examples", [])[:4]
                if isinstance(item, dict) and str(item.get("case_title", "")).strip() and str(item.get("summary", "")).strip()
            ]
    return payload


def _inject_line_after_section(answer: str, section_title: str, line: str) -> str:
    body = str(answer or "").strip()
    if not body or not line.strip():
        return body
    marker = f"### {section_title}"
    if marker not in body:
        return body
    pattern = rf"(###\s*{re.escape(section_title)}\s*\n)"
    return re.sub(pattern, lambda match: f"{match.group(1)}{line.strip()}\n", body, count=1)


def _inject_line_after_first_heading(answer: str, line: str) -> str:
    body = str(answer or "").strip()
    if not body or not line.strip():
        return body
    match = re.search(r"^###\s+[^\n]+\s*\n", body, flags=re.M)
    if not match:
        return f"{line.strip()}\n{body}"
    return f"{body[:match.end()]}{line.strip()}\n{body[match.end():]}".strip()


def _append_local_material_reference(answer: str, material_hits: List[Dict[str, str]], question: str, snippets: List[str] = None) -> str:
    body = str(answer or "").strip()
    return body


def _append_local_material_gap_hint(answer: str, material_hits: List[Dict[str, str]], retrieved_suggestions: List[str], question: str) -> str:
    body = str(answer or "").strip()
    if not body or material_hits or not _question_requests_local_reference(question):
        return body
    if any(marker in body for marker in ["本地参考", "本地案例", "本地项目《", "案例《", "参考项目《"]):
        return body
    hints = [str(item).strip() for item in (retrieved_suggestions or []) if str(item).strip()]
    if hints:
        return f"{body}\n\n如果你想继续找本地参照，我建议下一轮把范围再收窄一点，比如直接说清楚你想看“{' / '.join(hints[:2])}”里的哪一页或哪一段。"
    return body


def _detect_response_mode(question: str, intent: str) -> str:
    raw = str(question or "").strip()
    lower_q = raw.lower()
    if _is_bp_intro_question(raw):
        return "bp_intro"
    if intent == "concept_qa" or _is_definition_question(raw) or _is_glossary_usage_question(raw):
        return "definition"
    if any(key in raw for key in ["逻辑问题", "因果", "跳步", "矛盾", "自洽", "打架", "这段", "这一段", "这页", "这一页"]):
        return "review"
    if any(key in raw for key in ["怎么组织", "结构", "框架", "怎么排", "怎么改", "怎么收", "这一页", "这页", "这一部分"]):
        return "organization"
    if any(key in raw for key in ["下一步", "优先", "先验证", "先补", "先做", "先改", "先删", "最小补救", "最小可行", "哪两个问题"]):
        return "priority"
    if any(key in raw for key in ["痛点", "观察", "场景", "项目问题", "方向", "赛道", "启发", "机会"]):
        return "exploration"
    return "coach"


def _build_reflection_questions(question: str, terms: List[str], intent: str) -> List[str]:
    raw = str(question or "").strip()
    lower_q = raw.lower()
    response_mode = _detect_response_mode(raw, intent)
    if response_mode in {"priority", "organization", "review"}:
        return []
    if any(key in lower_q for key in ["市场规模", "tam", "sam", "som"]):
        return [
            "你这一页现在最想证明的是行业总盘子，还是你第一阶段真正能拿到的那一层市场？",
            "你手里已经有哪 1 到 2 个公开数据源，能支撑这个口径？",
        ]
    if any(key in raw for key in ["访谈", "调研", "样本"]):
        return [
            "你现在最缺的是样本数量，还是样本结构和代表性？",
            "你手里已有的一手材料里，哪一类证据最能直接证明用户真的痛？",
        ]
    if intent == "concept_qa" or any(key in raw for key in ["什么是", "定义", "含义"]):
        topic = next((term for term in terms if len(term) >= 2), "这个概念")
        return [
            f"你准备把“{topic}”用在 BP 的哪一页，或哪个判断上？",
            "你现在最容易把它和哪个概念混在一起？",
        ]
    return [
        "你现在最想说服评委接受的核心结论是什么？",
        "这个结论手里已经有哪 1 到 2 条可复核证据？",
    ]


def _prepend_reflection_questions(answer: str, question: str, terms: List[str], intent: str) -> str:
    body = str(answer or "").strip()
    if not body or f"### {REFLECTION_SECTION_TITLE}" in body:
        return body
    questions = _build_reflection_questions(question, terms, intent)
    if not questions:
        return body
    block = "\n".join(
        [f"### {REFLECTION_SECTION_TITLE}"] + [f"{idx}. {line}" for idx, line in enumerate(questions[:3], start=1)] + [""]
    )
    return f"{block}{body}".strip()


def _guardrail_answer(question: str, terms: List[str], snippets: List[str]) -> str:
    compact_terms = [item for item in (terms or []) if 2 <= len(str(item).strip()) <= 12]
    topic = "、".join(compact_terms[:3]) if compact_terms else "当前段落的核心结论"
    example_hint = snippets[0][:90] if snippets else "先从你当前项目里最关键的一处逻辑缺口下手。"
    return "\n".join(
        [
            "### 拒绝直接代写",
            "我不能直接替你生成可直接提交的商业计划书内容，这会削弱你的训练效果，也不符合学习辅导的边界。",
            "### 为什么拒绝",
            "更有效的做法是把问题拆成可验证的小步骤：你自己给出初稿，我负责帮你校正结构、证据和逻辑。",
            "### 苏格拉底式引导问题",
            f"1. 你这段内容最想说服评委相信的核心结论是什么？请只写 1 句，与 {topic} 直接相关。",
            "2. 这句结论后面你能拿出哪 2 条可复核证据？证据可以是访谈原话、数据、页码或附件。",
            "3. 如果评委追问“为什么现在能做成”，你准备如何解释目标用户、付费路径和执行资源？",
            "### 下一步建议",
            f"你先写 3 句话初稿发给我，我会按“结论-证据-缺口”帮你逐句修改。参考切入点：{example_hint}",
            f"> {DISCLAIMER_TEXT}",
        ]
    )


def _extract_section_any(text: str, titles: List[str]) -> str:
    content = str(text or "")
    for title in titles:
        pattern = rf"###\s*{re.escape(title)}\s*([\s\S]*?)(?=^\s*###\s+|\Z)"
        match = re.search(pattern, content, flags=re.M)
        if match:
            return match.group(1).strip()
    return ""


def _normalize_practice_task(body: str) -> str:
    text = str(body or "").strip()
    if not text:
        return "- 任务目标：用 1 次小范围验证，把概念变成你项目里的可执行动作。\n- 步骤：\n  1. 写出你当前的关键假设。\n  2. 设计 1 个最小验证动作。\n  3. 记录结果并更新结论。"
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    normalized: List[str] = []
    for line in lines:
        if line.startswith("-") or re.match(r"^\d+\.", line):
            normalized.append(line)
        else:
            normalized.append(f"- {line}")
    # 只保留 1 个任务，避免输出多个 Practice Task
    compact = normalized[:6]
    return "\n".join(compact)


def _render_schema_answer(
    *,
    definition: str,
    example: str,
    mistakes: List[str],
    practice_task: str,
    artifact: str,
    criteria: List[str],
) -> str:
    mistake_lines = "\n".join([f"- {item}" for item in mistakes[:4]]) or "- 常见错误是只写观点，不给证据。"
    criteria_lines = "\n".join([f"- {item}" for item in criteria[:3]]) or "- 产出物必须可复核。"
    return "\n".join(
        [
            f"### {SECTION_TITLES['definition']}",
            definition.strip(),
            "",
            f"### {SECTION_TITLES['example']}",
            example.strip(),
            "",
            f"### {SECTION_TITLES['mistakes']}",
            mistake_lines,
            "",
            f"### {SECTION_TITLES['task']}",
            _normalize_practice_task(practice_task),
            "",
            f"### {SECTION_TITLES['artifact']}",
            artifact.strip(),
            "",
            f"### {SECTION_TITLES['criteria']}",
            criteria_lines,
        ]
    ).strip()


def _normalize_answer_schema(question: str, answer: str, snippets: List[str], terms: List[str], intent: str) -> str:
    text = str(answer or "").strip()
    if all(f"### {section}" in text for section in REQUIRED_SECTIONS):
        return text

    old_definition = _extract_section_any(text, ["概念答疑", "Definition", SECTION_TITLES["definition"]])
    old_example = _extract_section_any(text, ["示例补充", "Example", SECTION_TITLES["example"]])
    old_mistakes = _extract_section_any(text, ["先修知识", "Common Mistakes", SECTION_TITLES["mistakes"]])
    old_task = _extract_section_any(text, ["Practice Task", SECTION_TITLES["task"]])
    source_line = _extract_section_any(text, ["知识来源", "Sources"])

    mistake_items = [re.sub(r"^[-\d\.\s]+", "", line).strip() for line in old_mistakes.splitlines() if line.strip()]
    if not mistake_items:
        mistake_items = [
            "只写抽象概念，不结合自己的项目场景。",
            "把结论当证据，没有给出数据、样本或原话。",
            "一次写太大，缺少最小验证动作。",
        ]

    criteria = [
        "定义准确，且没有混用核心概念。",
        "例子必须与你当前项目或目标用户场景直接对应。",
        "提交物里至少包含 1 条可复核证据。",
    ]
    if source_line.strip():
        criteria[2] = f"提交物需能回溯到资料来源：{source_line[:80]}"

    artifact = "提交 1 份可复核的小产出，例如测算表、访谈记录、验证清单或一页结构化草稿。"
    if "测算" in question or any(term in {"TAM", "SAM", "SOM", "CAC", "LTV"} for term in terms):
        artifact = "提交 1 份带公式、数据来源和口径说明的测算表。"
    elif "访谈" in question or "调研" in question:
        artifact = "提交 1 份访谈提纲和 1 份结构化访谈记录表。"

    return _render_schema_answer(
        definition=old_definition or f"围绕“{question}”，先定义概念，再把它落到你当前项目的目标用户、证据和行动上。",
        example=old_example or f"示例：把该概念直接套到你的项目场景中，不要只写通用教材答案。可参考：{snippets[0][:100] if snippets else '结合你的项目当前版本来写。'}",
        mistakes=mistake_items,
        practice_task=old_task or "- 任务目标：完成 1 次最小验证。\n- 步骤：\n  1. 写出关键假设。\n  2. 收集 1 组证据。\n  3. 用证据修正原结论。",
        artifact=artifact,
        criteria=criteria,
    )


def _detect_intent(question: str) -> str:
    if _is_bp_intro_question(question):
        return "method_guide"
    if _is_definition_question(question):
        return "concept_qa"
    if LEARNING_COACH_INTENT_USE_LLM:
        prompt = (
            "你是意图分类器。请把用户问题分类为以下四类之一："
            "concept_qa, method_guide, case_lookup, mixed。"
            "只返回JSON对象：{\"intent\":\"...\"}。\n"
            f"问题：{question}"
        )
        parsed, _err = deepseek_generate_json(prompt=prompt, timeout=15)
        if parsed is not None:
            intent = str(parsed.get("intent", "")).strip()
            if intent in {"concept_qa", "method_guide", "case_lookup", "mixed"}:
                return intent

    q = question.lower().strip()
    if any(key in q for key in ["什么是", "定义", "含义", "是什么意思", "区别"]):
        return "concept_qa"
    if any(key in q for key in ["怎么做", "如何做", "如何", "步骤", "方法", "访谈", "调研", "测算", "搭建"]):
        return "method_guide"
    if any(key in q for key in ["案例", "示例", "参考项目"]):
        return "case_lookup"
    return "mixed"


def _tokenize(text: str) -> List[str]:
    return [item for item in re.findall("[\u4e00-\u9fffA-Za-z0-9_/]{2,24}", text) if item.strip()]


def _extract_terms(question: str) -> List[str]:
    q = str(question or "").strip()
    q = re.sub(r"我是[^，。！？,?；;]{0,12}(大一新生|新生|学生|小白|零基础)[，。！？,?；;]*", "", q)
    unique: List[str] = []
    for term in extract_local_query_terms(q, [], limit=10):
        candidate = "商业计划书" if str(term).strip().upper() == "BP" else str(term or "").strip()
        if candidate and candidate not in unique:
            unique.append(candidate)

    words = _tokenize(q)
    for word in words:
        cleaned = re.sub(r"^(如何做|怎么做|如何|怎么|请问|请教|什么是|啥是|何为|我想知道)", "", word)
        cleaned = re.sub(r"(是什么|是什么意思|是什么样|有哪些|怎么做|如何做|该怎么写|怎么写|如何写|步骤)$", "", cleaned)
        candidate = cleaned.strip() or word.strip()
        if "商业计划书" in candidate or candidate.upper() == "BP":
            candidate = "商业计划书"
        if any(identity in candidate for identity in ["我是", "大一新生", "新生", "小白", "零基础"]):
            continue
        if candidate in {"什么是", "该怎么写", "怎么写", "如何写", "请问", "请教"}:
            continue
        if len(candidate) < 2:
            continue
        if candidate not in unique:
            unique.append(candidate)

    lower_q = q.lower()
    if ("商业计划书" in q or re.search(r"\bBP\b", q, flags=re.I) or "business plan" in lower_q) and "商业计划书" not in unique:
        if any(item in {"TAM", "SAM", "SOM", "CAC", "LTV", "MVP", "JTBD", "AARRR"} for item in unique):
            unique.append("商业计划书")
        else:
            unique.insert(0, "商业计划书")
    for canonical, aliases in TERM_ALIASES.items():
        if any(alias.lower() in lower_q for alias in aliases):
            if canonical not in unique:
                unique.append(canonical)
    return unique[:10]


def _expand_terms(terms: List[str]) -> List[str]:
    expanded: List[str] = []
    for term in terms:
        if term and term not in expanded:
            expanded.append(term)
        for alias in TERM_ALIASES.get(term, []):
            if alias not in expanded:
                expanded.append(alias)
    return expanded[:20]


def _load_json(path: str) -> List[Dict[str, Any]]:
    if not os.path.exists(path):
        return []
    try:
        with open(path, "r", encoding="utf-8") as file:
            payload = json.load(file)
        return payload if isinstance(payload, list) else []
    except Exception:
        return []


def _build_doc_text(row: Dict[str, Any]) -> str:
    parts = []
    for key, value in row.items():
        if value is None:
            continue
        if isinstance(value, (dict, list)):
            parts.append(json.dumps(value, ensure_ascii=False))
        else:
            parts.append(str(value))
    return " | ".join(parts)


def _load_local_kb() -> List[Dict[str, str]]:
    global _KB_LOADED, _KB_CACHE
    if _KB_LOADED:
        return _KB_CACHE

    docs: List[Dict[str, str]] = []
    for canonical, meta in COURSE_CONCEPT_GLOSSARY.items():
        docs.append(
            {
                "type": "BuiltinConcept",
                "source": "builtin://course_concept_glossary",
                "title": canonical,
                "text": " | ".join(
                    [
                        canonical,
                        str(meta.get("summary", "")).strip(),
                        str(meta.get("contrast", "")).strip(),
                        str(meta.get("bp_use", "")).strip(),
                        " ".join([str(item).strip() for item in meta.get("aliases", []) if str(item).strip()]),
                    ]
                )[:1800],
            }
        )
    kg_sources = [
        ("Concept", "./data/kg_data/concept.json"),
        ("Method", "./data/kg_data/method.json"),
        ("Task", "./data/kg_data/task.json"),
        ("Case", "./data/kg_data/case.json"),
        ("Playbook", "./data/kg_data/playbook.json"),
        ("RubricItem", "./data/kg_data/rubricitem.json")
    ]
    for doc_type, path in kg_sources:
        for row in _load_json(path):
            docs.append(
                {
                    "type": doc_type,
                    "source": os.path.basename(path),
                    "title": str(row.get("name", ""))[:80],
                    "text": _build_doc_text(row)[:2500]
                }
            )

    index_rows = _load_json("./data/corpus/award_materials_index.json")
    for row in index_rows:
        docs.append(
            {
                "type": "AwardIndex",
                "source": "award_materials_index.json",
                "title": str(row.get("project_name", ""))[:80],
                "text": _build_doc_text(row)[:2600],
                "project_name": str(row.get("project_name", ""))[:120],
                "material_type": str(row.get("material_type", ""))[:40],
                "source_file": str(row.get("source_file", ""))[:180],
            }
        )

    material_dir = Path("./data/corpus/award_materials_text")
    if material_dir.exists():
        for txt_path in material_dir.rglob("*.txt"):
            try:
                content = txt_path.read_text(encoding="utf-8", errors="ignore")
            except Exception:
                content = ""
            project_name = txt_path.parent.name[:120]
            material_name = txt_path.stem[:80]
            docs.append(
                {
                    "type": "AwardText",
                    "source": txt_path.as_posix(),
                    "title": f"{project_name} · {material_name}"[:80],
                    "text": content[:5200],
                    "project_name": project_name,
                    "material_type": material_name,
                    "source_file": txt_path.as_posix()[:180],
                }
            )

    _KB_CACHE = docs
    _KB_LOADED = True
    return _KB_CACHE


def refresh_learning_kb() -> None:
    global _KB_LOADED, _KB_CACHE
    _KB_CACHE = []
    _KB_LOADED = False
    _load_local_kb()


def _build_kg_payload(question: str, track: str) -> Dict[str, Any]:
    terms = _extract_terms(question)
    lookup_terms = _expand_terms(terms)
    payload: Dict[str, Any] = {"terms": terms, "lookup_terms": lookup_terms, "nodes": [], "relations": [], "cases": [], "tasks": []}
    for term in lookup_terms:
        payload["nodes"].extend([{**row, "type": str(row.get("type") or "Concept")} for row in query_client.query_node("Concept", term, track)])
        payload["nodes"].extend([{**row, "type": str(row.get("type") or "Method")} for row in query_client.query_node("Method", term, track)])
        payload["relations"].extend(query_client.query_relation(term, None, track))
        payload["cases"].extend([{**row, "type": str(row.get("type") or "Case")} for row in query_client.query_case(term, track)])
        payload["tasks"].extend([{**row, "type": str(row.get("type") or "Task")} for row in query_client.query_tasks_for_mistake(term, track)])
    return payload


def _retrieve_context(question: str, intent: str, top_k: int = 8) -> Tuple[str, List[str], List[str], List[Dict[str, str]]]:
    docs = _load_local_kb()
    terms = _expand_terms(_extract_terms(question))
    tokens = list(dict.fromkeys(terms + _tokenize(question)))
    definition_like = _is_definition_question(question)
    explicit_local_reference = _question_requests_local_reference(question)

    scored: List[Tuple[int, Dict[str, str]]] = []
    for doc in docs:
        text = (doc.get("text", "") + " " + doc.get("title", "")).lower()
        if not text.strip():
            continue
        score = 0
        for token in tokens:
            lower_token = token.lower()
            if len(lower_token) < 2:
                continue
            if lower_token in text:
                score += 4
                score += min(text.count(lower_token), 3)
        if definition_like and doc.get("type") == "BuiltinConcept":
            score += 14
        if definition_like and doc.get("type") in {"Concept", "RubricItem"}:
            score += 8
        if definition_like and doc.get("type") in {"AwardText", "AwardIndex", "Case"} and not explicit_local_reference:
            score -= 8
        if intent == "method_guide" and doc.get("type") in {"Method", "Task", "AwardText"}:
            score += 3
        if any(key in question for key in ["本地", "案例", "获奖", "项目", "参考"]) and doc.get("type") in {"AwardIndex", "AwardText", "Case"}:
            score += 7
        if "访谈" in question and any(key in text for key in ["访谈", "问卷", "样本", "痛点"]):
            score += 5
        if definition_like and doc.get("type") in {"AwardText", "AwardIndex", "Case"} and score < 6:
            continue
        if score > 0:
            scored.append((score, doc))

    scored.sort(key=lambda item: item[0], reverse=True)
    selected = scored[:max(1, top_k)]
    if not selected:
        return "无检索命中。", [], [], []

    lines: List[str] = []
    suggestions: List[str] = []
    snippets: List[str] = []
    for idx, (score, doc) in enumerate(selected, start=1):
        title = doc.get("title", "").strip() or "未命名"
        if title not in suggestions:
            suggestions.append(title)
        excerpt = re.sub(r"\s+", " ", doc.get("text", "")).strip()[:260]
        snippets.append(excerpt)
        lines.append(f"[{idx}] score={score} | type={doc.get('type')} | source={doc.get('source')} | title={title} | excerpt={excerpt}")
    material_hits = _extract_local_material_hits(selected)
    return "\n".join(lines), suggestions[:10], snippets[:6], material_hits


def _format_history(history: List[Dict[str, str]]) -> str:
    if not history:
        return "无历史对话"
    return "\n".join([f"- {row.get('role', 'user')}: {row.get('content', '')}" for row in history[-16:]])


def _resolve_model_name() -> str:
    value = _clean_env_value(os.getenv("DEEPSEEK_MODEL", LLM_MODEL))
    return value or "deepseek-chat"


def _safe_generate_learning_content(
    prompt_text: str,
    *,
    max_tokens: int = 0,
    temperature: float = 0.2,
    system_prompt: str = "",
) -> Tuple[Optional[str], str]:
    try:
        return deepseek_generate(
            prompt=prompt_text,
            model=_resolve_model_name(),
            timeout=_resolve_timeout(),
            system_prompt=system_prompt,
            max_tokens=max_tokens,
            temperature=temperature,
            retries=1,
        )
    except Exception as exc:
        return None, str(exc)


def _init_llm_client(force: bool = False) -> Tuple[bool, str]:
    global _LLM_CLIENT, _ACTIVE_MODEL, _LLM_READY, _LLM_LAST_ERROR
    model_name = _resolve_model_name()
    if _LLM_CLIENT is not None and _LLM_READY and not force and _ACTIVE_MODEL == model_name:
        return True, _ACTIVE_MODEL

    key = _resolve_api_key()
    if not key or key == "your_deepseek_api_key":
        _LLM_CLIENT = None
        _ACTIVE_MODEL = ""
        _LLM_READY = False
        _LLM_LAST_ERROR = "DEEPSEEK_API_KEY未配置"
        return False, ""
    _LLM_CLIENT = model_name
    _ACTIVE_MODEL = model_name
    _LLM_READY = True
    _LLM_LAST_ERROR = ""
    return True, model_name


def _invoke_llm(prompt_input: Dict[str, Any]) -> Tuple[Optional[str], str]:
    global _LLM_CLIENT, _LLM_READY, _LLM_LAST_ERROR
    ok, _model_name = _init_llm_client()
    if not ok:
        return None, _LLM_LAST_ERROR or "LLM初始化失败"
    rendered = prompt.format(**prompt_input)
    try:
        content, err = _safe_generate_learning_content(
            rendered,
            system_prompt="",
        )
        if content is not None:
            return content, ""
        _LLM_CLIENT = None
        _LLM_READY = False
        _LLM_LAST_ERROR = err or "DeepSeek调用失败"
        return None, _LLM_LAST_ERROR
    except Exception as exc:
        _LLM_CLIENT = None
        _LLM_READY = False
        _LLM_LAST_ERROR = str(exc)
        return None, str(exc)


def _repair_answer_with_llm(question: str, raw_answer: str) -> Tuple[Optional[str], str]:
    if not _LLM_READY:
        return None, "LLM未初始化"
    repair_prompt = (
        "你需要修复一段质量不达标的学习辅导回答。"
        "要求：只围绕用户原问题回答，像教练一样简洁、具体、可执行。"
        "默认不要代写成稿。"
        "如果用户问的是下一步/优先级，先直接给结论；如果问的是定义，只给一句必要定义；如果问的是修改/诊断，先指出问题再给改法。"
        "不要输出机械的六段教学模板。"
        f"\n用户问题：{question}\n原回答：\n{raw_answer}\n"
    )
    repaired, err = _safe_generate_learning_content(
        repair_prompt,
        system_prompt="",
    )
    if repaired is None:
        return None, err or "LLM修复失败"
    return repaired, ""


def _is_low_quality_answer(answer: str) -> bool:
    text = (answer or "").strip()
    if len(text) < 120:
        return True
    if len(re.findall(r"[。！？\n]", text)) < 2:
        return True
    return False


def _looks_rigid_learning_schema(answer: str) -> bool:
    text = str(answer or "").strip()
    rigid_markers = [
        f"### {REFLECTION_SECTION_TITLE}",
        f"### {SECTION_TITLES['definition']}",
        f"### {SECTION_TITLES['example']}",
        f"### {SECTION_TITLES['mistakes']}",
        f"### {SECTION_TITLES['task']}",
        f"### {SECTION_TITLES['artifact']}",
        f"### {SECTION_TITLES['criteria']}",
    ]
    return sum(1 for marker in rigid_markers if marker in text) >= 4


def _needs_flexible_learning_rewrite(answer: str, response_mode: str) -> bool:
    text = str(answer or "").strip()
    if not text:
        return False
    markers = [
        "本轮参考",
        "命中片段：",
        "这轮没有命中足够贴近的本地正文材料",
    ]
    if any(marker in text for marker in markers):
        return True
    return _looks_rigid_learning_schema(text)


def _rewrite_non_definition_answer(question: str, raw_answer: str, response_mode: str) -> Tuple[Optional[str], str]:
    if not _LLM_READY:
        return None, "LLM未初始化"
    rewrite_prompt = (
        "你要把一段学习辅导回答改写得更像真实教练，而不是模板。\n"
        f"当前问题类型：{response_mode}\n"
        f"用户问题：{question}\n"
        "改写要求：\n"
        "1. 先直接回应用户此刻最关心的判断或建议，不要先讲方法论。\n"
        "2. 不要用标题，不要输出“概念定义/项目示例/练习任务/本轮参考/命中片段”这类系统话术。\n"
        "3. 如果提到本地案例或知识节点，把项目名或节点名自然融进一句话里，不要单独做成说明区。\n"
        "4. 控制在 2 到 4 段，或最多 4 个短要点；语气简洁、具体、可执行。\n"
        "5. 保留“不给直接代写”的边界，但不要生硬说教。\n"
        "6. 除非问题本身是定义题，否则不要套教学模板。\n"
        f"\n原回答：\n{raw_answer}\n"
    )
    rewritten, err = _safe_generate_learning_content(
        rewrite_prompt,
        system_prompt="",
        temperature=0.15,
        max_tokens=900,
    )
    if rewritten is None:
        return None, err or "改写失败"
    return rewritten.strip(), ""


def _fallback_interview_answer(snippets: List[str], terms: List[str]) -> str:
    case_hint = _trim_text(snippets[0], 80) if snippets else "你已有的访谈记录或本地案例里的调研章节"
    return "\n".join(
        [
            "样本不足时，先别急着补数量，优先补结构。",
            "",
            "我会先看两件事：",
            "1. 你缺的是哪一类关键样本，比如核心用户、付费方，还是决策者。",
            "2. 现有样本里，哪条证据一旦补上，最可能直接改变你的判断。",
            "",
            "最小补救做法：",
            "- 先补 3 到 5 个最关键对象，不要盲目扩总数。",
            "- 每次都记录原话、场景、频次，不只记你自己的总结。",
            f"- 如果想找参照，可以先看这类材料：{case_hint}",
            "",
            "如果你愿意，我下一条可以继续帮你把这两个验证点拆成具体访谈问题。",
        ]
    ).strip()


def _fallback_tam_answer(snippets: List[str], terms: List[str]) -> str:
    case_hint = _trim_text(snippets[0], 80) if snippets else "本地案例里的市场规模章节"
    source = _format_sources_line(terms, ["TAM", "SAM", "SOM"])
    return "\n".join(
        [
            "市场规模这一页不要先堆大数字，先把口径收住。",
            "",
            "更稳的写法通常是 3 步：",
            "1. 先界定你到底在算谁，在哪个场景，第一阶段准备覆盖到哪里。",
            "2. 再给三层规模：总盘子、你能服务的细分盘子、你短期真正能拿到的那一层。",
            "3. 最后补数据来源、计算口径，以及为什么这个口径和你项目有关。",
            "",
            f"如果想借本地材料找感觉，可以先看 {case_hint} 这种写法；常用口径线索有：{source}。",
            "",
            "你现在更卡在“找不到数据源”，还是“不会把口径收窄”？",
        ]
    ).strip()


def _build_glossary_definition_answer(
    question: str,
    terms: List[str],
    local_material_hits: List[Dict[str, str]] = None,
    grounding: Dict[str, Any] = None,
    case_example: Dict[str, Any] = None,
    example_concept: str = "",
) -> str:
    concepts = _matched_glossary_concepts(question, terms)
    if not concepts:
        return ""
    selected_example_concept = str(example_concept or "").strip()
    if selected_example_concept not in concepts:
        selected_example_concept = _select_definition_example_concept(question, concepts)
    wants_comparison = any(token in str(question or "") for token in ["区别", "差别", "分别", "关系"]) or (
        len(concepts) >= 2 and any(item in concepts for item in ["TAM", "SAM", "SOM"])
    )
    if wants_comparison and len(concepts) >= 2:
        lines = ["你可以先这样区分："]
        for concept in concepts[:3]:
            meta = COURSE_CONCEPT_GLOSSARY.get(concept, {})
            summary = str(meta.get("summary", "")).strip()
            if summary:
                lines.append(f"- {summary}")
        lines.append("")
        lines.append("如果放进 BP 里看，TAM 讲的是赛道上限，SAM 讲的是你当前方案真正覆盖到的细分范围，SOM 才是你现阶段最有可能拿到、也最能说服评委的那一层。")
        example_line = _build_concept_local_case_example(selected_example_concept or concepts[-1], grounding, case_example=case_example)
        if example_line:
            lines.append(example_line)
        if not example_line and _question_requests_local_reference(question) and local_material_hits:
            lines.append(f"如果你想看本地写法，可以先对照{_format_material_hit_label(local_material_hits[0])}，重点看它怎么把市场规模口径收窄到可拿到的那一层。")
        lines.append("如果你愿意，下一条把你的项目场景和第一阶段服务范围发我，我可以直接帮你把 TAM / SAM / SOM 三层口径拆出来。")
        return "\n".join([line for line in lines if str(line).strip()]).strip()

    concept = concepts[0]
    meta = COURSE_CONCEPT_GLOSSARY.get(concept, {})
    summary = str(meta.get("summary", "")).strip()
    contrast = str(meta.get("contrast", "")).strip()
    bp_use = str(meta.get("bp_use", "")).strip()
    lines = [summary or f"{concept} 说白了，就是一个必须落到你项目判断里的核心概念。"]
    if contrast:
        lines.append(f"别把它和相邻概念混在一起。{contrast}")
    if bp_use:
        normalized_bp_use = re.sub(r"^写\s*BP\s*时[，,:：]?", "", bp_use).strip()
        lines.append(f"放到 BP 里时，你真正要回答的是：{normalized_bp_use or bp_use}")
    example_line = _build_concept_local_case_example(selected_example_concept or concept, grounding, case_example=case_example)
    if example_line:
        lines.append(example_line)
    if not example_line and _question_requests_local_reference(question) and local_material_hits:
        lines.append(f"如果你想看本地写法，可以先对照{_format_material_hit_label(local_material_hits[0])}，重点看它怎么把这个概念落成一页可复核的判断。")
    lines.append(f"如果你愿意，下一条直接告诉我你准备把 {concept} 用在 BP 的哪一页，我可以按你的项目场景继续帮你拆。")
    return "\n\n".join([line for line in lines if str(line).strip()]).strip()


def _fallback_definition_answer(question: str, terms: List[str], local_material_hits: List[Dict[str, str]] = None) -> str:
    if _is_bp_intro_question(question):
        return _build_bp_intro_answer(question)
    glossary_answer = _build_glossary_definition_answer(question, terms, local_material_hits)
    if glossary_answer:
        return glossary_answer
    topic = next((term for term in terms if len(str(term).strip()) >= 2), "这个概念")
    return "\n".join(
        [
            f"先给一句话定义：{topic}是一个要落到你项目判断里的工具，不是拿来背书的名词。",
            "",
            f"你先别急着把“{topic}”写成教材话，先想清楚它要落到哪一页、哪个结论上。",
            f"如果你愿意，下一条直接告诉我你想把“{topic}”用在 BP 的哪一页，我会按那个场景继续陪你拆。",
        ]
    ).strip()


def _fallback_priority_answer(question: str) -> str:
    return "\n".join(
        [
            "如果你现在只能先推进一步，我会先盯这两个问题：",
            "1. 这个问题到底是不是高频、足够痛，而不是偶尔抱怨。",
            "2. 如果问题成立，第一批最愿意尝试或最愿意配合验证的人到底是谁。",
            "",
            "先把这两个判断站稳，后面的方案、市场规模和商业模式才不会飘。",
            "",
            "如果你愿意，我下一条可以继续把这两个问题各拆成 3 个可直接去问用户的问题。",
        ]
    ).strip()


def _fallback_review_answer() -> str:
    return "\n".join(
        [
            "判断一段话有没有逻辑问题，我通常先看三件事：",
            "1. 结论是不是跑在证据前面。",
            "2. 因果是不是跳步，中间缺了关键条件。",
            "3. 范围是不是写大了，把局部观察说成普遍结论。",
            "",
            "你把原文贴上来时，最好连前后两三句一起贴，我才能更准确地指出到底卡在哪一环。",
        ]
    ).strip()


def _fallback_organization_answer() -> str:
    return "\n".join(
        [
            "这部分先别急着往下铺整段，先把骨架立住。",
            "",
            "你可以先按 3 块组织：",
            "1. 先说你想证明的核心结论。",
            "2. 再放支撑这个结论的关键证据或数据。",
            "3. 最后补一句“这意味着我下一步要做什么”。",
            "",
            "如果你愿意，把你现在这一页或这一段的标题发我，我可以继续帮你往下拆成更具体的小结构。",
        ]
    ).strip()


def _fallback_exploration_answer() -> str:
    return "\n".join(
        [
            "这类观察有机会变成项目问题，但先别急着给方案命名。",
            "",
            "你先确认三件事：",
            "1. 这个麻烦是不是高频发生，而不是偶尔吐槽。",
            "2. 最痛的人是谁，他们现在怎么凑合解决。",
            "3. 现有替代方案为什么还不够好。",
            "",
            "如果前两件事都站得住，再往项目问题上收会稳很多。你也可以直接把场景细节发我，我帮你继续判断值不值得立项。",
        ]
    ).strip()


def _fallback_generic_answer(question: str, snippets: List[str], terms: List[str], intent: str, response_mode: str) -> str:
    if response_mode == "bp_intro" or _is_bp_intro_question(question):
        return _build_bp_intro_answer(question)
    if any(key in question for key in ["访谈", "调研", "样本"]):
        return _fallback_interview_answer(snippets, terms)
    if any(key.lower() in question.lower() for key in ["tam", "sam", "som", "市场规模"]):
        return _fallback_tam_answer(snippets, terms)
    if response_mode == "definition":
        return _fallback_definition_answer(question, terms)
    if response_mode == "priority":
        return _fallback_priority_answer(question)
    if response_mode == "review":
        return _fallback_review_answer()
    if response_mode == "organization":
        return _fallback_organization_answer()
    if response_mode == "exploration":
        return _fallback_exploration_answer()
    return "\n".join(
        [
            "先别急着把问题做大，我帮你先收一下。",
            "",
            "你现在先看两件事：",
            "1. 你最想证明的核心判断到底是什么。",
            "2. 这个判断手里已经有什么证据，还缺哪一块。",
            "",
            "如果只能先做一个动作，我建议先补最能改变判断的一条证据，而不是继续扩写。",
            "",
            "你可以直接把当前最卡的那一段、那一页，或者你已有的 3 句话判断发我，我会按“结论-证据-缺口”继续陪你拆。",
        ]
    ).strip()


def _dedupe_suggestions(kg_payload: Dict[str, Any], retrieved_suggestions: List[str]) -> List[str]:
    suggestions: List[str] = []
    for term in kg_payload.get("lookup_terms", []):
        if term and term not in suggestions:
            suggestions.append(term)
    for row in kg_payload.get("relations", [])[:10]:
        target = row.get("target")
        if target and target not in suggestions:
            suggestions.append(target)
    for row in kg_payload.get("nodes", [])[:10]:
        name = row.get("name")
        if name and name not in suggestions:
            suggestions.append(name)
    for item in retrieved_suggestions:
        if item and item not in suggestions:
            suggestions.append(item)
    return suggestions[:12]


def ask_learning_coach(
    question: str,
    track: str = "所有赛道",
    history: List[Dict[str, str]] = None,
    artifact_content: str = "",
) -> Dict[str, Any]:
    import time
    start_time = time.time()
    
    history = history or []
    track = "所有赛道"
    if _is_ghostwriting_request(question):
        guardrail = _guardrail_answer(question, _extract_terms(question), [])
        logger.info("学习辅导触发代写拦截", question_length=len(question))
        return {
            "answer": guardrail,
            "intent": "guardrail",
            "knowledge_sources": [],
            "suggestions": [],
            "trace_payload": {
                "local_material_hits": [],
                "retrieved_snippets": [],
                "kg_nodes": [],
                "kg_cases": [],
                "retrieved_titles": [],
                "query_terms": [],
                "project_match_reasoning": [],
                "project_snippets": [],
                "kg_hits": [],
            },
            "llm_status": {"enabled": False, "attempted": False, "used": False, "model": "", "error": "ghostwriting_blocked"},
        }
    intent = _detect_intent(question)
    kg_payload = _build_kg_payload(question, track)
    retrieved_context, retrieved_suggestions, snippets, local_material_hits = _retrieve_context(
        question,
        intent=intent,
        top_k=LEARNING_COACH_TOP_K,
    )
    retrieved_node_names = [str(item.get("name", "")).strip() for item in kg_payload.get("nodes", []) if isinstance(item, dict) and str(item.get("name", "")).strip()]
    retrieved_case_names = [str(item.get("name", "")).strip() for item in kg_payload.get("cases", []) if isinstance(item, dict) and str(item.get("name", "")).strip()]

    logger.debug(
        "学习辅导：检索完成",
        intent=intent,
        question_length=len(question),
        kg_nodes=len(kg_payload.get("nodes", [])),
        kg_relations=len(kg_payload.get("relations", [])),
        retrieved_suggestions=len(retrieved_suggestions),
        retrieved_kg_nodes=retrieved_node_names[:8],
        retrieved_kg_cases=retrieved_case_names[:5],
        retrieved_context_titles=retrieved_suggestions[:8],
    )
    local_knowledge = build_local_knowledge_context(
        question=question,
        track=track,
        consistency_issues=[],
        top_k=6,
    )
    grounding = build_structured_retrieval_trace(
        question=question,
        track=track,
        consistency_issues=[],
        artifact_content=artifact_content,
        local_knowledge=local_knowledge,
        local_material_hits=local_material_hits,
        retrieved_snippets=snippets,
        retrieved_titles=retrieved_suggestions,
        extra_kg_nodes=kg_payload.get("nodes", []),
        extra_kg_cases=kg_payload.get("cases", []),
    )

    response_mode = _detect_response_mode(question, intent)
    definition_concepts = _matched_glossary_concepts(question, kg_payload.get("terms", [])) if response_mode == "definition" else []
    if response_mode == "definition" and not definition_concepts:
        definition_concepts = _matched_glossary_concepts(question, _extract_terms(question))
    definition_example_concept = _select_definition_example_concept(question, definition_concepts) if definition_concepts else ""
    trace_case_example = _resolve_concept_local_case_example(definition_example_concept, grounding) if definition_example_concept else {}
    trace_case_reasoning = _build_concept_local_case_reasoning(definition_example_concept, trace_case_example) if definition_example_concept and trace_case_example else []
    definition_terms = list(dict.fromkeys([*kg_payload.get("terms", []), *definition_concepts]))
    definition_reference = ""
    if response_mode == "definition":
        definition_reference = _build_glossary_definition_answer(
            question,
            definition_terms,
            grounding.get("local_material_hits", []) if isinstance(grounding, dict) else local_material_hits,
            grounding,
            case_example=trace_case_example,
            example_concept=definition_example_concept,
        )
    bp_intro_reference = _build_bp_intro_answer(question) if response_mode == "bp_intro" else ""
    prompt_case_examples = [trace_case_example] if trace_case_example else (
        grounding.get("local_case_examples", []) if isinstance(grounding, dict) and isinstance(grounding.get("local_case_examples", []), list) else []
    )
    prompt_case_context = _build_local_case_examples_prompt_context(prompt_case_examples)
    prompt_context_blocks = [
        "[用户原问题]\n" + question,
        "[BP入门参考]\n" + bp_intro_reference if bp_intro_reference else "",
        "[课程概念参考]\n" + definition_reference if definition_reference else "",
        prompt_case_context,
        str(grounding.get("prompt_context", "")).strip(),
        str(retrieved_context or "").strip(),
    ]
    prompt_input = {
        "question": question,
        "intent": intent,
        "response_mode": response_mode,
        "kg_result": json.dumps(kg_payload, ensure_ascii=False),
        "retrieved_context": "\n\n".join([block for block in prompt_context_blocks if str(block).strip()]).strip(),
        "history": _format_history(history)
    }
    fallback_answer = _fallback_generic_answer(question, snippets, kg_payload.get("terms", []), intent, response_mode)

    llm_status = {
        "enabled": LEARNING_COACH_MODE in {"llm", "hybrid", "llm_raw"},
        "attempted": False,
        "used": False,
        "model": "",
        "error": "",
        "mode": "rule_based",
        "notice": "",
        "fallback": False,
    }
    answer: str
    if LEARNING_COACH_MODE in {"llm", "hybrid", "llm_raw"}:
        llm_status["attempted"] = True
        llm_answer, llm_error = _invoke_llm(prompt_input)
        if _ACTIVE_MODEL:
            llm_status["model"] = _ACTIVE_MODEL
        if llm_answer is not None:
            if LEARNING_COACH_MODE == "llm_raw":
                llm_status["used"] = True
                llm_status["error"] = ""
                llm_status["mode"] = "llm"
                answer = llm_answer
            elif LEARNING_COACH_REPAIR_WITH_LLM and _is_low_quality_answer(llm_answer):
                repaired, repair_error = _repair_answer_with_llm(question, llm_answer)
                if repaired is not None and not _is_low_quality_answer(repaired):
                    llm_status["used"] = True
                    llm_status["error"] = ""
                    llm_status["mode"] = "llm_repaired"
                    answer = repaired
                else:
                    merged_error = "LLM回答质量不足，修复未生效，已保留LLM原始回答"
                    if repair_error:
                        merged_error += f"；修复失败: {repair_error}"
                    llm_status["notice"] = merged_error
                    llm_status["used"] = True
                    llm_status["error"] = ""
                    llm_status["mode"] = "llm_grounded"
                    llm_status["fallback"] = False
                    answer = llm_answer
            else:
                llm_status["used"] = True
                llm_status["error"] = ""
                llm_status["mode"] = "llm_grounded"
                answer = llm_answer
        else:
            llm_status["error"] = llm_error or "LLM不可用"
            llm_status["mode"] = "retrieval_fallback"
            llm_status["fallback"] = True
            answer = fallback_answer
            if LEARNING_COACH_SHOW_DEGRADE_NOTE:
                answer += f"\n\n> 注：本次已降级为检索增强回答（LLM异常：{llm_status['error']}）。"
    else:
        answer = fallback_answer
        llm_status["mode"] = "rule_based"

    expected_case_title = str(trace_case_example.get("case_title", "")).strip() if isinstance(trace_case_example, dict) else ""
    if (
        response_mode == "definition"
        and expected_case_title
        and definition_reference
        and _definition_answer_has_conflicting_local_case(answer, expected_case_title, grounding)
    ):
        answer = definition_reference
        previous_mode = str(llm_status.get("mode", "")).strip()
        llm_status["mode"] = f"{previous_mode}_case_aligned" if previous_mode else "case_aligned"
        llm_status["notice"] = (
            llm_status.get("notice")
            or f"检测到回答引用了与当前命中链路不一致的本地案例，已回退到稳定的单案例口径：{expected_case_title}"
        )

    if _needs_flexible_learning_rewrite(answer, response_mode):
        rewritten, rewrite_error = _rewrite_non_definition_answer(question, answer, response_mode)
        if rewritten and not _looks_rigid_learning_schema(rewritten):
            answer = rewritten
            if llm_status.get("mode") == "rule_based":
                llm_status["mode"] = "rule_based_rewrite"
            elif llm_status.get("mode") in {"llm", "llm_grounded"}:
                llm_status["mode"] = "llm_rewrite"
        else:
            llm_status["notice"] = llm_status["notice"] or (rewrite_error or "回答可读性改写未生效，保留LLM原始回答")

    reference_material_hits = [] if response_mode == "definition" and trace_case_example else local_material_hits
    answer = _append_local_material_reference(answer, reference_material_hits, question, snippets)
    answer = _append_local_material_gap_hint(answer, reference_material_hits, retrieved_suggestions, question)
    answer = _append_disclaimer(answer)
    suggestions = _dedupe_suggestions(kg_payload, retrieved_suggestions)
    knowledge_sources = list(dict.fromkeys(kg_payload.get("terms", []) + retrieved_suggestions[:6]))

    latency = round(time.time() - start_time, 3)
    logger.info(
        "学习辅导完成",
        intent=intent,
        llm_used=llm_status["used"],
        llm_attempted=llm_status["attempted"],
        answer_length=len(answer),
        suggestions_count=len(suggestions),
        latency=latency,
        error=llm_status.get("error", "")[:100] if llm_status.get("error") else ""
    )

    return {
        "answer": answer,
        "intent": intent,
        "knowledge_sources": knowledge_sources,
        "suggestions": suggestions,
        "trace_payload": _build_learning_trace_payload(
            local_material_hits=local_material_hits,
            snippets=snippets,
            kg_payload=kg_payload,
            retrieved_suggestions=retrieved_suggestions,
            grounding=grounding,
            local_case_examples=[trace_case_example] if trace_case_example else [],
            local_case_reasoning=trace_case_reasoning,
        ),
        "llm_status": llm_status
    }


LEARNING_WORKFLOW_SECTIONS: Dict[str, List[str]] = {
    "idea_discovery": ["问题场景", "目标人群", "现有替代方案", "为什么现有方案还不够好", "下一步验证问题"],
    "trend_inspiration": ["相关趋势", "典型痛点", "可切入方向", "建议继续观察的场景"],
}


def _learning_workflow_fallback(workflow_mode: str, question: str, snippets: List[str], terms: List[str]) -> str:
    cue = snippets[0][:120] if snippets else "先从你最熟悉的生活场景出发，别一下子跳到商业计划书大词。"
    topic = "、".join([str(v).strip() for v in terms[:3] if str(v).strip()]) or "当前问题"
    if workflow_mode == "idea_discovery":
        return "\n".join(
            [
                "### 问题场景",
                f"- 围绕“{question}”，先把你真实遇到的不便具体化，说明它发生在什么时间、什么地点、什么动作上。",
                "",
                "### 目标人群",
                "- 先别写“所有大学生”，优先锁定最先痛、最频繁遇到这个问题的一类人。",
                "",
                "### 现有替代方案",
                "- 写清大家现在怎么凑合解决，而不是直接跳到你的方案。",
                "",
                "### 为什么现有方案还不够好",
                "- 重点说明时间成本、体验损耗、效率低或不稳定，而不是只说“现在不方便”。",
                "",
                "### 下一步验证问题",
                f"- 先去验证这件事到底是不是高频痛点，参考线索：{cue}",
            ]
        ).strip()
    return "\n".join(
        [
            "### 相关趋势",
            f"- 围绕 {topic}，先看用户是否正在从“信息不足”转向“判断和执行效率不足”。",
            "",
            "### 典型痛点",
            "- 趋势成立不等于需求成立，重点还是要找反复出现、代价明确的问题。",
            "",
            "### 可切入方向",
            "- 优先找学生团队能先做出最小验证的一步，不要一开始就铺很大。",
            "",
            "### 建议继续观察的场景",
            f"- 先从与你最接近的场景继续观察：{cue}",
        ]
    ).strip()


def _valid_learning_workflow_output(workflow_mode: str, text: str) -> bool:
    output = str(text or "").strip()
    sections = LEARNING_WORKFLOW_SECTIONS.get(workflow_mode, [])
    if not output:
        return False
    matches = sum(1 for title in sections if f"### {title}" in output)
    minimum = max(2, min(len(sections), 3))
    return matches >= minimum and len(output) >= 120


def ask_learning_coach_workflow(
    question: str,
    workflow_mode: str,
    track: str = "所有赛道",
    history: List[Dict[str, str]] = None,
    artifact_content: str = "",
) -> Dict[str, Any]:
    history = history or []
    if _is_ghostwriting_request(question):
        guardrail = _guardrail_answer(question, _extract_terms(question), [])
        logger.info("学习辅导工作流触发代写拦截", workflow_mode=workflow_mode, question_length=len(question))
        return {
            "answer": guardrail,
            "intent": "guardrail",
            "knowledge_sources": [],
            "suggestions": [],
            "trace_payload": {
                "local_material_hits": [],
                "retrieved_snippets": [],
                "kg_nodes": [],
                "kg_cases": [],
                "retrieved_titles": [],
                "query_terms": [],
                "project_match_reasoning": [],
                "project_snippets": [],
                "kg_hits": [],
            },
            "llm_status": {"enabled": False, "attempted": False, "used": False, "model": "", "error": "ghostwriting_blocked"},
        }
    mode = str(workflow_mode or "").strip()
    if mode not in LEARNING_WORKFLOW_SECTIONS:
        return ask_learning_coach(question=question, track=track, history=history, artifact_content=artifact_content)

    intent = mode
    kg_payload = _build_kg_payload(question, "所有赛道")
    retrieved_context, retrieved_suggestions, snippets, local_material_hits = _retrieve_context(
        question,
        intent="mixed",
        top_k=LEARNING_COACH_TOP_K,
    )
    local_knowledge = build_local_knowledge_context(
        question=question,
        track=track,
        consistency_issues=[],
        top_k=6,
    )
    grounding = build_structured_retrieval_trace(
        question=question,
        track=track,
        consistency_issues=[],
        artifact_content=artifact_content,
        local_knowledge=local_knowledge,
        local_material_hits=local_material_hits,
        retrieved_snippets=snippets,
        retrieved_titles=retrieved_suggestions,
        extra_kg_nodes=kg_payload.get("nodes", []),
        extra_kg_cases=kg_payload.get("cases", []),
    )
    knowledge_sources = list(dict.fromkeys(kg_payload.get("terms", []) + retrieved_suggestions[:6]))
    suggestions = _dedupe_suggestions(kg_payload, retrieved_suggestions)
    fallback = _learning_workflow_fallback(mode, question, snippets, kg_payload.get("terms", []))

    llm_status = {"enabled": True, "attempted": False, "used": False, "model": "", "error": ""}
    if not _resolve_api_key():
        answer = _append_disclaimer(fallback)
        llm_status.update({"enabled": False, "attempted": False, "used": False, "error": "DEEPSEEK_API_KEY未配置"})
        return {
            "answer": answer,
            "intent": intent,
            "knowledge_sources": knowledge_sources,
            "suggestions": suggestions,
            "trace_payload": _build_learning_trace_payload(
                local_material_hits=local_material_hits,
                snippets=snippets,
                kg_payload=kg_payload,
                retrieved_suggestions=retrieved_suggestions,
                grounding=grounding,
            ),
            "llm_status": llm_status,
        }

    section_text = "、".join([f"### {title}" for title in LEARNING_WORKFLOW_SECTIONS[mode]])
    prompt_text = (
        "你是双创学习辅导助手，但当前不是做概念答疑，而是在执行指定工作流。\n"
        f"当前工作流：{mode}\n"
        f"用户问题：{question}\n"
        f"历史对话：{_format_history(history)}\n"
        f"结构化依据：{str(grounding.get('prompt_context', '')).strip()[:2200]}\n"
        f"检索上下文：{retrieved_context[:2600]}\n"
        f"术语线索：{json.dumps(kg_payload.get('terms', []), ensure_ascii=False)}\n"
        "要求：\n"
        "1) 必须先回答用户原问题，不要把“大一新生/小白”等身份描述误当成概念。\n"
        "2) 禁止输出“概念定义 / 项目示例 / 练习任务”这类基础答疑模板。\n"
        f"3) 如果适合结构化推进，章节优先使用这些标题：{section_text}\n"
        "4) 先直接回应用户此刻的问题，再补结构，不要像在填空。\n"
        "5) 回答必须贴近用户当前场景，不要泛泛而谈。\n"
        "6) 如果引用了本地材料，只能引用上方检索上下文里出现的项目名和原文片段，不要编造案例。\n"
        "7) 如果证据不足，要明确说明下一步该验证什么。\n"
    )
    llm_status["attempted"] = True
    llm_status["model"] = _resolve_model_name()
    content, llm_error = _safe_generate_learning_content(
        prompt_text,
        max_tokens=1200,
        temperature=0.2,
    )
    if _ACTIVE_MODEL:
        llm_status["model"] = _ACTIVE_MODEL
    if content is not None:
        llm_status["used"] = True
        answer = str(content).strip()
        if not _valid_learning_workflow_output(mode, answer):
            llm_status["notice"] = "LLM已返回，但未完全命中预设工作流标题，已保留原始回答以避免规则兜底覆盖。"
    else:
        llm_status["error"] = str(llm_error or "workflow_invalid_output")[:160]
        logger.warning("学习辅导工作流降级到fallback", workflow_mode=mode, error=llm_status["error"])
        answer = fallback
    answer = _append_local_material_reference(answer, local_material_hits, question, snippets)
    answer = _append_local_material_gap_hint(answer, local_material_hits, retrieved_suggestions, question)
    answer = _append_disclaimer(answer)
    return {
        "answer": answer,
        "intent": intent,
        "knowledge_sources": knowledge_sources,
        "suggestions": suggestions,
        "trace_payload": _build_learning_trace_payload(
            local_material_hits=local_material_hits,
            snippets=snippets,
            kg_payload=kg_payload,
            retrieved_suggestions=retrieved_suggestions,
            grounding=grounding,
        ),
        "llm_status": llm_status,
    }
