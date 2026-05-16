import hashlib
import json
import math
import os
import re
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

from kg.kg_query import query_client
from kg.unified_graph_builder import ensure_unified_graph_assets

KG_DATA_DIR = "./data/kg_data"
PROJECT_INDEX_DIR = "./data/corpus/project_indices"
_CHUNK_SPLIT_RE = re.compile(r"(\[第\d+页\])")
_TOKEN_RE = re.compile("[\u4e00-\u9fffA-Za-z0-9_/\-]{2,32}")
_NORMALIZE_KEY_RE = re.compile(r"[^0-9A-Za-z\u4e00-\u9fff]+")
_QUERY_STOPWORDS = {
    "请帮",
    "帮我",
    "请你",
    "一下",
    "一下子",
    "这个",
    "那个",
    "这里",
    "这一",
    "这段",
    "这一段",
    "这页",
    "这一页",
    "当前",
    "现在",
    "问题",
    "分析",
    "判断",
    "看看",
    "告诉",
    "一下子",
}
_DISPLAY_QUERY_TERMS = {
    "市场",
    "用户",
    "场景",
    "竞品",
    "替代",
    "渠道",
    "切口",
    "规模",
    "财务",
    "收入",
    "成本",
    "毛利",
    "回本",
    "现金流",
    "定价",
    "单价",
    "盈利",
    "付费",
    "逻辑",
    "证据",
    "表达",
    "润色",
    "改写",
    "重写",
    "ltv",
    "cac",
}
_KG_CACHE: Dict[str, Any] = {"stamp": "", "index": None}
_PROJECT_CACHE: Dict[str, Any] = {}


def _safe_text(value: Any) -> str:
    return str(value or "").strip()


def _normalize_track(track: str) -> str:
    value = _safe_text(track)
    return value or "所有赛道"


def _dir_stamp(path: str) -> str:
    if not os.path.exists(path):
        return ""
    stamps: List[str] = []
    for name in sorted(os.listdir(path)):
        if not name.endswith(".json"):
            continue
        full = os.path.join(path, name)
        try:
            stamps.append(f"{name}:{int(os.path.getmtime(full))}:{int(os.path.getsize(full))}")
        except Exception:
            continue
    return "|".join(stamps)


def _tokenize(text: str) -> List[str]:
    raw = _safe_text(text)
    if not raw:
        return []
    tokens: List[str] = []
    seen = set()
    for token in _TOKEN_RE.findall(raw.lower()):
        token = token.strip()
        if len(token) < 2:
            continue
        if token not in seen:
            tokens.append(token)
            seen.add(token)
        if re.fullmatch(r"[\u4e00-\u9fff]+", token):
            for size in (2, 3):
                if len(token) <= size:
                    continue
                for idx in range(0, len(token) - size + 1):
                    gram = token[idx : idx + size]
                    if gram not in seen:
                        tokens.append(gram)
                        seen.add(gram)
    return tokens[:1200]


def _track_match(item_track: str, query_track: str) -> bool:
    current = _normalize_track(item_track)
    query = _normalize_track(query_track)
    if query in {"所有赛道", "未分类"}:
        return True
    return current in {"", query, "所有赛道", "未分类"}


def _normalize_key(value: Any) -> str:
    return _NORMALIZE_KEY_RE.sub("", _safe_text(value)).lower()


def _query_terms(query: str, *, limit: int = 24) -> List[str]:
    terms: List[str] = []
    seen = set()
    for token in _tokenize(query):
        cleaned = token.strip().lower()
        if not cleaned or cleaned in seen or cleaned in _QUERY_STOPWORDS:
            continue
        if cleaned.isdigit():
            continue
        seen.add(cleaned)
        terms.append(cleaned)
    return terms[:limit]


def _contains_term(text: str, term: str) -> bool:
    if not text or not term:
        return False
    if term in text:
        return True
    return _normalize_key(term) and _normalize_key(term) in _normalize_key(text)


def _term_hit_count(text: str, terms: List[str]) -> int:
    lowered = str(text or "").lower()
    count = 0
    for term in terms:
        if _contains_term(lowered, term):
            count += 1
    return count


