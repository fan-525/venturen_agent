"""
导入 award_material_mapping.xlsx 中的商业案例数据到知识图谱系统

该脚本将 Excel 中的结构化案例数据转换为 KG 节点和关系，注入 hypergraph 和 kg_data 目录。

数据来源: award_material_mapping.xlsx (15个创新创业案例)
- materials: 项目主信息
- hyper_nodes: 商业模式超图节点
- hyper_edges: 超边闭合状态
- rules: H1-H25 规则命中
- kg_nodes: 知识图谱节点
- kg_relations: 知识图谱关系
"""

import argparse
import json
import os
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

import pandas as pd

# 添加项目根目录到 path
PROJECT_ROOT = Path("d:/venture_agent_0324_v1")
sys.path.insert(0, str(PROJECT_ROOT))

KG_DATA_DIR = PROJECT_ROOT / "data" / "kg_data"
HYPERGRAPH_DATA_DIR = PROJECT_ROOT / "data" / "hypergraph_data"
REPORT_PATH = PROJECT_ROOT / "data" / "report" / "award_case_import_report.json"


def _ensure_dir(path: Path) -> None:
    """确保目录存在"""
    if path.suffix:  # 如果是文件路径，创建其父目录
        path.parent.mkdir(parents=True, exist_ok=True)
    else:  # 如果是目录路径
        path.mkdir(parents=True, exist_ok=True)


def _write_json(path: Path, payload: Any) -> None:
    """写入 JSON 文件"""
    with open(path, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)


def load_award_material_excel(excel_path: str) -> Dict[str, pd.DataFrame]:
    """加载 Excel 所有工作表"""
    excel_path = Path(excel_path)
    if not excel_path.exists():
        raise FileNotFoundError(f"Excel 文件不存在: {excel_path}")
    
    sheets = {}
    for sheet_name in ['materials', 'hyper_nodes', 'hyper_edges', 'rules', 'kg_nodes', 'kg_relations']:
        try:
            sheets[sheet_name] = pd.read_excel(excel_path, sheet_name=sheet_name)
        except Exception as e:
            print(f"警告: 读取工作表 {sheet_name} 失败: {e}")
    
    return sheets


def extract_materials(df: pd.DataFrame) -> List[Dict[str, Any]]:
    """提取项目主信息"""
    records = []
    for _, row in df.iterrows():
        record = {
            "source_file": str(row.get("source_file", "")),
            "source_text_path": str(row.get("source_text_path", "")),
            "project_name": str(row.get("project_name", "")),
            "material_type": str(row.get("material_type", "")),
            "award_level": str(row.get("award_level", "")),
            "is_useful": bool(row.get("is_useful", False)),
            "quality_score": int(row.get("quality_score", 0)),
            "summary": str(row.get("summary", "")),
            "concepts": str(row.get("concepts", "")),
            "track": _infer_track(row.get("project_name", ""), row.get("summary", "")),
        }
        records.append(record)
    return records


def _infer_track(project_name: str, summary: str) -> str:
    """根据项目名称和摘要推断赛道"""
    text = f"{project_name} {summary}".lower()
    if any(k in text for k in ["农业", "农村", "农技", "种植", "农场", "除草"]):
        return "农业/乡村振兴"
    elif any(k in text for k in ["医疗", "健康", "手术", "医药", "医院", "医联", "医"]):
        return "医疗健康"
    elif any(k in text for k in ["文博", "文旅", "文化", "文创", "会展", "博物馆"]):
        return "文化创意"
    elif any(k in text for k in ["工业", "制造", "芯片", "激光", "封装", "精密", "微纳"]):
        return "工业制造"
    elif any(k in text for k in ["数据", "计算", "数字孪生", "云", "交互空间"]):
        return "数字技术"
    else:
        return "科技类"


def extract_hyper_nodes(df: pd.DataFrame) -> Dict[str, List[Dict[str, Any]]]:
    """按 source_file 分组提取超图节点"""
    grouped = df.groupby("source_file")
    result = {}
    for source_file, group in grouped:
        nodes = []
        for _, row in group.iterrows():
            nodes.append({
                "node_name": str(row.get("node_name", "")),
                "node_value": str(row.get("node_value", "")),
                "fill_example": str(row.get("fill_example", "")),
            })
        result[str(source_file)] = nodes
    return result


