import argparse
import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

from dotenv import load_dotenv

from hypergraph.hypergraph_schema import HYPEREDGE_SCHEMAS, RULE_META
from kg.kg_schema import NODE_SCHEMAS, RELATION_SCHEMAS

try:
    import pandas as pd
except Exception:  # pragma: no cover
    pd = None

load_dotenv()

CN_TZ = timezone(timedelta(hours=8))
DEFAULT_MAPPING_EXCEL_PATH = Path("./data/report/award_material_mapping.xlsx")
DEFAULT_TEMPLATE_EXCEL_PATH = Path("./data/report/award_material_mapping_template.xlsx")
DEFAULT_INDEX_PATH = Path("./data/corpus/award_materials_index.json")
DEFAULT_TEXT_DIR = Path("./data/corpus/award_materials_text")
REPORT_PATH = Path("./data/report/award_import_report.json")
MAPPING_JSON_PATH = Path("./data/report/award_material_mapping.json")
MAPPING_EXCEL_AUTO_PATH = Path("./data/report/award_material_mapping_auto.xlsx")
MAPPING_EXCEL_FINAL_PATH = Path("./data/report/award_material_mapping_final.xlsx")
CASE_PATH = Path("./data/kg_data/case.json")
CONCEPT_PATH = Path("./data/kg_data/concept.json")
EXEMPLIFIED_PATH = Path("./data/kg_data/exemplified_by_relation.json")
INTERNAL_TRACK = "未分类"


def _load_json(path: Path) -> List[Dict[str, Any]]:
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return []
    return data if isinstance(data, list) else []


