"""
超图质量审计模块
检测超图覆盖率、闭环状态、规则命中等问题
"""
import json
import os
from typing import Any, Dict, List, Optional, Set
from collections import defaultdict

from hypergraph.hypergraph_schema import HYPEREDGE_SCHEMAS, RULE_META, RULE_TO_HYPEREDGE, RULE_TO_NODES
from hypergraph.consistency_check import RULE_FIX_MAP, RULE_IMPACT_HINTS, checker

HYPERGRAPH_DATA_DIR = "./data/hypergraph_data"

# 核心超边类型及其重要性
CORE_HYPEREDGE_TYPES = {
    "客户-价值匹配超边": {"weight": 0.95, "description": "客户与价值主张映射"},
    "渠道触达超边": {"weight": 0.9, "description": "渠道与增长路径"},
    "定价支付意愿超边": {"weight": 0.85, "description": "定价与收入模型"},
    "TAM-SAM-SOM超边": {"weight": 0.8, "description": "市场规模分析"},
    "需求证据闭环超边": {"weight": 0.95, "description": "假设验证闭环"},
    "竞品可比超边": {"weight": 0.8, "description": "竞争分析"},
    "创新验证超边": {"weight": 0.85, "description": "创新点验证"},
    "单位经济闭环超边": {"weight": 0.95, "description": "单位经济效益"},
    "增长漏斗超边": {"weight": 0.85, "description": "增长路径"},
    "里程碑交付超边": {"weight": 0.8, "description": "执行计划"},
    "合规伦理超边": {"weight": 0.75, "description": "合规风险"},
    "技术资源匹配超边": {"weight": 0.8, "description": "资源匹配"},
    "实验设计超边": {"weight": 0.75, "description": "验证方法"},
    "路演叙事超边": {"weight": 0.7, "description": "叙事结构"},
    "评分证据覆盖超边": {"weight": 0.9, "description": "证据完整性"},
    "财务健康超边": {"weight": 0.9, "description": "财务可行性"},
    "供应链依赖超边": {"weight": 0.7, "description": "供应链风险"},
    "客户服务超边": {"weight": 0.65, "description": "客户支持"},
    "支付转化超边": {"weight": 0.75, "description": "转化路径"},
    "落地验证超边": {"weight": 0.8, "description": "落地执行"},
    "商业模式闭环超边": {"weight": 0.95, "description": "商业模式完整性"},
    "项目落地闭环超边": {"weight": 0.9, "description": "项目整体闭环"},
}

# 赛道分类
TRACKS = ["互联网+", "挑战杯", "世纪杯", "创新创业", "所有赛道"]


def _safe_text(value: Any) -> str:
    return str(value or "").strip()


def _load_json_file(*fnames: str):
    """尝试从多个可选文件名加载JSON数据"""
    for fname in fnames:
        fpath = os.path.join(HYPERGRAPH_DATA_DIR, fname)
        if os.path.exists(fpath):
            try:
                with open(fpath, "r", encoding="utf-8") as f:
                    data = json.load(f)
                if isinstance(data, (list, dict)):
                    return data
            except Exception:
                pass
    return []


def get_hypergraph_overview(project_id: Optional[str] = None) -> Dict[str, Any]:
    """获取超图概览统计"""
    all_edges = _load_json_file("hyper_edges.json", "closure.json")
    if not all_edges:
        return {
            "total_hyperedges": 0,
            "total_nodes": 0,
            "hyperedge_types": 0,
            "closure_rate": 0,
            "node_recognition_rate": 0,
            "status": "no_data"
        }
    
    # 过滤按项目
    if project_id:
        edges = [e for e in all_edges if e.get("source_file") == project_id]
    else:
        edges = all_edges
    
    # 统计超边和节点
    hyperedge_counts = defaultdict(int)
    node_set = set()
    total_closure = 0
    total_broken = 0
    
    for edge in edges:
        edge_type = edge.get("edge_type", edge.get("hyperedge_type", ""))
        status = edge.get("status", "")
        related_nodes = edge.get("related_nodes", "")
        
        if edge_type:
            hyperedge_counts[edge_type] += 1
        
        if status == "closed":
            total_closure += 1
        elif status == "broken":
            total_broken += 1
        
        # 解析节点
        if related_nodes:
            nodes = [n.strip() for n in related_nodes.split("、") if n.strip()]
            node_set.update(nodes)
    
    total_hyperedges = len(edges)
    total_nodes = len(node_set)
    total_closure_check = total_closure + total_broken
    
    # 计算闭环率
    closure_rate = (total_closure / max(1, total_closure_check)) * 100 if total_closure_check > 0 else 0
    
    # 估算节点识别率
    expected_nodes = len(HYPEREDGE_SCHEMAS) * 6
    node_recognition_rate = (total_nodes / max(1, expected_nodes)) * 100
    
    return {
        "total_hyperedges": total_hyperedges,
        "total_nodes": total_nodes,
        "hyperedge_types_count": len(hyperedge_counts),
        "expected_hyperedge_types": len(HYPEREDGE_SCHEMAS),
        "closure_rate": round(closure_rate, 2),
        "node_recognition_rate": round(min(100, node_recognition_rate), 2),
        "closed_count": total_closure,
        "broken_count": total_broken,
        "hyperedge_distribution": dict(hyperedge_counts),
        "node_distribution": {},
        "status": "ok"
    }


