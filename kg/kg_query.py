import json
import os
import re
import time
from collections import defaultdict
from typing import Any, Dict, List, Optional

from kg.kg_cypher import (
    query_case_by_concept,
    query_common_mistake_by_rule,
    query_evidence_for_concept,
    query_multi_relations,
    query_node_detail,
    query_relations_by_node,
    query_rubric_item,
    query_tasks_for_mistake
)
from kg.neo4j_config import neo4j_config
from kg.unified_graph_builder import ensure_unified_graph_assets

KG_DATA_DIR = "./data/kg_data"
_SYNTHETIC_NAME_PATTERN = re.compile(r"^[A-Za-z]+_\d{3}$")
_NORMALIZE_NAME_RE = re.compile(r"[^0-9A-Za-z\u4e00-\u9fff]+")


def _normalize_name_key(value: Any) -> str:
    return _NORMALIZE_NAME_RE.sub("", str(value or "")).lower()


def _local_data_signature() -> str:
    if not os.path.exists(KG_DATA_DIR):
        return "kg_data:missing"
    parts: List[str] = []
    for filename in sorted(os.listdir(KG_DATA_DIR)):
        if not filename.endswith(".json"):
            continue
        path = os.path.join(KG_DATA_DIR, filename)
        try:
            parts.append(f"{filename}:{int(os.path.getmtime(path))}:{int(os.path.getsize(path))}")
        except Exception:
            parts.append(f"{filename}:error")
    return "|".join(parts)


def _track_match(item_track: Any, track: Optional[str]) -> bool:
    target = str(track or "").strip()
    current = str(item_track or "").strip()
    if not target or target in {"所有赛道", "未分类"}:
        return True
    return current in {"", target, "所有赛道", "未分类"}


def _name_match_score(candidate: Any, query: Any) -> int:
    current = str(candidate or "").strip()
    target = str(query or "").strip()
    if not current or not target:
        return 0
    if current == target:
        return 4
    current_norm = _normalize_name_key(current)
    target_norm = _normalize_name_key(target)
    if not current_norm or not target_norm:
        return 0
    if current_norm == target_norm:
        return 3
    if len(target_norm) >= 4 and target_norm in current_norm:
        return 2
    if len(current_norm) >= 4 and current_norm in target_norm:
        return 1
    return 0