def _matched_terms(text: str, terms: List[str], limit: int = 4) -> List[str]:
    lowered = str(text or "").lower()
    rows: List[str] = []
    for term in terms:
        if len(term) < 4 and term not in _DISPLAY_QUERY_TERMS:
            continue
        if _contains_term(lowered, term):
            rows.append(term)
        if len(rows) >= limit:
            break
    return rows


def _kg_preferred_types(query: str) -> List[str]:
    raw = _safe_text(query).lower()
    if any(token in raw for token in ["财务", "收入", "成本", "毛利", "回本", "现金流", "定价", "单价", "盈利", "付费方", "单位经济", "ltv", "cac"]):
        return ["projectchunk", "projectsection", "hypernode", "hyperedge", "projectprofile", "case", "rubricdimension", "playbook", "task", "method", "rule", "concept"]
    if any(token in raw for token in ["市场", "用户", "场景", "竞品", "替代", "渠道", "切口", "规模"]):
        return ["projectchunk", "projectsection", "hypernode", "hyperedge", "projectprofile", "case", "playbook", "method", "concept", "rule", "task"]
    if any(token in raw for token in ["逻辑", "矛盾", "因果", "自洽", "打架", "证据"]):
        return ["projectchunk", "projectsection", "hyperedge", "hypernode", "rule", "rubricdimension", "task", "playbook", "method", "case", "concept"]
    if any(token in raw for token in ["润色", "改写", "重写", "表达", "表述", "改稿"]):
        return ["projectchunk", "playbook", "case", "method", "concept", "task", "rule"]
    return ["projectchunk", "hyperedge", "hypernode", "projectprofile", "projectsection", "rubricdimension", "case", "playbook", "method", "concept", "task", "rule", "evidence", "rubricitem"]


def _type_bonus(node_type: str, preferred_types: List[str]) -> float:
    current = _safe_text(node_type).lower()
    if current not in preferred_types:
        return 0.0
    idx = preferred_types.index(current)
    return max(0.0, 0.08 - idx * 0.01)


def _mapping_origin_bonus(origin: str) -> float:
    current = _safe_text(origin)
    if current == "submission_runtime":
        return 0.085
    if current == "hypergraph_manual":
        return 0.075
    if current == "manual_excel":
        return 0.07
    if current == "organized_local_text":
        return 0.055
    if current == "user_directory":
        return 0.035
    if current == "rubric_config":
        return 0.03
    if current == "award_mapping":
        return 0.04
    if current == "system_builtin":
        return 0.03
    if current == "system_generated":
        return 0.015
    if current == "system_derived":
        return 0.02
    return 0.0


def _quality_bonus(payload: Dict[str, Any]) -> float:
    try:
        quality = float(payload.get("quality_score", 0.0) or 0.0)
    except Exception:
        quality = 0.0
    return min(0.05, max(0.0, quality / 2200.0))


def _content_excerpt(payload: Dict[str, Any], *, limit: int = 260) -> str:
    for key in ("source_excerpt", "content", "evidence_anchor", "node_value", "evidence", "summary", "detail"):
        value = re.sub(r"\s+", " ", _safe_text(payload.get(key))).strip()
        if value:
            return value[:limit].rstrip()
    return ""


def _content_grounding_bonus(node_type: str, payload: Dict[str, Any]) -> float:
    current_type = _safe_text(node_type).lower()
    has_original_text = bool(_safe_text(payload.get("content")) or _safe_text(payload.get("source_excerpt")))
    has_anchor = bool(_safe_text(payload.get("evidence_anchor")) or _safe_text(payload.get("node_value")))
    if current_type == "projectchunk" and has_original_text:
        return 0.18
    if current_type == "projectsection" and has_original_text:
        return 0.11
    if current_type in {"hypernode", "hyperedge"} and has_anchor:
        return 0.08
    if current_type in {"hypernode", "hyperedge"} and not has_anchor:
        return -0.06
    return 0.0


@dataclass
class VectorDoc:
    doc_id: str
    text: str
    payload: Dict[str, Any]


