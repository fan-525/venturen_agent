import json
import os
import re
from collections import Counter, defaultdict
from typing import Any, Dict, List, Optional, Tuple

from app.submission_store import SUBMISSION_DB_PATH, SUBMISSIONS_SNAPSHOT_PATH, load_submissions
from eval.rubric_scoring import RULE_DIMENSION_MAP, RubricScorer
from hypergraph.hypergraph_schema import EntrepreneurHyperGraph, HYPEREDGE_SCHEMAS, RULE_META, RULE_TO_NODES

KG_DATA_DIR = "./data/kg_data"
HYPERGRAPH_DATA_DIR = "./data/hypergraph_data"
USER_DIRECTORY_PATH = "./data/users.json"
AWARD_MATERIAL_INDEX_PATH = "./data/corpus/award_materials_index.json"
AWARD_MATERIAL_TEXT_DIR = "./data/corpus/award_materials_text"
REPORT_DIR = "./data/report"
REPORT_PATH = os.path.join(REPORT_DIR, "unified_graph_report.json")
GRAPH_BUILD_VERSION = "evidence-leaf-v2"

DERIVED_NODE_FILES = {
    "hypernode.json",
    "hyperedge.json",
    "rubricdimension.json",
    "projectprofile.json",
    "projectsection.json",
    "projectchunk.json",
    "studentprofile.json",
    "teacherprofile.json",
    "classroom.json",
}
DERIVED_RELATION_FILES = {
    "has_section_relation.json",
    "has_chunk_relation.json",
    "mentions_relation.json",
    "supports_relation.json",
    "evidenced_by_relation.json",
    "has_hypernode_relation.json",
    "has_hyperedge_relation.json",
    "uses_hypernode_relation.json",
    "covers_relation.json",
    "checks_relation.json",
    "impacts_dimension_relation.json",
    "owned_by_relation.json",
    "belongs_to_relation.json",
    "managed_by_relation.json",
    "triggers_relation.json",
}
DERIVED_FILES = DERIVED_NODE_FILES | DERIVED_RELATION_FILES

_CHUNK_SPLIT_RE = re.compile(r"(\[第\d+页\])")
_NORMALIZE_KEY_RE = re.compile(r"[^0-9A-Za-z\u4e00-\u9fff]+")
_TOKEN_RE = re.compile(r"[\u4e00-\u9fffA-Za-z0-9_/\-]{2,40}")
_BUILD_CACHE: Dict[str, Any] = {"signature": "", "report": None}

CASE_MATERIAL_PRIORITY = {"business_plan": 0, "pitch_ppt": 1, "research_report": 2, "case_record": 9}
CASE_MATERIAL_LABELS = {
    "business_plan": "商业计划书",
    "pitch_ppt": "路演PPT",
    "research_report": "调研报告",
    "case_record": "案例记录",
}
LOCAL_CASE_NODE_SECTION_HINTS: Dict[str, List[str]] = {
    "客户细分": ["用户画像", "核心用户", "目标用户", "用户与市场"],
    "用户画像": ["用户画像", "核心用户", "样本结构"],
    "价值主张": ["一句话价值主张", "核心方案", "解决方案", "核心功能"],
    "渠道": ["渠道", "推广", "触达", "合作"],
    "增长路径": ["增长路径", "下一步计划", "阶段成果"],
    "定价策略": ["定价", "收费方式", "怎么收费"],
    "支付意愿": ["付费意愿", "支付意愿", "收入模型"],
    "收入": ["收入模型", "商业模式", "盈利模型", "怎么收费"],
    "市场规模": ["市场规模", "用户与市场", "TAM", "SAM", "SOM"],
    "成本": ["成本结构", "前期成本", "持续成本"],
    "核心假设": ["调研目标", "核心假设", "问题场景"],
    "调研数据": ["证据与进展", "访谈证据", "调研数据", "关键数据", "代表性原话", "样本结构"],
    "数据指标": ["关键数据", "市场规模", "证据与进展", "阶段成果"],
    "结论": ["关键发现", "研究结论", "研究结论的边界", "暂时不能下结论的地方"],
    "竞品对比": ["现有替代方案与竞品", "竞争优势", "现有替代方案"],
    "创新点": ["创新点", "核心方案", "解决方案"],
    "验证方法": ["调研方法", "验证方法", "证据与进展", "试点"],
    "盈利模型": ["收入模型", "商业模式"],
    "里程碑": ["阶段成果", "下一步计划", "里程碑"],
    "关键资源": ["团队与分工", "证据与进展", "核心方案"],
    "团队分工": ["团队与分工"],
    "合规伦理": ["合规伦理", "风险与短板"],
    "授权边界": ["授权边界"],
    "服务机制": ["解决方案", "核心方案", "服务流程"],
    "供应链": ["核心方案", "成本结构"],
    "备选方案": ["风险与短板", "现有替代方案与竞品"],
    "现金流": ["收入模型", "成本结构"],
    "样本设计": ["样本结构", "调研方法"],
    "证据附件": ["证据与进展", "访谈证据", "关键数据"],
    "痛点陈述": ["问题场景", "痛点与场景"],
}
LOCAL_CASE_NODE_BODY_HINTS: Dict[str, List[str]] = {
    "客户细分": ["目标用户", "核心用户", "使用者", "付费方", "客户群体"],
    "用户画像": ["用户画像", "典型用户", "谁会用", "谁来用", "谁最痛"],
    "价值主张": ["价值主张", "一句话价值", "核心价值", "解决什么问题", "带来什么收益"],
    "渠道": ["渠道", "获客", "触达", "推广", "合作入口"],
    "增长路径": ["增长路径", "推广节奏", "区域扩张", "试点复制", "增长策略"],
    "定价策略": ["定价", "收费方式", "客单价", "会员费", "单次收费"],
    "支付意愿": ["支付意愿", "愿意付费", "愿付价格", "付费接受度"],
    "收入": ["收入", "营收", "变现", "收费", "盈利来源"],
    "市场规模": ["市场规模", "TAM", "SAM", "SOM", "可服务市场"],
    "成本": ["成本", "投入", "采购成本", "运营成本", "研发成本"],
    "核心假设": ["核心假设", "关键假设", "前提判断"],
    "调研数据": ["访谈", "问卷", "样本", "调研数据", "实地走访"],
    "数据指标": ["关键数据", "指标", "准确率", "转化率", "覆盖率"],
    "结论": ["结论", "关键发现", "研究发现", "验证结果"],
    "竞品对比": ["竞品", "替代方案", "对比", "差异化", "竞争优势"],
    "创新点": ["创新点", "创新", "首创", "独特优势", "差异化"],
    "验证方法": ["验证方法", "测试", "试点", "实验", "A/B"],
    "盈利模型": ["盈利模型", "盈利方式", "回本", "收益结构"],
    "里程碑": ["里程碑", "阶段目标", "时间计划", "交付节点"],
    "关键资源": ["关键资源", "核心资源", "合作资源", "资源禀赋"],
    "团队分工": ["团队分工", "职责", "岗位分工", "团队组成"],
    "合规伦理": ["合规", "伦理", "资质", "安全规范", "隐私保护"],
    "授权边界": ["授权", "使用协议", "边界", "版权", "数据权限"],
    "服务机制": ["服务机制", "售后", "维护", "服务流程", "交付流程"],
    "供应链": ["供应链", "供应商", "原材料", "外包", "配套厂商"],
    "备选方案": ["备选方案", "应急预案", "替代资源", "备用供应商"],
    "现金流": ["现金流", "回款", "资金缺口", "收支节奏"],
    "样本设计": ["样本设计", "样本量", "对照组", "抽样"],
    "证据附件": ["附件", "证明材料", "佐证", "报告", "意向书"],
    "痛点陈述": ["痛点", "问题场景", "核心问题", "使用阻碍"],
}
LOCAL_CASE_THEME_LABELS: Dict[str, str] = {
    "客户细分": "用户与场景",
    "用户画像": "用户与场景",
    "痛点陈述": "用户与场景",
    "价值主张": "用户与场景",
    "市场规模": "市场与增长",
    "渠道": "市场与增长",
    "增长路径": "市场与增长",
    "竞品对比": "市场与增长",
    "支付意愿": "市场与增长",
    "定价策略": "商业与财务",
    "收入": "商业与财务",
    "成本": "商业与财务",
    "盈利模型": "商业与财务",
    "现金流": "商业与财务",
    "核心假设": "验证与证据",
    "调研数据": "验证与证据",
    "数据指标": "验证与证据",
    "结论": "验证与证据",
    "验证方法": "验证与证据",
    "样本设计": "验证与证据",
    "证据附件": "验证与证据",
    "里程碑": "执行与交付",
    "关键资源": "执行与交付",
    "团队分工": "执行与交付",
    "服务机制": "执行与交付",
    "供应链": "执行与交付",
    "备选方案": "执行与交付",
    "创新点": "创新方案",
    "合规伦理": "合规边界",
    "授权边界": "合规边界",
}


def _safe_text(value: Any) -> str:
    return str(value or "").strip()


def _short_text(value: Any, limit: int = 160) -> str:
    text = re.sub(r"\s+", " ", _safe_text(value))
    if len(text) <= limit:
        return text
    return text[: max(0, limit - 1)].rstrip() + "…"


def _normalize_key(value: Any) -> str:
    return _NORMALIZE_KEY_RE.sub("", _safe_text(value)).lower()