def extract_hyper_edges(df: pd.DataFrame) -> Dict[str, List[Dict[str, Any]]]:
    """按 source_file 分组提取超边"""
    grouped = df.groupby("source_file")
    result = {}
    for source_file, group in grouped:
        edges = []
        for _, row in group.iterrows():
            edges.append({
                "edge_type": str(row.get("edge_type", "")),
                "status": str(row.get("status", "")),  # closed or broken
                "related_nodes": str(row.get("related_nodes", "")),
                "reason": str(row.get("reason", "")),
                "covered_rules": str(row.get("covered_rules", "")),
            })
        result[str(source_file)] = edges
    return result


def extract_rules(df: pd.DataFrame) -> Dict[str, List[Dict[str, Any]]]:
    """按 source_file 分组提取规则命中"""
    grouped = df.groupby("source_file")
    result = {}
    for source_file, group in grouped:
        rules = []
        for _, row in group.iterrows():
            rules.append({
                "rule_id": str(row.get("rule_id", "")),
                "severity": str(row.get("severity", "")),
                "hit": str(row.get("hit", "")).lower() == "true",
                "reason": str(row.get("reason", "")),
                "evidence": str(row.get("evidence", "")),
                "rule_name": str(row.get("rule_name", "")),
            })
        result[str(source_file)] = rules
    return result


def extract_kg_nodes(df: pd.DataFrame) -> List[Dict[str, Any]]:
    """提取知识图谱节点"""
    records = []
    for _, row in df.iterrows():
        record = {
            "source_file": str(row.get("source_file", "")),
            "node_type": str(row.get("node_type", "")),
            "name": str(row.get("name", "")),
            "evidence": str(row.get("evidence", "")),
            "track": _infer_track(row.get("name", ""), row.get("evidence", "")),
        }
        records.append(record)
    return records


def extract_kg_relations(df: pd.DataFrame) -> List[Dict[str, Any]]:
    """提取知识图谱关系"""
    records = []
    for _, row in df.iterrows():
        record = {
            "source_file": str(row.get("source_file", "")),
            "source_type": str(row.get("source_type", "")),
            "source": str(row.get("source", "")),
            "target_type": str(row.get("target_type", "")),
            "target": str(row.get("target", "")),
            "relation_type": str(row.get("relation_type", "")),
            "evidence": str(row.get("evidence", "")),
        }
        records.append(record)
    return records


def create_kg_node_records(kg_nodes: List[Dict[str, Any]]) -> Dict[str, List[Dict[str, Any]]]:
    """将 kg_nodes 转换为按 node_type 分组的记录"""
    node_type_groups: Dict[str, List[Dict[str, Any]]] = {}
    
    for node in kg_nodes:
        node_type = node.get("node_type", "Unknown")
        if node_type not in node_type_groups:
            node_type_groups[node_type] = []
        
        record = {
            "name": node.get("name", ""),
            "evidence": node.get("evidence", ""),
            "track": node.get("track", ""),
            "source_file": node.get("source_file", ""),
        }
        node_type_groups[node_type].append(record)
    
    return node_type_groups


def create_kg_relation_records(kg_relations: List[Dict[str, Any]]) -> Dict[str, List[Dict[str, Any]]]:
    """将 kg_relations 转换为按 relation_type 分组的记录"""
    relation_type_groups: Dict[str, List[Dict[str, Any]]] = {}
    
    for rel in kg_relations:
        rel_type = rel.get("relation_type", "Unknown")
        if rel_type not in relation_type_groups:
            relation_type_groups[rel_type] = []
        
        record = {
            "source_type": rel.get("source_type", ""),
            "source": rel.get("source", ""),
            "target_type": rel.get("target_type", ""),
            "target": rel.get("target", ""),
            "evidence": rel.get("evidence", ""),
            "source_file": rel.get("source_file", ""),
        }
        relation_type_groups[rel_type].append(record)
    
    return relation_type_groups


def create_case_records(materials: List[Dict[str, Any]], 
                        hyper_nodes: Dict[str, List[Dict[str, Any]]],
                        hyper_edges: Dict[str, List[Dict[str, Any]]],
                        rules: Dict[str, List[Dict[str, Any]]]) -> List[Dict[str, Any]]:
    """创建 Case 类型的节点记录"""
    cases = []
    
    for material in materials:
        source_file = material.get("source_file", "")
        
        case = {
            "name": material.get("project_name", ""),
            "track": material.get("track", ""),
            "award_level": material.get("award_level", ""),
            "quality_score": material.get("quality_score", 0),
            "summary": material.get("summary", ""),
            "concepts": material.get("concepts", ""),
            "material_type": material.get("material_type", ""),
            "source_file": source_file,
        }
        
        # 添加超图节点摘要
        if source_file in hyper_nodes:
            nodes = hyper_nodes[source_file]
            case["hyper_nodes"] = {n["node_name"]: n["node_value"] for n in nodes if n.get("node_value")}
        
        # 添加超边闭合状态
        if source_file in hyper_edges:
            edges = hyper_edges[source_file]
            case["hyper_edges"] = {e["edge_type"]: e["status"] for e in edges}
            case["closed_edges_count"] = sum(1 for e in edges if e.get("status") == "closed")
            case["broken_edges_count"] = sum(1 for e in edges if e.get("status") == "broken")
        
        # 添加规则命中统计
        if source_file in rules:
            rule_list = rules[source_file]
            case["hit_rules"] = [r for r in rule_list if r.get("hit")]
            case["hit_rules_count"] = len(case["hit_rules"])
            case["rule_summary"] = {r["rule_id"]: r["rule_name"] for r in rule_list if r.get("hit")}
        
        cases.append(case)
    
    return cases