class SimpleVectorIndex:
    def __init__(self, docs: List[VectorDoc]):
        self.docs = docs
        self.idf: Dict[str, float] = {}
        self.vectors: List[Dict[str, float]] = []
        self._build()

    def _build(self) -> None:
        doc_tokens: List[List[str]] = []
        doc_freq: Dict[str, int] = {}
        for doc in self.docs:
            tokens = _tokenize(doc.text)
            doc_tokens.append(tokens)
            for token in set(tokens):
                doc_freq[token] = doc_freq.get(token, 0) + 1
        total_docs = max(1, len(self.docs))
        self.idf = {
            token: math.log(1.0 + (total_docs + 1.0) / (freq + 1.0)) + 1.0
            for token, freq in doc_freq.items()
        }
        self.vectors = [self._vectorize(tokens) for tokens in doc_tokens]

    def _vectorize(self, tokens: List[str]) -> Dict[str, float]:
        if not tokens:
            return {}
        counts: Dict[str, int] = {}
        for token in tokens:
            counts[token] = counts.get(token, 0) + 1
        total = float(sum(counts.values()) or 1.0)
        vector: Dict[str, float] = {}
        norm = 0.0
        for token, count in counts.items():
            weight = (count / total) * self.idf.get(token, 1.0)
            vector[token] = weight
            norm += weight * weight
        norm = math.sqrt(norm) or 1.0
        return {token: weight / norm for token, weight in vector.items()}

    def search(
        self,
        query: str,
        *,
        top_k: int = 5,
        filter_fn=None,
    ) -> List[Dict[str, Any]]:
        query_vector = self._vectorize(_tokenize(query))
        if not query_vector:
            return []
        rows: List[Dict[str, Any]] = []
        for idx, doc in enumerate(self.docs):
            if filter_fn and not filter_fn(doc.payload):
                continue
            score = 0.0
            vector = self.vectors[idx]
            for token, weight in query_vector.items():
                score += weight * vector.get(token, 0.0)
            if score <= 0.0:
                continue
            rows.append({"score": round(score, 6), "doc_id": doc.doc_id, "text": doc.text, "payload": doc.payload})
        rows.sort(key=lambda item: item.get("score", 0.0), reverse=True)
        return rows[: max(1, min(top_k, 20))]


def _kg_doc_text(node_type: str, item: Dict[str, Any]) -> str:
    aliases = item.get("aliases", [])
    if isinstance(aliases, list):
        alias_text = " ".join([_safe_text(value) for value in aliases if _safe_text(value)])
    else:
        alias_text = _safe_text(aliases)
    rows = [
        node_type,
        _safe_text(item.get("name")),
        alias_text,
        _safe_text(item.get("detail")),
        _safe_text(item.get("summary")),
        _safe_text(item.get("description")),
        _safe_text(item.get("definition")),
        _safe_text(item.get("evidence")),
        _safe_text(item.get("common_mistake")),
        _safe_text(item.get("fix_strategy")),
        _safe_text(item.get("concepts")),
        _safe_text(item.get("award_level")),
        _safe_text(item.get("material_type")),
        _safe_text(item.get("rule_summary")),
        _safe_text(item.get("hit_rules")),
        _safe_text(item.get("goal")),
        _safe_text(item.get("acceptance")),
        _safe_text(item.get("rule_id")),
        _safe_text(item.get("example")),
        _safe_text(item.get("severity")),
        _safe_text(item.get("available_materials")),
        _safe_text(item.get("track")),
        _safe_text(item.get("source_file")),
        _safe_text(item.get("project_name")),
        _safe_text(item.get("project_id")),
        _safe_text(item.get("project_scope")),
        _safe_text(item.get("owner_name")),
        _safe_text(item.get("submit_time")),
        _safe_text(item.get("semantic_label")),
        _safe_text(item.get("node_value")),
        _safe_text(item.get("presence")),
        _safe_text(item.get("edge_type")),
        _safe_text(item.get("status")),
        _safe_text(item.get("reason")),
        _safe_text(item.get("related_nodes")),
        _safe_text(item.get("covered_rules")),
        _safe_text(item.get("criteria")),
        _safe_text(item.get("keywords")),
        _safe_text(item.get("risk_keywords")),
        _safe_text(item.get("class_name")),
        _safe_text(item.get("user_name")),
        _safe_text(item.get("student_id")),
        _safe_text(item.get("managed_classes")),
        _safe_text(item.get("section_label")),
        _safe_text(item.get("page")),
        _safe_text(item.get("page_start")),
        _safe_text(item.get("page_end")),
        _safe_text(item.get("content")),
    ]
    return "\n".join([row for row in rows if row])


