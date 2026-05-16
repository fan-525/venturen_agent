import argparse
import json
import os
from datetime import datetime
from typing import Any, Dict, List

from kg.kg_cypher import create_node_query, create_relation_query
from kg.kg_schema import RELATION_SCHEMAS, NODE_SCHEMAS, init_schema
from kg.neo4j_config import neo4j_config

KG_DATA_DIR = "./data/kg_data"
REPORT_PATH = "./data/report/kg_import_report.json"
ENABLE_SYNTHETIC_SEED_DATA = os.getenv("ENABLE_SYNTHETIC_SEED_DATA", "false").lower() == "true"


def _ensure_dir() -> None:
    os.makedirs(KG_DATA_DIR, exist_ok=True)
    os.makedirs(os.path.dirname(REPORT_PATH), exist_ok=True)


def _write_json(path: str, payload: Any) -> None:
    with open(path, "w", encoding="utf-8") as file:
        json.dump(payload, file, ensure_ascii=False, indent=2)


def generate_seed_data(node_count_per_type: int = 70, relation_count_per_type: int = 150) -> Dict[str, int]:
    if not ENABLE_SYNTHETIC_SEED_DATA:
        raise RuntimeError("已禁用模板化种子数据生成（ENABLE_SYNTHETIC_SEED_DATA=false）")
    _ensure_dir()
    track_cycle = ["科技类", "校园类", "文创类", "所有赛道"]

    node_stats: Dict[str, int] = {}
    for node_type in NODE_SCHEMAS.keys():
        key = node_type.lower()
        records: List[Dict[str, Any]] = []
        for idx in range(1, node_count_per_type + 1):
            base = {
                "name": f"{node_type}_{idx:03d}",
                "track": track_cycle[idx % len(track_cycle)]
            }
            if node_type == "Concept":
                base.update({"definition": f"{base['name']} 的定义", "difficulty": "中"})
            elif node_type == "Method":
                base.update({"steps": "步骤A>步骤B>步骤C", "scenario": "双创项目验证"})
            elif node_type == "Task":
                base.update({"goal": "完成阶段任务", "acceptance": "产出可验收文档"})
            elif node_type == "Artifact":
                base.update({"template": "标准模板", "modules": "问题,方案,商业"})
            elif node_type == "Metric":
                base.update({"formula": "A/B", "threshold": ">=1.2"})
            elif node_type == "Case":
                base.update({"award_level": "省级", "detail": "案例详情"})
            elif node_type == "Mistake":
                base.update({"reason": "关键逻辑缺失", "severity": "中高"})
            elif node_type == "RubricItem":
                base.update({"weight": 0.2, "criteria": "证据充分性"})
            elif node_type == "Evidence":
                base.update({"type": "调研", "verify_standard": "来源可追溯"})
            elif node_type == "UserProfile":
                base.update({"grade": "大二", "major": "计算机", "project_track": base["track"]})
            elif node_type == "Project":
                base.update({"stage": "MVP", "owner": f"student_{idx:03d}"})
            elif node_type == "Rule":
                rule_id = f"H{((idx - 1) % 15) + 1}"
                base.update({"rule_id": rule_id, "name": f"规则{rule_id}", "severity": "中高", "common_mistake": f"常见错误{rule_id}", "fix_strategy": f"修复策略{rule_id}"})
            records.append(base)
        _write_json(os.path.join(KG_DATA_DIR, f"{key}.json"), records)
        node_stats[node_type] = len(records)

    relation_stats: Dict[str, int] = {}
    node_types = list(NODE_SCHEMAS.keys())
    for relation in RELATION_SCHEMAS:
        records: List[Dict[str, Any]] = []
        for idx in range(1, relation_count_per_type + 1):
            source_type = node_types[idx % len(node_types)]
            target_type = node_types[(idx + 3) % len(node_types)]
            source_name = f"{source_type}_{((idx * 7) % node_count_per_type) + 1:03d}"
            target_name = f"{target_type}_{((idx * 11) % node_count_per_type) + 1:03d}"
            records.append(
                {
                    "source_type": source_type,
                    "target_type": target_type,
                    "source": source_name,
                    "target": target_name,
                    "relation_type": relation,
                    "track": track_cycle[idx % len(track_cycle)],
                    "relation_strength": round(0.5 + (idx % 50) / 100, 2)
                }
            )
        _write_json(os.path.join(KG_DATA_DIR, f"{relation.lower()}_relation.json"), records)
        relation_stats[relation] = len(records)

    return {"total_nodes": sum(node_stats.values()), "total_relations": sum(relation_stats.values())}


def _load_json(path: str) -> List[Dict[str, Any]]:
    with open(path, "r", encoding="utf-8") as file:
        data = json.load(file)
    return data if isinstance(data, list) else []


def import_data_to_neo4j() -> Dict[str, Any]:
    report = {
        "time": datetime.now().isoformat(),
        "connected": neo4j_config.is_connected(),
        "node_imported": 0,
        "relation_imported": 0,
        "missing_files": [],
        "skipped_node_files": [],
        "skipped_relation_files": [],
        "failed": []
    }

    if not os.path.exists(KG_DATA_DIR):
        _ensure_dir()
        report["missing_files"].append(KG_DATA_DIR)

    schema_status = init_schema()
    report["schema"] = schema_status

    for node_type in NODE_SCHEMAS.keys():
        file_path = os.path.join(KG_DATA_DIR, f"{node_type.lower()}.json")
        if not os.path.exists(file_path):
            report["skipped_node_files"].append(file_path)
            continue
        rows = _load_json(file_path)
        unique_key = NODE_SCHEMAS[node_type]["unique_keys"][0]
        query = create_node_query(node_type, unique_key)
        for row in rows:
            if not neo4j_config.is_connected():
                break
            params = {unique_key: row.get(unique_key), "props": row}
            if not params[unique_key]:
                continue
            result = neo4j_config.run_write(query, params)
            if result["success"]:
                report["node_imported"] += 1
            else:
                report["failed"].append({"type": "node", "node_type": node_type, "name": row.get("name")})

    for relation in RELATION_SCHEMAS:
        file_path = os.path.join(KG_DATA_DIR, f"{relation.lower()}_relation.json")
        if not os.path.exists(file_path):
            report["skipped_relation_files"].append(file_path)
            continue
        rows = _load_json(file_path)
        for row in rows:
            if not neo4j_config.is_connected():
                break
            source_type = row.get("source_type")
            target_type = row.get("target_type")
            if not source_type or not target_type:
                continue
            query = create_relation_query(source_type, target_type, relation)
            params = {
                "source": row.get("source"),
                "target": row.get("target"),
                "props": {k: v for k, v in row.items() if k not in ["source", "target", "source_type", "target_type"]}
            }
            result = neo4j_config.run_write(query, params)
            if result["success"]:
                report["relation_imported"] += 1
            else:
                report["failed"].append({"type": "relation", "relation": relation, "source": row.get("source"), "target": row.get("target")})

    _ensure_dir()
    _write_json(REPORT_PATH, report)
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description="Neo4j KG data import")
    parser.add_argument("--generate-only", action="store_true")
    args = parser.parse_args()

    if args.generate_only:
        try:
            stats = generate_seed_data()
            print(f"seed data generated: {stats}")
        except Exception as exc:
            print(f"generate seed blocked: {exc}")
        return

    report = import_data_to_neo4j()
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
