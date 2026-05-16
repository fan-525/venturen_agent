"""
知识图谱质量诊断模块
检测图谱覆盖率、孤立节点、缺失关系等问题
"""
import json
import os
from typing import Any, Dict, List, Optional, Tuple
from collections import defaultdict

from kg.kg_query import query_client
from kg.unified_graph_builder import ensure_unified_graph_assets

KG_DATA_DIR = "./data/kg_data"

# 核心节点类型及其重要性
CORE_NODE_TYPES = {
    "concept": {"weight": 0.9, "description": "概念定义"},
    "method": {"weight": 0.85, "description": "方法论"},
    "case": {"weight": 0.95, "description": "获奖案例"},
    "rule": {"weight": 0.8, "description": "评分规则"},
    "hypernode": {"weight": 0.75, "description": "语义节点"},
    "hyperedge": {"weight": 0.7, "description": "超边结构"},
}

# 赛道分类
TRACKS = ["互联网+", "挑战杯", "世纪杯", "创新创业", "所有赛道"]


def _safe_text(value: Any) -> str:
    return str(value or "").strip()


def get_kg_overview() -> Dict[str, Any]:
    """获取图谱概览统计"""
    ensure_unified_graph_assets()
    
    node_counts = {}
    relation_counts = {}
    total_nodes = 0
    total_relations = 0
    
    if not os.path.exists(KG_DATA_DIR):
        return {
            "node_counts": {},
            "relation_counts": {},
            "total_nodes": 0,
            "total_relations": 0,
            "status": "no_data"
        }
    
    for filename in os.listdir(KG_DATA_DIR):
        if not filename.endswith(".json"):
            continue
        
        path = os.path.join(KG_DATA_DIR, filename)
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
        except Exception:
            continue
        
        key = filename.replace(".json", "")
        
        if "_relation" in key:
            rows = data if isinstance(data, list) else []
            relation_counts[key.replace("_relation", "")] = len(rows)
            total_relations += len(rows)
        else:
            rows = data if isinstance(data, list) else []
            node_counts[key] = len(rows)
            total_nodes += len(rows)
    
    return {
        "node_counts": node_counts,
        "relation_counts": relation_counts,
        "total_nodes": total_nodes,
        "total_relations": total_relations,
        "status": "ok"
    }


def diagnose_coverage() -> Dict[str, Any]:
    """诊断节点覆盖率问题"""
    overview = get_kg_overview()
    node_counts = overview.get("node_counts", {})
    
    issues = []
    recommendations = []
    
    # 检查每种核心节点类型的覆盖率
    for node_type, meta in CORE_NODE_TYPES.items():
        count = node_counts.get(node_type, 0)
        weight = meta["weight"]
        description = meta["description"]
        
        # 基于权重设定阈值
        if weight >= 0.9:
            threshold = 50
            status = "excellent" if count >= threshold else ("warning" if count >= threshold * 0.5 else "critical")
        elif weight >= 0.8:
            threshold = 30
            status = "excellent" if count >= threshold else ("warning" if count >= threshold * 0.5 else "critical")
        elif weight >= 0.7:
            threshold = 20
            status = "excellent" if count >= threshold else ("warning" if count >= threshold * 0.5 else "critical")
        else:
            threshold = 10
            status = "excellent" if count >= threshold else ("warning" if count >= threshold * 0.5 else "critical")
        
        if status != "excellent":
            issues.append({
                "type": node_type,
                "description": description,
                "current_count": count,
                "recommended_min": threshold,
                "status": status,
                "severity": "high" if status == "critical" else "medium"
            })
            
            if count == 0:
                recommendations.append({
                    "action": f"添加 {description} 节点",
                    "priority": "high",
                    "suggestion": f"当前缺少 {description}，建议从现有案例/文档中提取"
                })
            elif count < threshold * 0.5:
                recommendations.append({
                    "action": f"扩充 {description} 节点",
                    "priority": "high",
                    "suggestion": f"当前 {description} 仅有 {count} 个，建议至少补充到 {threshold} 个"
                })
            else:
                recommendations.append({
                    "action": f"优化 {description} 节点",
                    "priority": "medium",
                    "suggestion": f"{description} 数量为 {count}，可以继续优化质量"
                })
    
    return {
        "issues": issues,
        "recommendations": recommendations,
        "overall_score": calculate_quality_score(overview)
    }