def _build_kg_docs() -> List[VectorDoc]:
    docs: List[VectorDoc] = []
    allowed_types = {
        "concept",
        "method",
        "case",
        "task",
        "rule",
        "evidence",
        "rubricitem",
        "playbook",
        "hypernode",
        "hyperedge",
        "rubricdimension",
        "projectprofile",
        "projectsection",
        "projectchunk",
        "studentprofile",
        "teacherprofile",
        "classroom",
        "project",
        "metric",
        "mistake",
    }
    for node_type, rows in query_client.local_nodes.items():
        if node_type not in allowed_types:
            continue
        for idx, item in enumerate(rows):
            if not isinstance(item, dict):
                continue
            text = _kg_doc_text(node_type, item)
            if len(text) < 12:
                continue
            payload = dict(item)
            payload["node_type"] = node_type
            docs.append(VectorDoc(doc_id=f"{node_type}:{idx}", text=text, payload=payload))
    return docs


def _kg_index() -> SimpleVectorIndex:
    ensure_unified_graph_assets()
    stamp = _dir_stamp(KG_DATA_DIR)
    cached_stamp = _safe_text(_KG_CACHE.get("stamp"))
    cached_index = _KG_CACHE.get("index")
    if cached_index is not None and stamp == cached_stamp:
        return cached_index
    query_client.refresh_local_cache()
    index = SimpleVectorIndex(_build_kg_docs())
    _KG_CACHE["stamp"] = stamp
    _KG_CACHE["index"] = index
    return index


def search_kg_semantic(
    query: str,
    *,
    track: str = "所有赛道",
    top_k: int = 6,
    allowed_types: Optional[List[str]] = None,
) -> List[Dict[str, Any]]:
    normalized_types = {str(item).strip().lower() for item in (allowed_types or []) if str(item).strip()}
    preferred_types = [item for item in _kg_preferred_types(query) if not normalized_types or item in normalized_types]
    rows = _kg_index().search(
        query,
        top_k=max(top_k * 6, 24),
        filter_fn=lambda payload: (
            (not normalized_types or str(payload.get("node_type", "")).lower() in normalized_types)
            and _track_match(str(payload.get("track", "")), track)
        ),
    )
    query_terms = _query_terms(query, limit=18)
    normalized_query = _normalize_key(query)
    rescored: List[Dict[str, Any]] = []
    fallback_rows: List[Dict[str, Any]] = []
    for row in rows:
        payload = row.get("payload", {}) if isinstance(row.get("payload", {}), dict) else {}
        node_type = _safe_text(payload.get("node_type")).lower()
        name = _safe_text(payload.get("name"))
        summary = _safe_text(payload.get("summary") or payload.get("detail") or payload.get("description"))
        search_blob = _kg_doc_text(node_type, payload)
        vector_score = float(row.get("score", 0.0) or 0.0)
        name_hits = _term_hit_count(name.lower(), query_terms)
        lexical_hits = _term_hit_count(search_blob, query_terms)
        exact_name = 1.0 if normalized_query and _normalize_key(name) == normalized_query else 0.0
        fuzzy_name = 1.0 if (not exact_name and normalized_query and len(normalized_query) >= 4 and normalized_query in _normalize_key(name)) else 0.0
        score = (
            vector_score
            + exact_name * 0.34
            + fuzzy_name * 0.12
            + min(0.26, name_hits * 0.055 + lexical_hits * 0.028)
            + _type_bonus(node_type, preferred_types)
            + _mapping_origin_bonus(payload.get("mapping_origin", ""))
            + _quality_bonus(payload)
            + _content_grounding_bonus(node_type, payload)
            + (0.04 if _normalize_track(payload.get("track", "")) == _normalize_track(track) and _normalize_track(track) not in {"所有赛道", "未分类"} else 0.0)
        )
        matched_terms = _matched_terms(search_blob, query_terms, limit=4)
        source_excerpt = _content_excerpt(payload, limit=260)
        current = {
            "type": node_type.title(),
            "name": name,
            "source_file": _safe_text(payload.get("source_file")),
            "source_excerpt": source_excerpt,
            "source_material_label": _safe_text(payload.get("material_label")),
            "mapping_origin": _safe_text(payload.get("mapping_origin")),
            "track": _safe_text(payload.get("track")),
            "score": score,
            "summary": (summary or source_excerpt)[:220],
            "matched_terms": matched_terms,
        }
        fallback_rows.append(current)
        if query_terms and not matched_terms and exact_name <= 0.0 and vector_score < 0.15:
            continue
        rescored.append(current)
    ordered = rescored or fallback_rows
    ordered.sort(key=lambda item: item.get("score", 0.0), reverse=True)
    result: List[Dict[str, Any]] = []
    for row in ordered[: max(1, min(top_k, 20))]:
        result.append(
            {
                "type": _safe_text(row.get("type")),
                "name": _safe_text(row.get("name")),
                "source_file": _safe_text(row.get("source_file")),
                "source_excerpt": _safe_text(row.get("source_excerpt"))[:260],
                "source_material_label": _safe_text(row.get("source_material_label")),
                "mapping_origin": _safe_text(row.get("mapping_origin")),
                "track": _safe_text(row.get("track")),
                "score": round(float(row.get("score", 0.0) or 0.0), 6),
                "summary": _safe_text(row.get("summary"))[:220],
                "matched_terms": row.get("matched_terms", []) if isinstance(row.get("matched_terms", []), list) else [],
            }
        )
    return result


