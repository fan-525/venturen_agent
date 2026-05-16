import json
import os
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from kg.kg_query import query_client
from kg.vector_retrieval import search_kg_semantic, search_project_semantic

_LOCAL_CASE_SOURCE_CACHE: Dict[str, str] = {}
_SUBMISSION_CASE_SOURCE_CACHE: Dict[str, str] = {}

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

_QUESTION_TERM_HINTS: List[Dict[str, List[str]]] = [
    {
        "triggers": ["财务分析", "财务", "收入", "成本", "毛利", "回本", "回本周期", "现金流", "定价", "定价策略", "盈利", "盈利模型", "单位经济", "财务测算", "ltv", "cac"],
        "expansions": ["财务分析", "财务测算", "收入", "成本", "毛利", "回本周期", "现金流", "单位经济", "定价策略", "盈利模型", "LTV", "CAC"],
    },
    {
        "triggers": ["市场分析", "市场", "用户", "场景", "竞品", "替代", "渠道", "切口", "规模", "增长"],
        "expansions": ["市场分析", "目标用户", "用户画像", "使用场景", "竞品", "替代方案", "渠道", "市场规模", "增长路径"],
    },
    {
        "triggers": ["润色", "改写", "重写", "改稿", "表述", "表达", "文案"],
        "expansions": ["文字润色", "表达优化", "结构改写", "标题表达", "段落表述"],
    },
]

COURSE_CONCEPT_GLOSSARY: Dict[str, Dict[str, Any]] = {
    "TAM": {
        "aliases": ["tam", "总体市场", "总可服务市场", "总盘子"],
        "summary": "TAM 指理论上与你这类问题相关的总市场规模，也就是不考虑阶段、区域和资源限制时的最大盘子。",
        "contrast": "它回答的是“这件事一共多大”，不是你现在真的能服务到多少。",
        "bp_use": "写 BP 时，TAM 用来说明赛道天花板，但不能直接拿来替代你的短期目标市场。",
    },
    "SAM": {
        "aliases": ["sam", "可服务市场", "可触达市场"],
        "summary": "SAM 指在当前产品形态、目标用户和服务范围下，你理论上可以服务到的那部分细分市场。",
        "contrast": "它比 TAM 更聚焦，已经把不相关人群、区域或场景剔除了。",
        "bp_use": "写 BP 时，SAM 要对应你当前方案真正覆盖的用户、场景和地区，而不是整个行业。",
    },
    "SOM": {
        "aliases": ["som", "可获取市场", "可拿到市场", "可占领市场"],
        "summary": "SOM 指你在当前阶段、现有渠道和资源条件下，真正有机会拿到的那部分市场。",
        "contrast": "它不是 TAM 的总盘子，也不是 SAM 的理论可服务范围，而是你接下来 6 到 12 个月最可能转化出来的那一层。",
        "bp_use": "写 BP 时，SOM 最好落成“第一阶段在哪个地区/渠道/场景里，可触达多少人、预计转化多少、能形成多少收入”的口径。",
    },
    "CAC": {
        "aliases": ["cac", "获客成本", "单客获取成本"],
        "summary": "CAC 指获得一个有效客户平均要花多少钱，常见算法是获客总投入除以新增客户数。",
        "contrast": "它看的是拉来一个客户的成本，不是客户后续会给你带来多少价值。",
        "bp_use": "写 BP 时，CAC 不能只报一个数，还要交代投放渠道、统计周期和口径。",
    },
    "LTV": {
        "aliases": ["ltv", "生命周期价值", "用户终身价值"],
        "summary": "LTV 指一个客户在整个生命周期内，理论上能为你带来的累计价值。",
        "contrast": "它和 CAC 通常配合看，用来判断这门生意是不是越做越亏。",
        "bp_use": "写 BP 时，LTV 最好明确周期、复购假设和毛利口径，不要只给空泛判断。",
    },
    "MVP": {
        "aliases": ["mvp", "最小可行产品", "最小可行方案"],
        "summary": "MVP 指刚好能验证关键假设的最小版本产品，不是功能残缺版，而是验证优先级最高版。",
        "contrast": "它的目标不是一次做全，而是用最小成本先判断需求、转化或可交付性。",
        "bp_use": "写 BP 时，MVP 要对应一个明确假设和一个明确验证动作。",
    },
    "JTBD": {
        "aliases": ["jtbd", "工作待完成", "待完成任务"],
        "summary": "JTBD 强调用户不是在买产品本身，而是在“雇佣”你的方案替他完成某件事。",
        "contrast": "它比用户画像更聚焦触发场景和任务目标，而不只是年龄、身份标签。",
        "bp_use": "写 BP 时，可以用 JTBD 把“谁在什么场景下为什么愿意换方案”讲清楚。",
    },
    "AARRR": {
        "aliases": ["aarrr", "增长漏斗", "拉新", "激活", "留存", "收入", "推荐"],
        "summary": "AARRR 是一套看增长过程的漏斗框架，依次关注获客、激活、留存、收入和推荐。",
        "contrast": "它不是一个单独指标，而是一条用户从接触到持续使用的关键路径。",
        "bp_use": "写 BP 时，AARRR 更适合用来解释增长抓手和关键指标，不适合只列概念名词。",
    },
}

_LOW_SIGNAL_QUERY_TERM_KEYS = {
    "什么是",
    "是什么意思",
    "啥是",
    "定义",
    "含义",
    "一句话",
    "一句话解释",
    "两句话",
    "请先",
    "先用",
    "请用",
    "帮我",
    "告诉我",
    "请问",
    "我想知道",
    "我想问",
    "结合案例",
    "结合本地案例",
    "本地案例",
    "案例",
    "应该怎么写",
    "该怎么写",
    "怎么写",
    "如何写",
    "怎么做",
    "如何做",
    "解释",
    "解释一下",
    "举例",
    "先解释",
    "再结合",
}

_LOW_SIGNAL_QUERY_TERM_PATTERNS = [
    re.compile(r"^(什么是|是什么意思|啥是|定义|含义|解释|解释一下)$", flags=re.I),
    re.compile(r"^(请先|先用|请用|帮我|告诉我|请问|我想知道|我想问)$", flags=re.I),
    re.compile(r"^(一句话|一句话解释|两句话|先解释|再结合|结合案例|结合本地案例|本地案例|举例)$", flags=re.I),
    re.compile(r"^(应该怎么写|该怎么写|怎么写|如何写|怎么做|如何做)$", flags=re.I),
]

_GENERIC_CONTEXT_QUERY_TERM_KEYS = {
    "商业计划书",
    "bp",
    "businessplan",
    "计划书",
}


def _clean_env_value(value: str) -> str:
    text = (value or "").strip()
    if len(text) >= 2 and text[0] == text[-1] and text[0] in {"'", '"'}:
        text = text[1:-1].strip()
    return text


def _resolve_top_k(default_value: int = 8) -> int:
    raw = _clean_env_value(os.getenv("LOCAL_KNOWLEDGE_TOP_K", str(default_value)))
    try:
        value = int(raw)
    except Exception:
        value = default_value
    return max(3, min(value, 15))


def _tokenize(text: str) -> List[str]:
    return [item for item in re.findall("[\u4e00-\u9fffA-Za-z0-9_/]{2,24}", str(text or "")) if item.strip()]


def _append_unique(rows: List[str], value: Any, *, limit: int = 24) -> None:
    item = str(value or "").strip()
    if not item or item in rows or len(rows) >= limit:
        return
    rows.append(item)


def _safe_strings(values: Any, limit: int = 4) -> List[str]:
    rows: List[str] = []
    for item in values if isinstance(values, list) else []:
        _append_unique(rows, item, limit=limit)
        if len(rows) >= limit:
            break
    return rows


def _normalize_name_key(value: Any) -> str:
    return re.sub(r"[^0-9A-Za-z\u4e00-\u9fff]+", "", str(value or "")).lower()


_LOW_SIGNAL_QUERY_TERM_NORMALIZED_KEYS = {_normalize_name_key(item) for item in _LOW_SIGNAL_QUERY_TERM_KEYS}


def _iter_course_concept_alias_pairs() -> List[Tuple[str, str]]:
    pairs: List[Tuple[str, str]] = []
    for canonical, meta in COURSE_CONCEPT_GLOSSARY.items():
        aliases = [canonical, *[str(item).strip() for item in meta.get("aliases", []) if str(item).strip()]]
        for alias in aliases:
            pairs.append((alias, canonical))
    return sorted(pairs, key=lambda item: len(str(item[0] or "").strip()), reverse=True)