def diagnose_orphan_nodes() -> Dict[str, Any]:
    """检测孤立节点（没有关系的节点）- 优化版本：使用缓存避免重复查询"""
    orphan_nodes = []
    checked_names = set()  # 缓存已检查的节点名称
    
    # 检查每种节点类型
    for node_type, items in query_client.local_nodes.items():
        if node_type.endswith("_relation"):
            continue
            
        for item in items:
            if not isinstance(item, dict):
                continue
                
            name = _safe_text(item.get("name", ""))
            if not name or name in checked_names:
                continue
            
            checked_names.add(name)
            
            # 批量查询关系（检查一次）
            relations = query_client.query_relation(name)
            
            if not relations or len(relations) == 0:
                track = _safe_text(item.get("track", ""))
                source = _safe_text(item.get("source_file", ""))
                orphan_nodes.append({
                    "name": name,
                    "type": node_type,
                    "track": track,
                    "source": source,
                    "relation_count": 0
                })
    
    # 按类型分组
    by_type = defaultdict(list)
    for node in orphan_nodes:
        by_type[node["type"]].append(node)
    
    return {
        "total_orphan": len(orphan_nodes),
        "by_type": {k: len(v) for k, v in by_type.items()},
        "nodes": orphan_nodes[:20],  # 限制返回数量为20个
        "suggestion": f"发现 {len(orphan_nodes)} 个孤立节点，建议为这些节点添加关联关系"
    }


def diagnose_relation_density() -> Dict[str, Any]:
    """诊断关系密度"""
    overview = get_kg_overview()
    total_nodes = overview.get("total_nodes", 0)
    total_relations = overview.get("total_relations", 0)
    
    # 计算平均关系数
    avg_relations = total_relations / max(1, total_nodes) if total_nodes > 0 else 0
    
    # 理想情况下，平均每个节点应有 2-5 条关系
    if avg_relations < 1:
        status = "critical"
        suggestion = "关系密度过低，建议增加节点间的关系定义"
    elif avg_relations < 2:
        status = "warning"
        suggestion = "关系密度偏低，可以补充更多关系"
    elif avg_relations <= 5:
        status = "excellent"
        suggestion = "关系密度良好"
    else:
        status = "good"
        suggestion = "关系密度较高，图谱结构丰富"
    
    # 检查关系类型分布
    relation_counts = overview.get("relation_counts", {})
    relation_distribution = {}
    for rel_type, count in relation_counts.items():
        relation_distribution[rel_type] = {
            "count": count,
            "percentage": round(count / max(1, total_relations) * 100, 2) if total_relations > 0 else 0
        }
    
    return {
        "total_relations": total_relations,
        "total_nodes": total_nodes,
        "avg_relations_per_node": round(avg_relations, 2),
        "status": status,
        "distribution": relation_distribution,
        "suggestion": suggestion
    }


def diagnose_track_balance() -> Dict[str, Any]:
    """诊断赛道分布均衡性"""
    track_counts = defaultdict(int)
    track_types = defaultdict(lambda: defaultdict(int))
    
    for node_type, items in query_client.local_nodes.items():
        if node_type.endswith("_relation"):
            continue
            
        for item in items:
            if not isinstance(item, dict):
                continue
            
            track = _safe_text(item.get("track", "")) or "未分类"
            track_counts[track] += 1
            track_types[track][node_type] += 1
    
    total = sum(track_counts.values())
    
    # 检查均衡性
    avg_per_track = total / max(1, len(track_counts))
    balance_issues = []
    
    for track, count in track_counts.items():
        if count < avg_per_track * 0.3 and total > 100:
            balance_issues.append({
                "track": track,
                "count": count,
                "expected_min": round(avg_per_track * 0.3),
                "status": "warning"
            })
    
    return {
        "track_distribution": dict(track_counts),
        "total": total,
        "track_count": len(track_counts),
        "avg_per_track": round(avg_per_track, 1),
        "balance_issues": balance_issues,
        "suggestion": "各赛道分布基本均衡" if not balance_issues else f"发现 {len(balance_issues)} 个赛道分布不足"
    }