def diagnose_closure_status() -> Dict[str, Any]:
    """诊断超边闭环状态"""
    # 获取所有超边类型
    all_hyperedges = {}
    for schema in HYPEREDGE_SCHEMAS:
        all_hyperedges[schema.edge_type] = {
            "nodes": schema.nodes,
            "rules": schema.rules,
            "status": "unknown",
            "missing_nodes": [],
            "present_nodes": []
        }
    
    # 从数据文件加载 - 支持 closure.json 和 hyper_edges.json 两种格式
    closure_data = _load_json_file("hyper_edges.json", "closure.json")
    
    if isinstance(closure_data, list):
        for item in closure_data:
            if isinstance(item, dict):
                edge_type = item.get("edge_type", item.get("hyperedge_type", ""))
                if edge_type in all_hyperedges:
                    status = item.get("status", "unknown")
                    all_hyperedges[edge_type]["status"] = status
                    related = item.get("related_nodes", "")
                    if related:
                        present_nodes = [n.strip() for n in related.split("、") if n.strip()]
                    else:
                        present_nodes = item.get("present_nodes", [])
                    schema_nodes = all_hyperedges[edge_type]["nodes"]
                    missing_nodes = [n for n in schema_nodes if n not in present_nodes] if present_nodes else []
                    all_hyperedges[edge_type]["present_nodes"] = present_nodes
                    all_hyperedges[edge_type]["missing_nodes"] = missing_nodes
    
    # 分类统计
    closed = []
    broken = []
    unknown = []
    
    for edge_type, data in all_hyperedges.items():
        entry = {
            "hyperedge_type": edge_type,
            "nodes": data["nodes"],
            "rules": data["rules"],
            "status": data["status"],
            "missing_nodes": data["missing_nodes"],
            "present_nodes": data["present_nodes"]
        }
        
        if data["status"] == "closed":
            closed.append(entry)
        elif data["status"] == "broken":
            broken.append(entry)
        else:
            unknown.append(entry)
    
    return {
        "total": len(all_hyperedges),
        "closed": closed,
        "broken": broken,
        "unknown": unknown,
        "closed_count": len(closed),
        "broken_count": len(broken),
        "closure_rate": round((len(closed) / max(1, len(all_hyperedges))) * 100, 2),
        "suggestion": f"当前 {len(closed)}/{len(all_hyperedges)} 个超边已闭环，建议优先处理 {len(broken)} 个断裂超边。"
    }