def split_project_chunks(text: str) -> List[Dict[str, Any]]:
    content = _safe_text(text)
    if not content:
        return []
    return _load_or_build_project_chunks(content)


def _project_text_hash(text: str) -> str:
    return hashlib.sha1(str(text or "").encode("utf-8", errors="ignore")).hexdigest()


def _extract_page_no(label: str) -> int:
    match = re.search(r"\[第(\d{1,4})页\]", str(label or ""))
    return int(match.group(1)) if match else 0


def _clean_block_text(text: str) -> str:
    cleaned = re.sub(r"\s+", " ", _safe_text(text))
    return cleaned.strip()


def _project_cache_path(content_hash: str) -> str:
    return os.path.join(PROJECT_INDEX_DIR, f"{content_hash}.json")


def _split_into_sentences(text: str) -> List[str]:
    raw = _clean_block_text(text)
    if not raw:
        return []
    rows = [
        item.strip()
        for item in re.split(r"(?<=[。！？；.!?;])\s+|(?<=\))\s+|(?<=\])\s+", raw)
        if item.strip()
    ]
    return rows or [raw]


def _window_sentences(sentences: List[str], *, chunk_size: int, overlap: int) -> List[str]:
    if not sentences:
        return []
    chunks: List[str] = []
    current: List[str] = []
    current_len = 0
    for sentence in sentences:
        sentence_len = len(sentence)
        if current and current_len + sentence_len + 1 > chunk_size:
            chunks.append(" ".join(current).strip())
            overlap_chars = 0
            overlap_rows: List[str] = []
            for row in reversed(current):
                overlap_rows.insert(0, row)
                overlap_chars += len(row) + 1
                if overlap_chars >= overlap:
                    break
            current = overlap_rows[:]
            current_len = sum(len(row) + 1 for row in current)
        current.append(sentence)
        current_len += sentence_len + 1
    if current:
        chunks.append(" ".join(current).strip())
    return [item for item in chunks if len(item) >= 30]


def _split_long_text(text: str, *, chunk_size: int = 920, overlap: int = 220) -> List[str]:
    raw = _clean_block_text(text)
    if not raw:
        return []
    if len(raw) <= chunk_size:
        return [raw]
    paragraph_rows = [item.strip() for item in re.split(r"(?:\n\s*\n+|(?<=[。！？；.!?;]))\s+", str(text or "")) if item.strip()]
    candidate_chunks: List[str] = []
    bucket: List[str] = []
    bucket_len = 0
    for row in paragraph_rows:
        clean_row = _clean_block_text(row)
        if not clean_row:
            continue
        if len(clean_row) > chunk_size:
            if bucket:
                candidate_chunks.append(" ".join(bucket).strip())
                bucket = []
                bucket_len = 0
            candidate_chunks.extend(_window_sentences(_split_into_sentences(clean_row), chunk_size=chunk_size, overlap=overlap))
            continue
        if bucket and bucket_len + len(clean_row) + 1 > chunk_size:
            candidate_chunks.append(" ".join(bucket).strip())
            overlap_text = " ".join(bucket)
            overlap_tail = overlap_text[-overlap:].strip()
            bucket = [overlap_tail] if overlap_tail else []
            bucket_len = len(overlap_tail)
        bucket.append(clean_row)
        bucket_len += len(clean_row) + 1
    if bucket:
        candidate_chunks.append(" ".join(bucket).strip())
    if not candidate_chunks:
        candidate_chunks = _window_sentences(_split_into_sentences(raw), chunk_size=chunk_size, overlap=overlap)
    return [item for item in candidate_chunks if len(item) >= 30]