def create_mistake_records(materials: List[Dict[str, Any]],
                          hyper_nodes: Dict[str, List[Dict[str, Any]]],
                          hyper_edges: Dict[str, List[Dict[str, Any]]],
                          rules: Dict[str, List[Dict[str, Any]]]) -> List[Dict[str, Any]]:
    """创建 Mistake 类型的节点记录 (基于 broken hyper_edges 和 hit rules)"""
    mistakes = []
    
    mistake_id = 1
    for material in materials:
        source_file = material.get("source_file", "")
        project_name = material.get("project_name", "")
        
        # 基于 broken edges 创建 mistakes
        if source_file in hyper_edges:
            for edge in hyper_edges[source_file]:
                if edge.get("status") == "broken":
                    mistake = {
                        "name": f"错误案例_{mistake_id:03d}",
                        "reason": edge.get("reason", ""),
                        "severity": "中高",
                        "track": material.get("track", ""),
                        "source_file": source_file,
                        "project_name": project_name,
                        "edge_type": edge.get("edge_type", ""),
                        "related_nodes": edge.get("related_nodes", ""),
                        "mistake_type": "超边断裂",
                    }
                    mistakes.append(mistake)
                    mistake_id += 1
        
        # 基于 hit rules 创建 mistakes
        if source_file in rules:
            for rule in rules[source_file]:
                if rule.get("hit"):
                    mistake = {
                        "name": f"错误案例_{mistake_id:03d}",
                        "reason": rule.get("reason", ""),
                        "severity": rule.get("severity", "中"),
                        "track": material.get("track", ""),
                        "source_file": source_file,
                        "project_name": project_name,
                        "rule_id": rule.get("rule_id", ""),
                        "rule_name": rule.get("rule_name", ""),
                        "evidence": rule.get("evidence", ""),
                        "mistake_type": "规则命中",
                    }
                    mistakes.append(mistake)
                    mistake_id += 1
    
    return mistakes