def diagnose_rule_hits() -> Dict[str, Any]:
    """诊断规则命中情况"""
    # 从 hyper_edges.json 中提取规则命中信息
    edges_data = _load_json_file("hyper_edges.json")
    
    # 统计每个规则的命中次数
    rule_stats = {}
    
    # 初始化所有规则
    for rule_id, meta in RULE_META.items():
        rule_stats[rule_id] = {
            "count": 0,
            "severity": meta.get("severity", "中"),
            "name": meta.get("name", rule_id),
            "hyperedge": RULE_TO_HYPEREDGE.get(rule_id, "")
        }
    
    # 从超边数据中统计规则命中
    rule_hit_counts = defaultdict(int)
    if isinstance(edges_data, list):
        for item in edges_data:
            if isinstance(item, dict):
                covered_rules = item.get("covered_rules", "")
                if covered_rules:
                    for rid in covered_rules.replace("，", "、").split("、"):
                        rid = rid.strip()
                        if rid:
                            rule_hit_counts[rid] += 1
    
    # 也从 rule_hits.json 加载（如果存在）
    rule_hits_data = _load_json_file("rule_hits.json")
    if isinstance(rule_hits_data, list):
        for item in rule_hits_data:
            if isinstance(item, dict):
                rid = item.get("rule_id", "")
                if rid:
                    rule_hit_counts[rid] += item.get("hit_count", 1)
    
    # 更新统计
    for rid, count in rule_hit_counts.items():
        if rid in rule_stats:
            rule_stats[rid]["count"] = count
    
    # 按严重性分类
    high_severity = []
    medium_severity = []
    low_severity = []
    
    for rule_id, stats in rule_stats.items():
        entry = {
            "rule_id": rule_id,
            "name": stats["name"],
            "severity": stats["severity"],
            "hit_count": stats["count"],
            "hyperedge_type": stats["hyperedge"],
            "fix_strategy": RULE_FIX_MAP.get(rule_id, {}).get("fix_strategy", ""),
            "impact": RULE_IMPACT_HINTS.get(rule_id, "")
        }
        
        if stats["severity"] == "高":
            high_severity.append(entry)
        elif stats["severity"] == "中高":
            medium_severity.append(entry)
        else:
            low_severity.append(entry)
    
    # 按命中次数排序
    high_severity.sort(key=lambda x: -x["hit_count"])
    medium_severity.sort(key=lambda x: -x["hit_count"])
    low_severity.sort(key=lambda x: -x["hit_count"])
    
    total_hits = sum(stats["count"] for stats in rule_stats.values())
    rules_with_hits = sum(1 for stats in rule_stats.values() if stats["count"] > 0)
    
    return {
        "total_rules": len(RULE_META),
        "rules_with_hits": rules_with_hits,
        "total_hits": total_hits,
        "high_severity": high_severity,
        "medium_severity": medium_severity,
        "low_severity": low_severity,
        "hit_rate": round((rules_with_hits / max(1, len(RULE_META))) * 100, 2),
        "suggestion": f"当前 {rules_with_hits}/{len(RULE_META)} 条规则有命中记录，高危规则 {len(high_severity)} 条。"
    }


def diagnose_coverage() -> Dict[str, Any]:
    """诊断超边覆盖率问题"""
    overview = get_hypergraph_overview()
    closure_info = diagnose_closure_status()
    
    issues = []
    recommendations = []
    
    # 检查超边类型覆盖率
    covered_types = set()
    for entry in closure_info.get("closed", []) + closure_info.get("broken", []):
        covered_types.add(entry.get("hyperedge_type", ""))
    
    for edge_type, meta in CORE_HYPEREDGE_TYPES.items():
        weight = meta["weight"]
        description = meta["description"]
        
        if weight >= 0.9:
            status = "excellent" if edge_type in covered_types else "critical"
        elif weight >= 0.8:
            status = "excellent" if edge_type in covered_types else "warning"
        elif weight >= 0.7:
            status = "excellent" if edge_type in covered_types else "warning"
        else:
            status = "good" if edge_type in covered_types else "medium"
        
        if status != "excellent":
            issues.append({
                "type": edge_type,
                "description": description,
                "status": status,
                "severity": "high" if status == "critical" else "medium"
            })
            
            if edge_type not in covered_types:
                recommendations.append({
                    "action": f"补充 {description} 超边",
                    "priority": "high" if weight >= 0.9 else "medium",
                    "suggestion": f"当前缺少 {description}，建议从项目材料中提取相关证据"
                })
    
    return {
        "issues": issues,
        "recommendations": recommendations,
        "coverage_score": calculate_hypergraph_quality_score()
    }


def calculate_hypergraph_quality_score(overview: Optional[Dict[str, Any]] = None) -> float:
    """计算超图质量综合分数（0-100）"""
    if overview is None:
        overview = get_hypergraph_overview()
    
    score = 0.0
    
    # 闭环率得分（30分）
    closure_rate = overview.get("closure_rate", 0)
    if closure_rate >= 80:
        score += 30
    elif closure_rate >= 60:
        score += 20
    elif closure_rate >= 40:
        score += 10
    
    # 节点识别率得分（30分）
    node_rate = overview.get("node_recognition_rate", 0)
    if node_rate >= 80:
        score += 30
    elif node_rate >= 60:
        score += 20
    elif node_rate >= 40:
        score += 10
    
    # 超边类型覆盖（20分）
    expected = overview.get("expected_hyperedge_types", 22)
    covered = overview.get("hyperedge_types_count", 0)
    coverage_ratio = covered / max(1, expected)
    score += min(20, coverage_ratio * 20)
    
    # 规则命中率（20分）
    rule_info = diagnose_rule_hits()
    hit_rate = rule_info.get("hit_rate", 0)
    rule_score = max(0, 20 - (hit_rate * 0.2))
    score += rule_score
    
    return round(min(100, max(0, score)), 1)


