import argparse
import json
import re
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Tuple
from zoneinfo import ZoneInfo

from hypergraph.hypergraph_schema import HYPEREDGE_SCHEMAS, RULE_META, RULE_TO_HYPEREDGE, RULE_TO_NODES
from kg.kg_schema import NODE_SCHEMAS


PROJECT_ROOT = Path(__file__).resolve().parents[1]
INDEX_PATH = PROJECT_ROOT / "data" / "corpus" / "award_materials_index.json"
CASE_PATH = PROJECT_ROOT / "data" / "kg_data" / "case.json"
CONCEPT_PATH = PROJECT_ROOT / "data" / "kg_data" / "concept.json"
PROJECT_PATH = PROJECT_ROOT / "data" / "kg_data" / "project.json"
EXEMPLIFIED_PATH = PROJECT_ROOT / "data" / "kg_data" / "exemplified_by_relation.json"
RELATED_PATH = PROJECT_ROOT / "data" / "kg_data" / "related_to_relation.json"
REPORT_PATH = PROJECT_ROOT / "data" / "report" / "award_corpus_import_report.json"
COMPAT_REPORT_PATH = PROJECT_ROOT / "data" / "report" / "award_case_import_report.json"
CN_TZ = ZoneInfo("Asia/Shanghai")

MATERIAL_PRIORITY = {"business_plan": 0, "pitch_ppt": 1, "research_report": 2}
TRACK_HINTS = [
    ("校园服务", ["校园", "宿舍", "大学", "高校", "快递", "勤工", "二手书"]),
    ("社区服务", ["社区", "便民", "邻里", "养老", "银发"]),
    ("农业/乡村振兴", ["农业", "农产", "助农", "乡村", "种植", "农户"]),
    ("文化文旅", ["文旅", "文博", "文创", "非遗", "会展", "演出", "表演"]),
    ("灵活用工", ["兼职", "用工", "岗位匹配", "灵活就业"]),
    ("生活服务", ["家政", "宠物", "陪护", "代寄", "配送"]),
]
CONCEPT_HINTS = [
    "校园", "快递", "夜间取件", "代寄", "勤工俭学", "兼职", "灵活用工", "农产品", "助农",
    "非遗", "文创", "社区服务", "银发", "家政", "宠物", "二手书", "乡村文旅", "数字导览",
    "数字表演", "云交互", "数字文博", "会展", "小程序", "智能匹配",
]


def clean_text(value: Any) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip()