def _is_low_signal_query_term(value: Any) -> bool:
    raw = str(value or "").strip()
    if not raw:
        return True
    normalized = _normalize_name_key(raw)
    if not normalized or len(normalized) < 2:
        return True
    if normalized in _LOW_SIGNAL_QUERY_TERM_NORMALIZED_KEYS:
        return True
    for pattern in _LOW_SIGNAL_QUERY_TERM_PATTERNS:
        if pattern.search(raw) or pattern.search(normalized):
            return True
    return False


def _mentions_business_plan(value: Any) -> bool:
    raw = str(value or "").strip()
    if not raw:
        return False
    lowered = raw.lower()
    return "商业计划书" in raw or bool(re.search(r"(?<![A-Za-z])BP(?![A-Za-z])", raw, flags=re.I)) or "business plan" in lowered


def _extract_glossary_terms_from_text(value: Any, limit: int = 8) -> List[str]:
    raw = str(value or "").strip()
    lowered = raw.lower()
    hits: List[str] = []
    if not raw:
        return hits
    for alias, canonical in _iter_course_concept_alias_pairs():
        token = str(alias or "").strip()
        if not token:
            continue
        if re.fullmatch(r"[A-Za-z0-9_/+-]+", token):
            matched = bool(re.search(rf"(?<![A-Za-z0-9]){re.escape(token)}(?![A-Za-z0-9])", raw, flags=re.I))
        else:
            matched = token in raw or _normalize_name_key(token) in _normalize_name_key(raw)
        if matched:
            _append_unique(hits, canonical, limit=limit)
        if len(hits) >= limit:
            break
    return hits[:limit]


def _canonicalize_query_term(value: Any) -> str:
    raw = str(value or "").strip()
    if not raw:
        return ""
    candidate = re.sub(r"[\r\n\t]+", " ", raw).strip("：:，,。！？?；;、 ")
    candidate = re.sub(r"^(请先|先用|请用|帮我|告诉我|请问|我想知道|我想问|再结合|结合一个|结合|关于|对于)", "", candidate, flags=re.I).strip()
    candidate = re.sub(r"(一句话解释|一句话|两句话|本地案例|结合案例|结合本地案例|应该怎么写|该怎么写|怎么写|如何写|怎么做|如何做|解释一下|解释|举例)$", "", candidate, flags=re.I).strip("：:，,。！？?；;、 ")
    if not candidate:
        return ""
    glossary_hits = _extract_glossary_terms_from_text(candidate, limit=1)
    if glossary_hits:
        return glossary_hits[0]
    if _mentions_business_plan(candidate):
        return "商业计划书"
    if _is_low_signal_query_term(candidate):
        return ""
    return candidate


def _append_query_term(terms: List[str], value: Any, *, limit: int = 24) -> None:
    candidate = _canonicalize_query_term(value)
    if not candidate:
        return
    _append_unique(terms, candidate, limit=limit)


def _definition_like_question(question: str) -> bool:
    raw = str(question or "").strip()
    lowered = raw.lower()
    if not raw:
        return False
    if re.search(r"(什么是|是什么意思|啥是|定义|含义|区别|差别|分别是什么|有何区别)", raw):
        return True
    compact = re.sub(r"[\s\?\?！!。,.，、/]+", "", lowered)
    for canonical, meta in COURSE_CONCEPT_GLOSSARY.items():
        aliases = [canonical, *[str(item).strip() for item in meta.get("aliases", []) if str(item).strip()]]
        for alias in aliases:
            alias_key = re.sub(r"[^0-9A-Za-z\u4e00-\u9fff]+", "", alias.lower())
            if alias_key and compact == alias_key:
                return True
    return False


def _build_course_concept_hits(question: str, terms: List[str], limit: int = 4) -> List[Dict[str, Any]]:
    lowered = str(question or "").strip().lower()
    normalized_terms = {_normalize_name_key(item) for item in (terms or []) if str(item or "").strip()}
    hits: List[Dict[str, Any]] = []
    for canonical, meta in COURSE_CONCEPT_GLOSSARY.items():
        aliases = [canonical, *[str(item).strip() for item in meta.get("aliases", []) if str(item).strip()]]
        matched_terms: List[str] = []
        score = 0.0
        for alias in aliases:
            token = str(alias or "").strip()
            if not token:
                continue
            normalized = _normalize_name_key(token)
            if token.lower() in lowered or normalized in normalized_terms:
                if token not in matched_terms:
                    matched_terms.append(token)
                score += 1.2 if token.upper() == canonical else 0.8
        if not matched_terms:
            continue
        hits.append(
            {
                "type": "Concept",
                "name": canonical,
                "summary": " ".join(
                    [
                        str(meta.get("summary", "")).strip(),
                        str(meta.get("contrast", "")).strip(),
                        str(meta.get("bp_use", "")).strip(),
                    ]
                ).strip(),
                "source_file": "builtin://course_concept_glossary",
                "mapping_origin": "system_builtin",
                "match_source": "glossary",
                "matched_terms": matched_terms[:4],
                "relation_paths": [],
                "score": round(score, 6),
            }
        )
    hits.sort(key=lambda item: (-float(item.get("score", 0.0) or 0.0), str(item.get("name", ""))))
    return hits[: max(1, limit)]


def _contains_term(text: Any, term: str) -> bool:
    content = str(text or "").lower()
    token = str(term or "").strip().lower()
    if not content or not token:
        return False
    if token in content:
        return True
    normalized_token = _normalize_name_key(token)
    return bool(normalized_token and normalized_token in _normalize_name_key(content))


def _matched_terms(text: Any, terms: List[str], limit: int = 4) -> List[str]:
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


def _relation_label(value: Any) -> str:
    key = str(value or "").strip().upper()
    return _RELATION_LABELS.get(key, key or "关联")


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
        evidence = _trim_text(item.get("evidence"), 90)
        target_type = str(item.get("target_type", "")).strip()
        if relation_type == "EVIDENCED_BY" and evidence:
            summary = f"回链到原文片段：{evidence}"
        elif target_type == "ProjectChunk" and evidence:
            summary = f"{_relation_label(relation_type)}原文：{evidence}"
        else:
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


def _extend_terms_from_question(terms: List[str], question: str, *, limit: int = 24) -> None:
    raw = str(question or "").strip()
    if not raw:
        return
    for concept in _extract_glossary_terms_from_text(raw, limit=min(limit, 6)):
        _append_unique(terms, concept, limit=limit)
        if len(terms) >= limit:
            return
    if _mentions_business_plan(raw):
        _append_unique(terms, "商业计划书", limit=limit)
        if len(terms) >= limit:
            return
    lowered = raw.lower()
    for config in _QUESTION_TERM_HINTS:
        triggers = [str(item).strip() for item in config.get("triggers", []) if str(item).strip()]
        matched = any(trigger.lower() in lowered for trigger in triggers)
        if not matched:
            continue
        for trigger in sorted(triggers, key=len, reverse=True):
            if trigger.lower() in lowered:
                _append_query_term(terms, trigger, limit=limit)
        for extra in config.get("expansions", []):
            _append_query_term(terms, extra, limit=limit)
        if len(terms) >= limit:
            return


def extract_local_query_terms(question: str, issues: List[Dict[str, Any]] = None, limit: int = 24) -> List[str]:
    terms: List[str] = []
    for concept in _extract_glossary_terms_from_text(question, limit=min(limit, 6)):
        _append_unique(terms, concept, limit=limit)
        if len(terms) >= limit:
            return terms[:limit]
    for token in _tokenize(question):
        _append_query_term(terms, token, limit=limit)
        if len(terms) >= limit:
            return terms[:limit]
    if _mentions_business_plan(question):
        _append_unique(terms, "商业计划书", limit=limit)
        if len(terms) >= limit:
            return terms[:limit]
    _extend_terms_from_question(terms, question, limit=limit)
    for item in issues or []:
        if not isinstance(item, dict):
            continue
        for key in ("rule_id", "name", "description"):
            value = str(item.get(key, "")).strip()
            if value:
                _append_query_term(terms, value, limit=limit)
                _extend_terms_from_question(terms, value, limit=limit)
            if len(terms) >= limit:
                if "商业计划书" in terms and any(term in COURSE_CONCEPT_GLOSSARY for term in terms if term != "商业计划书"):
                    terms = [term for term in terms if term != "商业计划书"] + ["商业计划书"]
                return terms[:limit]
    if "商业计划书" in terms and any(term in COURSE_CONCEPT_GLOSSARY for term in terms if term != "商业计划书"):
        terms = [term for term in terms if term != "商业计划书"] + ["商业计划书"]
    return terms[:limit]