def _parse_project_blocks(content: str) -> List[Dict[str, Any]]:
    blocks: List[Dict[str, Any]] = []
    if "[第" in content and "页]" in content:
        parts = _CHUNK_SPLIT_RE.split(content)
        current_label = "正文"
        current_body: List[str] = []
        for part in parts:
            item = _safe_text(part)
            if not item:
                continue
            if re.fullmatch(r"\[第\d+页\]", item):
                if current_body:
                    body = "\n".join(current_body).strip()
                    if body:
                        blocks.append({"label": current_label, "page": _extract_page_no(current_label), "text": body})
                    current_body = []
                current_label = item
                continue
            current_body.append(item)
        if current_body:
            body = "\n".join(current_body).strip()
            if body:
                blocks.append({"label": current_label, "page": _extract_page_no(current_label), "text": body})
    else:
        paragraphs = [item.strip() for item in re.split(r"\n\s*\n+", content) if item.strip()]
        if not paragraphs:
            paragraphs = [content]
        for idx, block in enumerate(paragraphs, start=1):
            blocks.append({"label": f"片段{idx}", "page": 0, "text": block})
    return blocks


def _build_project_chunks(content: str) -> List[Dict[str, Any]]:
    blocks = _parse_project_blocks(content)
    chunks: List[Dict[str, Any]] = []
    seen = set()

    def append_chunk(label: str, text: str, *, page_start: int = 0, page_end: int = 0, chunk_type: str = "page") -> None:
        snippet = _clean_block_text(text)
        if len(snippet) < 30:
            return
        key = (str(page_start), str(page_end), label, snippet[:180])
        if key in seen:
            return
        seen.add(key)
        chunks.append(
            {
                "label": label,
                "text": snippet,
                "page_start": int(page_start or 0),
                "page_end": int(page_end or 0),
                "chunk_type": chunk_type,
            }
        )

    for block in blocks:
        label = _safe_text(block.get("label"))
        body = _safe_text(block.get("text"))
        page_no = int(block.get("page", 0) or 0)
        for idx, piece in enumerate(_split_long_text(body, chunk_size=900, overlap=220), start=1):
            suffix = f"-段{idx}" if len(body) > 900 else ""
            append_chunk(f"{label}{suffix}", piece, page_start=page_no, page_end=page_no, chunk_type="page")

    if any(int(item.get("page", 0) or 0) > 0 for item in blocks):
        total = len(blocks)
        for idx, block in enumerate(blocks):
            page_no = int(block.get("page", 0) or 0)
            if page_no <= 0:
                continue
            prev_text = _safe_text(blocks[idx - 1].get("text"))[-260:] if idx - 1 >= 0 else ""
            current_text = _safe_text(block.get("text"))
            next_text = _safe_text(blocks[idx + 1].get("text"))[:260] if idx + 1 < total else ""
            window_rows = []
            if prev_text:
                prev_page = int(blocks[idx - 1].get("page", 0) or 0)
                window_rows.append(f"[第{prev_page}页] {prev_text}")
            window_rows.append(f"[第{page_no}页] {current_text}")
            if next_text:
                next_page = int(blocks[idx + 1].get("page", 0) or 0)
                window_rows.append(f"[第{next_page}页] {next_text}")
            window_text = "\n".join(window_rows)
            for part_idx, piece in enumerate(_split_long_text(window_text, chunk_size=1300, overlap=260), start=1):
                append_chunk(
                    f"[第{page_no}页]-窗{part_idx}",
                    piece,
                    page_start=max(1, page_no - 1),
                    page_end=page_no + 1,
                    chunk_type="window",
                )

    if not chunks:
        for idx, piece in enumerate(_split_long_text(content, chunk_size=900, overlap=220), start=1):
            append_chunk(f"片段{idx}", piece, chunk_type="plain")
    return chunks