class KGQueryClient:
    def __init__(self):
        self.local_nodes: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
        self.local_relations: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
        self._local_signature = ""
        self._last_refresh_at = 0.0
        # 添加关系索引以加速查询
        self._relation_source_index: Dict[str, List[Dict[str, Any]]] = {}
        self._load_local_data()

    def ensure_local_cache(self, max_age_seconds: float = 4.0) -> None:
        current = time.time()
        if self._last_refresh_at and current - self._last_refresh_at <= max(0.0, float(max_age_seconds or 0.0)):
            return
        self.refresh_local_cache()

    def get_local_signature(self) -> str:
        return str(self._local_signature or "").strip()

    def refresh_local_cache(self, force: bool = False) -> None:
        ensure_unified_graph_assets(force=force)
        signature = _local_data_signature()
        if (
            not force
            and signature
            and signature == self._local_signature
            and (self.local_nodes or self.local_relations)
        ):
            self._last_refresh_at = time.time()
            return
        self.local_nodes = defaultdict(list)
        self.local_relations = defaultdict(list)
        self._load_local_data()

    def _load_local_data(self) -> None:
        ensure_unified_graph_assets()
        if not os.path.exists(KG_DATA_DIR):
            self._local_signature = "kg_data:missing"
            self._last_refresh_at = time.time()
            return
        for filename in os.listdir(KG_DATA_DIR):
            if not filename.endswith(".json"):
                continue
            path = os.path.join(KG_DATA_DIR, filename)
            try:
                with open(path, "r", encoding="utf-8") as file:
                    data = json.load(file)
            except Exception:
                continue
            key = filename.replace(".json", "")
            if key.endswith("_relation"):
                rows = data if isinstance(data, list) else []
                cleaned = []
                for row in rows:
                    if not isinstance(row, dict):
                        continue
                    source = str(row.get("source", "")).strip()
                    target = str(row.get("target", "")).strip()
                    if _SYNTHETIC_NAME_PATTERN.match(source) and _SYNTHETIC_NAME_PATTERN.match(target):
                        continue
                    cleaned.append(row)
                self.local_relations[key] = cleaned
            else:
                rows = data if isinstance(data, list) else []
                cleaned = []
                for row in rows:
                    if not isinstance(row, dict):
                        continue
                    name = str(row.get("name", "")).strip()
                    if _SYNTHETIC_NAME_PATTERN.match(name):
                        continue
                    cleaned.append(row)
                self.local_nodes[key] = cleaned
        # 构建关系索引以加速查询
        self._relation_source_index = {}
        for rel_type, rows in self.local_relations.items():
            for row in rows:
                if not isinstance(row, dict):
                    continue
                source = str(row.get("source", "")).strip()
                if source:
                    if source not in self._relation_source_index:
                        self._relation_source_index[source] = []
                    self._relation_source_index[source].append(row)
        self._local_signature = _local_data_signature()
        self._last_refresh_at = time.time()

    def _fallback_find_node(self, node_type: str, name: str, track: Optional[str] = None) -> List[Dict[str, Any]]:
        key = node_type.lower()
        items = self.local_nodes.get(key, [])
        scored: List[tuple] = []
        for item in items:
            if not _track_match(item.get("track"), track):
                continue
            score = _name_match_score(item.get("name"), name)
            if score <= 0:
                continue
            scored.append((score, item))
        scored.sort(key=lambda row: (-row[0], str(row[1].get("name", ""))))
        return [row[1] for row in scored[:6]]

    def query_node(self, node_type: str, name: str, track: Optional[str] = None) -> List[Dict[str, Any]]:
        if neo4j_config.is_connected():
            query = query_node_detail(node_type)
            rows = neo4j_config.run_read(query, {"value": name})
            if rows:
                return rows
        return self._fallback_find_node(node_type, name, track)

    def query_relation(self, node_name: str, relation_type: Optional[str] = None, track: Optional[str] = None) -> List[Dict[str, Any]]:
        if neo4j_config.is_connected():
            query = query_relations_by_node()
            rows = neo4j_config.run_read(query, {"name": node_name, "relation_type": relation_type})
            if rows:
                return rows
        exact_name = str(node_name or "").strip()
        # 使用索引快速查找
        exact_rows = self._relation_source_index.get(exact_name, [])
        if relation_type is not None:
            exact_rows = [r for r in exact_rows if r.get("relation_type") == relation_type]
        if exact_rows:
            exact_rows = list(exact_rows)  # 复制以避免修改原索引
            exact_rows.sort(key=lambda item: (str(item.get("relation_type", "")), str(item.get("target", ""))))
            return exact_rows[:24]
        # 如果没找到精确匹配，尝试模糊匹配
        candidate_names = {exact_name}
        query_norm = _normalize_name_key(node_name)
        if query_norm:
            for rows in self.local_nodes.values():
                for item in rows:
                    if not isinstance(item, dict):
                        continue
                    if not _track_match(item.get("track"), track):
                        continue
                    score = _name_match_score(item.get("name"), node_name)
                    if score > 0:
                        candidate_names.add(str(item.get("name", "")).strip())
                    if len(candidate_names) >= 8:
                        break
                if len(candidate_names) >= 8:
                    break
        scored: List[tuple] = []
        for rel_name, rows in self.local_relations.items():
            for row in rows:
                source = str(row.get("source", "")).strip()
                if relation_type is not None and row.get("relation_type") != relation_type:
                    continue
                score = 0
                if source in candidate_names:
                    score = 4
                else:
                    score = _name_match_score(source, node_name)
                if score <= 0:
                    continue
                scored.append((score, row))
        scored.sort(key=lambda item: (-item[0], str(item[1].get("source", "")), str(item[1].get("target", ""))))
        return [item[1] for item in scored[:24]]

    def query_multi_relation(self, node_name: str, track: Optional[str] = None) -> List[Dict[str, Any]]:
        if neo4j_config.is_connected():
            query = query_multi_relations()
            rows = neo4j_config.run_read(query, {"name": node_name})
            if rows:
                return rows
        first_hop = self.query_relation(node_name=node_name)
        second_hop = []
        for rel in first_hop:
            target = rel.get("target")
            if target:
                second_hop.extend(self.query_relation(node_name=target))
        return [{"first_hop": first_hop, "second_hop": second_hop}]

    def query_rubric(self, name: str, track: Optional[str] = None) -> List[Dict[str, Any]]:
        if neo4j_config.is_connected():
            rows = neo4j_config.run_read(query_rubric_item(), {"name": name})
            if rows:
                return rows
        return self._fallback_find_node("rubricitem", name, track)

    def query_case(self, name: str, track: Optional[str] = None) -> List[Dict[str, Any]]:
        if neo4j_config.is_connected():
            rows = neo4j_config.run_read(query_case_by_concept(), {"name": name, "track": track})
            if rows:
                return rows
        relation_rows = self.query_relation(node_name=name, relation_type="EXEMPLIFIED_BY", track=track)
        case_names = [row.get("target") for row in relation_rows]
        cases = []
        for case_name in case_names:
            cases.extend(self._fallback_find_node("case", case_name, track))
        return cases

    def query_evidence(self, name: str, track: Optional[str] = None) -> List[Dict[str, Any]]:
        if neo4j_config.is_connected():
            rows = neo4j_config.run_read(query_evidence_for_concept(), {"name": name})
            if rows:
                return rows
        relation_rows = self.query_relation(node_name=name, relation_type="EVIDENCED_BY", track=track)
        evidence_names = [row.get("target") for row in relation_rows]
        evidence = []
        for ev_name in evidence_names:
            evidence.extend(self._fallback_find_node("evidence", ev_name, track))
        return evidence

    def query_tasks_for_mistake(self, mistake_name: str, track: Optional[str] = None) -> List[Dict[str, Any]]:
        if neo4j_config.is_connected():
            rows = neo4j_config.run_read(query_tasks_for_mistake(), {"name": mistake_name})
            if rows:
                return rows
        relation_rows = self.query_relation(node_name=mistake_name, relation_type="FIX_STRATEGY", track=track)
        task_names = [row.get("target") for row in relation_rows]
        tasks = []
        for task_name in task_names:
            tasks.extend(self._fallback_find_node("task", task_name, track))
            tasks.extend(self._fallback_find_node("method", task_name, track))
        return tasks

    def query_common_mistake_and_fix(self, rule_id: str) -> Dict[str, str]:
        if neo4j_config.is_connected():
            rows = neo4j_config.run_read(query_common_mistake_by_rule(), {"rule_id": rule_id})
            if rows:
                first = rows[0]
                mistake = first.get("m", {}).get("name", "")
                fix_name = ""
                t = first.get("t")
                if isinstance(t, dict):
                    fix_name = t.get("name", "")
                return {"common_mistake": mistake, "fix_strategy": fix_name}

        rule_nodes = self.local_nodes.get("rule", [])
        target_rule = next((item for item in rule_nodes if item.get("rule_id") == rule_id), None)
        if not target_rule:
            return {}
        mistake_name = target_rule.get("common_mistake", "")
        fix_strategy = target_rule.get("fix_strategy", "")
        return {"common_mistake": mistake_name, "fix_strategy": fix_strategy}


query_client = KGQueryClient()