def import_award_material_cases(excel_path: str) -> Dict[str, Any]:
    """主导入函数"""
    report = {
        "time": datetime.now().isoformat(),
        "source_file": excel_path,
        "materials_imported": 0,
        "kg_nodes_imported": 0,
        "kg_relations_imported": 0,
        "hyper_nodes_imported": 0,
        "hyper_edges_imported": 0,
        "mistakes_imported": 0,
        "case_nodes_imported": 0,
        "failed": [],
    }
    
    # 1. 加载 Excel
    print(f"正在加载 Excel 文件: {excel_path}")
    sheets = load_award_material_excel(excel_path)
    
    # 2. 提取各类数据
    materials = extract_materials(sheets.get("materials", pd.DataFrame()))
    hyper_nodes = extract_hyper_nodes(sheets.get("hyper_nodes", pd.DataFrame()))
    hyper_edges = extract_hyper_edges(sheets.get("hyper_edges", pd.DataFrame()))
    rules = extract_rules(sheets.get("rules", pd.DataFrame()))
    kg_nodes = extract_kg_nodes(sheets.get("kg_nodes", pd.DataFrame()))
    kg_relations = extract_kg_relations(sheets.get("kg_relations", pd.DataFrame()))
    
    # 3. 确保目录存在
    _ensure_dir(KG_DATA_DIR)
    _ensure_dir(HYPERGRAPH_DATA_DIR)
    _ensure_dir(REPORT_PATH)
    
    # 4. 创建 Case 节点记录
    cases = create_case_records(materials, hyper_nodes, hyper_edges, rules)
    _write_json(KG_DATA_DIR / "case.json", cases)
    report["case_nodes_imported"] = len(cases)
    report["materials_imported"] = len(materials)
    print(f"  已导入 {len(cases)} 个案例节点")
    
    # 5. 创建 Mistake 节点记录 (失败原因)
    mistakes = create_mistake_records(materials, hyper_nodes, hyper_edges, rules)
    _write_json(KG_DATA_DIR / "mistake.json", mistakes)
    report["mistakes_imported"] = len(mistakes)
    print(f"  已导入 {len(mistakes)} 个错误案例节点")
    
    # 6. 创建其他 KG 节点记录
    kg_node_groups = create_kg_node_records(kg_nodes)
    for node_type, nodes in kg_node_groups.items():
        filename = f"{node_type.lower()}.json"
        _write_json(KG_DATA_DIR / filename, nodes)
        report["kg_nodes_imported"] += len(nodes)
    print(f"  已导入 {report['kg_nodes_imported']} 个 KG 节点")
    
    # 7. 创建 KG 关系记录
    kg_relation_groups = create_kg_relation_records(kg_relations)
    for rel_type, relations in kg_relation_groups.items():
        filename = f"{rel_type.lower()}_relation.json"
        _write_json(KG_DATA_DIR / filename, relations)
        report["kg_relations_imported"] += len(relations)
    print(f"  已导入 {report['kg_relations_imported']} 个 KG 关系")
    
    # 8. 创建超图节点索引
    all_hyper_nodes = []
    for source_file, nodes in hyper_nodes.items():
        for node in nodes:
            all_hyper_nodes.append({
                "source_file": source_file,
                **node
            })
    _write_json(HYPERGRAPH_DATA_DIR / "hyper_nodes.json", all_hyper_nodes)
    report["hyper_nodes_imported"] = len(all_hyper_nodes)
    print(f"  已导入 {len(all_hyper_nodes)} 个超图节点")
    
    # 9. 创建超边索引
    all_hyper_edges = []
    for source_file, edges in hyper_edges.items():
        for edge in edges:
            all_hyper_edges.append({
                "source_file": source_file,
                **edge
            })
    _write_json(HYPERGRAPH_DATA_DIR / "hyper_edges.json", all_hyper_edges)
    report["hyper_edges_imported"] = len(all_hyper_edges)
    print(f"  已导入 {len(all_hyper_edges)} 个超边")
    
    # 10. 创建规则索引
    all_rules = []
    for source_file, rule_list in rules.items():
        for rule in rule_list:
            all_rules.append({
                "source_file": source_file,
                **rule
            })
    _write_json(HYPERGRAPH_DATA_DIR / "rules.json", all_rules)
    print(f"  已导入 {len(all_rules)} 条规则记录")
    
    # 11. 创建案例摘要索引
    case_summary = []
    for material in materials:
        source_file = material.get("source_file", "")
        
        # 统计 broken edges 和 hit rules
        broken_edges = []
        if source_file in hyper_edges:
            broken_edges = [e for e in hyper_edges[source_file] if e.get("status") == "broken"]
        
        hit_rules = []
        if source_file in rules:
            hit_rules = [r for r in rules[source_file] if r.get("hit")]
        
        summary = {
            "project_name": material.get("project_name", ""),
            "source_file": source_file,
            "award_level": material.get("award_level", ""),
            "quality_score": material.get("quality_score", 0),
            "summary": material.get("summary", ""),
            "concepts": material.get("concepts", ""),
            "is_useful": material.get("is_useful", False),
            "closed_edges_count": len([e for e in hyper_edges.get(source_file, []) if e.get("status") == "closed"]),
            "broken_edges_count": len(broken_edges),
            "broken_edge_types": [e.get("edge_type", "") for e in broken_edges],
            "hit_rules_count": len(hit_rules),
            "hit_rule_ids": [r.get("rule_id", "") for r in hit_rules],
            "failure_reasons": [r.get("reason", "")[:100] for r in hit_rules if r.get("reason")],
        }
        case_summary.append(summary)
    
    _write_json(HYPERGRAPH_DATA_DIR / "case_summary.json", case_summary)
    print(f"  已创建 {len(case_summary)} 个案例摘要")
    
    # 12. 生成导入报告
    _write_json(REPORT_PATH, report)
    print(f"\n导入完成! 报告已保存至: {REPORT_PATH}")
    
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description="导入创新创业案例数据到知识图谱")
    parser.add_argument("--excel", 
                       default="c:/Users/33968/Desktop/award_material_mapping.xlsx",
                       help="Excel 文件路径")
    args = parser.parse_args()
    
    report = import_award_material_cases(args.excel)
    print("\n=== 导入摘要 ===")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