def generate_hypergraph_quality_report(project_id: Optional[str] = None) -> Dict[str, Any]:
    """生成完整的超图质量诊断报告"""
    overview = get_hypergraph_overview(project_id)
    closure = diagnose_closure_status()
    rules = diagnose_rule_hits()
    coverage = diagnose_coverage()
    
    # 综合评分
    overall_score = calculate_hypergraph_quality_score(overview)
    
    # 生成优先级建议
    priority_actions = []
    
    for issue in coverage.get("issues", []):
        if issue.get("severity") == "high":
            priority_actions.append({
                "priority": "P0",
                "action": issue.get("suggestion", f"补充 {issue.get('description')}"),
                "reason": f"{issue.get('description')} 超边覆盖率不足"
            })
    
    for broken in closure.get("broken", [])[:3]:
        missing = broken.get("missing_nodes", [])
        if missing:
            priority_actions.append({
                "priority": "P1",
                "action": f"补齐 {broken.get('hyperedge_type', '')} 的 {', '.join(missing[:2])}",
                "reason": f"超边 {broken.get('hyperedge_type', '')} 存在断裂"
            })
    
    for rule in rules.get("high_severity", [])[:3]:
        if rule.get("hit_count", 0) > 0:
            priority_actions.append({
                "priority": "P1",
                "action": f"修复规则 {rule.get('rule_id', '')}: {rule.get('fix_strategy', '')[:40]}",
                "reason": f"规则 {rule.get('rule_id', '')} 命中 {rule.get('hit_count', 0)} 次"
            })
    
    return {
        "summary": {
            "overall_score": overall_score,
            "total_hyperedges": overview.get("total_hyperedges", 0),
            "total_nodes": overview.get("total_nodes", 0),
            "closure_rate": overview.get("closure_rate", 0),
            "node_recognition_rate": overview.get("node_recognition_rate", 0),
            "quality_level": "优秀" if overall_score >= 80 else ("良好" if overall_score >= 60 else ("一般" if overall_score >= 40 else "需改进")),
            "recommendation": "超图质量良好，建议继续保持" if overall_score >= 60 else "建议优化超图覆盖率和闭环状态"
        },
        "overview": overview,
        "closure": closure,
        "rules": rules,
        "coverage": coverage,
        "priority_actions": priority_actions[:10],
        "generated_at": "now"
    }


def suggest_improvements() -> List[Dict[str, str]]:
    """基于诊断结果提供改进建议"""
    suggestions = []
    
    coverage = diagnose_coverage()
    for issue in coverage.get("issues", []):
        if issue.get("status") == "critical":
            suggestions.append({
                "category": "覆盖率",
                "priority": "高",
                "title": f"补充 {issue.get('description')} 超边",
                "detail": f"当前缺少 {issue.get('description')} 超边，建议从项目材料中提取相关证据节点"
            })
    
    closure = diagnose_closure_status()
    for broken in closure.get("broken", [])[:3]:
        missing = broken.get("missing_nodes", [])
        if missing:
            suggestions.append({
                "category": "闭环断裂",
                "priority": "高",
                "title": f"修复 {broken.get('hyperedge_type', '未知超边')}",
                "detail": f"缺失节点：{'、'.join(missing[:3])}，建议补充相关证据材料"
            })
    
    rules = diagnose_rule_hits()
    for rule in rules.get("high_severity", [])[:3]:
        if rule.get("hit_count", 0) > 0:
            suggestions.append({
                "category": "规则命中",
                "priority": "中",
                "title": f"处理规则 {rule.get('rule_id', '')}",
                "detail": f"{rule.get('name', '')} 命中 {rule.get('hit_count', 0)} 次，修复建议：{rule.get('fix_strategy', '')[:60]}"
            })
    
    return suggestions


def get_hypergraph_quality_for_project(project_id: str) -> Dict[str, Any]:
    """获取特定项目的超图质量评估"""
    return generate_hypergraph_quality_report(project_id)