def _normalize_source_path(value: Any) -> str:
    text = _safe_text(value).replace("\\", "/")
    text = re.sub(r"\s*/\s*", "/", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip().lower()


def _source_aliases(value: Any) -> List[str]:
    text = _normalize_source_path(value)
    if not text:
        return []
    base = os.path.basename(text)
    stem = os.path.splitext(base)[0]
    rows = [text, base, stem]
    deduped: List[str] = []
    for item in rows:
        token = _normalize_key(item)
        if token and token not in deduped:
            deduped.append(token)
    return deduped


def _normalize_edge_key(value: Any) -> str:
    return re.sub(r"[\s\-_/]+", "", _safe_text(value)).lower()


def _read_json(path: str, fallback: Any) -> Any:
    if not os.path.exists(path):
        return fallback
    try:
        with open(path, "r", encoding="utf-8") as file:
            return json.load(file)
    except Exception:
        return fallback


def _load_json_list(path: str) -> List[Dict[str, Any]]:
    data = _read_json(path, [])
    return data if isinstance(data, list) else []


def _safe_load_submissions() -> List[Dict[str, Any]]:
    try:
        rows = load_submissions()
        return [item for item in rows if isinstance(item, dict)]
    except Exception:
        snapshot = _read_json(SUBMISSIONS_SNAPSHOT_PATH, [])
        if isinstance(snapshot, list):
            return [item for item in snapshot if isinstance(item, dict)]
        if isinstance(snapshot, dict):
            rows = snapshot.get("submissions") or snapshot.get("rows") or []
            return [item for item in rows if isinstance(item, dict)]
        return []


def _load_json_dict(path: str) -> Dict[str, Any]:
    data = _read_json(path, {})
    return data if isinstance(data, dict) else {}


def _file_signature(path: str) -> str:
    if not os.path.exists(path):
        return f"{path}:missing"
    try:
        return f"{path}:{int(os.path.getmtime(path))}:{int(os.path.getsize(path))}"
    except Exception:
        return f"{path}:error"


def _source_signature() -> str:
    parts: List[str] = [f"builder:{GRAPH_BUILD_VERSION}"]
    if os.path.exists(KG_DATA_DIR):
        for name in sorted(os.listdir(KG_DATA_DIR)):
            if not name.endswith(".json") or name in DERIVED_FILES:
                continue
            parts.append(_file_signature(os.path.join(KG_DATA_DIR, name)))
    for name in ("hyper_nodes.json", "hyper_edges.json", "rules.json"):
        parts.append(_file_signature(os.path.join(HYPERGRAPH_DATA_DIR, name)))
    parts.append(_file_signature(AWARD_MATERIAL_INDEX_PATH))
    if os.path.exists(AWARD_MATERIAL_TEXT_DIR):
        for root, _dirs, files in os.walk(AWARD_MATERIAL_TEXT_DIR):
            for name in sorted(files):
                if not name.endswith((".txt", ".json")):
                    continue
                parts.append(_file_signature(os.path.join(root, name)))
    for path in (USER_DIRECTORY_PATH, SUBMISSIONS_SNAPSHOT_PATH, SUBMISSION_DB_PATH):
        parts.append(_file_signature(path))
    return "|".join(parts)


def _write_json_if_changed(path: str, payload: Any) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    next_text = json.dumps(payload, ensure_ascii=False, indent=2)
    current_text = ""
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as file:
                current_text = file.read()
        except Exception:
            current_text = ""
    if current_text == next_text:
        return
    try:
        with open(path, "w", encoding="utf-8") as file:
            file.write(next_text)
    except PermissionError:
        return


def _load_base_nodes() -> Dict[str, List[Dict[str, Any]]]:
    buckets: Dict[str, List[Dict[str, Any]]] = {}
    if not os.path.exists(KG_DATA_DIR):
        return buckets
    for name in os.listdir(KG_DATA_DIR):
        if not name.endswith(".json") or name in DERIVED_FILES or name.endswith("_relation.json"):
            continue
        rows = _load_json_list(os.path.join(KG_DATA_DIR, name))
        buckets[name[:-5]] = [item for item in rows if isinstance(item, dict)]
    return buckets


def _node_type_label(node_type: str) -> str:
    mapping = {
        "artifact": "Artifact",
        "case": "Case",
        "case_template": "CaseTemplate",
        "classroom": "Classroom",
        "concept": "Concept",
        "hyperedge": "Hyperedge",
        "hypernode": "Hypernode",
        "method": "Method",
        "metric": "Metric",
        "mistake": "Mistake",
        "playbook": "Playbook",
        "project": "Project",
        "projectchunk": "ProjectChunk",
        "projectprofile": "ProjectProfile",
        "projectsection": "ProjectSection",
        "rubricdimension": "RubricDimension",
        "rule": "Rule",
        "studentprofile": "StudentProfile",
        "task": "Task",
        "teacherprofile": "TeacherProfile",
    }
    key = _safe_text(node_type).lower()
    return mapping.get(key, _safe_text(node_type).title() or "Unknown")


def _add_node(bucket: Dict[str, Dict[str, Any]], row: Dict[str, Any]) -> None:
    name = _safe_text(row.get("name"))
    if not name:
        return
    existing = bucket.get(name)
    if not existing:
        bucket[name] = dict(row)
        return
    for key, value in row.items():
        if key not in existing or not _safe_text(existing.get(key)):
            existing[key] = value


def _add_relation(bucket: List[Dict[str, Any]], seen: set, row: Dict[str, Any]) -> None:
    source = _safe_text(row.get("source"))
    target = _safe_text(row.get("target"))
    relation_type = _safe_text(row.get("relation_type"))
    source_type = _safe_text(row.get("source_type"))
    target_type = _safe_text(row.get("target_type"))
    if not source or not target or not relation_type or not source_type or not target_type:
        return
    unique = (source_type, source, relation_type, target_type, target)
    if unique in seen:
        return
    seen.add(unique)
    bucket.append(dict(row))


def _coerce_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    token = _safe_text(value).lower()
    return token in {"1", "true", "yes", "y", "是"}


def _split_multi_value(value: Any) -> List[str]:
    rows: List[str] = []
    for item in re.split(r"[、,，;/；|]+", _safe_text(value)):
        token = _safe_text(item)
        if token and token not in rows:
            rows.append(token)
    return rows


def _canonical_edge_type(value: Any) -> str:
    key = _normalize_edge_key(value)
    for schema in HYPEREDGE_SCHEMAS:
        if _normalize_edge_key(schema.edge_type) == key:
            return schema.edge_type
    return _safe_text(value)


def _extract_page_no(label: str) -> int:
    match = re.search(r"\[第(\d{1,4})页\]", _safe_text(label))
    return int(match.group(1)) if match else 0


def _clean_block_text(text: Any) -> str:
    return re.sub(r"\s+", " ", _safe_text(text)).strip()


def _split_into_sentences(text: str) -> List[str]:
    raw = _clean_block_text(text)
    if not raw:
        return []
    parts = [
        item.strip()
        for item in re.split(r"(?<=[。！？；.!?;])\s+|(?<=\))\s+|(?<=\])\s+", raw)
        if item.strip()
    ]
    return parts or [raw]


def _window_sentences(sentences: List[str], *, chunk_size: int, overlap: int) -> List[str]:
    if not sentences:
        return []
    rows: List[str] = []
    current: List[str] = []
    current_len = 0
    for sentence in sentences:
        size = len(sentence)
        if current and current_len + size + 1 > chunk_size:
            rows.append(" ".join(current).strip())
            overlap_chars = 0
            overlap_rows: List[str] = []
            for previous in reversed(current):
                overlap_rows.insert(0, previous)
                overlap_chars += len(previous) + 1
                if overlap_chars >= overlap:
                    break
            current = overlap_rows[:]
            current_len = sum(len(item) + 1 for item in current)
        current.append(sentence)
        current_len += size + 1
    if current:
        rows.append(" ".join(current).strip())
    return [item for item in rows if len(item) >= 30]


def _split_long_text(text: str, *, chunk_size: int = 900, overlap: int = 220) -> List[str]:
    raw = _clean_block_text(text)
    if not raw:
        return []
    if len(raw) <= chunk_size:
        return [raw]
    paragraphs = [item.strip() for item in re.split(r"(?:\n\s*\n+|(?<=[。！？；.!?;]))\s+", str(text or "")) if item.strip()]
    if not paragraphs:
        paragraphs = [raw]
    rows: List[str] = []
    current: List[str] = []
    current_len = 0
    for paragraph in paragraphs:
        cleaned = _clean_block_text(paragraph)
        if not cleaned:
            continue
        if len(cleaned) > chunk_size:
            if current:
                rows.append(" ".join(current).strip())
                current = []
                current_len = 0
            rows.extend(_window_sentences(_split_into_sentences(cleaned), chunk_size=chunk_size, overlap=overlap))
            continue
        if current and current_len + len(cleaned) + 1 > chunk_size:
            rows.append(" ".join(current).strip())
            tail = " ".join(current)[-overlap:].strip()
            current = [tail] if tail else []
            current_len = len(tail)
        current.append(cleaned)
        current_len += len(cleaned) + 1
    if current:
        rows.append(" ".join(current).strip())
    return [item for item in rows if len(item) >= 30]


def _parse_project_blocks(content: str) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    if "[第" in content and "页]" in content:
        parts = _CHUNK_SPLIT_RE.split(content)
        current_label = "正文"
        current_body: List[str] = []
        for part in parts:
            token = _safe_text(part)
            if not token:
                continue
            if re.fullmatch(r"\[第\d+页\]", token):
                if current_body:
                    text = "\n".join(current_body).strip()
                    if text:
                        rows.append({"label": current_label, "page": _extract_page_no(current_label), "text": text})
                    current_body = []
                current_label = token
                continue
            current_body.append(token)
        if current_body:
            text = "\n".join(current_body).strip()
            if text:
                rows.append({"label": current_label, "page": _extract_page_no(current_label), "text": text})
    else:
        parts = [item.strip() for item in re.split(r"\n\s*\n+", content) if item.strip()]
        if not parts:
            parts = [content]
        for idx, part in enumerate(parts, start=1):
            rows.append({"label": f"片段{idx}", "page": 0, "text": part})
    return rows


def _rule_name_map(base_rules: List[Dict[str, Any]]) -> Dict[str, str]:
    rows: Dict[str, str] = {}
    for item in base_rules:
        if not isinstance(item, dict):
            continue
        rule_id = _safe_text(item.get("rule_id")).upper()
        if not rule_id:
            continue
        candidates = [
            _safe_text(item.get("name")),
            _safe_text(item.get("description")),
            _safe_text((RULE_META.get(rule_id) or {}).get("name")),
        ]
        best = ""
        for candidate in candidates:
            if not candidate:
                continue
            if candidate.upper() == rule_id and best:
                continue
            if len(candidate) > len(best):
                best = candidate
        rows[rule_id] = best or rule_id
    for rule_id, meta in RULE_META.items():
        rows.setdefault(rule_id, _safe_text(meta.get("name")) or rule_id)
    return rows


def _build_anchor_indexes(base_nodes: Dict[str, List[Dict[str, Any]]]) -> Tuple[Dict[str, List[Dict[str, Any]]], Dict[str, List[Dict[str, Any]]]]:
    source_index: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    name_index: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for node_type in ("project", "case"):
        for item in base_nodes.get(node_type, []):
            if not isinstance(item, dict):
                continue
            name = _safe_text(item.get("name"))
            if not name:
                continue
            anchor = {
                "name": name,
                "type": _node_type_label(node_type),
                "track": _safe_text(item.get("track")) or "所有赛道",
                "source_file": _safe_text(item.get("source_file")),
            }
            for alias in _source_aliases(item.get("source_file")):
                source_index[alias].append(anchor)
            name_index[_normalize_key(name)].append(anchor)
    return source_index, name_index


def _resolve_existing_anchor(
    source_file: Any,
    source_index: Dict[str, List[Dict[str, Any]]],
) -> Optional[Dict[str, Any]]:
    for alias in _source_aliases(source_file):
        candidates = source_index.get(alias, [])
        if candidates:
            ranked = sorted(candidates, key=lambda item: (0 if item.get("type") == "Project" else 1, item.get("name", "")))
            return dict(ranked[0])
    normalized = _normalize_key(os.path.splitext(os.path.basename(_normalize_source_path(source_file)))[0])
    if not normalized:
        return None
    for alias, candidates in source_index.items():
        if normalized and normalized in alias and candidates:
            ranked = sorted(candidates, key=lambda item: (0 if item.get("type") == "Project" else 1, item.get("name", "")))
            return dict(ranked[0])
    return None


def _fallback_anchor_name(source_file: Any) -> str:
    raw = _safe_text(source_file).replace("\\", "/")
    base = os.path.basename(raw)
    stem = os.path.splitext(base)[0]
    return stem or raw or "未命名项目"


def _all_hypernode_labels() -> List[str]:
    return sorted({node for schema in HYPEREDGE_SCHEMAS for node in schema.nodes})


def _material_type_from_source(source_file: Any) -> str:
    stem = os.path.splitext(os.path.basename(_normalize_source_path(source_file)))[0]
    if stem in CASE_MATERIAL_PRIORITY:
        return stem
    if "business" in stem or stem == "bp":
        return "business_plan"
    if "pitch" in stem or "ppt" in stem:
        return "pitch_ppt"
    if "research" in stem or "report" in stem:
        return "research_report"
    return "case_record"


def _split_text_values(value: Any) -> List[str]:
    if isinstance(value, list):
        rows = [_safe_text(item) for item in value if _safe_text(item)]
        deduped: List[str] = []
        seen: set = set()
        for item in rows:
            token = _normalize_key(item)
            if not token or token in seen:
                continue
            seen.add(token)
            deduped.append(item)
        return deduped
    text = _safe_text(value)
    if not text:
        return []
    rows = [_safe_text(item) for item in re.split(r"[、,，;/；|]+", text) if _safe_text(item)]
    deduped: List[str] = []
    seen: set = set()
    for item in rows:
        token = _normalize_key(item)
        if not token or token in seen:
            continue
        seen.add(token)
        deduped.append(item)
    return deduped


def _unique_texts(values: List[Any], limit: int = 32) -> List[str]:
    rows: List[str] = []
    seen: set = set()
    for item in values:
        value = _safe_text(item)
        token = _normalize_key(value)
        if not token or token in seen:
            continue
        seen.add(token)
        rows.append(value)
        if len(rows) >= limit:
            break
    return rows


def _derive_case_category(source_file: Any) -> str:
    normalized = _normalize_source_path(source_file)
    head = normalized.split("/", 1)[0].strip() if normalized else ""
    for value in ("世纪杯", "互联网+", "创新创业", "挑战杯"):
        if head == value.lower() or value.lower() in head:
            return value
    return "其他案例"


def _theme_from_semantic_label(label: Any) -> str:
    return LOCAL_CASE_THEME_LABELS.get(_safe_text(label), "案例总览")


def _read_text_file(path: Any) -> str:
    raw = _safe_text(path)
    if not raw:
        return ""
    resolved = raw if os.path.isabs(raw) else os.path.abspath(raw)
    if not os.path.exists(resolved):
        return ""
    try:
        with open(resolved, "r", encoding="utf-8", errors="ignore") as file:
            return file.read()
    except Exception:
        return ""


def _parse_case_material_sections(content: Any) -> List[Tuple[str, str]]:
    lines = [line.rstrip() for line in str(content or "").splitlines()]
    rows: List[Tuple[str, str]] = []
    idx = 0
    while idx < len(lines):
        line = lines[idx].strip()
        if line not in {"[章节]", "[页面]"}:
            idx += 1
            continue
        idx += 1
        while idx < len(lines) and not lines[idx].strip():
            idx += 1
        if idx >= len(lines):
            break
        title = _safe_text(lines[idx])
        idx += 1
        body_lines: List[str] = []
        while idx < len(lines):
            current = lines[idx].strip()
            if current.startswith("[") and current.endswith("]"):
                break
            body_lines.append(lines[idx])
            idx += 1
        body = _clean_block_text("\n".join(body_lines))
        if title and body:
            rows.append((title, body))
    return rows


def _build_case_material_index() -> Dict[str, Dict[str, Any]]:
    index: Dict[str, Dict[str, Any]] = {}
    for item in _load_json_list(AWARD_MATERIAL_INDEX_PATH):
        if not isinstance(item, dict):
            continue
        source_file = _normalize_source_path(item.get("source_file"))
        if not source_file:
            continue
        index[source_file] = dict(item)
    return index


def _resolve_case_material_entries(case_row: Dict[str, Any], material_index: Dict[str, Dict[str, Any]]) -> List[Dict[str, Any]]:
    source_files: List[str] = []
    seen_sources: set = set()
    primary_source = _safe_text(case_row.get("source_file"))
    if primary_source:
        source_files.append(primary_source)
        seen_sources.add(_normalize_source_path(primary_source))
    for item in case_row.get("local_source_files", []) if isinstance(case_row.get("local_source_files", []), list) else []:
        source_file = _safe_text(item)
        normalized = _normalize_source_path(source_file)
        if not source_file or normalized in seen_sources:
            continue
        seen_sources.add(normalized)
        source_files.append(source_file)

    rows: List[Dict[str, Any]] = []
    for source_file in source_files:
        meta = material_index.get(_normalize_source_path(source_file), {})
        material_type = _safe_text(meta.get("material_type")) or _material_type_from_source(source_file)
        text = _read_text_file(meta.get("source_text_path"))
        rows.append(
            {
                "material_type": material_type,
                "material_label": CASE_MATERIAL_LABELS.get(material_type, material_type or "案例材料"),
                "source_file": source_file,
                "text": text,
                "sections": _parse_case_material_sections(text),
                "competition": _safe_text(meta.get("competition")) or _derive_case_category(source_file),
                "concepts": _split_text_values(meta.get("concepts")),
                "keywords": _split_text_values(meta.get("keywords")),
                "chapter_tags": _split_text_values(meta.get("chapter_tags")),
                "scene_tags": _split_text_values(meta.get("scene_tags")),
                "evidence_tags": _split_text_values(meta.get("evidence_tags")),
            }
        )

    rows = [row for row in rows if row.get("text") or row.get("sections")]
    if rows:
        rows.sort(key=lambda item: CASE_MATERIAL_PRIORITY.get(_safe_text(item.get("material_type")), 9))
        return rows

    fallback_sections: List[Tuple[str, str]] = []
    summary = _safe_text(case_row.get("summary"))
    detail = _safe_text(case_row.get("detail"))
    if summary:
        fallback_sections.append(("案例摘要", summary))
    if detail and _normalize_key(detail) != _normalize_key(summary):
        fallback_sections.append(("案例正文", detail))
    if not fallback_sections and detail:
        fallback_sections.append(("案例正文", detail))
    if not fallback_sections:
        return []
    return [
        {
            "material_type": "case_record",
            "material_label": CASE_MATERIAL_LABELS["case_record"],
            "source_file": primary_source,
            "text": "\n\n".join([body for _title, body in fallback_sections]),
            "sections": fallback_sections,
        }
    ]


def _select_case_section_excerpt(
    sections_by_material: Dict[str, List[Tuple[str, str]]],
    title_keywords: List[str],
    limit: int = 180,
) -> str:
    for material in ("business_plan", "pitch_ppt", "research_report", "case_record"):
        for title, body in sections_by_material.get(material, []):
            if any(keyword in title for keyword in title_keywords):
                return _short_text(body, limit)
    return ""


def _select_case_body_excerpt(
    sections_by_material: Dict[str, List[Tuple[str, str]]],
    body_keywords: List[str],
    limit: int = 180,
) -> str:
    for material in ("business_plan", "pitch_ppt", "research_report", "case_record"):
        for _title, body in sections_by_material.get(material, []):
            if any(keyword in body for keyword in body_keywords):
                sentences = _split_into_sentences(body)
                hit = next((item for item in sentences if any(keyword in item for keyword in body_keywords)), body)
                return _short_text(hit, limit)
    return ""


def _extract_numbered_excerpt(text: Any, limit: int = 180) -> str:
    cleaned = _clean_block_text(text)
    match = re.search(r"([^。；]{0,90}\d+[^。；]{0,90})", cleaned)
    if match:
        return _short_text(match.group(1), limit)
    return _short_text(cleaned, limit)


def _derive_local_case_node_values(
    case_row: Dict[str, Any],
    material_entries: List[Dict[str, Any]],
    extractor: EntrepreneurHyperGraph,
) -> Dict[str, str]:
    sections_by_material: Dict[str, List[Tuple[str, str]]] = defaultdict(list)
    combined_parts: List[str] = []
    metadata_terms: Dict[str, List[str]] = defaultdict(list)
    for entry in material_entries:
        material_type = _safe_text(entry.get("material_type")) or "case_record"
        sections = entry.get("sections", [])
        if isinstance(sections, list):
            for item in sections:
                if isinstance(item, tuple) and len(item) == 2:
                    sections_by_material[material_type].append((_safe_text(item[0]), _clean_block_text(item[1])))
        text = _safe_text(entry.get("text"))
        if text:
            combined_parts.append(text)
        for field in ("concepts", "keywords", "chapter_tags", "scene_tags", "evidence_tags"):
            for token in _split_text_values(entry.get(field)):
                if token not in metadata_terms[field]:
                    metadata_terms[field].append(token)

    summary = _safe_text(case_row.get("summary"))
    detail = _safe_text(case_row.get("detail"))
    combined_text = "\n\n".join([part for part in combined_parts if part]) or detail or summary
    values: Dict[str, str] = {}

    raw_hyper_nodes = case_row.get("hyper_nodes", {})
    if isinstance(raw_hyper_nodes, dict):
        for key, value in raw_hyper_nodes.items():
            name = _safe_text(key)
            text = _clean_block_text(value)
            if name and text:
                values[name] = text

    for node_name in _all_hypernode_labels():
        if values.get(node_name):
            continue
        hint_text = _select_case_section_excerpt(sections_by_material, LOCAL_CASE_NODE_SECTION_HINTS.get(node_name, []))
        if hint_text:
            values[node_name] = hint_text
            continue
        body_hint = _select_case_body_excerpt(sections_by_material, LOCAL_CASE_NODE_BODY_HINTS.get(node_name, []), 180)
        if body_hint:
            values[node_name] = body_hint

    keyword_values = extractor._keyword_extract(combined_text[:12000]) if combined_text else {}
    for key, value in keyword_values.items():
        if _safe_text(value) and not values.get(key):
            values[key] = _clean_block_text(value)

    concept_text = "、".join(_split_text_values(case_row.get("concepts"))[:10] + metadata_terms.get("concepts", [])[:10])
    evidence_text = "、".join(metadata_terms.get("evidence_tags", [])[:8])
    scene_text = "、".join(metadata_terms.get("scene_tags", [])[:8])
    chapter_text = "、".join(metadata_terms.get("chapter_tags", [])[:8])

    if not values.get("客户细分") and values.get("用户画像"):
        values["客户细分"] = _short_text(values["用户画像"], 80)
    if not values.get("客户细分") and scene_text:
        values["客户细分"] = _short_text(scene_text, 80)
    if not values.get("价值主张") and summary:
        values["价值主张"] = _short_text(summary, 120)
    if not values.get("创新点") and concept_text:
        values["创新点"] = _short_text(concept_text, 150)
    if not values.get("痛点陈述"):
        values["痛点陈述"] = _select_case_section_excerpt(sections_by_material, ["问题场景", "痛点与场景"], 140) or _short_text(summary, 140)
    if not values.get("数据指标"):
        metric_text = _select_case_section_excerpt(sections_by_material, ["关键数据", "市场规模", "证据与进展"], 160) or combined_text
        values["数据指标"] = _extract_numbered_excerpt(metric_text, 160) if metric_text else ""
    if not values.get("调研数据"):
        values["调研数据"] = _select_case_section_excerpt(sections_by_material, ["访谈证据", "证据与进展", "样本结构", "调研方法"], 160)
    if not values.get("调研数据") and evidence_text:
        values["调研数据"] = _short_text(evidence_text, 150)
    if not values.get("结论") and summary:
        values["结论"] = _short_text(summary, 140)
    if not values.get("盈利模型") and values.get("收入"):
        values["盈利模型"] = _short_text(values["收入"], 140)
    if not values.get("里程碑"):
        values["里程碑"] = _select_case_section_excerpt(sections_by_material, ["阶段成果", "下一步计划", "里程碑"], 160)
    if not values.get("关键资源") and values.get("团队分工"):
        values["关键资源"] = _short_text(values["团队分工"], 120)
    if not values.get("样本设计"):
        values["样本设计"] = _select_case_section_excerpt(sections_by_material, ["样本结构", "调研方法"], 150)
    if not values.get("证据附件") and values.get("调研数据"):
        values["证据附件"] = _short_text(values["调研数据"], 150)
    if not values.get("渠道"):
        values["渠道"] = _select_case_section_excerpt(sections_by_material, ["用户与市场", "现有替代方案与竞品", "渠道"], 140)
    if not values.get("服务机制"):
        values["服务机制"] = _select_case_section_excerpt(sections_by_material, ["解决方案", "核心方案", "服务流程"], 150)
    if not values.get("服务机制") and chapter_text:
        values["服务机制"] = _short_text(chapter_text, 120)
    if not values.get("现金流") and values.get("收入") and values.get("成本"):
        values["现金流"] = _short_text(f"收入：{values['收入']}；成本：{values['成本']}", 160)
    return {name: _clean_block_text(value) for name, value in values.items() if _clean_block_text(value)}


def _locate_local_case_node_basis(
    material_entries: List[Dict[str, Any]],
    label: str,
    node_value: Any,
) -> Dict[str, str]:
    best: Dict[str, str] = {}
    best_score = -1
    value_text = _clean_block_text(node_value)
    value_hint = value_text[:24]
    value_norm = _normalize_key(value_hint)
    title_hints = LOCAL_CASE_NODE_SECTION_HINTS.get(label, [])
    body_hints = LOCAL_CASE_NODE_BODY_HINTS.get(label, [])

    for entry in material_entries:
        if not isinstance(entry, dict):
            continue
        material_type = _safe_text(entry.get("material_type")) or "case_record"
        material_label = _safe_text(entry.get("material_label")) or CASE_MATERIAL_LABELS.get(material_type, "案例材料")
        sections = entry.get("sections", [])
        if not isinstance(sections, list) or not sections:
            text = _safe_text(entry.get("text"))
            sections = [("案例正文", text)] if text else []
        for raw_title, raw_body in sections:
            section_title = _safe_text(raw_title) or "正文"
            section_text = _clean_block_text(raw_body)
            if not section_text:
                continue
            title_norm = _normalize_key(section_title)
            body_norm = _normalize_key(section_text)
            score = 0
            matched_term = ""
            for hint in title_hints:
                hint_text = _safe_text(hint)
                if not hint_text:
                    continue
                if hint_text in section_title:
                    score += 6
                    matched_term = matched_term or hint_text
            if label and label in section_title:
                score += 5
                matched_term = matched_term or label
            if value_text and value_text[:12] in section_text:
                score += 8
                matched_term = matched_term or value_text[:12]
            elif value_norm and value_norm in body_norm:
                score += 7
                matched_term = matched_term or value_hint
            if label and label in section_text:
                score += 4
                matched_term = matched_term or label
            for hint in body_hints:
                hint_text = _safe_text(hint)
                if not hint_text:
                    continue
                if hint_text in section_text:
                    score += 2
                    matched_term = matched_term or hint_text
            if title_norm and title_norm in body_norm:
                score += 1
            score += max(0, 4 - CASE_MATERIAL_PRIORITY.get(material_type, 9))
            if score <= best_score:
                continue
            best_score = score
            best = {
                "material_type": material_type,
                "material_label": material_label,
                "section_label": section_title,
                "evidence_anchor": _mention_excerpt(section_text, matched_term or value_hint or label, 120),
            }

    if best:
        return best
    fallback_entry = next((entry for entry in material_entries if isinstance(entry, dict)), {})
    fallback_text = _clean_block_text(fallback_entry.get("text") or value_text)
    if not fallback_text:
        return {}
    material_type = _safe_text(fallback_entry.get("material_type")) or "case_record"
    return {
        "material_type": material_type,
        "material_label": _safe_text(fallback_entry.get("material_label")) or CASE_MATERIAL_LABELS.get(material_type, "案例材料"),
        "section_label": "案例正文",
        "evidence_anchor": _short_text(fallback_text, 120),
    }


def _derive_local_case_rule_rows(case_row: Dict[str, Any], node_values: Dict[str, str]) -> List[Dict[str, Any]]:
    explicit_hits: Dict[str, Dict[str, Any]] = {}
    for item in case_row.get("hit_rules", []) if isinstance(case_row.get("hit_rules", []), list) else []:
        if not isinstance(item, dict):
            continue
        rule_id = _safe_text(item.get("rule_id")).upper()
        if rule_id:
            explicit_hits[rule_id] = dict(item)
    for item in case_row.get("hit_rule_ids", []) if isinstance(case_row.get("hit_rule_ids", []), list) else []:
        rule_id = _safe_text(item).upper()
        if rule_id and rule_id not in explicit_hits:
            explicit_hits[rule_id] = {"rule_id": rule_id, "hit": True}

    rows: List[Dict[str, Any]] = []
    for rule_id, meta in RULE_META.items():
        required_nodes = RULE_TO_NODES.get(rule_id, [])
        missing_nodes = [node for node in required_nodes if not _safe_text(node_values.get(node))]
        evidence_nodes = [_short_text(node_values.get(node), 80) for node in required_nodes if _safe_text(node_values.get(node))]
        row = {
            "rule_id": rule_id,
            "rule_name": _safe_text(meta.get("name")) or rule_id,
            "severity": _safe_text(meta.get("severity")),
            "hit": bool(missing_nodes),
            "reason": f"缺失节点：{'、'.join(missing_nodes)}" if missing_nodes else "",
            "evidence": "；".join(evidence_nodes[:2]) if evidence_nodes else "",
        }
        explicit = explicit_hits.get(rule_id, {})
        if explicit:
            row["hit"] = _coerce_bool(explicit.get("hit")) if "hit" in explicit else True
            row["rule_name"] = _safe_text(explicit.get("rule_name")) or row["rule_name"]
            row["severity"] = _safe_text(explicit.get("severity")) or row["severity"]
            row["reason"] = _safe_text(explicit.get("reason")) or row["reason"]
            row["evidence"] = _safe_text(explicit.get("evidence")) or row["evidence"]
        if row["hit"]:
            rows.append(row)
    return rows


def _display_person_name(user: Dict[str, Any]) -> str:
    user_id = _safe_text(user.get("user_id") or user.get("student_id"))
    user_name = _safe_text(user.get("user_name") or user.get("name"))
    if user_name and user_id and user_name != user_id:
        return f"{user_name}（{user_id}）"
    return user_name or user_id


def _build_actor_graph(
    users: Dict[str, Any],
    latest_submissions: List[Dict[str, Any]],
) -> Dict[str, Any]:
    student_nodes: Dict[str, Dict[str, Any]] = {}
    teacher_nodes: Dict[str, Dict[str, Any]] = {}
    classroom_nodes: Dict[str, Dict[str, Any]] = {}
    belongs_to_rows: List[Dict[str, Any]] = []
    managed_by_rows: List[Dict[str, Any]] = []
    relation_seen: set = set()

    classroom_students: Dict[str, set] = defaultdict(set)
    teacher_class_pairs: set = set()

    for raw_user in users.values() if isinstance(users, dict) else []:
        if not isinstance(raw_user, dict):
            continue
        role = _safe_text(raw_user.get("role")).lower()
        display_name = _display_person_name(raw_user)
        if not display_name:
            continue
        class_name = _safe_text(raw_user.get("class_name"))
        if role == "student":
            student_nodes[display_name] = {
                "name": display_name,
                "user_id": _safe_text(raw_user.get("user_id") or raw_user.get("student_id")),
                "user_name": _safe_text(raw_user.get("user_name")),
                "student_id": _safe_text(raw_user.get("student_id") or raw_user.get("user_id")),
                "class_name": class_name,
                "track": "所有赛道",
                "summary": f"学生用户：{_safe_text(raw_user.get('user_name')) or display_name}",
                "mapping_origin": "user_directory",
                "source_file": USER_DIRECTORY_PATH,
            }
            if class_name:
                classroom_students[class_name].add(display_name)
                _add_relation(
                    belongs_to_rows,
                    relation_seen,
                    {
                        "source_type": "StudentProfile",
                        "source": display_name,
                        "target_type": "Classroom",
                        "target": class_name,
                        "relation_type": "BELONGS_TO",
                        "mapping_origin": "user_directory",
                        "source_file": USER_DIRECTORY_PATH,
                    },
                )
        elif role == "teacher":
            teacher_nodes[display_name] = {
                "name": display_name,
                "user_id": _safe_text(raw_user.get("user_id")),
                "user_name": _safe_text(raw_user.get("user_name")),
                "managed_classes": _split_multi_value(",".join([_safe_text(item) for item in raw_user.get("managed_classes", []) if _safe_text(item)])),
                "track": "所有赛道",
                "summary": f"教师用户：{_safe_text(raw_user.get('user_name')) or display_name}",
                "mapping_origin": "user_directory",
                "source_file": USER_DIRECTORY_PATH,
            }
            for class_name in raw_user.get("managed_classes", []) if isinstance(raw_user.get("managed_classes", []), list) else []:
                current_class = _safe_text(class_name)
                if current_class:
                    teacher_class_pairs.add((display_name, current_class))

    for row in latest_submissions:
        student = row.get("student_info", {}) if isinstance(row.get("student_info", {}), dict) else {}
        display_name = _display_person_name(student)
        if not display_name:
            continue
        class_name = _safe_text(student.get("class"))
        student_nodes.setdefault(
            display_name,
            {
                "name": display_name,
                "user_id": _safe_text(student.get("student_id")),
                "user_name": _safe_text(student.get("name")),
                "student_id": _safe_text(student.get("student_id")),
                "class_name": class_name,
                "track": "所有赛道",
                "summary": f"学生用户：{_safe_text(student.get('name')) or display_name}",
                "mapping_origin": "submission_runtime",
                "source_file": "submissions.json",
            },
        )
        if class_name:
            classroom_students[class_name].add(display_name)
            _add_relation(
                belongs_to_rows,
                relation_seen,
                {
                    "source_type": "StudentProfile",
                    "source": display_name,
                    "target_type": "Classroom",
                    "target": class_name,
                    "relation_type": "BELONGS_TO",
                    "mapping_origin": "submission_runtime",
                    "source_file": "submissions.json",
                },
            )

    for class_name, members in classroom_students.items():
        classroom_nodes[class_name] = {
            "name": class_name,
            "class_name": class_name,
            "student_count": len(members),
            "track": "所有赛道",
            "summary": f"班级 {class_name}，共 {len(members)} 名学生。",
            "mapping_origin": "user_directory",
            "source_file": USER_DIRECTORY_PATH,
        }

    for teacher_name, class_name in sorted(teacher_class_pairs):
        classroom_nodes.setdefault(
            class_name,
            {
                "name": class_name,
                "class_name": class_name,
                "student_count": len(classroom_students.get(class_name, set())),
                "track": "所有赛道",
                "summary": f"班级 {class_name}",
                "mapping_origin": "user_directory",
                "source_file": USER_DIRECTORY_PATH,
            },
        )
        _add_relation(
            managed_by_rows,
            relation_seen,
            {
                "source_type": "Classroom",
                "source": class_name,
                "target_type": "TeacherProfile",
                "target": teacher_name,
                "relation_type": "MANAGED_BY",
                "mapping_origin": "user_directory",
                "source_file": USER_DIRECTORY_PATH,
            },
        )

    return {
        "studentprofile": list(student_nodes.values()),
        "teacherprofile": list(teacher_nodes.values()),
        "classroom": list(classroom_nodes.values()),
        "belongs_to_relation": belongs_to_rows,
        "managed_by_relation": managed_by_rows,
    }


def _build_rubric_nodes() -> Tuple[List[Dict[str, Any]], Dict[str, Dict[str, Any]]]:
    scorer = RubricScorer()
    rows: List[Dict[str, Any]] = []
    lookup: Dict[str, Dict[str, Any]] = {}
    for item in scorer.rubric.get("dimensions", []) if isinstance(scorer.rubric, dict) else []:
        if not isinstance(item, dict):
            continue
        name = _safe_text(item.get("name"))
        if not name:
            continue
        node = {
            "name": name,
            "weight": item.get("weight", 0.0),
            "criteria": json.dumps(item.get("scoring_criteria", {}), ensure_ascii=False),
            "keywords": "、".join([_safe_text(value) for value in item.get("evidence_keywords", []) if _safe_text(value)]),
            "risk_keywords": "、".join([_safe_text(value) for value in item.get("risk_keywords", []) if _safe_text(value)]),
            "track": "所有赛道",
            "summary": _short_text(json.dumps(item.get("scoring_criteria", {}), ensure_ascii=False), 180),
            "mapping_origin": "rubric_config",
            "source_file": "./data/rubric/rubric.json",
        }
        rows.append(node)
        lookup[name] = dict(item)
    return rows, lookup


def _chunk_display_name(project_name: str, label: str, idx: int) -> str:
    suffix = f"-段{idx}" if idx > 1 else ""
    return f"{project_name}｜{label}{suffix}"


def _eligible_mention_term(value: str) -> bool:
    normalized = _normalize_key(value)
    return len(normalized) >= 4


def _term_in_text(text: str, term: str) -> bool:
    raw = _safe_text(term).lower()
    if not raw:
        return False
    lowered = str(text or "").lower()
    if raw in lowered:
        return True
    normalized_term = _normalize_key(raw)
    return bool(normalized_term and normalized_term in _normalize_key(lowered))


def _mention_excerpt(text: str, term: str, limit: int = 80) -> str:
    cleaned = _clean_block_text(text)
    lowered = cleaned.lower()
    token = _safe_text(term).lower()
    if token and token in lowered:
        start = max(0, lowered.find(token) - 18)
        end = min(len(cleaned), start + limit)
        return _short_text(cleaned[start:end], limit)
    return _short_text(cleaned, limit)


def _build_general_candidates(base_nodes: Dict[str, List[Dict[str, Any]]], rule_name_lookup: Dict[str, str]) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    for node_type in ("concept", "method", "task", "playbook", "case", "project", "metric", "mistake"):
        for item in base_nodes.get(node_type, []):
            name = _safe_text(item.get("name"))
            if not name or not _eligible_mention_term(name):
                continue
            terms = [name]
            aliases = item.get("aliases", [])
            if isinstance(aliases, list):
                for alias in aliases:
                    token = _safe_text(alias)
                    if token and _eligible_mention_term(token) and token not in terms:
                        terms.append(token)
            rows.append(
                {
                    "target_type": _node_type_label(node_type),
                    "target": name,
                    "terms": terms[:4],
                }
            )
    for rule_id, display_name in rule_name_lookup.items():
        terms = [display_name, rule_id]
        description = _safe_text((RULE_META.get(rule_id) or {}).get("name"))
        if description and description not in terms:
            terms.append(description)
        rows.append(
            {
                "target_type": "Rule",
                "target": display_name,
                "terms": [item for item in terms if _eligible_mention_term(item) or item.upper().startswith("H")][:4],
            }
        )
    rows.sort(key=lambda item: max((len(_normalize_key(term)) for term in item.get("terms", [])), default=0), reverse=True)
    return rows


def _project_hypernode_candidates(project_hypernodes: Dict[str, Dict[str, Any]]) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    for label, node in project_hypernodes.items():
        target = _safe_text(node.get("name"))
        node_value = _safe_text(node.get("node_value"))
        terms = [label]
        for token in _TOKEN_RE.findall(node_value):
            cleaned = _safe_text(token)
            if cleaned and cleaned not in terms:
                terms.append(cleaned)
        rows.append(
            {
                "target_type": "Hypernode",
                "target": target,
                "terms": terms[:6],
            }
        )
    rows.sort(key=lambda item: max((len(_normalize_key(term)) for term in item.get("terms", [])), default=0), reverse=True)
    return rows


def _build_dimension_keywords(dimension_lookup: Dict[str, Dict[str, Any]]) -> Dict[str, List[str]]:
    rows: Dict[str, List[str]] = {}
    for name, item in dimension_lookup.items():
        keywords: List[str] = [name]
        for field in ("evidence_keywords", "risk_keywords"):
            for value in item.get(field, []) if isinstance(item.get(field, []), list) else []:
                token = _safe_text(value)
                if token and token not in keywords:
                    keywords.append(token)
        rows[name] = keywords[:12]
    return rows


def _build_project_mentions(
    *,
    project_name: str,
    chunk_name: str,
    chunk_text: str,
    general_candidates: List[Dict[str, Any]],
    hypernode_candidates: List[Dict[str, Any]],
    dimension_keywords: Dict[str, List[str]],
    relation_buckets: Dict[str, List[Dict[str, Any]]],
    relation_seen: set,
    chunk_source_type: str = "ProjectChunk",
    source_file: str = "",
) -> None:
    mention_count = 0
    support_count = 0
    for candidate in hypernode_candidates + general_candidates:
        terms = candidate.get("terms", [])
        matched_term = next((term for term in terms if _term_in_text(chunk_text, term)), "")
        if not matched_term:
            continue
        _add_relation(
            relation_buckets["mentions_relation"],
            relation_seen,
            {
                "source_type": chunk_source_type,
                "source": chunk_name,
                "target_type": candidate.get("target_type"),
                "target": candidate.get("target"),
                "relation_type": "MENTIONS",
                "evidence": _mention_excerpt(chunk_text, matched_term),
                "matched_term": matched_term,
                "mapping_origin": "system_derived",
                "source_file": source_file or project_name,
            },
        )
        mention_count += 1
        if mention_count >= 10:
            break

    for dimension_name, keywords in dimension_keywords.items():
        matched = [token for token in keywords if _term_in_text(chunk_text, token)]
        if not matched:
            continue
        _add_relation(
            relation_buckets["supports_relation"],
            relation_seen,
            {
                "source_type": chunk_source_type,
                "source": chunk_name,
                "target_type": "RubricDimension",
                "target": dimension_name,
                "relation_type": "SUPPORTS",
                "evidence": _mention_excerpt(chunk_text, matched[0]),
                "matched_terms": "、".join(matched[:4]),
                "mapping_origin": "system_derived",
                "source_file": source_file or project_name,
            },
        )
        support_count += 1
        if support_count >= 4:
            break


def _evidence_match_for_node(chunk_text: str, label: str, node: Dict[str, Any]) -> Tuple[int, str]:
    text = _clean_block_text(chunk_text)
    if not text:
        return 0, ""
    score = 0
    matched = ""
    label_text = _safe_text(label)
    if label_text and _term_in_text(text, label_text):
        score += 4
        matched = matched or label_text
    for raw in [node.get("evidence_anchor"), node.get("node_value"), node.get("summary")]:
        value = _clean_block_text(raw)
        if not value:
            continue
        head = value[:32].strip()
        if len(_normalize_key(head)) >= 8 and _term_in_text(text, head):
            score += 8
            matched = matched or head
            continue
        token_hits = 0
        for token in _TOKEN_RE.findall(value):
            cleaned = _safe_text(token)
            if len(_normalize_key(cleaned)) < 4:
                continue
            if _term_in_text(text, cleaned):
                token_hits += 1
                matched = matched or cleaned
            if token_hits >= 3:
                break
        score += token_hits * 3
    return score, matched


def _link_evidence_chunk_relations(
    *,
    chunk_name: str,
    chunk_text: str,
    hypernodes: Dict[str, Dict[str, Any]],
    hyperedge_related_nodes: Dict[str, List[str]],
    relation_buckets: Dict[str, List[Dict[str, Any]]],
    relation_seen: set,
    evidence_counts: Dict[str, int],
    source_file: str,
    mapping_origin: str,
) -> None:
    linked_labels: List[str] = []
    for label, node in hypernodes.items():
        if not isinstance(node, dict):
            continue
        node_name = _safe_text(node.get("name"))
        if not node_name or evidence_counts.get(node_name, 0) >= 2:
            continue
        score, matched_term = _evidence_match_for_node(chunk_text, label, node)
        if score < 5:
            continue
        linked_labels.append(label)
        evidence_counts[node_name] = evidence_counts.get(node_name, 0) + 1
        _add_relation(
            relation_buckets["evidenced_by_relation"],
            relation_seen,
            {
                "source_type": "Hypernode",
                "source": node_name,
                "target_type": "ProjectChunk",
                "target": chunk_name,
                "relation_type": "EVIDENCED_BY",
                "evidence": _mention_excerpt(chunk_text, matched_term or label, 140),
                "matched_term": matched_term or label,
                "mapping_origin": mapping_origin,
                "source_file": source_file,
            },
        )
    if not linked_labels:
        return
    linked_set = set(linked_labels)
    chunk_edge_links = 0
    for hyperedge_name, related_labels in hyperedge_related_nodes.items():
        if evidence_counts.get(hyperedge_name, 0) >= 1:
            continue
        overlap = [label for label in related_labels if label in linked_set]
        if not overlap:
            continue
        evidence_counts[hyperedge_name] = evidence_counts.get(hyperedge_name, 0) + 1
        _add_relation(
            relation_buckets["evidenced_by_relation"],
            relation_seen,
            {
                "source_type": "Hyperedge",
                "source": hyperedge_name,
                "target_type": "ProjectChunk",
                "target": chunk_name,
                "relation_type": "EVIDENCED_BY",
                "evidence": _mention_excerpt(chunk_text, overlap[0], 140),
                "matched_term": "、".join(overlap[:4]),
                "mapping_origin": mapping_origin,
                "source_file": source_file,
            },
        )
        chunk_edge_links += 1
        if chunk_edge_links >= 4:
            break


def _build_project_nodes_and_relations(
    *,
    latest_submissions: List[Dict[str, Any]],
    users: Dict[str, Any],
    base_nodes: Dict[str, List[Dict[str, Any]]],
    case_material_index: Dict[str, Dict[str, Any]],
    dimension_lookup: Dict[str, Dict[str, Any]],
    source_anchor_index: Dict[str, List[Dict[str, Any]]],
    rule_name_lookup: Dict[str, str],
) -> Dict[str, Any]:
    extractor = EntrepreneurHyperGraph()
    project_name_counts = Counter(
        [
            _safe_text(item.get("artifact_info", {}).get("project_name"))
            for item in latest_submissions
            if _safe_text(item.get("artifact_info", {}).get("project_name"))
        ]
    )
    projectprofile_nodes: Dict[str, Dict[str, Any]] = {}
    projectsection_nodes: Dict[str, Dict[str, Any]] = {}
    projectchunk_nodes: Dict[str, Dict[str, Any]] = {}
    hypernode_nodes: Dict[str, Dict[str, Any]] = {}
    hyperedge_nodes: Dict[str, Dict[str, Any]] = {}
    dynamic_anchor_cache: Dict[str, Dict[str, Any]] = {}
    relation_buckets: Dict[str, List[Dict[str, Any]]] = {name[:-5]: [] for name in DERIVED_RELATION_FILES}
    relation_seen: set = set()
    general_candidates = _build_general_candidates(base_nodes, rule_name_lookup)
    dimension_keywords = _build_dimension_keywords(dimension_lookup)
    schema_by_edge = {_canonical_edge_type(schema.edge_type): schema for schema in HYPEREDGE_SCHEMAS}
    student_name_lookup: Dict[str, str] = {}

    for raw_user in users.values() if isinstance(users, dict) else []:
        if not isinstance(raw_user, dict):
            continue
        student_key = _safe_text(raw_user.get("student_id") or raw_user.get("user_id"))
        display_name = _display_person_name(raw_user)
        if student_key and display_name:
            student_name_lookup[student_key] = display_name

    def ensure_dynamic_anchor(source_file: Any, *, track: str) -> Dict[str, Any]:
        normalized = "|".join(_source_aliases(source_file)) or _normalize_key(source_file)
        if normalized in dynamic_anchor_cache:
            return dynamic_anchor_cache[normalized]
        existing = _resolve_existing_anchor(source_file, source_anchor_index)
        if existing:
            dynamic_anchor_cache[normalized] = existing
            return existing
        fallback_name = _fallback_anchor_name(source_file)
        anchor = {
            "name": fallback_name,
            "type": "ProjectProfile",
            "track": track or "所有赛道",
            "source_file": _safe_text(source_file),
        }
        _add_node(
            projectprofile_nodes,
            {
                "name": fallback_name,
                "project_name": fallback_name,
                "project_scope": "hypergraph_source",
                "track": track or "所有赛道",
                "summary": f"由超图结构化数据补齐的本地项目锚点：{fallback_name}",
                "mapping_origin": "hypergraph_manual",
                "source_file": _safe_text(source_file),
            },
        )
        dynamic_anchor_cache[normalized] = anchor
        return anchor

    for record in latest_submissions:
        artifact = record.get("artifact_info", {}) if isinstance(record.get("artifact_info", {}), dict) else {}
        student = record.get("student_info", {}) if isinstance(record.get("student_info", {}), dict) else {}
        system_output = record.get("system_output", {}) if isinstance(record.get("system_output", {}), dict) else {}
        project_id = _safe_text(record.get("project_id"))
        project_name = _safe_text(artifact.get("project_name")) or project_id
        if not project_name:
            continue
        node_name = project_name
        if project_name_counts[project_name] > 1:
            node_name = f"{project_name}（{project_id[:6]}）"
        track = _safe_text(artifact.get("track")) or "所有赛道"
        submit_time = _safe_text(artifact.get("submit_time"))
        version = int(artifact.get("version", 0) or 0)
        owner_id = _safe_text(student.get("student_id"))
        owner_name = student_name_lookup.get(owner_id) or _display_person_name(student)
        projectprofile = {
            "name": node_name,
            "project_id": project_id,
            "project_name": project_name,
            "version": version,
            "track": track,
            "owner_name": owner_name,
            "submit_time": submit_time,
            "artifact_type": _safe_text(artifact.get("artifact_type")),
            "source_file": _safe_text(artifact.get("uploaded_file_name") or artifact.get("file_name") or project_id),
            "summary": _short_text(
                f"{project_name} 当前版本 v{version}，赛道 {track}，提交时间 {submit_time or '-'}，项目所有者 {owner_name or '-'}。",
                180,
            ),
            "mapping_origin": "submission_runtime",
        }
        _add_node(projectprofile_nodes, projectprofile)

        if owner_name:
            _add_relation(
                relation_buckets["owned_by_relation"],
                relation_seen,
                {
                    "source_type": "ProjectProfile",
                    "source": node_name,
                    "target_type": "StudentProfile",
                    "target": owner_name,
                    "relation_type": "OWNED_BY",
                    "mapping_origin": "submission_runtime",
                    "source_file": projectprofile["source_file"],
                },
            )

        node_values = extractor._keyword_extract(_safe_text(artifact.get("file_content")))
        all_hyper_labels = sorted({node for schema in HYPEREDGE_SCHEMAS for node in schema.nodes})
        project_hypernodes: Dict[str, Dict[str, Any]] = {}
        for label in all_hyper_labels:
            value = _safe_text(node_values.get(label))
            hypernode_name = f"{node_name}｜{label}"
            hypernode = {
                "name": hypernode_name,
                "semantic_label": label,
                "node_value": value,
                "presence": "present" if value else "missing",
                "project_name": project_name,
                "track": track,
                "source_file": projectprofile["source_file"],
                "summary": _short_text(value or f"{project_name} 中尚未抽取到 {label} 的明确内容。", 180),
                "mapping_origin": "submission_runtime",
            }
            project_hypernodes[label] = hypernode
            _add_node(hypernode_nodes, hypernode)
            _add_relation(
                relation_buckets["has_hypernode_relation"],
                relation_seen,
                {
                    "source_type": "ProjectProfile",
                    "source": node_name,
                    "target_type": "Hypernode",
                    "target": hypernode_name,
                    "relation_type": "HAS_HYPERNODE",
                    "mapping_origin": "submission_runtime",
                    "source_file": projectprofile["source_file"],
                },
            )

        closure_rows = extractor.check_closure(node_values)
        project_hyperedge_related_nodes: Dict[str, List[str]] = {}
        issues = system_output.get("consistency_issues", []) if isinstance(system_output.get("consistency_issues", []), list) else []
        issue_by_rule = {
            _safe_text(item.get("rule_id")).upper(): item
            for item in issues
            if isinstance(item, dict) and _safe_text(item.get("rule_id"))
        }
        for item in closure_rows:
            if not isinstance(item, dict):
                continue
            edge_type = _canonical_edge_type(item.get("hyperedge_type"))
            schema = schema_by_edge.get(edge_type)
            if not schema:
                continue
            hyperedge_name = f"{node_name}｜{edge_type}"
            missing_nodes = [label for label in item.get("missing_nodes", []) if _safe_text(label)]
            reason_parts = []
            if missing_nodes:
                reason_parts.append(f"缺失节点：{'、'.join(missing_nodes[:6])}")
            covered_rule_names = [rule_name_lookup.get(_safe_text(rule_id).upper(), _safe_text(rule_id).upper()) for rule_id in item.get("rules", [])]
            if covered_rule_names:
                reason_parts.append(f"关联规则：{'、'.join(covered_rule_names[:4])}")
            hyperedge = {
                "name": hyperedge_name,
                "edge_type": edge_type,
                "status": _safe_text(item.get("status")) or "broken",
                "related_nodes": "、".join(schema.nodes),
                "covered_rules": "、".join([_safe_text(rule_id).upper() for rule_id in item.get("rules", []) if _safe_text(rule_id)]),
                "project_name": project_name,
                "track": track,
                "source_file": projectprofile["source_file"],
                "reason": "；".join(reason_parts),
                "summary": _short_text("；".join(reason_parts) or f"{project_name} 的 {edge_type} 状态为 {_safe_text(item.get('status')) or 'broken'}。", 180),
                "mapping_origin": "submission_runtime",
            }
            project_hyperedge_related_nodes[hyperedge_name] = list(schema.nodes)
            _add_node(hyperedge_nodes, hyperedge)
            _add_relation(
                relation_buckets["has_hyperedge_relation"],
                relation_seen,
                {
                    "source_type": "ProjectProfile",
                    "source": node_name,
                    "target_type": "Hyperedge",
                    "target": hyperedge_name,
                    "relation_type": "HAS_HYPEREDGE",
                    "mapping_origin": "submission_runtime",
                    "source_file": projectprofile["source_file"],
                },
            )
            for label in schema.nodes:
                target_hypernode = f"{node_name}｜{label}"
                _add_relation(
                    relation_buckets["uses_hypernode_relation"],
                    relation_seen,
                    {
                        "source_type": "Hyperedge",
                        "source": hyperedge_name,
                        "target_type": "Hypernode",
                        "target": target_hypernode,
                        "relation_type": "USES_HYPERNODE",
                        "mapping_origin": "submission_runtime",
                        "source_file": projectprofile["source_file"],
                    },
                )
            for rule_id in item.get("rules", []) if isinstance(item.get("rules", []), list) else []:
                normalized_rule_id = _safe_text(rule_id).upper()
                rule_name = rule_name_lookup.get(normalized_rule_id, normalized_rule_id)
                _add_relation(
                    relation_buckets["covers_relation"],
                    relation_seen,
                    {
                        "source_type": "Hyperedge",
                        "source": hyperedge_name,
                        "target_type": "Rule",
                        "target": rule_name,
                        "relation_type": "COVERS",
                        "mapping_origin": "submission_runtime",
                        "source_file": projectprofile["source_file"],
                    },
                )
                _add_relation(
                    relation_buckets["checks_relation"],
                    relation_seen,
                    {
                        "source_type": "Rule",
                        "source": rule_name,
                        "target_type": "Hyperedge",
                        "target": hyperedge_name,
                        "relation_type": "CHECKS",
                        "mapping_origin": "submission_runtime",
                        "source_file": projectprofile["source_file"],
                    },
                )
                if normalized_rule_id in issue_by_rule:
                    issue = issue_by_rule[normalized_rule_id]
                    _add_relation(
                        relation_buckets["triggers_relation"],
                        relation_seen,
                        {
                            "source_type": "ProjectProfile",
                            "source": node_name,
                            "target_type": "Rule",
                            "target": rule_name,
                            "relation_type": "TRIGGERS",
                            "evidence": _short_text(issue.get("reason") or issue.get("description"), 140),
                            "severity": _safe_text(issue.get("severity")),
                            "mapping_origin": "submission_runtime",
                            "source_file": projectprofile["source_file"],
                        },
                    )

        blocks = _parse_project_blocks(_safe_text(artifact.get("file_content")))
        hypernode_candidates = _project_hypernode_candidates(project_hypernodes)
        evidence_link_counts: Dict[str, int] = {}
        for block in blocks:
            label = _safe_text(block.get("label")) or "正文"
            section_name = f"{node_name}｜{label}"
            block_text = _safe_text(block.get("text"))
            page = int(block.get("page", 0) or 0)
            _add_node(
                projectsection_nodes,
                {
                    "name": section_name,
                    "project_name": project_name,
                    "section_label": label,
                    "page": page,
                    "track": track,
                    "source_file": projectprofile["source_file"],
                    "summary": _short_text(block_text, 180),
                    "mapping_origin": "submission_runtime",
                },
            )
            _add_relation(
                relation_buckets["has_section_relation"],
                relation_seen,
                {
                    "source_type": "ProjectProfile",
                    "source": node_name,
                    "target_type": "ProjectSection",
                    "target": section_name,
                    "relation_type": "HAS_SECTION",
                    "mapping_origin": "submission_runtime",
                    "source_file": projectprofile["source_file"],
                },
            )
            for idx, chunk_text in enumerate(_split_long_text(block_text, chunk_size=900, overlap=220), start=1):
                chunk_name = _chunk_display_name(node_name, label, idx)
                _add_node(
                    projectchunk_nodes,
                    {
                        "name": chunk_name,
                        "project_name": project_name,
                        "section_label": label,
                        "page_start": page,
                        "page_end": page,
                        "track": track,
                        "content": chunk_text,
                        "summary": _short_text(chunk_text, 220),
                        "source_file": projectprofile["source_file"],
                        "mapping_origin": "submission_runtime",
                    },
                )
                _add_relation(
                    relation_buckets["has_chunk_relation"],
                    relation_seen,
                    {
                        "source_type": "ProjectSection",
                        "source": section_name,
                        "target_type": "ProjectChunk",
                        "target": chunk_name,
                        "relation_type": "HAS_CHUNK",
                        "mapping_origin": "submission_runtime",
                        "source_file": projectprofile["source_file"],
                    },
                )
                _link_evidence_chunk_relations(
                    chunk_name=chunk_name,
                    chunk_text=chunk_text,
                    hypernodes=project_hypernodes,
                    hyperedge_related_nodes=project_hyperedge_related_nodes,
                    relation_buckets=relation_buckets,
                    relation_seen=relation_seen,
                    evidence_counts=evidence_link_counts,
                    source_file=projectprofile["source_file"],
                    mapping_origin="submission_runtime",
                )
                _build_project_mentions(
                    project_name=node_name,
                    chunk_name=chunk_name,
                    chunk_text=chunk_text,
                    general_candidates=general_candidates,
                    hypernode_candidates=hypernode_candidates,
                    dimension_keywords=dimension_keywords,
                    relation_buckets=relation_buckets,
                    relation_seen=relation_seen,
                    source_file=projectprofile["source_file"],
                )

    manual_hypernodes = _load_json_list(os.path.join(HYPERGRAPH_DATA_DIR, "hyper_nodes.json"))
    manual_hyperedges = _load_json_list(os.path.join(HYPERGRAPH_DATA_DIR, "hyper_edges.json"))
    manual_rules = _load_json_list(os.path.join(HYPERGRAPH_DATA_DIR, "rules.json"))
    manual_hypernode_index: Dict[Tuple[str, str], str] = {}

    for item in manual_hypernodes:
        if not isinstance(item, dict):
            continue
        source_file = _safe_text(item.get("source_file"))
        label = _safe_text(item.get("node_name"))
        if not source_file or not label:
            continue
        anchor = ensure_dynamic_anchor(source_file, track="所有赛道")
        hypernode_name = f"{anchor['name']}｜{label}"
        manual_hypernode_index[(anchor["name"], label)] = hypernode_name
        _add_node(
            hypernode_nodes,
            {
                "name": hypernode_name,
                "semantic_label": label,
                "node_value": _safe_text(item.get("node_value")),
                "presence": "present" if _safe_text(item.get("node_value")) else "missing",
                "project_name": anchor["name"],
                "track": anchor.get("track") or "所有赛道",
                "source_file": source_file,
                "summary": _short_text(item.get("node_value") or item.get("fill_example"), 180),
                "mapping_origin": "hypergraph_manual",
            },
        )
        _add_relation(
            relation_buckets["has_hypernode_relation"],
            relation_seen,
            {
                "source_type": anchor["type"],
                "source": anchor["name"],
                "target_type": "Hypernode",
                "target": hypernode_name,
                "relation_type": "HAS_HYPERNODE",
                "mapping_origin": "hypergraph_manual",
                "source_file": source_file,
            },
        )

    for item in manual_hyperedges:
        if not isinstance(item, dict):
            continue
        source_file = _safe_text(item.get("source_file"))
        edge_type = _canonical_edge_type(item.get("edge_type"))
        if not source_file or not edge_type:
            continue
        anchor = ensure_dynamic_anchor(source_file, track="所有赛道")
        hyperedge_name = f"{anchor['name']}｜{edge_type}"
        related_nodes = [_safe_text(value) for value in _split_multi_value(item.get("related_nodes")) if _safe_text(value)]
        covered_rules = [_safe_text(value).upper() for value in _split_multi_value(item.get("covered_rules")) if _safe_text(value)]
        _add_node(
            hyperedge_nodes,
            {
                "name": hyperedge_name,
                "edge_type": edge_type,
                "status": _safe_text(item.get("status")) or "unknown",
                "related_nodes": "、".join(related_nodes),
                "covered_rules": "、".join(covered_rules),
                "project_name": anchor["name"],
                "track": anchor.get("track") or "所有赛道",
                "source_file": source_file,
                "reason": _safe_text(item.get("reason")),
                "summary": _short_text(item.get("reason") or f"{anchor['name']} 的 {edge_type}", 180),
                "mapping_origin": "hypergraph_manual",
            },
        )
        _add_relation(
            relation_buckets["has_hyperedge_relation"],
            relation_seen,
            {
                "source_type": anchor["type"],
                "source": anchor["name"],
                "target_type": "Hyperedge",
                "target": hyperedge_name,
                "relation_type": "HAS_HYPEREDGE",
                "mapping_origin": "hypergraph_manual",
                "source_file": source_file,
            },
        )
        for label in related_nodes:
            hypernode_name = manual_hypernode_index.get((anchor["name"], label), f"{anchor['name']}｜{label}")
            if hypernode_name not in hypernode_nodes:
                _add_node(
                    hypernode_nodes,
                    {
                        "name": hypernode_name,
                        "semantic_label": label,
                        "node_value": "",
                        "presence": "missing",
                        "project_name": anchor["name"],
                        "track": anchor.get("track") or "所有赛道",
                        "source_file": source_file,
                        "summary": f"{anchor['name']} 在超边 {edge_type} 中涉及语义节点 {label}",
                        "mapping_origin": "hypergraph_manual",
                    },
                )
            _add_relation(
                relation_buckets["uses_hypernode_relation"],
                relation_seen,
                {
                    "source_type": "Hyperedge",
                    "source": hyperedge_name,
                    "target_type": "Hypernode",
                    "target": hypernode_name,
                    "relation_type": "USES_HYPERNODE",
                    "mapping_origin": "hypergraph_manual",
                    "source_file": source_file,
                },
            )
        for rule_id in covered_rules:
            rule_name = rule_name_lookup.get(rule_id, rule_id)
            _add_relation(
                relation_buckets["covers_relation"],
                relation_seen,
                {
                    "source_type": "Hyperedge",
                    "source": hyperedge_name,
                    "target_type": "Rule",
                    "target": rule_name,
                    "relation_type": "COVERS",
                    "mapping_origin": "hypergraph_manual",
                    "source_file": source_file,
                },
            )
            _add_relation(
                relation_buckets["checks_relation"],
                relation_seen,
                {
                    "source_type": "Rule",
                    "source": rule_name,
                    "target_type": "Hyperedge",
                    "target": hyperedge_name,
                    "relation_type": "CHECKS",
                    "mapping_origin": "hypergraph_manual",
                    "source_file": source_file,
                },
            )

    for item in manual_rules:
        if not isinstance(item, dict) or not _coerce_bool(item.get("hit")):
            continue
        source_file = _safe_text(item.get("source_file"))
        rule_id = _safe_text(item.get("rule_id")).upper()
        if not source_file or not rule_id:
            continue
        anchor = ensure_dynamic_anchor(source_file, track="所有赛道")
        rule_name = rule_name_lookup.get(rule_id, rule_id)
        _add_relation(
            relation_buckets["triggers_relation"],
            relation_seen,
            {
                "source_type": anchor["type"],
                "source": anchor["name"],
                "target_type": "Rule",
                "target": rule_name,
                "relation_type": "TRIGGERS",
                "severity": _safe_text(item.get("severity")) or _safe_text((RULE_META.get(rule_id) or {}).get("severity")),
                "evidence": _short_text(item.get("reason") or item.get("evidence"), 140),
                "mapping_origin": "hypergraph_manual",
                "source_file": source_file,
            },
        )

    local_case_origin = "local_case_derived"
    for case_row in base_nodes.get("case", []):
        if not isinstance(case_row, dict):
            continue
        case_name = _safe_text(case_row.get("name"))
        case_source_file = _safe_text(case_row.get("source_file"))
        if not case_name:
            continue
        track = _safe_text(case_row.get("track")) or "所有赛道"
        material_entries = _resolve_case_material_entries(case_row, case_material_index)
        case_category = _derive_case_category(case_source_file)
        case_competition = next(( _safe_text(entry.get("competition")) for entry in material_entries if _safe_text(entry.get("competition")) ), case_category)
        material_types = _unique_texts([entry.get("material_type") for entry in material_entries])
        material_labels = _unique_texts([entry.get("material_label") for entry in material_entries])
        node_values = _derive_local_case_node_values(case_row, material_entries, extractor)
        node_basis_lookup = {
            label: _locate_local_case_node_basis(material_entries, label, node_values.get(label))
            for label in _all_hypernode_labels()
        }
        case_hypernodes: Dict[str, Dict[str, Any]] = {}
        for label in _all_hypernode_labels():
            node_value = _safe_text(node_values.get(label))
            node_basis = node_basis_lookup.get(label, {}) if isinstance(node_basis_lookup.get(label, {}), dict) else {}
            basis_material_label = _safe_text(node_basis.get("material_label"))
            basis_section_label = _safe_text(node_basis.get("section_label"))
            evidence_anchor = _safe_text(node_basis.get("evidence_anchor"))
            basis_prefix = " / ".join([item for item in [basis_material_label, basis_section_label] if item])
            hypernode_name = f"{case_name}｜{label}"
            hypernode = {
                "name": hypernode_name,
                "semantic_label": label,
                "node_value": node_value,
                "presence": "present" if node_value else "missing",
                "project_name": case_name,
                "case_name": case_name,
                "track": track,
                "source_file": case_source_file,
                "competition": case_competition,
                "category": case_category,
                "material_types": material_types,
                "material_type": _safe_text(node_basis.get("material_type")),
                "material_label": basis_material_label,
                "section_label": basis_section_label,
                "evidence_anchor": evidence_anchor,
                "theme_tags": [_theme_from_semantic_label(label)],
                "cluster_theme": _theme_from_semantic_label(label),
                "summary": _short_text(
                    (
                        f"{label} 命中自 {basis_prefix}：{evidence_anchor or node_value}"
                        if node_value and basis_prefix
                        else f"{label}：{evidence_anchor or node_value}"
                        if node_value
                        else f"{case_name} 中尚未抽取到 {label} 的明确内容。"
                    ),
                    180,
                ),
                "mapping_origin": local_case_origin,
            }
            case_hypernodes[label] = hypernode
            _add_node(hypernode_nodes, hypernode)
            _add_relation(
                relation_buckets["has_hypernode_relation"],
                relation_seen,
                {
                    "source_type": "Case",
                    "source": case_name,
                    "target_type": "Hypernode",
                    "target": hypernode_name,
                    "relation_type": "HAS_HYPERNODE",
                    "mapping_origin": local_case_origin,
                    "source_file": case_source_file,
                },
            )

        closure_by_edge = {
            _canonical_edge_type(item.get("hyperedge_type")): item
            for item in extractor.check_closure(node_values)
            if isinstance(item, dict) and _safe_text(item.get("hyperedge_type"))
        }
        raw_case_hyper_edges = case_row.get("hyper_edges", {})
        explicit_edge_status = {}
        if isinstance(raw_case_hyper_edges, dict):
            explicit_edge_status = {
                _canonical_edge_type(key): _safe_text(value)
                for key, value in raw_case_hyper_edges.items()
                if _safe_text(key)
            }
        case_hyperedge_related_nodes: Dict[str, List[str]] = {}
        for schema in HYPEREDGE_SCHEMAS:
            edge_type = schema.edge_type
            closure = closure_by_edge.get(edge_type, {})
            missing_nodes = [label for label in schema.nodes if not _safe_text(node_values.get(label))]
            covered_rule_ids = [_safe_text(rule_id).upper() for rule_id in schema.rules if _safe_text(rule_id)]
            covered_rule_names = [rule_name_lookup.get(rule_id, rule_id) for rule_id in covered_rule_ids]
            reason_parts: List[str] = []
            supporting_basis = next(
                (
                    node_basis_lookup.get(label, {})
                    for label in schema.nodes
                    if isinstance(node_basis_lookup.get(label, {}), dict) and _safe_text(node_values.get(label))
                ),
                {},
            )
            basis_material_label = _safe_text(supporting_basis.get("material_label"))
            basis_section_label = _safe_text(supporting_basis.get("section_label"))
            evidence_anchor = _safe_text(supporting_basis.get("evidence_anchor"))
            if missing_nodes:
                reason_parts.append(f"缺失节点：{'、'.join(missing_nodes[:6])}")
            if covered_rule_names:
                reason_parts.append(f"关联规则：{'、'.join(covered_rule_names[:4])}")
            if basis_material_label or basis_section_label:
                reason_parts.append(f"主要依据：{' / '.join([item for item in [basis_material_label, basis_section_label] if item])}")
            if evidence_anchor:
                reason_parts.append(f"证据：{evidence_anchor}")
            hyperedge_name = f"{case_name}｜{edge_type}"
            case_hyperedge_related_nodes[hyperedge_name] = list(schema.nodes)
            _add_node(
                hyperedge_nodes,
                {
                    "name": hyperedge_name,
                    "edge_type": edge_type,
                    "status": explicit_edge_status.get(edge_type) or _safe_text(closure.get("status")) or ("closed" if not missing_nodes else "broken"),
                    "related_nodes": "、".join(schema.nodes),
                    "covered_rules": "、".join(covered_rule_ids),
                    "project_name": case_name,
                    "case_name": case_name,
                    "track": track,
                    "source_file": case_source_file,
                    "competition": case_competition,
                    "category": case_category,
                    "material_types": material_types,
                    "material_type": _safe_text(supporting_basis.get("material_type")),
                    "material_label": basis_material_label,
                    "section_label": basis_section_label,
                    "evidence_anchor": evidence_anchor,
                    "theme_tags": _unique_texts([_theme_from_semantic_label(label) for label in schema.nodes]),
                    "cluster_theme": _theme_from_semantic_label(schema.nodes[0] if schema.nodes else ""),
                    "reason": "；".join(reason_parts),
                    "summary": _short_text("；".join(reason_parts) or f"{case_name} 的 {edge_type} 状态已结构化展开。", 180),
                    "mapping_origin": local_case_origin,
                },
            )
            _add_relation(
                relation_buckets["has_hyperedge_relation"],
                relation_seen,
                {
                    "source_type": "Case",
                    "source": case_name,
                    "target_type": "Hyperedge",
                    "target": hyperedge_name,
                    "relation_type": "HAS_HYPEREDGE",
                    "mapping_origin": local_case_origin,
                    "source_file": case_source_file,
                },
            )
            for label in schema.nodes:
                _add_relation(
                    relation_buckets["uses_hypernode_relation"],
                    relation_seen,
                    {
                        "source_type": "Hyperedge",
                        "source": hyperedge_name,
                        "target_type": "Hypernode",
                        "target": f"{case_name}｜{label}",
                        "relation_type": "USES_HYPERNODE",
                        "mapping_origin": local_case_origin,
                        "source_file": case_source_file,
                    },
                )
            for rule_id in covered_rule_ids:
                rule_name = rule_name_lookup.get(rule_id, rule_id)
                _add_relation(
                    relation_buckets["covers_relation"],
                    relation_seen,
                    {
                        "source_type": "Hyperedge",
                        "source": hyperedge_name,
                        "target_type": "Rule",
                        "target": rule_name,
                        "relation_type": "COVERS",
                        "mapping_origin": local_case_origin,
                        "source_file": case_source_file,
                    },
                )
                _add_relation(
                    relation_buckets["checks_relation"],
                    relation_seen,
                    {
                        "source_type": "Rule",
                        "source": rule_name,
                        "target_type": "Hyperedge",
                        "target": hyperedge_name,
                        "relation_type": "CHECKS",
                        "mapping_origin": local_case_origin,
                        "source_file": case_source_file,
                    },
                )

        for rule_row in _derive_local_case_rule_rows(case_row, node_values):
            rule_id = _safe_text(rule_row.get("rule_id")).upper()
            rule_name = rule_name_lookup.get(rule_id, rule_id)
            _add_relation(
                relation_buckets["triggers_relation"],
                relation_seen,
                {
                    "source_type": "Case",
                    "source": case_name,
                    "target_type": "Rule",
                    "target": rule_name,
                    "relation_type": "TRIGGERS",
                    "severity": _safe_text(rule_row.get("severity")) or _safe_text((RULE_META.get(rule_id) or {}).get("severity")),
                    "evidence": _short_text(rule_row.get("reason") or rule_row.get("evidence"), 140),
                    "mapping_origin": local_case_origin,
                    "source_file": case_source_file,
                },
            )

        hypernode_candidates = _project_hypernode_candidates(case_hypernodes)
        evidence_link_counts: Dict[str, int] = {}
        section_name_counts: Counter = Counter()
        for entry in material_entries:
            material_label = _safe_text(entry.get("material_label")) or "案例材料"
            entry_source_file = _safe_text(entry.get("source_file")) or case_source_file
            sections = entry.get("sections", [])
            if not isinstance(sections, list) or not sections:
                fallback_text = _safe_text(entry.get("text"))
                sections = [("案例正文", fallback_text)] if fallback_text else []
            for title, body in sections:
                section_title = _safe_text(title) or "正文"
                section_text = _clean_block_text(body)
                if not section_text:
                    continue
                section_label = f"{material_label}｜{section_title}"
                section_name_counts[section_label] += 1
                if section_name_counts[section_label] > 1:
                    section_label = f"{section_label}#{section_name_counts[section_label]}"
                section_name = f"案例：{case_name}｜{section_label}"
                _add_node(
                    projectsection_nodes,
                    {
                        "name": section_name,
                        "project_name": case_name,
                        "section_label": section_label,
                        "material_type": _safe_text(entry.get("material_type")),
                        "material_label": material_label,
                        "page": 0,
                        "track": track,
                        "source_file": entry_source_file,
                        "competition": case_competition,
                        "category": case_category,
                        "theme_tags": _unique_texts([_theme_from_semantic_label(label) for label, value in node_values.items() if _safe_text(value) and any(token in section_text for token in [_safe_text(value)[:12], label])][:4]),
                        "cluster_theme": next((_theme_from_semantic_label(label) for label, value in node_values.items() if _safe_text(value) and any(token in section_text for token in [_safe_text(value)[:12], label])), "案例总览"),
                        "summary": _short_text(section_text, 180),
                        "mapping_origin": local_case_origin,
                    },
                )
                _add_relation(
                    relation_buckets["has_section_relation"],
                    relation_seen,
                    {
                        "source_type": "Case",
                        "source": case_name,
                        "target_type": "ProjectSection",
                        "target": section_name,
                        "relation_type": "HAS_SECTION",
                        "mapping_origin": local_case_origin,
                        "source_file": entry_source_file,
                    },
                )
                for idx, chunk_text in enumerate(_split_long_text(section_text, chunk_size=900, overlap=220), start=1):
                    chunk_name = _chunk_display_name(f"案例：{case_name}", section_label, idx)
                    _add_node(
                        projectchunk_nodes,
                        {
                            "name": chunk_name,
                            "project_name": case_name,
                            "section_label": section_label,
                            "material_type": _safe_text(entry.get("material_type")),
                            "material_label": material_label,
                            "page_start": 0,
                            "page_end": 0,
                            "track": track,
                            "content": chunk_text,
                            "summary": _short_text(chunk_text, 220),
                            "source_file": entry_source_file,
                            "competition": case_competition,
                            "category": case_category,
                            "cluster_theme": next((_theme_from_semantic_label(label) for label, value in node_values.items() if _safe_text(value) and any(token in chunk_text for token in [_safe_text(value)[:12], label])), "案例总览"),
                            "mapping_origin": local_case_origin,
                        },
                    )
                    _add_relation(
                        relation_buckets["has_chunk_relation"],
                        relation_seen,
                        {
                            "source_type": "ProjectSection",
                            "source": section_name,
                            "target_type": "ProjectChunk",
                            "target": chunk_name,
                            "relation_type": "HAS_CHUNK",
                            "mapping_origin": local_case_origin,
                            "source_file": entry_source_file,
                        },
                    )
                    _link_evidence_chunk_relations(
                        chunk_name=chunk_name,
                        chunk_text=chunk_text,
                        hypernodes=case_hypernodes,
                        hyperedge_related_nodes=case_hyperedge_related_nodes,
                        relation_buckets=relation_buckets,
                        relation_seen=relation_seen,
                        evidence_counts=evidence_link_counts,
                        source_file=entry_source_file,
                        mapping_origin=local_case_origin,
                    )
                    _build_project_mentions(
                        project_name=case_name,
                        chunk_name=chunk_name,
                        chunk_text=chunk_text,
                        general_candidates=general_candidates,
                        hypernode_candidates=hypernode_candidates,
                        dimension_keywords=dimension_keywords,
                        relation_buckets=relation_buckets,
                        relation_seen=relation_seen,
                        source_file=entry_source_file,
                    )

    return {
        "projectprofile": list(projectprofile_nodes.values()),
        "projectsection": list(projectsection_nodes.values()),
        "projectchunk": list(projectchunk_nodes.values()),
        "hypernode": list(hypernode_nodes.values()),
        "hyperedge": list(hyperedge_nodes.values()),
        **relation_buckets,
    }


def build_unified_graph_assets(force: bool = False) -> Dict[str, Any]:
    signature = _source_signature()
    if not force and signature == _safe_text(_BUILD_CACHE.get("signature")) and isinstance(_BUILD_CACHE.get("report"), dict):
        return dict(_BUILD_CACHE["report"])

    os.makedirs(KG_DATA_DIR, exist_ok=True)
    os.makedirs(REPORT_DIR, exist_ok=True)

    base_nodes = _load_base_nodes()
    case_material_index = _build_case_material_index()
    rule_name_lookup = _rule_name_map(base_nodes.get("rule", []))
    source_anchor_index, _name_anchor_index = _build_anchor_indexes(base_nodes)
    submissions = _safe_load_submissions()
    latest_by_project: Dict[str, Dict[str, Any]] = {}
    for item in submissions:
        if not isinstance(item, dict):
            continue
        project_id = _safe_text(item.get("project_id"))
        if not project_id:
            continue
        version = int(item.get("artifact_info", {}).get("version", 0) or 0)
        current = latest_by_project.get(project_id)
        current_version = int(current.get("artifact_info", {}).get("version", 0) or 0) if isinstance(current, dict) else -1
        if current is None or version >= current_version:
            latest_by_project[project_id] = item
    latest_submissions = sorted(
        latest_by_project.values(),
        key=lambda row: (_safe_text(row.get("artifact_info", {}).get("submit_time")), _safe_text(row.get("project_id"))),
        reverse=True,
    )
    users = _load_json_dict(USER_DIRECTORY_PATH)
    rubric_nodes, dimension_lookup = _build_rubric_nodes()
    actor_graph = _build_actor_graph(users, latest_submissions)
    project_graph = _build_project_nodes_and_relations(
        latest_submissions=latest_submissions,
        users=users,
        base_nodes=base_nodes,
        case_material_index=case_material_index,
        dimension_lookup=dimension_lookup,
        source_anchor_index=source_anchor_index,
        rule_name_lookup=rule_name_lookup,
    )

    impacts_rows: List[Dict[str, Any]] = []
    impact_seen: set = set()
    for rule_id, dimensions in RULE_DIMENSION_MAP.items():
        rule_name = rule_name_lookup.get(_safe_text(rule_id).upper(), _safe_text(rule_id).upper())
        for dimension_name in dimensions:
            _add_relation(
                impacts_rows,
                impact_seen,
                {
                    "source_type": "Rule",
                    "source": rule_name,
                    "target_type": "RubricDimension",
                    "target": dimension_name,
                    "relation_type": "IMPACTS_DIMENSION",
                    "mapping_origin": "rubric_config",
                    "source_file": "./data/rubric/rubric.json",
                },
            )

    output_files: Dict[str, Any] = {
        "rubricdimension.json": rubric_nodes,
        "studentprofile.json": actor_graph["studentprofile"],
        "teacherprofile.json": actor_graph["teacherprofile"],
        "classroom.json": actor_graph["classroom"],
        "projectprofile.json": project_graph["projectprofile"],
        "projectsection.json": project_graph["projectsection"],
        "projectchunk.json": project_graph["projectchunk"],
        "hypernode.json": project_graph["hypernode"],
        "hyperedge.json": project_graph["hyperedge"],
        "belongs_to_relation.json": actor_graph["belongs_to_relation"],
        "managed_by_relation.json": actor_graph["managed_by_relation"],
        "owned_by_relation.json": project_graph["owned_by_relation"],
        "has_section_relation.json": project_graph["has_section_relation"],
        "has_chunk_relation.json": project_graph["has_chunk_relation"],
        "mentions_relation.json": project_graph["mentions_relation"],
        "supports_relation.json": project_graph["supports_relation"],
        "evidenced_by_relation.json": project_graph["evidenced_by_relation"],
        "has_hypernode_relation.json": project_graph["has_hypernode_relation"],
        "has_hyperedge_relation.json": project_graph["has_hyperedge_relation"],
        "uses_hypernode_relation.json": project_graph["uses_hypernode_relation"],
        "covers_relation.json": project_graph["covers_relation"],
        "checks_relation.json": project_graph["checks_relation"],
        "impacts_dimension_relation.json": impacts_rows,
        "triggers_relation.json": project_graph["triggers_relation"],
    }

    existing_relation_counts: Dict[str, int] = {}
    if os.path.exists(KG_DATA_DIR):
        for filename in os.listdir(KG_DATA_DIR):
            if not filename.endswith("_relation.json") or filename in DERIVED_RELATION_FILES:
                continue
            existing_relation_counts[filename[:-5]] = len(_load_json_list(os.path.join(KG_DATA_DIR, filename)))

    for filename, payload in output_files.items():
        _write_json_if_changed(os.path.join(KG_DATA_DIR, filename), payload)

    derived_node_counts = {
        filename[:-5]: len(payload) if isinstance(payload, list) else 0
        for filename, payload in output_files.items()
        if filename in DERIVED_NODE_FILES
    }
    derived_relation_counts = {
        filename[:-5]: len(payload) if isinstance(payload, list) else 0
        for filename, payload in output_files.items()
        if filename in DERIVED_RELATION_FILES
    }
    existing_node_counts = {node_type: len(rows) for node_type, rows in base_nodes.items()}

    report = {
        "report_path": os.path.abspath(REPORT_PATH),
        "input_signature": signature,
        "existing_node_files": existing_node_counts,
        "existing_relation_files": existing_relation_counts,
        "derived_node_files": derived_node_counts,
        "derived_relation_files": derived_relation_counts,
        "totals": {
            "existing_node_count": sum(existing_node_counts.values()),
            "existing_relation_count": sum(existing_relation_counts.values()),
            "derived_node_count": sum(derived_node_counts.values()),
            "derived_relation_count": sum(derived_relation_counts.values()),
            "all_node_count": sum(existing_node_counts.values()) + sum(derived_node_counts.values()),
            "all_relation_count": sum(existing_relation_counts.values()) + sum(derived_relation_counts.values()),
            "all_node_type_count": len(existing_node_counts) + len(derived_node_counts),
            "all_relation_type_count": len(existing_relation_counts) + len(derived_relation_counts),
        },
        "latest_submission_projects": len(latest_submissions),
        "manual_hypergraph_records": {
            "hyper_nodes": len(_load_json_list(os.path.join(HYPERGRAPH_DATA_DIR, "hyper_nodes.json"))),
            "hyper_edges": len(_load_json_list(os.path.join(HYPERGRAPH_DATA_DIR, "hyper_edges.json"))),
            "rules": len(_load_json_list(os.path.join(HYPERGRAPH_DATA_DIR, "rules.json"))),
        },
        "local_case_material_index_count": len(case_material_index),
        "ontology": {
            "existing_node_types": sorted(base_nodes.keys()),
            "derived_node_types": sorted([filename[:-5] for filename in DERIVED_NODE_FILES]),
            "derived_relation_types": sorted([filename[:-5] for filename in DERIVED_RELATION_FILES]),
        },
        "samples": {
            "projectprofile": [item.get("name") for item in output_files["projectprofile.json"][:5]],
            "hyperedge": [item.get("name") for item in output_files["hyperedge.json"][:5]],
            "projectchunk": [item.get("name") for item in output_files["projectchunk.json"][:5]],
        },
    }
    _write_json_if_changed(REPORT_PATH, report)
    _BUILD_CACHE["signature"] = signature
    _BUILD_CACHE["report"] = report
    return dict(report)


def ensure_unified_graph_assets(force: bool = False) -> Dict[str, Any]:
    return build_unified_graph_assets(force=force)