def _extract_terms(question: str, issues: List[Dict[str, Any]]) -> List[str]:
    return extract_local_query_terms(question, issues, limit=20)


def _track_match(item_track: str, query_track: str) -> bool:
    t = str(item_track or "").strip()
    q = str(query_track or "").strip()
    if not q:
        return True
    if q == "所有赛道":
        return True
    if q == "未分类":
        return t in {"", "所有赛道", "未分类"}
    return t in {"", q, "所有赛道", "未分类"}


def _append_hit(hits: List[Dict[str, Any]], seen: set, item: Dict[str, Any], hit_type: str) -> None:
    name = str(item.get("name", "")).strip()
    if not name:
        return
    source_file = str(item.get("source_file", "")).strip()
    unique = (hit_type, name, source_file)
    if unique in seen:
        return
    seen.add(unique)
    hits.append(
        {
            "type": hit_type,
            "name": name,
            "source_file": source_file,
            "mapping_origin": str(item.get("mapping_origin", "")).strip(),
        }
    )


def _collect_hits(terms: List[str], track: str, top_k: int) -> List[Dict[str, Any]]:
    hits: List[Dict[str, Any]] = []
    seen = set()
    node_type_map = {
        "Concept": "concept",
        "Method": "method",
        "Case": "case",
        "Task": "task",
        "Playbook": "playbook",
        "Rule": "rule",
        "Hypernode": "hypernode",
        "Hyperedge": "hyperedge",
        "ProjectProfile": "projectprofile",
        "ProjectChunk": "projectchunk",
        "ProjectSection": "projectsection",
        "RubricDimension": "rubricdimension",
    }
    for term in terms:
        for node_type in ("Concept", "Method", "Case", "Task", "Playbook", "Rule", "Hypernode", "Hyperedge", "ProjectProfile", "ProjectChunk", "ProjectSection", "RubricDimension"):
            rows = query_client.query_node(node_type, term, track) or []
            for row in rows:
                if isinstance(row, dict) and _track_match(str(row.get("track", "")), track):
                    _append_hit(hits, seen, row, node_type)
                    if len(hits) >= top_k:
                        return hits
            # contains fallback over local cache
            cache_key = node_type_map[node_type]
            local_rows = query_client.local_nodes.get(cache_key, [])
            for row in local_rows:
                if not isinstance(row, dict):
                    continue
                name = str(row.get("name", "")).strip()
                if not name or (term not in name and name not in term):
                    continue
                if not _track_match(str(row.get("track", "")), track):
                    continue
                _append_hit(hits, seen, row, node_type)
                if len(hits) >= top_k:
                    return hits
    return hits


