"""
知识图谱增强搜索模块
支持语义检索、类型筛选、相关性排序
"""
import json
import os
import re
from typing import Any, Dict, List, Optional, Tuple
from collections import defaultdict

from kg.kg_query import KGQueryClient, query_client
from kg.vector_retrieval import search_kg_semantic, _kg_index, _tokenize, _normalize_key

KG_DATA_DIR = "./data/kg_data"

# 节点类型映射
NODE_TYPE_LABELS = {
    "concept": "概念",
    "method": "方法", 
    "case": "案例",
    "task": "任务",
    "rule": "规则",
    "playbook": " playbook",
    "evidence": "证据",
    "rubricitem": "评分项",
    "hypernode": "语义节点",
    "hyperedge": "超边",
    "rubricdimension": "评分维度",
    "projectprofile": "项目",
    "projectsection": "项目章节",
    "projectchunk": "项目片段",
}

# 停用词
_STOPWORDS = {
    "请", "帮", "我", "你", "一下", "这个", "那个", "这里", "当前", "现在",
    "问题", "分析", "判断", "看看", "告诉", "如何", "怎样", "怎么", "什么"
}


def _safe_text(value: Any) -> str:
    return str(value or "").strip()


def _normalize_track(track: str) -> str:
    value = _safe_text(track)
    return value or "所有赛道"


def _track_match(item_track: str, query_track: str) -> bool:
    current = _normalize_track(item_track)
    query = _normalize_track(query_track)
    if query in {"所有赛道", "未分类", ""}:
        return True
    return current in {"", query, "所有赛道", "未分类"}


def _extract_search_terms(question: str, limit: int = 16) -> List[str]:
    """从问题中提取有意义的检索词"""
    terms: List[str] = []
    seen = set()
    for token in _tokenize(question):
        cleaned = token.strip().lower()
        if not cleaned or len(cleaned) < 2:
            continue
        if cleaned in seen or cleaned in _STOPWORDS:
            continue
        if cleaned.isdigit():
            continue
        seen.add(cleaned)
        terms.append(cleaned)
    return terms[:limit]


def _name_match_score(candidate: Any, query: Any) -> int:
    """计算名称匹配分数"""
    current = str(candidate or "").strip()
    target = str(query or "").strip()
    if not current or not target:
        return 0
    if current == target:
        return 4
    current_norm = re.sub(r"[^0-9A-Za-z\u4e00-\u9fff]+", "", current.lower())
    target_norm = re.sub(r"[^0-9A-Za-z\u4e00-\u9fff]+", "", target.lower())
    if not current_norm or not target_norm:
        return 0
    if current_norm == target_norm:
        return 3
    if len(target_norm) >= 4 and target_norm in current_norm:
        return 2
    if len(current_norm) >= 4 and current_norm in target_norm:
        return 1
    return 0


def search_kg_nodes(
    query: str,
    *,
    node_types: Optional[List[str]] = None,
    track: str = "所有赛道",
    top_k: int = 10,
    include_relations: bool = True,
    project_name: Optional[str] = None
) -> Dict[str, Any]:
    """
    统一的 KG 节点搜索接口
    
    Args:
        query: 搜索查询
        node_types: 节点类型筛选，如 ["case", "concept"]
        track: 赛道筛选
        top_k: 返回结果数量
        include_relations: 是否包含关联关系
        project_name: 项目名称筛选，用于限定搜索范围
    
    Returns:
        {
            "total": int,
            "results": [...],
            "by_type": {...}
        }
    """
    if not query or not query.strip():
        return {"total": 0, "results": [], "by_type": {}}
    
    query = query.strip()
    query_lower = query.lower()
    search_terms = _extract_search_terms(query)
    
    # 如果指定了项目名称，提取项目名称关键词用于过滤
    project_filter_keywords = set()
    if project_name and project_name.strip():
        project_filter_keywords = set(_extract_search_terms(project_name))
    
    # 标准化节点类型
    normalized_types = None
    if node_types:
        normalized_types = set()
        for nt in node_types:
            nt_clean = _safe_text(nt).lower().strip()
            if nt_clean in NODE_TYPE_LABELS:
                normalized_types.add(nt_clean)
            # 别名映射
            for key, label in NODE_TYPE_LABELS.items():
                if label == nt_clean or key == nt_clean.replace(" ", ""):
                    normalized_types.add(key)
    
    # 1. 语义检索
    semantic_results = search_kg_semantic(
        query,
        track=track,
        top_k=top_k * 3,
        allowed_types=list(normalized_types) if normalized_types else None
    )
    
    # 2. 词法检索（备用）
    lexical_results = _lexical_search(query, normalized_types, track, top_k * 2)
    
    # 合并去重
    seen = {}
    merged: List[Dict[str, Any]] = []
    
    for item in semantic_results:
        name = _safe_text(item.get("name"))
        if not name:
            continue
        key = name.lower()
        if key not in seen:
            seen[key] = len(merged)
            item["match_source"] = "semantic"
            merged.append(item)
        else:
            # 合并 matched_terms
            existing = merged[seen[key]]
            existing_terms = set(existing.get("matched_terms", []))
            existing_terms.update(item.get("matched_terms", []))
            existing["matched_terms"] = list(existing_terms)[:4]
    
    for item in lexical_results:
        name = _safe_text(item.get("name"))
        if not name:
            continue
        key = name.lower()
        if key not in seen:
            seen[key] = len(merged)
            item["match_source"] = "lexical"
            merged.append(item)
    
    # 3. 排序
    def rank_item(item: Dict[str, Any]) -> Tuple[int, float, int]:
        node_type = _safe_text(item.get("type", "")).lower()
        match_source = _safe_text(item.get("match_source", ""))
        
        # 优先级：semantic > lexical
        source_rank = 0 if match_source == "semantic" else 1
        
        # 类型偏好：case > concept > method > rule > 其他
        type_rank_map = {
            "case": 0, "concept": 1, "method": 2, "rule": 3,
            "playbook": 4, "task": 5, "hypernode": 6, "hyperedge": 7
        }
        type_rank = type_rank_map.get(node_type, 8)
        
        # 分数
        score = float(item.get("score", 0.0) or 0.0)
        
        return (source_rank, type_rank, -score)
    
    merged.sort(key=rank_item)
    
    # 4. 如果指定了项目名称，进行过滤
    if project_filter_keywords:
        filtered_results = []
        for item in merged:
            # 检查节点是否属于指定项目
            # 检查 name, project_name, source_file, summary 等字段
            item_text = " ".join([
                _safe_text(item.get("name", "")),
                _safe_text(item.get("project_name", "")),
                _safe_text(item.get("source_file", "")),
                _safe_text(item.get("summary", ""))
            ]).lower()
            
            # 如果项目名称关键词出现在节点信息中，则保留
            if any(kw in item_text for kw in project_filter_keywords):
                filtered_results.append(item)
        
        final_results = filtered_results[:top_k]
    else:
        # 4. 限制结果
        final_results = merged[:top_k]
    
    # 5. 添加关联关系
    if include_relations:
        for item in final_results:
            name = _safe_text(item.get("name"))
            node_type = _safe_text(item.get("type", "")).lower()
            relations = []
            
            # 查询关联关系
            for rel in query_client.query_relation(name, None, track)[:6]:
                rel_type = _safe_text(rel.get("relation_type", ""))
                target = _safe_text(rel.get("target", ""))
                if target and target != name:
                    relations.append({
                        "type": rel_type,
                        "target": target
                    })
            
            item["relations"] = relations
    
    # 6. 按类型分组
    by_type: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for item in final_results:
        node_type = _safe_text(item.get("type", "")).lower()
        by_type[node_type].append(item)
    
    return {
        "total": len(final_results),
        "query": query,
        "results": final_results,
        "by_type": dict(by_type),
        "search_terms": search_terms
    }