def _save_json(path: Path, payload: List[Dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def _save_or_delete_json(path: Path, payload: List[Dict[str, Any]]) -> bool:
    if payload:
        _save_json(path, payload)
        return False
    if path.exists():
        try:
            path.unlink()
            return True
        except Exception:
            _save_json(path, [])
            return False
    return False


def _normalize_source_file(value: str) -> str:
    text = str(value or "").replace("\\", "/").strip()
    text = re.sub(r"\s*/\s*", "/", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def _source_key(value: str) -> str:
    return re.sub(r"\s+", "", _normalize_source_file(value)).lower()


def _build_case_name(relative_path: str) -> str:
    base = _normalize_source_file(relative_path).replace(".pdf", "")
    normalized = re.sub(r"\s+", "_", base.strip())
    normalized = re.sub(r"[^\w\u4e00-\u9fff/-]+", "", normalized)
    normalized = normalized.replace("/", "__")
    return f"AwardCase::{normalized}"


def _to_bool(value: Any, default: bool = False) -> bool:
    if isinstance(value, bool):
        return value
    if value is None:
        return default
    text = str(value).strip().lower()
    if text in {"1", "true", "yes", "y", "是"}:
        return True
    if text in {"0", "false", "no", "n", "否"}:
        return False
    return default


def _to_int(value: Any, default: int = 0) -> int:
    if value is None:
        return default
    text = str(value).strip()
    if not text:
        return default
    try:
        return int(float(text))
    except Exception:
        return default


def _dedupe_str_list(values: List[str], limit: int) -> List[str]:
    kept: List[str] = []
    seen: Set[str] = set()
    for item in values:
        text = str(item).strip()
        if not text or text in seen:
            continue
        seen.add(text)
        kept.append(text)
        if len(kept) >= limit:
            break
    return kept


def _default_rule_rows() -> List[Dict[str, Any]]:
    return [{"rule_id": rid, "hit": False, "reason": "", "evidence": ""} for rid in RULE_META.keys()]


def _empty_mapping_row(source_file: str) -> Dict[str, Any]:
    node_names = sorted({node for schema in HYPEREDGE_SCHEMAS for node in schema.nodes})
    return {
        "source_file": _normalize_source_file(source_file),
        "source_text_path": "",
        "case_name": _build_case_name(source_file),
        "project_name": Path(source_file).stem,
        "material_type": "business_plan",
        "award_level": "未知",
        "summary": "",
        "concepts": [],
        "is_useful": True,
        "quality_score": 80,
        "quality_reasons": ["manual_excel"],
        "hypergraph_nodes": {name: "" for name in node_names},
        "hypergraph_edges": [],
        "consistency_rules": _default_rule_rows(),
        "kg_nodes": [],
        "kg_relations": [],
    }


def _normalize_mapping_row(row: Dict[str, Any]) -> Dict[str, Any]:
    source_file = _normalize_source_file(row.get("source_file", ""))
    if not source_file:
        return {}
    normalized = _empty_mapping_row(source_file)
    normalized["source_text_path"] = str(row.get("source_text_path", "")).strip()
    normalized["project_name"] = str(row.get("project_name", normalized["project_name"])).strip() or normalized["project_name"]
    normalized["material_type"] = str(row.get("material_type", normalized["material_type"])).strip() or normalized["material_type"]
    normalized["award_level"] = str(row.get("award_level", normalized["award_level"])).strip() or normalized["award_level"]
    normalized["summary"] = str(row.get("summary", "")).strip()
    normalized["is_useful"] = bool(_to_bool(row.get("is_useful"), True))
    normalized["quality_score"] = max(0, min(100, _to_int(row.get("quality_score"), 80)))

    reasons = row.get("quality_reasons", [])
    if isinstance(reasons, list):
        normalized["quality_reasons"] = _dedupe_str_list([str(item).strip() for item in reasons], 20)

    concepts = row.get("concepts", [])
    if isinstance(concepts, list):
        normalized["concepts"] = _dedupe_str_list([str(item).strip() for item in concepts], 30)

    in_nodes = row.get("hypergraph_nodes", {})
    if isinstance(in_nodes, dict):
        for node_name in normalized["hypergraph_nodes"].keys():
            value = str(in_nodes.get(node_name, "")).strip()
            if value:
                normalized["hypergraph_nodes"][node_name] = value

    in_edges = row.get("hypergraph_edges", [])
    if isinstance(in_edges, list):
        cleaned_edges: List[Dict[str, Any]] = []
        allowed_edges = {schema.edge_type for schema in HYPEREDGE_SCHEMAS}
        node_names = set(normalized["hypergraph_nodes"].keys())
        for item in in_edges:
            if not isinstance(item, dict):
                continue
            edge_type = str(item.get("edge_type", "")).strip()
            if edge_type not in allowed_edges:
                continue
            status = str(item.get("status", "broken")).strip().lower()
            if status not in {"closed", "broken"}:
                status = "broken"
            related_nodes = item.get("related_nodes", [])
            if not isinstance(related_nodes, list):
                related_nodes = []
            related_nodes = [str(name).strip() for name in related_nodes if str(name).strip() in node_names]
            cleaned_edges.append(
                {
                    "edge_type": edge_type,
                    "status": status,
                    "related_nodes": related_nodes,
                    "reason": str(item.get("reason", "")).strip(),
                }
            )
        normalized["hypergraph_edges"] = cleaned_edges

    rule_rows = row.get("consistency_rules", [])
    by_rule: Dict[str, Dict[str, Any]] = {}
    if isinstance(rule_rows, list):
        for item in rule_rows:
            if not isinstance(item, dict):
                continue
            rid = str(item.get("rule_id", "")).strip().upper()
            if rid not in RULE_META:
                continue
            by_rule[rid] = {
                "rule_id": rid,
                "hit": bool(_to_bool(item.get("hit"), False)),
                "reason": str(item.get("reason", "")).strip(),
                "evidence": str(item.get("evidence", "")).strip(),
            }
    for rid in RULE_META.keys():
        by_rule.setdefault(rid, {"rule_id": rid, "hit": False, "reason": "", "evidence": ""})
    normalized["consistency_rules"] = [by_rule[rid] for rid in RULE_META.keys()]

    kg_nodes = row.get("kg_nodes", [])
    if isinstance(kg_nodes, list):
        cleaned_nodes: List[Dict[str, Any]] = []
        for item in kg_nodes:
            if not isinstance(item, dict):
                continue
            node_type = str(item.get("node_type", "")).strip()
            if node_type not in NODE_SCHEMAS:
                continue
            name = str(item.get("name", "")).strip()
            if not name:
                continue
            cleaned_nodes.append(
                {
                    "node_type": node_type,
                    "name": name,
                    "track": INTERNAL_TRACK,
                    "evidence": str(item.get("evidence", "")).strip(),
                }
            )
        normalized["kg_nodes"] = cleaned_nodes

    kg_relations = row.get("kg_relations", [])
    if isinstance(kg_relations, list):
        cleaned_rel: List[Dict[str, Any]] = []
        for item in kg_relations:
            if not isinstance(item, dict):
                continue
            relation_type = str(item.get("relation_type", "")).strip()
            source_type = str(item.get("source_type", "")).strip()
            target_type = str(item.get("target_type", "")).strip()
            source = str(item.get("source", "")).strip()
            target = str(item.get("target", "")).strip()
            if relation_type not in RELATION_SCHEMAS:
                continue
            if source_type not in NODE_SCHEMAS or target_type not in NODE_SCHEMAS:
                continue
            if not source or not target:
                continue
            cleaned_rel.append(
                {
                    "source_type": source_type,
                    "source": source,
                    "target_type": target_type,
                    "target": target,
                    "relation_type": relation_type,
                    "track": INTERNAL_TRACK,
                    "evidence": str(item.get("evidence", "")).strip(),
                }
            )
        normalized["kg_relations"] = cleaned_rel

    if not normalized["kg_nodes"]:
        normalized["kg_nodes"] = [
            {
                "node_type": "Case",
                "name": normalized["case_name"],
                "track": INTERNAL_TRACK,
                "evidence": normalized["summary"][:120],
            }
        ]
    return normalized


def _read_mapping_excel(path: Path) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    if pd is None:
        return [], {"error": "pandas未安装，无法读取Excel"}
    if not path.exists():
        return [], {"error": f"Excel文件不存在: {path.as_posix()}"}
    try:
        sheets = pd.read_excel(path.as_posix(), sheet_name=None, dtype=str)
    except Exception as exc:
        return [], {"error": f"读取Excel失败: {exc}"}
    if not isinstance(sheets, dict):
        return [], {"error": "Excel内容格式错误"}

    def sheet_rows(name: str) -> List[Dict[str, Any]]:
        frame = sheets.get(name)
        if frame is None:
            return []
        frame = frame.fillna("")
        return frame.to_dict(orient="records")

    mapping: Dict[str, Dict[str, Any]] = {}

    def ensure_row(source_raw: Any) -> Optional[Dict[str, Any]]:
        source_file = _normalize_source_file(source_raw)
        if not source_file:
            return None
        key = _source_key(source_file)
        if key not in mapping:
            mapping[key] = _empty_mapping_row(source_file)
        return mapping[key]

    for item in sheet_rows("materials"):
        row = ensure_row(item.get("source_file", ""))
        if row is None:
            continue
        row["source_text_path"] = str(item.get("source_text_path", row.get("source_text_path", ""))).strip()
        row["project_name"] = str(item.get("project_name", row["project_name"])).strip() or row["project_name"]
        row["material_type"] = str(item.get("material_type", row["material_type"])).strip() or row["material_type"]
        row["award_level"] = str(item.get("award_level", row["award_level"])).strip() or row["award_level"]
        row["summary"] = str(item.get("summary", row["summary"])).strip()
        row["is_useful"] = _to_bool(item.get("is_useful"), True)
        row["quality_score"] = _to_int(item.get("quality_score"), 80)
        concepts_raw = str(item.get("concepts", "")).strip()
        if concepts_raw:
            row["concepts"] = _dedupe_str_list(re.split(r"[、,，;/；|]+", concepts_raw), 30)

    for item in sheet_rows("hyper_nodes"):
        row = ensure_row(item.get("source_file", ""))
        if row is None:
            continue
        node_name = str(item.get("node_name", "")).strip()
        node_value = str(item.get("node_value", "")).strip()
        if node_name in row["hypergraph_nodes"] and node_value:
            row["hypergraph_nodes"][node_name] = node_value

    for item in sheet_rows("hyper_edges"):
        row = ensure_row(item.get("source_file", ""))
        if row is None:
            continue
        edge_type = str(item.get("edge_type", "")).strip()
        if edge_type not in {schema.edge_type for schema in HYPEREDGE_SCHEMAS}:
            continue
        related_nodes_raw = str(item.get("related_nodes", "")).strip()
        related_nodes = [part.strip() for part in re.split(r"[、,，;/；|]+", related_nodes_raw) if part.strip()]
        related_nodes = [name for name in related_nodes if name in row["hypergraph_nodes"]]
        row["hypergraph_edges"].append(
            {
                "edge_type": edge_type,
                "status": str(item.get("status", "broken")).strip().lower() or "broken",
                "related_nodes": related_nodes,
                "reason": str(item.get("reason", "")).strip(),
            }
        )

    for item in sheet_rows("rules"):
        row = ensure_row(item.get("source_file", ""))
        if row is None:
            continue
        rid = str(item.get("rule_id", "")).strip().upper()
        if rid not in RULE_META:
            continue
        for rule in row["consistency_rules"]:
            if rule["rule_id"] == rid:
                rule["hit"] = _to_bool(item.get("hit"), False)
                rule["reason"] = str(item.get("reason", "")).strip()
                rule["evidence"] = str(item.get("evidence", "")).strip()
                break

    for item in sheet_rows("kg_nodes"):
        row = ensure_row(item.get("source_file", ""))
        if row is None:
            continue
        node_type = str(item.get("node_type", "")).strip()
        name = str(item.get("name", "")).strip()
        if node_type not in NODE_SCHEMAS or not name:
            continue
        row["kg_nodes"].append(
            {
                "node_type": node_type,
                "name": name,
                "track": INTERNAL_TRACK,
                "evidence": str(item.get("evidence", "")).strip(),
            }
        )

    for item in sheet_rows("kg_relations"):
        row = ensure_row(item.get("source_file", ""))
        if row is None:
            continue
        relation_type = str(item.get("relation_type", "")).strip()
        source_type = str(item.get("source_type", "")).strip()
        target_type = str(item.get("target_type", "")).strip()
        source = str(item.get("source", "")).strip()
        target = str(item.get("target", "")).strip()
        if relation_type not in RELATION_SCHEMAS:
            continue
        if source_type not in NODE_SCHEMAS or target_type not in NODE_SCHEMAS:
            continue
        if not source or not target:
            continue
        row["kg_relations"].append(
            {
                "source_type": source_type,
                "source": source,
                "target_type": target_type,
                "target": target,
                "relation_type": relation_type,
                "track": INTERNAL_TRACK,
                "evidence": str(item.get("evidence", "")).strip(),
            }
        )

    normalized_rows: List[Dict[str, Any]] = []
    for item in mapping.values():
        concept_from_nodes = [node["name"] for node in item.get("kg_nodes", []) if node.get("node_type") == "Concept"]
        item["concepts"] = _dedupe_str_list(item.get("concepts", []) + concept_from_nodes, 30)
        item["case_name"] = _build_case_name(item["source_file"])
        normalized = _normalize_mapping_row(item)
        if normalized:
            normalized_rows.append(normalized)
    normalized_rows.sort(key=lambda row: row.get("source_file", ""))
    return normalized_rows, {"sheet_names": list(sheets.keys()), "rows": len(normalized_rows)}


def _node_file_path(node_type: str) -> Path:
    return Path(f"./data/kg_data/{node_type.lower()}.json")


def _relation_file_path(relation_type: str) -> Path:
    return Path(f"./data/kg_data/{relation_type.lower()}_relation.json")


def _upsert_records(existing: List[Dict[str, Any]], incoming: List[Dict[str, Any]], unique_keys: Tuple[str, ...]) -> List[Dict[str, Any]]:
    index: Dict[Tuple[str, ...], Dict[str, Any]] = {}
    for row in existing:
        key = tuple(str(row.get(item, "")) for item in unique_keys)
        index[key] = row
    for row in incoming:
        key = tuple(str(row.get(item, "")) for item in unique_keys)
        if key in index:
            index[key].update(row)
        else:
            index[key] = row
    return list(index.values())


def _build_node_record(node_type: str, name: str, evidence: str, source_file: str) -> Optional[Dict[str, Any]]:
    if node_type not in NODE_SCHEMAS:
        return None
    clean_name = str(name).strip()
    if not clean_name:
        return None
    clean_track = INTERNAL_TRACK
    ev = str(evidence or "").strip()
    base: Dict[str, Any] = {"name": clean_name, "track": clean_track, "source_file": source_file, "mapping_origin": "manual_excel"}
    if node_type == "Concept":
        base.update({"definition": ev or clean_name, "difficulty": "中"})
    elif node_type == "Method":
        base.update({"steps": ev or "见手工Excel", "scenario": "双创项目"})
    elif node_type == "Task":
        base.update({"goal": ev or "见手工Excel", "acceptance": "见手工Excel"})
    elif node_type == "Artifact":
        base.update({"template": ev or "手工构建", "modules": ""})
    elif node_type == "Metric":
        base.update({"formula": ev or "见手工Excel", "threshold": ""})
    elif node_type == "Case":
        base.update({"award_level": "未知", "detail": ev or "手工导入"})
    elif node_type == "Mistake":
        base.update({"reason": ev or "见手工Excel", "severity": "中"})
    elif node_type == "RubricItem":
        base.update({"weight": 0.0, "criteria": ev or "见手工Excel"})
    elif node_type == "Evidence":
        base.update({"type": "manual_excel", "verify_standard": ev or "见手工Excel"})
    elif node_type == "UserProfile":
        base.update({"grade": "", "major": "", "project_track": clean_track})
    elif node_type == "Project":
        base.update({"stage": "manual_mapping", "owner": "manual"})
    elif node_type == "Rule":
        rid = clean_name.upper()
        if rid not in RULE_META:
            return None
        base = {"rule_id": rid, "name": rid, "severity": RULE_META[rid]["severity"], "track": clean_track, "source_file": source_file, "mapping_origin": "manual_excel"}
    return base


def _apply_mapping_to_kg_data(final_mapping_rows: List[Dict[str, Any]]) -> Dict[str, Any]:
    node_incoming: Dict[str, List[Dict[str, Any]]] = {node_type: [] for node_type in NODE_SCHEMAS.keys()}
    rel_incoming: Dict[str, List[Dict[str, Any]]] = {rel_type: [] for rel_type in RELATION_SCHEMAS}
    active_sources = {str(row.get("source_file", "")).strip() for row in final_mapping_rows if str(row.get("source_file", "")).strip()}
    pruned_empty_files: List[str] = []

    for row in final_mapping_rows:
        if not bool(row.get("is_useful", False)):
            continue
        source_file = str(row.get("source_file", "")).strip()
        if not source_file:
            continue
        case_name = str(row.get("case_name", _build_case_name(source_file))).strip() or _build_case_name(source_file)
        project_name = str(row.get("project_name", Path(source_file).stem)).strip() or Path(source_file).stem
        summary = str(row.get("summary", "")).strip()

        node_incoming["Case"].append(
            {
                "name": case_name,
                "track": INTERNAL_TRACK,
                "award_level": str(row.get("award_level", "未知")),
                "detail": summary,
                "source_file": source_file,
                "project_name": project_name,
                "mapping_origin": "manual_excel",
            }
        )
        node_incoming["Project"].append(
            {
                "name": project_name,
                "track": INTERNAL_TRACK,
                "stage": "manual_mapping",
                "owner": "manual",
                "source_file": source_file,
                "mapping_origin": "manual_excel",
            }
        )
        rel_incoming["RELATED_TO"].append(
            {
                "source_type": "Project",
                "source": project_name,
                "target_type": "Case",
                "target": case_name,
                "relation_type": "RELATED_TO",
                "track": INTERNAL_TRACK,
                "relation_strength": 1.0,
                "source_file": source_file,
                "mapping_origin": "manual_excel",
                "evidence": summary[:120],
            }
        )

        for concept in row.get("concepts", []):
            name = str(concept).strip()
            if not name:
                continue
            node_incoming["Concept"].append(
                {
                    "name": name,
                    "track": INTERNAL_TRACK,
                    "definition": name,
                    "difficulty": "中",
                    "source_file": source_file,
                    "mapping_origin": "manual_excel",
                }
            )
            rel_incoming["EXEMPLIFIED_BY"].append(
                {
                    "source_type": "Concept",
                    "source": name,
                    "target_type": "Case",
                    "target": case_name,
                    "relation_type": "EXEMPLIFIED_BY",
                    "track": INTERNAL_TRACK,
                    "relation_strength": 0.9,
                    "source_file": source_file,
                    "mapping_origin": "manual_excel",
                    "evidence": name,
                }
            )

        for node in row.get("kg_nodes", []):
            built = _build_node_record(
                node_type=str(node.get("node_type", "")).strip(),
                name=str(node.get("name", "")).strip(),
                evidence=str(node.get("evidence", "")).strip(),
                source_file=source_file,
            )
            if built is None:
                continue
            node_incoming[str(node.get("node_type", "")).strip()].append(built)

        for rel in row.get("kg_relations", []):
            relation_type = str(rel.get("relation_type", "")).strip()
            source_type = str(rel.get("source_type", "")).strip()
            target_type = str(rel.get("target_type", "")).strip()
            source = str(rel.get("source", "")).strip()
            target = str(rel.get("target", "")).strip()
            if relation_type not in RELATION_SCHEMAS:
                continue
            if source_type not in NODE_SCHEMAS or target_type not in NODE_SCHEMAS:
                continue
            if not source or not target:
                continue
            rel_incoming[relation_type].append(
                {
                    "source_type": source_type,
                    "source": source,
                    "target_type": target_type,
                    "target": target,
                    "relation_type": relation_type,
                    "track": INTERNAL_TRACK,
                    "relation_strength": 0.9,
                    "source_file": source_file,
                    "mapping_origin": "manual_excel",
                    "evidence": str(rel.get("evidence", "")).strip(),
                }
            )

        for rule in row.get("consistency_rules", []):
            if not bool(rule.get("hit", False)):
                continue
            rid = str(rule.get("rule_id", "")).strip().upper()
            if rid not in RULE_META:
                continue
            node_incoming["Rule"].append(
                {
                    "rule_id": rid,
                    "name": rid,
                    "severity": RULE_META[rid]["severity"],
                    "track": INTERNAL_TRACK,
                    "source_file": source_file,
                    "mapping_origin": "manual_excel",
                }
            )
            rel_incoming["RELATED_TO"].append(
                {
                    "source_type": "Rule",
                    "source": rid,
                    "target_type": "Case",
                    "target": case_name,
                    "relation_type": "RELATED_TO",
                    "track": INTERNAL_TRACK,
                    "relation_strength": 1.0,
                    "source_file": source_file,
                    "mapping_origin": "manual_excel",
                    "evidence": str(rule.get("evidence", "")) or str(rule.get("reason", "")),
                }
            )

    node_updated: Dict[str, int] = {}
    rel_updated: Dict[str, int] = {}

    for node_type in NODE_SCHEMAS.keys():
        path = _node_file_path(node_type)
        existing = _load_json(path)
        existing = [item for item in existing if item.get("mapping_origin") != "manual_excel"]
        merged = _upsert_records(existing, node_incoming[node_type], tuple(NODE_SCHEMAS[node_type]["unique_keys"]))
        if _save_or_delete_json(path, merged):
            pruned_empty_files.append(path.name)
        node_updated[node_type] = len(node_incoming[node_type])

    for rel_type in RELATION_SCHEMAS:
        path = _relation_file_path(rel_type)
        existing = _load_json(path)
        existing = [item for item in existing if item.get("mapping_origin") != "manual_excel"]
        merged = _upsert_records(existing, rel_incoming[rel_type], ("source_type", "target_type", "source", "target", "relation_type"))
        if _save_or_delete_json(path, merged):
            pruned_empty_files.append(path.name)
        rel_updated[rel_type] = len(rel_incoming[rel_type])

    return {
        "active_sources": sorted(active_sources),
        "pruned_empty_files": sorted(pruned_empty_files),
        "pruned_empty_count": len(pruned_empty_files),
        "node_updated": node_updated,
        "relation_updated": rel_updated,
        "case_path": _node_file_path("Case").as_posix(),
        "concept_path": _node_file_path("Concept").as_posix(),
        "relation_path": _relation_file_path("EXEMPLIFIED_BY").as_posix(),
    }


def _export_mapping_excel(mapping_records: List[Dict[str, Any]], path: Path) -> str:
    if pd is None:
        return ""
    materials_rows: List[Dict[str, Any]] = []
    hyper_nodes_rows: List[Dict[str, Any]] = []
    hyper_edges_rows: List[Dict[str, Any]] = []
    rules_rows: List[Dict[str, Any]] = []
    kg_nodes_rows: List[Dict[str, Any]] = []
    kg_rel_rows: List[Dict[str, Any]] = []

    for row in mapping_records:
        source_file = row.get("source_file", "")
        materials_rows.append(
            {
                "source_file": source_file,
                "source_text_path": row.get("source_text_path", ""),
                "project_name": row.get("project_name", ""),
                "material_type": row.get("material_type", ""),
                "award_level": row.get("award_level", ""),
                "is_useful": row.get("is_useful", True),
                "quality_score": row.get("quality_score", 80),
                "summary": row.get("summary", ""),
                "concepts": "、".join(row.get("concepts", [])),
            }
        )
        for node_name, node_value in row.get("hypergraph_nodes", {}).items():
            hyper_nodes_rows.append({"source_file": source_file, "node_name": node_name, "node_value": node_value})
        for edge in row.get("hypergraph_edges", []):
            hyper_edges_rows.append(
                {
                    "source_file": source_file,
                    "edge_type": edge.get("edge_type", ""),
                    "status": edge.get("status", ""),
                    "related_nodes": "、".join(edge.get("related_nodes", [])),
                    "reason": edge.get("reason", ""),
                }
            )
        for rule in row.get("consistency_rules", []):
            rules_rows.append(
                {
                    "source_file": source_file,
                    "rule_id": rule.get("rule_id", ""),
                    "severity": RULE_META.get(rule.get("rule_id", ""), {}).get("severity", ""),
                    "hit": rule.get("hit", False),
                    "reason": rule.get("reason", ""),
                    "evidence": rule.get("evidence", ""),
                }
            )
        for node in row.get("kg_nodes", []):
            kg_nodes_rows.append(
                {
                    "source_file": source_file,
                    "node_type": node.get("node_type", ""),
                    "name": node.get("name", ""),
                    "evidence": node.get("evidence", ""),
                }
            )
        for rel in row.get("kg_relations", []):
            kg_rel_rows.append(
                {
                    "source_file": source_file,
                    "source_type": rel.get("source_type", ""),
                    "source": rel.get("source", ""),
                    "target_type": rel.get("target_type", ""),
                    "target": rel.get("target", ""),
                    "relation_type": rel.get("relation_type", ""),
                    "evidence": rel.get("evidence", ""),
                }
            )

    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with pd.ExcelWriter(path.as_posix(), engine="openpyxl") as writer:
            pd.DataFrame(materials_rows).to_excel(writer, sheet_name="materials", index=False)
            pd.DataFrame(hyper_nodes_rows).to_excel(writer, sheet_name="hyper_nodes", index=False)
            pd.DataFrame(hyper_edges_rows).to_excel(writer, sheet_name="hyper_edges", index=False)
            pd.DataFrame(rules_rows).to_excel(writer, sheet_name="rules", index=False)
            pd.DataFrame(kg_nodes_rows).to_excel(writer, sheet_name="kg_nodes", index=False)
            pd.DataFrame(kg_rel_rows).to_excel(writer, sheet_name="kg_relations", index=False)
        return path.as_posix()
    except Exception:
        return ""


def create_manual_mapping_template(output_path: str = "") -> str:
    if pd is None:
        return ""
    path = Path(output_path) if output_path else DEFAULT_TEMPLATE_EXCEL_PATH
    node_names = sorted({node for schema in HYPEREDGE_SCHEMAS for node in schema.nodes})
    edge_names = [schema.edge_type for schema in HYPEREDGE_SCHEMAS]
    material_types = [
        "business_plan",
        "pitch_ppt",
        "research_report",
        "survey_report",
        "proposal",
        "other",
    ]
    instructions = [
        {
            "sheet_name": "materials",
            "required": "是",
            "one_row_per": "每个源文件 1 行",
            "purpose": "定义案例主信息，决定是否导入、项目摘要、概念标签和质量分。",
            "key_columns": "source_file / project_name / material_type / award_level / is_useful / quality_score / summary / concepts",
            "notes": "source_file 必须唯一；is_useful=false 的行不会进入最终案例库。",
        },
        {
            "sheet_name": "hyper_nodes",
            "required": "建议",
            "one_row_per": "每个源文件 x 每个超图节点 1 行",
            "purpose": "补齐项目在超图里的节点值，例如客户细分、价值主张、市场规模、里程碑等。",
            "key_columns": "source_file / node_name / node_value",
            "notes": "node_name 必须来自 enum_hyperedges_and_nodes 工作表中的 node_name。",
        },
        {
            "sheet_name": "hyper_edges",
            "required": "建议",
            "one_row_per": "每个源文件 x 每个超边 1 行",
            "purpose": "人工判断该项目在某个超边上是否闭环。",
            "key_columns": "source_file / edge_type / status / related_nodes / reason",
            "notes": "status 只能填 closed 或 broken；related_nodes 用 顿号/逗号 分隔。",
        },
        {
            "sheet_name": "rules",
            "required": "建议",
            "one_row_per": "每个源文件 x 每条规则 1 行",
            "purpose": "标注 H1-H25 是否命中，用于案例反例、风险诊断和规则库。",
            "key_columns": "source_file / rule_id / severity / hit / reason / evidence",
            "notes": "hit 建议填 TRUE/FALSE；evidence 尽量写原文证据片段。",
        },
        {
            "sheet_name": "kg_nodes",
            "required": "可选",
            "one_row_per": "每个自定义知识节点 1 行",
            "purpose": "补充 Concept/Method/Metric/Project/Case/Rule 等图谱节点。",
            "key_columns": "source_file / node_type / name / evidence",
            "notes": "node_type 必须来自 enum_kg_types 工作表中的 node_type。",
        },
        {
            "sheet_name": "kg_relations",
            "required": "可选",
            "one_row_per": "每条知识关系 1 行",
            "purpose": "补充节点之间的关系，如 USES / MEASURED_BY / RELATED_TO。",
            "key_columns": "source_file / source_type / source / target_type / target / relation_type / evidence",
            "notes": "source_type/target_type 必须与 kg_nodes 中节点类型一致；relation_type 必须来自 enum_kg_types。",
        },
    ]
    materials = [
        {
            "source_file": "BP/你的项目.pdf",
            "source_text_path": "data/corpus/award_materials_text/business_plan/BP_你的项目.txt",
            "project_name": "你的项目名",
            "material_type": "business_plan",
            "award_level": "省级",
            "is_useful": True,
            "quality_score": 90,
            "summary": "项目摘要（建议100-300字）",
            "concepts": "TAM、SAM、SOM、PMF",
            "fill_example": "若该材料确实能代表一个获奖/优秀项目案例，就填 TRUE 并补摘要；否则填 FALSE。",
        }
    ]
    hyper_nodes = [{"source_file": "BP/你的项目.pdf", "node_name": node, "node_value": "", "fill_example": ""} for node in node_names]
    hyper_edges = [
        {
            "source_file": "BP/你的项目.pdf",
            "edge_type": schema.edge_type,
            "status": "closed",
            "related_nodes": "、".join(schema.nodes),
            "reason": "人工判断闭环成立",
            "covered_rules": "、".join(schema.rules),
        }
        for schema in HYPEREDGE_SCHEMAS
    ]
    rules = [
        {
            "source_file": "BP/你的项目.pdf",
            "rule_id": rid,
            "severity": meta["severity"],
            "hit": False,
            "reason": "",
            "evidence": "",
            "rule_name": meta["name"],
        }
        for rid, meta in RULE_META.items()
    ]
    kg_nodes = [
        {"source_file": "BP/你的项目.pdf", "node_type": "Project", "name": "你的项目名", "evidence": "手工构建项目节点"},
        {"source_file": "BP/你的项目.pdf", "node_type": "Concept", "name": "TAM", "evidence": "总市场规模"},
        {"source_file": "BP/你的项目.pdf", "node_type": "Method", "name": "用户访谈", "evidence": "完成30份深访"},
        {"source_file": "BP/你的项目.pdf", "node_type": "Metric", "name": "转化率", "evidence": "目标>20%"},
    ]
    kg_rel = [
        {"source_file": "BP/你的项目.pdf", "source_type": "Project", "source": "你的项目名", "target_type": "Method", "target": "用户访谈", "relation_type": "USES", "evidence": "用于需求验证"},
        {"source_file": "BP/你的项目.pdf", "source_type": "Method", "source": "用户访谈", "target_type": "Metric", "target": "转化率", "relation_type": "MEASURED_BY", "evidence": "访谈结果量化为转化率"},
    ]
    enum_hyper_rows = []
    for schema in HYPEREDGE_SCHEMAS:
        for node in schema.nodes:
            enum_hyper_rows.append(
                {
                    "edge_type": schema.edge_type,
                    "node_name": node,
                    "covered_rules": "、".join(schema.rules),
                }
            )
    enum_kg_types = [
        {"kind": "node_type", "value": node_type, "description": "图谱节点类型"}
        for node_type in NODE_SCHEMAS.keys()
    ] + [
        {"kind": "relation_type", "value": rel_type, "description": "图谱关系类型"}
        for rel_type in RELATION_SCHEMAS
    ] + [
        {"kind": "material_type", "value": item, "description": "素材类型枚举"}
        for item in material_types
    ]

    path.parent.mkdir(parents=True, exist_ok=True)
    with pd.ExcelWriter(path.as_posix(), engine="openpyxl") as writer:
        pd.DataFrame(instructions).to_excel(writer, sheet_name="instructions", index=False)
        pd.DataFrame(materials).to_excel(writer, sheet_name="materials", index=False)
        pd.DataFrame(hyper_nodes).to_excel(writer, sheet_name="hyper_nodes", index=False)
        pd.DataFrame(hyper_edges).to_excel(writer, sheet_name="hyper_edges", index=False)
        pd.DataFrame(rules).to_excel(writer, sheet_name="rules", index=False)
        pd.DataFrame(kg_nodes).to_excel(writer, sheet_name="kg_nodes", index=False)
        pd.DataFrame(kg_rel).to_excel(writer, sheet_name="kg_relations", index=False)
        pd.DataFrame(enum_hyper_rows).to_excel(writer, sheet_name="enum_hyperedges_and_nodes", index=False)
        pd.DataFrame(enum_kg_types).to_excel(writer, sheet_name="enum_kg_types", index=False)
    return path.as_posix()


def import_award_materials(
    input_dir: str = "",
    min_text_length: int = 120,
    min_bp_score: int = 55,
    min_ppt_score: int = 45,
    mapping_mode: str = "",
    mapping_excel_path: str = "",
) -> Dict[str, Any]:
    _ = (input_dir, min_text_length, min_bp_score, min_ppt_score, mapping_mode)
    excel_path = Path(mapping_excel_path) if mapping_excel_path else DEFAULT_MAPPING_EXCEL_PATH
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    DEFAULT_TEXT_DIR.mkdir(parents=True, exist_ok=True)

    template_path = create_manual_mapping_template()
    rows, read_meta = _read_mapping_excel(excel_path)
    failed: List[Dict[str, Any]] = []
    if not rows:
        failed.append({"file": excel_path.as_posix(), "reason": read_meta.get("error", "Excel中没有可导入记录")})

    final_mapping_rows = [_normalize_mapping_row(row) for row in rows if row]
    final_mapping_rows = [row for row in final_mapping_rows if row]
    index_rows: List[Dict[str, Any]] = []
    rejected: List[Dict[str, Any]] = []
    accepted_count = 0

    for row in final_mapping_rows:
        source_file = str(row.get("source_file", "")).strip()
        is_useful = bool(row.get("is_useful", False))
        index_rows.append(
            {
                "case_name": row.get("case_name", _build_case_name(source_file)),
                "project_name": row.get("project_name", ""),
                "material_type": row.get("material_type", ""),
                "award_level": row.get("award_level", "未知"),
                "source_file": source_file,
                "source_text_path": row.get("source_text_path", ""),
                "summary": row.get("summary", ""),
                "concepts": row.get("concepts", []),
                "text_length": 0,
                "needs_ocr": False,
                "extract_method": "manual_excel",
                "quality_score": row.get("quality_score", 80),
                "quality_reasons": row.get("quality_reasons", []),
                "is_useful": is_useful,
            }
        )
        if is_useful:
            accepted_count += 1
        else:
            rejected.append(
                {
                    "file": source_file,
                    "case_name": row.get("case_name", _build_case_name(source_file)),
                    "material_type": row.get("material_type", ""),
                    "extract_method": "manual_excel",
                    "reason": "is_useful=false",
                    "quality_score": row.get("quality_score", 80),
                    "quality_reasons": row.get("quality_reasons", []),
                }
            )

    DEFAULT_INDEX_PATH.parent.mkdir(parents=True, exist_ok=True)
    DEFAULT_INDEX_PATH.write_text(json.dumps(index_rows, ensure_ascii=False, indent=2), encoding="utf-8")
    MAPPING_JSON_PATH.parent.mkdir(parents=True, exist_ok=True)
    MAPPING_JSON_PATH.write_text(json.dumps(final_mapping_rows, ensure_ascii=False, indent=2), encoding="utf-8")
    auto_excel_path = _export_mapping_excel(final_mapping_rows, MAPPING_EXCEL_AUTO_PATH)
    final_excel_path = _export_mapping_excel(final_mapping_rows, MAPPING_EXCEL_FINAL_PATH)

    if final_mapping_rows:
        kg_apply_report = _apply_mapping_to_kg_data(final_mapping_rows)
    else:
        kg_apply_report = {
            "active_sources": [],
            "pruned_empty_files": [],
            "pruned_empty_count": 0,
            "node_updated": {name: 0 for name in NODE_SCHEMAS.keys()},
            "relation_updated": {name: 0 for name in RELATION_SCHEMAS},
            "case_path": CASE_PATH.as_posix(),
            "concept_path": CONCEPT_PATH.as_posix(),
            "relation_path": EXEMPLIFIED_PATH.as_posix(),
        }

    report = {
        "time": datetime.now(CN_TZ).isoformat(),
        "mode": "manual_excel_only",
        "mapping_mode_effective": "manual_excel_only",
        "mapping_excel_path": excel_path.as_posix(),
        "mapping_template_path": template_path,
        "processed_count": len(final_mapping_rows),
        "accepted_count": accepted_count,
        "rejected_count": len(rejected),
        "failed_count": len(failed),
        "failed": failed,
        "rejected": rejected,
        "mapping_total_count": len(final_mapping_rows),
        "mapping_active_sources": kg_apply_report.get("active_sources", []),
        "manual_mapping_used": True,
        "manual_mapping_rows": len(final_mapping_rows),
        "excel_read_meta": read_meta,
        "index_path": DEFAULT_INDEX_PATH.as_posix(),
        "mapping_json_path": MAPPING_JSON_PATH.as_posix(),
        "mapping_auto_excel_path": auto_excel_path,
        "mapping_final_excel_path": final_excel_path,
        "case_path": kg_apply_report.get("case_path", CASE_PATH.as_posix()),
        "concept_path": kg_apply_report.get("concept_path", CONCEPT_PATH.as_posix()),
        "relation_path": kg_apply_report.get("relation_path", EXEMPLIFIED_PATH.as_posix()),
        "kg_apply_report": kg_apply_report,
        "neo4j_visual_queries": [
            "MATCH (n) WHERE n.mapping_origin='manual_excel' RETURN n LIMIT 300",
            "MATCH (a)-[r]->(b) WHERE r.mapping_origin='manual_excel' RETURN a,r,b LIMIT 300",
        ],
    }
    REPORT_PATH.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description="手工Excel映射导入（不做自动抽取）")
    parser.add_argument("--mapping-excel-path", default=str(DEFAULT_MAPPING_EXCEL_PATH))
    parser.add_argument("--export-template", action="store_true")
    parser.add_argument("--template-output", default=str(DEFAULT_TEMPLATE_EXCEL_PATH))
    args = parser.parse_args()

    if args.export_template:
        path = create_manual_mapping_template(args.template_output)
        print(json.dumps({"template_path": path}, ensure_ascii=False, indent=2))
        return

    report = import_award_materials(mapping_excel_path=args.mapping_excel_path)
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