def _sort_hits(hits: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    def rank(item: Dict[str, Any]) -> Tuple[int, str, str]:
        origin = str(item.get("mapping_origin", "")).strip()
        if origin == "submission_runtime":
            r = 0
        elif origin == "hypergraph_manual":
            r = 1
        elif origin == "manual_excel":
            r = 2
        elif origin == "organized_local_text":
            r = 3
        elif origin == "award_mapping":
            r = 4
        else:
            r = 5
        return (r, str(item.get("type", "")), str(item.get("name", "")))

    return sorted(hits, key=rank)


def _prioritize_hits_for_question(question: str, hits: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    q = str(question or "").strip()
    if not q:
        return hits
    if not any(token in q for token in ["本地", "案例", "获奖", "项目", "参考"]):
        return hits

    def rank(item: Dict[str, Any]) -> Tuple[int, int, int, str]:
        origin = str(item.get("mapping_origin", "")).strip()
        item_type = str(item.get("type", "")).strip().lower()
        match_source = str(item.get("match_source", "")).strip()
        origin_rank = {
            "submission_runtime": 0,
            "hypergraph_manual": 1,
            "organized_local_text": 0,
            "manual_excel": 2,
            "award_mapping": 3,
            "user_directory": 5,
            "rubric_config": 6,
            "system_builtin": 7,
            "system_generated": 8,
        }.get(origin, 4)
        type_rank = {
            "projectprofile": 0,
            "projectchunk": 1,
            "projectsection": 2,
            "case": 0,
            "hyperedge": 3,
            "hypernode": 4,
            "rubricdimension": 5,
            "concept": 6,
            "playbook": 7,
            "method": 8,
            "task": 9,
            "rule": 10,
        }.get(item_type, 11)
        match_rank = 0 if match_source == "lexical" else 1
        return (origin_rank, type_rank, match_rank, str(item.get("name", "")))

    return sorted(hits, key=rank)


def _trim_text(value: Any, limit: int = 120) -> str:
    text = re.sub(r"\s+", " ", str(value or "")).strip()
    if len(text) <= limit:
        return text
    return text[: max(0, limit - 1)].rstrip() + "…"


def _safe_float(value: Any) -> float:
    try:
        return float(value or 0.0)
    except Exception:
        return 0.0


def _normalize_kg_type(value: Any, default: str = "") -> str:
    raw = str(value or "").strip()
    key = raw.lower()
    if not key:
        key = str(default or "").strip().lower()
    mapping = {
        "concept": "Concept",
        "method": "Method",
        "case": "Case",
        "task": "Task",
        "playbook": "Playbook",
        "rule": "Rule",
        "strategy": "Strategy",
        "hypernode": "HyperNode",
        "hyperedge": "HyperEdge",
        "projectprofile": "Project",
        "project": "Project",
        "projectsection": "ProjectSection",
        "projectchunk": "ProjectChunk",
        "rubricdimension": "RubricDimension",
        "studentprofile": "Student",
        "teacherprofile": "Teacher",
        "classroom": "Classroom",
    }
    return mapping.get(key, raw or str(default or "").strip())


def _normalize_material_hits(rows: List[Dict[str, Any]], limit: int = 3) -> List[Dict[str, str]]:
    result: List[Dict[str, str]] = []
    seen = set()
    for item in rows or []:
        if not isinstance(item, dict):
            continue
        title = str(item.get("title", "")).strip()
        material_type = str(item.get("material_type", "")).strip()
        source_file = str(item.get("source_file", "")).strip()
        if not title:
            continue
        unique = (title, material_type, source_file)
        if unique in seen:
            continue
        seen.add(unique)
        result.append(
            {
                "title": title,
                "material_type": material_type,
                "source_file": source_file,
            }
        )
        if len(result) >= limit:
            break
    return result


def _relation_path_payload(paths: Any, track: str, name: str) -> List[Dict[str, str]]:
    rows = []
    for item in paths if isinstance(paths, list) else []:
        if not isinstance(item, dict):
            continue
        target = str(item.get("target", "")).strip()
        relation_type = str(item.get("relation_type", "")).strip()
        summary = str(item.get("summary", "")).strip()
        if not target:
            continue
        rows.append(
            {
                "relation_type": relation_type,
                "target": target,
                "summary": summary or f"{name} -[{_relation_label(relation_type)}]-> {target}",
            }
        )
        if len(rows) >= 2:
            break
    return rows or _build_relation_paths(name, track, limit=2)


def _normalize_kg_hit(
    item: Dict[str, Any],
    *,
    query_terms: List[str],
    track: str,
    default_type: str = "",
    default_match_source: str = "",
) -> Optional[Dict[str, Any]]:
    if not isinstance(item, dict):
        return None
    name = str(item.get("name", "")).strip()
    if not name:
        return None
    hit_type = _normalize_kg_type(item.get("type") or item.get("node_type"), default=default_type)
    source_file = str(item.get("source_file") or item.get("source") or "").strip()
    mapping_origin = str(item.get("mapping_origin", "")).strip()
    match_source = str(item.get("match_source", "")).strip() or default_match_source
    source_excerpt = _trim_text(
        item.get("source_excerpt")
        or item.get("content")
        or item.get("evidence_anchor")
        or item.get("node_value")
        or "",
        190,
    )
    summary = _trim_text(
        item.get("summary")
        or item.get("detail")
        or item.get("description")
        or item.get("reason")
        or source_excerpt
        or "",
        140,
    )
    matched_terms = _safe_strings(item.get("matched_terms", []), 4) or _matched_terms(
        " ".join(
            [
                name,
                summary,
                source_file,
                mapping_origin,
                str(item.get("common_mistake", "")).strip(),
                str(item.get("fix_strategy", "")).strip(),
            ]
        ),
        query_terms,
        limit=4,
    )
    relation_paths = _relation_path_payload(item.get("relation_paths", []), track, name)
    if not summary:
        parts: List[str] = []
        if matched_terms:
            parts.append(f"命中词：{'、'.join(matched_terms[:3])}")
        if relation_paths:
            target = str(relation_paths[0].get("target", "")).strip()
            if target:
                parts.append(f"可沿关系继续查看「{target}」")
        if match_source:
            parts.append(f"命中方式：{match_source}")
        summary = _trim_text("；".join([part for part in parts if part]), 140)
    return {
        "type": hit_type or "Concept",
        "name": name,
        "summary": summary,
        "source_file": source_file,
        "source_excerpt": source_excerpt,
        "source_material_label": str(item.get("source_material_label") or item.get("material_label") or "").strip(),
        "source_kind": str(item.get("source_kind", "")).strip(),
        "mapping_origin": mapping_origin,
        "match_source": match_source,
        "matched_terms": matched_terms,
        "relation_paths": relation_paths,
        "score": round(_safe_float(item.get("score", 0.0)), 6),
    }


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
    if normalized.endswith(".pdf"):
        return "项目原文"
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


def _resolve_local_case_source_path(source_file: str) -> Optional[Path]:
    raw = str(source_file or "").strip()
    if not raw:
        return None
    normalized = raw.replace("\\", "/").strip()
    corpus_root = Path("data") / "corpus" / "award_materials_text"
    candidates = [
        Path(raw),
        Path(raw.lstrip("./")),
        Path(".") / raw.lstrip("./"),
        corpus_root / normalized.lstrip("./"),
    ]
    parts = [part.strip() for part in normalized.split("/") if part.strip()]
    if len(parts) >= 2:
        candidates.append(corpus_root.joinpath(*parts))
    for candidate in candidates:
        try:
            if candidate.exists() and candidate.is_file():
                return candidate
        except Exception:
            continue
    return None


def _normalize_case_lookup_text(value: Any) -> str:
    raw = str(value or "").strip().lower()
    raw = raw.replace("\\", "/")
    raw = re.sub(r"\.(pdf|txt|docx?|pptx?)$", "", raw, flags=re.I)
    raw = re.sub(r"[\s\"'“”‘’《》【】\[\]{}()（）_:：,，.。;；!！?？、/\\]+", "", raw)
    raw = raw.replace("—", "-").replace("－", "-").replace("_", "-")
    raw = re.sub(r"-+", "-", raw).strip("-")
    return raw


def _case_lookup_aliases(*values: Any) -> List[str]:
    aliases: List[str] = []
    for value in values:
        raw = str(value or "").replace("\\", "/").strip()
        if not raw:
            continue
        candidates = [raw, raw.split("/")[-1]]
        stem = re.sub(r"\.(pdf|txt|docx?|pptx?)$", "", candidates[-1], flags=re.I)
        candidates.append(stem)
        for sep in ["｜", "——", "--", "-", "_", " "]:
            for part in stem.split(sep):
                if part.strip():
                    candidates.append(part.strip())
        for candidate in candidates:
            normalized = _normalize_case_lookup_text(candidate)
            if not normalized or normalized.isdigit() or len(normalized) < 2:
                continue
            _append_unique(aliases, normalized, limit=12)
    return aliases


def _submission_record_matches_case(row: Dict[str, Any], aliases: List[str]) -> bool:
    if not aliases:
        return False
    haystack = _normalize_case_lookup_text(
        " ".join(
            [
                str(row.get("project_name", "")),
                str(row.get("file_name", "")),
                str(row.get("uploaded_file_name", "")),
                str(row.get("uploaded_file_path", "")),
                str(row.get("source_file", "")),
            ]
        )
    )
    if not haystack:
        return False
    return any(alias and (alias in haystack or haystack in alias) for alias in aliases)


def _iter_submission_artifact_rows(payload: Any):
    if isinstance(payload, dict):
        if str(payload.get("file_content", "")).strip():
            yield payload
        artifact = payload.get("artifact_info")
        if isinstance(artifact, dict) and str(artifact.get("file_content", "")).strip():
            yield artifact
        for value in payload.values():
            yield from _iter_submission_artifact_rows(value)
    elif isinstance(payload, list):
        for item in payload:
            yield from _iter_submission_artifact_rows(item)


def _clean_case_source_text(content: Any) -> str:
    cleaned = str(content or "").replace("\r\n", "\n").replace("\r", "\n")
    cleaned = re.sub(r"[ \t]+", " ", cleaned)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned).strip()
    return cleaned


def _read_text_file(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="ignore")
    except Exception:
        return ""


def _case_source_file_preferences(source_file: str) -> List[str]:
    normalized = str(source_file or "").replace("\\", "/").lower()
    if normalized.endswith("research_report.txt"):
        preferred = ["research_report.txt", "business_plan.txt", "pitch_ppt.txt", "speech.txt"]
    elif normalized.endswith("pitch_ppt.txt"):
        preferred = ["pitch_ppt.txt", "business_plan.txt", "research_report.txt", "speech.txt"]
    elif normalized.endswith("speech.txt"):
        preferred = ["speech.txt", "pitch_ppt.txt", "business_plan.txt", "research_report.txt"]
    else:
        preferred = ["business_plan.txt", "research_report.txt", "pitch_ppt.txt", "speech.txt"]
    return preferred


def _resolve_award_material_case_dir(source_file: str, case_title: str = "") -> Optional[Path]:
    root = Path("data") / "corpus" / "award_materials_text"
    if not root.exists():
        return None
    raw = str(source_file or "").replace("\\", "/").strip()
    parts = [part.strip() for part in raw.split("/") if part.strip()]
    direct_dirs: List[Path] = []
    if len(parts) >= 2:
        stem = re.sub(r"\.(pdf|txt|docx?|pptx?)$", "", parts[-1], flags=re.I).strip()
        if stem:
            direct_dirs.append(root.joinpath(*parts[:-1], stem))
    aliases = _case_lookup_aliases(source_file, case_title)
    for alias in aliases:
        if alias:
            direct_dirs.append(root / alias)
    for candidate in direct_dirs:
        try:
            if candidate.exists() and candidate.is_dir():
                return candidate
        except Exception:
            continue
    best_dir: Optional[Path] = None
    best_score = 0.0
    for directory in root.glob("*/*"):
        if not directory.is_dir():
            continue
        comparable = _normalize_case_lookup_text(str(directory.relative_to(root)))
        if not comparable:
            continue
        score = 0.0
        for alias in aliases:
            if not alias:
                continue
            if alias == comparable:
                score += 8
            elif alias in comparable or comparable in alias:
                score += min(len(alias), len(comparable)) / 2
        if score > best_score:
            best_score = score
            best_dir = directory
    return best_dir if best_score >= 2 else None


def _load_award_material_case_source_text(source_file: str, case_title: str = "") -> str:
    case_dir = _resolve_award_material_case_dir(source_file, case_title)
    if not case_dir:
        return ""
    for filename in _case_source_file_preferences(source_file):
        candidate = case_dir / filename
        if candidate.exists() and candidate.is_file():
            content = _read_text_file(candidate)
            if content:
                return _clean_case_source_text(content)
    for candidate in case_dir.glob("*.txt"):
        content = _read_text_file(candidate)
        if content:
            return _clean_case_source_text(content)
    return ""


def _load_submission_case_source_text(source_file: str, case_title: str = "") -> str:
    aliases = _case_lookup_aliases(source_file, case_title)
    cache_key = "|".join(aliases)
    if not cache_key:
        return ""
    cached = _SUBMISSION_CASE_SOURCE_CACHE.get(cache_key)
    if cached is not None:
        return cached
    path = Path("data") / "submissions.json"
    if not path.exists():
        _SUBMISSION_CASE_SOURCE_CACHE[cache_key] = ""
        return ""
    try:
        payload = json.loads(path.read_text(encoding="utf-8", errors="ignore"))
    except Exception:
        payload = []
    best_text = ""
    best_score = -1
    for row in _iter_submission_artifact_rows(payload):
        if not isinstance(row, dict) or not _submission_record_matches_case(row, aliases):
            continue
        content = str(row.get("file_content", "")).strip()
        if not content:
            continue
        row_text = _normalize_case_lookup_text(
            " ".join(
                [
                    str(row.get("project_name", "")),
                    str(row.get("file_name", "")),
                    str(row.get("uploaded_file_name", "")),
                ]
            )
        )
        score = sum(3 for alias in aliases if alias and alias in row_text) + min(len(content) // 10000, 8)
        if score > best_score:
            best_score = score
            best_text = content
    cleaned = _clean_case_source_text(best_text)
    _SUBMISSION_CASE_SOURCE_CACHE[cache_key] = cleaned
    return cleaned


def _load_local_case_source_text(source_file: str, case_title: str = "") -> str:
    normalized = str(source_file or "").replace("\\", "/").strip()
    title_key = _normalize_case_lookup_text(case_title)
    if not normalized and not title_key:
        return ""
    cache_key = f"{normalized}|{title_key}"
    cached = _LOCAL_CASE_SOURCE_CACHE.get(cache_key)
    if cached is not None:
        return cached
    path = _resolve_local_case_source_path(normalized)
    content = ""
    if path:
        content = _read_text_file(path)
    if not content:
        content = _load_award_material_case_source_text(normalized, case_title)
    if not content:
        content = _load_submission_case_source_text(normalized, case_title)
    cleaned = _clean_case_source_text(content)
    _LOCAL_CASE_SOURCE_CACHE[cache_key] = cleaned
    return cleaned


def _expand_case_excerpt_terms(terms: List[str]) -> List[str]:
    expanded: List[str] = []
    alias_groups = [
        (["tam"], ["TAM", "总市场", "总体市场", "市场规模"]),
        (["sam"], ["SAM", "可服务市场", "目标市场", "市场规模"]),
        (["som"], ["SOM", "初期可获取市场", "初期市场", "市场规模"]),
        (["用户", "画像", "客户"], ["用户画像", "核心用户", "付费方", "使用者"]),
        (["收入", "收费", "盈利", "商业模式"], ["收入模型", "怎么收费", "谁付费", "收入来源"]),
        (["成本", "预算", "回本", "毛利", "现金流"], ["成本结构", "固定成本", "变动成本", "回本"]),
        (["风险"], ["风险与短板", "市场风险", "执行风险", "财务风险"]),
        (["方案", "解决"], ["解决方案", "核心功能", "为什么比现有方案更优"]),
    ]
    for raw_term in terms if isinstance(terms, list) else []:
        term = str(raw_term or "").strip()
        if not term:
            continue
        _append_unique(expanded, term, limit=24)
        normalized = term.lower().replace(" ", "")
        for triggers, aliases in alias_groups:
            if any(trigger in normalized for trigger in triggers):
                for alias in aliases:
                    _append_unique(expanded, alias, limit=24)
    return expanded[:24]


def _extract_case_excerpt_from_sections(text: str, terms: List[str], limit: int = 180) -> str:
    raw = str(text or "").replace("\r\n", "\n").replace("\r", "\n").strip()
    if not raw or "[章节]" not in raw:
        return ""
    sections: List[Tuple[str, str]] = []
    for chunk in re.split(r"\n\s*\[章节\]\s*\n", raw):
        lines = [str(line or "").strip() for line in chunk.splitlines()]
        lines = [line for line in lines if line]
        if len(lines) < 2:
            continue
        title = lines[0]
        body = "\n".join(lines[1:]).strip()
        if title and body:
            sections.append((title, body))
    if not sections:
        return ""
    expanded_terms = _expand_case_excerpt_terms(terms)
    best_title = ""
    best_body = ""
    best_score = 0
    for title, body in sections:
        title_clean = re.sub(r"\s+", " ", str(title or "")).strip()
        body_clean = re.sub(r"\s+", " ", str(body or "")).strip()
        if not title_clean or not body_clean:
            continue
        score = 0
        for term in expanded_terms:
            if not term:
                continue
            if re.search(re.escape(term), title_clean, flags=re.I):
                score += 4
            if re.search(re.escape(term), body_clean, flags=re.I):
                score += 2
        if score > best_score or (score == best_score and score > 0 and len(body_clean) < len(best_body or body_clean) + 40):
            best_score = score
            best_title = title_clean
            best_body = body_clean
    if best_score <= 0 or not best_body:
        return ""
    picked: List[str] = []
    total = 0
    for paragraph in [part.strip() for part in re.split(r"\n+", best_body) if str(part).strip()]:
        paragraph_clean = re.sub(r"\s+", " ", paragraph).strip()
        if not paragraph_clean:
            continue
        candidate = _trim_text(paragraph_clean, max(96, limit))
        next_total = total + len(candidate)
        if picked and next_total > max(72, limit - 12):
            break
        picked.append(candidate)
        total = next_total
        if len(picked) >= 2:
            break
    merged = "；".join(picked) if picked else ""
    if not merged:
        return ""
    return _trim_text(f"在“{best_title}”部分，{merged}", limit)


def _extract_case_excerpt_from_pages(text: str, terms: List[str], limit: int = 180) -> str:
    raw = str(text or "").replace("\r\n", "\n").replace("\r", "\n").strip()
    if not raw or "[第" not in raw:
        return ""
    pages = re.findall(r"(\[第\d+页\][\s\S]*?)(?=\n?\[第\d+页\]|\Z)", raw)
    if not pages:
        pages = [raw]
    expanded_terms = _expand_case_excerpt_terms(terms)
    market_intent = any(term in {"tam", "sam", "som", "市场规模", "市场容量", "总市场", "可服务市场", "初期市场"} for term in [str(v or "").strip().lower() for v in expanded_terms])
    best_page = ""
    best_score = 0.0
    for page in pages:
        compact = re.sub(r"\s+", " ", str(page or "")).strip()
        if len(compact) < 80:
            continue
        score = 0.0
        for term in expanded_terms:
            if not term:
                continue
            hits = len(re.findall(re.escape(term), compact, flags=re.I))
            score += hits * (5.0 if len(term) >= 4 else 3.0)
        if market_intent:
            if "市场容量估算" in compact:
                score += 12
            if "市场分析" in compact:
                score += 8
            if "市场规模" in compact:
                score += 7
            if "总产值" in compact or "亿元" in compact or "万美元" in compact or "万亿美元" in compact:
                score += 5
        score += min(len(re.findall(r"\d+(?:\.\d+)?", compact)), 18) * 0.25
        if "目录" in compact[:180] or compact.count("...") >= 4 or compact.count("…") >= 4:
            score -= 12
        if score > best_score:
            best_score = score
            best_page = compact
    if best_score <= 0 or not best_page:
        return ""
    ranked_terms = sorted(
        [str(term or "").strip() for term in expanded_terms if str(term or "").strip()],
        key=lambda item: (-len(item), item),
    )
    best_pos = -1
    for term in ranked_terms:
        match = re.search(re.escape(term), best_page, flags=re.I)
        if match:
            best_pos = match.start()
            break
    if best_pos < 0:
        best_pos = 0
    start = max(0, best_pos - 120)
    end = min(len(best_page), best_pos + max(260, limit + 80))
    window = best_page[start:end].strip("：:；;，,。 ")
    sentence_parts = [part.strip() for part in re.split(r"(?<=[。！？；])", window) if part.strip()]
    source_parts = sentence_parts if sentence_parts else [window]
    picked: List[str] = []
    total = 0
    for part in source_parts:
        part = re.sub(r"\s+", " ", part).strip()
        if not part:
            continue
        if picked and total + len(part) > max(90, limit):
            break
        picked.append(part)
        total += len(part)
        if len(picked) >= 3:
            break
    result = "".join(picked) if sentence_parts else window
    result = re.sub(r"^\[第\d+页\]\s*", "", result).strip()
    return _trim_text(result, limit)


def _extract_case_excerpt_by_terms(text: str, terms: List[str], limit: int = 180) -> str:
    section_excerpt = _extract_case_excerpt_from_sections(text, terms, limit=limit)
    if section_excerpt:
        return section_excerpt
    page_excerpt = _extract_case_excerpt_from_pages(text, terms, limit=limit)
    if page_excerpt:
        return page_excerpt
    content = re.sub(r"\s+", " ", str(text or "")).strip()
    if not content:
        return ""
    ranked_terms = sorted(
        [str(term or "").strip() for term in _expand_case_excerpt_terms(terms) if str(term or "").strip()],
        key=lambda item: (-len(item), item),
    )
    for term in ranked_terms:
        match = re.search(re.escape(term), content, flags=re.I)
        if not match:
            continue
        start = match.start()
        left = max(
            content.rfind("。", 0, start),
            content.rfind("；", 0, start),
            content.rfind("！", 0, start),
            content.rfind("？", 0, start),
            content.rfind("\n", 0, start),
        )
        right_candidates = [
            idx for idx in [
                content.find("。", match.end()),
                content.find("；", match.end()),
                content.find("！", match.end()),
                content.find("？", match.end()),
                content.find("\n", match.end()),
            ] if idx >= 0
        ]
        right = min(right_candidates) if right_candidates else min(len(content), match.end() + 150)
        excerpt = content[max(0, left + 1): min(len(content), right + 1)].strip("：:；;，,。 ")
        if excerpt:
            return _trim_text(excerpt, limit)
    return _trim_text(content, limit)


def build_trace_local_case_examples(
    *,
    question: str,
    query_terms: List[str],
    kg_hits: List[Dict[str, Any]],
    limit: int = 4,
) -> Tuple[List[Dict[str, Any]], List[str]]:
    examples: List[Dict[str, Any]] = []
    seen: set[Tuple[str, str]] = set()
    normalized_question = str(question or "").strip()
    for item in kg_hits if isinstance(kg_hits, list) else []:
        if not isinstance(item, dict):
            continue
        source_file = str(item.get("source_file", "")).strip()
        case_title = _extract_case_title_from_kg_hit(item)
        mapping_origin = str(item.get("mapping_origin", "")).strip()
        hit_type = str(item.get("type", "")).strip()
        if not case_title or (not source_file and mapping_origin != "local_case_derived"):
            continue
        source_looks_like_material = bool(re.search(r"\.(pdf|txt|docx?|pptx?)$", source_file, flags=re.I))
        if (
            mapping_origin != "local_case_derived"
            and hit_type not in {"Case", "ProjectChunk", "ProjectSection", "Project", "HyperNode", "HyperEdge"}
            and not source_looks_like_material
        ):
            continue
        unique_key = (case_title, source_file.lower())
        if unique_key in seen:
            continue
        relation_paths = item.get("relation_paths", []) if isinstance(item.get("relation_paths", []), list) else []
        matched_terms = _safe_strings(item.get("matched_terms", []), 4)
        relation_terms = _safe_strings([path.get("target", "") for path in relation_paths if isinstance(path, dict)], 3)
        excerpt_terms = _safe_strings([*matched_terms, *relation_terms, *query_terms], 8)
        source_text = _load_local_case_source_text(source_file, case_title)
        excerpt = _extract_case_excerpt_by_terms(source_text, excerpt_terms, limit=190) if source_text else ""
        summary = excerpt
        if not summary:
            continue
        relation_summary = "；".join(
            [
                str(path.get("summary", "") or path.get("relation_type", "")).strip()
                for path in relation_paths[:2]
                if isinstance(path, dict) and str(path.get("summary", "") or path.get("relation_type", "")).strip()
            ]
        )
        material_label = _material_label_from_source_file(source_file)
        score = _safe_float(item.get("score", 0.0))
        if material_label == "商业计划书":
            score += 1.4
        if excerpt:
            score += 1.1
        if matched_terms and any(term.lower() in summary.lower() for term in matched_terms):
            score += 0.6
        if normalized_question and any(term.lower() in normalized_question.lower() for term in matched_terms):
            score += 0.4
        examples.append(
            {
                "case_title": case_title,
                "material_label": material_label,
                "summary": summary,
                "name": str(item.get("name", "")).strip(),
                "source_file": source_file,
                "matched_terms": matched_terms,
                "relation_summary": relation_summary,
                "source_kind": "graph_case_excerpt" if excerpt else "graph",
                "score": round(score, 6),
            }
        )
        seen.add(unique_key)
    examples.sort(key=lambda row: (-float(row.get("score", 0.0) or 0.0), str(row.get("case_title", ""))))
    final_examples = examples[: max(1, limit)]
    reasoning: List[str] = []
    for item in final_examples:
        case_title = str(item.get("case_title", "")).strip()
        material_label = str(item.get("material_label", "")).strip()
        summary = str(item.get("summary", "")).strip()
        if not case_title or not summary:
            continue
        prefix = f"本地项目《{case_title}》"
        if material_label:
            prefix = f"{prefix}的{material_label}"
        reasoning.append(f"{prefix}里，这一块写到：{_trim_text(summary, 90)}")
    return final_examples, reasoning[: max(1, limit)]


def _attach_kg_hit_source_excerpts(kg_hits: List[Dict[str, Any]], query_terms: List[str]) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    for item in kg_hits if isinstance(kg_hits, list) else []:
        if not isinstance(item, dict):
            continue
        row = dict(item)
        source_file = str(row.get("source_file", "")).strip()
        case_title = _extract_case_title_from_kg_hit(row)
        if source_file and not str(row.get("source_excerpt", "")).strip():
            relation_paths = row.get("relation_paths", []) if isinstance(row.get("relation_paths", []), list) else []
            relation_terms = _safe_strings([path.get("target", "") for path in relation_paths if isinstance(path, dict)], 3)
            excerpt_terms = _safe_strings([*row.get("matched_terms", []), *relation_terms, *query_terms], 10)
            source_text = _load_local_case_source_text(source_file, case_title)
            excerpt = _extract_case_excerpt_by_terms(source_text, excerpt_terms, limit=190) if source_text else ""
            if excerpt:
                row["source_excerpt"] = excerpt
                row["source_material_label"] = _material_label_from_source_file(source_file)
                row["source_kind"] = "source_excerpt"
        rows.append(row)
    return rows


def _build_project_snippets(
    *,
    artifact_content: str,
    question: str,
    query_terms: List[str],
    kg_hits: List[Dict[str, Any]],
    local_material_hits: List[Dict[str, str]],
    retrieved_titles: List[str],
    limit: int = 3,
) -> List[Dict[str, Any]]:
    content = str(artifact_content or "").strip()
    if not content:
        return []
    extra_keywords: List[str] = []
    for value in [
        *query_terms,
        *[str(item.get("name", "")).strip() for item in kg_hits if isinstance(item, dict)],
        *[str(item.get("title", "")).strip() for item in local_material_hits if isinstance(item, dict)],
        *retrieved_titles,
    ]:
        _append_unique(extra_keywords, value, limit=18)
    rows = search_project_semantic(
        content,
        str(question or "").strip() or " ".join(query_terms[:8]),
        extra_keywords=extra_keywords[:18],
        top_k=max(3, limit + 1),
    )
    result: List[Dict[str, Any]] = []
    seen = set()
    for item in rows:
        if not isinstance(item, dict):
            continue
        quote = _trim_text(item.get("text"), 160)
        label = str(item.get("label", "")).strip()
        if not quote:
            continue
        unique = (label, quote)
        if unique in seen:
            continue
        seen.add(unique)
        page_start = int(item.get("page_start", 0) or 0)
        page_end = int(item.get("page_end", 0) or 0)
        chunk_type = str(item.get("chunk_type", "")).strip()
        matched_terms = _matched_terms(item.get("text"), query_terms, limit=4)
        reason_tags: List[str] = []
        page_span = _format_page_span(page_start, page_end)
        if page_span:
            reason_tags.append(page_span)
        if matched_terms:
            reason_tags.append(f"命中词：{'、'.join(matched_terms)}")
        if chunk_type:
            reason_tags.append(f"片段类型：{chunk_type}")
        score = round(_safe_float(item.get("score", 0.0)), 6)
        if score > 0:
            reason_tags.append(f"相关度：{score:.3f}")
        result.append(
            {
                "label": label,
                "quote": quote,
                "score": score,
                "page_start": page_start,
                "page_end": page_end,
                "chunk_type": chunk_type,
                "matched_terms": matched_terms,
                "reason_tags": reason_tags[:4],
            }
        )
        if len(result) >= limit:
            break
    return result


def _build_project_match_reasoning(
    *,
    query_terms: List[str],
    kg_hits: List[Dict[str, Any]],
    project_snippets: List[Dict[str, Any]],
    local_material_hits: List[Dict[str, str]],
    artifact_content: str,
) -> List[str]:
    rows: List[str] = []
    terms = _safe_strings(query_terms, 6)
    if terms:
        rows.append(f"先从问题里收敛检索词：{'、'.join(terms)}。")
    if local_material_hits:
        titles = [f"《{item.get('title', '')}》" for item in local_material_hits[:2] if str(item.get("title", "")).strip()]
        if titles:
            rows.append(f"本地案例库先命中 {('、'.join(titles))}，优先拿这些案例做本地对照。")
    primary_hit = next((item for item in kg_hits if isinstance(item, dict) and str(item.get("name", "")).strip()), None)
    if primary_hit:
        hit_type = str(primary_hit.get("type", "")).strip() or "知识节点"
        hit_name = str(primary_hit.get("name", "")).strip()
        matched_terms = _safe_strings(primary_hit.get("matched_terms", []), 3)
        relation = ""
        relation_paths = primary_hit.get("relation_paths", [])
        if isinstance(relation_paths, list) and relation_paths:
            relation = str(relation_paths[0].get("summary", "")).strip()
        detail = f"图谱里优先命中 {hit_type}「{hit_name}」"
        if matched_terms:
            detail += f"（命中词：{'、'.join(matched_terms)}）"
        if relation:
            detail += f"，并沿着关系 {relation} 继续展开。"
        else:
            detail += "。"
        rows.append(detail)
    if project_snippets:
        snippet = project_snippets[0]
        label = str(snippet.get("label", "")).strip() or "原文片段"
        page_span = _format_page_span(snippet.get("page_start", 0), snippet.get("page_end", 0))
        matched_terms = _safe_strings(snippet.get("matched_terms", []), 3)
        quote = _trim_text(snippet.get("quote"), 42)
        detail = f"随后在当前项目正文里定位到 {label}"
        if page_span:
            detail += f" 的 {page_span}"
        if matched_terms:
            detail += f"（命中词：{'、'.join(matched_terms)}）"
        if quote:
            detail += f"：“{quote}”"
        rows.append(detail)
    elif str(artifact_content or "").strip():
        rows.append("当前项目正文已参与检索，但这一轮没有定位到足够稳定的高置信片段，因此主要依赖本地案例和图谱节点给出依据。")
    else:
        rows.append("当前没有选中项目正文，本轮只展示本地案例与图谱节点命中，不伪造项目片段。")
    if not local_material_hits and not kg_hits:
        rows.append("本地案例库和图谱都没有形成高置信命中，所以不会硬拼无关节点。")
    return rows[:5]


def _build_structured_prompt_context(
    *,
    query_terms: List[str],
    local_material_hits: List[Dict[str, str]],
    kg_hits: List[Dict[str, Any]],
    project_snippets: List[Dict[str, Any]],
    project_match_reasoning: List[str],
    retrieved_titles: List[str],
    retrieved_snippets: List[str],
) -> str:
    lines: List[str] = []
    terms = _safe_strings(query_terms, 8)
    if terms:
        lines.append(f"[问题词] {'、'.join(terms)}")
    if local_material_hits:
        lines.append("[本地案例命中]")
        for item in local_material_hits[:3]:
            title = str(item.get("title", "")).strip()
            material_type = str(item.get("material_type", "")).strip()
            source_file = str(item.get("source_file", "")).strip()
            if title:
                lines.append(
                    f"- 《{title}》"
                    + (f" | material={material_type}" if material_type else "")
                    + (f" | source={source_file}" if source_file else "")
                )
    if kg_hits:
        lines.append("[图谱节点命中]")
        for item in kg_hits[:5]:
            matched_terms = _safe_strings(item.get("matched_terms", []), 4)
            relation = ""
            relation_paths = item.get("relation_paths", [])
            if isinstance(relation_paths, list) and relation_paths:
                relation = str(relation_paths[0].get("summary", "")).strip()
            lines.append(
                f"- [{item.get('type')}] {item.get('name')}"
                + (f" | terms={','.join(matched_terms)}" if matched_terms else "")
                + (f" | relation={relation}" if relation else "")
                + (f" | source={item.get('source_file')}" if str(item.get("source_file", "")).strip() else "")
                + (f" | excerpt={_trim_text(item.get('source_excerpt'), 140)}" if str(item.get("source_excerpt", "")).strip() else "")
            )
    if project_snippets:
        lines.append("[当前项目片段命中]")
        for item in project_snippets[:3]:
            page_span = _format_page_span(item.get("page_start", 0), item.get("page_end", 0))
            reason_tags = _safe_strings(item.get("reason_tags", []), 4)
            lines.append(
                f"- {item.get('label') or '原文片段'}"
                + (f" | {page_span}" if page_span else "")
                + (f" | {' / '.join(reason_tags)}" if reason_tags else "")
                + f" | quote={item.get('quote')}"
            )
    elif retrieved_titles or retrieved_snippets:
        lines.append("[检索补充线索]")
        if retrieved_titles:
            lines.append(f"- titles={'、'.join(_safe_strings(retrieved_titles, 4))}")
        if retrieved_snippets:
            lines.append(f"- snippet={_trim_text(retrieved_snippets[0], 120)}")
    if project_match_reasoning:
        lines.append("[命中推理]")
        for item in project_match_reasoning[:4]:
            lines.append(f"- {item}")
    return "\n".join([line for line in lines if str(line).strip()]) or "无明确结构化命中。"


def build_structured_retrieval_trace(
    *,
    question: str,
    track: str = "所有赛道",
    consistency_issues: List[Dict[str, Any]] = None,
    artifact_content: str = "",
    local_knowledge: Optional[Dict[str, Any]] = None,
    local_material_hits: List[Dict[str, Any]] = None,
    retrieved_snippets: List[str] = None,
    retrieved_titles: List[str] = None,
    extra_kg_nodes: List[Dict[str, Any]] = None,
    extra_kg_cases: List[Dict[str, Any]] = None,
    top_k_kg_hits: int = 5,
    top_k_project_snippets: int = 3,
) -> Dict[str, Any]:
    issues = consistency_issues or []
    query_terms = extract_local_query_terms(question, issues, limit=24)
    grounding = local_knowledge if isinstance(local_knowledge, dict) else build_local_knowledge_context(
        question=question,
        track=track,
        consistency_issues=issues,
        top_k=max(top_k_kg_hits, 6),
    )
    normalized_material_hits = _normalize_material_hits(local_material_hits or [], limit=3)
    normalized_titles = _safe_strings(retrieved_titles or [], 4)
    normalized_snippets = [_trim_text(item, 160) for item in _safe_strings(retrieved_snippets or [], 3)]

    kg_hits: List[Dict[str, Any]] = []
    seen = set()
    for item in grounding.get("hits", []) if isinstance(grounding.get("hits", []), list) else []:
        normalized = _normalize_kg_hit(
            item,
            query_terms=query_terms,
            track=track,
            default_match_source=str(item.get("match_source", "")).strip() or "lexical",
        )
        if not normalized:
            continue
        unique = (
            str(normalized.get("type", "")).strip().lower(),
            _normalize_name_key(normalized.get("name", "")),
            str(normalized.get("source_file", "")).strip().lower(),
        )
        if unique in seen:
            continue
        seen.add(unique)
        kg_hits.append(normalized)
        if len(kg_hits) >= top_k_kg_hits:
            break
    if len(kg_hits) < top_k_kg_hits:
        for item in extra_kg_cases or []:
            normalized = _normalize_kg_hit(
                item if isinstance(item, dict) else {"name": item},
                query_terms=query_terms,
                track=track,
                default_type="Case",
                default_match_source="graph_lookup",
            )
            if not normalized:
                continue
            unique = (
                str(normalized.get("type", "")).strip().lower(),
                _normalize_name_key(normalized.get("name", "")),
                str(normalized.get("source_file", "")).strip().lower(),
            )
            if unique in seen:
                continue
            seen.add(unique)
            kg_hits.append(normalized)
            if len(kg_hits) >= top_k_kg_hits:
                break
    if len(kg_hits) < top_k_kg_hits:
        for item in extra_kg_nodes or []:
            normalized = _normalize_kg_hit(
                item if isinstance(item, dict) else {"name": item},
                query_terms=query_terms,
                track=track,
                default_type=str((item or {}).get("type", "")).strip() if isinstance(item, dict) else "Concept",
                default_match_source="graph_lookup",
            )
            if not normalized:
                continue
            unique = (
                str(normalized.get("type", "")).strip().lower(),
                _normalize_name_key(normalized.get("name", "")),
                str(normalized.get("source_file", "")).strip().lower(),
            )
            if unique in seen:
                continue
            seen.add(unique)
            kg_hits.append(normalized)
            if len(kg_hits) >= top_k_kg_hits:
                break

    kg_hits = _attach_kg_hit_source_excerpts(kg_hits, query_terms)

    project_snippets = _build_project_snippets(
        artifact_content=artifact_content,
        question=question,
        query_terms=query_terms,
        kg_hits=kg_hits,
        local_material_hits=normalized_material_hits,
        retrieved_titles=normalized_titles,
        limit=top_k_project_snippets,
    )
    project_match_reasoning = _build_project_match_reasoning(
        query_terms=query_terms,
        kg_hits=kg_hits,
        project_snippets=project_snippets,
        local_material_hits=normalized_material_hits,
        artifact_content=artifact_content,
    )
    kg_nodes = [
        str(item.get("name", "")).strip()
        for item in kg_hits
        if isinstance(item, dict) and str(item.get("name", "")).strip() and str(item.get("type", "")).strip().lower() != "case"
    ]
    kg_cases = [
        str(item.get("name", "")).strip()
        for item in kg_hits
        if isinstance(item, dict) and str(item.get("name", "")).strip() and str(item.get("type", "")).strip().lower() == "case"
    ]
    local_case_examples, local_case_reasoning = build_trace_local_case_examples(
        question=question,
        query_terms=query_terms,
        kg_hits=kg_hits,
        limit=4,
    )
    return {
        "query_terms": _safe_strings(query_terms, 8),
        "local_material_hits": normalized_material_hits,
        "retrieved_snippets": normalized_snippets[:2],
        "retrieved_titles": normalized_titles[:4],
        "kg_hits": kg_hits[:top_k_kg_hits],
        "kg_nodes": list(dict.fromkeys(kg_nodes))[:4],
        "kg_cases": list(dict.fromkeys(kg_cases))[:3],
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
            for item in local_case_examples[:4]
            if str(item.get("case_title", "")).strip() and str(item.get("summary", "")).strip()
        ],
        "local_case_reasoning": _safe_strings(local_case_reasoning, 4),
        "project_snippets": project_snippets[:top_k_project_snippets],
        "project_match_reasoning": _safe_strings(project_match_reasoning, 5),
        "prompt_context": _build_structured_prompt_context(
            query_terms=query_terms,
            local_material_hits=normalized_material_hits,
            kg_hits=kg_hits[:top_k_kg_hits],
            project_snippets=project_snippets[:top_k_project_snippets],
            project_match_reasoning=project_match_reasoning,
            retrieved_titles=normalized_titles,
            retrieved_snippets=normalized_snippets,
        ),
    }


def build_local_knowledge_context(
    *,
    question: str,
    track: str = "所有赛道",
    consistency_issues: List[Dict[str, Any]] = None,
    top_k: int = 0,
) -> Dict[str, Any]:
    issues = consistency_issues or []
    effective_top_k = top_k if top_k > 0 else _resolve_top_k(8)
    terms = _extract_terms(question, issues)
    glossary_hits = _build_course_concept_hits(question, terms, limit=max(2, min(effective_top_k, 4)))
    lexical_hits = _sort_hits(_collect_hits(terms, track, max(3, min(effective_top_k, 6))))
    semantic_query = " ".join(terms[:10]) or str(question or "").strip()
    semantic_hits = search_kg_semantic(
        semantic_query,
        track=track,
        top_k=max(2, min(effective_top_k, 4)),
        allowed_types=[
            "concept",
            "method",
            "case",
            "task",
            "rule",
            "playbook",
            "hypernode",
            "hyperedge",
            "projectprofile",
            "projectsection",
            "projectchunk",
            "rubricdimension",
        ],
    )
    hits: List[Dict[str, Any]] = []
    seen = set()
    hit_index: Dict[Tuple[str, str, str], int] = {}
    for row in glossary_hits:
        unique = (str(row.get("type", "")).strip(), str(row.get("name", "")).strip(), str(row.get("source_file", "")).strip())
        if unique in seen:
            continue
        seen.add(unique)
        hit_index[unique] = len(hits)
        hits.append(dict(row))
    for row in lexical_hits:
        unique = (str(row.get("type", "")).strip(), str(row.get("name", "")).strip(), str(row.get("source_file", "")).strip())
        if unique in seen:
            continue
        seen.add(unique)
        enriched = dict(row)
        enriched["match_source"] = "lexical"
        enriched["matched_terms"] = _matched_terms(
            " ".join(
                [
                    str(enriched.get("name", "")).strip(),
                    str(enriched.get("source_file", "")).strip(),
                    str(enriched.get("mapping_origin", "")).strip(),
                ]
            ),
            terms,
            limit=4,
        )
        enriched["score"] = round(_safe_float(enriched.get("score", 0.0)), 6)
        hit_index[unique] = len(hits)
        hits.append(enriched)
    for row in semantic_hits:
        unique = (str(row.get("type", "")).strip(), str(row.get("name", "")).strip(), str(row.get("source_file", "")).strip())
        if unique in hit_index:
            existing = hits[hit_index[unique]]
            existing_score = round(_safe_float(existing.get("score", 0.0)), 6)
            semantic_terms = _safe_strings(row.get("matched_terms", []), 4) or _matched_terms(
                " ".join(
                    [
                        str(row.get("name", "")).strip(),
                        str(row.get("summary", "")).strip(),
                        str(row.get("source_file", "")).strip(),
                    ]
                ),
                terms,
                limit=4,
            )
            merged_terms = []
            for term in list(existing.get("matched_terms", [])) + semantic_terms:
                token = str(term or "").strip()
                if token and token not in merged_terms:
                    merged_terms.append(token)
            existing["matched_terms"] = merged_terms[:4]
            semantic_score = round(_safe_float(row.get("score", 0.0)), 6)
            existing["score"] = max(existing_score, semantic_score)
            if semantic_score > existing_score:
                existing["summary"] = str(row.get("summary", "")).strip() or str(existing.get("summary", "")).strip()
            if existing.get("match_source") == "lexical" and semantic_score > 0:
                existing["match_source"] = "hybrid"
            existing["track"] = str(row.get("track", "")).strip() or str(existing.get("track", "")).strip()
            continue
        seen.add(unique)
        enriched = dict(row)
        enriched["match_source"] = "semantic"
        enriched["matched_terms"] = _safe_strings(enriched.get("matched_terms", []), 4) or _matched_terms(
            " ".join(
                [
                    str(enriched.get("name", "")).strip(),
                    str(enriched.get("summary", "")).strip(),
                    str(enriched.get("source_file", "")).strip(),
                ]
            ),
            terms,
            limit=4,
        )
        enriched["score"] = round(_safe_float(enriched.get("score", 0.0)), 6)
        hit_index[unique] = len(hits)
        hits.append(enriched)
    def rank_combined(item: Dict[str, Any]) -> Tuple[int, float, int, str]:
        score = round(_safe_float(item.get("score", 0.0)), 6)
        source = str(item.get("match_source", "")).strip()
        if source == "glossary":
            source_rank = -1
        else:
            source_rank = 0 if source in {"hybrid", "semantic"} and score > 0 else 1
        origin = str(item.get("mapping_origin", "")).strip()
        origin_rank = {
            "system_builtin": 0,
            "submission_runtime": 0,
            "hypergraph_manual": 1,
            "organized_local_text": 2,
            "manual_excel": 3,
            "award_mapping": 4,
        }.get(origin, 5)
        return (source_rank, -score, origin_rank, str(item.get("name", "")))
    hits.sort(key=rank_combined)
    hits = _prioritize_hits_for_question(question, hits)
    hits = hits[:effective_top_k]
    if not hits:
        return {
            "terms": terms,
            "hits": [],
            "prompt_context": "无明确本地知识命中。",
            "markdown_section": "### 本地知识命中\n- 无明确命中，不影响本轮建议。",
        }
    prompt_lines = [
        f"- [{row.get('type')}] {row.get('name')} | source={row.get('source_file') or '-'} | "
        f"origin={row.get('mapping_origin') or '-'} | match={row.get('match_source') or '-'}"
        + (f" | terms={','.join(row.get('matched_terms', [])[:3])}" if isinstance(row.get('matched_terms', []), list) and row.get('matched_terms') else "")
        for row in hits
    ]
    markdown_lines = [
        "### 本地知识命中",
        *[
            f"- [{row.get('type')}] {row.get('name')}（来源：{row.get('source_file') or '-'}；命中：{row.get('match_source') or '-'}"
            + (f"；关键词：{'、'.join(row.get('matched_terms', [])[:3])}" if isinstance(row.get('matched_terms', []), list) and row.get('matched_terms') else "")
            + "）"
            for row in hits
        ],
    ]
    return {
        "terms": terms,
        "hits": hits,
        "prompt_context": "已命中的本地知识：\n" + "\n".join(prompt_lines),
        "markdown_section": "\n".join(markdown_lines),
    }


def append_local_knowledge_section(answer: str, local_knowledge: Dict[str, Any]) -> str:
    text = str(answer or "").strip()
    if not text:
        return text
    section = str((local_knowledge or {}).get("markdown_section", "")).strip()
    if not section:
        return text
    if "### 本地知识命中" in text:
        return text
    return f"{text}\n\n{section}"