def _lexical_search(
    query: str,
    node_types: Optional[set],
    track: str,
    limit: int
) -> List[Dict[str, Any]]:
    """基于词法的搜索"""
    results: List[Dict[str, Any]] = []
    search_terms = _extract_search_terms(query)
    
    if not search_terms:
        # 直接用query匹配名称
        search_terms = [query.strip().lower()]
    
    for node_type, items in query_client.local_nodes.items():
        if node_types and node_type not in node_types:
            continue
            
        for item in items:
            if not isinstance(item, dict):
                continue
            if not _track_match(_safe_text(item.get("track", "")), track):
                continue
                
            name = _safe_text(item.get("name", ""))
            if not name:
                continue
                
            # 计算匹配分数
            best_score = 0
            matched_terms = []
            
            for term in search_terms:
                score = _name_match_score(name, term)
                if score > best_score:
                    best_score = score
                    if score >= 2:
                        matched_terms.append(term)
            
            # 名称匹配度高
            if best_score >= 2:
                # 检查摘要/描述中的匹配
                summary = " ".join([
                    _safe_text(item.get("summary", "")),
                    _safe_text(item.get("detail", "")),
                    _safe_text(item.get("description", ""))
                ])
                
                summary_hits = []
                for term in search_terms:
                    if term in summary.lower():
                        summary_hits.append(term)
                
                total_score = best_score * 0.6 + len(matched_terms) * 0.2 + len(summary_hits) * 0.2
                
                results.append({
                    "type": node_type.title(),
                    "name": name,
                    "source_file": _safe_text(item.get("source_file", "")),
                    "mapping_origin": _safe_text(item.get("mapping_origin", "")),
                    "track": _safe_text(item.get("track", "")),
                    "score": min(total_score, 3.0),
                    "summary": _safe_text(item.get("summary", ""))[:200],
                    "matched_terms": matched_terms[:4]
                })
    
    # 按分数排序
    results.sort(key=lambda x: -x.get("score", 0.0))
    return results[:limit]


def get_node_types() -> List[Dict[str, str]]:
    """获取所有可用的节点类型"""
    types = []
    for key, label in NODE_TYPE_LABELS.items():
        count = len(query_client.local_nodes.get(key, []))
        types.append({
            "type": key,
            "label": label,
            "count": count
        })
    return types


# 导出便捷函数
def search_cases(query: str, track: str = "所有赛道", top_k: int = 5) -> List[Dict[str, Any]]:
    """搜索案例"""
    result = search_kg_nodes(query, node_types=["case"], track=track, top_k=top_k)
    return result.get("results", [])


def search_concepts(query: str, track: str = "所有赛道", top_k: int = 5) -> List[Dict[str, Any]]:
    """搜索概念"""
    result = search_kg_nodes(query, node_types=["concept"], track=track, top_k=top_k)
    return result.get("results", [])


def search_methods(query: str, track: str = "所有赛道", top_k: int = 5) -> List[Dict[str, Any]]:
    """搜索方法"""
    result = search_kg_nodes(query, node_types=["method"], track=track, top_k=top_k)
    return result.get("results", [])