def calculate_quality_score(overview: Dict[str, Any]) -> float:
    """计算图谱质量综合分数（0-100）"""
    score = 0.0
    
    # 节点数量得分（30分）
    total_nodes = overview.get("total_nodes", 0)
    if total_nodes >= 500:
        score += 30
    elif total_nodes >= 200:
        score += 20
    elif total_nodes >= 100:
        score += 10
    
    # 关系数量得分（30分）
    total_relations = overview.get("total_relations", 0)
    if total_relations >= 1000:
        score += 30
    elif total_relations >= 500:
        score += 20
    elif total_relations >= 200:
        score += 10
    
    # 节点类型覆盖（20分）
    node_counts = overview.get("node_counts", {})
    covered_types = sum(1 for count in node_counts.values() if count > 0)
    score += min(20, covered_types * 4)
    
    # 关系类型覆盖（20分）
    relation_counts = overview.get("relation_counts", {})
    covered_relations = sum(1 for count in relation_counts.values() if count > 0)
    score += min(20, covered_relations * 5)
    
    return round(score, 1)


def generate_quality_report() -> Dict[str, Any]:
    """生成完整的图谱质量诊断报告"""
    overview = get_kg_overview()
    coverage = diagnose_coverage()
    orphans = diagnose_orphan_nodes()
    relations = diagnose_relation_density()
    tracks = diagnose_track_balance()
    
    # 综合评分
    overall_score = calculate_quality_score(overview)
    
    # 生成优先级建议
    priority_actions = []
    
    # 从覆盖率问题添加
    for issue in coverage.get("issues", []):
        if issue.get("severity") == "high":
            priority_actions.append({
                "priority": "P0",
                "action": issue.get("suggestion", ""),
                "reason": f"{issue.get('description')} 覆盖率不足"
            })
    
    # 从孤立节点添加
    if orphans.get("total_orphan", 0) > 10:
        priority_actions.append({
            "priority": "P1",
            "action": "处理孤立节点",
            "reason": f"发现 {orphans.get('total_orphan')} 个孤立节点"
        })
    
    # 从关系密度添加
    if relations.get("status") == "critical":
        priority_actions.append({
            "priority": "P0",
            "action": "增加关系定义",
            "reason": "关系密度严重不足"
        })
    
    return {
        "summary": {
            "overall_score": overall_score,
            "total_nodes": overview.get("total_nodes", 0),
            "total_relations": overview.get("total_relations", 0),
            "quality_level": "优秀" if overall_score >= 80 else ("良好" if overall_score >= 60 else ("一般" if overall_score >= 40 else "需改进")),
            "recommendation": "图谱质量良好，继续保持" if overall_score >= 60 else "建议优化图谱覆盖率和关系密度"
        },
        "overview": overview,
        "coverage": coverage,
        "orphans": orphans,
        "relation_density": relations,
        "track_balance": tracks,
        "priority_actions": priority_actions[:10],  # 限制返回数量
        "generated_at": "now"
    }


def suggest_improvements() -> List[Dict[str, str]]:
    """基于诊断结果提供改进建议"""
    suggestions = []
    
    # 覆盖率建议
    coverage = diagnose_coverage()
    for issue in coverage.get("issues", []):
        if issue.get("status") == "critical":
            suggestions.append({
                "category": "覆盖率",
                "priority": "高",
                "title": f"补充 {issue.get('description')} 节点",
                "detail": f"当前仅有 {issue.get('current_count')} 个 {issue.get('description')}，建议至少补充到 {issue.get('recommended_min')} 个"
            })
    
    # 孤立节点建议
    orphans = diagnose_orphan_nodes()
    if orphans.get("total_orphan", 0) > 5:
        suggestions.append({
            "category": "孤立节点",
            "priority": "中",
            "title": "处理孤立节点",
            "detail": f"发现 {orphans.get('total_orphan')} 个孤立节点，建议为它们建立关联关系"
        })
    
    # 关系密度建议
    relations = diagnose_relation_density()
    if relations.get("avg_relations_per_node", 0) < 2:
        suggestions.append({
            "category": "关系密度",
            "priority": "高",
            "title": "增加关系定义",
            "detail": f"当前平均每节点只有 {relations.get('avg_relations_per_node')} 条关系，建议丰富关系类型"
        })
    
    return suggestions