def normalize_source_file(value: str) -> str:
    text = str(value or "").replace("\\", "/").strip()
    text = re.sub(r"\s*/\s*", "/", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def load_json(path: Path) -> List[Dict[str, Any]]:
    if not path.exists():
        return []
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return []
    return payload if isinstance(payload, list) else []


def save_json(path: Path, payload: List[Dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def unique_strings(values: List[str], limit: int = 16) -> List[str]:
    seen = set()
    rows: List[str] = []
    for item in values:
        value = clean_text(item)
        if not value:
            continue
        key = value.lower()
        if key in seen:
            continue
        seen.add(key)
        rows.append(value)
        if len(rows) >= limit:
            break
    return rows


def canonical_material_type(value: str) -> str:
    text = clean_text(value).lower()
    normalized = re.sub(r"[^a-z_]", "", text)
    if normalized in {"businessplan", "business_plan", "bp"}:
        return "business_plan"
    if normalized in {"pitchppt", "pitch_ppt", "ppt"}:
        return "pitch_ppt"
    if normalized in {"researchreport", "research_report", "research", "report"}:
        return "research_report"
    return text or "business_plan"


def project_key_from_source(source_file: str) -> Tuple[str, str]:
    parts = [part for part in normalize_source_file(source_file).split("/") if part]
    if len(parts) >= 2:
        return parts[0], parts[1]
    if len(parts) == 1:
        return "未分类", parts[0]
    return "未分类", "未命名项目"


def read_text_file(path_value: str) -> str:
    raw = clean_text(path_value)
    if not raw:
        return ""
    path = Path(raw)
    if not path.is_absolute():
        path = PROJECT_ROOT / path
    if not path.exists():
        return ""
    try:
        return path.read_text(encoding="utf-8", errors="ignore")
    except Exception:
        return ""


def parse_project_name(content: str) -> str:
    match = re.search(r"\[项目名称\]\s*(.+?)(?:\n|$)", str(content or ""), flags=re.S)
    return clean_text(match.group(1)) if match else ""


def parse_sections(content: str) -> List[Tuple[str, str]]:
    lines = [line.rstrip() for line in str(content or "").splitlines()]
    sections: List[Tuple[str, str]] = []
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
        title = clean_text(lines[idx])
        idx += 1
        body_lines: List[str] = []
        while idx < len(lines):
            current = lines[idx].strip()
            if current.startswith("[") and current.endswith("]"):
                break
            body_lines.append(lines[idx])
            idx += 1
        body = clean_text("\n".join(body_lines))
        if title and body:
            sections.append((title, body))
    return sections


def excerpt(value: str, limit: int = 180) -> str:
    text = clean_text(value)
    if len(text) <= limit:
        return text
    return text[: max(0, limit - 1)].rstrip() + "…"


def pick_best_summary(group: Dict[str, Any]) -> str:
    candidates: List[str] = []
    bp_sections = group["sections"].get("business_plan", [])
    if bp_sections:
        focused_parts: List[str] = []
        for title, body in bp_sections:
            if title in {"问题场景", "核心方案", "市场规模", "收入模型", "证据与进展", "关键发现"} and body:
                focused_parts.append(f"{title}：{excerpt(body, 90)}")
        if focused_parts:
            candidates.append("；".join(focused_parts[:5]))
    for material in ("business_plan", "pitch_ppt", "research_report"):
        row = group["materials"].get(material, {})
        summary = clean_text(row.get("summary", ""))
        if summary:
            candidates.append(summary)
    for material in ("business_plan", "pitch_ppt", "research_report"):
        content = group["contents"].get(material, "")
        sections = group["sections"].get(material, [])
        if sections:
            for title, body in sections:
                if title in {"项目概述", "问题场景", "核心方案", "关键发现", "一句话价值主张"} and body:
                    candidates.append(body)
        if content:
            candidates.append(clean_text(content[:400]))
    candidates = [candidate for candidate in candidates if candidate]
    return max(candidates, key=len) if candidates else ""


def extract_project_name(group: Dict[str, Any]) -> str:
    for material in ("business_plan", "pitch_ppt", "research_report"):
        row = group["materials"].get(material, {})
        direct = clean_text(row.get("project_name", ""))
        if direct:
            return direct
        parsed = parse_project_name(group["contents"].get(material, ""))
        if parsed:
            return parsed
    return group["project_dir"]


def infer_track(project_name: str, summary: str, content_text: str) -> str:
    text = " ".join([clean_text(project_name), clean_text(summary), clean_text(content_text)])
    for track, hints in TRACK_HINTS:
        if any(hint in text for hint in hints):
            return track
    return "未分类"


def split_project_name_tokens(project_name: str) -> List[str]:
    tokens = [clean_text(project_name)]
    tokens.extend(clean_text(part) for part in re.split(r"[·\-—:：()（）/]", project_name))
    return [token for token in tokens if len(token) >= 2]


def extract_concepts(project_name: str, summary: str, existing: List[str], content_text: str) -> List[str]:
    concepts: List[str] = []
    concepts.extend(existing)
    concepts.extend(split_project_name_tokens(project_name))
    whole = " ".join([project_name, summary, content_text])
    for hint in CONCEPT_HINTS:
        if hint in whole:
            concepts.append(hint)
    return unique_strings(concepts, limit=12)


def choose_award_level(group: Dict[str, Any]) -> str:
    for material in ("business_plan", "pitch_ppt", "research_report"):
        value = clean_text(group["materials"].get(material, {}).get("award_level", ""))
        if value and value != "本地材料":
            return value
    return clean_text(group["materials"].get("business_plan", {}).get("award_level", "")) or "本地材料"


def choose_quality_score(group: Dict[str, Any]) -> int:
    rows = []
    for row in group["materials"].values():
        try:
            rows.append(int(row.get("quality_score", 0) or 0))
        except Exception:
            continue
    if not rows:
        return 80
    return max(0, min(100, round(sum(rows) / len(rows))))


def aggregate_projects(index_rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    grouped: Dict[Tuple[str, str], Dict[str, Any]] = {}
    for row in index_rows:
        if not isinstance(row, dict):
            continue
        source_file = normalize_source_file(row.get("source_file", ""))
        if not source_file:
            continue
        competition, project_dir = project_key_from_source(source_file)
        group = grouped.setdefault(
            (competition, project_dir),
            {
                "competition": competition,
                "project_dir": project_dir,
                "rows": [],
                "materials": {},
                "contents": {},
                "sections": {},
            },
        )
        material_type = canonical_material_type(row.get("material_type", ""))
        content = read_text_file(row.get("source_text_path", ""))
        group["rows"].append(row)
        group["materials"][material_type] = dict(row)
        group["contents"][material_type] = content
        group["sections"][material_type] = parse_sections(content)

    projects: List[Dict[str, Any]] = []
    for (_competition, _project_dir), group in sorted(grouped.items(), key=lambda item: item[0]):
        combined_content = "\n".join(
            group["contents"].get(material, "")
            for material in sorted(group["contents"].keys(), key=lambda item: MATERIAL_PRIORITY.get(item, 9))
        )
        project_name = extract_project_name(group)
        summary = pick_best_summary(group)
        existing_concepts: List[str] = []
        for row in group["rows"]:
            values = row.get("concepts", [])
            if isinstance(values, list):
                existing_concepts.extend(values)
        concepts = extract_concepts(project_name, summary, existing_concepts, combined_content[:5000])
        available_materials = sorted(group["materials"].keys(), key=lambda item: MATERIAL_PRIORITY.get(item, 9))
        ordered_source_files = [
            normalize_source_file(group["materials"][material].get("source_file", ""))
            for material in available_materials
            if normalize_source_file(group["materials"][material].get("source_file", ""))
        ]
        projects.append(
            {
                "competition": group["competition"],
                "project_dir": group["project_dir"],
                "project_name": project_name,
                "summary": summary,
                "concepts": concepts,
                "award_level": choose_award_level(group),
                "quality_score": choose_quality_score(group),
                "track": infer_track(project_name, summary, combined_content[:5000]),
                "available_materials": available_materials,
                "primary_source_file": ordered_source_files[0] if ordered_source_files else f"{group['competition']}/{group['project_dir']}",
                "source_files": ordered_source_files,
                "material_rows": group["materials"],
                "sections": group["sections"],
                "combined_content": combined_content,
            }
        )
    return projects


NODE_SECTION_HINTS: Dict[str, List[str]] = {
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


def select_section_excerpt(project: Dict[str, Any], title_keywords: List[str], limit: int = 180) -> str:
    for material in ("business_plan", "pitch_ppt", "research_report"):
        for title, body in project["sections"].get(material, []):
            if any(keyword in title for keyword in title_keywords):
                return excerpt(body, limit)
    return ""


def extract_numbered_excerpt(text: str, limit: int = 180) -> str:
    cleaned = clean_text(text)
    match = re.search(r"([^。；]{0,90}\d+[^。；]{0,90})", cleaned)
    if match:
        return excerpt(match.group(1), limit)
    return excerpt(cleaned, limit)


def build_node_values(project: Dict[str, Any]) -> Dict[str, str]:
    values: Dict[str, str] = {}
    for node_name in sorted({node for schema in HYPEREDGE_SCHEMAS for node in schema.nodes}):
        section_text = select_section_excerpt(project, NODE_SECTION_HINTS.get(node_name, []))
        if section_text:
            values[node_name] = section_text

    summary = clean_text(project.get("summary", ""))
    if not values.get("客户细分") and values.get("用户画像"):
        values["客户细分"] = excerpt(values["用户画像"], 80)
    if not values.get("价值主张") and summary:
        values["价值主张"] = excerpt(summary, 120)
    if not values.get("痛点陈述"):
        values["痛点陈述"] = select_section_excerpt(project, ["问题场景", "痛点与场景"], 140) or excerpt(summary, 140)
    if not values.get("数据指标"):
        metric_text = select_section_excerpt(project, ["关键数据", "市场规模", "证据与进展"], 160) or project.get("combined_content", "")
        values["数据指标"] = extract_numbered_excerpt(metric_text, 160) if metric_text else ""
    if not values.get("调研数据"):
        values["调研数据"] = select_section_excerpt(project, ["访谈证据", "证据与进展", "样本结构", "调研方法"], 160)
    if not values.get("结论") and summary:
        values["结论"] = excerpt(summary, 140)
    if not values.get("盈利模型") and values.get("收入"):
        values["盈利模型"] = excerpt(values["收入"], 140)
    if not values.get("里程碑"):
        values["里程碑"] = select_section_excerpt(project, ["阶段成果", "下一步计划"], 160)
    if not values.get("关键资源") and values.get("团队分工"):
        values["关键资源"] = excerpt(values["团队分工"], 120)
    if not values.get("样本设计"):
        values["样本设计"] = select_section_excerpt(project, ["样本结构", "调研方法"], 150)
    if not values.get("证据附件") and values.get("调研数据"):
        values["证据附件"] = excerpt(values["调研数据"], 150)
    if not values.get("渠道"):
        values["渠道"] = select_section_excerpt(project, ["用户与市场", "现有替代方案与竞品"], 140)
    if not values.get("服务机制"):
        values["服务机制"] = select_section_excerpt(project, ["解决方案", "核心方案"], 150)
    if not values.get("现金流") and values.get("收入") and values.get("成本"):
        values["现金流"] = excerpt(f"收入：{values['收入']}；成本：{values['成本']}", 160)
    return {name: clean_text(value) for name, value in values.items() if clean_text(value)}


def build_edge_rows(node_values: Dict[str, str]) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    for schema in HYPEREDGE_SCHEMAS:
        missing_nodes = [node for node in schema.nodes if not clean_text(node_values.get(node, ""))]
        present_nodes = [node for node in schema.nodes if clean_text(node_values.get(node, ""))]
        rows.append(
            {
                "edge_type": schema.edge_type,
                "status": "closed" if not missing_nodes else "broken",
                "related_nodes": schema.nodes,
                "reason": "节点齐全，当前文本中可形成最小闭环。" if not missing_nodes else f"缺失节点：{'、'.join(missing_nodes)}",
                "covered_rules": "、".join(schema.rules),
                "missing_nodes": missing_nodes,
                "present_nodes": present_nodes,
            }
        )
    return rows


def build_rule_rows(node_values: Dict[str, str]) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    for rule_id, meta in RULE_META.items():
        required_nodes = RULE_TO_NODES.get(rule_id, [])
        missing_nodes = [node for node in required_nodes if not clean_text(node_values.get(node, ""))]
        evidence_nodes = [excerpt(node_values.get(node, ""), 80) for node in required_nodes if clean_text(node_values.get(node, ""))]
        rows.append(
            {
                "rule_id": rule_id,
                "rule_name": meta.get("name", ""),
                "severity": meta.get("severity", ""),
                "hit": bool(missing_nodes),
                "reason": f"缺失节点：{'、'.join(missing_nodes)}" if missing_nodes else "-",
                "evidence": "；".join(evidence_nodes[:2]) if evidence_nodes else "-",
                "edge_type": RULE_TO_HYPEREDGE.get(rule_id, ""),
            }
        )
    return rows


def merge_node_rows(existing_rows: List[Dict[str, Any]], incoming_rows: List[Dict[str, Any]], unique_keys: Tuple[str, ...]) -> List[Dict[str, Any]]:
    index: Dict[Tuple[str, ...], Dict[str, Any]] = {}
    for row in existing_rows:
        if not isinstance(row, dict):
            continue
        key = tuple(clean_text(row.get(item, "")) for item in unique_keys)
        if any(key):
            index[key] = dict(row)
    for row in incoming_rows:
        key = tuple(clean_text(row.get(item, "")) for item in unique_keys)
        if not any(key):
            continue
        if key not in index:
            index[key] = dict(row)
            continue
        merged = dict(index[key])
        existing_origin = clean_text(merged.get("mapping_origin", ""))
        for field, value in row.items():
            if value in ("", None, [], {}):
                continue
            if isinstance(value, list):
                merged[field] = unique_strings(list(merged.get(field, [])) + [clean_text(v) for v in value], limit=32)
                continue
            if isinstance(value, dict):
                current = merged.get(field, {}) if isinstance(merged.get(field, {}), dict) else {}
                current.update({k: v for k, v in value.items() if v not in ("", None, [], {})})
                merged[field] = current
                continue
            if field in {"source_file", "mapping_origin"} and existing_origin in {"manual_excel", "award_mapping"}:
                continue
            if clean_text(merged.get(field, "")) and existing_origin in {"manual_excel", "award_mapping"}:
                continue
            merged[field] = value
        index[key] = merged
    return list(index.values())


def merge_relation_rows(existing_rows: List[Dict[str, Any]], incoming_rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    index: Dict[Tuple[str, str, str, str], Dict[str, Any]] = {}
    for row in existing_rows:
        if not isinstance(row, dict):
            continue
        key = (
            clean_text(row.get("source_type", "")),
            clean_text(row.get("source", "")),
            clean_text(row.get("target_type", "")),
            clean_text(row.get("target", "")),
        )
        if any(key):
            index[key] = dict(row)
    for row in incoming_rows:
        key = (
            clean_text(row.get("source_type", "")),
            clean_text(row.get("source", "")),
            clean_text(row.get("target_type", "")),
            clean_text(row.get("target", "")),
        )
        if not any(key):
            continue
        if key not in index:
            index[key] = dict(row)
            continue
        merged = dict(index[key])
        if not clean_text(merged.get("evidence", "")):
            merged["evidence"] = clean_text(row.get("evidence", ""))
        if not clean_text(merged.get("mapping_origin", "")):
            merged["mapping_origin"] = clean_text(row.get("mapping_origin", ""))
        index[key] = merged
    return list(index.values())


def import_award_local_corpus(index_path: str = "") -> Dict[str, Any]:
    effective_index = Path(index_path).resolve() if clean_text(index_path) else INDEX_PATH
    index_rows = load_json(effective_index)
    projects = aggregate_projects(index_rows)

    case_rows: List[Dict[str, Any]] = []
    concept_rows: List[Dict[str, Any]] = []
    project_rows: List[Dict[str, Any]] = []
    exemplified_rows: List[Dict[str, Any]] = []
    related_rows: List[Dict[str, Any]] = []
    case_summaries: List[Dict[str, Any]] = []

    for project in projects:
        node_values = build_node_values(project)
        edge_rows = build_edge_rows(node_values)
        rule_rows = build_rule_rows(node_values)
        broken_edges = [row["edge_type"] for row in edge_rows if row["status"] == "broken"]
        hit_rules = [row["rule_id"] for row in rule_rows if row["hit"]]
        primary_source = clean_text(project.get("primary_source_file", ""))
        project_name = clean_text(project.get("project_name", ""))

        case_rows.append(
            {
                "name": project_name,
                "track": clean_text(project.get("track", "")) or "未分类",
                "award_level": clean_text(project.get("award_level", "")) or "本地材料",
                "detail": clean_text(project.get("summary", "")),
                "summary": clean_text(project.get("summary", "")),
                "project_name": project_name,
                "source_file": primary_source,
                "mapping_origin": "organized_local_text",
                "quality_score": int(project.get("quality_score", 80) or 80),
                "available_materials": project.get("available_materials", []),
                "local_source_files": project.get("source_files", []),
                "closed_edges_count": sum(1 for row in edge_rows if row["status"] == "closed"),
                "broken_edges_count": len(broken_edges),
                "broken_edge_types": broken_edges,
                "hit_rules_count": len(hit_rules),
                "hit_rule_ids": hit_rules,
            }
        )
        project_rows.append(
            {
                "name": project_name,
                "track": clean_text(project.get("track", "")) or "未分类",
                "stage": "local_corpus",
                "owner": clean_text(project.get("competition", "")),
                "source_file": primary_source,
                "mapping_origin": "organized_local_text",
            }
        )
        related_rows.append(
            {
                "source_type": "Project",
                "source": project_name,
                "target_type": "Case",
                "target": project_name,
                "relation_type": "RELATED_TO",
                "track": clean_text(project.get("track", "")) or "未分类",
                "relation_strength": 1.0,
                "source_file": primary_source,
                "mapping_origin": "organized_local_text",
                "evidence": clean_text(project.get("summary", ""))[:160],
            }
        )

        for concept in project.get("concepts", []):
            concept_rows.append(
                {
                    "name": concept,
                    "track": clean_text(project.get("track", "")) or "未分类",
                    "definition": f"本地案例语境：{excerpt(project.get('summary', ''), 120)}",
                    "difficulty": "中",
                    "source_file": primary_source,
                    "mapping_origin": "organized_local_text",
                }
            )
            exemplified_rows.append(
                {
                    "source_type": "Concept",
                    "source": concept,
                    "target_type": "Case",
                    "target": project_name,
                    "relation_type": "EXEMPLIFIED_BY",
                    "track": clean_text(project.get("track", "")) or "未分类",
                    "relation_strength": 0.9,
                    "source_file": primary_source,
                    "mapping_origin": "organized_local_text",
                    "evidence": clean_text(project.get("summary", ""))[:160],
                }
            )

        case_summaries.append(
            {
                "project_name": project_name,
                "source_file": primary_source,
                "award_level": clean_text(project.get("award_level", "")) or "本地材料",
                "quality_score": int(project.get("quality_score", 80) or 80),
                "summary": clean_text(project.get("summary", "")),
                "concepts": "、".join(project.get("concepts", [])[:8]),
                "is_useful": True,
                "closed_edges_count": sum(1 for row in edge_rows if row["status"] == "closed"),
                "broken_edges_count": len(broken_edges),
                "broken_edge_types": broken_edges,
                "hit_rules_count": len(hit_rules),
                "hit_rule_ids": hit_rules,
                "failure_reasons": [row["reason"] for row in rule_rows if row["hit"]][:6],
            }
        )

    merged_case = merge_node_rows(load_json(CASE_PATH), case_rows, tuple(NODE_SCHEMAS["Case"]["unique_keys"]))
    merged_concept = merge_node_rows(load_json(CONCEPT_PATH), concept_rows, tuple(NODE_SCHEMAS["Concept"]["unique_keys"]))
    merged_project = merge_node_rows(load_json(PROJECT_PATH), project_rows, tuple(NODE_SCHEMAS["Project"]["unique_keys"]))
    merged_exemplified = merge_relation_rows(load_json(EXEMPLIFIED_PATH), exemplified_rows)
    merged_related = merge_relation_rows(load_json(RELATED_PATH), related_rows)

    save_json(CASE_PATH, merged_case)
    save_json(CONCEPT_PATH, merged_concept)
    save_json(PROJECT_PATH, merged_project)
    save_json(EXEMPLIFIED_PATH, merged_exemplified)
    save_json(RELATED_PATH, merged_related)

    report = {
        "time": datetime.now(CN_TZ).isoformat(),
        "mode": "direct_local_corpus",
        "index_path": effective_index.as_posix(),
        "project_count": len(projects),
        "material_count": len(index_rows),
        "active_sources": unique_strings([source for project in projects for source in project.get("source_files", [])], limit=500),
        "competition_breakdown": {
            competition: sum(1 for project in projects if clean_text(project.get("competition", "")) == competition)
            for competition in ["互联网+", "挑战杯", "创新创业", "世纪杯"]
        },
        "written_files": {
            "case_json": CASE_PATH.as_posix(),
            "concept_json": CONCEPT_PATH.as_posix(),
            "project_json": PROJECT_PATH.as_posix(),
            "exemplified_relation": EXEMPLIFIED_PATH.as_posix(),
            "related_relation": RELATED_PATH.as_posix(),
        },
        "node_counts": {
            "case": len(merged_case),
            "concept": len(merged_concept),
            "project": len(merged_project),
        },
        "relation_counts": {
            "exemplified_by": len(merged_exemplified),
            "related_to": len(merged_related),
        },
        "sample_projects": [project.get("project_name", "") for project in projects[:8]],
        "case_summaries_preview": case_summaries[:8],
        "mapping_origin": "organized_local_text",
    }
    REPORT_PATH.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    COMPAT_REPORT_PATH.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description="直接从本地 award corpus 重建 KG 运行数据")
    parser.add_argument("--index-path", default="", help="award_materials_index.json 路径，可留空使用默认路径")
    args = parser.parse_args()
    report = import_award_local_corpus(index_path=args.index_path)
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