def _load_or_build_project_chunks(content: str) -> List[Dict[str, Any]]:
    content_hash = _project_text_hash(content)
    cached = _PROJECT_CACHE.get(content_hash)
    if isinstance(cached, dict) and isinstance(cached.get("chunks"), list):
        return cached["chunks"]

    path = _project_cache_path(content_hash)
    if os.path.exists(path):
        try:
            payload = json.loads(open(path, "r", encoding="utf-8").read())
            rows = payload.get("chunks", []) if isinstance(payload, dict) else []
            if isinstance(rows, list) and rows:
                _PROJECT_CACHE[content_hash] = {"chunks": rows, "index": None}
                return rows
        except Exception:
            pass

    rows = _build_project_chunks(content)
    os.makedirs(PROJECT_INDEX_DIR, exist_ok=True)
    try:
        with open(path, "w", encoding="utf-8") as file:
            json.dump({"content_hash": content_hash, "chunks": rows}, file, ensure_ascii=False, indent=2)
    except Exception:
        pass
    _PROJECT_CACHE[content_hash] = {"chunks": rows, "index": None}
    return rows


def _project_index(text: str) -> Tuple[List[Dict[str, Any]], SimpleVectorIndex]:
    content = _safe_text(text)
    content_hash = _project_text_hash(content)
    rows = _load_or_build_project_chunks(content)
    cached = _PROJECT_CACHE.get(content_hash, {})
    cached_index = cached.get("index")
    if cached_index is not None:
        return rows, cached_index
    docs = [VectorDoc(doc_id=f"chunk:{idx}", text=item["text"], payload=item) for idx, item in enumerate(rows)]
    index = SimpleVectorIndex(docs)
    _PROJECT_CACHE[content_hash] = {"chunks": rows, "index": index}
    return rows, index


def _keyword_hit_count(text: str, keywords: List[str]) -> int:
    raw = str(text or "").lower()
    count = 0
    for keyword in keywords:
        token = str(keyword or "").strip().lower()
        if not token:
            continue
        if token in raw:
            count += 1
    return count


def search_project_semantic(
    text: str,
    query: str,
    *,
    extra_keywords: Optional[List[str]] = None,
    top_k: int = 6,
) -> List[Dict[str, Any]]:
    content = _safe_text(text)
    if not content:
        return []
    chunks, index = _project_index(content)
    if not chunks:
        return []
    keywords = [_safe_text(query)] + [_safe_text(item) for item in (extra_keywords or []) if _safe_text(item)]
    composed_query = " ".join([item for item in keywords if item])
    rows = index.search(composed_query, top_k=max(top_k * 3, 12))
    result: List[Dict[str, Any]] = []
    rescored: List[Dict[str, Any]] = []
    for row in rows:
        payload = row.get("payload", {}) if isinstance(row.get("payload", {}), dict) else {}
        snippet = _safe_text(payload.get("text"))
        lexical_hits = _keyword_hit_count(snippet, keywords[:12])
        bonus = min(0.18, lexical_hits * 0.025)
        page_start = int(payload.get("page_start", 0) or 0)
        page_end = int(payload.get("page_end", 0) or 0)
        rescored.append(
            {
                "label": _safe_text(payload.get("label")),
                "text": snippet,
                "score": float(row.get("score", 0.0) or 0.0) + bonus,
                "page_start": page_start,
                "page_end": page_end,
                "chunk_type": _safe_text(payload.get("chunk_type")),
            }
        )
    rescored.sort(key=lambda item: item.get("score", 0.0), reverse=True)
    for row in rescored[: max(1, min(top_k, 20))]:
        result.append(
            {
                "label": _safe_text(row.get("label")),
                "text": _safe_text(row.get("text")),
                "score": round(float(row.get("score", 0.0) or 0.0), 6),
                "page_start": int(row.get("page_start", 0) or 0),
                "page_end": int(row.get("page_end", 0) or 0),
                "chunk_type": _safe_text(row.get("chunk_type")),
            }
        )
    return result
