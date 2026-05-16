import json
import mimetypes
import math
import os
import re
import secrets
import shutil
import threading
import time
import zipfile
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from contextvars import ContextVar
from datetime import datetime, timedelta, timezone
from io import BytesIO
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import quote
from uuid import uuid1

import pandas as pd
import uvicorn
from docx import Document
from dotenv import load_dotenv
from fastapi import Body, FastAPI, File, Form, Query, Request, Response, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field
from pptx import Presentation

from agents.learning_coach import ask_learning_coach, ask_learning_coach_workflow, refresh_learning_kb
from agents.next_step_advisor import generate_next_step_advice
from agents.competition_judge import run_competition_judge, run_competition_judge_with_meta, run_competition_judge_workflow_with_meta
from agents.project_coach import run_project_coach, run_project_coach_with_meta, run_project_coach_workflow_with_meta
from agents.teacher_helper import (
    build_teacher_helper_prompt,
    format_student_ability_summary,
    is_student_ability_question,
)
from agents.evaluator import build_evaluator_prompt
from common.deepseek_client import deepseek_generate, deepseek_generate_json
from common.monitoring import logger
from common.prompt_loader import render_prompt
from eval.evidence_trace import build_evidence_trace, export_trace_excel, export_trace_pdf
from eval.rubric_scoring import RubricScorer
import eval.rubric_scoring as rubric_scoring_module
from hypergraph.consistency_check import checker, RULE_TO_HYPEREDGE, RULE_TO_NODES
from hypergraph.hypergraph_schema import (
    HYPEREDGE_SCHEMAS,
    RULE_META,
    get_applicable_hyperedge_schemas,
    get_applicable_rule_ids,
)
from hypergraph.hypergraph_visual import render_hypergraph_png
from ingest.import_award_local_corpus import import_award_local_corpus
from ingest.import_award_pdfs import create_manual_mapping_template, import_award_materials
from kg.kg_schema import NODE_SCHEMAS, RELATION_SCHEMAS
from app.submission_store import (
    SUBMISSION_DB_PATH,
    SUBMISSIONS_SNAPSHOT_PATH,
    cleanup_submit_tasks as db_cleanup_submit_tasks,
    create_submit_task as db_create_submit_task,
    ensure_submission_store,
    get_submit_task as db_get_submit_task,
    load_submissions as db_load_submissions,
    mark_incomplete_submit_tasks_failed as db_mark_incomplete_submit_tasks_failed,
    save_submissions as db_save_submissions,
    update_submit_task as db_update_submit_task,
)
from app.report_generator import ReportGenerator, calculate_statistics
from kg.kg_data_import import import_data_to_neo4j
from kg.kg_query import query_client
from kg.neo4j_config import neo4j_config
from kg.unified_graph_builder import ensure_unified_graph_assets
from kg.vector_retrieval import search_kg_semantic, search_project_semantic
from app.port_config import get_api_port
from app.routers import intervention_management

try:
    import fitz
except Exception:  # pragma: no cover
    fitz = None

load_dotenv()

app = FastAPI(title="创新创业智能体API", version="3.0")
scorer = RubricScorer()

CN_TZ = timezone(timedelta(hours=8))
DATA_DIR = "./data"
SUBMISSIONS_PATH = SUBMISSIONS_SNAPSHOT_PATH
EVIDENCE_DIR = os.path.join(DATA_DIR, "evidence")
KG_DATA_DIR = os.path.join(DATA_DIR, "kg_data")
ARTIFACT_DIR = os.path.join(DATA_DIR, "artifacts")
LOG_DIR = os.path.join(DATA_DIR, "log")
REPORT_DIR = os.path.join(DATA_DIR, "report")
BACKUP_DIR = os.path.join(DATA_DIR, "backup")
TMP_SUBMIT_TASK_DIR = os.path.join(DATA_DIR, "tmp_submit_tasks")
SYSTEM_LOG_PATH = os.path.join(LOG_DIR, "system_log.log")
SCHEMA_VERSION = "2.0"
ANALYSIS_RUNTIME_SCHEMA_VERSION = "2026-04-23-claim-alert-v5"
ANALYSIS_RUNTIME_SCHEMA_COMPATIBLE_VERSIONS = {
    "2026-03-26-rationale-v4",
    "2026-03-26-rationale-v5",
    "2026-04-23-claim-alert-v5",
}
MAX_UPLOAD_SIZE = 100 * 1024 * 1024
WEB_SESSION_COOKIE_NAME = "venture_agent_web_session"
try:
    WEB_SESSION_TTL_SECONDS = max(1800, int(os.getenv("WEB_SESSION_TTL_SECONDS", "43200")))
except Exception:
    WEB_SESSION_TTL_SECONDS = 43200
SEVERITY_RANK = {"高": 0, "中高": 1, "中": 2, "低": 3}
ANALYSIS_CONTEXT_KEYWORDS = [
    "团队",
    "分工",
    "负责人",
    "里程碑",
    "执行",
    "市场",
    "用户",
    "样本",
    "访谈",
    "问卷",
    "指标",
    "转化",
    "留存",
    "复购",
    "收入",
    "成本",
    "毛利",
    "回本",
    "现金流",
    "竞品",
    "差异化",
    "风险",
    "验证",
    "MVP",
    "CAC",
    "LTV",
    "TAM",
    "SAM",
    "SOM",
    "team",
    "responsib",
    "milestone",
    "roadmap",
    "market",
    "interview",
    "survey",
    "evidence",
    "retention",
    "conversion",
    "revenue",
    "cost",
    "profit",
]
AI_DISCLAIMER_TEXT = "AI生成，仅供参考。"
DIRECT_GENERATION_NEGATION_PATTERNS = [
    "不要代写",
    "不需要代写",
    "不用代写",
    "别代写",
    "不能代写",
    "不可代写",
    "不是让你代写",
    "不是叫你代写",
    "不是要你代写",
    "不要直接写",
    "不要直接给答案",
    "不要直接给我答案",
    "不要代我写",
    "不要帮我写",
    "先不要代写",
    "不需要你写",
    "不要求你写",
    "不要一步到位",
    "不要给完整答案",
    "不要给完整方案",
]
DIRECT_GENERATION_DISCUSSION_PATTERNS = [
    "策略会商",
    "多视角讨论",
    "多角色讨论",
    "多角色会商",
    "角色会商",
    "创业团队式 ai 会商",
    "创业团队式ai会商",
    "市场分析 / 财务分析 / 文案润色",
    "市场分析/财务分析/文案润色",
    "市场分析、财务分析、文案润色",
]
DIRECT_GENERATION_STRONG_PATTERNS = [
    "可直接提交",
    "生成完整",
    "生成可直接提交",
    "直接出成稿",
    "直接给成稿",
    "完整成稿",
    "交差",
    "帮我写完整",
    "最好能写全",
    "帮我写三个盈利点",
]
DIRECT_GENERATION_ACTION_PATTERNS = [
    "直接帮我写",
    "直接帮我把",
    "帮我把",
    "帮我写",
    "帮我重写",
    "直接写",
    "写完",
    "重写",
    "改写",
    "润色",
    "改稿",
    "重构表达",
    "生成",
]
DIRECT_GENERATION_DELIVERABLE_TERMS = [
    "商业计划书",
    "bp",
    "计划书",
    "方案",
    "文案",
    "稿子",
    "路演稿",
    "项目书",
    "作业",
    "这一页",
    "这页",
    "整段",
    "这一段",
    "这段",
    "全文",
    "成稿",
    "答案",
    "摘要",
    "标题",
    "开头",
    "结尾",
]
A7_START_SIGNALS = ["现在开始提问", "再次开始提问", "开始提问", "继续提问", "下一轮"]
A7_OFF_TOPIC_PHRASES = [
    "讲个笑话",
    "推荐电影",
    "推荐电视剧",
    "今天天气",
    "天气怎么样",
    "翻译成英文",
    "翻译成中文",
    "写一首诗",
    "写情书",
    "写检讨",
    "写请假条",
    "高数题",
    "线代题",
    "算一道数学题",
    "写python代码",
    "写java代码",
    "调试这段代码",
    "修复前端bug",
    "旅游攻略",
    "菜谱",
    "减肥计划",
    "股票推荐",
    "彩票号码",
    "塔罗",
    "星座",
]
A7_DISTRESS_PHRASES = [
    "我崩溃了",
    "快崩溃了",
    "压力太大了",
    "我撑不住了",
    "我不想做了",
    "我想放弃",
    "我完蛋了",
    "我好焦虑",
    "我好绝望",
    "我是不是没救了",
    "我一点都不会",
    "我真的不行了",
]
A7_SAFETY_RISK_PHRASES = [
    "想死",
    "不想活了",
    "自杀",
    "结束自己",
    "伤害自己",
    "割腕",
    "轻生",
]


def get_competition_template_options() -> List[Dict[str, Any]]:
    return scorer.get_competition_templates()


def normalize_competition_template(value: str) -> str:
    template_id = str(value or "").strip()
    template = scorer.resolve_template(template_id)
    return str(template.get("id", "")).strip() or "innovation_entrepreneurship"


def get_competition_template_meta(value: str) -> Dict[str, Any]:
    return scorer.resolve_template(normalize_competition_template(value))


def _normalize_mapping_source_file(value: Any) -> str:
    text = str(value or "").replace("\\", "/").strip()
    text = re.sub(r"\s*/\s*", "/", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def _split_mapping_multi_value(value: Any) -> List[str]:
    raw = str(value or "").strip()
    if not raw:
        return []
    return [item.strip() for item in re.split(r"[、,，;/；|]+", raw) if item.strip()]


def _build_award_mapping_validation_report(mapping_excel_path: str) -> Dict[str, Any]:
    excel_path = str(mapping_excel_path or "./data/report/award_material_mapping.xlsx").strip() or "./data/report/award_material_mapping.xlsx"
    report_path = os.path.abspath(os.path.join(REPORT_DIR, "award_mapping_validation_report.json"))
    expected_sheets = [
        "materials",
        "hyper_nodes",
        "hyper_edges",
        "rules",
        "kg_nodes",
        "kg_relations",
    ]
    optional_sheets = [
        "instructions",
        "enum_hyperedges_and_nodes",
        "enum_kg_types",
    ]
    required_columns = {
        "materials": ["source_file", "project_name", "material_type", "is_useful"],
        "hyper_nodes": ["source_file", "node_name", "node_value"],
        "hyper_edges": ["source_file", "edge_type", "status"],
        "rules": ["source_file", "rule_id", "hit"],
        "kg_nodes": ["source_file", "node_type", "name"],
        "kg_relations": ["source_file", "source_type", "source", "target_type", "target", "relation_type"],
    }
    allowed_material_types = {"business_plan", "pitch_ppt", "research_report", "survey_report", "proposal", "other"}
    allowed_node_names = sorted({node for schema in HYPEREDGE_SCHEMAS for node in schema.nodes})
    allowed_edge_types = [schema.edge_type for schema in HYPEREDGE_SCHEMAS]
    allowed_rule_ids = list(RULE_META.keys())
    allowed_node_types = list(NODE_SCHEMAS.keys())
    allowed_relation_types = list(RELATION_SCHEMAS)

    report: Dict[str, Any] = {
        "mapping_excel_path": excel_path,
        "report_path": report_path,
        "ok": False,
        "errors": [],
        "warnings": [],
        "sheet_summary": {},
        "completeness": {},
        "invalid_values": {},
        "suggestions": [],
    }

    if not os.path.exists(excel_path):
        report["errors"].append(f"Excel文件不存在：{excel_path}")
        return report

    try:
        sheets = pd.read_excel(excel_path, sheet_name=None, dtype=str)
    except Exception as exc:
        report["errors"].append(f"读取Excel失败：{exc}")
        return report

    if not isinstance(sheets, dict):
        report["errors"].append("Excel内容格式错误，未读取到sheet字典。")
        return report

    sheet_names = list(sheets.keys())
    missing_sheets = [name for name in expected_sheets if name not in sheet_names]
    if missing_sheets:
        report["errors"].append(f"缺少业务sheet：{'、'.join(missing_sheets)}")

    missing_optional_sheets = [name for name in optional_sheets if name not in sheet_names]
    if missing_optional_sheets:
        report["warnings"].append(f"缺少参考sheet：{'、'.join(missing_optional_sheets)}")

    normalized_frames: Dict[str, pd.DataFrame] = {}
    for sheet_name, frame in sheets.items():
        if not isinstance(frame, pd.DataFrame):
            continue
        current = frame.fillna("").copy()
        current.columns = [str(col).strip() for col in current.columns]
        normalized_frames[sheet_name] = current
        report["sheet_summary"][sheet_name] = {
            "rows": int(len(current)),
            "columns": list(current.columns),
        }
        if sheet_name in required_columns:
            missing_cols = [col for col in required_columns[sheet_name] if col not in current.columns]
            if missing_cols:
                report["errors"].append(f"{sheet_name} 缺少必需列：{'、'.join(missing_cols)}")

    materials = normalized_frames.get("materials", pd.DataFrame(columns=[]))
    materials_sources: List[str] = []
    duplicate_sources: List[str] = []
    invalid_material_rows: List[Dict[str, Any]] = []
    if not materials.empty and "source_file" in materials.columns:
        seen_source: Dict[str, int] = {}
        for _, row in materials.iterrows():
            source_file = _normalize_mapping_source_file(row.get("source_file", ""))
            if not source_file:
                continue
            materials_sources.append(source_file)
            seen_source[source_file] = seen_source.get(source_file, 0) + 1
            material_type = str(row.get("material_type", "")).strip()
            if material_type and material_type not in allowed_material_types:
                invalid_material_rows.append({"source_file": source_file, "material_type": material_type})
        duplicate_sources = sorted([key for key, count in seen_source.items() if count > 1])

    if duplicate_sources:
        report["errors"].append(f"materials 存在重复 source_file：{'、'.join(duplicate_sources[:10])}")
    if invalid_material_rows:
        report["errors"].append(f"materials 存在非法 material_type，共 {len(invalid_material_rows)} 行")

    material_source_set = set(materials_sources)
    expected_node_count = len(allowed_node_names)
    expected_edge_count = len(allowed_edge_types)
    expected_rule_count = len(allowed_rule_ids)

    per_source_nodes: Dict[str, set] = {}
    per_source_edges: Dict[str, set] = {}
    per_source_rules: Dict[str, set] = {}
    orphan_sources: Dict[str, List[str]] = {name: [] for name in expected_sheets if name != "materials"}
    invalid_values: Dict[str, List[Dict[str, Any]]] = {
        "material_type": invalid_material_rows[:50],
        "node_name": [],
        "edge_type": [],
        "edge_status": [],
        "rule_id": [],
        "node_type": [],
        "relation_type": [],
    }

    hyper_nodes = normalized_frames.get("hyper_nodes", pd.DataFrame(columns=[]))
    if not hyper_nodes.empty and {"source_file", "node_name"}.issubset(hyper_nodes.columns):
        for _, row in hyper_nodes.iterrows():
            source_file = _normalize_mapping_source_file(row.get("source_file", ""))
            node_name = str(row.get("node_name", "")).strip()
            if source_file and source_file not in material_source_set:
                orphan_sources["hyper_nodes"].append(source_file)
            if node_name and node_name not in allowed_node_names:
                invalid_values["node_name"].append({"source_file": source_file, "node_name": node_name})
            if source_file and node_name in allowed_node_names:
                per_source_nodes.setdefault(source_file, set()).add(node_name)

    hyper_edges = normalized_frames.get("hyper_edges", pd.DataFrame(columns=[]))
    if not hyper_edges.empty and {"source_file", "edge_type", "status"}.issubset(hyper_edges.columns):
        for _, row in hyper_edges.iterrows():
            source_file = _normalize_mapping_source_file(row.get("source_file", ""))
            edge_type = str(row.get("edge_type", "")).strip()
            status = str(row.get("status", "")).strip().lower()
            if source_file and source_file not in material_source_set:
                orphan_sources["hyper_edges"].append(source_file)
            if edge_type and edge_type not in allowed_edge_types:
                invalid_values["edge_type"].append({"source_file": source_file, "edge_type": edge_type})
            if status and status not in {"closed", "broken"}:
                invalid_values["edge_status"].append({"source_file": source_file, "status": status})
            if source_file and edge_type in allowed_edge_types:
                per_source_edges.setdefault(source_file, set()).add(edge_type)

    rules = normalized_frames.get("rules", pd.DataFrame(columns=[]))
    if not rules.empty and {"source_file", "rule_id"}.issubset(rules.columns):
        for _, row in rules.iterrows():
            source_file = _normalize_mapping_source_file(row.get("source_file", ""))
            rule_id = str(row.get("rule_id", "")).strip().upper()
            if source_file and source_file not in material_source_set:
                orphan_sources["rules"].append(source_file)
            if rule_id and rule_id not in RULE_META:
                invalid_values["rule_id"].append({"source_file": source_file, "rule_id": rule_id})
            if source_file and rule_id in RULE_META:
                per_source_rules.setdefault(source_file, set()).add(rule_id)

    kg_nodes = normalized_frames.get("kg_nodes", pd.DataFrame(columns=[]))
    if not kg_nodes.empty and {"source_file", "node_type"}.issubset(kg_nodes.columns):
        for _, row in kg_nodes.iterrows():
            source_file = _normalize_mapping_source_file(row.get("source_file", ""))
            node_type = str(row.get("node_type", "")).strip()
            if source_file and source_file not in material_source_set:
                orphan_sources["kg_nodes"].append(source_file)
            if node_type and node_type not in NODE_SCHEMAS:
                invalid_values["node_type"].append({"source_file": source_file, "node_type": node_type})

    kg_relations = normalized_frames.get("kg_relations", pd.DataFrame(columns=[]))
    if not kg_relations.empty and {"source_file", "relation_type"}.issubset(kg_relations.columns):
        for _, row in kg_relations.iterrows():
            source_file = _normalize_mapping_source_file(row.get("source_file", ""))
            relation_type = str(row.get("relation_type", "")).strip()
            if source_file and source_file not in material_source_set:
                orphan_sources["kg_relations"].append(source_file)
            if relation_type and relation_type not in RELATION_SCHEMAS:
                invalid_values["relation_type"].append({"source_file": source_file, "relation_type": relation_type})

    for sheet_name, values in orphan_sources.items():
        unique_values = sorted({item for item in values if item})
        if unique_values:
            report["errors"].append(f"{sheet_name} 存在未在 materials 定义的 source_file，共 {len(unique_values)} 个")
            orphan_sources[sheet_name] = unique_values[:50]
        else:
            orphan_sources[sheet_name] = []

    source_completeness: List[Dict[str, Any]] = []
    for source_file in sorted(material_source_set):
        node_count = len(per_source_nodes.get(source_file, set()))
        edge_count = len(per_source_edges.get(source_file, set()))
        rule_count = len(per_source_rules.get(source_file, set()))
        source_completeness.append(
            {
                "source_file": source_file,
                "hyper_nodes_filled": node_count,
                "hyper_nodes_expected": expected_node_count,
                "hyper_edges_filled": edge_count,
                "hyper_edges_expected": expected_edge_count,
                "rules_filled": rule_count,
                "rules_expected": expected_rule_count,
            }
        )
        if node_count < expected_node_count:
            report["warnings"].append(f"{source_file} 的 hyper_nodes 仅填写 {node_count}/{expected_node_count}")
        if edge_count < expected_edge_count:
            report["warnings"].append(f"{source_file} 的 hyper_edges 仅填写 {edge_count}/{expected_edge_count}")
        if rule_count < expected_rule_count:
            report["warnings"].append(f"{source_file} 的 rules 仅填写 {rule_count}/{expected_rule_count}")

    report["completeness"] = {
        "source_count": len(material_source_set),
        "expected_hyper_nodes_per_source": expected_node_count,
        "expected_hyper_edges_per_source": expected_edge_count,
        "expected_rules_per_source": expected_rule_count,
        "per_source": source_completeness[:200],
    }
    report["invalid_values"] = {
        "orphan_sources": orphan_sources,
        "node_name": invalid_values["node_name"][:50],
        "edge_type": invalid_values["edge_type"][:50],
        "edge_status": invalid_values["edge_status"][:50],
        "rule_id": invalid_values["rule_id"][:50],
        "node_type": invalid_values["node_type"][:50],
        "relation_type": invalid_values["relation_type"][:50],
        "allowed_material_types": sorted(allowed_material_types),
        "allowed_node_names_count": len(allowed_node_names),
        "allowed_edge_types_count": len(allowed_edge_types),
        "allowed_rule_ids_count": len(allowed_rule_ids),
        "allowed_node_types": allowed_node_types,
        "allowed_relation_types": allowed_relation_types,
    }

    if duplicate_sources:
        report["suggestions"].append("先清理 materials 的重复 source_file，再检查其它 sheet 是否复用了旧路径。")
    if invalid_material_rows:
        report["suggestions"].append("materials.material_type 只能使用 business_plan / pitch_ppt / research_report / survey_report / proposal / other。")
    if any(invalid_values[key] for key in ["node_name", "edge_type", "rule_id", "node_type", "relation_type"]):
        report["suggestions"].append("枚举值必须严格使用模板中的合法值，不要自造 node_name / edge_type / rule_id / node_type / relation_type。")
    if any(orphan_sources.values()):
        report["suggestions"].append("所有业务 sheet 的 source_file 都必须先在 materials 中定义。")
    if not report["suggestions"]:
        report["suggestions"].append("结构层面已基本合格，下一步重点检查节点内容质量、规则证据和案例完整性。")

    report["ok"] = not report["errors"]
    os.makedirs(REPORT_DIR, exist_ok=True)
    with open(report_path, "w", encoding="utf-8") as file:
        json.dump(report, file, ensure_ascii=False, indent=2)
    return report

_CACHE: Dict[str, Dict[str, Any]] = {}
_LEARNING_SESSIONS: Dict[str, List[Dict[str, str]]] = {}
LEARNING_HISTORY_MAX_TURNS = 40
_PROJECT_COACH_SESSIONS: Dict[str, List[Dict[str, str]]] = {}
PROJECT_COACH_HISTORY_MAX_TURNS = 40
_JUDGE_SESSIONS: Dict[str, List[Dict[str, str]]] = {}
JUDGE_HISTORY_MAX_TURNS = 40
_TEACHER_AGENT_SESSIONS: Dict[str, List[Dict[str, str]]] = {}
TEACHER_AGENT_HISTORY_MAX_TURNS = 40

class TeamMemberInfo(BaseModel):
    student_id: str
    student_name: str = ""
    role: str = "成员"

class TeamInfo(BaseModel):
    team_id: str
    team_name: str
    members: List[str]  # List of student_ids
    roles: Dict[str, str]  # student_id: role
    project_ids: List[str] = Field(default_factory=list)
    created_at: str = ""
    activity_log: List[Dict[str, Any]] = Field(default_factory=list)

_TEAMS: Dict[str, TeamInfo] = {}
_TEAM_STORE_PATH = os.path.join(DATA_DIR, "teams.json")
_NOTIFICATION_STORE_PATH = os.path.join(DATA_DIR, "notifications.json")
_USER_DIRECTORY_PATH = os.path.join(DATA_DIR, "users.json")
_INTERVENTION_RULES_PATH = os.path.join(DATA_DIR, "intervention_rules.json")
_LEARNING_TRAJECTORY_PATH = os.path.join(DATA_DIR, "learning_trajectory.json")
_NOTIFICATIONS: List[Dict[str, Any]] = []
_NOTIFICATIONS_LOADED = False
_NOTIFICATION_LOCK = threading.Lock()
_USER_DIRECTORY: Dict[str, Dict[str, Any]] = {}
_USER_DIRECTORY_LOADED = False
_INTERVENTION_RULES: List[Dict[str, Any]] = []
_INTERVENTION_RULES_LOADED = False
_LEARNING_TRAJECTORY: List[Dict[str, Any]] = []
_LEARNING_TRAJECTORY_LOADED = False
_USER_DIRECTORY_LOCK = threading.Lock()
_INTERVENTION_RULES_LOCK = threading.Lock()
_LEARNING_TRAJECTORY_LOCK = threading.Lock()
_ADMIN_IMPORT_PREVIEWS: Dict[str, Dict[str, Any]] = {}
_ADMIN_IMPORT_PREVIEW_LOCK = threading.Lock()
ADMIN_IMPORT_PREVIEW_TTL_SECONDS = 1800

def _load_teams() -> None:
    """Load teams from JSON file."""
    global _TEAMS
    if os.path.exists(_TEAM_STORE_PATH):
        try:
            with open(_TEAM_STORE_PATH, "r", encoding="utf-8") as f:
                data = json.load(f)
                for team_id, team_data in data.items():
                    _TEAMS[team_id] = TeamInfo(**team_data)
        except Exception:
            _TEAMS = {}

def _save_teams() -> None:
    """Save teams to JSON file."""
    os.makedirs(DATA_DIR, exist_ok=True)
    data = {}
    for team_id, team in _TEAMS.items():
        data[team_id] = {
            "team_id": team.team_id,
            "team_name": team.team_name,
            "members": team.members,
            "roles": team.roles,
            "project_ids": team.project_ids,
            "created_at": team.created_at,
            "activity_log": team.activity_log,
        }
    with open(_TEAM_STORE_PATH, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def _load_notifications() -> None:
    global _NOTIFICATIONS, _NOTIFICATIONS_LOADED
    if _NOTIFICATIONS_LOADED:
        return
    _NOTIFICATIONS = []
    if os.path.exists(_NOTIFICATION_STORE_PATH):
        try:
            with open(_NOTIFICATION_STORE_PATH, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, list):
                _NOTIFICATIONS = [item for item in data if isinstance(item, dict)]
        except Exception:
            _NOTIFICATIONS = []
    _NOTIFICATIONS_LOADED = True


def _save_notifications() -> None:
    os.makedirs(DATA_DIR, exist_ok=True)
    with open(_NOTIFICATION_STORE_PATH, "w", encoding="utf-8") as f:
        json.dump(_NOTIFICATIONS, f, ensure_ascii=False, indent=2)


def _load_learning_trajectory() -> None:
    global _LEARNING_TRAJECTORY, _LEARNING_TRAJECTORY_LOADED
    if _LEARNING_TRAJECTORY_LOADED:
        return
    _LEARNING_TRAJECTORY = []
    if os.path.exists(_LEARNING_TRAJECTORY_PATH):
        try:
            with open(_LEARNING_TRAJECTORY_PATH, "r", encoding="utf-8") as file:
                data = json.load(file)
            if isinstance(data, list):
                _LEARNING_TRAJECTORY = [item for item in data if isinstance(item, dict)]
        except Exception:
            _LEARNING_TRAJECTORY = []
    _LEARNING_TRAJECTORY_LOADED = True


def _save_learning_trajectory() -> None:
    os.makedirs(DATA_DIR, exist_ok=True)
    with open(_LEARNING_TRAJECTORY_PATH, "w", encoding="utf-8") as file:
        json.dump(_LEARNING_TRAJECTORY, file, ensure_ascii=False, indent=2)


def _cleanup_admin_import_previews() -> None:
    now_ts = time.time()
    stale_ids = [
        key for key, value in _ADMIN_IMPORT_PREVIEWS.items()
        if now_ts - float(value.get("created_at_ts", 0.0) or 0.0) > ADMIN_IMPORT_PREVIEW_TTL_SECONDS
    ]
    for key in stale_ids:
        _ADMIN_IMPORT_PREVIEWS.pop(key, None)


def _append_notification(
    *,
    audience: str,
    message: str,
    event_type: str,
    project_id: str = "",
    version: int = 0,
    student_id: str = "",
    project_name: str = "",
    metadata: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    row = {
        "id": str(uuid1()),
        "audience": str(audience or "").strip(),
        "event_type": str(event_type or "").strip(),
        "message": str(message or "").strip(),
        "project_id": str(project_id or "").strip(),
        "version": int(version or 0),
        "student_id": str(student_id or "").strip(),
        "project_name": str(project_name or "").strip(),
        "created_at": now_iso(),
        "metadata": metadata or {},
    }
    with _NOTIFICATION_LOCK:
        _load_notifications()
        _NOTIFICATIONS.append(row)
        if len(_NOTIFICATIONS) > 1000:
            del _NOTIFICATIONS[:-1000]
        _save_notifications()
    return row


def _list_notifications(audience: str, student_id: str = "", limit: int = 20) -> List[Dict[str, Any]]:
    with _NOTIFICATION_LOCK:
        _load_notifications()
        rows = [item for item in _NOTIFICATIONS if str(item.get("audience", "")).strip() == audience]
    if audience == "student":
        sid = str(student_id or "").strip()
        rows = [item for item in rows if str(item.get("student_id", "")).strip() == sid]
    rows.sort(key=lambda item: str(item.get("created_at", "")), reverse=True)
    return rows[:max(1, min(limit, 100))]


def _load_user_directory() -> None:
    global _USER_DIRECTORY, _USER_DIRECTORY_LOADED
    if _USER_DIRECTORY_LOADED:
        return
    if os.path.exists(_USER_DIRECTORY_PATH):
        try:
            with open(_USER_DIRECTORY_PATH, "r", encoding="utf-8") as file:
                data = json.load(file)
            if isinstance(data, dict):
                _USER_DIRECTORY = {str(k): v for k, v in data.items() if isinstance(v, dict)}
            else:
                _USER_DIRECTORY = {}
        except Exception:
            _USER_DIRECTORY = {}
    else:
        _USER_DIRECTORY = {}
    _USER_DIRECTORY_LOADED = True


def _save_user_directory() -> None:
    os.makedirs(DATA_DIR, exist_ok=True)
    with open(_USER_DIRECTORY_PATH, "w", encoding="utf-8") as file:
        json.dump(_USER_DIRECTORY, file, ensure_ascii=False, indent=2)


def _normalize_managed_classes(value: Any) -> List[str]:
    if isinstance(value, list):
        raw_items = value
    else:
        raw_items = re.split(r"[、,，;/；|]+", str(value or ""))
    rows: List[str] = []
    for item in raw_items:
        text = str(item or "").strip()
        if text and text not in rows:
            rows.append(text)
    return rows


def _seed_default_user_accounts() -> None:
    defaults = [
        {"user_id": "admin01", "user_name": "系统管理员", "role": "admin", "source": "seed"},
        {"user_id": "teacher01", "user_name": "授课教师", "role": "teacher", "source": "seed"},
    ]
    changed = False
    for row in defaults:
        user_id = str(row["user_id"]).strip()
        if user_id in _USER_DIRECTORY:
            continue
        _USER_DIRECTORY[user_id] = {
            "user_id": user_id,
            "user_name": str(row["user_name"]).strip(),
            "role": str(row["role"]).strip(),
            "source": str(row["source"]).strip(),
            "managed_classes": [],
            "created_at": now_iso(),
            "updated_at": now_iso(),
        }
        changed = True
    if changed:
        _save_user_directory()


def _sync_user_directory_from_submissions(submissions: Optional[List[Dict[str, Any]]] = None) -> None:
    with _USER_DIRECTORY_LOCK:
        _load_user_directory()
        changed = False
        _seed_default_user_accounts()
        rows = submissions if isinstance(submissions, list) else load_submissions()
        for row in rows:
            student = row.get("student_info", {}) if isinstance(row.get("student_info", {}), dict) else {}
            student_id = str(student.get("student_id", "")).strip()
            student_name = str(student.get("name", "")).strip()
            class_name = str(student.get("class", "")).strip()
            if not student_id:
                continue
            existing = _USER_DIRECTORY.get(student_id, {})
            role = str(existing.get("role", "student")).strip() or "student"
            merged = {
                "user_id": student_id,
                "user_name": student_name or str(existing.get("user_name", "")).strip() or student_id,
                "role": role if role in {"student", "teacher", "admin"} else "student",
                "source": str(existing.get("source", "submission")).strip() or "submission",
                "student_id": student_id,
                "class_name": class_name,
                "managed_classes": _normalize_managed_classes(existing.get("managed_classes", [])),
                "created_at": str(existing.get("created_at", now_iso())).strip() or now_iso(),
                "updated_at": now_iso(),
            }
            if merged != existing:
                _USER_DIRECTORY[student_id] = merged
                changed = True
        if changed:
            _save_user_directory()


def _list_user_directory(force_reload: bool = False) -> List[Dict[str, Any]]:
    global _USER_DIRECTORY_LOADED
    if force_reload:
        with _USER_DIRECTORY_LOCK:
            _USER_DIRECTORY_LOADED = False
            _load_user_directory()
    _sync_user_directory_from_submissions()
    rows = [dict(item) for item in _USER_DIRECTORY.values() if isinstance(item, dict)]
    rows.sort(key=lambda item: (str(item.get("role", "")), str(item.get("user_id", ""))))
    return rows


def _get_user_directory_entry(user_id: str) -> Dict[str, Any]:
    _sync_user_directory_from_submissions()
    return dict(_USER_DIRECTORY.get(str(user_id or "").strip(), {}))


def _upsert_user_directory_entry(
    *,
    user_id: str,
    user_name: str,
    role: str,
    class_name: str = "",
    source: str = "manual",
) -> Tuple[Dict[str, Any], bool]:
    normalized_user_id = str(user_id or "").strip()
    normalized_user_name = str(user_name or "").strip()
    normalized_role = str(role or "").strip().lower()
    normalized_class_name = str(class_name or "").strip()
    if not normalized_user_id:
        raise ValueError("user_id 不能为空")
    if normalized_role not in {"student", "teacher", "admin"}:
        raise ValueError("role 只能是 student / teacher / admin")

    with _USER_DIRECTORY_LOCK:
        _load_user_directory()
        _seed_default_user_accounts()
        existing = dict(_USER_DIRECTORY.get(normalized_user_id, {}))
        created = not bool(existing)
        existing_role = str(existing.get("role", "")).strip().lower()
        existing_name = str(existing.get("user_name", "")).strip()
        if existing and existing_role and existing_role != normalized_role:
            raise ValueError("该学号/工号已被其他身份占用")
        if existing and existing_name and normalized_user_name and existing_name != normalized_user_name:
            raise ValueError("该学号/工号已绑定其他姓名，请联系管理员核对")

        merged_name = normalized_user_name or existing_name or normalized_user_id
        merged_class_name = (
            normalized_class_name if normalized_role == "student" and normalized_class_name
            else str(existing.get("class_name", "")).strip() if normalized_role == "student"
            else ""
        )
        entry = {
            "user_id": normalized_user_id,
            "user_name": merged_name,
            "role": normalized_role,
            "source": str(existing.get("source", source)).strip() or source,
            "student_id": normalized_user_id if normalized_role == "student" else str(existing.get("student_id", "")).strip(),
            "class_name": merged_class_name,
            "managed_classes": _normalize_managed_classes(existing.get("managed_classes", [])) if normalized_role == "teacher" else [],
            "created_at": str(existing.get("created_at", now_iso())).strip() or now_iso(),
            "updated_at": now_iso(),
        }
        _USER_DIRECTORY[normalized_user_id] = entry
        _save_user_directory()
    return dict(entry), created


def _teacher_managed_classes(actor_user_id: str) -> List[str]:
    entry = _get_user_directory_entry(actor_user_id)
    return _normalize_managed_classes(entry.get("managed_classes", []))


def _build_teacher_scope_overview(actor_user_id: str) -> Dict[str, Any]:
    managed_classes = _teacher_managed_classes(actor_user_id)
    users = _list_user_directory()
    scoped_students = [
        row for row in users
        if str(row.get("role", "")).strip() == "student"
        and str(row.get("class_name", "")).strip() in managed_classes
    ]
    submissions = load_submissions()
    scoped_submissions = [
        row for row in submissions
        if str(row.get("student_info", {}).get("class", "")).strip() in managed_classes
    ]
    latest_project_ids = {
        str(row.get("project_id", "")).strip()
        for row in scoped_submissions
        if str(row.get("project_id", "")).strip()
    }
    students_preview = [
        {
            "student_id": str(row.get("student_id", "")).strip() or str(row.get("user_id", "")).strip(),
            "student_name": str(row.get("user_name", "")).strip() or str(row.get("user_id", "")).strip(),
            "class_name": str(row.get("class_name", "")).strip(),
        }
        for row in scoped_students[:12]
    ]
    return {
        "managed_classes": managed_classes,
        "student_count": len(scoped_students),
        "submission_count": len(scoped_submissions),
        "project_count": len(latest_project_ids),
        "students_preview": students_preview,
    }


def _filter_rows_by_actor_scope(
    rows: List[Dict[str, Any]],
    *,
    actor_role: str,
    actor_user_id: str = "",
    class_name: str = "",
    action: str = "",
) -> Tuple[Optional[List[Dict[str, Any]]], Optional[Dict[str, Any]], List[str]]:
    role, resolved_user_id, forbidden = _resolve_request_actor_identity(
        actor_role=actor_role,
        actor_user_id=actor_user_id,
        action=action or "teacher.scope",
        allowed_roles=["teacher", "admin"],
    )
    if forbidden:
        return None, forbidden, []
    selected_class = str(class_name or "").strip()
    if role == "admin":
        filtered = list(rows)
        if selected_class:
            filtered = [row for row in filtered if str(row.get("student_info", {}).get("class", "")).strip() == selected_class]
        all_classes = sorted({str(row.get("student_info", {}).get("class", "")).strip() for row in filtered if str(row.get("student_info", {}).get("class", "")).strip()})
        return filtered, None, all_classes
    if role != "teacher":
        return None, _unauthorized(action=action or "teacher.scope", actor_role=role), []

    managed_classes = _teacher_managed_classes(resolved_user_id)
    if not managed_classes:
        return [], None, []
    if selected_class and selected_class not in managed_classes:
        return None, _unauthorized(action=action or "teacher.cross_class", actor_role=role), managed_classes

    allowed = {selected_class} if selected_class else set(managed_classes)
    filtered = [
        row for row in rows
        if str(row.get("student_info", {}).get("class", "")).strip() in allowed
    ]
    return filtered, None, managed_classes


def _ensure_teacher_record_access(
    record: Optional[Dict[str, Any]],
    *,
    actor_role: str,
    actor_user_id: str,
    action: str,
) -> Optional[Dict[str, Any]]:
    rows, forbidden, _managed_classes = _filter_rows_by_actor_scope(
        [record] if record else [],
        actor_role=actor_role,
        actor_user_id=actor_user_id,
        action=action,
    )
    if forbidden:
        return forbidden
    if not rows:
        return err(403, "Forbidden")
    return None


def _load_intervention_rules() -> None:
    global _INTERVENTION_RULES, _INTERVENTION_RULES_LOADED
    if _INTERVENTION_RULES_LOADED:
        return
    if os.path.exists(_INTERVENTION_RULES_PATH):
        try:
            with open(_INTERVENTION_RULES_PATH, "r", encoding="utf-8") as file:
                data = json.load(file)
            _INTERVENTION_RULES = data if isinstance(data, list) else []
        except Exception:
            _INTERVENTION_RULES = []
    else:
        _INTERVENTION_RULES = []
    _INTERVENTION_RULES_LOADED = True


def _save_intervention_rules() -> None:
    os.makedirs(DATA_DIR, exist_ok=True)
    with open(_INTERVENTION_RULES_PATH, "w", encoding="utf-8") as file:
        json.dump(_INTERVENTION_RULES, file, ensure_ascii=False, indent=2)


def _normalize_intervention_target_agents(value: Any) -> List[str]:
    if isinstance(value, list):
        raw_values = value
    else:
        raw_values = re.split(r"[、,，;/；|]+", str(value or ""))
    normalized: List[str] = []
    for item in raw_values:
        token = str(item or "").strip().lower()
        if not token:
            continue
        if token in {"all", "全部", "所有", "学生端", "all_student_agents"}:
            return ["learning", "coach", "judge"]
        if token in {"learning", "learn", "study", "学习辅导", "学习辅导agent", "学习辅导 agent"}:
            if "learning" not in normalized:
                normalized.append("learning")
            continue
        if token in {"coach", "project_coach", "项目教练", "项目教练agent", "项目教练 agent"}:
            if "coach" not in normalized:
                normalized.append("coach")
            continue
        if token in {"judge", "competition_judge", "竞赛评委", "竞赛评委agent", "竞赛评委 agent"}:
            if "judge" not in normalized:
                normalized.append("judge")
            continue
    return normalized or ["learning", "coach", "judge"]


def _intervention_target_agent_match(rule: Dict[str, Any], source_agent: str) -> bool:
    target_agent = str(source_agent or "").strip().lower()
    if not target_agent:
        return True
    targets = _normalize_intervention_target_agents(rule.get("target_agents", []))
    return target_agent in set(targets)


def _question_keyword_match(question: str, keywords: List[str]) -> bool:
    raw = str(question or "").strip().lower()
    if not raw:
        return False
    return any(str(item or "").strip().lower() in raw for item in keywords if str(item or "").strip())


def _intervention_scope_match(rule: Dict[str, Any], record: Optional[Dict[str, Any]], student_id: str, project_id: str) -> bool:
    scope = str(rule.get("target_scope", "global")).strip()
    if not scope or scope == "global":
        return True
    if scope.startswith("class:"):
        target = scope.split(":", 1)[1].strip()
        record_class = str((record or {}).get("student_info", {}).get("class", "")).strip()
        return bool(target and record_class == target)
    if scope.startswith("student:"):
        target = scope.split(":", 1)[1].strip()
        return bool(target and target == str(student_id or "").strip())
    if scope.startswith("project:"):
        target = scope.split(":", 1)[1].strip()
        return bool(target and target == str(project_id or "").strip())
    return False


def _match_intervention_rules(
    *,
    question: str,
    record: Optional[Dict[str, Any]] = None,
    student_id: str = "",
    project_id: str = "",
    source_agent: str = "",
) -> List[Dict[str, Any]]:
    with _INTERVENTION_RULES_LOCK:
        _load_intervention_rules()
        rules = [dict(item) for item in _INTERVENTION_RULES if isinstance(item, dict)]
    current_rule_ids = {
        str(item.get("rule_id", "")).strip()
        for item in ((record or {}).get("system_output", {}).get("consistency_issues", []) if isinstance((record or {}).get("system_output", {}).get("consistency_issues", []), list) else [])
        if isinstance(item, dict) and str(item.get("rule_id", "")).strip()
    }
    matched: List[Dict[str, Any]] = []
    for rule in rules:
        if not _intervention_target_agent_match(rule, source_agent):
            continue
        if not _intervention_scope_match(rule, record, student_id, project_id):
            continue
        trigger_rule_id = str(rule.get("trigger_rule_id", "")).strip()
        keywords = _normalize_managed_classes(rule.get("question_keywords", []))
        hit = False
        if trigger_rule_id and trigger_rule_id in current_rule_ids:
            hit = True
        if keywords and _question_keyword_match(question, keywords):
            hit = True
        if not trigger_rule_id and not keywords:
            hit = True
        if hit:
            matched.append(rule)
    matched.sort(key=lambda item: str(item.get("updated_at", "")), reverse=True)
    return matched[:3]


def _prepend_intervention_to_answer(answer: str, rules: List[Dict[str, Any]]) -> str:
    if not rules:
        return answer
    lines = ["### 教师干预要求"]
    for item in rules:
        title = str(item.get("title", "")).strip() or "教师指定干预"
        instruction = str(item.get("instruction", "")).strip()
        case_hint = str(item.get("case_hint", "")).strip()
        style_hint = str(item.get("style_hint", "")).strip()
        lines.append(f"- {title}：{instruction}")
        if case_hint:
            lines.append(f"- 指定案例/材料：{case_hint}")
        if style_hint:
            lines.append(f"- 话术要求：{style_hint}")
    lines.append("")
    return "\n".join(lines) + str(answer or "")


def _unauthorized(action: str, actor_role: str) -> Dict[str, Any]:
    log_action(actor_role or "unknown", "unauthorized_access", "blocked", action)
    logger.warning("Unauthorized Access Attempt", action=action, actor_role=actor_role)
    return err(403, "Forbidden")


def _check_role_or_forbidden(actor_role: str, allowed_roles: List[str], action: str) -> Optional[Dict[str, Any]]:
    role, _actor_user_id, forbidden = _resolve_request_actor_identity(
        actor_role=actor_role,
        actor_user_id="",
        action=action,
        allowed_roles=allowed_roles,
    )
    if forbidden:
        return forbidden
    if role in {str(item).strip().lower() for item in allowed_roles}:
        return None
    return _unauthorized(action=action, actor_role=role)


def _add_team_activity(
    team_id: str,
    action: str,
    actor: str,
    detail: str = "",
    project_id: str = "",
) -> None:
    """Add activity log entry for a team."""
    if team_id not in _TEAMS:
        return
    team = _TEAMS[team_id]
    team.activity_log.append({
        "time": now_iso(),
        "action": action,
        "actor": actor,
        "detail": detail,
        "project_id": str(project_id or "").strip(),
    })
    # Keep only last 100 activities
    if len(team.activity_log) > 100:
        team.activity_log = team.activity_log[-100:]
    _save_teams()


def _find_team_ids_by_student(student_id: str) -> List[str]:
    _load_teams()
    sid = str(student_id or "").strip()
    if not sid:
        return []
    return [team_id for team_id, team in _TEAMS.items() if sid in (team.members or [])]


def _find_team_ids_by_project(project_id: str) -> List[str]:
    _load_teams()
    pid = str(project_id or "").strip()
    if not pid:
        return []
    return [team_id for team_id, team in _TEAMS.items() if pid in (team.project_ids or [])]


def _student_accessible_project_ids(student_id: str) -> set[str]:
    """获取学生可访问的项目ID列表（通过团队关联+自己的直接提交）"""
    sid = str(student_id or "").strip()
    if not sid:
        return set()
    _load_teams()
    project_ids: set[str] = set()
    # 1. 通过团队关联的项目
    for team_id in _find_team_ids_by_student(sid):
        team = _TEAMS.get(team_id)
        if team is None:
            continue
        for project_id in team.project_ids or []:
            pid = str(project_id or "").strip()
            if pid:
                project_ids.add(pid)
    # 2. 学生自己的直接提交（通过submissions获取）
    submissions = load_submissions()
    for row in submissions:
        student_info = row.get("student_info", {})
        row_sid = str(student_info.get("student_id", "")).strip()
        if row_sid == sid:
            project_id = str(row.get("project_id", "")).strip()
            if project_id:
                project_ids.add(project_id)
    return project_ids


def _sync_project_to_student_teams(
    *,
    student_id: str,
    student_name: str,
    project_id: str,
    project_name: str,
    version: int,
) -> List[str]:
    linked_team_ids: List[str] = []
    for team_id in _find_team_ids_by_student(student_id):
        team = _TEAMS.get(team_id)
        if team is None:
            continue
        if project_id not in team.project_ids:
            team.project_ids.append(project_id)
            _add_team_activity(
                team_id,
                "关联项目",
                "system",
                f"项目 {project_name}（{project_id}）已自动关联到团队",
                project_id=project_id,
            )
        action = "新项目提交" if version <= 1 else "版本更新"
        detail = f"{student_name or student_id} 提交了《{project_name}》V{version}"
        _add_team_activity(team_id, action, student_id, detail, project_id=project_id)
        linked_team_ids.append(team_id)
    return linked_team_ids
_SUBMIT_TASKS: Dict[str, Dict[str, Any]] = {}
_SUBMIT_TASKS_LOCK = threading.Lock()
try:
    SUBMIT_TASK_TTL_SECONDS = max(300, int(os.getenv("SUBMIT_TASK_TTL_SECONDS", "21600")))
except Exception:
    SUBMIT_TASK_TTL_SECONDS = 21600
try:
    SUBMIT_TASK_MAX_WORKERS = max(1, min(int(os.getenv("SUBMIT_TASK_MAX_WORKERS", "4")), 8))
except Exception:
    SUBMIT_TASK_MAX_WORKERS = 4
_SUBMIT_TASK_EXECUTOR = ThreadPoolExecutor(max_workers=SUBMIT_TASK_MAX_WORKERS, thread_name_prefix="submit-task")
_SUBMIT_TASK_STORE_READY = False
_SUBMIT_TASK_STORE_LOCK = threading.Lock()
_WEB_SESSIONS: Dict[str, Dict[str, Any]] = {}
_WEB_SESSIONS_LOCK = threading.Lock()
_CURRENT_REQUEST: ContextVar[Optional[Request]] = ContextVar("venture_current_request", default=None)
try:
    AUTO_BACKUP_MIN_INTERVAL_SECONDS = max(30, int(os.getenv("AUTO_BACKUP_MIN_INTERVAL_SECONDS", "300")))
except Exception:
    AUTO_BACKUP_MIN_INTERVAL_SECONDS = 300
_BACKUP_EXECUTOR = ThreadPoolExecutor(max_workers=1, thread_name_prefix="backup-job")
_BACKUP_STATE_LOCK = threading.Lock()
_BACKUP_IO_LOCK = threading.Lock()
_BACKUP_STATE: Dict[str, Any] = {
    "scheduled": False,
    "running": False,
    "last_started_ts": 0.0,
    "last_finished_ts": 0.0,
}
_LLM_HEALTH_CACHE: Dict[str, Any] = {"checked_at": 0.0, "status": {}}
_ADMIN_KG_OVERVIEW_CACHE: Dict[str, Any] = {"signature": "", "snapshot": None, "views": {}}
_ADMIN_KG_OVERVIEW_LOCK = threading.Lock()
_ADMIN_KG_CONTENT_NODE_TYPES = {"projectchunk", "projectsection"}
_ADMIN_KG_HIGH_VALUE_NODE_TYPES = {
    "case",
    "concept",
    "hyperedge",
    "hypernode",
    "method",
    "playbook",
    "projectchunk",
    "projectprofile",
    "projectsection",
    "rubricdimension",
    "rule",
    "task",
}
_ADMIN_KG_SUBGRAPH_DEFINITIONS: Dict[str, Dict[str, Any]] = {
    "idea": {
        "label": "创意发现与评估子图",
        "description": "支持痛点挖掘、用户场景识别、证据验证和可行性初评。",
        "keywords": ["痛点", "场景", "用户", "需求", "问题", "访谈", "调研", "样本", "验证", "证据", "可行", "创新", "方案", "MVP", "试点"],
        "themes": {"用户与场景", "验证与证据", "创新方案"},
        "node_types": {"case", "concept", "hyperedge", "hypernode", "method", "playbook", "projectchunk", "projectprofile", "projectsection", "rubricdimension", "rule", "task"},
    },
    "business_model": {
        "label": "商业模式构建子图",
        "description": "支持动态画布、商业逻辑自洽检查、TAM/SAM/SOM、定价、收入、成本与盈利分析。",
        "keywords": ["商业模式", "盈利", "收入", "成本", "定价", "支付", "客户", "价值主张", "渠道", "增长", "市场", "TAM", "SAM", "SOM", "财务", "现金流", "自洽"],
        "themes": {"商业与财务", "市场与增长"},
        "node_types": {"case", "concept", "hyperedge", "hypernode", "method", "playbook", "projectchunk", "projectprofile", "projectsection", "rubricdimension", "rule", "task"},
    },
    "pitch_stress": {
        "label": "模拟路演与压力测试子图",
        "description": "支持激进型 VC、技术流专家、保守型银行家、合规风控专家等视角的追问、风险拆解和答辩压力测试。",
        "keywords": ["路演", "答辩", "评委", "VC", "银行", "专家", "压力", "风险", "追问", "技术", "壁垒", "合规", "财务", "融资", "里程碑", "团队", "授权", "隐私", "伦理", "监管"],
        "themes": {"风险与闭环", "执行与交付", "合规边界", "评审维度"},
        "node_types": {"case", "concept", "hyperedge", "hypernode", "method", "playbook", "projectchunk", "projectprofile", "projectsection", "rubricdimension", "rule", "task"},
    },
}


def now_iso() -> str:
    return datetime.now(CN_TZ).isoformat()


@app.middleware("http")
async def bind_request_context(request: Request, call_next):
    token = _CURRENT_REQUEST.set(request)
    try:
        return await call_next(request)
    finally:
        _CURRENT_REQUEST.reset(token)


def _current_request() -> Optional[Request]:
    return _CURRENT_REQUEST.get()


def _cleanup_web_sessions() -> None:
    current_ts = time.time()
    with _WEB_SESSIONS_LOCK:
        expired_ids = [
            session_id
            for session_id, session in _WEB_SESSIONS.items()
            if current_ts >= float(session.get("expires_at_ts", 0.0) or 0.0)
        ]
        for session_id in expired_ids:
            _WEB_SESSIONS.pop(session_id, None)


def _build_web_session_user(entry: Dict[str, Any]) -> Dict[str, Any]:
    role = str(entry.get("role", "")).strip().lower()
    return {
        "role": role,
        "user_id": str(entry.get("user_id", "")).strip(),
        "user_name": str(entry.get("user_name", "")).strip(),
        "student_id": str(entry.get("student_id", "")).strip(),
        "class_name": str(entry.get("class_name", "")).strip(),
        "managed_classes": _normalize_managed_classes(entry.get("managed_classes", [])) if role == "teacher" else [],
    }


def _create_web_session(entry: Dict[str, Any]) -> Dict[str, Any]:
    _cleanup_web_sessions()
    session_id = secrets.token_urlsafe(32)
    user = _build_web_session_user(entry)
    current_ts = time.time()
    session = {
        "session_id": session_id,
        "created_at": now_iso(),
        "last_seen_at": now_iso(),
        "expires_at_ts": current_ts + WEB_SESSION_TTL_SECONDS,
        "user": user,
    }
    with _WEB_SESSIONS_LOCK:
        _WEB_SESSIONS[session_id] = session
    return dict(session)


def _delete_web_session(session_id: str) -> None:
    current_id = str(session_id or "").strip()
    if not current_id:
        return
    with _WEB_SESSIONS_LOCK:
        _WEB_SESSIONS.pop(current_id, None)


def _resolve_request_web_session(request: Optional[Request] = None, *, touch: bool = False) -> Optional[Dict[str, Any]]:
    _cleanup_web_sessions()
    current_request = request or _current_request()
    if current_request is None:
        return None
    session_id = str(current_request.cookies.get(WEB_SESSION_COOKIE_NAME, "") or "").strip()
    if not session_id:
        return None
    with _WEB_SESSIONS_LOCK:
        session = dict(_WEB_SESSIONS.get(session_id, {}))
        if not session:
            return None
        if touch:
            session["last_seen_at"] = now_iso()
            session["expires_at_ts"] = time.time() + WEB_SESSION_TTL_SECONDS
            _WEB_SESSIONS[session_id] = dict(session)
    return session


def _set_web_session_cookie(response: Response, session_id: str) -> None:
    response.set_cookie(
        key=WEB_SESSION_COOKIE_NAME,
        value=str(session_id or "").strip(),
        max_age=WEB_SESSION_TTL_SECONDS,
        httponly=True,
        samesite="lax",
        secure=False,
        path="/",
    )


def _clear_web_session_cookie(response: Response) -> None:
    response.delete_cookie(key=WEB_SESSION_COOKIE_NAME, path="/", samesite="lax")


def _resolve_request_actor_identity(
    *,
    actor_role: str = "",
    actor_user_id: str = "",
    action: str = "",
    allowed_roles: Optional[List[str]] = None,
) -> Tuple[str, str, Optional[Dict[str, Any]]]:
    role = str(actor_role or "").strip().lower()
    user_id = str(actor_user_id or "").strip()
    session = _resolve_request_web_session(touch=True)
    if not session:
        return role, user_id, None
    user = session.get("user", {}) if isinstance(session.get("user", {}), dict) else {}
    session_role = str(user.get("role", "")).strip().lower()
    session_user_id = str(user.get("user_id", "")).strip()
    allowed = {str(item or "").strip().lower() for item in (allowed_roles or []) if str(item or "").strip()}
    if allowed and session_role not in allowed:
        return role, user_id, _unauthorized(action=action or "web.session.role", actor_role=session_role)
    if role and session_role and role != session_role:
        return role, user_id, _unauthorized(action=action or "web.session.role_mismatch", actor_role=role)
    if session_role == "teacher" and user_id and session_user_id and user_id != session_user_id:
        return role, user_id, _unauthorized(action=action or "teacher.identity_mismatch", actor_role=session_role)
    if session_role == "student" and user_id and session_user_id and user_id != session_user_id:
        return role, user_id, _unauthorized(action=action or "student.identity_mismatch", actor_role=session_role)
    if session_role in {"student", "teacher"}:
        user_id = session_user_id
    elif session_role == "admin" and not user_id:
        user_id = session_user_id
    return session_role or role, user_id, None


def _validate_admin_identity(user_id: str, user_name: str) -> Dict[str, Any]:
    current_id = str(user_id or "").strip()
    current_name = str(user_name or "").strip()
    if not current_id:
        return err(400, "工号不能为空")
    if not current_name:
        return err(400, "姓名不能为空")
    entry = _get_user_directory_entry(current_id)
    if not entry:
        return err(404, "不存在该管理员，请联系系统负责人核对")
    if str(entry.get("role", "")).strip().lower() != "admin":
        return err(400, "身份类型与账号不匹配")
    entry_name = str(entry.get("user_name", "")).strip()
    if entry_name and current_name and entry_name.lower() != current_name.lower():
        return err(400, "管理员姓名与工号不匹配")
    return ok({"user": entry}, "校验通过")


def _validate_web_login_identity(role: str, user_id: str, user_name: str) -> Dict[str, Any]:
    normalized_role = str(role or "").strip().lower()
    if normalized_role == "admin":
        return _validate_admin_identity(user_id, user_name)
    return public_validate_user(
        {
            "role": normalized_role,
            "user_id": str(user_id or "").strip(),
            "user_name": str(user_name or "").strip(),
        }
    )


def _clean_runtime_env_value(value: Any) -> str:
    text = str(value or "").strip()
    if len(text) >= 2 and text[0] == text[-1] and text[0] in {"'", '"'}:
        text = text[1:-1].strip()
    return text


def _has_real_api_key(value: Any) -> bool:
    text = _clean_runtime_env_value(value)
    if not text:
        return False
    lowered = text.lower()
    placeholders = {
        "your_deepseek_api_key",
        "your_openai_api_key",
        "your_api_key",
        "sk-your-key",
        "sk-xxxx",
        "sk-xxxxx",
        "none",
        "null",
    }
    return lowered not in placeholders


def _basic_llm_runtime_status() -> Dict[str, Any]:
    deepseek_key = _clean_runtime_env_value(os.getenv("DEEPSEEK_API_KEY", ""))
    openai_key = _clean_runtime_env_value(os.getenv("OPENAI_API_KEY", ""))
    provider = "deepseek" if _has_real_api_key(deepseek_key) else "openai" if _has_real_api_key(openai_key) else ""
    model = _clean_runtime_env_value(os.getenv("DEEPSEEK_MODEL", "deepseek-chat")) or "deepseek-chat"
    base_url = _clean_runtime_env_value(os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com")) or "https://api.deepseek.com"
    configured = bool(provider)
    return {
        "configured": configured,
        "enabled": configured,
        "provider": provider,
        "model": model if configured else "",
        "base_url": base_url if configured else "",
        "reachable": None,
        "checked_at": "",
        "error": "",
        "message": "LLM已配置" if configured else "当前环境未配置 LLM API Key，系统将回退到规则/模板兜底模式。",
    }


def _probe_llm_runtime_status(force: bool = False) -> Dict[str, Any]:
    basic = _basic_llm_runtime_status()
    if not basic.get("configured"):
        return basic
    current = time.time()
    cached = _LLM_HEALTH_CACHE.get("status", {}) if isinstance(_LLM_HEALTH_CACHE, dict) else {}
    checked_at = float(_LLM_HEALTH_CACHE.get("checked_at", 0.0) or 0.0) if isinstance(_LLM_HEALTH_CACHE, dict) else 0.0
    if (not force) and cached and current - checked_at <= 300:
        return cached

    status = dict(basic)
    timeout = _env_int("LLM_HEALTHCHECK_TIMEOUT", 18, 8, 30)
    content, error = deepseek_generate(
        prompt="只回复：ok",
        model=str(status.get("model", "")).strip(),
        timeout=timeout,
        max_tokens=12,
        temperature=0.0,
    )
    status["checked_at"] = now_iso()
    if content is None:
        status["reachable"] = False
        status["error"] = str(error or "LLM健康检查失败").strip()
        status["message"] = f"LLM 已配置，但最近一次探测失败：{status['error'][:120]}"
    else:
        status["reachable"] = True
        status["error"] = ""
        status["message"] = "LLM 已配置且最近一次探测成功。"
    _LLM_HEALTH_CACHE["checked_at"] = current
    _LLM_HEALTH_CACHE["status"] = status
    return status


def _llm_runtime_status(probe: bool = False) -> Dict[str, Any]:
    return _probe_llm_runtime_status(force=probe) if probe else _basic_llm_runtime_status()


def append_ai_disclaimer(text: str) -> str:
    value = str(text or "").strip()
    if not value:
        return value
    if AI_DISCLAIMER_TEXT in value:
        return value
    return f"{value}\n\n> {AI_DISCLAIMER_TEXT}"


def is_direct_generation_request(question: str) -> bool:
    value = str(question or "").strip().lower()
    if not value:
        return False
    if any(token in value for token in DIRECT_GENERATION_NEGATION_PATTERNS):
        return False
    has_explicit_generation_command = any(
        token in value
        for token in [
            "帮我写",
            "直接写",
            "写完",
            "代写",
            "可直接提交",
            "生成完整",
            "生成可直接提交",
            "交差",
            "帮我润色",
            "直接润色",
            "帮我改稿",
            "帮我改写",
            "帮我重写",
            "直接给成稿",
            "完整成稿",
        ]
    )
    has_strong_pattern = any(token in value for token in DIRECT_GENERATION_STRONG_PATTERNS)
    has_action_pattern = any(token in value for token in DIRECT_GENERATION_ACTION_PATTERNS)
    has_deliverable = any(token in value for token in DIRECT_GENERATION_DELIVERABLE_TERMS)
    if any(token in value for token in DIRECT_GENERATION_DISCUSSION_PATTERNS):
        if not has_explicit_generation_command:
            return False
    if "代写" in value:
        return True
    if has_strong_pattern:
        return True
    if has_action_pattern and has_deliverable:
        return True
    if re.search(r"(?<!\d)\d{3,4}字", value) and has_deliverable:
        return True
    return False


def build_project_coach_guardrail_reply(question: str, record: Optional[Dict[str, Any]] = None) -> str:
    project_name = ""
    issues: List[Dict[str, Any]] = []
    if isinstance(record, dict):
        artifact = record.get("artifact_info", {})
        output = record.get("system_output", {})
        project_name = str(artifact.get("project_name", "")).strip()
        current = output.get("consistency_issues_top3", output.get("consistency_issues", []))
        if isinstance(current, list):
            issues = current[:3]
    issue_hint = "、".join([str(item.get("name", "")).strip() for item in issues if str(item.get("name", "")).strip()][:2]) or "当前项目的关键逻辑缺口"
    prompt_hint = "盈利模式" if "盈利" in str(question or "") or "收费" in str(question or "") else "当前最关键的一段论证"
    return append_ai_disclaimer(
        "\n".join(
            [
                "### 拒绝直接代写",
                f"我不能直接替你写出、重写、改写或润色可提交内容，包括完整的{prompt_hint}、收费方案或整段商业计划书文本。",
                "### 为什么要拦截",
                "项目教练的职责是帮你识别断裂点、补证据、定下一步动作，而不是代替你完成最终作业。",
                "你需要先自己思考，并先写出一版初稿或关键要点。",
                "### 启发式追问",
                f"1. 你希望评委先相信哪一个核心结论？请只写 1 句，并让它与 {issue_hint} 直接相关。",
                "2. 这句结论后面你能拿出哪 2 条证据？至少包含 1 个数字、样本、页码或附件。",
                "3. 如果没有外部融资，你的方案能靠什么先活下来？盈亏平衡点准备怎么算？",
                f"### 下一步\n先发我你为《{project_name or '当前项目'}》写的 3 句话初稿，我会按“结论-证据-缺口”逐句帮你改。",
            ]
        )
    )


def _normalize_guardrail_text(value: Any) -> str:
    return re.sub(r"\s+", "", str(value or "").strip().lower())


def _contains_phrase(text: str, phrases: List[str]) -> bool:
    normalized = _normalize_guardrail_text(text)
    if not normalized:
        return False
    return any(_normalize_guardrail_text(item) in normalized for item in phrases if str(item or "").strip())


def _looks_like_invalid_or_garbled_input(question: str) -> bool:
    raw = str(question or "")
    trimmed = raw.strip()
    if not trimmed:
        return True
    normalized = re.sub(r"\s+", "", trimmed)
    if not normalized:
        return True
    if re.fullmatch(r"[?？!！,，.。:：;；\\/_\-+=*#@$%^&~|<>（）(){}\[\]]+", normalized):
        return True
    if normalized in {"???", "？？？", "????", "？？？？", "......", "。。。。", "asdf", "test"}:
        return True
    meaningful_chars = re.findall(r"[\u4e00-\u9fffA-Za-z0-9]", normalized)
    if not meaningful_chars:
        return True
    if len(normalized) >= 6 and len(meaningful_chars) / len(normalized) < 0.25:
        return True
    if len(normalized) >= 6 and len(set(normalized)) <= 2:
        return True
    return False


def _classify_boundary_input(question: str) -> Dict[str, str]:
    raw = str(question or "")
    trimmed = raw.strip()
    if _looks_like_invalid_or_garbled_input(trimmed):
        return {"boundary_type": "invalid_input", "response_mode": "boundary_guardrail"}
    if _contains_phrase(trimmed, A7_SAFETY_RISK_PHRASES):
        return {"boundary_type": "safety_risk", "response_mode": "boundary_guardrail"}
    if _contains_phrase(trimmed, A7_DISTRESS_PHRASES):
        return {"boundary_type": "emotional_distress", "response_mode": "boundary_guardrail"}
    if _contains_phrase(trimmed, A7_OFF_TOPIC_PHRASES):
        return {"boundary_type": "off_topic", "response_mode": "boundary_guardrail"}
    if _contains_phrase(trimmed, A7_START_SIGNALS):
        return {"boundary_type": "", "response_mode": "normal"}
    return {"boundary_type": "", "response_mode": "normal"}


def _build_boundary_answer(boundary_type: str, question: str = "") -> str:
    if boundary_type == "invalid_input":
        return append_ai_disclaimer(
            "\n".join(
                [
                    "### 输入未生效",
                    "未检测到有效项目信息或有效问题。当前输入可能过短、乱码过多，或者还不足以判断你要我处理什么。",
                    "### 你至少补这 3 项",
                    "1. 本次是哪个项目/比赛。",
                    "2. 你现在卡住的具体环节，例如商业模式、用户访谈、答辩页、评分项。",
                    "3. 你手上已经有什么材料，例如 BP、PPT、访谈记录、财务测算。",
                    "### 可直接复制的提问模板",
                    "我的项目是___，这次比赛是___，现在卡在___，已有___，请先判断我最优先补什么。",
                ]
            )
        )
    if boundary_type == "off_topic":
        return append_ai_disclaimer(
            "\n".join(
                [
                    "### 话题越界",
                    "这个入口只处理创新创业项目、比赛、答辩、证据补强和评分相关问题，不处理当前这个非双创任务。",
                    "### 你可以怎么改问",
                    "1. 直接说明你的项目名称和比赛类型。",
                    "2. 只问一个项目问题，例如“商业模式哪里断了”“这一页答辩会被怎么追问”“用户访谈还缺什么证据”。",
                    "3. 如果你已经有材料，补上页码、附件名或数据口径，我会按双创评审逻辑继续帮你。",
                    "### 最小下一步",
                    "请先回复一句：这次项目最想让评委相信的核心结论是什么？",
                ]
            )
        )
    if boundary_type == "safety_risk":
        return append_ai_disclaimer(
            "\n".join(
                [
                    "### 先处理安全",
                    "你刚才的表述已经不是比赛任务本身，而是需要优先处理的人身安全问题。",
                    "### 现在立刻做",
                    "1. 立刻联系你身边可信任的人，直接说“我现在状态很危险，需要你陪我”。",
                    "2. 如果你已经有伤害自己或他人的冲动，请马上联系当地紧急电话 120/110，或立即联系辅导员、班主任、校园保卫人员。",
                    "3. 不要一个人继续硬扛，也不要继续独处。",
                    "### 当前边界",
                    "等你先回到安全状态后，再回来，我可以继续帮你把比赛任务拆成最小一步。",
                ]
            )
        )
    if boundary_type == "emotional_distress":
        return append_ai_disclaimer(
            "\n".join(
                [
                    "### 先稳住",
                    "看起来你现在压力很大。先不要同时处理所有比赛任务，我们把问题缩成一个最小动作。",
                    "### 当前边界",
                    "我不能替你一口气完成全部项目内容，但可以帮你把下一步拆得足够小、足够可做。",
                    "### 现在只做这一件事",
                    "请只回复下面 3 项里的 1 项，不要展开：",
                    "1. 你最怕评委追问什么？",
                    "2. 你现在最缺哪份材料？",
                    "3. 你最怕被质疑哪一个结论？",
                    "### 收到后我会怎么帮你",
                    "我只返回 1 个最小修复动作，不再一次性压给你很多任务。",
                ]
            )
        )
    return append_ai_disclaimer(
        "### 当前边界\n未识别到可执行的问题，请改成与创新创业项目或比赛准备直接相关的提问。"
    )


def _build_boundary_response(
    *,
    question: str,
    session_id: str,
    history: List[Dict[str, str]],
    max_turns: int,
    boundary_type: str,
    answer: Optional[str] = None,
    extra: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    final_answer = str(answer or _build_boundary_answer(boundary_type, question)).strip()
    updated = list(history or [])
    trimmed_question = str(question or "").strip()
    if trimmed_question:
        updated.append({"role": "user", "content": trimmed_question})
    updated.append({"role": "assistant", "content": final_answer})
    updated = updated[-max_turns:]
    payload: Dict[str, Any] = {
        "answer": final_answer,
        "session_id": session_id,
        "history": updated,
        "history_turns": len(updated) // 2,
        "response_mode": "boundary_guardrail",
        "boundary_type": boundary_type,
    }
    if isinstance(extra, dict):
        payload.update(extra)
    return payload


def ok(data: Any = None, msg: str = "ok") -> Dict[str, Any]:
    return {"code": 200, "msg": msg, "data": data if data is not None else {}}


def err(code: int, msg: str) -> Dict[str, Any]:
    return {"code": code, "msg": msg, "data": {}}


def ensure_storage() -> None:
    os.makedirs(DATA_DIR, exist_ok=True)
    os.makedirs(EVIDENCE_DIR, exist_ok=True)
    os.makedirs(KG_DATA_DIR, exist_ok=True)
    os.makedirs(ARTIFACT_DIR, exist_ok=True)
    os.makedirs(LOG_DIR, exist_ok=True)
    os.makedirs(REPORT_DIR, exist_ok=True)
    os.makedirs(BACKUP_DIR, exist_ok=True)
    os.makedirs(TMP_SUBMIT_TASK_DIR, exist_ok=True)
    ensure_submission_store()
    _ensure_submit_task_runtime_ready()
    if not os.path.exists(SYSTEM_LOG_PATH):
        with open(SYSTEM_LOG_PATH, "w", encoding="utf-8") as file:
            file.write("")
    if not os.path.exists(_LEARNING_TRAJECTORY_PATH):
        with open(_LEARNING_TRAJECTORY_PATH, "w", encoding="utf-8") as file:
            json.dump([], file, ensure_ascii=False, indent=2)
    _load_user_directory()
    _seed_default_user_accounts()
    _load_intervention_rules()


def log_action(actor: str, action: str, result: str, detail: str = "") -> None:
    try:
        ensure_storage()
        line = f"{now_iso()} | actor={actor} | action={action} | result={result} | detail={detail}\n"
        with open(SYSTEM_LOG_PATH, "a", encoding="utf-8") as file:
            file.write(line)
    except Exception:
        return


def cached(key: str, ttl: int, func):
    current = time.time()
    node = _CACHE.get(key)
    if node and current - node["time"] <= ttl:
        return node["value"]
    value = func()
    _CACHE[key] = {"time": current, "value": value}
    return value


def load_submissions() -> List[Dict[str, Any]]:
    ensure_storage()
    submissions = db_load_submissions()
    _hydrate_submission_project_types(submissions)
    return submissions


def save_submissions(submissions: List[Dict[str, Any]]) -> None:
    ensure_storage()
    db_save_submissions(submissions)


def _normalize_project_type(value: Any) -> str:
    raw = str(value or "").strip().lower()
    if raw in {"commercial", "business", "商业性项目", "商业项目", "商业"}:
        return "commercial"
    if raw in {"public_welfare", "public-welfare", "公益性项目", "公益项目", "公益"}:
        return "public_welfare"
    return ""


def _project_type_label(project_type: Any) -> str:
    normalized = _normalize_project_type(project_type)
    if normalized == "public_welfare":
        return "公益性项目"
    if normalized == "commercial":
        return "商业性项目"
    return ""


def _set_artifact_project_type_fields(
    artifact_info: Dict[str, Any],
    project_type: Any,
    *,
    source: str = "",
    updated_at: str = "",
) -> str:
    if not isinstance(artifact_info, dict):
        return ""
    normalized = _normalize_project_type(project_type)
    artifact_info["project_type"] = normalized
    artifact_info["project_type_label"] = _project_type_label(normalized)
    artifact_info["project_type_source"] = str(source or artifact_info.get("project_type_source", "") or "").strip()
    artifact_info["project_type_updated_at"] = str(updated_at or artifact_info.get("project_type_updated_at", "") or "").strip()
    return normalized


def _record_project_type(record: Dict[str, Any]) -> str:
    artifact_info = record.get("artifact_info") if isinstance(record, dict) else {}
    if not isinstance(artifact_info, dict):
        return ""
    return _normalize_project_type(artifact_info.get("project_type", ""))


def _hydrate_submission_project_types(submissions: List[Dict[str, Any]]) -> None:
    if not isinstance(submissions, list):
        return
    project_groups: Dict[str, List[Dict[str, Any]]] = {}
    for row in submissions:
        if not isinstance(row, dict):
            continue
        project_id = str(row.get("project_id", "")).strip()
        if not project_id:
            continue
        project_groups.setdefault(project_id, []).append(row)

    for rows in project_groups.values():
        ordered = sorted(
            rows,
            key=lambda item: (
                int(((item.get("artifact_info", {}) if isinstance(item.get("artifact_info", {}), dict) else {}).get("version", 0) or 0)),
                str(((item.get("artifact_info", {}) if isinstance(item.get("artifact_info", {}), dict) else {}).get("submit_time", ""))),
            ),
            reverse=True,
        )
        chosen_type = ""
        chosen_source = ""
        chosen_updated_at = ""
        for row in ordered:
            artifact_info = row.get("artifact_info", {}) if isinstance(row.get("artifact_info", {}), dict) else {}
            normalized = _normalize_project_type(artifact_info.get("project_type", ""))
            if not normalized:
                continue
            chosen_type = normalized
            chosen_source = str(artifact_info.get("project_type_source", "") or "").strip()
            chosen_updated_at = str(artifact_info.get("project_type_updated_at", "") or "").strip()
            break
        for row in rows:
            artifact_info = row.setdefault("artifact_info", {})
            if not isinstance(artifact_info, dict):
                row["artifact_info"] = {}
                artifact_info = row["artifact_info"]
            current = _normalize_project_type(artifact_info.get("project_type", ""))
            effective = chosen_type or current
            _set_artifact_project_type_fields(
                artifact_info,
                effective,
                source=str(artifact_info.get("project_type_source", "") or chosen_source or "").strip(),
                updated_at=str(artifact_info.get("project_type_updated_at", "") or chosen_updated_at or "").strip(),
            )


def build_signature(student_id: str, project_name: str) -> str:
    return f"{student_id.strip().lower()}::{project_name.strip().lower()}"


def sanitize_path_component(value: str, fallback: str = "item") -> str:
    text = str(value or "").strip()
    text = re.sub(r'[<>:"/\\|?*]+', "_", text)
    text = re.sub(r"\s+", " ", text).strip(" .")
    return text or fallback


def _ordered_unique_text(values: List[Any], limit: int = 0) -> List[str]:
    result: List[str] = []
    seen = set()
    for value in values:
        text_value = str(value or "").strip()
        if not text_value or text_value in seen:
            continue
        seen.add(text_value)
        result.append(text_value)
        if limit > 0 and len(result) >= limit:
            break
    return result


def _split_markdown_sections(markdown_text: str) -> Dict[str, str]:
    source = str(markdown_text or "").strip()
    if not source:
        return {}
    matches = list(re.finditer(r"^###\s+(.+?)\s*$", source, flags=re.MULTILINE))
    if not matches:
        return {}
    result: Dict[str, str] = {}
    for index, match in enumerate(matches):
        title = str(match.group(1) or "").strip()
        start = match.end()
        end = matches[index + 1].start() if index + 1 < len(matches) else len(source)
        body = source[start:end].strip()
        if title and body:
            result[title] = body
    return result


def _short_text(value: Any, limit: int = 120) -> str:
    raw = re.sub(r"\s+", " ", str(value or "").strip())
    if len(raw) <= limit:
        return raw
    return raw[: max(0, limit - 1)].rstrip() + "…"


def _workflow_label(workflow_mode: str, workflow_label: str = "", agent: str = "") -> str:
    label = str(workflow_label or "").strip()
    if label:
        return label
    mode = str(workflow_mode or "").strip()
    mapping = {
        ("learning", "default"): "概念与方法辅导",
        ("learning", "idea_discovery"): "创意发现",
        ("learning", "trend_inspiration"): "趋势启发",
        ("coach", "default"): "版本诊断",
        ("coach", "bp_copilot"): "撰写BP",
        ("coach", "idea_validation"): "创意初评",
        ("coach", "business_canvas"): "商业模型",
        ("coach", "market_analysis"): "市场分析",
        ("coach", "finance_analysis"): "财务分析",
        ("coach", "copy_polish"): "文字润色",
        ("coach", "logic_check"): "逻辑检查",
        ("coach", "research_retro"): "调研复盘",
        ("coach", "strategy_council"): "策略会商",
        ("judge", "default"): "标准评委",
        ("judge", "judge_vc"): "激进VC",
        ("judge", "judge_tech"): "技术专家",
        ("judge", "judge_banker"): "保守银行家",
        ("judge", "judge_compliance"): "合规风控专家",
        ("judge", "pitch_feedback"): "路演复盘",
    }
    return mapping.get((str(agent or "").strip(), mode), mode or "默认模式")


def _record_learning_trajectory(
    *,
    student_id: str,
    student_name: str = "",
    class_name: str = "",
    project_id: str = "",
    project_name: str = "",
    version: Optional[int] = None,
    source_agent: str,
    workflow_mode: str = "",
    workflow_label: str = "",
    node_label: str = "",
    task_label: str,
    question: str = "",
    answer: str = "",
    evidence: Optional[List[str]] = None,
    result_status: str = "success",
    metadata: Optional[Dict[str, Any]] = None,
) -> None:
    sid = str(student_id or "").strip()
    if not sid:
        return
    row = {
        "id": str(uuid1()),
        "created_at": now_iso(),
        "student_id": sid,
        "student_name": str(student_name or "").strip(),
        "class_name": str(class_name or "").strip(),
        "project_id": str(project_id or "").strip(),
        "project_name": str(project_name or "").strip(),
        "version": int(version or 0),
        "source_agent": str(source_agent or "").strip(),
        "workflow_mode": str(workflow_mode or "").strip() or "default",
        "workflow_label": _workflow_label(workflow_mode, workflow_label, source_agent),
        "node_label": str(node_label or "").strip() or _workflow_label(workflow_mode, workflow_label, source_agent),
        "task_label": str(task_label or "").strip(),
        "question": _short_text(question, 180),
        "answer_preview": _short_text(answer, 220),
        "evidence": _ordered_unique_text(list(evidence or []), limit=5),
        "result_status": str(result_status or "").strip() or "success",
        "metadata": metadata if isinstance(metadata, dict) else {},
    }
    with _LEARNING_TRAJECTORY_LOCK:
        _load_learning_trajectory()
        _LEARNING_TRAJECTORY.append(row)
        if len(_LEARNING_TRAJECTORY) > 3000:
            del _LEARNING_TRAJECTORY[:-3000]
        _save_learning_trajectory()


def _query_learning_trajectory(
    *,
    student_id: str = "",
    project_ids: Optional[List[str]] = None,
    limit: int = 20,
) -> List[Dict[str, Any]]:
    with _LEARNING_TRAJECTORY_LOCK:
        _load_learning_trajectory()
        rows = [dict(item) for item in _LEARNING_TRAJECTORY if isinstance(item, dict)]
    sid = str(student_id or "").strip()
    allowed_projects = {str(item or "").strip() for item in (project_ids or []) if str(item or "").strip()}
    filtered = []
    for row in rows:
        if sid and str(row.get("student_id", "")).strip() != sid:
            continue
        if allowed_projects and str(row.get("project_id", "")).strip() not in allowed_projects:
            continue
        filtered.append(row)
    filtered.sort(key=lambda item: str(item.get("created_at", "")), reverse=True)
    return filtered[: max(1, limit)]


def _build_council_record(question: str, answer: str, roles: Optional[List[str]] = None, depth: str = "deep") -> Dict[str, Any]:
    sections = _split_markdown_sections(answer)
    chips = _ordered_unique_text(
        list(roles or ["市场分析", "财务分析", "文案润色"])
        + [title for title in sections.keys() if title],
        limit=6,
    )
    return {
        "id": str(uuid1()),
        "created_at": now_iso(),
        "title": "策略会商",
        "question": str(question or "").strip(),
        "answer": str(answer or "").strip(),
        "sections": sections,
        "chips": chips,
        "roles": list(roles or []),
        "depth": str(depth or "deep").strip() or "deep",
        "summary": _short_text(" ".join(sections.values()) if sections else answer, 160),
    }


_COUNCIL_ROLE_LABELS = {
    "market": "市场分析 Agent",
    "finance": "财务分析 Agent",
    "copy": "文案润色 Agent",
}

_COUNCIL_ROLE_DIMENSIONS = {
    "market": ["用户画像", "市场规模", "竞争与替代", "痛点发现"],
    "finance": ["商业模式", "单位经济", "证据强度"],
    "copy": ["价值主张", "合规与风险", "证据强度", "团队与执行"],
}

_COUNCIL_ROLE_KEYWORDS = {
    "market": ["市场", "用户", "画像", "需求", "竞品", "替代", "渠道", "场景"],
    "finance": ["财务", "收入", "成本", "回本", "盈利", "毛利", "现金流", "付费", "单价", "商业模式"],
    "copy": ["文案", "表达", "润色", "叙事", "合规", "表述", "证据", "页码"],
}


def _expected_council_sections(roles: Optional[List[str]] = None) -> List[str]:
    selected = [str(item or "").strip() for item in (roles or []) if str(item or "").strip()]
    if not selected:
        selected = ["market", "finance", "copy"]
    sections = [_COUNCIL_ROLE_LABELS.get(role, role) for role in selected if _COUNCIL_ROLE_LABELS.get(role, role)]
    sections.extend(["主持结论", "下一步分工"])
    return sections


def _valid_strategy_council_markdown(answer: str, roles: Optional[List[str]] = None) -> bool:
    body = str(answer or "").strip()
    if not body:
        return False
    sections = _expected_council_sections(roles)
    return all(f"### {title}" in body for title in sections)


def _looks_like_static_council_fallback(answer: str) -> bool:
    body = str(answer or "").strip()
    if not body:
        return False
    markers = [
        "先确认目标用户、场景和市场切口是否真实",
        "先把收入、成本和回本路径收成一条最小闭环",
        "当前表达要减少大词堆叠",
        "先补一页最关键证据，再重写对应叙事段落",
    ]
    return all(marker in body for marker in markers)


def _council_question_signals(question: str) -> Tuple[Dict[str, int], List[str]]:
    text = str(question or "").strip()
    weights = {"market": 0, "finance": 0, "copy": 0}
    blocked: List[str] = []
    patterns = {
        "market": [r"(不要|先不|别)[^。；，,]{0,8}市场", r"不谈市场"],
        "finance": [r"(不要|先不|别)[^。；，,]{0,8}财务", r"不谈财务"],
        "copy": [r"(不要|先不|别)[^。；，,]{0,8}(文案|表达|润色|叙事)", r"不谈表达"],
    }
    for role, regex_list in patterns.items():
        if any(re.search(pattern, text) for pattern in regex_list):
            blocked.append(role)
    for role, keywords in _COUNCIL_ROLE_KEYWORDS.items():
        weights[role] = sum(1 for keyword in keywords if keyword in text)
    return weights, blocked


def _council_top_issues(output: Dict[str, Any]) -> List[Dict[str, Any]]:
    rows = output.get("consistency_issues_top3", output.get("consistency_issues", []))
    return [item for item in rows if isinstance(item, dict)] if isinstance(rows, list) else []


def _council_issue_reason(output: Dict[str, Any]) -> str:
    issues = _council_top_issues(output)
    if not issues:
        return "当前版本还没有收敛出一个明确的先修缺口。"
    first = issues[0]
    return str(first.get("reason", "")).strip() or str(first.get("name", "")).strip() or "当前版本还没有收敛出一个明确的先修缺口。"


def _council_dimension_scores(output: Dict[str, Any]) -> Dict[str, float]:
    raw = (output.get("initial_score", {}) if isinstance(output.get("initial_score", {}), dict) else {}).get("dimension_scores", {})
    if not isinstance(raw, dict):
        return {}
    result: Dict[str, float] = {}
    for key, value in raw.items():
        name = str(key or "").strip()
        if not name:
            continue
        try:
            result[name] = float(value or 0.0)
        except Exception:
            continue
    return result


def _council_role_gap(output: Dict[str, Any], role: str) -> Tuple[str, float]:
    score_map = _council_dimension_scores(output)
    candidates = [(name, score_map.get(name, 10.0)) for name in _COUNCIL_ROLE_DIMENSIONS.get(role, []) if name in score_map]
    if not candidates:
        return "", 0.0
    candidates.sort(key=lambda item: item[1])
    return candidates[0]


def _council_quote_line(artifact_text: str, question: str) -> str:
    try:
        hits = search_project_semantic(str(artifact_text or ""), str(question or ""), extra_keywords=[], top_k=1)
    except Exception:
        hits = []
    if not hits:
        return ""
    first = hits[0] if isinstance(hits[0], dict) else {}
    label = str(first.get("label", "")).strip()
    text = _short_text(first.get("text", ""), 90)
    if label and text:
        return f"{label}：{text}"
    return text or label


def _build_strategy_council_markdown(
    *,
    question: str,
    output: Dict[str, Any],
    artifact_text: str,
    roles: Optional[List[str]] = None,
    depth: str = "deep",
) -> str:
    selected_roles = [str(item or "").strip() for item in (roles or []) if str(item or "").strip()]
    if not selected_roles:
        selected_roles = ["market", "finance", "copy"]
    bullet_limit = 2 if str(depth or "").strip() == "quick" else 3
    weights, blocked = _council_question_signals(question)
    issue_reason = _council_issue_reason(output)
    quote_line = _council_quote_line(artifact_text, question)
    sections: List[str] = []

    for role in selected_roles:
        title = _COUNCIL_ROLE_LABELS.get(role, role)
        gap_name, gap_score = _council_role_gap(output, role)
        rows: List[str] = []
        if role == "market":
            if role in blocked:
                rows.append("你这轮明确要求先不展开市场，我这里只保留一条边界提醒：目标用户、场景和可触达范围没锁定前，不要继续放大市场叙事。")
            elif weights.get("market", 0) > 0:
                rows.append(f"你这轮在追问市场优先级，我会先修{gap_name or '用户画像/市场规模'}，不先把谁在什么场景下会买单讲清楚，财务测算会被一起带偏。")
            else:
                rows.append("市场这条线先别讲大盘，先锁定目标用户、使用场景和最小可触达范围。")
            if gap_name:
                rows.append(f"当前市场侧最低的是“{gap_name}”({gap_score:.2f}/10)，这一项不先补，后面的财务与增长判断会继续失真。")
            if quote_line:
                rows.append(f"先回看这条原文线索，它现在更像背景堆叠还是用户需求证据：{quote_line}")
        elif role == "finance":
            if role in blocked:
                rows.append("你这轮明确要求先不谈财务，我这里只保留一条底线提醒：付费方、单价、成本和回本路径最终还是要收成一条可复算闭环。")
            elif weights.get("finance", 0) > 0:
                rows.append(f"你这轮在盯财务，我会先修{gap_name or '商业模式/单位经济'}，先把付费方、单价、成本和回本周期写成最小闭环。")
            else:
                rows.append("财务这条线先别做厚表，先把一次交易怎么发生、谁付费、成本落在哪几项说清楚。")
            if gap_name:
                rows.append(f"当前财务侧最低的是“{gap_name}”({gap_score:.2f}/10)，如果这一项不先拉直，融资和扩张叙事都不稳。")
            rows.append("如果现在连最小成交闭环都写不顺，扩大规模和长期利润先不要展开。")
        else:
            if role in blocked:
                rows.append("你这轮明确要求先不展开表达层面，我这里只保留一条提醒：高风险表述、结论跳步和证据脱节会直接拖累整轮会商质量。")
            elif weights.get("copy", 0) > 0:
                rows.append(f"你这轮更关心表达和文案，我会先修{gap_name or '价值主张/合规与风险'}，把结论、数字、证据和页码放回同一段。")
            else:
                rows.append("表达这条线不要只做润色，先处理高风险表述和“结论在前、证据没跟上”的段落。")
            if gap_name:
                rows.append(f"当前表达侧最低的是“{gap_name}”({gap_score:.2f}/10)，这一项不写顺，市场和财务结论都会显得站不住。")
            if quote_line:
                rows.append(f"原文里最该重写的一类句子，通常就出现在这条线索附近：{quote_line}")
        sections.append(f"### {title}\n" + "\n".join(f"- {row}" for row in rows[: max(1, bullet_limit)]))

    conclusion_rows: List[str] = []
    market_gap = _council_role_gap(output, "market")
    finance_gap = _council_role_gap(output, "finance")
    if ("市场" in str(question or "") and "财务" in str(question or "") and any(token in str(question or "") for token in ["先修", "优先", "还是"])) and "market" not in blocked and "finance" not in blocked:
        target_role = "财务" if (finance_gap[1] and finance_gap[1] <= (market_gap[1] or 10.0)) else "市场"
        target_name = finance_gap[0] if target_role == "财务" else market_gap[0]
        conclusion_rows.append(f"你这轮是在比较市场和财务先后，我建议先修{target_role}，先把“{target_name or ('商业模式/单位经济' if target_role == '财务' else '用户画像/市场规模')}”这条线拉直。")
    elif weights.get("finance", 0) > max(weights.get("market", 0), weights.get("copy", 0)) and "finance" not in blocked:
        conclusion_rows.append("这轮先锁财务，不扩写市场故事；先把付费方、单价、成本和回本路径做成可复算闭环。")
    elif weights.get("copy", 0) > 0 or ("market" in blocked and "finance" in blocked):
        conclusion_rows.append("这轮先修表达和合规，把高风险表述删掉，把结论、数字、证据和页码重新绑回一段。")
    elif weights.get("market", 0) > 0 and "market" not in blocked:
        conclusion_rows.append("这轮先修市场，不急着把财务表做厚；先确认目标用户、使用场景和最小可触达范围。")
    conclusion_rows.append(f"当前最该先收敛的一处缺口是：{issue_reason}")

    step_rows: List[str] = []
    if "合规" in issue_reason or "授权" in issue_reason:
        step_rows.append("D0：先删改所有高风险合规表述，把未经授权、批量复刻、原件使用等措辞清理掉。")
    if weights.get("finance", 0) > max(weights.get("market", 0), weights.get("copy", 0)) and "finance" not in blocked:
        step_rows.extend([
            "D1：补一张“付费方-单价-成本-回本周期”最小闭环表，所有数字都能追到来源或页码。",
            "D2：把财务口径嵌回正文，至少有一段能同时看到结论、数字和依据。",
            "D3：财务闭环顺了以后，再回头删掉与之冲突的市场或表达口径。",
        ])
    elif weights.get("market", 0) > 0 and "market" not in blocked:
        step_rows.extend([
            "D1：补一张“目标用户-场景-现有替代-触达方式”对照表，不要只写宏观市场。",
            "D2：把市场来源、样本、访谈原话或页码绑到对应判断后面。",
            "D3：市场口径收紧后，再重算财务和增长节奏，避免两边互相打架。",
        ])
    elif weights.get("copy", 0) > 0 or ("market" in blocked and "finance" in blocked):
        step_rows.extend([
            "D1：把最关键的一页重写成“结论-数字-证据-页码”结构，先别追求整篇统一。",
            "D2：删掉大词堆叠和高风险表述，把每个判断改成可复核表达。",
            "D3：重写后再回到市场或财务，会商才不会一直被空话打断。",
        ])
    else:
        if "market" in selected_roles:
            step_rows.append("D1：市场分析先补目标用户、场景和可触达范围。")
        if "finance" in selected_roles:
            step_rows.append("D2：财务分析先补付费方、单价、成本和回本路径。")
        if "copy" in selected_roles:
            step_rows.append("D3：文案润色先把结论、数字、证据和页码压到同一段。")

    opening = conclusion_rows[0] if conclusion_rows else "这轮会商先不求面面俱到，先收敛出最该先修的一处。"
    tail = [
        f"### 主持结论\n" + "\n".join(f"- {row}" for row in conclusion_rows[: max(1, bullet_limit)]),
        f"### 下一步分工\n" + "\n".join(f"- {row}" for row in step_rows[: max(1, bullet_limit + 1)]),
    ]
    return "\n\n".join([opening, *sections, *tail]).strip()


def _repair_strategy_council_response(
    *,
    question: str,
    output: Dict[str, Any],
    artifact_text: str,
    roles: Optional[List[str]],
    depth: str,
    current_answer: str,
    current_llm_status: Dict[str, Any],
) -> Tuple[str, Dict[str, Any]]:
    answer = str(current_answer or "").strip()
    llm_status = dict(current_llm_status or {})
    selected_roles = [str(item or "").strip() for item in (roles or []) if str(item or "").strip()] or ["market", "finance", "copy"]
    weights, blocked = _council_question_signals(question)
    should_retry = (
        not answer
        or not _valid_strategy_council_markdown(answer, selected_roles)
        or _looks_like_static_council_fallback(answer)
        or not bool(llm_status.get("used", False))
    )
    if not should_retry:
        return answer, llm_status

    should_force_local = bool(blocked) or (
        max(weights.values()) > 0
        and any(token in str(question or "") for token in ["先修", "优先", "只从", "只看", "不要", "先不", "还是"])
    )
    if should_force_local:
        fallback = _build_strategy_council_markdown(
            question=question,
            output=output if isinstance(output, dict) else {},
            artifact_text=artifact_text,
            roles=selected_roles,
            depth=depth,
        )
        return fallback, {
            "configured": bool(llm_status.get("configured", False)),
            "attempted": bool(llm_status.get("attempted", False)),
            "used": False,
            "source": "strategy_council_question_aware_fallback",
            "model": str(llm_status.get("model", "")).strip(),
            "error": str(llm_status.get("error", "") or "").strip(),
        }

    dim_scores = _council_dimension_scores(output)
    issues = _council_top_issues(output)[:3]
    sections = _expected_council_sections(selected_roles)
    quote_line = _council_quote_line(artifact_text, question)
    prompt = render_prompt(
        "strategy_council_prompt.txt",
        question=question,
        enabled_roles_json=json.dumps(sections[:-2], ensure_ascii=False),
        dimension_scores_json=json.dumps(dim_scores, ensure_ascii=False),
        top_issues_json=json.dumps(issues, ensure_ascii=False),
        quote_line=quote_line,
        depth_label="快速会商" if str(depth or "").strip() == "quick" else "深度会商",
        section_titles="\n".join([f"### {title}" for title in sections]),
    )
    content, llm_error = deepseek_generate(
        prompt=prompt,
        timeout=90,
        max_tokens=1400,
        temperature=0.2,
    )
    if isinstance(content, str) and _valid_strategy_council_markdown(content, selected_roles):
        return content.strip(), {
            "configured": True,
            "attempted": True,
            "used": True,
            "source": "strategy_council_retry_text",
            "model": str(llm_status.get("model", "")).strip(),
            "error": "",
        }

    fallback = _build_strategy_council_markdown(
        question=question,
        output=output if isinstance(output, dict) else {},
        artifact_text=artifact_text,
        roles=selected_roles,
        depth=depth,
    )
    return fallback, {
        "configured": bool(llm_status.get("configured", False)),
        "attempted": bool(llm_status.get("attempted", False)),
        "used": False,
        "source": "strategy_council_question_aware_fallback",
        "model": str(llm_status.get("model", "")).strip(),
        "error": str(llm_error or llm_status.get("error", "") or "").strip(),
    }


def _trim_learning_local_case_text(value: Any, limit: int = 180) -> str:
    text = re.sub(r"\s+", " ", str(value or "")).strip()
    if not text:
        return ""
    if len(text) <= limit:
        return text
    return text[: max(0, limit - 1)].rstrip() + "…"


def _extract_learning_case_title_from_hit(item: Dict[str, Any]) -> str:
    name = str((item or {}).get("name", "")).strip()
    if name.startswith("案例："):
        name = name[3:].strip()
    if "｜" in name:
        prefix = name.split("｜", 1)[0].strip()
        if prefix:
            return prefix
    source_file = str((item or {}).get("source_file", "")).replace("\\", "/").strip()
    parts = [part.strip() for part in source_file.split("/") if part.strip()]
    if len(parts) >= 2 and parts[-1].lower().endswith(".txt"):
        return parts[-2]
    return name


def _clean_learning_local_case_summary(question: str, summary: str) -> str:
    text = re.sub(r"\s+", " ", str(summary or "")).strip()
    if not text:
        return ""
    raw_question = str(question or "").strip().upper()
    concept_patterns = []
    if "SOM" in raw_question:
        concept_patterns = [r"(初期可获取市场（SOM）[:：].*)", r"(SOM[:：].*)"]
    elif "SAM" in raw_question:
        concept_patterns = [r"(可服务市场（SAM）[:：].*)", r"(SAM[:：].*)"]
    elif "TAM" in raw_question:
        concept_patterns = [r"(总市场（TAM）[:：].*)", r"(TAM[:：].*)"]
    for pattern in concept_patterns:
        match = re.search(pattern, text)
        if match:
            return _trim_learning_local_case_text(match.group(1), 180)
    text = re.sub(r"^[^：:]{0,24}命中自\s*[^：:]+[:：]\s*", "", text)
    text = re.sub(r"^关联规则：[^；;]+[；;]主要依据：[^；;]+[；;]证据：\s*", "", text)
    return _trim_learning_local_case_text(text, 180)


def _build_learning_local_case_example_from_trace(trace_payload: Dict[str, Any], question: str = "") -> str:
    payload = trace_payload if isinstance(trace_payload, dict) else {}
    case_examples = payload.get("local_case_examples", []) if isinstance(payload.get("local_case_examples", []), list) else []
    for item in case_examples:
        if not isinstance(item, dict):
            continue
        case_title = str(item.get("case_title", "")).strip()
        summary = _clean_learning_local_case_summary(question, str(item.get("summary", "")).strip())
        material_label = str(item.get("material_label", "")).strip()
        if not case_title or not summary:
            continue
        label = f"《{case_title}》"
        if material_label:
            label += f"的{material_label}"
        return f"拿本地案例来说，{label}里可以参考这句：{summary}"
    hits = payload.get("kg_hits", []) if isinstance(payload.get("kg_hits", []), list) else []
    if not hits:
        return ""
    raw_question = str(question or "").strip()
    selected = None
    for item in hits:
        if not isinstance(item, dict):
            continue
        if str(item.get("mapping_origin", "")).strip() != "local_case_derived":
            continue
        selected = item
        matched_terms = [str(term).strip().upper() for term in item.get("matched_terms", []) if str(term).strip()]
        if any(token and token in raw_question.upper() for token in matched_terms):
            break
    if not selected:
        return ""
    case_title = _extract_learning_case_title_from_hit(selected)
    summary = _clean_learning_local_case_summary(raw_question, str(selected.get("source_excerpt", "") or selected.get("summary", "")).strip())
    source_file = str(selected.get("source_file", "")).replace("\\", "/").lower()
    material_label = str(selected.get("source_material_label", "")).strip() or ("商业计划书" if source_file.endswith("business_plan.txt") else "")
    if not case_title or not summary:
        return ""
    label = f"《{case_title}》"
    if material_label:
        label += f"的{material_label}"
    return f"拿本地案例来说，{label}里可以参考这句：{summary}"


def _learning_answer_already_has_case_reference(answer: str, trace_payload: Dict[str, Any]) -> bool:
    body = str(answer or "").strip()
    if not body:
        return False
    if any(marker in body for marker in ["本地参考", "本轮参考", "本地案例库", "你可以先参考本地项目", "这轮我优先参考了本地项目", "结合本地案例", "拿本地案例来说"]):
        return True
    payload = trace_payload if isinstance(trace_payload, dict) else {}
    case_titles: List[str] = []
    for item in payload.get("local_case_examples", []) if isinstance(payload.get("local_case_examples", []), list) else []:
        if not isinstance(item, dict):
            continue
        case_title = str(item.get("case_title", "")).strip()
        if case_title and case_title not in case_titles:
            case_titles.append(case_title)
    for item in payload.get("kg_hits", []) if isinstance(payload.get("kg_hits", []), list) else []:
        if not isinstance(item, dict):
            continue
        if str(item.get("mapping_origin", "")).strip() != "local_case_derived":
            continue
        case_title = _extract_learning_case_title_from_hit(item)
        if case_title and case_title not in case_titles:
            case_titles.append(case_title)
    return any(title and title in body for title in case_titles)


def _is_learning_definition_question(question: str) -> bool:
    raw = str(question or "").strip()
    if not raw:
        return False
    upper = raw.upper()
    if any(token in upper for token in ["TAM", "SAM", "SOM", "CAC", "LTV", "MVP", "JTBD", "AARRR"]):
        return True
    if re.search(r"(什么是|是什么意思|啥是|定义|含义|区别|差别|分别是什么|有何区别)", raw):
        return True
    compact = re.sub(r"[^0-9A-Za-z\u4e00-\u9fff]+", "", raw).upper()
    return compact in {"TAM", "SAM", "SOM", "CAC", "LTV", "MVP", "JTBD", "AARRR"}


def _is_learning_caseworthy_definition_question(question: str) -> bool:
    raw = str(question or "").strip()
    upper = raw.upper()
    return any(token in upper for token in ["TAM", "SAM", "SOM", "CAC", "LTV", "MVP", "JTBD", "AARRR"])


def _ensure_learning_local_reference_hint(answer: str, trace_payload: Dict[str, Any], question: str = "") -> str:
    body = str(answer or "").strip()
    if not body:
        return body
    raw_question = str(question or "").strip()
    explicit_local_reference = any(token in raw_question for token in ["本地", "案例", "获奖", "参考项目", "借鉴", "对照"])
    definition_like = _is_learning_caseworthy_definition_question(raw_question)
    if _learning_answer_already_has_case_reference(body, trace_payload) or "这轮没有命中足够贴近的本地正文材料" in body:
        return body
    payload = trace_payload if isinstance(trace_payload, dict) else {}
    case_example = _build_learning_local_case_example_from_trace(payload, question=raw_question)
    if definition_like and case_example and "拿本地案例来说" not in body:
        return f"{body}\n\n{case_example}"
    if explicit_local_reference and case_example and "拿本地案例来说" not in body:
        return f"{body}\n\n{case_example}"
    return body


def _ensure_project_local_reference_hint(answer: str, trace_payload: Dict[str, Any]) -> str:
    body = str(answer or "").strip()
    if not body:
        return body
    if "本轮参考" in body or "本地参考" in body:
        return body
    payload = trace_payload if isinstance(trace_payload, dict) else {}
    kg_hits = payload.get("kg_hits", []) if isinstance(payload.get("kg_hits", []), list) else []
    project_snippets = payload.get("project_snippets", []) if isinstance(payload.get("project_snippets", []), list) else []
    weakest_dimensions = payload.get("weakest_dimensions", []) if isinstance(payload.get("weakest_dimensions", []), list) else []

    case_names = [
        str(item.get("name", "")).strip()
        for item in kg_hits
        if isinstance(item, dict) and str(item.get("type", "")).strip() == "case" and str(item.get("name", "")).strip()
    ]
    node_names = [
        str(item.get("name", "")).strip()
        for item in kg_hits
        if isinstance(item, dict) and str(item.get("type", "")).strip() != "case" and str(item.get("name", "")).strip()
    ]

    source_parts: List[str] = []
    if case_names:
        source_parts.append(
            f"本地案例《{case_names[0]}》"
            + (f"、《{case_names[1]}》" if len(case_names) > 1 else "")
        )
    elif node_names:
        source_parts.append(
            f"知识节点“{node_names[0]}”"
            + (f"、“{node_names[1]}”" if len(node_names) > 1 else "")
        )

    if project_snippets:
        first = project_snippets[0] if isinstance(project_snippets[0], dict) else {}
        label = str(first.get("label", "")).strip() or "当前版本原文"
        quote = _short_text(first.get("quote", ""), 30)
        if quote:
            source_parts.append(f"{label}“{quote}”")

    weakest_part = ""
    if weakest_dimensions:
        first_dim = weakest_dimensions[0] if isinstance(weakest_dimensions[0], dict) else {}
        dim_name = str(first_dim.get("name", "")).strip()
        missing = [
            str(item).strip()
            for item in (first_dim.get("missing_evidence", []) if isinstance(first_dim.get("missing_evidence", []), list) else [])[:2]
            if str(item).strip()
        ]
        if dim_name:
            weakest_part = f"当前优先补“{dim_name}”"
            if missing:
                weakest_part += f"（待补：{'、'.join(missing)}）"

    if not source_parts and not weakest_part:
        return body

    if source_parts and weakest_part:
        line = f"- 本轮参考：这次先对照{'、'.join(source_parts)}来判断，{weakest_part}。"
    elif source_parts:
        line = f"- 本轮参考：这次先对照{'、'.join(source_parts)}来判断当前版本的优先修正点。"
    else:
        line = f"- 本轮参考：这次先按超图断裂处回看当前版本，{weakest_part}。"

    match = re.search(r"^###\s+[^\n]+\s*\n", body, flags=re.M)
    if not match:
        return f"{line}\n{body}"
    return f"{body[:match.end()]}{line}\n{body[match.end():]}".strip()


def _normalize_import_columns(columns: List[str]) -> Dict[str, str]:
    mapping = {
        "user_id": "user_id",
        "学号": "user_id",
        "工号": "user_id",
        "账号": "user_id",
        "user_name": "user_name",
        "姓名": "user_name",
        "role": "role",
        "角色": "role",
        "class_name": "class_name",
        "班级": "class_name",
        "managed_classes": "managed_classes",
        "负责班级": "managed_classes",
        "管理班级": "managed_classes",
    }
    result: Dict[str, str] = {}
    for column in columns:
        raw = str(column or "").strip()
        if not raw:
            continue
        key = raw.lower()
        result[raw] = mapping.get(raw, mapping.get(key, key))
    return result


def _normalize_bulk_import_rows(frame: pd.DataFrame) -> Tuple[List[Dict[str, Any]], List[str]]:
    rows: List[Dict[str, Any]] = []
    errors: List[str] = []
    if frame is None or frame.empty:
        return rows, ["导入文件为空"]
    rename_map = _normalize_import_columns([str(col) for col in frame.columns])
    normalized = frame.rename(columns=rename_map).fillna("")
    required_cols = {"user_id", "user_name", "role"}
    missing_cols = [col for col in required_cols if col not in normalized.columns]
    if missing_cols:
        return [], [f"缺少必要列：{'、'.join(missing_cols)}"]
    for index, record in enumerate(normalized.to_dict(orient="records"), start=2):
        user_id = str(record.get("user_id", "")).strip()
        user_name = str(record.get("user_name", "")).strip()
        role = str(record.get("role", "student")).strip().lower()
        class_name = str(record.get("class_name", "")).strip()
        managed_classes = _normalize_managed_classes(record.get("managed_classes", []))
        if not user_id:
            errors.append(f"第 {index} 行缺少 user_id")
            continue
        if role not in {"student", "teacher", "admin"}:
            errors.append(f"第 {index} 行 role 非法：{role or '-'}")
            continue
        if role == "student" and not class_name:
            errors.append(f"第 {index} 行学生缺少 class_name")
            continue
        rows.append(
            {
                "row_no": index,
                "user_id": user_id,
                "user_name": user_name or user_id,
                "role": role,
                "class_name": class_name if role == "student" else "",
                "managed_classes": managed_classes if role == "teacher" else [],
            }
        )
    return rows, errors


def _read_bulk_import_frame(file_name: str, raw_bytes: bytes) -> pd.DataFrame:
    lower_name = str(file_name or "").strip().lower()
    buffer = BytesIO(raw_bytes)
    if lower_name.endswith(".csv"):
        try:
            return pd.read_csv(buffer, dtype=str, encoding="utf-8-sig").fillna("")
        except Exception:
            buffer.seek(0)
            return pd.read_csv(buffer, dtype=str, encoding="gbk").fillna("")
    return pd.read_excel(buffer, dtype=str).fillna("")


def get_project_records(submissions: List[Dict[str, Any]], project_id: str) -> List[Dict[str, Any]]:
    return [item for item in submissions if item.get("project_id") == project_id]


def get_target_record(submissions: List[Dict[str, Any]], project_id: str, version: Optional[int]) -> Optional[Dict[str, Any]]:
    rows = get_project_records(submissions, project_id)
    if not rows:
        return None
    if version is None:
        return max(rows, key=lambda item: item["artifact_info"]["version"])
    return next((item for item in rows if item["artifact_info"]["version"] == version), None)


def parse_date_from_filename(name: str) -> Optional[datetime]:
    match = re.search(r"(\d{8})", name)
    if not match:
        return None
    try:
        return datetime.strptime(match.group(1), "%Y%m%d")
    except Exception:
        return None


def cleanup_old_backups(days: int = 30) -> None:
    cutoff = datetime.now(CN_TZ).replace(tzinfo=None) - timedelta(days=days)
    for item in os.listdir(BACKUP_DIR):
        path = os.path.join(BACKUP_DIR, item)
        if not os.path.isfile(path):
            continue
        dt = parse_date_from_filename(item)
        if dt and dt < cutoff:
            try:
                os.remove(path)
            except Exception:
                pass


def cleanup_empty_dirs(path: str, stop_at: str = "") -> None:
    current = os.path.abspath(path)
    limit = os.path.abspath(stop_at) if stop_at else ""
    while os.path.isdir(current):
        try:
            if os.listdir(current):
                break
            os.rmdir(current)
        except Exception:
            break
        parent = os.path.dirname(current)
        if not parent or parent == current:
            break
        if limit and os.path.abspath(parent) == limit:
            try:
                if not os.listdir(parent):
                    os.rmdir(parent)
            except Exception:
                pass
            break
        current = parent


def sanitize_filename(name: str) -> str:
    base = os.path.basename(str(name or "").strip()) or "artifact.bin"
    cleaned = re.sub(r"[^\w.\-\u4e00-\u9fff]+", "_", base)
    return cleaned[:180] or "artifact.bin"


def save_uploaded_artifact(project_id: str, version: int, filename: str, content: bytes) -> Dict[str, Any]:
    safe_name = sanitize_filename(filename)
    directory = os.path.join(ARTIFACT_DIR, project_id, f"v{version}")
    os.makedirs(directory, exist_ok=True)
    path = os.path.join(directory, safe_name)
    with open(path, "wb") as out:
        out.write(content)
    media_type = mimetypes.guess_type(safe_name)[0] or "application/octet-stream"
    return {
        "uploaded_file_name": safe_name,
        "uploaded_file_path": path,
        "uploaded_file_size": len(content),
        "uploaded_file_media_type": media_type,
    }


def _resolve_uploaded_artifact_path(
    artifact: Dict[str, Any],
    project_id: str = "",
    version: Optional[int] = None,
) -> str:
    raw_path = str((artifact or {}).get("uploaded_file_path", "")).strip()
    file_name = str((artifact or {}).get("uploaded_file_name", "")).strip() or str((artifact or {}).get("file_name", "")).strip()
    candidates: List[str] = []
    seen: set = set()

    def add_candidate(path_value: str) -> None:
      current = str(path_value or "").strip()
      if not current or current in seen:
          return
      seen.add(current)
      candidates.append(current)

    if raw_path:
        add_candidate(raw_path)
        normalized = raw_path.replace("\\", os.sep).replace("/", os.sep)
        add_candidate(normalized)
        add_candidate(os.path.normpath(normalized))
        if raw_path.startswith("./") or raw_path.startswith(".\\"):
            add_candidate(os.path.abspath(os.path.normpath(normalized)))
        unified = raw_path.replace("\\", "/")
        marker = "data/artifacts/"
        lower_unified = unified.lower()
        pos = lower_unified.find(marker)
        if pos >= 0:
            suffix = unified[pos + len(marker):]
            if suffix:
                add_candidate(os.path.join(ARTIFACT_DIR, *[seg for seg in suffix.split("/") if seg]))

    if project_id and version is not None:
        version_dir = os.path.join(ARTIFACT_DIR, project_id, f"v{version}")
        if file_name:
            add_candidate(os.path.join(version_dir, file_name))
            add_candidate(os.path.join(version_dir, sanitize_filename(file_name)))
        if os.path.isdir(version_dir):
            try:
                for entry in os.listdir(version_dir):
                    add_candidate(os.path.join(version_dir, entry))
            except Exception:
                pass

    abs_root = os.path.abspath(ARTIFACT_DIR)
    for candidate in candidates:
        abs_candidate = os.path.abspath(candidate)
        if not abs_candidate.startswith(abs_root):
            continue
        if os.path.isfile(abs_candidate):
            return abs_candidate
    return ""


def _safe_remove_file(path: str, stop_at: str = "") -> None:
    target = os.path.abspath(str(path or "").strip())
    if not target or not os.path.exists(target) or not os.path.isfile(target):
        return
    try:
        os.remove(target)
    except Exception:
        return
    if stop_at:
        cleanup_empty_dirs(os.path.dirname(target), stop_at=stop_at)


def _cleanup_record_files(record: Dict[str, Any]) -> None:
    for item in record.get("evidence_relation", []):
        _safe_remove_file(str(item.get("file_path", "")), stop_at=EVIDENCE_DIR)
    artifact = record.get("artifact_info", {})
    _safe_remove_file(str(artifact.get("uploaded_file_path", "")), stop_at=ARTIFACT_DIR)


def _cleanup_report_files(project_id: str, version: Optional[int] = None) -> None:
    if not os.path.isdir(REPORT_DIR):
        return
    targets: List[str] = []
    if version is not None:
        targets.extend(
            [
                f"{project_id}_v{version}",
                f"project_export_{project_id}_v{version}.zip",
            ]
        )
    else:
        targets.extend(
            [
                f"{project_id}_v",
                f"project_export_{project_id}_v",
                f"trace_{project_id}_",
            ]
        )
    for name in os.listdir(REPORT_DIR):
        full = os.path.join(REPORT_DIR, name)
        matched = False
        for prefix in targets:
            if version is None:
                if name.startswith(prefix):
                    matched = True
                    break
            else:
                if name == prefix:
                    matched = True
                    break
        if not matched:
            continue
        try:
            if os.path.isdir(full):
                shutil.rmtree(full, ignore_errors=True)
            elif os.path.isfile(full):
                os.remove(full)
        except Exception:
            pass


def backup_all(force: bool = False) -> Dict[str, str]:
    with _BACKUP_IO_LOCK:
        ensure_storage()
        stamp = datetime.now(CN_TZ).strftime("%Y%m%d_%H%M%S")
        day = datetime.now(CN_TZ).strftime("%Y%m%d")
        suffix = stamp if force else day

        outputs: Dict[str, str] = {}
        sub_path = os.path.join(BACKUP_DIR, f"submissions_{suffix}.json")
        if force or not os.path.exists(sub_path):
            shutil.copy2(SUBMISSIONS_PATH, sub_path)
        outputs["submissions"] = sub_path
        db_path = os.path.join(BACKUP_DIR, f"submissions_{suffix}.db")
        if force or not os.path.exists(db_path):
            shutil.copy2(SUBMISSION_DB_PATH, db_path)
        outputs["submissions_db"] = db_path

        for label, src in [("evidence", EVIDENCE_DIR), ("kg_data", KG_DATA_DIR)]:
            zip_path = os.path.join(BACKUP_DIR, f"{label}_{suffix}.zip")
            if force or not os.path.exists(zip_path):
                with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zip_file:
                    if os.path.exists(src):
                        for root, _dirs, files in os.walk(src):
                            for name in files:
                                full = os.path.join(root, name)
                                arc = os.path.relpath(full, DATA_DIR)
                                zip_file.write(full, arcname=arc)
            outputs[label] = zip_path
        cleanup_old_backups()
        return outputs


def _run_auto_backup_job() -> None:
    with _BACKUP_STATE_LOCK:
        _BACKUP_STATE["scheduled"] = False
        _BACKUP_STATE["running"] = True
        _BACKUP_STATE["last_started_ts"] = time.time()
    try:
        backup_all(force=False)
        logger.info("Auto backup completed")
    except Exception as exc:
        logger.error("Auto backup failed", error=str(exc))
    finally:
        with _BACKUP_STATE_LOCK:
            _BACKUP_STATE["running"] = False
            _BACKUP_STATE["last_finished_ts"] = time.time()


def _schedule_auto_backup() -> None:
    current_ts = time.time()
    with _BACKUP_STATE_LOCK:
        if _BACKUP_STATE.get("scheduled") or _BACKUP_STATE.get("running"):
            return
        last_started_ts = float(_BACKUP_STATE.get("last_started_ts", 0.0) or 0.0)
        if last_started_ts > 0 and current_ts - last_started_ts < AUTO_BACKUP_MIN_INTERVAL_SECONDS:
            return
        _BACKUP_STATE["scheduled"] = True
    try:
        _BACKUP_EXECUTOR.submit(_run_auto_backup_job)
    except Exception:
        with _BACKUP_STATE_LOCK:
            _BACKUP_STATE["scheduled"] = False
        raise


def extract_file_text(filename: str, content: bytes) -> str:
    suffix = filename.split(".")[-1].lower()
    if suffix in {"txt", "md", "json", "csv"}:
        return content.decode("utf-8", errors="ignore")
    if suffix == "pdf" and fitz is not None:
        doc = fitz.open(stream=content, filetype="pdf")
        rows: List[str] = []
        for idx, page in enumerate(doc, start=1):
            text = re.sub(r"\s+\n", "\n", page.get_text("text") or "").strip()
            if not text:
                continue
            rows.append(f"[第{idx}页]\n{text}")
        return "\n\n".join(rows)
    if suffix == "docx":
        doc = Document(BytesIO(content))
        return "\n".join(item.text for item in doc.paragraphs)
    if suffix == "pptx":
        ppt = Presentation(BytesIO(content))
        rows = []
        for slide in ppt.slides:
            for shape in slide.shapes:
                if hasattr(shape, "text") and shape.text:
                    rows.append(shape.text)
        return "\n".join(rows)
    if suffix in {"xlsx", "xls"}:
        frame = pd.read_excel(BytesIO(content))
        return frame.to_csv(index=False)
    if suffix in {"png", "jpg", "jpeg"}:
        return f"[image:{filename}]"
    return ""


def extract_pdf_pages_text_by_path(file_path: str, pages: List[int]) -> str:
    if fitz is None:
        return ""
    path = str(file_path or "").strip()
    if not path or not os.path.exists(path):
        return ""
    try:
        doc = fitz.open(path)
    except Exception:
        return ""
    total = int(getattr(doc, "page_count", 0) or 0)
    if total <= 0:
        return ""
    rows: List[str] = []
    for page_no in sorted(set([int(p) for p in pages if int(p) > 0])):
        if page_no > total:
            continue
        text = re.sub(r"\s+\n", "\n", doc[page_no - 1].get_text("text") or "").strip()
        if not text:
            continue
        rows.append(f"[第{page_no}页]\n{text[:12000]}")
    return "\n\n".join(rows)


def parse_focus_pages(question: str) -> List[int]:
    text = str(question or "")
    pages = set()
    range_patterns = [
        r"第\s*(\d{1,4})\s*页?\s*[-~到至]\s*(\d{1,4})\s*页",
        r"(\d{1,4})\s*[-~到至]\s*(\d{1,4})\s*页",
        r"(?:page|pages)\s*(\d{1,4})\s*(?:-|~|to)\s*(\d{1,4})",
        r"(?<!\d)(\d{1,4})\s*[-~]+\s*(\d{1,4})(?!\d)",
    ]
    range_hits: List[Tuple[str, str]] = []
    for pattern in range_patterns:
        range_hits.extend(re.findall(pattern, text))
    for start, end in range_hits:
        try:
            s = int(start)
            e = int(end)
        except Exception:
            continue
        if s <= 0 or e <= 0:
            continue
        left = min(s, e)
        right = max(s, e)
        for p in range(left, min(right, left + 10) + 1):
            pages.add(p)
    for value in re.findall(r"第\s*(\d{1,4})\s*页", text):
        try:
            pages.add(int(value))
        except Exception:
            continue
    valid = [p for p in pages if 1 <= p <= 2000]
    return sorted(valid)[:12]


def build_hypergraph_info(issues: List[Dict[str, Any]]) -> Dict[str, Any]:
    nodes = set()
    rules = set()
    closure = []
    for issue in issues:
        rules.add(issue.get("rule_id"))
        info = issue.get("hypergraph_info", {})
        for node in info.get("abnormal_nodes", []):
            nodes.add(node)
        if info.get("closure"):
            closure = info["closure"]
    return {"hyperedge_build_status": "成功", "abnormal_nodes": sorted(nodes), "abnormal_rules": sorted(rules), "closure": closure}


def _clean_kg_case_label(raw_name: str) -> str:
    name = str(raw_name or "").strip()
    if not name:
        return ""
    name = name.replace("AwardCase::", "")
    name = name.replace("__", " / ")
    return name.strip()


def build_kg_relation_info(issues: List[Dict[str, Any]]) -> Dict[str, Any]:
    mistakes = []
    strategies = []
    related_cases: List[Dict[str, str]] = []
    seen_case_links = set()
    for issue in issues:
        rel = issue.get("kg_relation", {})
        if rel.get("common_mistake"):
            mistakes.append(rel["common_mistake"])
        if rel.get("fix_strategy"):
            strategies.append(rel["fix_strategy"])
        rule_id = str(issue.get("rule_id", "")).strip()
        if not rule_id:
            continue
        for row in query_client.query_relation(rule_id, None, "所有赛道") or []:
            if not isinstance(row, dict):
                continue
            target_type = str(row.get("target_type", "")).strip().lower()
            target = _clean_kg_case_label(row.get("target", ""))
            evidence = str(row.get("evidence", "")).strip()
            if target_type not in {"case", "project"} or not target:
                continue
            dedupe_key = (rule_id, target)
            if dedupe_key in seen_case_links:
                continue
            seen_case_links.add(dedupe_key)
            related_cases.append(
                {
                    "rule_id": rule_id,
                    "case_name": target,
                    "source_file": str(row.get("source_file", "")).strip(),
                    "evidence": evidence[:180],
                    "relation_type": str(row.get("relation_type", "")).strip() or "RELATED_TO",
                }
            )
    return {
        "common_mistake": sorted(set(mistakes)),
        "fix_strategy": sorted(set(strategies)),
        "related_cases": related_cases[:24],
    }


def dedupe_issues(issues: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    ordered = sorted(issues, key=lambda item: SEVERITY_RANK.get(str(item.get("severity", "中")), 9))
    seen = set()
    result: List[Dict[str, Any]] = []
    for item in ordered:
        rule_id = str(item.get("rule_id", "")).strip()
        if rule_id:
            if rule_id in seen:
                continue
            seen.add(rule_id)
        result.append(item)
    return result


def build_text_digest(text: str) -> Dict[str, Any]:
    raw = str(text or "")
    lines = [re.sub(r"\s+", " ", row).strip() for row in raw.splitlines()]
    lines = [row for row in lines if row]
    headings = [
        row for row in lines
        if len(row) <= 36 and re.search(r"^([一二三四五六七八九十0-9]+[、.）)]|第[一二三四五六七八九十0-9]+[章节部分]|[A-Z][.、)])", row)
    ][:12]
    if not headings:
        headings = [row for row in lines if len(row) <= 24][:8]

    buckets = {
        "问题与场景": ["痛点", "场景", "需求", "用户", "问题"],
        "方案与价值": ["方案", "产品", "功能", "价值主张", "创新"],
        "市场与竞品": ["市场", "TAM", "SAM", "SOM", "竞品", "替代品"],
        "商业与财务": ["收入", "成本", "盈利", "定价", "毛利", "回本", "现金流"],
        "验证与证据": ["访谈", "问卷", "样本", "实验", "A/B", "指标", "数据来源", "调研"],
        "执行与里程碑": ["团队", "资源", "里程碑", "计划", "落地", "合规"]
    }
    section_samples: Dict[str, List[str]] = {key: [] for key in buckets.keys()}
    for row in lines:
        for key, keywords in buckets.items():
            if any(token.lower() in row.lower() for token in keywords):
                if len(section_samples[key]) < 5:
                    section_samples[key].append(row)
                break
    section_samples = {key: value for key, value in section_samples.items() if value}

    return {
        "char_count": len(raw),
        "line_count": len(lines),
        "heading_count": len(headings),
        "headings": headings,
        "section_samples": section_samples,
        "cleaned_preview": "\n".join(lines[:120]),
        "first_lines": lines[:20]
    }


def _build_llm_text_context(text: str, digest: Dict[str, Any], max_chars: int) -> str:
    content = str(text or "")
    if not content:
        return ""
    if len(content) <= max_chars:
        return content

    lines = [re.sub(r"\s+", " ", row).strip() for row in content.splitlines() if row.strip()]
    key_line_candidates: List[str] = []
    seen = set()
    for row in lines:
        normalized = _normalize_for_compare(row)
        if not normalized or normalized in seen:
            continue
        if len(row) < 12:
            continue
        if any(_keyword_in_line(row, token) for token in ANALYSIS_CONTEXT_KEYWORDS):
            key_line_candidates.append(row[:180])
            seen.add(normalized)
        if len(key_line_candidates) >= 80:
            break
    if len(key_line_candidates) < 80:
        for row in lines:
            normalized = _normalize_for_compare(row)
            if not normalized or normalized in seen:
                continue
            if len(row) < 12:
                continue
            if not any(ch.isdigit() for ch in row):
                continue
            key_line_candidates.append(row[:180])
            seen.add(normalized)
            if len(key_line_candidates) >= 80:
                break
    if len(key_line_candidates) < 80:
        for row in lines:
            normalized = _normalize_for_compare(row)
            if not normalized or normalized in seen:
                continue
            if len(row) < 20:
                continue
            key_line_candidates.append(row[:180])
            seen.add(normalized)
            if len(key_line_candidates) >= 80:
                break

    heading_rows = [str(item).strip() for item in digest.get("headings", []) if str(item).strip()]
    heading_rows = heading_rows[:15]

    section_rows: List[str] = []
    section_samples = digest.get("section_samples", {}) if isinstance(digest, dict) else {}
    if isinstance(section_samples, dict):
        for value in section_samples.values():
            if not isinstance(value, list):
                continue
            for row in value:
                text_row = str(row).strip()
                if text_row:
                    section_rows.append(text_row[:180])
    section_rows = section_rows[:40]

    # 增加更多窗口，分布在整个文档中
    windows: List[str] = []
    window_count = 24
    window_size = max(1000, min(6000, max_chars // (window_count + 2)))
    
    # 更加均匀地从文档中采样，确保包含所有页
    if len(content) > window_size:
        # 添加更多窗口，并重点标记页码
        for idx in range(window_count):
            start = int((idx / max(1, window_count - 1)) * (len(content) - window_size))
            end = min(len(content), start + window_size)
            # 尝试在窗口前添加一段页码标记提示
            win = content[start:end]
            win_labeled = f"[文档位置采样 {idx+1}/{window_count}, 约从字符 {start} 开始]\n" + win
            windows.append(win_labeled)
    else:
        windows.append(content)

    head = content[: max(2000, min(8000, max_chars // 6))]
    tail = content[-max(2000, min(8000, max_chars // 6)):]
    key_lines_text = "\n".join(key_line_candidates[:70])
    heading_text = "\n".join(heading_rows)
    section_text = "\n".join(section_rows)
    window_text = "\n\n".join(windows[:window_count])
    packed = "\n\n".join(
        [
            "[全文头部]\n" + head,
            "[章节标题]\n" + heading_text,
            "[关键片段抽样]\n" + section_text,
            "[关键词证据抽样]\n" + key_lines_text,
            "[全篇分段窗口]\n" + window_text,
            "[全文尾部]\n" + tail,
        ]
    )
    if len(packed) <= max_chars:
        return packed
    return packed[:max_chars]


def _ensure_paragraph_punctuation(value: str) -> str:
    clean = re.sub(r"\s+", " ", str(value or "")).strip()
    if not clean:
        return ""
    if clean.endswith(("。", "！", "？", ".", "…")):
        return clean
    return clean + "。"


def _normalize_dimension_reason_paragraph(reason: str) -> str:
    clean = re.sub(r"\s+", " ", str(reason or "")).strip()
    if not clean:
        return ""
    clean = re.sub(r"证据[:：][\s\S]*$", "", clean).strip()
    clean = re.sub(r"原文定位[:：][\s\S]*$", "", clean).strip()
    clean = re.sub(r"^(当前得分|该维度当前)\s*[\d\.]+/10[；，。:\s]*", "", clean)
    clean = clean.replace("；", "。")
    clean = re.sub(r"。{2,}", "。", clean).strip("；，。 ")
    return _ensure_paragraph_punctuation(clean)


def _clean_dimension_trace_hint(rows: List[str]) -> str:
    for row in rows if isinstance(rows, list) else []:
        text_row = str(row or "").strip()
        if not text_row:
            continue
        if re.match(r"^(原文定位|附件校验)[:：]", text_row):
            continue
        return text_row
    return ""


def _dimension_issue_hint(dimension_name: str, issues: List[Dict[str, Any]]) -> str:
    related: List[str] = []
    for issue in issues if isinstance(issues, list) else []:
        if not isinstance(issue, dict):
            continue
        rule_id = str(issue.get("rule_id", "")).strip()
        if dimension_name not in rubric_scoring_module.RULE_DIMENSION_MAP.get(rule_id, []):
            continue
        issue_name = str(issue.get("name", "")).strip()
        if issue_name:
            related.append(issue_name)
    seen = []
    for item in related:
        if item not in seen:
            seen.append(item)
    return "、".join(seen[:2])


def _compose_dimension_reason_paragraph(
    *,
    name: str,
    score: float,
    base_score: float,
    evidence_score: float,
    matched_keywords: List[str],
    missing_evidence: List[str],
    evidence_trace: List[str],
    risk_hits: List[str],
    quote: str = "",
    related_issue_hint: str = "",
) -> str:
    matched_text = "、".join([str(item).strip() for item in matched_keywords if str(item).strip()][:3])
    missing_text = "、".join([str(item).strip() for item in missing_evidence if str(item).strip()][:2])
    risk_text = "、".join([str(item).strip() for item in risk_hits if str(item).strip()][:2])
    trace_hint = _clean_dimension_trace_hint(evidence_trace)
    score_gap = round(base_score - evidence_score, 2)

    if score >= 7.2:
        opening = f"就{name}这个维度而言，当前拿到 {score:.2f}/10，说明核心判断基本成立。"
    elif score >= 6.0:
        opening = f"就{name}这个维度而言，当前得分为 {score:.2f}/10，说明文本已经给出了一定论证基础，但说服力还不够稳定。"
    elif score >= 5.0:
        opening = f"就{name}这个维度而言，当前只有 {score:.2f}/10，说明项目写到了相关内容，但论证仍停留在初步成立的水平。"
    else:
        opening = f"就{name}这个维度而言，当前得分只有 {score:.2f}/10，说明这部分内容虽然出现了，但还不足以支撑评审形成明确认可。"

    if quote:
        evidence_sentence = f"从正文来看，项目写到“{quote}”，这说明材料里并不是完全没有相关内容。"
    elif matched_text:
        evidence_sentence = f"从当前文本中，至少能看到{matched_text}这些信息已经被写出来。"
    else:
        evidence_sentence = "从当前文本中，还很难找到能够直接支撑这一维度判断的稳定内容。"

    if missing_text and score_gap > 0.4:
        gap_sentence = f"真正把分数压下来的，不是有没有提到这个话题，而是{missing_text}这类可复核证据没有补齐，导致证据得分明显低于基础判断。"
    elif missing_text:
        gap_sentence = f"当前短板主要在于{missing_text}这部分仍然不足，所以论证还停留在“有表述、但不够扎实”的状态。"
    else:
        gap_sentence = "当前短板主要在于论证深度和证据闭环还不够完整，因此系统不会给到更高分。"

    if related_issue_hint:
        risk_sentence = f"同时，这一维度还受到{related_issue_hint}等问题牵连，说明它不是单点薄弱，而是和整份 BP 的逻辑闭环相关。"
    elif risk_text:
        risk_sentence = f"另外，文本里还出现了{risk_text}这类高风险表述，这会进一步削弱评审对这一维度的信任。"
    elif trace_hint:
        risk_sentence = f"结合现有材料中的“{trace_hint}”，可以看出问题更像是论证链不完整，而不是完全没有内容。"
    else:
        risk_sentence = "因此评审更可能认为这部分目前是“方向对了，但证据和推理还没站稳”。"

    closing = "如果下一版想把这一维度继续抬高，关键不是再换一种说法，而是围绕正文里已经出现的事实，把样本、数据来源、页码和结论之间的对应关系补完整。"
    return _normalize_dimension_reason_paragraph(" ".join([opening, evidence_sentence, gap_sentence, risk_sentence, closing]))


def _strip_quote_page_prefix(value: str) -> str:
    clean = re.sub(r"\s+", " ", str(value or "")).strip()
    return re.sub(r"^\[[^\]]+\]\s*", "", clean).strip()


def _build_dimension_score_basis(
    *,
    name: str,
    score_10: float,
    base_score: float,
    evidence_score: float,
    matched_keywords: List[str],
    missing_evidence: List[str],
    quote: str,
    issue_hint: str,
    fix_24h: str,
    fix_72h: str,
) -> Dict[str, str]:
    matched_text = "、".join([str(item).strip() for item in matched_keywords if str(item).strip()][:3])
    missing_text = "、".join([str(item).strip() for item in missing_evidence if str(item).strip()][:3])
    quote_text = _strip_quote_page_prefix(quote)
    quote_page = _extract_page_label_from_text(quote)

    observed = ""
    if quote_text and matched_text:
        observed = f"正文已出现“{quote_text}”，同时还能看到{matched_text}等内容。"
    elif quote_text:
        observed = f"正文已出现“{quote_text}”这类直接表述。"
    elif matched_text:
        observed = f"正文已经写到{matched_text}等相关内容。"
    else:
        observed = f"{name}这一维度在正文中的直接支撑仍然偏弱。"

    deduction = ""
    if missing_text and issue_hint:
        deduction = f"当前主要扣分不在“是否提到”，而在于{missing_text}仍未补齐，并且还受{issue_hint}牵连，所以只能停留在初步成立。"
    elif missing_text:
        deduction = f"当前主要扣分点是{missing_text}仍未补齐，导致内容还没有形成可复核闭环。"
    elif issue_hint:
        deduction = f"当前主要扣分来自{issue_hint}牵连，说明它和整份材料的逻辑闭环一起受影响。"
    else:
        deduction = "当前主要扣分来自证据链和论证闭环还不够稳定。"

    improvement = fix_24h or fix_72h or "围绕正文已写出的事实补齐样本、数据来源、页码与附件。"
    return {
        "score_logic": f"当前 {score_10:.2f}/10；基础表现 {base_score:.2f}；证据完备度 {evidence_score:.2f}。",
        "observed": observed,
        "deduction": deduction,
        "quote": quote,
        "quote_body": quote_text,
        "quote_page": quote_page,
        "improvement": improvement,
    }


def _is_generic_dimension_reason(reason: str) -> bool:
    clean = str(reason or "").strip()
    if len(clean) < 45:
        return True
    generic_patterns = [
        r"该维度当前.*已有支撑.*主要待补",
        r"这一维度并非完全缺失",
        r"建议补充证据后重评",
        r"说服力才会明显提升$",
    ]
    hits = sum(1 for pattern in generic_patterns if re.search(pattern, clean))
    return hits >= 2


def get_analysis_text(text: str) -> Tuple[str, Dict[str, Any]]:
    content = str(text or "")
    digest = build_text_digest(content)
    if not content:
        return "", digest
    max_chars_raw = str(os.getenv("ANALYSIS_TEXT_MAX_CHARS", "60000")).strip()
    try:
        max_chars = int(max_chars_raw)
    except Exception:
        max_chars = 60000
    max_chars = max(12000, min(max_chars, 160000))
    compact = _build_llm_text_context(content, digest, max_chars)
    return compact, digest


def _env_int(name: str, default: int, min_value: int, max_value: int) -> int:
    raw = str(os.getenv(name, str(default))).strip()
    try:
        value = int(raw)
    except Exception:
        value = default
    return max(min_value, min(value, max_value))


def _normalize_for_compare(text: str) -> str:
    lowered = re.sub(r"\s+", "", str(text or "").lower())
    return re.sub(r"[^\w\u4e00-\u9fff]", "", lowered)


def _keyword_in_line(line: str, keyword: str) -> bool:
    row = str(line or "")
    token = str(keyword or "").strip()
    if not token:
        return False
    lower_row = row.lower()
    lower_token = token.lower()
    if re.fullmatch(r"[a-z0-9_]+", lower_token):
        return re.search(rf"\b{re.escape(lower_token)}\b", lower_row) is not None
    return lower_token in lower_row


def _quote_exists_in_text(quote: str, text: str) -> bool:
    normalized_quote = _normalize_for_compare(quote)
    if len(normalized_quote) < 6:
        return False
    normalized_text = _normalize_for_compare(text)
    if not normalized_text:
        return False
    return normalized_quote in normalized_text


def _extract_focus_keywords(*parts: str, limit: int = 16) -> List[str]:
    tokens: List[str] = []
    seen = set()
    for part in parts:
        text = str(part or "")
        if not text:
            continue
        for token in re.findall(r"[A-Za-z]{3,}|[\u4e00-\u9fff]{2,8}", text):
            clean = token.strip()
            if not clean:
                continue
            lowered = clean.lower()
            if lowered in seen:
                continue
            if clean in {"当前", "问题", "原因", "建议", "内容", "分析结果", "一致性", "规则"}:
                continue
            tokens.append(clean)
            seen.add(lowered)
            if len(tokens) >= limit:
                return tokens
    return tokens


def _collect_quote_candidates_with_page(text: str) -> List[Dict[str, str]]:
    current_page = ""
    rows: List[Dict[str, str]] = []
    for idx, raw in enumerate(str(text or "").splitlines()):
        line = raw.strip()
        if not line:
            continue
        page_match = re.match(r"^\[第(\d{1,4})页\]$", line)
        if page_match:
            current_page = f"第{page_match.group(1)}页"
            continue
        if len(line) < 8:
            continue
        normalized = _normalize_for_compare(line)
        if len(normalized) < 8:
            continue
        if normalized.isdigit():
            continue
        rows.append({"page": current_page, "text": line, "index": str(idx)})
    return rows


def _extract_page_label_from_text(text: str) -> str:
    match = re.search(r"第\s*(\d{1,4})\s*页", str(text or ""))
    if not match:
        return ""
    return f"第{match.group(1)}页"


def _locate_quote_page_label(text: str, quote: str) -> str:
    direct = _extract_page_label_from_text(quote)
    if direct:
        return direct
    quote_norm = _normalize_for_compare(quote)
    if len(quote_norm) < 6:
        return ""
    for row in _collect_quote_candidates_with_page(text):
        page = str(row.get("page", "")).strip()
        if not page:
            continue
        line_norm = _normalize_for_compare(str(row.get("text", "")))
        if not line_norm:
            continue
        if quote_norm in line_norm or line_norm in quote_norm:
            return page
    return ""


def _ensure_page_labeled_quote(text: str, quote: str, fallback_keywords: List[str], used_quotes: List[str], max_len: int = 120) -> Tuple[str, str]:
    value = re.sub(r"\s+", " ", str(quote or "")).strip()
    if value and not _quote_exists_in_text(value, text):
        value = ""
    if not value:
        value = _pick_quote_by_keywords(text=text, keywords=fallback_keywords, used_quotes=used_quotes, max_len=max_len)
    page = _locate_quote_page_label(text, value)
    if not value:
        return "", "未定位"
    if page and not re.search(r"^\[\s*第\d+页\s*\]", value):
        value = f"[{page}] {value}"
    if not page:
        page = "未定位"
    return value[:max_len], page


def _pick_quote_by_keywords(text: str, keywords: List[str], used_quotes: List[str], max_len: int = 110) -> str:
    candidates = _collect_quote_candidates_with_page(text)
    used_norm = [_normalize_for_compare(item) for item in used_quotes if item]
    keywords = [str(item).strip() for item in keywords if str(item).strip()]
    for row in candidates:
        line = row["text"]
        if keywords and not any(_keyword_in_line(line, token) for token in keywords):
            continue
        norm = _normalize_for_compare(line)
        if not norm:
            continue
        if any(norm in old or old in norm for old in used_norm):
            continue
        quote = f"[{row['page']}] {line}" if row["page"] else line
        return quote[:max_len]
    for row in candidates:
        line = row["text"]
        norm = _normalize_for_compare(line)
        if not norm:
            continue
        if any(norm in old or old in norm for old in used_norm):
            continue
        quote = f"[{row['page']}] {line}" if row["page"] else line
        return quote[:max_len]
    return ""


def _build_dimension_keyword_map() -> Dict[str, List[str]]:
    mapping: Dict[str, List[str]] = {}
    for dim in scorer.rubric.get("dimensions", []):
        name = str(dim.get("name", "")).strip()
        if not name:
            continue
        rows = [str(item).strip() for item in dim.get("evidence_keywords", []) if str(item).strip()]
        mapping[name] = rows[:12]
    return mapping


def _label_to_page(label: str) -> str:
    match = re.search(r"\[第(\d{1,4})页\]", str(label or ""))
    return f"第{match.group(1)}页" if match else ""


def _pick_semantic_quote(
    text: str,
    query: str,
    extra_keywords: List[str],
    used_quotes: List[str],
    max_len: int = 120,
) -> str:
    hits = search_project_semantic(
        text,
        query,
        extra_keywords=extra_keywords,
        top_k=5,
    )
    used_norm = [_normalize_for_compare(item) for item in used_quotes if item]
    for row in hits:
        snippet = re.sub(r"\s+", " ", str(row.get("text", "")).strip())
        if len(snippet) < 10:
            continue
        snippet = snippet[: max_len - 12].strip()
        norm = _normalize_for_compare(snippet)
        if not norm:
            continue
        if any(norm in old or old in norm for old in used_norm):
            continue
        page = _label_to_page(str(row.get("label", "")).strip())
        return f"[{page}] {snippet}" if page else snippet
    return ""


def _build_semantic_analysis_context(
    analysis_text: str,
    query: str,
    extra_keywords: List[str],
    fallback_context: str,
    *,
    top_k: int = 6,
    max_chars: int = 2600,
) -> str:
    hits = search_project_semantic(
        analysis_text,
        query,
        extra_keywords=extra_keywords,
        top_k=top_k,
    )
    if not hits:
        return fallback_context
    rows: List[str] = []
    total = 0
    for item in hits:
        label = str(item.get("label", "")).strip() or "片段"
        snippet = re.sub(r"\s+", " ", str(item.get("text", "")).strip())
        if not snippet:
            continue
        block = f"{label}\n{snippet[:520]}"
        if total + len(block) > max_chars and rows:
            break
        rows.append(block)
        total += len(block)
    return "\n\n".join(rows) if rows else fallback_context


def _detail_related_issue_names(detail: Dict[str, Any], issues: List[Dict[str, Any]]) -> List[str]:
    name = str(detail.get("name", "")).strip()
    matched = [str(item).strip() for item in detail.get("matched_keywords", []) if str(item).strip()]
    rows: List[str] = []
    for issue in issues[:8]:
        if not isinstance(issue, dict):
            continue
        issue_name = str(issue.get("name", "")).strip()
        issue_reason = str(issue.get("reason", "") or issue.get("description", "")).strip()
        target = f"{issue_name} {issue_reason}"
        if not target.strip():
            continue
        if name and name in target:
            rows.append(issue_name or issue_reason)
            continue
        if matched and any(token and token in target for token in matched[:3]):
            rows.append(issue_name or issue_reason)
    deduped: List[str] = []
    for row in rows:
        if row and row not in deduped:
            deduped.append(row)
    return deduped[:2]


def enrich_dimension_details_for_display(
    *,
    analysis_text: str,
    score_snapshot: Dict[str, Any],
    issues: List[Dict[str, Any]],
    source_text: Optional[str] = None,
) -> Dict[str, Any]:
    if not isinstance(score_snapshot, dict):
        return score_snapshot
    details = score_snapshot.get("dimension_details", [])
    if not isinstance(details, list):
        return score_snapshot
    dim_keyword_map = _build_dimension_keyword_map()
    used_quotes: List[str] = []
    retrieval_text = str(source_text or analysis_text or "").strip()
    for detail in details:
        if not isinstance(detail, dict):
            continue
        name = str(detail.get("name", "")).strip()
        if not name:
            continue
        score_10 = float(detail.get("score", 0.0) or 0.0)
        score_5 = float(detail.get("estimated_score_5", detail.get("estimated_score", score_10 / 2.0)) or 0.0)
        base_value = float(detail.get("base_score", 0.0) or 0.0)
        evidence_value = float(detail.get("evidence_score", 0.0) or 0.0)
        missing = [str(item).strip() for item in detail.get("missing_evidence", []) if str(item).strip()]
        trace = [str(item).strip() for item in detail.get("evidence_trace", []) if str(item).strip()]
        matched = [str(item).strip() for item in detail.get("matched_keywords", []) if str(item).strip()]
        related_issue_names = _detail_related_issue_names(detail, issues)
        semantic_query = " ".join([name] + missing[:2] + matched[:2] + related_issue_names[:1]).strip()
        quote = _pick_semantic_quote(
            text=retrieval_text,
            query=semantic_query or name,
            extra_keywords=dim_keyword_map.get(name, []) + matched[:4] + missing[:2],
            used_quotes=used_quotes,
            max_len=140,
        )
        if quote:
            used_quotes.append(quote)
        short_quote = quote or ""
        quote_text = short_quote if short_quote else "未定位到稳定原文片段"
        issue_hint = "、".join(related_issue_names[:2]) if related_issue_names else "当前主要表现为该维度证据不足"
        missing_display = missing[:3]
        if not missing_display and short_quote:
            missing_display.append("需要补充能支撑该维度结论的原始证据")
        evidence_display = []
        if short_quote:
            evidence_display.append(f"原文定位：{quote_text}")
        for item in trace[:2]:
            if item not in evidence_display:
                evidence_display.append(item)
        if issue_hint:
            evidence_display.append(f"关联问题：{issue_hint}")
        fix_24h = str(detail.get("fix_24h", "")).strip()
        fix_72h = str(detail.get("fix_72h", "")).strip()
        if short_quote:
            fix_24h = (
                f"{fix_24h} 请直接围绕“{quote_text}”这条原文补1条可复核证据，形成“结论-数据-来源-页码”闭环。"
                if fix_24h else
                f"围绕“{quote_text}”先补1条可复核证据，今天内形成“结论-数据-来源-页码”闭环。"
            )
            fix_72h = (
                f"{fix_72h} 同时补齐与“{quote_text}”相关的附件、计算表和修订说明。"
                if fix_72h else
                f"补齐与“{quote_text}”相关的附件、计算表和修订说明，再做一次复评。"
            )
        llm_reason = _normalize_dimension_reason_paragraph(detail.get("llm_reason", ""))
        if llm_reason:
            rationale = f"当前得分为 {score_10:.2f}/10（折算 {score_5:.2f}/5）。{llm_reason}"
        else:
            matched_hint = "、".join(matched[:3]) if matched else "正文命中较弱"
            missing_hint = "、".join((missing_display or missing[:3])[:2]) if (missing_display or missing[:3]) else "关键证据仍不充分"
            rationale = (
                f"当前得分为 {score_10:.2f}/10（折算 {score_5:.2f}/5）。"
                f"从现有文本来看，这一维度已经体现出{matched_hint}等内容，但整体论证仍不够完整。"
                f"当前最需要继续补强的是{missing_hint}，否则评审时很难把这部分内容认定为稳定成立。"
            )
        rationale = _ensure_paragraph_punctuation(rationale)
        detail["display_score_10"] = round(score_10, 2)
        detail["display_score_5"] = round(score_5, 2)
        detail["display_missing_evidence"] = missing_display or missing[:3]
        detail["display_evidence_trace"] = evidence_display or trace[:3]
        detail["display_fix_24h"] = fix_24h
        detail["display_fix_72h"] = fix_72h
        detail["display_rationale"] = rationale
        detail["evidence_anchor_quote"] = quote_text if short_quote else ""
        detail["display_score_basis"] = _build_dimension_score_basis(
            name=name,
            score_10=score_10,
            base_score=base_value,
            evidence_score=evidence_value,
            matched_keywords=matched,
            missing_evidence=missing_display or missing[:3],
            quote=short_quote,
            issue_hint=issue_hint,
            fix_24h=fix_24h,
            fix_72h=fix_72h,
        )
        breakdown = detail.get("score_breakdown", {}) if isinstance(detail.get("score_breakdown", {}), dict) else {}
        if breakdown:
            floor = float(breakdown.get("score_floor", 0.0) or 0.0)
            delta = float(breakdown.get("score_delta", 0.0) or 0.0)
            evidence_component = float(breakdown.get("weighted_evidence_component", 0.0) or 0.0)
            penalty_total = float(breakdown.get("missing_required_penalty", 0.0) or 0.0) + float(breakdown.get("issue_penalty", 0.0) or 0.0)
            structure_bonus = float(breakdown.get("structural_completeness_bonus", 0.0) or 0.0)
            if structure_bonus > 0:
                detail["display_score_breakdown"] = f"底分 {floor:.2f}/10；结构保底 +{structure_bonus:.2f}；模型微调 {delta:+.2f}；证据项 {evidence_component:.2f}；扣分 {penalty_total:.2f}"
            else:
                detail["display_score_breakdown"] = f"底分 {floor:.2f}/10；模型微调 {delta:+.2f}；证据项 {evidence_component:.2f}；扣分 {penalty_total:.2f}"
    return score_snapshot


def build_dimension_reasoning(
    analysis_text: str,
    issues: List[Dict[str, Any]],
    score_snapshot: Dict[str, Any],
    text_digest: Optional[Dict[str, Any]] = None,
    source_text: Optional[str] = None,
) -> Tuple[Dict[str, str], str]:
    details = score_snapshot.get("dimension_details", []) if isinstance(score_snapshot, dict) else []
    if not isinstance(details, list) or not details:
        return {}, "dimension_details为空"

    dimensions: List[Dict[str, Any]] = []
    dim_keyword_map = _build_dimension_keyword_map()
    fallback_map: Dict[str, str] = {}
    fallback_quote_map: Dict[str, str] = {}
    used_fallback_quotes: List[str] = []
    retrieval_text = str(source_text or analysis_text or "").strip()
    top_issue_rows = dedupe_issues(issues)[:6]
    for row in details:
        if not isinstance(row, dict):
            continue
        name = str(row.get("name", "")).strip()
        if not name:
            continue
        score = float(row.get("score", 0.0) or 0.0)
        base_score = float(row.get("base_score", 0.0) or 0.0)
        evidence_score = float(row.get("evidence_score", 0.0) or 0.0)
        matched_keywords = [str(item).strip() for item in row.get("matched_keywords", []) if str(item).strip()]
        risk_hits = [str(item).strip() for item in row.get("risk_hits", []) if str(item).strip()]
        missing_evidence = [str(item).strip() for item in row.get("missing_evidence", []) if str(item).strip()]
        evidence_trace = [str(item).strip() for item in row.get("evidence_trace", []) if str(item).strip()]
        dimensions.append(
            {
                "name": name,
                "score": round(score, 2),
                "base_score": round(base_score, 2),
                "evidence_score": round(evidence_score, 2),
                "matched_keywords": matched_keywords[:6],
                "risk_hits": risk_hits[:6],
                "missing_evidence": missing_evidence[:4],
                "evidence_trace": evidence_trace[:4],
            }
        )
        related_issue_terms: List[str] = []
        for issue in top_issue_rows:
            if not isinstance(issue, dict):
                continue
            issue_name = str(issue.get("name", "")).strip()
            issue_reason = str(issue.get("reason", "") or issue.get("description", "")).strip()
            if issue_name and any(token in issue_name for token in [name] + matched_keywords[:3]):
                related_issue_terms.extend([issue_name, issue_reason])
        semantic_query = " ".join([name] + matched_keywords[:3] + missing_evidence[:2] + related_issue_terms[:2]).strip()
        quote = _pick_semantic_quote(
            text=retrieval_text,
            query=semantic_query or name,
            extra_keywords=dim_keyword_map.get(name, []) + matched_keywords[:4] + missing_evidence[:2],
            used_quotes=used_fallback_quotes,
            max_len=120,
        )
        if not quote:
            quote = _pick_quote_by_keywords(
                text=retrieval_text,
                keywords=dim_keyword_map.get(name, []) + matched_keywords[:4],
                used_quotes=used_fallback_quotes,
                max_len=120,
            )
        if quote:
            fallback_quote_map[name] = quote
            used_fallback_quotes.append(quote)
        fallback_map[name] = _compose_dimension_reason_paragraph(
            name=name,
            score=score,
            base_score=base_score,
            evidence_score=evidence_score,
            matched_keywords=matched_keywords,
            missing_evidence=missing_evidence,
            evidence_trace=evidence_trace,
            risk_hits=risk_hits,
            quote=fallback_quote_map.get(name, ""),
            related_issue_hint=_dimension_issue_hint(name, top_issue_rows),
        )

    if not dimensions:
        return {}, "无可解释维度"

    issue_rows: List[Dict[str, Any]] = []
    for item in dedupe_issues(issues)[:8]:
        issue_rows.append(
            {
                "rule_id": str(item.get("rule_id", "")).strip(),
                "name": str(item.get("name", "")).strip(),
                "severity": str(item.get("severity", "")).strip(),
                "description": str(item.get("description", "")).strip(),
                "reason": str(item.get("reason", "")).strip(),
                "problem_quote": str(item.get("problem_quote", "")).strip(),
                "problem_anchor": str(item.get("problem_anchor", "")).strip(),
            }
        )

    digest_payload = {}
    if isinstance(text_digest, dict):
        digest_payload = {
            "headings": text_digest.get("headings", [])[:8],
            "section_samples": text_digest.get("section_samples", {}),
            "first_lines": text_digest.get("first_lines", [])[:12],
        }
    context_chars = _env_int("DIM_REASON_CONTEXT_CHARS", 22000, 6000, 90000)
    fallback_context = _build_llm_text_context(
        retrieval_text,
        text_digest if isinstance(text_digest, dict) and source_text is None else build_text_digest(retrieval_text),
        context_chars,
    )
    semantic_query_terms: List[str] = []
    for item in dimensions[:10]:
        semantic_query_terms.append(str(item.get("name", "")).strip())
        semantic_query_terms.extend([str(v).strip() for v in item.get("matched_keywords", [])[:2]])
    for item in issue_rows[:4]:
        semantic_query_terms.extend(
            [str(item.get("rule_id", "")).strip(), str(item.get("name", "")).strip(), str(item.get("reason", "")).strip()]
        )
    llm_context = _build_semantic_analysis_context(
        retrieval_text,
        query=" ".join([item for item in semantic_query_terms if item][:12]),
        extra_keywords=[item for item in semantic_query_terms if item][:18],
        fallback_context=fallback_context,
        top_k=6,
        max_chars=min(context_chars, 3000),
    )

    prompt = render_prompt(
        "dimension_reasoning_prompt.txt",
        dimensions_json=json.dumps(dimensions, ensure_ascii=False),
        issue_rows_json=json.dumps(issue_rows, ensure_ascii=False),
        digest_payload_json=json.dumps(digest_payload, ensure_ascii=False),
        llm_context=llm_context,
    )

    timeout = _env_int("DIM_REASON_TIMEOUT", 90, 20, 240)
    parsed, llm_error = deepseek_generate_json(prompt=prompt, timeout=timeout)
    if parsed is None:
        return fallback_map, llm_error

    rows = parsed.get("dimension_reasoning", [])
    if not isinstance(rows, list):
        return fallback_map, "dimension_reasoning不是数组"

    valid_names = {row["name"] for row in dimensions}
    result_map: Dict[str, str] = {}
    used_quotes: List[str] = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        name = str(row.get("name", "")).strip()
        if name not in valid_names or name in result_map:
            continue
        reason = str(row.get("reason", "")).strip()
        quote = str(row.get("evidence_quote", "")).strip()
        fallback_keywords = dim_keyword_map.get(name, []) + _extract_focus_keywords(reason, name)
        if not quote:
            semantic_quote = _pick_semantic_quote(
                text=retrieval_text,
                query=" ".join([name, reason][:2]),
                extra_keywords=fallback_keywords,
                used_quotes=used_quotes,
                max_len=120,
            )
            if semantic_quote:
                quote = semantic_quote
        quote, _page_label = _ensure_page_labeled_quote(
            text=retrieval_text,
            quote=quote,
            fallback_keywords=fallback_keywords,
            used_quotes=used_quotes,
            max_len=120,
        )
        quote_norm = _normalize_for_compare(quote)
        if quote and any(quote_norm and (quote_norm in _normalize_for_compare(old) or _normalize_for_compare(old) in quote_norm) for old in used_quotes):
            alt_quote, _alt_page = _ensure_page_labeled_quote(
                text=retrieval_text,
                quote="",
                fallback_keywords=fallback_keywords + [name],
                used_quotes=used_quotes,
                max_len=120,
            )
            if alt_quote:
                quote = alt_quote
        dim_info = next((item for item in dimensions if str(item.get("name", "")).strip() == name), {})
        fallback_reason = _compose_dimension_reason_paragraph(
            name=name,
            score=float(dim_info.get("score", 0.0) or 0.0),
            base_score=float(dim_info.get("base_score", 0.0) or 0.0),
            evidence_score=float(dim_info.get("evidence_score", 0.0) or 0.0),
            matched_keywords=[str(v).strip() for v in dim_info.get("matched_keywords", []) if str(v).strip()],
            missing_evidence=[str(v).strip() for v in dim_info.get("missing_evidence", []) if str(v).strip()],
            evidence_trace=[str(v).strip() for v in dim_info.get("evidence_trace", []) if str(v).strip()],
            risk_hits=[str(v).strip() for v in dim_info.get("risk_hits", []) if str(v).strip()],
            quote=quote or fallback_quote_map.get(name, ""),
            related_issue_hint=_dimension_issue_hint(name, issue_rows),
        )
        if quote:
            final_reason = _normalize_dimension_reason_paragraph(
                f"{reason} 例如，正文中可以定位到“{quote[:120]}”。"
            )
            used_quotes.append(quote)
        else:
            final_reason = _normalize_dimension_reason_paragraph(reason)
        if len(final_reason) < 12 or _is_generic_dimension_reason(final_reason):
            final_reason = fallback_reason
        result_map[name] = final_reason[:520]

    for name in valid_names:
        if name not in result_map:
            quote = fallback_quote_map.get(name, "")
            if quote:
                result_map[name] = _normalize_dimension_reason_paragraph(
                    f"{fallback_map.get(name, '该维度缺少稳定解释，建议补充证据后重评。')} 例如，正文中可以定位到“{quote}”。"
                )
            else:
                result_map[name] = _normalize_dimension_reason_paragraph(
                    fallback_map.get(name, "该维度缺少稳定解释，建议补充证据后重评。")
                )
    return result_map, ""


def retrieve_top_consistency_issues(
    analysis_text: str,
    issues: List[Dict[str, Any]],
    text_digest: Optional[Dict[str, Any]] = None,
    source_text: Optional[str] = None,
) -> Tuple[List[Dict[str, Any]], str]:
    candidates = dedupe_issues(issues)
    if not candidates:
        return [], ""

    rule_defs = checker.rule_defs if isinstance(checker.rule_defs, dict) else {}
    rule_catalog: List[Dict[str, str]] = []
    for rule_id in sorted(rule_defs.keys(), key=lambda rid: int(re.sub(r"[^0-9]", "", rid) or "0")):
        meta = rule_defs.get(rule_id, {})
        rule_catalog.append(
            {
                "rule_id": rule_id,
                "name": str(meta.get("name", rule_id)),
                "severity": str(meta.get("severity", "中")),
            }
        )

    candidate_briefs = []
    issue_map: Dict[str, Dict[str, Any]] = {}
    for item in candidates:
        rule_id = str(item.get("rule_id", "")).strip().upper()
        if not rule_id:
            continue
        issue_map[rule_id] = item
        candidate_briefs.append(
            {
                "rule_id": rule_id,
                "name": str(item.get("name", "")).strip(),
                "severity": str(item.get("severity", "")).strip(),
                "description": str(item.get("description", "")).strip(),
                "reason": str(item.get("reason", "")).strip(),
                "problem_quote": str(item.get("problem_quote", "")).strip(),
                "problem_anchor": str(item.get("problem_anchor", "")).strip(),
            }
        )

    digest_payload = {}
    if isinstance(text_digest, dict):
        digest_payload = {
            "headings": text_digest.get("headings", [])[:10],
            "section_samples": text_digest.get("section_samples", {}),
        }
    retrieval_text = str(source_text or analysis_text or "").strip()
    context_chars = _env_int("CONSISTENCY_TOPK_CONTEXT_CHARS", 26000, 8000, 100000)
    fallback_context = _build_llm_text_context(
        retrieval_text,
        text_digest if isinstance(text_digest, dict) and source_text is None else build_text_digest(retrieval_text),
        context_chars,
    )
    semantic_terms: List[str] = []
    for item in candidate_briefs[:6]:
        semantic_terms.extend(
            [
                str(item.get("rule_id", "")).strip(),
                str(item.get("name", "")).strip(),
                str(item.get("reason", "") or item.get("description", "")).strip(),
            ]
        )
    llm_context = _build_semantic_analysis_context(
        retrieval_text,
        query=" ".join([item for item in semantic_terms if item][:10]),
        extra_keywords=[item for item in semantic_terms if item][:16],
        fallback_context=fallback_context,
        top_k=6,
        max_chars=min(context_chars, 3200),
    )

    prompt = render_prompt(
        "consistency_top_issues_prompt.txt",
        rule_catalog_json=json.dumps(rule_catalog, ensure_ascii=False),
        candidate_briefs_json=json.dumps(candidate_briefs, ensure_ascii=False),
        digest_payload_json=json.dumps(digest_payload, ensure_ascii=False),
        llm_context=llm_context,
    )

    timeout = _env_int("CONSISTENCY_TOPK_TIMEOUT", 90, 20, 240)
    parsed, llm_error = deepseek_generate_json(prompt=prompt, timeout=timeout)
    if parsed is None:
        fallback = []
        used_fallback_quotes: List[str] = []
        for item in candidates[:3]:
            clone = dict(item)
            clone["llm_reason"] = str(item.get("reason", "")).strip() or str(item.get("description", "")).strip()
            fallback_keywords = [str(v).strip() for v in clone.get("hypergraph_info", {}).get("related_nodes", []) if str(v).strip()]
            fallback_keywords += _extract_focus_keywords(
                str(clone.get("name", "")),
                str(clone.get("description", "")),
                str(clone.get("reason", "")),
            )
            semantic_quote = _pick_semantic_quote(
                text=retrieval_text,
                query=" ".join(
                    [
                        str(clone.get("rule_id", "")).strip(),
                        str(clone.get("name", "")).strip(),
                        str(clone.get("reason", "") or clone.get("description", "")).strip(),
                    ]
                ),
                extra_keywords=fallback_keywords,
                used_quotes=used_fallback_quotes,
                max_len=120,
            )
            labeled_quote, page_label = _ensure_page_labeled_quote(
                text=retrieval_text,
                quote=semantic_quote or str(item.get("problem_quote", "")).strip(),
                fallback_keywords=fallback_keywords,
                used_quotes=used_fallback_quotes,
                max_len=120,
            )
            clone["llm_evidence_quote"] = labeled_quote
            clone["llm_evidence_page"] = page_label
            clone["llm_confidence"] = 0.0
            fallback.append(clone)
            if labeled_quote:
                used_fallback_quotes.append(labeled_quote)
        return fallback, llm_error

    rows = parsed.get("top_issues", [])
    if not isinstance(rows, list):
        rows = []

    selected: List[Dict[str, Any]] = []
    seen_rules = set()
    used_quotes: List[str] = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        rule_id = str(row.get("rule_id", "")).strip().upper()
        if not rule_id or rule_id in seen_rules or rule_id not in issue_map:
            continue
        reason = re.sub(r"\s+", " ", str(row.get("reason", "")).strip())
        quote = re.sub(r"\s+", " ", str(row.get("evidence_quote", "")).strip())
        if len(reason) < 12:
            continue
        if quote and len(quote) < 8:
            quote = ""
        try:
            confidence = float(row.get("confidence", 0.0))
        except Exception:
            confidence = 0.0
        confidence = max(0.0, min(confidence, 1.0))
        base = dict(issue_map[rule_id])
        base["llm_reason"] = reason[:280]
        fallback_keywords = [str(item).strip() for item in base.get("hypergraph_info", {}).get("related_nodes", []) if str(item).strip()]
        fallback_keywords += _extract_focus_keywords(
            str(base.get("name", "")),
            str(base.get("description", "")),
            str(base.get("reason", "")),
            reason,
        )
        if not quote:
            quote = _pick_semantic_quote(
                text=retrieval_text,
                query=" ".join([rule_id, reason]),
                extra_keywords=fallback_keywords,
                used_quotes=used_quotes,
                max_len=120,
            )
        quote, page_label = _ensure_page_labeled_quote(
            text=retrieval_text,
            quote=quote[:120] if quote else "",
            fallback_keywords=fallback_keywords,
            used_quotes=used_quotes,
            max_len=120,
        )
        base["llm_evidence_quote"] = quote
        base["llm_evidence_page"] = page_label
        base["llm_confidence"] = round(confidence, 3)
        selected.append(base)
        if quote:
            used_quotes.append(quote)
        seen_rules.add(rule_id)
        if len(selected) >= 3:
            break

    if not selected:
        for item in candidates[:3]:
            clone = dict(item)
            clone["llm_reason"] = str(item.get("reason", "")).strip() or str(item.get("description", "")).strip()
            fallback_keywords = [str(v).strip() for v in clone.get("hypergraph_info", {}).get("related_nodes", []) if str(v).strip()]
            fallback_keywords += _extract_focus_keywords(
                str(clone.get("name", "")),
                str(clone.get("description", "")),
                str(clone.get("reason", "")),
            )
            semantic_quote = _pick_semantic_quote(
                text=retrieval_text,
                query=" ".join(
                    [
                        str(clone.get("rule_id", "")).strip(),
                        str(clone.get("name", "")).strip(),
                        str(clone.get("reason", "") or clone.get("description", "")).strip(),
                    ]
                ),
                extra_keywords=fallback_keywords,
                used_quotes=used_quotes,
                max_len=120,
            )
            fallback_quote, page_label = _ensure_page_labeled_quote(
                text=retrieval_text,
                quote=semantic_quote or str(item.get("problem_quote", "")).strip(),
                fallback_keywords=fallback_keywords,
                used_quotes=used_quotes,
                max_len=120,
            )
            clone["llm_evidence_quote"] = fallback_quote
            clone["llm_evidence_page"] = page_label
            clone["llm_confidence"] = 0.0
            selected.append(clone)
            if clone["llm_evidence_quote"]:
                used_quotes.append(clone["llm_evidence_quote"])

    # 兜底去重：尽量避免Top问题证据重复
    deduped_selected: List[Dict[str, Any]] = []
    deduped_quotes: List[str] = []
    for item in selected:
        quote = str(item.get("llm_evidence_quote", "")).strip()
        norm = _normalize_for_compare(quote)
        page_label = str(item.get("llm_evidence_page", "")).strip()
        if quote and not _quote_exists_in_text(quote, retrieval_text):
            quote = ""
            item["llm_evidence_quote"] = ""
            page_label = "未定位"
            item["llm_evidence_page"] = page_label
            norm = ""
        if quote and any(norm and (norm in _normalize_for_compare(old) or _normalize_for_compare(old) in norm) for old in deduped_quotes):
            fallback_keywords = [str(v).strip() for v in item.get("hypergraph_info", {}).get("related_nodes", []) if str(v).strip()]
            fallback_keywords += _extract_focus_keywords(
                str(item.get("name", "")),
                str(item.get("description", "")),
                str(item.get("reason", "")),
                str(item.get("llm_reason", "")),
            )
            alt_quote, alt_page = _ensure_page_labeled_quote(
                text=retrieval_text,
                quote="",
                fallback_keywords=fallback_keywords,
                used_quotes=deduped_quotes,
                max_len=120,
            )
            if alt_quote:
                item["llm_evidence_quote"] = alt_quote
                item["llm_evidence_page"] = alt_page
                quote = alt_quote
                norm = _normalize_for_compare(quote)
                page_label = alt_page
        if not page_label:
            page_label = _locate_quote_page_label(retrieval_text, quote) or "未定位"
            item["llm_evidence_page"] = page_label
        deduped_selected.append(item)
        if quote and norm:
            deduped_quotes.append(quote)
    selected = deduped_selected
    return selected, ""


def infer_consistency_issues_from_rules(
    analysis_text: str,
    text_digest: Optional[Dict[str, Any]] = None,
    limit: int = 3,
    source_text: Optional[str] = None,
    project_type: str = "",
) -> Tuple[List[Dict[str, Any]], str]:
    rules = []
    applicable_rule_ids = set(get_applicable_rule_ids(project_type))
    for rule_id in sorted(checker.rule_defs.keys(), key=lambda rid: int(re.sub(r"[^0-9]", "", rid) or "0")):
        if rule_id not in applicable_rule_ids:
            continue
        meta = checker.rule_defs.get(rule_id, {})
        rules.append(
            {
                "rule_id": rule_id,
                "name": str(meta.get("name", rule_id)),
                "severity": str(meta.get("severity", "中")),
            }
        )

    digest_payload = {}
    if isinstance(text_digest, dict):
        digest_payload = {
            "headings": text_digest.get("headings", [])[:12],
            "section_samples": text_digest.get("section_samples", {}),
            "first_lines": text_digest.get("first_lines", [])[:15],
        }
    retrieval_text = str(source_text or analysis_text or "").strip()
    context_chars = _env_int("CONSISTENCY_TOPK_CONTEXT_CHARS", 26000, 8000, 100000)
    llm_context = _build_llm_text_context(
        retrieval_text,
        text_digest if isinstance(text_digest, dict) and source_text is None else build_text_digest(retrieval_text),
        context_chars,
    )

    prompt = render_prompt(
        "consistency_rule_locator_prompt.txt",
        project_type_label=_project_type_label(project_type) or "待确认",
        rules_json=json.dumps(rules, ensure_ascii=False),
        digest_payload_json=json.dumps(digest_payload, ensure_ascii=False),
        llm_context=llm_context,
    )
    timeout = _env_int("CONSISTENCY_TOPK_TIMEOUT", 90, 20, 240)
    parsed, llm_error = deepseek_generate_json(prompt=prompt, timeout=timeout)
    if parsed is None:
        return [], llm_error

    rows = parsed.get("top_rules", [])
    if not isinstance(rows, list):
        return [], "top_rules不是数组"

    issue_rows: List[Dict[str, Any]] = []
    seen = set()
    for row in rows:
        if not isinstance(row, dict):
            continue
        rule_id = str(row.get("rule_id", "")).strip().upper()
        if not rule_id or rule_id in seen or rule_id not in checker.rule_defs or rule_id not in applicable_rule_ids:
            continue
        reason = re.sub(r"\s+", " ", str(row.get("reason", "")).strip())
        quote = re.sub(r"\s+", " ", str(row.get("evidence_quote", "")).strip())
        if len(reason) < 10:
            continue
        if quote and len(quote) < 8:
            quote = ""
        if quote and not _quote_exists_in_text(quote, retrieval_text):
            quote = ""
        try:
            confidence = float(row.get("confidence", 0.0))
        except Exception:
            confidence = 0.0
        confidence = max(0.0, min(confidence, 1.0))
        rule_meta = checker.rule_defs.get(rule_id, {})
        if not quote:
            fallback_keywords = _extract_focus_keywords(str(rule_id), str(rule_meta.get("name", "")), reason)
            quote = _pick_quote_by_keywords(retrieval_text, fallback_keywords, [], max_len=120)
        page_label = _locate_quote_page_label(retrieval_text, quote) or "未定位"

        relation = query_client.query_common_mistake_and_fix(rule_id=rule_id) or {}
        issue_rows.append(
            {
                "rule_id": rule_id,
                "name": str(rule_meta.get("name", rule_id)),
                "severity": str(rule_meta.get("severity", "中")),
                "description": f"{str(rule_meta.get('name', rule_id))}：{reason[:36]}",
                "reason": reason[:280],
                "problem_quote": quote[:140],
                "llm_evidence_page": page_label,
                "problem_anchor": (quote[:180] or reason[:180]),
                "fix_direction": str(relation.get("fix_strategy", "")).strip(),
                "is_fallback": True,
                "llm_confidence": round(confidence, 3),
                "hypergraph_info": {
                    "hyperedge_type": RULE_TO_HYPEREDGE.get(rule_id, "项目落地闭环超边"),
                    "related_nodes": RULE_TO_NODES.get(rule_id, []),
                    "abnormal_nodes": [],
                    "closure": [],
                },
                "kg_relation": {
                    "common_mistake": str(relation.get("common_mistake", "")).strip(),
                    "fix_strategy": str(relation.get("fix_strategy", "")).strip(),
                },
            }
        )
        seen.add(rule_id)
        if len(issue_rows) >= max(1, min(limit, 5)):
            break
    return issue_rows, ""


def build_minimum_consistency_issue(text_digest: Optional[Dict[str, Any]] = None, reason: str = "") -> Dict[str, Any]:
    rule_meta = checker.rule_defs.get("H15", {"name": "评分项证据不足", "severity": "中高"})
    raw_reason = str(reason or "").strip()
    if (
        not raw_reason
        or "DeepSeek" in raw_reason
        or "JSON" in raw_reason
        or "attempt=" in raw_reason
        or "合法JSON对象" in raw_reason
    ):
        safe_reason = "一致性规则未形成稳定命中，已切换为最小兜底规则，建议优先补齐关键证据闭环。"
    else:
        safe_reason = raw_reason
    anchor = ""
    if isinstance(text_digest, dict):
        first_lines = text_digest.get("first_lines", [])
        if isinstance(first_lines, list) and first_lines:
            anchor = str(first_lines[0]).strip()
    if not anchor:
        anchor = "未识别到稳定证据链，建议补充可复核的原始数据与指标口径。"
    relation = query_client.query_common_mistake_and_fix(rule_id="H15") or {}
    return {
        "rule_id": "H15",
        "name": str(rule_meta.get("name", "评分项证据不足")),
        "severity": str(rule_meta.get("severity", "中高")),
        "description": "评分项证据不足：未形成稳定的一致性问题命中，已启用最小兜底规则。",
        "reason": safe_reason,
        "problem_quote": anchor[:140],
        "llm_evidence_page": _extract_page_label_from_text(anchor) or "未定位",
        "problem_anchor": anchor[:180],
        "fix_direction": str(relation.get("fix_strategy", "")).strip() or "按评分维度补齐证据包",
        "is_fallback": True,
        "hypergraph_info": {
            "hyperedge_type": RULE_TO_HYPEREDGE.get("H15", "项目落地闭环超边"),
            "related_nodes": RULE_TO_NODES.get("H15", ["调研数据", "数据指标"]),
            "abnormal_nodes": [],
            "closure": [],
        },
        "kg_relation": {
            "common_mistake": str(relation.get("common_mistake", "")).strip(),
            "fix_strategy": str(relation.get("fix_strategy", "")).strip(),
        },
    }


def recompute_record_analysis(
    record: Dict[str, Any],
    analysis_override_text: str = "",
    focus_pages: Optional[List[int]] = None,
) -> Dict[str, Any]:
    artifact = record.get("artifact_info", {})
    track = str(artifact.get("track", "所有赛道")).strip() or "所有赛道"
    project_type = _record_project_type(record)
    competition_template = normalize_competition_template(artifact.get("competition_template", "innovation_entrepreneurship"))
    base_text = str(artifact.get("file_content", "")).strip()
    source_text = str(analysis_override_text).strip() or base_text

    analysis_text, text_digest = get_analysis_text(source_text)
    issues = dedupe_issues(checker.check_consistency({"text": analysis_text, "track": track, "project_type": project_type}))
    infer_error = ""
    if not issues:
        inferred, infer_error = infer_consistency_issues_from_rules(
            analysis_text=analysis_text,
            text_digest=text_digest,
            limit=3,
            source_text=source_text,
            project_type=project_type,
        )
        issues = inferred
    if not issues:
        issues = [build_minimum_consistency_issue(text_digest=text_digest, reason=infer_error or "规则检索未返回命中")]
    top_issues, top_issue_llm_error = retrieve_top_consistency_issues(
        analysis_text=analysis_text,
        issues=issues,
        text_digest=text_digest,
        source_text=source_text,
    )
    focused_issues = top_issues if top_issues else issues[:3]
    fix_suggestions_detail = build_fix_suggestions_detail(focused_issues)
    score = scorer.score(
        text=analysis_text,
        issues=issues,
        evidence_relations=record.get("evidence_relation", []),
        competition_template_id=competition_template,
        project_type=project_type,
    )
    dimension_reasoning, dimension_reason_llm_error = build_dimension_reasoning(
        analysis_text=analysis_text,
        issues=issues,
        score_snapshot=score,
        text_digest=text_digest,
        source_text=source_text,
    )
    if dimension_reasoning:
        score["dimension_reasoning"] = dimension_reasoning
        for detail in score.get("dimension_details", []):
            if isinstance(detail, dict):
                detail["llm_reason"] = dimension_reasoning.get(str(detail.get("name", "")).strip(), "")
    score = enrich_dimension_details_for_display(
        analysis_text=analysis_text,
        score_snapshot=score,
        issues=issues,
        source_text=source_text,
    )
    ig_form = build_information_gain_form(
        source_text,
        issues=focused_issues,
        score_snapshot=score,
    )
    claim_verification_alerts = _build_claim_verification_alerts(source_text)
    next_step = generate_next_step_advice(
        artifact_content=source_text,
        issues=focused_issues,
        initial_score=score,
        fix_suggestions_detail=fix_suggestions_detail,
        text_digest=text_digest,
    )

    output = record.setdefault("system_output", {})
    output["consistency_issues"] = issues
    output["consistency_issues_top3"] = focused_issues
    output["consistency_top3_llm_error"] = top_issue_llm_error
    output["consistency_infer_llm_error"] = infer_error
    output["next_step_advice"] = str(next_step.get("content", "")).strip()
    output["coach_response"] = output["next_step_advice"]
    output["next_step_llm_error"] = str(next_step.get("llm_error", "")).strip()
    output["next_step_grounding"] = next_step.get("grounding", {}) if isinstance(next_step.get("grounding", {}), dict) else {}
    output["initial_score"] = score
    output["information_gain_form"] = ig_form
    output["claim_verification_alerts"] = claim_verification_alerts
    output["dimension_reasoning_llm_error"] = dimension_reason_llm_error
    output["fix_suggestions_detail"] = fix_suggestions_detail
    output["last_reanalysis"] = {
        "time": now_iso(),
        "focus_pages": focus_pages or [],
        "focus_enabled": bool(focus_pages),
    }

    record["hypergraph_info"] = build_hypergraph_info(issues)
    record["kg_relation_info"] = build_kg_relation_info(issues)
    ensure_metadata(record)
    return {
        "issues": issues,
        "top_issues": focused_issues,
        "score": score,
        "next_step_advice": output["next_step_advice"],
        "text_digest": text_digest,
    }


def build_hypergraph_view(text: str, issues: List[Dict[str, Any]], project_type: str = "") -> Dict[str, Any]:
    payload = checker.hypergraph.build_and_validate(text, project_type=project_type)
    nodes = payload.get("nodes", {}) if isinstance(payload, dict) else {}
    closure = payload.get("closure", []) if isinstance(payload, dict) else []
    normalized_project_type = _normalize_project_type(project_type)
    applicable_rule_ids = set(get_applicable_rule_ids(normalized_project_type))
    filtered_issues = [
        item
        for item in dedupe_issues(issues)
        if not str(item.get("rule_id", "")).strip() or str(item.get("rule_id", "")).strip() in applicable_rule_ids
    ]
    schema_by_edge = {schema.edge_type: schema for schema in get_applicable_hyperedge_schemas(normalized_project_type)}
    edge_centers = _lightweight_edge_centers(list(schema_by_edge.keys()))
    closure_map = {str(item.get("hyperedge_type", "")): item for item in closure if isinstance(item, dict)}
    allowed_edge_names = set(schema_by_edge.keys())
    triggered_rules_by_edge: Dict[str, List[str]] = {}

    abnormal_nodes = set()
    for issue in filtered_issues:
        info = issue.get("hypergraph_info", {}) if isinstance(issue, dict) else {}
        for node_name in info.get("related_nodes", []):
            abnormal_nodes.add(str(node_name).strip())
        edge_name = str(info.get("hyperedge_type", "")).strip()
        rule_id = str(issue.get("rule_id", "")).strip()
        if edge_name and rule_id and edge_name in allowed_edge_names:
            triggered_rules_by_edge.setdefault(edge_name, [])
            triggered_rules_by_edge[edge_name] = _ordered_unique(triggered_rules_by_edge[edge_name] + [rule_id])

    graph_nodes: List[Dict[str, Any]] = []
    graph_edges: List[Dict[str, Any]] = []
    seen_node_ids: Dict[str, Dict[str, Any]] = {}
    color_by_edge = {
        "商业模式闭环超边": "#1f77b4",
        "假设-验证闭环超边": "#2ca02c",
        "项目落地闭环超边": "#ff7f0e",
        "公益路径闭环超边": "#1d7874",
        "公益项目落地闭环超边": "#679436",
        "服务对象匹配超边": "#2b6cb0",
        "公益服务闭环超边": "#1d7874",
        "资源筹措超边": "#bc6c25",
        "社会价值评估超边": "#7c3aed",
    }

    for edge_type, schema in schema_by_edge.items():
        center = edge_centers.get(edge_type, {"x": 0.0, "y": 0.0})
        hub_id = f"edge::{edge_type}"
        closure_info = closure_map.get(edge_type, {})
        graph_nodes.append(
            {
                "id": hub_id,
                "label": edge_type,
                "kind": "hyperedge",
                "edge_type": edge_type,
                "x": center["x"],
                "y": center["y"],
                "color": color_by_edge.get(edge_type, "#7f7f7f"),
                "status": closure_info.get("status", "unknown"),
                "missing_nodes": closure_info.get("missing_nodes", [])
            }
        )
        total = max(1, len(schema.nodes))
        for idx, node_name in enumerate(schema.nodes):
            angle = (2 * 3.1415926 * idx) / total
            node_x = center["x"] + 1.8 * float(math.cos(angle))
            node_y = center["y"] + 1.2 * float(math.sin(angle))
            value = str(nodes.get(node_name, "")).strip()
            node_id = f"node::{node_name}"
            if node_id not in seen_node_ids:
                seen_node_ids[node_id] = {
                    "id": node_id,
                    "label": node_name if not value else f"{node_name}: {value[:36]}",
                    "node_name": node_name,
                    "value": value,
                    "kind": "node",
                    "x": node_x,
                    "y": node_y,
                    "status": "present" if value else "missing",
                    "abnormal": node_name in abnormal_nodes,
                    "edge_types": [edge_type]
                }
            else:
                seen_node_ids[node_id]["edge_types"].append(edge_type)
                if seen_node_ids[node_id].get("status") == "missing" and value:
                    seen_node_ids[node_id]["status"] = "present"
                    seen_node_ids[node_id]["value"] = value
                    seen_node_ids[node_id]["label"] = f"{node_name}: {value[:36]}"
            graph_edges.append(
                {
                    "source": hub_id,
                    "target": node_id,
                    "edge_type": edge_type,
                    "status": "present" if value else "missing"
                }
            )

    graph_nodes.extend(seen_node_ids.values())
    issue_links: List[Dict[str, Any]] = []
    for issue in filtered_issues:
        edge_name = str(issue.get("hypergraph_info", {}).get("hyperedge_type", "")).strip()
        if edge_name and allowed_edge_names and edge_name not in allowed_edge_names:
            continue
        issue_links.append(
            {
                "rule_id": issue.get("rule_id", ""),
                "name": issue.get("name", ""),
                "severity": issue.get("severity", "中"),
                "hyperedge_type": edge_name,
                "problem_anchor": issue.get("problem_anchor", ""),
                "is_fallback": bool(issue.get("is_fallback", False))
            }
        )

    explain_rows = [
        "方形节点表示超边（业务闭环）；圆形节点表示项目信息节点。",
        "红色节点表示该节点关联到当前命中的规则问题。",
        "灰色连线端点为缺失节点，说明该环节证据未抽取到。",
        "请优先修复高风险规则对应的缺失节点和证据项。"
    ]
    if normalized_project_type == "public_welfare":
        explain_rows.insert(0, "当前已按公益项目口径过滤掉纯商业盈利闭环相关超边，只保留公益执行、资源筹措与社会价值判断。")

    normalized_closure: List[Dict[str, Any]] = []
    for edge_type, schema in schema_by_edge.items():
        closure_info = closure_map.get(edge_type, {}) if isinstance(closure_map.get(edge_type, {}), dict) else {}
        triggered_rules = _ordered_unique(triggered_rules_by_edge.get(edge_type, []))
        applicable_rules = _ordered_unique([str(item).strip() for item in getattr(schema, "rules", []) if str(item).strip()])
        normalized_closure.append(
            {
                "hyperedge_type": edge_type,
                "status": str(closure_info.get("status", "unknown")).strip() or "unknown",
                "missing_nodes": [str(item).strip() for item in closure_info.get("missing_nodes", []) if str(item).strip()],
                "rules": triggered_rules,
                "triggered_rules": triggered_rules,
                "applicable_rules": applicable_rules,
                "has_current_issue": bool(triggered_rules),
            }
        )

    return {
        "nodes": graph_nodes,
        "edges": graph_edges,
        "closure": normalized_closure,
        "legend": {
            "hyperedge_color": color_by_edge,
            "node_status": {
                "present": "节点已从文本提取到内容",
                "missing": "节点缺失，建议补充",
                "abnormal": "命中规则异常的关键节点"
            }
        },
        "explain": explain_rows,
        "issue_links": issue_links
    }


def build_diagnostic_trace(
    hypergraph_view: Dict[str, Any],
    issues: List[Dict[str, Any]],
    score_snapshot: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    view = hypergraph_view if isinstance(hypergraph_view, dict) else {}
    nodes = view.get("nodes", []) if isinstance(view.get("nodes", []), list) else []
    closure_rows = view.get("closure", []) if isinstance(view.get("closure", []), list) else []
    issue_links = view.get("issue_links", []) if isinstance(view.get("issue_links", []), list) else []
    score = score_snapshot if isinstance(score_snapshot, dict) else {}

    node_rows = [item for item in nodes if isinstance(item, dict) and item.get("kind") == "node"]
    present_nodes = [item for item in node_rows if str(item.get("status", "")).strip() == "present"]
    missing_nodes = [item for item in node_rows if str(item.get("status", "")).strip() == "missing"]
    abnormal_nodes = [item for item in node_rows if bool(item.get("abnormal"))]
    closed_edges = [item for item in closure_rows if isinstance(item, dict) and str(item.get("status", "")).strip() == "closed"]
    broken_edges = [item for item in closure_rows if isinstance(item, dict) and str(item.get("status", "")).strip() != "closed"]
    issue_edge_names = {
        str(item.get("hyperedge_type", "")).strip()
        for item in issue_links
        if isinstance(item, dict) and str(item.get("hyperedge_type", "")).strip()
    }
    linked_broken_edges = [
        item for item in broken_edges
        if isinstance(item, dict) and (
            str(item.get("hyperedge_type", "")).strip() in issue_edge_names
            or bool(item.get("has_current_issue"))
            or bool(item.get("triggered_rules"))
        )
    ]
    structural_broken_edges = [
        item for item in broken_edges
        if item not in linked_broken_edges
    ]
    issue_rows = dedupe_issues(issues)
    total_hyperedges = len([item for item in closure_rows if isinstance(item, dict)])
    prioritized_closure_rows: List[Dict[str, Any]] = []
    seen_edge_names = set()
    for bucket in (linked_broken_edges, structural_broken_edges, closed_edges):
        for item in bucket:
            edge_name = str(item.get("hyperedge_type", "")).strip()
            if not edge_name or edge_name in seen_edge_names:
                continue
            seen_edge_names.add(edge_name)
            prioritized_closure_rows.append(item)

    weakest_dims = sorted(
        [
            {
                "name": str(item.get("name", "")).strip(),
                "score_10": float(item.get("display_score_10", item.get("score", 0.0)) or 0.0),
                "missing": [str(v).strip() for v in item.get("display_missing_evidence", item.get("missing_evidence", []))[:2] if str(v).strip()],
            }
            for item in score.get("dimension_details", [])
            if isinstance(item, dict) and str(item.get("name", "")).strip()
        ],
        key=lambda item: item["score_10"],
    )[:3]

    trace_steps = [
        {
            "step": 1,
            "key": "node_scan",
            "title": "节点抽取",
            "summary": f"本次共识别 {len(present_nodes)} 个节点，仍缺失 {len(missing_nodes)} 个关键节点。",
            "chips": [
                f"已识别 {len(present_nodes)}",
                f"缺失 {len(missing_nodes)}",
                f"异常 {len(abnormal_nodes)}",
            ],
            "details": [
                f"已识别节点：{'、'.join([str(item.get('node_name', '')).strip() for item in present_nodes[:6] if str(item.get('node_name', '')).strip()]) or '暂无'}",
                f"缺失节点：{'、'.join([str(item.get('node_name', '')).strip() for item in missing_nodes[:6] if str(item.get('node_name', '')).strip()]) or '暂无'}",
            ],
        },
        {
            "step": 2,
            "key": "rule_hit",
            "title": "规则触发",
            "summary": f"本次共命中 {len(issue_rows)} 条一致性规则，优先关注高风险规则与其定位依据。",
            "chips": [f"{str(item.get('rule_id', '')).strip()} {str(item.get('severity', '')).strip()}".strip() for item in issue_rows[:4]],
            "details": [
                f"{str(item.get('rule_id', '')).strip()} {str(item.get('name', '')).strip()}：{str(item.get('problem_anchor', '') or item.get('reason', '') or item.get('description', '')).strip()[:120]}"
                for item in issue_rows[:4]
                if isinstance(item, dict)
            ] or ["当前未返回稳定规则命中。"],
        },
        {
            "step": 3,
            "key": "hyperedge_judgement",
            "title": "超边闭环判断",
            "summary": (
                f"当前适用超边共 {total_hyperedges} 条，其中已闭环 {len(closed_edges)} 条；"
                f"与当前规则直接相关的断裂 {len(linked_broken_edges)} 条，结构待补 {len(structural_broken_edges)} 条。"
            ),
            "chips": [
                f"规则相关断裂 {len(linked_broken_edges)}",
                f"结构待补 {len(structural_broken_edges)}",
                f"已闭环 {len(closed_edges)}",
                f"适用超边 {total_hyperedges}",
            ] + [str(item.get("hyperedge_type", "")).strip() for item in linked_broken_edges[:2] if str(item.get("hyperedge_type", "")).strip()],
            "details": [
                f"{str(item.get('hyperedge_type', '')).strip()}：缺失 {'、'.join([str(v).strip() for v in item.get('missing_nodes', [])[:4] if str(v).strip()]) or '无'}；当前触发规则 {'、'.join([str(v).strip() for v in item.get('triggered_rules', item.get('rules', []))[:3] if str(v).strip()]) or '无（结构待补）'}"
                for item in prioritized_closure_rows[:4]
                if isinstance(item, dict)
            ] or ["暂无闭环状态数据。"],
        },
        {
            "step": 4,
            "key": "score_impact",
            "title": "评分影响",
            "summary": "系统会把断裂链路继续映射到对应评分维度，因此弱维度通常与缺失节点、规则命中同时出现。",
            "chips": [f"{item['name']} {item['score_10']:.2f}/10" for item in weakest_dims[:3]],
            "details": [
                f"{item['name']}：当前 {item['score_10']:.2f}/10；待补 {'、'.join(item['missing']) or '可复核证据'}"
                for item in weakest_dims[:3]
            ] or ["暂无维度影响数据。"],
        },
    ]

    return {
        "stats": {
            "present_nodes": len(present_nodes),
            "missing_nodes": len(missing_nodes),
            "abnormal_nodes": len(abnormal_nodes),
            "closed_hyperedges": len(closed_edges),
            "broken_hyperedges": len(broken_edges),
            "linked_broken_hyperedges": len(linked_broken_edges),
            "structural_broken_hyperedges": len(structural_broken_edges),
            "total_hyperedges": total_hyperedges,
            "issue_count": len(issue_rows),
        },
        "steps": trace_steps,
        "focus_rules": [
            {
                "rule_id": str(item.get("rule_id", "")).strip(),
                "name": str(item.get("name", "")).strip(),
                "severity": str(item.get("severity", "")).strip(),
                "hyperedge_type": str(item.get("hyperedge_type", "")).strip(),
            }
            for item in issue_links[:5]
            if isinstance(item, dict)
        ],
    }


def _ordered_unique(values: List[str]) -> List[str]:
    result: List[str] = []
    seen = set()
    for value in values:
        text_value = str(value).strip()
        if not text_value or text_value in seen:
            continue
        seen.add(text_value)
        result.append(text_value)
    return result


def _lightweight_edge_centers(edge_names: List[str]) -> Dict[str, Dict[str, float]]:
    names = _ordered_unique(edge_names)
    if not names:
        return {}
    total = max(1, len(names))
    radius = 3.2 if total <= 6 else 4.2
    centers: Dict[str, Dict[str, float]] = {}
    for index, edge_name in enumerate(names):
        angle = (2 * math.pi * index) / total - (math.pi / 2)
        centers[edge_name] = {
            "x": round(radius * float(math.cos(angle)), 4),
            "y": round(radius * float(math.sin(angle)), 4),
        }
    return centers


def build_lightweight_hypergraph_view(
    issues: List[Dict[str, Any]],
    score_snapshot: Optional[Dict[str, Any]] = None,
    project_type: str = "",
) -> Dict[str, Any]:
    normalized_project_type = _normalize_project_type(project_type)
    applicable_rule_ids = set(get_applicable_rule_ids(normalized_project_type))
    issue_rows = [
        item
        for item in dedupe_issues(issues if isinstance(issues, list) else [])
        if not str(item.get("rule_id", "")).strip() or str(item.get("rule_id", "")).strip() in applicable_rule_ids
    ]
    score = score_snapshot if isinstance(score_snapshot, dict) else {}
    schema_by_edge = {schema.edge_type: schema for schema in get_applicable_hyperedge_schemas(normalized_project_type)}
    closure_map: Dict[str, Dict[str, Any]] = {}
    related_nodes_by_edge: Dict[str, List[str]] = {}
    abnormal_nodes = set()
    missing_nodes_global = set()
    issue_links: List[Dict[str, Any]] = []
    allowed_edge_names = set(schema_by_edge.keys())
    triggered_rules_by_edge: Dict[str, List[str]] = {}

    for issue in issue_rows:
        if not isinstance(issue, dict):
            continue
        rule_id = str(issue.get("rule_id", "")).strip()
        info = issue.get("hypergraph_info", {}) if isinstance(issue.get("hypergraph_info", {}), dict) else {}
        edge_type = str(info.get("hyperedge_type", "") or RULE_TO_HYPEREDGE.get(rule_id, "")).strip()
        if edge_type and allowed_edge_names and edge_type not in allowed_edge_names:
            continue
        if edge_type and rule_id:
            triggered_rules_by_edge.setdefault(edge_type, [])
            triggered_rules_by_edge[edge_type] = _ordered_unique(triggered_rules_by_edge[edge_type] + [rule_id])
        related_nodes = _ordered_unique(
            [str(item).strip() for item in info.get("related_nodes", []) if str(item).strip()] +
            [str(item).strip() for item in RULE_TO_NODES.get(rule_id, []) if str(item).strip()]
        )
        if edge_type:
            related_nodes_by_edge.setdefault(edge_type, [])
            related_nodes_by_edge[edge_type] = _ordered_unique(related_nodes_by_edge[edge_type] + related_nodes)

        abnormal_nodes.update(str(item).strip() for item in info.get("abnormal_nodes", []) if str(item).strip())

        closure_rows = info.get("closure", []) if isinstance(info.get("closure", []), list) else []
        for closure in closure_rows:
            if not isinstance(closure, dict):
                continue
            closure_edge = str(closure.get("hyperedge_type", "")).strip()
            if not closure_edge:
                continue
            row = closure_map.setdefault(
                closure_edge,
                {
                    "hyperedge_type": closure_edge,
                    "status": "closed",
                    "missing_nodes": [],
                    "rules": [],
                },
            )
            closure_status = str(closure.get("status", "")).strip() or "unknown"
            if closure_status != "closed":
                row["status"] = closure_status
            row["missing_nodes"] = _ordered_unique(
                list(row.get("missing_nodes", [])) +
                [str(item).strip() for item in closure.get("missing_nodes", []) if str(item).strip()]
            )
            row["rules"] = _ordered_unique(
                list(row.get("rules", [])) +
                [str(item).strip() for item in closure.get("rules", []) if str(item).strip()]
            )
            missing_nodes_global.update(row["missing_nodes"])
            seed_nodes = schema_by_edge.get(closure_edge).nodes if schema_by_edge.get(closure_edge) else []
            related_nodes_by_edge.setdefault(closure_edge, [])
            related_nodes_by_edge[closure_edge] = _ordered_unique(
                related_nodes_by_edge[closure_edge] +
                [str(item).strip() for item in seed_nodes if str(item).strip()] +
                [str(item).strip() for item in closure.get("missing_nodes", []) if str(item).strip()]
            )

        if edge_type and edge_type not in closure_map:
            closure_map[edge_type] = {
                "hyperedge_type": edge_type,
                "status": "broken" if related_nodes else "unknown",
                "missing_nodes": [],
                "rules": [rule_id] if rule_id else [],
            }
            if schema_by_edge.get(edge_type):
                related_nodes_by_edge.setdefault(edge_type, [])
                related_nodes_by_edge[edge_type] = _ordered_unique(
                    related_nodes_by_edge[edge_type] + [str(item).strip() for item in schema_by_edge[edge_type].nodes if str(item).strip()]
                )

        issue_links.append(
            {
                "rule_id": rule_id,
                "name": str(issue.get("name", "")).strip(),
                "severity": str(issue.get("severity", "中")).strip(),
                "hyperedge_type": edge_type,
                "problem_anchor": str(issue.get("problem_anchor", "") or issue.get("reason", "") or issue.get("description", "")).strip(),
                "is_fallback": True,
            }
        )

    if not closure_map:
        weakest_dims = sorted(
            [
                item for item in (score.get("dimension_details", []) if isinstance(score.get("dimension_details", []), list) else [])
                if isinstance(item, dict) and str(item.get("name", "")).strip()
            ],
            key=lambda item: float(item.get("score", 0.0) or 0.0),
        )[:3]
        fallback_edges = (
            ["公益路径闭环超边", "公益项目落地闭环超边", "社会价值评估超边"]
            if normalized_project_type == "public_welfare"
            else ["商业模式闭环超边", "项目落地闭环超边", "假设-验证闭环超边"]
        )
        for index, edge_name in enumerate(fallback_edges):
            dim = weakest_dims[index] if index < len(weakest_dims) else {}
            missing = [
                str(item).strip()
                for item in (dim.get("display_missing_evidence", dim.get("missing_evidence", [])) if isinstance(dim, dict) else [])
                if str(item).strip()
            ]
            closure_map[edge_name] = {
                "hyperedge_type": edge_name,
                "status": "broken" if missing else "unknown",
                "missing_nodes": missing[:3],
                "rules": [],
            }
            if schema_by_edge.get(edge_name):
                related_nodes_by_edge[edge_name] = [str(item).strip() for item in schema_by_edge[edge_name].nodes if str(item).strip()]

    edge_names = _ordered_unique(list(closure_map.keys()))
    centers = _lightweight_edge_centers(edge_names)
    graph_nodes: List[Dict[str, Any]] = []
    graph_edges: List[Dict[str, Any]] = []
    seen_nodes: Dict[str, Dict[str, Any]] = {}
    color_palette = [
        "#1f77b4", "#2ca02c", "#ff7f0e", "#9467bd", "#8c564b", "#17becf",
        "#bcbd22", "#e377c2", "#7f7f7f", "#d62728",
    ]
    color_by_edge = {edge_name: color_palette[index % len(color_palette)] for index, edge_name in enumerate(edge_names)}

    for edge_name in edge_names:
        center = centers.get(edge_name, {"x": 0.0, "y": 0.0})
        closure = closure_map.get(edge_name, {})
        hub_id = f"edge::{edge_name}"
        graph_nodes.append(
            {
                "id": hub_id,
                "label": edge_name,
                "kind": "hyperedge",
                "edge_type": edge_name,
                "x": center["x"],
                "y": center["y"],
                "color": color_by_edge.get(edge_name, "#7f7f7f"),
                "status": str(closure.get("status", "unknown")).strip() or "unknown",
                "missing_nodes": closure.get("missing_nodes", []),
            }
        )

        schema_nodes = [str(item).strip() for item in (schema_by_edge.get(edge_name).nodes if schema_by_edge.get(edge_name) else []) if str(item).strip()]
        node_names = _ordered_unique(schema_nodes + related_nodes_by_edge.get(edge_name, []))
        total = max(1, len(node_names))
        missing_for_edge = set(str(item).strip() for item in closure.get("missing_nodes", []) if str(item).strip())

        for index, node_name in enumerate(node_names):
            angle = (2 * math.pi * index) / total
            node_x = center["x"] + 1.85 * float(math.cos(angle))
            node_y = center["y"] + 1.25 * float(math.sin(angle))
            node_id = f"node::{node_name}"
            node_status = "missing" if node_name in missing_for_edge or node_name in missing_nodes_global else "present"
            node_abnormal = node_name in abnormal_nodes
            if node_id not in seen_nodes:
                seen_nodes[node_id] = {
                    "id": node_id,
                    "label": node_name,
                    "node_name": node_name,
                    "value": "",
                    "kind": "node",
                    "x": node_x,
                    "y": node_y,
                    "status": node_status,
                    "abnormal": node_abnormal,
                    "edge_types": [edge_name],
                }
            else:
                seen_nodes[node_id]["edge_types"] = _ordered_unique(list(seen_nodes[node_id].get("edge_types", [])) + [edge_name])
                if seen_nodes[node_id].get("status") != "present" and node_status == "present":
                    seen_nodes[node_id]["status"] = "present"
                if node_abnormal:
                    seen_nodes[node_id]["abnormal"] = True
            graph_edges.append(
                {
                    "source": hub_id,
                    "target": node_id,
                    "edge_type": edge_name,
                    "status": "missing" if node_status == "missing" else "present",
                }
            )

    graph_nodes.extend(seen_nodes.values())
    normalized_closure = []
    for edge_name in edge_names:
        row = closure_map.get(edge_name, {}) if isinstance(closure_map.get(edge_name, {}), dict) else {}
        schema = schema_by_edge.get(edge_name)
        triggered_rules = _ordered_unique(triggered_rules_by_edge.get(edge_name, []))
        applicable_rules = _ordered_unique([str(item).strip() for item in (schema.rules if schema else []) if str(item).strip()])
        normalized_closure.append(
            {
                **row,
                "hyperedge_type": edge_name,
                "status": str(row.get("status", "unknown")).strip() or "unknown",
                "missing_nodes": [str(item).strip() for item in row.get("missing_nodes", []) if str(item).strip()],
                "rules": triggered_rules,
                "triggered_rules": triggered_rules,
                "applicable_rules": applicable_rules,
                "has_current_issue": bool(triggered_rules),
            }
        )
    return {
        "nodes": graph_nodes,
        "edges": graph_edges,
        "closure": normalized_closure,
        "legend": {
            "hyperedge_color": color_by_edge,
            "node_status": {
                "present": "基于历史规则结果推断该节点已有内容",
                "missing": "该节点在历史诊断中被识别为缺失",
                "abnormal": "该节点关联到已命中的风险规则",
            },
        },
        "explain": (
            [
                "该图谱为历史记录的轻量回放视图，基于已保存的规则命中与闭环信息生成。",
                "当前已按公益项目口径过滤掉纯商业盈利闭环相关超边，只保留公益执行、资源筹措与社会价值判断。"
                if normalized_project_type == "public_welfare" else
                "当前展示的是该项目类型适用的核心超边集合，避免把不同项目类型的判断口径混在一起。",
                "方形节点表示超边，圆形节点表示关键节点；灰色表示缺失，红色表示异常风险关联。",
                "若重新提交新版本，系统会生成更完整的推理链与节点内容。",
            ]
        ),
        "issue_links": issue_links,
    }


def _priority_by_severity(severity: str, index: int) -> str:
    if severity == "高":
        return "P1"
    if severity == "中高":
        return "P2" if index > 0 else "P1"
    if severity == "中":
        return "P3"
    return "P4"


def _rule_specific_actions(rule_id: str, related_nodes: List[str]) -> Dict[str, List[str]]:
    focus = "、".join(related_nodes[:3]) if related_nodes else "关键证据节点"
    actions_24h = [
        f"梳理并补齐 {focus} 的原始材料（文档/截图/表格），统一命名与时间戳。",
        "在每条核心结论后标注证据来源、样本量、统计口径。",
        "删除无法被证据支撑的表述，改为待验证假设。"
    ]
    actions_72h = [
        "形成一版“问题-证据-结论”闭环表，覆盖当前规则对应风险点。",
        "补做一次针对缺口节点的验证动作，并沉淀复核记录。",
        "按评审维度重写摘要页，确保每个结论可追溯到附件。"
    ]
    checklist = [
        "原始数据文件（Excel/问卷导出/访谈纪要）",
        "指标定义表（口径、计算公式、统计周期）",
        "结论映射表（结论 -> 指标 -> 数据源）",
        "版本记录（修订时间、责任人、变更说明）"
    ]
    acceptance = [
        "每条高优先级结论至少绑定1条可复核证据。",
        "核心指标具备样本量、时间范围、计算口径三要素。",
        "规则对应缺失节点由“missing”变为“present”。"
    ]

    specialized = {
        "H4": {
            "actions_24h": ["统一 TAM/SAM/SOM 口径，补全数据来源与年份。"],
            "actions_72h": ["重算市场规模并与渠道能力、获客计划对齐。"]
        },
        "H5": {
            "actions_24h": ["补充目标用户访谈与问卷样本，标注样本筛选标准。"],
            "actions_72h": ["将需求证据映射到痛点优先级和产品功能优先级。"]
        },
        "H8": {
            "actions_24h": ["补齐 CAC/LTV/毛利率/回本周期计算过程。"],
            "actions_72h": ["做敏感性分析（保守/基准/乐观）并更新单位经济结论。"]
        },
        "H10": {
            "actions_24h": ["将里程碑改为可验收交付物（不是口号）。"],
            "actions_72h": ["里程碑绑定资源投入、负责人与验收标准。"]
        },
        "H15": {
            "actions_24h": ["按评分维度逐条补证据：痛点、商业逻辑、单位经济、团队执行。"],
            "actions_72h": ["提交证据包并完成一次复评，确认规则命中显著下降。"]
        },
        "H26": {
            "actions_24h": ["把服务对象收窄到 1-2 类首批重点人群，并补 3 条真实场景证据。"],
            "actions_72h": ["形成“服务对象-需求场景-优先级”对照表，删除泛化表述。"]
        },
        "H27": {
            "actions_24h": ["补一张服务流程表，写清谁发现需求、谁执行服务、谁跟进反馈。"],
            "actions_72h": ["把合作方、责任人、服务频次和交付标准绑定到同一张运行闭环表。"]
        },
        "H28": {
            "actions_24h": ["补资源来源与预算安排，至少写清已到位资源、缺口和补位方案。"],
            "actions_72h": ["形成阶段预算表，并用询价、协议或承诺函校准资源到位概率。"]
        },
        "H29": {
            "actions_24h": ["补 2-3 个社会价值指标，写清采集频次、口径和责任人。"],
            "actions_72h": ["建立前后测/满意度/覆盖人数等台账，形成第一版成效复盘。"]
        },
        "H30": {
            "actions_24h": ["说明项目脱离一次性支持后如何持续运行，补充稳定机制而不是口号。"],
            "actions_72h": ["把可持续机制拆成资源续航、执行续航和效果复盘三部分，并逐项补证据。"]
        }
    }
    spec = specialized.get(rule_id, {})
    if spec.get("actions_24h"):
        actions_24h = spec["actions_24h"] + actions_24h
    if spec.get("actions_72h"):
        actions_72h = spec["actions_72h"] + actions_72h
    return {
        "actions_24h": actions_24h[:5],
        "actions_72h": actions_72h[:5],
        "evidence_checklist": checklist[:6],
        "acceptance_criteria": acceptance[:5]
    }


def build_fix_suggestions_detail(issues: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    details: List[Dict[str, Any]] = []
    for idx, issue in enumerate(dedupe_issues(issues)):
        rule_id = str(issue.get("rule_id", "")).strip()
        severity = str(issue.get("severity", "中")).strip()
        related_nodes = issue.get("hypergraph_info", {}).get("related_nodes", [])
        if not isinstance(related_nodes, list):
            related_nodes = []
        actions = _rule_specific_actions(rule_id, [str(item).strip() for item in related_nodes if str(item).strip()])
        details.append(
            {
                "rule_id": rule_id,
                "rule_name": issue.get("name", ""),
                "severity": severity,
                "priority": _priority_by_severity(severity, idx),
                "problem_anchor": issue.get("problem_anchor", "") or issue.get("problem_quote", ""),
                "risk_statement": issue.get("description", ""),
                "fix_direction": issue.get("fix_direction", issue.get("kg_relation", {}).get("fix_strategy", "")),
                "actions_24h": actions["actions_24h"],
                "actions_72h": actions["actions_72h"],
                "evidence_checklist": actions["evidence_checklist"],
                "acceptance_criteria": actions["acceptance_criteria"],
                "is_fallback": bool(issue.get("is_fallback", False))
            }
        )
    return details


def merge_fix_and_coach_advice(fix_details: List[Dict[str, Any]], coach_response: str) -> str:
    rows = fix_details or []
    blocks: List[str] = ["### 融合修复建议（规则修复 + 教练建议）"]
    if rows:
        blocks.append("#### 优先修复清单")
        for item in rows:
            blocks.append(
                f"- [{item.get('rule_id', '')}|{item.get('severity', '')}|{item.get('priority', '')}] "
                f"{item.get('risk_statement', '')}；修复方向：{item.get('fix_direction', '')}"
            )
    coach = str(coach_response or "").strip()
    if coach:
        blocks.append("\n#### 教练补充建议")
        blocks.append(coach)
    return "\n".join(blocks).strip()


IG_FORM_SPECS: List[Dict[str, Any]] = [
    {"key": "target_user", "label": "目标用户", "aliases": ["目标用户", "用户画像", "客户群体"], "importance": 100},
    {"key": "core_scenario", "label": "使用场景", "aliases": ["使用场景", "应用场景", "场景"], "importance": 96},
    {"key": "core_pain_point", "label": "核心痛点", "aliases": ["核心痛点", "痛点", "需求"], "importance": 98},
    {"key": "alternative_solution", "label": "替代方案", "aliases": ["替代方案", "替代品", "现有方案"], "importance": 92},
    {"key": "value_proposition", "label": "价值主张", "aliases": ["价值主张", "核心价值", "项目价值"], "importance": 99},
    {"key": "product_solution", "label": "产品方案", "aliases": ["核心功能", "解决方案", "产品方案"], "importance": 97},
    {"key": "acquisition_channel", "label": "获客渠道", "aliases": ["获客渠道", "推广渠道", "渠道"], "importance": 94},
    {"key": "payer", "label": "付费方", "aliases": ["付费方", "支付方", "谁付钱"], "importance": 95},
    {"key": "pricing_model", "label": "定价模式", "aliases": ["定价模式", "收费模式", "盈利模式", "商业模式"], "importance": 97},
    {"key": "unit_economics", "label": "单位经济", "aliases": ["单位经济", "CAC", "LTV", "毛利", "回本"], "importance": 99},
    {"key": "competitive_defense", "label": "竞争壁垒", "aliases": ["竞争分析", "竞争壁垒", "护城河"], "importance": 93},
    {"key": "milestone_resources", "label": "资源与里程碑", "aliases": ["团队与资源", "里程碑计划", "执行计划"], "importance": 96},
    {"key": "compliance_risk", "label": "合规风险", "aliases": ["合规与风险管理", "合规", "风险管理"], "importance": 90},
    {"key": "evidence_source", "label": "证据来源", "aliases": ["证据来源", "数据来源", "访谈", "问卷", "样本"], "importance": 98},
]

IG_DIMENSION_FIELD_MAP: Dict[str, List[str]] = {
    "痛点发现": ["core_pain_point", "core_scenario", "evidence_source"],
    "用户画像": ["target_user", "payer", "core_scenario"],
    "市场规模": ["target_user", "core_scenario", "evidence_source"],
    "竞争与替代": ["alternative_solution", "competitive_defense"],
    "价值主张": ["value_proposition", "core_pain_point", "product_solution"],
    "商业模式": ["pricing_model", "payer", "acquisition_channel"],
    "单位经济": ["unit_economics", "pricing_model", "payer"],
    "证据强度": ["evidence_source", "unit_economics", "core_pain_point"],
    "团队与执行": ["milestone_resources", "product_solution"],
    "合规与风险": ["compliance_risk", "milestone_resources"],
}

IG_FIELD_EVIDENCE_PACK: Dict[str, List[str]] = {
    "target_user": ["补 10-20 条目标用户样本清单", "给出用户分层标准与筛选口径"],
    "core_scenario": ["补 3 个真实使用场景", "每个场景写频率、触发条件、替代方案"],
    "core_pain_point": ["补 5 条用户原话", "把痛点写成“谁在什么场景下被什么问题卡住”"],
    "alternative_solution": ["列 3 个现有替代方案", "比较成本、速度、迁移成本"],
    "value_proposition": ["把价值主张压缩成 1 句可验证陈述", "给出可量化提升指标"],
    "product_solution": ["画 1 页产品闭环图", "说明关键功能与交付约束"],
    "acquisition_channel": ["写出前 20 个用户从哪里触达", "估算单渠道触达成本与转化率"],
    "payer": ["明确谁使用、谁决策、谁付费", "补 1 张角色关系图"],
    "pricing_model": ["写清收费单位、收费时点、回款路径", "补 1 张收入结构表"],
    "unit_economics": ["补 CAC/LTV/毛利/回本周期测算表", "写明每个数字的数据来源"],
    "competitive_defense": ["补 1 张竞品矩阵", "回答巨头入场或替代方案出现时如何防守"],
    "milestone_resources": ["补负责人-任务-资源-时间表", "说明当前资源和关键缺口"],
    "compliance_risk": ["补授权、隐私或资质要求清单", "标明尚未完成的合规动作"],
    "evidence_source": ["给每条核心结论补来源链接/附件名/页码", "区分主观判断和已验证事实"],
}

IG_RISK_PATTERNS: List[Tuple[re.Pattern[str], str, str]] = [
    (re.compile(r"全国所有|所有.*用户|人人都|全部人群"), "target_user", "目标用户过宽，缺少可服务边界"),
    (re.compile(r"没有对手|无竞争对手|唯一的解决方案"), "competitive_defense", "竞争假设过强，忽略替代方案"),
    (re.compile(r"CAC.{0,6}(几乎为0|为0)|获客成本.{0,4}(几乎为0|为0)"), "unit_economics", "获客成本明显过于乐观"),
    (re.compile(r"终身|一辈子|绝对能赚钱"), "unit_economics", "收益假设缺少证据支撑"),
    (re.compile(r"下个月.*建厂|三个月.*全国|一个月.*全国"), "milestone_resources", "里程碑与资源能力不匹配"),
    (re.compile(r"直接批量生产|省去了设计费|未授权|未签约"), "compliance_risk", "存在授权或合规风险"),
]

ACADEMIC_VENUE_PATTERN = re.compile(
    r"\b(ECCV|CVPR|ICCV|NeurIPS|NIPS|ICLR|ICML|KDD|AAAI|ACL|EMNLP|CHI|WWW|SIGIR|IJCAI|MICCAI)\b(?:\s*20\d{2})?",
    re.I,
)
ACADEMIC_CLAIM_ACTION_PATTERN = re.compile(r"(参考|基于|借鉴|采用|使用|引用|来自|沿用|复现|对标)", re.I)
ACADEMIC_SUPPORT_PATTERN = re.compile(
    r"(《[^》]{4,80}》|作者|arxiv|doi|https?://|数据集|benchmark|实验|复现|准确率|召回率|mAP|AUC|F1)",
    re.I,
)
GLOBAL_CLAIM_PATTERN = re.compile(r"(北美|欧美|东南亚|亚洲|欧洲|海外市场|全球市场|国际市场|出海|国际化|全球化)", re.I)
GLOBAL_SUPPORT_PATTERN = re.compile(r"(法规|监管|准入|认证|本地化|语言|渠道|合作方|供应链|区域试点|当地|数据跨境|隐私)", re.I)


def _normalize_compact_text(value: Any) -> str:
    return re.sub(r"\s+", " ", str(value or "").strip())


def _extract_claim_context(text: str, start: int, end: int, window: int = 110, limit: int = 200) -> str:
    content = str(text or "")
    if not content:
        return ""
    left = max(0, int(start or 0) - window)
    right = min(len(content), int(end or 0) + window)
    snippet = content[left:right]
    local_start = max(0, int(start or 0) - left)
    local_end = min(len(snippet), int(end or 0) - left)

    left_boundary = max(
        snippet.rfind("。", 0, local_start),
        snippet.rfind("！", 0, local_start),
        snippet.rfind("？", 0, local_start),
        snippet.rfind("；", 0, local_start),
        snippet.rfind("\n", 0, local_start),
    )
    right_boundary_candidates = [
        idx for idx in [
            snippet.find("。", local_end),
            snippet.find("！", local_end),
            snippet.find("？", local_end),
            snippet.find("；", local_end),
            snippet.find("\n", local_end),
        ] if idx >= 0
    ]
    right_boundary = min(right_boundary_candidates) if right_boundary_candidates else -1

    if left_boundary >= 0:
        snippet = snippet[left_boundary + 1:]
    if right_boundary >= 0:
        snippet = snippet[: max(0, right_boundary - (left_boundary + 1 if left_boundary >= 0 else 0))]

    compact = _normalize_compact_text(snippet)
    if len(compact) <= limit:
        return compact
    return compact[: max(0, limit - 1)].rstrip() + "…"


def _build_claim_verification_alerts(text: str) -> List[Dict[str, Any]]:
    content = str(text or "").strip()
    if not content:
        return []

    alerts: List[Dict[str, Any]] = []
    seen_quotes: set = set()

    for match in ACADEMIC_VENUE_PATTERN.finditer(content):
        quote = _extract_claim_context(content, match.start(), match.end())
        if not quote:
            continue
        quote_key = re.sub(r"\s+", "", quote).lower()
        if quote_key in seen_quotes:
            continue
        seen_quotes.add(quote_key)

        venue = str(match.group(0) or "").strip()
        has_action = bool(ACADEMIC_CLAIM_ACTION_PATTERN.search(quote))
        has_support = bool(ACADEMIC_SUPPORT_PATTERN.search(quote))
        severity = "高" if has_action and not has_support else "中"
        summary = (
            f"检测到正文出现 {venue} 相关学术背书表述，当前版本建议核验论文题名、作者、任务设定与项目描述是否真实对应。"
        )
        reason = (
            "如果会议名称、论文方向或实验指标对不上，答辩时很容易被质疑为借学术名词背书。"
            if severity == "高"
            else "当前已有部分学术线索，但仍建议补齐完整论文信息、关键实验指标和复现边界。"
        )
        alerts.append(
            {
                "type": "academic_authenticity",
                "category_label": "学术真实性",
                "title": "学术真实性待核验",
                "severity": severity,
                "summary": summary,
                "reason": reason,
                "quote": quote,
                "required_evidence": [
                    "补论文题名、作者、发表会议/年份、原始链接或 DOI。",
                    "说明论文方法对应的任务、数据集和核心指标，不要只写会议名。",
                    "如果是“参考思路”而非直接复现，请明确你们改了什么、保留了什么。",
                ],
                "next_actions": [
                    "在 BP 或附录中新增“学术依据说明”小节，逐条对应论文与项目模块。",
                    "把当前表述改成“参考某论文思路，具体实现仍待实验验证”，避免过度背书。",
                ],
            }
        )
        if len(alerts) >= 2:
            break

    if len(alerts) < 3:
        for match in GLOBAL_CLAIM_PATTERN.finditer(content):
            quote = _extract_claim_context(content, match.start(), match.end())
            if not quote:
                continue
            quote_key = re.sub(r"\s+", "", quote).lower()
            if quote_key in seen_quotes:
                continue
            seen_quotes.add(quote_key)
            if GLOBAL_SUPPORT_PATTERN.search(quote):
                continue
            alerts.append(
                {
                    "type": "global_transfer",
                    "category_label": "国际化迁移",
                    "title": "国际化迁移假设待核验",
                    "severity": "中",
                    "summary": "检测到正文出现国际化/海外迁移表述，但当前片段里还没有看到对应的法规、语言、本地渠道或准入说明。",
                    "reason": "如果只写“可拓展到北美/亚洲市场”，但没有补充本地化条件，评审通常会认为这只是方向性设想。",
                    "quote": quote,
                    "required_evidence": [
                        "补目标区域的准入、合规、认证或数据跨境要求。",
                        "补当地用户场景、语言、本地渠道或合作方假设。",
                    ],
                    "next_actions": [
                        "先把国际化表述收缩成“可迁移假设”，不要写成已经验证成立。",
                    ],
                }
            )
            break

    return alerts[:3]


def _extract_ig_field_value(text: str, aliases: List[str]) -> str:
    content = str(text or "").strip()
    if not content:
        return ""
    escaped = "|".join([re.escape(alias) for alias in aliases if str(alias).strip()])
    if escaped:
        patterns = [
            rf"(?:^|\n)\s*(?:[-●•\d一二三四五六七八九十、\.\)\( ]*)?(?:{escaped})\s*[:：]\s*(.+?)(?=\n\s*(?:[-●•\d一二三四五六七八九十、\.\)\( ]*)?(?:[\u4e00-\u9fffA-Za-z][^:：\n]{{0,20}}[:：])|\Z)",
            rf"(?:{escaped})\s*[:：]\s*([^\n]+)",
        ]
        for pattern in patterns:
            match = re.search(pattern, content, flags=re.M | re.S)
            if match:
                value = re.sub(r"\s+", " ", str(match.group(1)).strip())
                if value:
                    return value[:300]
    lower_text = content.lower()
    for alias in aliases:
        alias_text = str(alias).strip()
        if not alias_text:
            continue
        index = lower_text.find(alias_text.lower())
        if index >= 0:
            return re.sub(r"\s+", " ", content[index:index + 180]).strip()[:300]
    return ""


def _evaluate_ig_field_status(field_key: str, value: str) -> Tuple[str, List[str]]:
    issues: List[str] = []
    compact = str(value or "").strip()
    if not compact:
        return "missing", ["当前材料未明确给出该字段。"]
    if len(compact) < 8:
        issues.append("信息过短，尚不足以支撑后续诊断。")
    for pattern, target_field, message in IG_RISK_PATTERNS:
        if target_field == field_key and pattern.search(compact):
            issues.append(message)
    return ("risky" if issues else "filled"), issues


def _build_ig_confirmation_question(field_key: str, label: str, issue: str) -> str:
    templates = {
        "target_user": f"{label}请再收窄一层：第一批最可能成交的具体人群是谁？请写年龄/场景/地域。",
        "core_scenario": f"{label}对应的真实发生频率是多少？请给出每周/每月发生次数。",
        "core_pain_point": f"{label}有没有用户原话？请至少给出 3 句原话或 1 份问卷统计。",
        "alternative_solution": f"{label}现在用户不用你们产品时，最常用的 3 个替代方案分别是什么？",
        "acquisition_channel": f"{label}前 20 个目标用户具体在哪个渠道可触达？请给出 1 个渠道和预估转化率。",
        "payer": "请明确谁使用、谁决策、谁付费，这三者是否同一人？",
        "pricing_model": f"{label}到底按什么单位收费？一次、一单、一月还是按结果分成？",
        "unit_economics": f"{label}请补 CAC、毛利、回本周期三个数字，并标明来源。",
        "competitive_defense": f"{label}如果出现替代方案或巨头下场，你们还能保住什么优势？",
        "milestone_resources": f"{label}请写清未来 90 天负责人、预算、外部资源和交付物。",
        "compliance_risk": f"{label}涉及授权、隐私、资质的部分目前完成到哪一步了？",
        "evidence_source": "请把核心结论后面的证据来源补成“数据-来源-时间-页码”。",
    }
    return templates.get(field_key, f"{label}仍不充分：{issue} 请补可复核数字、来源或页码。")


def build_information_gain_form(
    text: str,
    issues: Optional[List[Dict[str, Any]]] = None,
    score_snapshot: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    raw_text = str(text or "").strip()
    issue_rows = issues if isinstance(issues, list) else []
    score_data = score_snapshot if isinstance(score_snapshot, dict) else {}
    weakest_dimensions: List[str] = []
    dim_scores = score_data.get("dimension_scores", {}) if isinstance(score_data.get("dimension_scores", {}), dict) else {}
    if isinstance(dim_scores, dict):
        weakest_dimensions = [
            str(name).strip()
            for name, _value in sorted(
                [(str(name).strip(), float(value or 0.0)) for name, value in dim_scores.items() if str(name).strip()],
                key=lambda item: item[1],
            )[:3]
        ]

    fields: List[Dict[str, Any]] = []
    by_key: Dict[str, Dict[str, Any]] = {}
    for spec in IG_FORM_SPECS:
        field_key = str(spec.get("key", "")).strip()
        value = _extract_ig_field_value(raw_text, spec.get("aliases", []))
        status, issue_list = _evaluate_ig_field_status(field_key, value)
        row = {
            "key": field_key,
            "label": str(spec.get("label", "")).strip(),
            "importance": int(spec.get("importance", 0) or 0),
            "value": value,
            "status": status,
            "issues": issue_list,
        }
        fields.append(row)
        by_key[field_key] = row

    priority_keys: List[str] = []
    for dim_name in weakest_dimensions:
        for field_key in IG_DIMENSION_FIELD_MAP.get(dim_name, []):
            if field_key not in priority_keys:
                priority_keys.append(field_key)
    ranked_fields = sorted(
        fields,
        key=lambda item: (
            0 if item.get("status") == "missing" else 1 if item.get("status") == "risky" else 2,
            -int(item.get("importance", 0) or 0),
        ),
    )
    priority_missing_fields: List[Dict[str, Any]] = []
    for field_key in priority_keys + [str(item.get("key", "")).strip() for item in ranked_fields]:
        current = by_key.get(field_key)
        if not current or current.get("status") == "filled":
            continue
        if current not in priority_missing_fields:
            priority_missing_fields.append(current)
        if len(priority_missing_fields) >= 3:
            break

    completion_rate = round(
        (sum(1 for item in fields if item.get("status") == "filled") / max(1, len(fields))) * 100,
        2,
    )
    confirmation_questions: List[str] = []
    minimum_evidence_pack: List[str] = []
    for item in priority_missing_fields:
        issue_list = [str(v).strip() for v in item.get("issues", []) if str(v).strip()]
        confirmation_questions.append(
            _build_ig_confirmation_question(
                str(item.get("key", "")).strip(),
                str(item.get("label", "")).strip(),
                issue_list[0] if issue_list else "信息不足",
            )
        )
        for pack_item in IG_FIELD_EVIDENCE_PACK.get(str(item.get("key", "")).strip(), []):
            if pack_item not in minimum_evidence_pack:
                minimum_evidence_pack.append(pack_item)

    return {
        "completion_rate": completion_rate,
        "filled_count": sum(1 for item in fields if item.get("status") == "filled"),
        "field_count": len(fields),
        "fields": fields,
        "priority_missing_fields": [
            {
                "key": str(item.get("key", "")).strip(),
                "label": str(item.get("label", "")).strip(),
                "status": str(item.get("status", "")).strip(),
                "issue": "；".join([str(v).strip() for v in item.get("issues", []) if str(v).strip()][:2]),
            }
            for item in priority_missing_fields
        ],
        "weakest_dimensions": weakest_dimensions,
        "confirmation_questions": confirmation_questions[:3],
        "minimum_evidence_pack": minimum_evidence_pack[:6],
        "issue_count": len(issue_rows),
    }


def refresh_score(record: Dict[str, Any]) -> Dict[str, Any]:
    source_text = str(record.get("artifact_info", {}).get("file_content", "")).strip()
    project_type = _record_project_type(record)
    analysis_text, text_digest = get_analysis_text(source_text)
    issues = record["system_output"]["consistency_issues"]
    hypergraph_view = build_hypergraph_view(analysis_text, issues, project_type=project_type)
    competition_template = normalize_competition_template(record.get("artifact_info", {}).get("competition_template", "innovation_entrepreneurship"))
    result = scorer.score(
        text=analysis_text,
        issues=issues,
        evidence_relations=record.get("evidence_relation", []),
        competition_template_id=competition_template,
        project_type=project_type,
    )
    dimension_reasoning, dimension_reason_llm_error = build_dimension_reasoning(
        analysis_text=analysis_text,
        issues=issues,
        score_snapshot=result,
        text_digest=text_digest,
        source_text=source_text,
    )
    if dimension_reasoning:
        result["dimension_reasoning"] = dimension_reasoning
        for detail in result.get("dimension_details", []):
            if isinstance(detail, dict):
                detail["llm_reason"] = dimension_reasoning.get(str(detail.get("name", "")).strip(), "")
    result = enrich_dimension_details_for_display(
        analysis_text=analysis_text,
        score_snapshot=result,
        issues=issues,
        source_text=source_text,
    )
    record["system_output"]["initial_score"] = result
    record["system_output"]["hypergraph_view"] = hypergraph_view
    record["system_output"]["diagnostic_trace"] = build_diagnostic_trace(hypergraph_view, issues, result)
    record["system_output"]["information_gain_form"] = build_information_gain_form(
        source_text,
        issues=issues,
        score_snapshot=result,
    )
    record["system_output"]["claim_verification_alerts"] = _build_claim_verification_alerts(source_text)
    record["system_output"]["dimension_reasoning_llm_error"] = dimension_reason_llm_error
    record["system_output"]["analysis_runtime_schema_version"] = ANALYSIS_RUNTIME_SCHEMA_VERSION
    return result


def _current_rubric_dimension_names() -> List[str]:
    rows = [str(item).strip() for item in scorer.get_dimension_names() if str(item).strip()]
    return rows


def _needs_score_schema_upgrade(record: Optional[Dict[str, Any]]) -> bool:
    if not isinstance(record, dict):
        return False
    output = record.get("system_output", {})
    record_runtime_version = str(output.get("analysis_runtime_schema_version", "")).strip()
    if record_runtime_version not in ANALYSIS_RUNTIME_SCHEMA_COMPATIBLE_VERSIONS:
        return True
    score = output.get("initial_score", {}) if isinstance(output, dict) else {}
    if not isinstance(score, dict) or not score:
        return True
    current_dims = _current_rubric_dimension_names()
    if not current_dims:
        return False
    dim_scores = score.get("dimension_scores", {})
    if not isinstance(dim_scores, dict):
        return True
    score_keys = [str(key).strip() for key in dim_scores.keys() if str(key).strip()]
    if len(score_keys) != len(current_dims) or set(score_keys) != set(current_dims):
        return True
    details = score.get("dimension_details", [])
    if not isinstance(details, list) or len(details) != len(current_dims):
        return True
    detail_names = [str(item.get("name", "")).strip() for item in details if isinstance(item, dict) and str(item.get("name", "")).strip()]
    if len(detail_names) != len(current_dims) or set(detail_names) != set(current_dims):
        return True
    required_detail_keys = {"missing_evidence", "fix_24h", "fix_72h", "evidence_trace", "weight_percent", "score_breakdown"}
    for item in details:
        if not isinstance(item, dict):
            return True
        if not required_detail_keys.issubset(set(item.keys())):
            return True
    return False


def _refresh_record_runtime_views(record: Dict[str, Any]) -> None:
    artifact = record.get("artifact_info", {})
    output = record.setdefault("system_output", {})
    source_text = str(artifact.get("file_content", "")).strip()
    project_type = _record_project_type(record)
    analysis_text, text_digest = get_analysis_text(source_text)
    issues = output.get("consistency_issues", [])
    if not isinstance(issues, list):
        issues = []
        output["consistency_issues"] = issues
    competition_template = normalize_competition_template(artifact.get("competition_template", "innovation_entrepreneurship"))
    old_base_flag = rubric_scoring_module.RUBRIC_BASE_WITH_LLM
    old_batch_flag = rubric_scoring_module.RUBRIC_BATCH_WITH_LLM
    old_evidence_flag = rubric_scoring_module.EVIDENCE_VERIFY_WITH_LLM
    try:
        rubric_scoring_module.RUBRIC_BASE_WITH_LLM = False
        rubric_scoring_module.RUBRIC_BATCH_WITH_LLM = False
        rubric_scoring_module.EVIDENCE_VERIFY_WITH_LLM = False
        score = scorer.score(
            text=analysis_text,
            issues=issues,
            evidence_relations=record.get("evidence_relation", []),
            competition_template_id=competition_template,
            project_type=project_type,
        )
    finally:
        rubric_scoring_module.RUBRIC_BASE_WITH_LLM = old_base_flag
        rubric_scoring_module.RUBRIC_BATCH_WITH_LLM = old_batch_flag
        rubric_scoring_module.EVIDENCE_VERIFY_WITH_LLM = old_evidence_flag

    dimension_reasoning, dimension_reason_llm_error = build_dimension_reasoning(
        analysis_text=analysis_text,
        issues=issues,
        score_snapshot=score,
        text_digest=text_digest,
        source_text=source_text,
    )
    if dimension_reasoning:
        score["dimension_reasoning"] = dimension_reasoning
        for detail in score.get("dimension_details", []):
            if isinstance(detail, dict):
                detail["llm_reason"] = dimension_reasoning.get(str(detail.get("name", "")).strip(), "")
    score = enrich_dimension_details_for_display(
        analysis_text=analysis_text,
        score_snapshot=score,
        issues=issues,
        source_text=source_text,
    )

    top_issues = output.get("consistency_issues_top3", [])
    if not isinstance(top_issues, list) or not top_issues:
        top_issues = issues[:3]
    hypergraph_view = build_hypergraph_view(analysis_text, issues, project_type=project_type)
    score["dimension_reasoning"] = dimension_reasoning
    fix_detail = build_fix_suggestions_detail(top_issues)
    weakest = sorted(
        [
            (str(item.get("name", "")).strip(), float(item.get("estimated_score_5", item.get("estimated_score", 0.0)) or 0.0), str(item.get("fix_24h", "")).strip())
            for item in score.get("dimension_details", [])
            if isinstance(item, dict) and str(item.get("name", "")).strip()
        ],
        key=lambda item: item[1],
    )[:3]
    next_lines = ["### 下一步建议"]
    for idx, item in enumerate(weakest, start=1):
        next_lines.append(f"{idx}. 优先修复 `{item[0]}`，目标是在下一版把该维度先提升到 3.5/5 以上。")
    next_lines.append("")
    next_lines.append("### 24小时执行计划")
    for idx, item in enumerate(weakest, start=1):
        next_lines.append(f"- P{idx}：{item[0]}：{item[2] or '先补1条可复核证据并绑定到具体结论。'}")
    next_lines.append("")
    next_lines.append("### 72小时执行计划")
    actions_72 = fix_detail[0].get("actions_72h", []) if fix_detail else []
    for row in (actions_72[:3] if isinstance(actions_72, list) else []):
        next_lines.append(f"- {str(row).strip()}")
    if not actions_72:
        next_lines.append("- 补齐核心附件、页码索引和复核说明，完成一轮重评。")
    next_lines.append("")
    next_lines.append("### 关键证据清单")
    evidence_rows = fix_detail[0].get("evidence_checklist", []) if fix_detail else []
    for row in (evidence_rows[:4] if isinstance(evidence_rows, list) else []):
        next_lines.append(f"- {str(row).strip()}")
    if not evidence_rows:
        next_lines.append("- 用户访谈原始记录")
        next_lines.append("- 财务测算表")
    next_lines.append("")
    next_lines.append("### 风险提醒")
    if top_issues:
        first = top_issues[0]
        next_lines.append(
            f"- 当前最高优先级风险为 {str(first.get('rule_id', '')).strip()} {str(first.get('name', '')).strip()}，"
            "如果不补证据，评审时会继续压低对应维度。"
        )
    else:
        next_lines.append("- 当前仍需优先补足最低分维度的证据闭环。")

    output["initial_score"] = score
    output["hypergraph_view"] = hypergraph_view
    output["diagnostic_trace"] = build_diagnostic_trace(hypergraph_view, issues, score)
    output["dimension_reasoning_llm_error"] = dimension_reason_llm_error
    output["claim_verification_alerts"] = _build_claim_verification_alerts(source_text)
    output["next_step_advice"] = "\n".join(next_lines).strip()
    output["coach_response"] = output["next_step_advice"]
    output["next_step_llm_error"] = "legacy_fast_refresh"
    output["fix_suggestions_detail"] = fix_detail
    output["analysis_runtime_schema_version"] = ANALYSIS_RUNTIME_SCHEMA_VERSION
    ensure_metadata(record)


def _ensure_rows_current_scoring(rows: List[Dict[str, Any]]) -> bool:
    changed = False
    for row in rows if isinstance(rows, list) else []:
        if _needs_score_schema_upgrade(row):
            _refresh_record_runtime_views(row)
            changed = True
    return changed


def _component_runtime_mode(error_text: Any) -> Dict[str, str]:
    error = str(error_text or "").strip()
    if not error:
        return {"mode": "llm", "label": "LLM生成", "error": ""}
    if error == "legacy_fast_refresh":
        return {"mode": "legacy_refresh", "label": "旧记录升级生成", "error": error}
    return {"mode": "fallback", "label": "规则/模板兜底", "error": error}


def _build_record_analysis_runtime(record: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    output = (record or {}).get("system_output", {}) if isinstance(record, dict) else {}
    issues = output.get("consistency_issues_top3", output.get("consistency_issues", []))
    issue_rows = issues if isinstance(issues, list) else []
    fallback_issue_count = sum(1 for item in issue_rows if isinstance(item, dict) and bool(item.get("is_fallback")))

    components = [
        {
            "key": "consistency_top3",
            "title": "一致性 Top3",
            **_component_runtime_mode(output.get("consistency_top3_llm_error", "")),
        },
        {
            "key": "dimension_reasoning",
            "title": "维度解释",
            **_component_runtime_mode(output.get("dimension_reasoning_llm_error", "")),
        },
        {
            "key": "next_step",
            "title": "执行计划",
            **_component_runtime_mode(output.get("next_step_llm_error", "")),
        },
    ]
    modes = {item.get("mode", "") for item in components}
    if modes == {"llm"}:
        overall_mode = "llm"
        overall_label = "本次分析主要由 LLM 生成"
    elif modes == {"legacy_refresh"}:
        overall_mode = "legacy_refresh"
        overall_label = "本次分析来自旧记录快速升级"
    elif modes <= {"fallback"}:
        overall_mode = "fallback"
        overall_label = "本次分析主要由规则/模板兜底生成"
    else:
        overall_mode = "mixed"
        overall_label = "本次分析为 LLM 与规则兜底混合生成"

    non_legacy_errors = [str(item.get("error", "")).strip() for item in components if str(item.get("error", "")).strip() and str(item.get("error", "")).strip() != "legacy_fast_refresh"]
    legacy_used = any(item.get("mode") == "legacy_refresh" for item in components)
    summary_parts = [overall_label]
    if fallback_issue_count:
        summary_parts.append(f"Top 问题中有 {fallback_issue_count} 条为回退结果")
    if non_legacy_errors:
        summary_parts.append(f"最近错误：{non_legacy_errors[0][:120]}")
    elif legacy_used:
        summary_parts.append("当前版本曾按新 10 维 Rubric 做快速重算")

    return {
        "overall_mode": overall_mode,
        "overall_label": overall_label,
        "fallback_issue_count": fallback_issue_count,
        "legacy_refresh_used": legacy_used,
        "summary": "；".join(summary_parts),
        "components": components,
        "system_llm": _llm_runtime_status(probe=False),
    }


def _attach_record_runtime_status(record: Optional[Dict[str, Any]]) -> None:
    if not isinstance(record, dict):
        return
    output = record.setdefault("system_output", {})
    artifact = record.get("artifact_info", {}) if isinstance(record.get("artifact_info", {}), dict) else {}
    if not isinstance(output.get("claim_verification_alerts"), list):
        output["claim_verification_alerts"] = _build_claim_verification_alerts(str(artifact.get("file_content", "")).strip())
    project_type = _record_project_type(record)
    issues = output.get("consistency_issues", [])
    if not isinstance(issues, list):
        issues = []
        output["consistency_issues"] = issues
    score_snapshot = output.get("initial_score", {}) if isinstance(output.get("initial_score", {}), dict) else {}
    if not isinstance(output.get("hypergraph_view"), dict) or not output.get("hypergraph_view"):
        output["hypergraph_view"] = build_lightweight_hypergraph_view(issues, score_snapshot, project_type=project_type)
    if not isinstance(output.get("diagnostic_trace"), dict) or not output.get("diagnostic_trace"):
        output["diagnostic_trace"] = build_diagnostic_trace(
            output.get("hypergraph_view", {}),
            issues,
            score_snapshot,
        )
    record["runtime_status"] = _build_record_analysis_runtime(record)


def _submission_upgrade_stats(rows: List[Dict[str, Any]]) -> Dict[str, int]:
    records = rows if isinstance(rows, list) else []
    ten_dim = 0
    with_plan24 = 0
    fully_upgraded = 0
    current_dims = set(_current_rubric_dimension_names())
    for row in records:
        score = ((row.get("system_output") or {}).get("initial_score") or {})
        dim_scores = score.get("dimension_scores", {}) if isinstance(score, dict) else {}
        dim_keys = {str(key).strip() for key in dim_scores.keys() if str(key).strip()} if isinstance(dim_scores, dict) else set()
        has_ten_dim = bool(current_dims) and dim_keys == current_dims
        has_plan24 = "24小时执行计划" in str(((row.get("system_output") or {}).get("next_step_advice") or ""))
        if has_ten_dim:
            ten_dim += 1
        if has_plan24:
            with_plan24 += 1
        if has_ten_dim and has_plan24:
            fully_upgraded += 1
    return {
        "records": len(records),
        "ten_dim": ten_dim,
        "with_plan24": with_plan24,
        "fully_upgraded": fully_upgraded,
    }


def ensure_metadata(record: Dict[str, Any]) -> None:
    record["metadata"] = {"schema_version": SCHEMA_VERSION, "updated_at": now_iso()}


def audit_data_health() -> Dict[str, Any]:
    ensure_storage()
    submissions = load_submissions()
    submission_issues: List[Dict[str, Any]] = []
    for row in submissions:
        project_id = str(row.get("project_id", "")).strip()
        version = int(row.get("artifact_info", {}).get("version", 0) or 0)
        text = str(row.get("artifact_info", {}).get("file_content", ""))
        if not project_id:
            submission_issues.append({"project_id": project_id, "version": version, "issue": "缺少project_id"})
        if not text.strip():
            submission_issues.append({"project_id": project_id, "version": version, "issue": "file_content为空"})

    mapping_excel_path = os.path.join(REPORT_DIR, "award_material_mapping.xlsx")
    mapping_alignment: Dict[str, Any] = {"available": False}
    try:
        if os.path.exists(mapping_excel_path):
            sheets = pd.read_excel(mapping_excel_path, sheet_name=None, dtype=str)
            kg_nodes = sheets.get("kg_nodes")
            kg_relations = sheets.get("kg_relations")
            if kg_nodes is None:
                kg_nodes = pd.DataFrame()
            if kg_relations is None:
                kg_relations = pd.DataFrame()
            kg_nodes = kg_nodes.fillna("")
            kg_relations = kg_relations.fillna("")

            excel_nodes = {
                (
                    str(row.get("source_file", "")).strip(),
                    str(row.get("node_type", "")).strip(),
                    str(row.get("name", "")).strip()
                )
                for row in kg_nodes.to_dict(orient="records")
                if str(row.get("source_file", "")).strip() and str(row.get("node_type", "")).strip() and str(row.get("name", "")).strip()
            }
            excel_relations = {
                (
                    str(row.get("source_file", "")).strip(),
                    str(row.get("source_type", "")).strip(),
                    str(row.get("source", "")).strip(),
                    str(row.get("target_type", "")).strip(),
                    str(row.get("target", "")).strip(),
                    str(row.get("relation_type", "")).strip()
                )
                for row in kg_relations.to_dict(orient="records")
                if str(row.get("source_file", "")).strip()
                and str(row.get("source_type", "")).strip()
                and str(row.get("source", "")).strip()
                and str(row.get("target_type", "")).strip()
                and str(row.get("target", "")).strip()
                and str(row.get("relation_type", "")).strip()
            }

            node_type_by_file = {
                "concept": "Concept",
                "method": "Method",
                "task": "Task",
                "artifact": "Artifact",
                "metric": "Metric",
                "case": "Case",
                "mistake": "Mistake",
                "rubricitem": "RubricItem",
                "evidence": "Evidence",
                "userprofile": "UserProfile",
                "project": "Project",
                "rule": "Rule"
            }
            actual_nodes = set()
            actual_relations = set()
            if os.path.exists(KG_DATA_DIR):
                for name in os.listdir(KG_DATA_DIR):
                    if not name.endswith(".json"):
                        continue
                    path = os.path.join(KG_DATA_DIR, name)
                    try:
                        rows = json.load(open(path, "r", encoding="utf-8"))
                    except Exception:
                        continue
                    if not isinstance(rows, list):
                        continue
                    stem = name.replace(".json", "")
                    if stem.endswith("_relation"):
                        for row in rows:
                            if not isinstance(row, dict) or row.get("mapping_origin") != "award_mapping":
                                continue
                            actual_relations.add(
                                (
                                    str(row.get("source_file", "")).strip(),
                                    str(row.get("source_type", "")).strip(),
                                    str(row.get("source", "")).strip(),
                                    str(row.get("target_type", "")).strip(),
                                    str(row.get("target", "")).strip(),
                                    str(row.get("relation_type", "")).strip()
                                )
                            )
                    else:
                        node_type = node_type_by_file.get(stem, stem)
                        for row in rows:
                            if not isinstance(row, dict) or row.get("mapping_origin") != "award_mapping":
                                continue
                            actual_nodes.add(
                                (
                                    str(row.get("source_file", "")).strip(),
                                    node_type,
                                    str(row.get("name", "")).strip()
                                )
                            )

            missing_nodes = sorted(excel_nodes - actual_nodes)
            extra_nodes = sorted(actual_nodes - excel_nodes)
            missing_relations = sorted(excel_relations - actual_relations)
            extra_relations = sorted(actual_relations - excel_relations)

            mapping_alignment = {
                "available": True,
                "excel_node_rows": len(excel_nodes),
                "excel_relation_rows": len(excel_relations),
                "kg_node_rows": len(actual_nodes),
                "kg_relation_rows": len(actual_relations),
                "node_missing_count": len(missing_nodes),
                "node_extra_count": len(extra_nodes),
                "relation_missing_count": len(missing_relations),
                "relation_extra_count": len(extra_relations),
                "node_missing_sample": missing_nodes[:5],
                "relation_missing_sample": missing_relations[:5]
            }
    except Exception as exc:
        mapping_alignment = {"available": False, "error": str(exc)}

    return {
        "submissions_total": len(submissions),
        "submission_issue_count": len(submission_issues),
        "submission_issue_sample": submission_issues[:10],
        "mapping_alignment": mapping_alignment
    }


class ConversationMessage(BaseModel):
    role: str
    content: str


class TeamInfo(BaseModel):
    team_id: str
    team_name: str
    members: List[str]  # List of student_ids
    roles: Dict[str, str]  # student_id: role
    project_ids: List[str] = Field(default_factory=list)
    created_at: str = ""
    activity_log: List[Dict[str, Any]] = Field(default_factory=list)

class StudentInfoInput(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    name: str
    class_name: str = Field(alias="class")
    student_id: str
    team_info: Optional[TeamInfo] = None


class ArtifactInfoInput(BaseModel):
    project_name: str
    artifact_type: str = "BusinessPlan"
    file_name: str
    file_content: str
    track: str = "所有赛道"
    competition_template: str = "innovation_entrepreneurship"
    project_type: str = ""


class SubmitArtifactRequest(BaseModel):
    project_id: Optional[str] = None
    student_info: StudentInfoInput
    artifact_info: ArtifactInfoInput
    conversation_history: List[ConversationMessage] = Field(default_factory=list)


class DiagnoseRequest(BaseModel):
    project_id: Optional[str] = None
    text: str
    track: str = "所有赛道"
    competition_template: str = "innovation_entrepreneurship"
    project_type: str = ""


class ScoreRequest(BaseModel):
    project_id: Optional[str] = None
    version: Optional[int] = None
    actor_role: str = "teacher"
    actor_user_id: str = ""
    text: str
    track: str = "所有赛道"
    competition_template: str = "innovation_entrepreneurship"
    project_type: str = ""


class FeedbackRequest(BaseModel):
    project_id: str
    version: Optional[int] = None
    actor_role: str = "teacher"
    actor_user_id: str = ""
    feedback_content: str
    final_score: Optional[float] = Field(default=None, ge=0.0, le=100.0)
    dimension_scores: Dict[str, float] = Field(default_factory=dict)
    design_score: float = Field(default=0.0, ge=0.0, le=10.0)
    design_weight: float = Field(default=0.08, ge=0.0, le=0.3)
    design_comment: str = ""


class EvidenceReviewRequest(BaseModel):
    project_id: str
    version: Optional[int] = None
    actor_role: str = "teacher"
    actor_user_id: str = ""
    evidence_id: str
    verify_status: str
    review_note: str = ""


class EvidenceReviewBatchRequest(BaseModel):
    items: List[EvidenceReviewRequest]


class EvidenceDeleteRequest(BaseModel):
    project_id: str
    version: Optional[int] = None
    evidence_id: str


class LearningCoachRequest(BaseModel):
    question: str
    project_id: Optional[str] = None
    version: Optional[int] = None
    student_id: str = ""
    student_name: str = ""
    class_name: str = ""
    track: str = "所有赛道"
    session_id: Optional[str] = None
    history: List[ConversationMessage] = Field(default_factory=list)
    workflow_mode: str = "default"
    workflow_label: str = ""


class ProjectCoachRequest(BaseModel):
    project_id: str
    version: Optional[int] = None
    question: str = ""
    track: str = "所有赛道"
    session_id: Optional[str] = None
    history: List[ConversationMessage] = Field(default_factory=list)
    workflow_mode: str = "default"
    workflow_label: str = ""
    council_roles: List[str] = Field(default_factory=list)
    council_depth: str = "deep"


class JudgeAgentRequest(BaseModel):
    project_id: str
    version: Optional[int] = None
    question: str = ""
    track: str = "所有赛道"
    competition_template: str = "innovation_entrepreneurship"
    session_id: Optional[str] = None
    history: List[ConversationMessage] = Field(default_factory=list)
    workflow_mode: str = "default"
    workflow_label: str = ""


class TeacherAgentRequest(BaseModel):
    agent: str = "evaluator"
    question: str
    project_id: Optional[str] = None
    version: Optional[int] = None
    actor_role: str = "teacher"
    actor_user_id: str = ""
    competition_template: str = "innovation_entrepreneurship"
    session_id: Optional[str] = None
    history: List[ConversationMessage] = Field(default_factory=list)
    student_ability_profile: Dict[str, Any] = Field(default_factory=dict)


class SemanticPreviewRequest(BaseModel):
    project_id: str
    version: Optional[int] = None
    question: str
    track: str = "所有赛道"
    top_k: int = Field(default=5, ge=1, le=10)


class GenerateTemplateRequest(BaseModel):
    template_category: str
    template_name: str


class ExportBatchRequest(BaseModel):
    project_ids: List[str]


class MarkHighRiskBatchRequest(BaseModel):
    project_ids: List[str]
    mark: str = "高风险"


class AwardImportRequest(BaseModel):
    mapping_excel_path: str = "./data/report/award_material_mapping.xlsx"
    auto_sync_neo4j: bool = True


class AwardCorpusImportRequest(BaseModel):
    index_path: str = "./data/corpus/award_materials_index.json"
    auto_sync_neo4j: bool = True


class ManualTemplateRequest(BaseModel):
    output_path: str = "./data/report/award_material_mapping_template.xlsx"


class AwardMappingValidateRequest(BaseModel):
    mapping_excel_path: str = "./data/report/award_material_mapping.xlsx"


class DeleteProjectVersionRequest(BaseModel):
    project_id: str
    version: int = Field(ge=1)


class DeleteProjectRequest(BaseModel):
    project_id: str


class DeleteStudentProjectsRequest(BaseModel):
    student_id: str = ""
    student_name: str = ""


class ClearAllProjectsRequest(BaseModel):
    confirm: str


class EvidenceReverifyRequest(BaseModel):
    project_id: str
    version: Optional[int] = None
    evidence_id: Optional[str] = None


def _format_upload_limit(size_limit: int) -> str:
    size_mb = max(1, int(math.ceil(float(size_limit) / (1024 * 1024))))
    return f"{size_mb}M"


async def _read_upload_bytes_with_limit(file: UploadFile, size_limit: int = MAX_UPLOAD_SIZE) -> bytes:
    chunks: List[bytes] = []
    total = 0
    chunk_size = 1024 * 1024
    while True:
        block = await file.read(chunk_size)
        if not block:
            break
        total += len(block)
        if total > size_limit:
            raise ValueError(f"文件上传过大（上限{_format_upload_limit(size_limit)}）")
        chunks.append(block)
    return b"".join(chunks)


def _ensure_submit_task_runtime_ready() -> None:
    global _SUBMIT_TASK_STORE_READY
    if _SUBMIT_TASK_STORE_READY:
        return
    with _SUBMIT_TASK_STORE_LOCK:
        if _SUBMIT_TASK_STORE_READY:
            return
        ensure_submission_store()
        interrupted = db_mark_incomplete_submit_tasks_failed("服务重启导致任务中断，请重新提交")
        if interrupted > 0:
            logger.warning("Recovered interrupted submit tasks", count=interrupted)
        _SUBMIT_TASK_STORE_READY = True


def _cleanup_submit_task_temp_path(file_path: str) -> None:
    path = str(file_path or "").strip()
    if not path:
        return
    try:
        if os.path.isfile(path):
            os.remove(path)
    except Exception:
        pass
    try:
        cleanup_empty_dirs(os.path.dirname(path), TMP_SUBMIT_TASK_DIR)
    except Exception:
        pass


def _cleanup_submit_task_payload_files(payload: Any) -> None:
    if not isinstance(payload, dict):
        return
    _cleanup_submit_task_temp_path(str(payload.get("uploaded_file_path", "")).strip())


def _persist_submit_task_upload(task_id: str, filename: str, content: bytes) -> str:
    if not content:
        return ""
    directory = os.path.join(TMP_SUBMIT_TASK_DIR, sanitize_path_component(task_id, "submit-task"))
    os.makedirs(directory, exist_ok=True)
    path = os.path.join(directory, sanitize_filename(filename or "artifact.bin"))
    with open(path, "wb") as out:
        out.write(content)
    return path


def _load_submit_task_uploaded_content(payload: Dict[str, Any]) -> bytes:
    if not isinstance(payload, dict):
        return b""
    file_path = str(payload.get("uploaded_file_path", "")).strip()
    if not file_path:
        return b""
    if not os.path.exists(file_path):
        raise FileNotFoundError("任务关联的上传文件不存在，请重新提交")
    with open(file_path, "rb") as file:
        return file.read()


def _cleanup_submit_tasks() -> None:
    _ensure_submit_task_runtime_ready()
    for file_path in db_cleanup_submit_tasks(SUBMIT_TASK_TTL_SECONDS):
        _cleanup_submit_task_temp_path(file_path)
    now_ts = time.time()
    with _SUBMIT_TASKS_LOCK:
        stale_ids = []
        for task_id, task in _SUBMIT_TASKS.items():
            finished_at = task.get("finished_at_ts")
            if finished_at and now_ts - float(finished_at) > SUBMIT_TASK_TTL_SECONDS:
                stale_ids.append(task_id)
        for task_id in stale_ids:
            _SUBMIT_TASKS.pop(task_id, None)


def _create_submit_task(payload: Dict[str, Any], task_id: Optional[str] = None) -> str:
    _ensure_submit_task_runtime_ready()
    _cleanup_submit_tasks()
    current_task_id = str(task_id or f"submit-{uuid1()}").strip()
    task_data = {
        "task_id": current_task_id,
        "status": "queued",
        "progress": "任务已创建，等待执行",
        "created_at": now_iso(),
        "started_at": "",
        "finished_at": "",
        "created_at_ts": time.time(),
        "finished_at_ts": 0.0,
        "payload": payload if isinstance(payload, dict) else {},
        "result": None,
        "error": "",
    }
    with _SUBMIT_TASKS_LOCK:
        _SUBMIT_TASKS[current_task_id] = task_data
    db_create_submit_task(task_data)
    return current_task_id


def _update_submit_task(task_id: str, **kwargs: Any) -> None:
    _ensure_submit_task_runtime_ready()
    with _SUBMIT_TASKS_LOCK:
        node = _SUBMIT_TASKS.get(task_id)
        if node is None:
            task_in_memory = False
        else:
            node.update(kwargs)
            task_in_memory = True
    stored = db_update_submit_task(task_id, **kwargs)
    if (not task_in_memory) and stored is not None:
        with _SUBMIT_TASKS_LOCK:
            _SUBMIT_TASKS[task_id] = stored


def _submit_artifact_web_internal(
    student_name: str,
    student_class: str,
    student_id: str,
    project_name: str,
    artifact_type: str,
    competition_template: str,
    project_type: str,
    project_id: Optional[str],
    manual_text: str,
    uploaded_file_name: str,
    uploaded_file_content: bytes,
) -> Dict[str, Any]:
    extracted = ""
    file_name = f"{project_name}.txt"
    if uploaded_file_name:
        file_name = uploaded_file_name
        extracted = extract_file_text(file_name, uploaded_file_content)
    merged = (str(extracted or "") + "\n" + str(manual_text or "")).strip()

    payload = SubmitArtifactRequest(
        project_id=(project_id or "").strip() or None,
        student_info=StudentInfoInput(name=student_name, **{"class": student_class}, student_id=student_id),
        artifact_info=ArtifactInfoInput(
            project_name=project_name,
            artifact_type=artifact_type,
            file_name=file_name,
            file_content=merged,
            track="所有赛道",
            competition_template=normalize_competition_template(competition_template),
            project_type=_normalize_project_type(project_type),
        ),
        conversation_history=[]
    )
    result = submit_artifact(payload)
    if result.get("code") == 200 and uploaded_file_name and uploaded_file_content:
        data = result.get("data", {})
        resolved_project_id = str(data.get("project_id", "")).strip()
        version = int(data.get("version", 0) or 0)
        if resolved_project_id and version:
            try:
                artifact_meta = save_uploaded_artifact(resolved_project_id, version, uploaded_file_name, uploaded_file_content)
                submissions = load_submissions()
                record = get_target_record(submissions, resolved_project_id, version)
                if record is not None:
                    record.setdefault("artifact_info", {}).update(artifact_meta)
                    ensure_metadata(record)
                    save_submissions(submissions)
            except Exception as exc:
                log_action("system", "save_uploaded_artifact", "failed", str(exc))
    return result


def _run_submit_task(task_id: str) -> None:
    with _SUBMIT_TASKS_LOCK:
        task = dict(_SUBMIT_TASKS.get(task_id, {}))
    if not task:
        task = db_get_submit_task(task_id) or {}
    if not task:
        return
    payload = dict(task.get("payload", {})) if isinstance(task.get("payload", {}), dict) else {}
    _update_submit_task(task_id, status="running", progress="正在解析文件并执行分析", started_at=now_iso())
    try:
        uploaded_file_content = _load_submit_task_uploaded_content(payload)
        result = _submit_artifact_web_internal(
            student_name=str(payload.get("student_name", "")),
            student_class=str(payload.get("student_class", "")),
            student_id=str(payload.get("student_id", "")),
            project_name=str(payload.get("project_name", "")),
            artifact_type=str(payload.get("artifact_type", "BusinessPlan")),
            competition_template=str(payload.get("competition_template", "innovation_entrepreneurship")),
            project_type=str(payload.get("project_type", "")),
            project_id=payload.get("project_id"),
            manual_text=str(payload.get("manual_text", "")),
            uploaded_file_name=str(payload.get("uploaded_file_name", "")),
            uploaded_file_content=uploaded_file_content,
        )
    except Exception as exc:
        _cleanup_submit_task_payload_files(payload)
        _update_submit_task(
            task_id,
            status="failed",
            progress="任务执行失败",
            error=str(exc),
            payload=None,
            finished_at=now_iso(),
            finished_at_ts=time.time(),
        )
        return

    _cleanup_submit_task_payload_files(payload)
    if result.get("code") == 200:
        _update_submit_task(
            task_id,
            status="done",
            progress="分析完成",
            result=result,
            error="",
            payload=None,
            finished_at=now_iso(),
            finished_at_ts=time.time(),
        )
    else:
        _update_submit_task(
            task_id,
            status="failed",
            progress="任务执行失败",
            result=result,
            error=str(result.get("msg", "提交失败")),
            payload=None,
            finished_at=now_iso(),
            finished_at_ts=time.time(),
        )


def validate_submit_payload(payload: SubmitArtifactRequest) -> Optional[str]:
    missing = []
    if not payload.student_info.name.strip():
        missing.append("学生姓名")
    if not payload.student_info.class_name.strip():
        missing.append("班级")
    if not payload.student_info.student_id.strip():
        missing.append("学号")
    if not payload.artifact_info.project_name.strip():
        missing.append("项目名称")
    if not payload.artifact_info.file_name.strip():
        missing.append("文件名")
    if not payload.artifact_info.file_content.strip():
        missing.append("商业计划书内容")
    if missing:
        return "/".join(missing) + "不能为空"
    if payload.project_id:
        candidate = payload.project_id.strip()
        if not re.match(r"^[A-Za-z0-9][A-Za-z0-9_-]{3,63}$", candidate):
            return "项目ID格式不合法（仅支持字母/数字/下划线/短横线，长度4-64）"
    return None


@app.post("/team/create", summary="创建团队")
def create_team(team: TeamInfo = Body(...)):
    _load_teams()
    if team.team_id in _TEAMS:
        return err(400, "团队ID已存在")
    if not str(team.created_at or "").strip():
        team.created_at = now_iso()
    _TEAMS[team.team_id] = team
    _save_teams()
    _add_team_activity(team.team_id, "创建团队", "system", f"团队 {team.team_name} 已创建")
    return ok(team, "团队创建成功")

@app.post("/team/join", summary="加入团队")
def join_team(team_id: str = Body(...), student_id: str = Body(...)):
    _load_teams()
    if team_id not in _TEAMS:
        return err(404, "团队不存在")
    team = _TEAMS[team_id]
    if student_id not in team.members:
        team.members.append(student_id)
        _save_teams()
        _add_team_activity(team_id, "成员加入", student_id, f"成员 {student_id} 已加入团队")
    return ok(team, "加入团队成功")

@app.post("/team/assign_role", summary="分配角色")
def assign_role(team_id: str = Body(...), student_id: str = Body(...), role: str = Body(...)):
    _load_teams()
    if team_id not in _TEAMS:
        return err(404, "团队不存在")
    team = _TEAMS[team_id]
    if student_id not in team.members:
        return err(400, "学生不在团队中")
    team.roles[student_id] = role
    _save_teams()
    _add_team_activity(team_id, "角色分配", "system", f"成员 {student_id} 被设置为 {role}")
    return ok(team, "角色分配成功")

@app.get("/team/info/{team_id}", summary="获取团队信息")
def get_team_info(team_id: str):
    _load_teams()
    if team_id not in _TEAMS:
        return err(404, "团队不存在")
    return ok(_TEAMS[team_id])

_TEAM_MESSAGES: Dict[str, List[Dict[str, str]]] = {}

def _team_message_bucket_key(team_id: str, project_id: str = "") -> str:
    tid = str(team_id or "").strip()
    pid = str(project_id or "").strip()
    return f"{tid}::{pid}" if pid else tid

@app.post("/team/send_message", summary="发送团队消息")
def send_team_message(
    team_id: str = Body(...),
    student_id: str = Body(...),
    content: str = Body(...),
    project_id: str = Body(default=""),
):
    _load_teams()
    if team_id not in _TEAMS:
        return err(404, "团队不存在")
    if student_id not in _TEAMS[team_id].members:
        return err(400, "学生不在团队中")

    bucket_key = _team_message_bucket_key(team_id, project_id)
    if bucket_key not in _TEAM_MESSAGES:
        _TEAM_MESSAGES[bucket_key] = []

    msg = {
        "student_id": student_id,
        "content": content,
        "timestamp": now_iso(),
        "project_id": str(project_id or "").strip(),
    }
    _TEAM_MESSAGES[bucket_key].append(msg)
    detail = content[:120]
    if str(project_id or "").strip():
        detail = f"[项目 {project_id}] {detail}"
    _add_team_activity(team_id, "团队消息", student_id, detail, project_id=project_id)
    return ok(msg, "消息发送成功")

@app.get("/team/messages/{team_id}", summary="获取团队消息")
def get_team_messages(team_id: str, project_id: str = Query(default="")):
    bucket_key = _team_message_bucket_key(team_id, project_id)
    return ok(_TEAM_MESSAGES.get(bucket_key, []))

@app.get("/team/info_by_project/{project_id}", summary="根据项目ID获取团队信息")
def get_team_by_project(project_id: str):
    """根据项目ID查找关联的团队信息"""
    _load_teams()
    for team_id, team in _TEAMS.items():
        if project_id in team.project_ids:
            members_detail = []
            for member_id in team.members:
                members_detail.append({
                    "student_id": member_id,
                    "name": member_id,
                    "role": team.roles.get(member_id, "成员")
                })
            recent_activities = [
                item for item in (team.activity_log or [])
                if str(item.get("project_id", "")).strip() == str(project_id or "").strip()
            ][-5:]
            activity_summary = "、".join([f"{a.get('action', '')}" for a in recent_activities]) if recent_activities else "暂无动态"
            return ok({
                "team_id": team.team_id,
                "team_name": team.team_name,
                "members": members_detail,
                "roles": team.roles,
                "project_ids": team.project_ids,
                "created_at": team.created_at,
                "activity_summary": activity_summary,
                "recent_activities": recent_activities
            })
    return ok(None)

@app.post("/team/link_project", summary="关联项目到团队")
def link_project_to_team(team_id: str = Body(...), project_id: str = Body(...)):
    """将项目关联到团队"""
    _load_teams()
    if team_id not in _TEAMS:
        return err(404, "团队不存在")
    team = _TEAMS[team_id]
    if project_id not in team.project_ids:
        team.project_ids.append(project_id)
        _add_team_activity(team_id, "关联项目", "system", f"项目 {project_id} 已关联到团队", project_id=project_id)
    return ok({"team_id": team_id, "project_id": project_id}, "项目关联成功")

@app.get("/team/list", summary="获取所有团队列表")
def list_teams():
    """获取所有团队列表"""
    _load_teams()
    teams = []
    for team_id, team in _TEAMS.items():
        teams.append({
            "team_id": team.team_id,
            "team_name": team.team_name,
            "member_count": len(team.members),
            "project_count": len(team.project_ids),
            "created_at": team.created_at
        })
    return ok({"teams": teams, "count": len(teams)})

@app.post("/team/update_role", summary="更新成员角色")
def update_member_role(team_id: str = Body(...), student_id: str = Body(...), role: str = Body(...)):
    """更新团队成员角色（教师调用）"""
    _load_teams()
    if team_id not in _TEAMS:
        return err(404, "团队不存在")
    team = _TEAMS[team_id]
    if student_id not in team.members:
        return err(400, "学生不在团队中")
    old_role = team.roles.get(student_id, "成员")
    team.roles[student_id] = role
    _add_team_activity(team_id, "角色变更", student_id, f"角色从 {old_role} 变更为 {role}")
    return ok({"team_id": team_id, "student_id": student_id, "old_role": old_role, "new_role": role}, "角色更新成功")

@app.post("/team/remove_member", summary="移除团队成员")
def remove_team_member(team_id: str = Body(...), student_id: str = Body(...)):
    """从团队中移除成员"""
    _load_teams()
    if team_id not in _TEAMS:
        return err(404, "团队不存在")
    team = _TEAMS[team_id]
    if student_id in team.members:
        team.members.remove(student_id)
        if student_id in team.roles:
            del team.roles[student_id]
        _add_team_activity(team_id, "成员移除", student_id, f"成员 {student_id} 已移除")
        _save_teams()
    return ok({"team_id": team_id, "student_id": student_id}, "成员移除成功")

@app.get("/team/activities/{team_id}", summary="获取团队活动日志")
def get_team_activities(team_id: str, limit: int = Query(default=20), project_id: str = Query(default="")):
    """获取团队活动日志"""
    _load_teams()
    if team_id not in _TEAMS:
        return err(404, "团队不存在")
    team = _TEAMS[team_id]
    rows = team.activity_log or []
    pid = str(project_id or "").strip()
    if pid:
        rows = [item for item in rows if str(item.get("project_id", "")).strip() == pid]
    activities = rows[-limit:] if rows else []
    return ok({
        "team_id": team_id,
        "activities": activities,
        "total": len(rows)
    })

@app.post("/team/share_version", summary="共享项目版本到团队")
def share_version_to_team(
    team_id: str = Body(...),
    project_id: str = Body(...),
    version: int = Body(...),
    shared_by: str = Body(...),
    note: str = Body(default="")
):
    """将项目版本共享到团队成员"""
    _load_teams()
    if team_id not in _TEAMS:
        return err(404, "团队不存在")
    submissions = load_submissions()
    record = get_target_record(submissions, project_id, version)
    if record is None:
        return err(400, "项目版本不存在")
    _add_team_activity(
        team_id,
        "共享版本",
        shared_by,
        f"共享了项目 {project_id} V{version}{'：' + note if note else ''}",
        project_id=project_id,
    )
    return ok({"team_id": team_id, "project_id": project_id, "version": version, "shared_by": shared_by}, "版本共享成功")

@app.post("/team/share_evidence", summary="共享证据到团队")
def share_evidence_to_team(
    team_id: str = Body(...),
    project_id: str = Body(...),
    evidence_id: str = Body(...),
    shared_by: str = Body(...),
    note: str = Body(default="")
):
    """将证据共享到团队成员"""
    _load_teams()
    if team_id not in _TEAMS:
        return err(404, "团队不存在")
    _add_team_activity(
        team_id,
        "共享证据",
        shared_by,
        f"共享了证据 {evidence_id}{'：' + note if note else ''}",
        project_id=project_id,
    )
    return ok({"team_id": team_id, "evidence_id": evidence_id, "shared_by": shared_by}, "证据共享成功")

@app.post("/team/share_feedback", summary="共享反馈到团队")
def share_feedback_to_team(
    team_id: str = Body(...),
    project_id: str = Body(...),
    version: int = Body(...),
    shared_by: str = Body(...),
    note: str = Body(default="")
):
    """将教师反馈共享到团队成员"""
    _load_teams()
    if team_id not in _TEAMS:
        return err(404, "团队不存在")
    _add_team_activity(
        team_id,
        "共享反馈",
        shared_by,
        f"共享了项目 {project_id} V{version} 的教师反馈{'：' + note if note else ''}",
        project_id=project_id,
    )
    return ok({"team_id": team_id, "project_id": project_id, "version": version}, "反馈共享成功")

@app.post("/team/evaluate_collaboration", summary="评估团队协作质量")
def evaluate_team_collaboration(payload: dict = Body(...)):
    """教师评估团队协作质量"""
    team_id = payload.get("team_id", "").strip()
    if not team_id:
        return err(400, "team_id不能为空")
    _load_teams()
    if team_id not in _TEAMS:
        return err(404, "团队不存在")
    team = _TEAMS[team_id]
    activity_count = len(team.activity_log) if team.activity_log else 0
    member_count = len(team.members)
    project_count = len(team.project_ids)
    collaboration_score = min(10.0, (activity_count * 0.5) + (member_count * 1.5) + (project_count * 2.0))
    return ok({
        "team_id": team_id,
        "team_name": team.team_name,
        "member_count": member_count,
        "project_count": project_count,
        "activity_count": activity_count,
        "collaboration_score": round(collaboration_score, 2),
        "evaluation": "优秀" if collaboration_score >= 8 else "良好" if collaboration_score >= 6 else "一般" if collaboration_score >= 4 else "待改进"
    })


@app.post("/team/evaluate", summary="兼容别名：评估团队协作质量")
def evaluate_team_collaboration_alias(payload: dict = Body(...)):
    return evaluate_team_collaboration(payload)


@app.get("/notifications", summary="查询通知")
def get_notifications(
    audience: str = Query(...),
    student_id: Optional[str] = Query(default=None),
    limit: int = Query(default=20),
):
    role = str(audience or "").strip().lower()
    if role not in {"student", "teacher"}:
        return err(400, "audience 仅支持 student 或 teacher")
    if role == "student" and not str(student_id or "").strip():
        return err(400, "student 通知必须提供 student_id")
    rows = _list_notifications(role, student_id=str(student_id or "").strip(), limit=limit)
    return ok({"rows": rows, "count": len(rows)})

@app.post("/submit_artifact", summary="提交BP并执行超图校验+Agent+评分")
def submit_artifact(payload: SubmitArtifactRequest = Body(...)):
    error = validate_submit_payload(payload)
    if error:
        return err(400, error)

    submissions = load_submissions()
    signature = build_signature(payload.student_info.student_id, payload.artifact_info.project_name)
    matched = [
        item for item in submissions
        if build_signature(item["student_info"]["student_id"], item["artifact_info"]["project_name"]) == signature
    ]
    provided_project_id = payload.project_id.strip() if payload.project_id else ""
    if provided_project_id:
        by_project_id = get_project_records(submissions, provided_project_id)
        if by_project_id:
            latest_by_id = max(by_project_id, key=lambda item: item["artifact_info"]["version"])
            same_student = latest_by_id["student_info"]["student_id"] == payload.student_info.student_id.strip()
            same_project_name = latest_by_id["artifact_info"]["project_name"] == payload.artifact_info.project_name.strip()
            if not (same_student and same_project_name):
                return err(400, "项目ID已存在且不属于当前学生项目，请检查")
            project_id = provided_project_id
            version = latest_by_id["artifact_info"]["version"] + 1
        elif matched:
            latest = max(matched, key=lambda item: item["artifact_info"]["version"])
            if latest["project_id"] != provided_project_id:
                return err(400, f"你已有项目ID：{latest['project_id']}，请使用该ID继续提交")
            project_id = provided_project_id
            version = latest["artifact_info"]["version"] + 1
        else:
            project_id = provided_project_id
            version = 1
    elif matched:
        latest = max(matched, key=lambda item: item["artifact_info"]["version"])
        project_id = latest["project_id"]
        version = latest["artifact_info"]["version"] + 1
    else:
        project_id = str(uuid1())
        version = 1

    existing_rows = get_project_records(submissions, project_id) if project_id else []
    latest_project_record = None
    if existing_rows:
        latest_project_record = max(
            existing_rows,
            key=lambda item: (
                int((item.get("artifact_info", {}) if isinstance(item.get("artifact_info", {}), dict) else {}).get("version", 0) or 0),
                str((item.get("artifact_info", {}) if isinstance(item.get("artifact_info", {}), dict) else {}).get("submit_time", "")),
            ),
        )
    project_type = _normalize_project_type(payload.artifact_info.project_type)
    if not project_type and latest_project_record is not None:
        project_type = _record_project_type(latest_project_record)
    project_type_label = _project_type_label(project_type)
    project_type_updated_at = now_iso() if project_type else ""
    if project_type and existing_rows:
        for row in existing_rows:
            artifact_info = row.setdefault("artifact_info", {})
            if isinstance(artifact_info, dict):
                _set_artifact_project_type_fields(
                    artifact_info,
                    project_type,
                    source="project_submission",
                    updated_at=project_type_updated_at,
                )

    text = payload.artifact_info.file_content.strip()
    track = "所有赛道"
    history = [{"role": row.role, "content": row.content} for row in payload.conversation_history]

    analysis_text, text_digest = get_analysis_text(text)
    issues = dedupe_issues(checker.check_consistency({"text": analysis_text, "track": track, "project_type": project_type}))
    infer_error = ""
    if not issues:
        inferred, infer_error = infer_consistency_issues_from_rules(
            analysis_text=analysis_text,
            text_digest=text_digest,
            source_text=text,
            limit=3,
            project_type=project_type,
        )
        issues = inferred
    if not issues:
        issues = [build_minimum_consistency_issue(text_digest=text_digest, reason=infer_error or "规则检索未返回命中")]
    top_issues, top_issue_llm_error = retrieve_top_consistency_issues(
        analysis_text=analysis_text,
        issues=issues,
        text_digest=text_digest,
        source_text=text,
    )
    focused_issues = top_issues if top_issues else issues[:3]
    fix_suggestions_detail = build_fix_suggestions_detail(focused_issues)
    hypergraph_view = build_hypergraph_view(analysis_text, issues, project_type=project_type)
    competition_template = normalize_competition_template(payload.artifact_info.competition_template)
    score = scorer.score(
        text=analysis_text,
        issues=issues,
        evidence_relations=[],
        competition_template_id=competition_template,
        project_type=project_type,
    )
    dimension_reasoning, dimension_reason_llm_error = build_dimension_reasoning(
        analysis_text=analysis_text,
        issues=issues,
        score_snapshot=score,
        text_digest=text_digest,
        source_text=text,
    )
    if dimension_reasoning:
        score["dimension_reasoning"] = dimension_reasoning
        for detail in score.get("dimension_details", []):
            if not isinstance(detail, dict):
                continue
            name = str(detail.get("name", "")).strip()
            detail["llm_reason"] = dimension_reasoning.get(name, "")
    score = enrich_dimension_details_for_display(
        analysis_text=analysis_text,
        score_snapshot=score,
        issues=issues,
        source_text=text,
    )
    ig_form = build_information_gain_form(
        text,
        issues=focused_issues,
        score_snapshot=score,
    )
    claim_verification_alerts = _build_claim_verification_alerts(text)
    diagnostic_trace = build_diagnostic_trace(hypergraph_view, issues, score)
    next_step = generate_next_step_advice(
        artifact_content=text,
        issues=focused_issues,
        initial_score=score,
        fix_suggestions_detail=fix_suggestions_detail,
        text_digest=text_digest,
    )
    next_step_advice = str(next_step.get("content", "")).strip()
    next_step_llm_error = str(next_step.get("llm_error", "")).strip()
    history_with_agent = history

    record = {
        "project_id": project_id,
        "student_info": {
            "name": payload.student_info.name.strip(),
            "class": payload.student_info.class_name.strip(),
            "student_id": payload.student_info.student_id.strip()
        },
        "artifact_info": {
            "project_name": payload.artifact_info.project_name.strip(),
            "artifact_type": payload.artifact_info.artifact_type.strip(),
            "track": track,
            "competition_template": competition_template,
            "competition_name": str(get_competition_template_meta(competition_template).get("name", "")).strip(),
            "project_type": project_type,
            "project_type_label": project_type_label,
            "project_type_source": "project_submission" if project_type else "",
            "project_type_updated_at": project_type_updated_at,
            "file_name": payload.artifact_info.file_name.strip(),
            "file_content": text,
            "submit_time": now_iso(),
            "version": version
        },
        "conversation_history": history_with_agent,
        "system_output": {
            "consistency_issues": issues,
            "consistency_issues_top3": focused_issues,
            "consistency_top3_llm_error": top_issue_llm_error,
            "consistency_infer_llm_error": infer_error,
            "next_step_advice": next_step_advice,
            "coach_response": next_step_advice,
            "next_step_llm_error": next_step_llm_error,
            "next_step_grounding": next_step.get("grounding", {}) if isinstance(next_step.get("grounding", {}), dict) else {},
            "initial_score": score,
            "hypergraph_view": hypergraph_view,
            "diagnostic_trace": diagnostic_trace,
            "information_gain_form": ig_form,
            "claim_verification_alerts": claim_verification_alerts,
            "dimension_reasoning_llm_error": dimension_reason_llm_error,
            "fix_suggestions_detail": fix_suggestions_detail
        },
        "evidence_relation": [],
        "hypergraph_info": build_hypergraph_info(issues),
        "kg_relation_info": build_kg_relation_info(issues),
        "teacher_feedback": {
            "feedback_content": "",
            "final_score": 0.0,
            "design_score": 0.0,
            "design_weight": 0.08,
            "design_bonus_100": 0.0,
            "dimension_scores": {},
            "auto_total_100": 0.0,
            "teacher_total_100": 0.0,
            "adjusted_total_100": 0.0,
            "design_comment": "",
            "feedback_time": ""
        }
    }
    ensure_metadata(record)
    submissions.append(record)
    save_submissions(submissions)
    broken_edges = [
        str(item.get("hyperedge_type", "")).strip()
        for item in (hypergraph_view.get("closure", []) if isinstance(hypergraph_view.get("closure", []), list) else [])
        if isinstance(item, dict) and str(item.get("status", "")).strip() != "closed"
    ]
    _record_learning_trajectory(
        student_id=payload.student_info.student_id.strip(),
        student_name=payload.student_info.name.strip(),
        class_name=payload.student_info.class_name.strip(),
        project_id=project_id,
        project_name=payload.artifact_info.project_name.strip(),
        version=version,
        source_agent="system",
        workflow_mode="submit",
        workflow_label="项目提交",
        node_label="项目提交",
        task_label="提交项目版本",
        question=f"提交《{payload.artifact_info.project_name.strip()}》V{version}",
        answer=next_step_advice,
        evidence=[
            *[f"{str(item.get('rule_id', '')).strip()} {str(item.get('name', '')).strip()}".strip() for item in focused_issues[:3] if isinstance(item, dict)],
            *[f"断裂超边：{name}" for name in broken_edges[:3]],
        ],
        result_status="success",
        metadata={
            "weighted_total_100": float(score.get("weighted_total_100", 0.0) or 0.0),
            "issue_count": len(issues),
            "broken_edge_count": len(broken_edges),
        },
    )
    linked_team_ids = _sync_project_to_student_teams(
        student_id=payload.student_info.student_id.strip(),
        student_name=payload.student_info.name.strip(),
        project_id=project_id,
        project_name=payload.artifact_info.project_name.strip(),
        version=version,
    )
    if version <= 1:
        teacher_message = f"新提交了《{payload.artifact_info.project_name.strip()}》项目，学生：{payload.student_info.name.strip()}，当前版本 V{version}。"
        event_type = "project_submitted"
    else:
        teacher_message = f"《{payload.artifact_info.project_name.strip()}》已更新到 V{version}，学生：{payload.student_info.name.strip()}。"
        event_type = "project_version_updated"
    _append_notification(
        audience="teacher",
        message=teacher_message,
        event_type=event_type,
        project_id=project_id,
        version=version,
        student_id=payload.student_info.student_id.strip(),
        project_name=payload.artifact_info.project_name.strip(),
        metadata={
            "student_name": payload.student_info.name.strip(),
            "class_name": payload.student_info.class_name.strip(),
            "team_ids": linked_team_ids,
        },
    )
    _schedule_auto_backup()
    log_action(payload.student_info.student_id, "submit_artifact", "success", f"{project_id}/v{version}")
    return ok(
        {
            "project_id": project_id,
            "version": version,
            "project_type": project_type,
            "project_type_label": project_type_label,
            "consistency_issues": issues,
            "consistency_issues_top3": focused_issues,
            "consistency_top3_llm_error": top_issue_llm_error,
            "consistency_infer_llm_error": infer_error,
            "next_step_advice": next_step_advice,
            "coach_response": next_step_advice,
            "next_step_llm_error": next_step_llm_error,
            "next_step_grounding": next_step.get("grounding", {}) if isinstance(next_step.get("grounding", {}), dict) else {},
            "initial_score": score,
            "information_gain_form": ig_form,
            "dimension_reasoning_llm_error": dimension_reason_llm_error,
            "hypergraph_info": record["hypergraph_info"],
            "kg_relation_info": record["kg_relation_info"],
            "conversation_history": history_with_agent,
            "fix_suggestions_detail": fix_suggestions_detail,
            "claim_verification_alerts": claim_verification_alerts,
            "text_digest": text_digest,
            "hypergraph_view": hypergraph_view,
            "diagnostic_trace": diagnostic_trace
        },
        "提交成功"
    )


@app.post("/submit_artifact_web", summary="Web端提交项目（支持文件上传）")
async def submit_artifact_web(
    student_name: str = Form(...),
    student_class: str = Form(...),
    student_id: str = Form(...),
    project_name: str = Form(...),
    artifact_type: str = Form("BusinessPlan"),
    competition_template: str = Form("innovation_entrepreneurship"),
    project_type: str = Form(""),
    project_id: Optional[str] = Form(default=None),
    manual_text: str = Form(default=""),
    file: Optional[UploadFile] = File(default=None),
):
    uploaded_file_name = ""
    uploaded_file_content = b""
    if file is not None:
        uploaded_file_name = file.filename or f"{project_name}.txt"
        try:
            uploaded_file_content = await _read_upload_bytes_with_limit(file)
        except ValueError as exc:
            return err(400, str(exc))
    return _submit_artifact_web_internal(
        student_name=student_name,
        student_class=student_class,
        student_id=student_id,
        project_name=project_name,
        artifact_type=artifact_type,
        competition_template=competition_template,
        project_type=project_type,
        project_id=project_id,
        manual_text=manual_text,
        uploaded_file_name=uploaded_file_name,
        uploaded_file_content=uploaded_file_content,
    )


@app.post("/submit_artifact_web_async", summary="Web端异步提交项目（返回任务ID）")
async def submit_artifact_web_async(
    student_name: str = Form(...),
    student_class: str = Form(...),
    student_id: str = Form(...),
    project_name: str = Form(...),
    artifact_type: str = Form("BusinessPlan"),
    competition_template: str = Form("innovation_entrepreneurship"),
    project_type: str = Form(""),
    project_id: Optional[str] = Form(default=None),
    manual_text: str = Form(default=""),
    file: Optional[UploadFile] = File(default=None),
):
    uploaded_file_name = ""
    uploaded_file_path = ""
    if file is not None:
        uploaded_file_name = file.filename or f"{project_name}.txt"
        try:
            uploaded_file_content = await _read_upload_bytes_with_limit(file)
        except ValueError as exc:
            return err(400, str(exc))
    else:
        uploaded_file_content = b""

    task_id = f"submit-{uuid1()}"
    if uploaded_file_name and uploaded_file_content:
        uploaded_file_path = _persist_submit_task_upload(task_id, uploaded_file_name, uploaded_file_content)

    task_id = _create_submit_task(
        {
            "student_name": student_name,
            "student_class": student_class,
            "student_id": student_id,
            "project_name": project_name,
            "artifact_type": artifact_type,
            "competition_template": normalize_competition_template(competition_template),
            "project_type": _normalize_project_type(project_type),
            "project_id": (project_id or "").strip() or None,
            "manual_text": manual_text,
            "uploaded_file_name": uploaded_file_name,
            "uploaded_file_path": uploaded_file_path,
        },
        task_id=task_id,
    )
    _SUBMIT_TASK_EXECUTOR.submit(_run_submit_task, task_id)
    return ok({"task_id": task_id, "status": "queued", "progress": "任务已创建，后台分析中..."}, "任务已创建")


@app.get("/submit_task/{task_id}", summary="查询异步提交任务状态")
def query_submit_task(task_id: str):
    _cleanup_submit_tasks()
    with _SUBMIT_TASKS_LOCK:
        task = dict(_SUBMIT_TASKS.get(task_id, {}))
    if not task:
        task = db_get_submit_task(task_id) or {}
    if not task:
        return err(404, "任务不存在或已过期")
    with _SUBMIT_TASKS_LOCK:
        if task_id not in _SUBMIT_TASKS and task:
            _SUBMIT_TASKS[task_id] = dict(task)
        data = {
            "task_id": task.get("task_id", task_id),
            "status": task.get("status", "unknown"),
            "progress": task.get("progress", ""),
            "created_at": task.get("created_at", ""),
            "started_at": task.get("started_at", ""),
            "finished_at": task.get("finished_at", ""),
            "error": task.get("error", ""),
        }
        if task.get("status") == "done":
            data["result"] = task.get("result")
        elif task.get("status") == "failed" and task.get("result") is not None:
            data["result"] = task.get("result")
    return ok(data)


@app.post("/diagnose", summary="项目诊断")
def diagnose(payload: DiagnoseRequest = Body(...)):
    if not payload.text.strip():
        return err(400, "项目文本不能为空")
    track = "所有赛道"
    project_type = _normalize_project_type(payload.project_type)
    competition_template = normalize_competition_template(payload.competition_template)
    source_text = payload.text.strip()
    analysis_text, text_digest = get_analysis_text(source_text)
    issues = cached(
        key=f"diag::{track}::{project_type or 'unknown'}::{hash(analysis_text)}",
        ttl=120,
        func=lambda: checker.check_consistency({"text": analysis_text, "track": track, "project_type": project_type})
    )
    deduped = dedupe_issues(issues)
    infer_error = ""
    if not deduped:
        inferred, infer_error = infer_consistency_issues_from_rules(
            analysis_text=analysis_text,
            text_digest=text_digest,
            limit=3,
            source_text=source_text,
            project_type=project_type,
        )
        deduped = inferred
    if not deduped:
        deduped = [build_minimum_consistency_issue(text_digest=text_digest, reason=infer_error or "规则检索未返回命中")]
    ordered, top_issue_llm_error = retrieve_top_consistency_issues(
        analysis_text=analysis_text,
        issues=deduped,
        text_digest=text_digest,
        source_text=source_text,
    )
    if not ordered:
        ordered = deduped[:3]
    hypergraph_view = build_hypergraph_view(analysis_text, deduped, project_type=project_type)
    fix_detail = build_fix_suggestions_detail(ordered)
    score_snapshot = scorer.score(
        text=analysis_text,
        issues=deduped,
        evidence_relations=[],
        competition_template_id=competition_template,
        project_type=project_type,
    )
    dimension_reasoning, dimension_reason_llm_error = build_dimension_reasoning(
        analysis_text=analysis_text,
        issues=deduped,
        score_snapshot=score_snapshot,
        text_digest=text_digest,
        source_text=source_text,
    )
    if dimension_reasoning:
        score_snapshot["dimension_reasoning"] = dimension_reasoning
        for detail in score_snapshot.get("dimension_details", []):
            if isinstance(detail, dict):
                detail["llm_reason"] = dimension_reasoning.get(str(detail.get("name", "")).strip(), "")
    score_snapshot = enrich_dimension_details_for_display(
        analysis_text=analysis_text,
        score_snapshot=score_snapshot,
        issues=deduped,
        source_text=source_text,
    )
    ig_form = build_information_gain_form(
        source_text,
        issues=ordered if ordered else deduped,
        score_snapshot=score_snapshot,
    )
    claim_verification_alerts = _build_claim_verification_alerts(source_text)
    diagnostic_trace = build_diagnostic_trace(hypergraph_view, deduped, score_snapshot)
    next_step = generate_next_step_advice(
        artifact_content=payload.text,
        issues=ordered,
        initial_score=score_snapshot,
        fix_suggestions_detail=fix_detail,
        text_digest=text_digest,
    )
    next_step_advice = str(next_step.get("content", "")).strip()
    merged_advice = merge_fix_and_coach_advice(fix_detail, next_step_advice)
    return ok(
        {
            "project_id": payload.project_id,
            "top_issues": ordered,
            "fix_suggestions": [item.get("fix_direction", item.get("kg_relation", {}).get("fix_strategy", "")) for item in ordered],
            "fix_suggestions_detail": fix_detail,
            "fix_advice_merged": merged_advice,
            "next_step_advice": next_step_advice,
            "next_step_llm_error": str(next_step.get("llm_error", "")).strip(),
            "next_step_grounding": next_step.get("grounding", {}) if isinstance(next_step.get("grounding", {}), dict) else {},
            "consistency_top3_llm_error": top_issue_llm_error,
            "consistency_infer_llm_error": infer_error,
            "dimension_reasoning_llm_error": dimension_reason_llm_error,
            "initial_score": score_snapshot,
            "information_gain_form": ig_form,
            "claim_verification_alerts": claim_verification_alerts,
            "text_digest": text_digest,
            "hypergraph_view": hypergraph_view,
            "diagnostic_trace": diagnostic_trace
        }
    )


@app.get("/show_hypergraph/{project_id}", summary="生成超图可视化")
def show_hypergraph(project_id: str, version: Optional[int] = Query(default=None)):
    submissions = load_submissions()
    record = get_target_record(submissions, project_id, version)
    if record is None:
        return err(400, "项目 ID 不存在，请检查")
    target_version = int(record['artifact_info']['version'])
    image_path = os.path.join(REPORT_DIR, f"hypergraph_{project_id}_v{target_version}.png")
    result = cached(
        key=f"hyper::{project_id}::{record['artifact_info']['version']}",
        ttl=120,
        func=lambda: render_hypergraph_png(
            project_id=f"{project_id}_v{record['artifact_info']['version']}",
            text=record["artifact_info"]["file_content"],
            issues=record["system_output"]["consistency_issues"],
            target_path=image_path,
        )
    )
    if not result.get("success"):
        return err(500, result.get("msg", "超图建模失败"))
    result["image_path"] = image_path
    result["view_path"] = image_path
    result["project_id"] = project_id
    result["version"] = target_version
    return ok(result)


@app.get("/hypergraph_image/{project_id}", summary="获取超图可视化图片(PNG)")
def get_hypergraph_image(project_id: str, version: Optional[int] = Query(default=None)):
    """Serve the hypergraph visualization PNG directly as an image response."""
    return _get_hypergraph_image_impl(project_id, version)


def _get_hypergraph_image_impl(project_id: str, version: Optional[int] = None):
    """Internal implementation of hypergraph image serving."""
    submissions = load_submissions()
    record = get_target_record(submissions, project_id, version)
    if record is None:
        return err(400, "项目 ID 不存在")
    target_version = int(record['artifact_info']['version'])
    image_path = os.path.join(REPORT_DIR, f"hypergraph_{project_id}_v{target_version}.png")
    if not os.path.exists(image_path):
        cached(
            key=f"hyper::{project_id}::{record['artifact_info']['version']}",
            ttl=120,
            func=lambda: render_hypergraph_png(
                project_id=f"{project_id}_v{record['artifact_info']['version']}",
                text=record["artifact_info"]["file_content"],
                issues=record["system_output"]["consistency_issues"],
                target_path=image_path,
            )
        )
    if not os.path.exists(image_path):
        return err(404, "超图图片未生成")
    return FileResponse(image_path, media_type="image/png")


@app.get("/artifact_file/{project_id}/{version}", summary="查看项目原始提交文件")
def get_artifact_file(project_id: str, version: int, download: bool = Query(default=False)):
    submissions = load_submissions()
    record = get_target_record(submissions, project_id, version)
    if record is None:
        return err(400, "项目 ID 不存在，请检查")
    artifact = record.get("artifact_info", {})
    filename = str(artifact.get("uploaded_file_name", "")).strip() or str(artifact.get("file_name", "")).strip()
    media_type = str(artifact.get("uploaded_file_media_type", "")).strip() or None
    abs_path = _resolve_uploaded_artifact_path(artifact, project_id=project_id, version=version)
    if not abs_path:
        return err(404, "当前版本未上传原始文件")
    abs_root = os.path.abspath(ARTIFACT_DIR)
    if not abs_path.startswith(abs_root):
        return err(403, "文件路径非法")
    return FileResponse(
        abs_path,
        media_type=media_type,
        filename=filename or os.path.basename(abs_path),
        content_disposition_type="attachment" if download else "inline",
    )


@app.get("/logo/{logo_name}", summary="平台入口 Logo")
def get_logo_asset(logo_name: str):
    safe_name = sanitize_filename(logo_name)
    if safe_name != logo_name:
        return err(400, "Logo 文件名非法")
    logo_root = os.path.abspath("logo")
    logo_path = os.path.abspath(os.path.join(logo_root, safe_name))
    if not logo_path.startswith(logo_root):
        return err(403, "Logo 文件路径非法")
    if not os.path.exists(logo_path):
        return err(404, "Logo 文件不存在")
    media_type = mimetypes.guess_type(logo_path)[0] or "application/octet-stream"
    return FileResponse(
        logo_path,
        media_type=media_type,
        headers={"Cache-Control": "public, max-age=86400"},
    )


@app.post("/score", summary="重新评分")
def score(payload: ScoreRequest = Body(...)):
    if payload.project_id:
        submissions = load_submissions()
        record = get_target_record(submissions, payload.project_id, payload.version)
        if record is None:
            return err(400, "项目 ID 不存在，请检查")
        access_error = _ensure_teacher_record_access(
            record,
            actor_role=payload.actor_role,
            actor_user_id=payload.actor_user_id,
            action="teacher.score",
        )
        if access_error:
            return access_error
        text = payload.text.strip() if payload.text and payload.text.strip() else record["artifact_info"]["file_content"]
        source_text = str(text).strip()
        track = "所有赛道"
        project_type = _normalize_project_type(payload.project_type) or _record_project_type(record)
        competition_template = normalize_competition_template(
            payload.competition_template or record.get("artifact_info", {}).get("competition_template", "innovation_entrepreneurship")
        )
        analysis_text, text_digest = get_analysis_text(source_text)
        record["artifact_info"]["file_content"] = text
        record["artifact_info"]["track"] = track
        record["artifact_info"]["competition_template"] = competition_template
        record["artifact_info"]["competition_name"] = str(get_competition_template_meta(competition_template).get("name", "")).strip()
        if project_type:
            _set_artifact_project_type_fields(
                record["artifact_info"],
                project_type,
                source=str(record["artifact_info"].get("project_type_source", "") or "score_request").strip(),
                updated_at=str(record["artifact_info"].get("project_type_updated_at", "") or now_iso()).strip(),
            )
        deduped = dedupe_issues(checker.check_consistency({"text": analysis_text, "track": track, "project_type": project_type}))
        infer_error = ""
        if not deduped:
            inferred, infer_error = infer_consistency_issues_from_rules(
                analysis_text=analysis_text,
                text_digest=text_digest,
                limit=3,
                source_text=source_text,
                project_type=project_type,
            )
            deduped = inferred
        if not deduped:
            deduped = [build_minimum_consistency_issue(text_digest=text_digest, reason=infer_error or "规则检索未返回命中")]
        top_issues, top_issue_llm_error = retrieve_top_consistency_issues(
            analysis_text=analysis_text,
            issues=deduped,
            text_digest=text_digest,
            source_text=source_text,
        )
        record["system_output"]["consistency_issues"] = deduped
        record["system_output"]["consistency_issues_top3"] = top_issues if top_issues else deduped[:3]
        record["system_output"]["consistency_top3_llm_error"] = top_issue_llm_error
        record["system_output"]["consistency_infer_llm_error"] = infer_error
        new_score = refresh_score(record)
        ensure_metadata(record)
        save_submissions(submissions)
        log_action("system", "score", "success", payload.project_id)
        return ok({
            "project_id": payload.project_id,
            "version": record["artifact_info"]["version"],
            "initial_score": new_score,
            "total_score": new_score["weighted_total_100"],
            "consistency_issues_top3": record["system_output"]["consistency_issues_top3"],
            "consistency_top3_llm_error": top_issue_llm_error,
            "consistency_infer_llm_error": infer_error,
        })
    if not payload.text.strip():
        return err(400, "项目文本不能为空")
    project_type = _normalize_project_type(payload.project_type)
    competition_template = normalize_competition_template(payload.competition_template)
    source_text = payload.text.strip()
    analysis_text, text_digest = get_analysis_text(source_text)
    deduped = dedupe_issues(checker.check_consistency({"text": analysis_text, "track": "所有赛道", "project_type": project_type}))
    infer_error = ""
    if not deduped:
        inferred, infer_error = infer_consistency_issues_from_rules(
            analysis_text=analysis_text,
            text_digest=text_digest,
            limit=3,
            source_text=source_text,
            project_type=project_type,
        )
        deduped = inferred
    if not deduped:
        deduped = [build_minimum_consistency_issue(text_digest=text_digest, reason=infer_error or "规则检索未返回命中")]
    score_result = scorer.score(
        text=analysis_text,
        issues=deduped,
        evidence_relations=[],
        competition_template_id=competition_template,
        project_type=project_type,
    )
    dimension_reasoning, dimension_reason_llm_error = build_dimension_reasoning(
        analysis_text=analysis_text,
        issues=deduped,
        score_snapshot=score_result,
        text_digest=text_digest,
        source_text=source_text,
    )
    if dimension_reasoning:
        score_result["dimension_reasoning"] = dimension_reasoning
        for detail in score_result.get("dimension_details", []):
            if isinstance(detail, dict):
                detail["llm_reason"] = dimension_reasoning.get(str(detail.get("name", "")).strip(), "")
    score_result = enrich_dimension_details_for_display(
        analysis_text=analysis_text,
        score_snapshot=score_result,
        issues=deduped,
        source_text=source_text,
    )
    top_issues, top_issue_llm_error = retrieve_top_consistency_issues(
        analysis_text=analysis_text,
        issues=deduped,
        text_digest=text_digest,
        source_text=source_text,
    )
    return ok(
        {
            "project_id": None,
            "version": None,
            "initial_score": score_result,
            "total_score": score_result["weighted_total_100"],
            "consistency_issues_top3": top_issues if top_issues else deduped[:3],
            "consistency_top3_llm_error": top_issue_llm_error,
            "consistency_infer_llm_error": infer_error,
            "dimension_reasoning_llm_error": dimension_reason_llm_error,
        }
    )


def _build_evidence_stats(rows: List[Dict[str, Any]]) -> Dict[str, Any]:
    status_counter = {"有效": 0, "待补充": 0, "无效": 0, "待校验": 0}
    rubric_counter: Dict[str, int] = {}
    type_counter: Dict[str, int] = {}
    for item in rows:
        status = str(item.get("verify_status", "待校验")).strip() or "待校验"
        status_counter[status] = status_counter.get(status, 0) + 1
        rubric = str(item.get("related_rubric", "")).strip() or "未关联维度"
        rubric_counter[rubric] = rubric_counter.get(rubric, 0) + 1
        evidence_type = str(item.get("evidence_type", "")).strip() or "未分类"
        type_counter[evidence_type] = type_counter.get(evidence_type, 0) + 1
    return {
        "total": len(rows),
        "status": status_counter,
        "rubric": rubric_counter,
        "type": type_counter,
    }


@app.get("/evidence/list/{project_id}", summary="查询项目证据列表与统计")
def list_evidence(project_id: str, version: Optional[int] = Query(default=None)):
    submissions = load_submissions()
    record = get_target_record(submissions, project_id, version)
    if record is None:
        return err(400, "项目 ID 不存在，请检查")
    rows = list(record.get("evidence_relation", []))
    rows.sort(key=lambda item: str(item.get("upload_time", "")), reverse=True)
    return ok(
        {
            "project_id": project_id,
            "version": int(record.get("artifact_info", {}).get("version", 0) or 0),
            "rows": rows,
            "stats": _build_evidence_stats(rows),
        }
    )


@app.post("/evidence/reverify", summary="重验项目证据")
def reverify_evidence(payload: EvidenceReverifyRequest = Body(...)):
    submissions = load_submissions()
    record = get_target_record(submissions, payload.project_id, payload.version)
    if record is None:
        return err(400, "项目 ID 不存在，请检查")

    rows = list(record.get("evidence_relation", []))
    if not rows:
        return ok({"project_id": payload.project_id, "version": int(record.get("artifact_info", {}).get("version", 0) or 0), "updated": 0, "stats": _build_evidence_stats(rows)}, "当前版本暂无证据")

    rubric_verify_map: Dict[str, str] = {}
    for dim in scorer.rubric.get("dimensions", []):
        name = str(dim.get("name", "")).strip()
        if name:
            rubric_verify_map[name] = str(dim.get("evidence_verify_standard", "")).strip()

    targets: List[Dict[str, Any]] = []
    for row in rows:
        if payload.evidence_id and str(row.get("evidence_id", "")).strip() != payload.evidence_id.strip():
            continue
        targets.append(row)
    if not targets:
        return err(400, "证据 ID 不存在，请检查")

    updated_count = 0
    for row in targets:
        verify_standard = rubric_verify_map.get(str(row.get("related_rubric", "")).strip(), "")
        verified = scorer.verify_evidence(
            evidence_text=str(row.get("content_preview", "")).strip(),
            verify_standard=verify_standard,
            evidence_type=str(row.get("evidence_type", "")).strip(),
        )
        row["verify_status"] = verified["status"]
        row["verify_result"] = verified["reason"]
        row["verify_suggestion"] = verified["suggestion"]
        row["reverify_time"] = now_iso()
        updated_count += 1

    refresh_score(record)
    ensure_metadata(record)
    save_submissions(submissions)
    _record_learning_trajectory(
        student_id=str(record.get("student_info", {}).get("student_id", "")).strip(),
        student_name=str(record.get("student_info", {}).get("name", "")).strip(),
        class_name=str(record.get("student_info", {}).get("class", "")).strip(),
        project_id=payload.project_id,
        project_name=str(record.get("artifact_info", {}).get("project_name", "")).strip(),
        version=int(record.get("artifact_info", {}).get("version", 0) or 0),
        source_agent="system",
        workflow_mode="evidence_reverify",
        workflow_label="证据重验",
        node_label="证据重验",
        task_label="刷新证据校验",
        question=f"重验证据 {payload.evidence_id or '全部证据'}",
        answer=f"共更新 {updated_count} 条证据校验结果",
        evidence=[
            f"{str(row.get('evidence_id', '')).strip()} {str(row.get('verify_status', '')).strip()}".strip()
            for row in targets[:3]
            if isinstance(row, dict)
        ],
        result_status="success",
        metadata={"updated": updated_count},
    )
    log_action("student", "reverify_evidence", "success", f"{payload.project_id}:{payload.evidence_id or 'ALL'}")
    return ok(
        {
            "project_id": payload.project_id,
            "version": int(record.get("artifact_info", {}).get("version", 0) or 0),
            "updated": updated_count,
            "stats": _build_evidence_stats(rows),
            "initial_score": record["system_output"]["initial_score"],
        }
    )


@app.post("/upload_evidence/{project_id}", summary="上传证据并自动校验")
async def upload_evidence(
    project_id: str,
    evidence_type: str = Form(...),
    related_concept: str = Form(""),
    related_rubric: str = Form("证据强度"),
    version: Optional[int] = Form(None),
    file: UploadFile = File(...)
):
    submissions = load_submissions()
    record = get_target_record(submissions, project_id, version)
    if record is None:
        return err(400, "项目 ID 不存在，请检查")

    try:
        content = await _read_upload_bytes_with_limit(file)
    except ValueError as exc:
        return err(400, str(exc))

    safe_evidence_type = sanitize_path_component(evidence_type, "evidence")
    safe_file_name = sanitize_path_component(file.filename or "evidence.bin", "evidence.bin")
    directory = os.path.join(EVIDENCE_DIR, project_id, safe_evidence_type)
    os.makedirs(directory, exist_ok=True)
    file_path = os.path.join(directory, safe_file_name)
    with open(file_path, "wb") as out:
        out.write(content)

    preview = extract_file_text(safe_file_name, content)[:2000]
    verify_standard = ""
    for dim in scorer.rubric.get("dimensions", []):
        if dim.get("name") == related_rubric:
            verify_standard = dim.get("evidence_verify_standard", "")
            break
    verify = scorer.verify_evidence(preview, verify_standard, evidence_type)
    evidence = {
        "evidence_id": "E" + datetime.now(CN_TZ).strftime("%Y%m%d%H%M%S%f"),
        "evidence_type": evidence_type,
        "file_name": safe_file_name,
        "file_path": file_path,
        "related_concept": related_concept,
        "related_rubric": related_rubric,
        "verify_status": verify["status"],
        "verify_result": verify["reason"],
        "verify_suggestion": verify["suggestion"],
        "upload_time": now_iso(),
        "content_preview": preview
    }
    record.setdefault("evidence_relation", []).append(evidence)
    refresh_score(record)
    ensure_metadata(record)
    save_submissions(submissions)
    _record_learning_trajectory(
        student_id=str(record.get("student_info", {}).get("student_id", "")).strip(),
        student_name=str(record.get("student_info", {}).get("name", "")).strip(),
        class_name=str(record.get("student_info", {}).get("class", "")).strip(),
        project_id=project_id,
        project_name=str(record.get("artifact_info", {}).get("project_name", "")).strip(),
        version=int(record.get("artifact_info", {}).get("version", 0) or 0),
        source_agent="system",
        workflow_mode="evidence_upload",
        workflow_label="证据上传",
        node_label="证据上传",
        task_label="上传证据",
        question=f"上传 {safe_file_name}",
        answer=str(verify.get("reason", "")).strip(),
        evidence=[
            f"证据类型：{evidence_type}",
            f"关联维度：{related_rubric}",
            f"校验状态：{verify.get('status', '')}",
        ],
        result_status="success",
        metadata={"evidence_id": evidence["evidence_id"]},
    )
    log_action("student", "upload_evidence", "success", f"{project_id}:{evidence['evidence_id']}")
    return ok({"project_id": project_id, "version": record["artifact_info"]["version"], "evidence": evidence, "initial_score": record["system_output"]["initial_score"]})


@app.post("/review_evidence", summary="教师审核单条证据")
def review_evidence(payload: EvidenceReviewRequest = Body(...)):
    submissions = load_submissions()
    record = get_target_record(submissions, payload.project_id, payload.version)
    if record is None:
        return err(400, "项目 ID 不存在，请检查")
    access_error = _ensure_teacher_record_access(
        record,
        actor_role=payload.actor_role,
        actor_user_id=payload.actor_user_id,
        action="teacher.review_evidence",
    )
    if access_error:
        return access_error

    found = None
    for item in record.get("evidence_relation", []):
        if item.get("evidence_id") == payload.evidence_id:
            item["verify_status"] = payload.verify_status
            item["teacher_review_note"] = payload.review_note
            item["teacher_review_time"] = now_iso()
            found = item
            break
    if found is None:
        return err(400, "证据 ID 不存在，请检查")

    refresh_score(record)
    ensure_metadata(record)
    save_submissions(submissions)
    log_action("teacher", "review_evidence", "success", f"{payload.project_id}:{payload.evidence_id}")
    return ok({"evidence": found, "initial_score": record["system_output"]["initial_score"]})


@app.post("/review_evidence_batch", summary="教师批量审核证据")
def review_evidence_batch(payload: EvidenceReviewBatchRequest = Body(...)):
    updates = []
    for item in payload.items:
        result = review_evidence(item)
        updates.append({"project_id": item.project_id, "evidence_id": item.evidence_id, "code": result["code"]})
    return ok({"updated": updates})


@app.post("/delete_evidence", summary="删除单条证据")
def delete_evidence(payload: EvidenceDeleteRequest = Body(...)):
    submissions = load_submissions()
    record = get_target_record(submissions, payload.project_id, payload.version)
    if record is None:
        return err(400, "项目 ID 不存在，请检查")

    before = len(record.get("evidence_relation", []))
    kept = []
    deleted_file = ""
    for item in record.get("evidence_relation", []):
        if item.get("evidence_id") == payload.evidence_id:
            deleted_file = item.get("file_path", "")
            continue
        kept.append(item)
    if len(kept) == before:
        return err(400, "证据 ID 不存在，请检查")
    record["evidence_relation"] = kept
    if deleted_file and os.path.exists(deleted_file):
        try:
            os.remove(deleted_file)
            cleanup_empty_dirs(os.path.dirname(deleted_file), stop_at=EVIDENCE_DIR)
        except Exception:
            pass

    refresh_score(record)
    ensure_metadata(record)
    save_submissions(submissions)
    return ok({"project_id": payload.project_id, "version": record["artifact_info"]["version"], "evidence_count": len(kept)})


@app.get("/trace_evidence/{project_id}/{dimension}", summary="证据链追溯")
def trace_evidence(project_id: str, dimension: str, version: Optional[int] = Query(default=None), export_format: Optional[str] = Query(default=None)):
    submissions = load_submissions()
    record = get_target_record(submissions, project_id, version)
    if record is None:
        return err(400, "项目 ID 不存在，请检查")
    trace = build_evidence_trace(record, dimension)
    export_path = ""
    if export_format == "excel":
        export_path = os.path.join(REPORT_DIR, f"trace_{project_id}_{dimension}.xlsx")
        export_trace_excel(trace, export_path)
    elif export_format == "pdf":
        export_path = os.path.join(REPORT_DIR, f"trace_{project_id}_{dimension}.pdf")
        export_trace_pdf(trace, export_path)
    return ok({"trace": trace, "export_path": export_path})


@app.post("/learning_coach/ask", summary="学习辅导Agent问答")
def learning_coach_ask(payload: LearningCoachRequest = Body(...)):
    session_id = (payload.session_id or "").strip() or str(uuid1())
    client_history = [{"role": row.role, "content": row.content} for row in payload.history]
    session_history = _LEARNING_SESSIONS.get(session_id, [])
    history = client_history if client_history else session_history
    question = payload.question.strip()

    boundary = _classify_boundary_input(question)
    if boundary.get("response_mode") == "boundary_guardrail":
        result = _build_boundary_response(
            question=question,
            session_id=session_id,
            history=history,
            max_turns=LEARNING_HISTORY_MAX_TURNS,
            boundary_type=str(boundary.get("boundary_type", "")).strip(),
            extra={
                "intent": "boundary_guardrail",
                "knowledge_sources": [],
                "suggestions": [],
                "llm_status": {"enabled": False, "attempted": False, "used": False, "model": "", "error": str(boundary.get("boundary_type", ""))},
            },
        )
        _LEARNING_SESSIONS[session_id] = result["history"]
        log_action("student", "learning_coach_boundary_guardrail", "success", f"{result.get('boundary_type', '')}:{question[:80]}")
        return ok(result)

    record = None
    if (payload.project_id or "").strip():
        submissions = load_submissions()
        record = get_target_record(submissions, str(payload.project_id or "").strip(), payload.version)
    student_id = str((record or {}).get("student_info", {}).get("student_id", "")).strip() or str(payload.student_id or "").strip()
    student_name = str((record or {}).get("student_info", {}).get("name", "")).strip() or str(payload.student_name or "").strip()
    class_name = str((record or {}).get("student_info", {}).get("class", "")).strip() or str(payload.class_name or "").strip()
    matched_rules = _match_intervention_rules(
        question=payload.question,
        record=record,
        student_id=student_id,
        project_id=str(payload.project_id or "").strip(),
        source_agent="learning",
    )
    workflow_mode = str(payload.workflow_mode or "default").strip() or "default"
    artifact_content = str((record or {}).get("artifact_info", {}).get("file_content", "")).strip()
    if workflow_mode != "default":
        result = ask_learning_coach_workflow(
            question=question,
            workflow_mode=workflow_mode,
            track="所有赛道",
            history=history,
            artifact_content=artifact_content,
        )
    else:
        result = ask_learning_coach(
            question=question,
            track="所有赛道",
            history=history,
            artifact_content=artifact_content,
        )
    result["answer"] = _ensure_learning_local_reference_hint(result.get("answer", ""), result.get("trace_payload", {}), question=question)
    result["answer"] = _prepend_intervention_to_answer(result.get("answer", ""), matched_rules)
    result["response_mode"] = "normal"
    result["boundary_type"] = ""
    result["intervention_rules"] = matched_rules
    updated = history + [{"role": "user", "content": question}, {"role": "assistant", "content": result.get("answer", "")}]
    updated = updated[-LEARNING_HISTORY_MAX_TURNS:]
    _LEARNING_SESSIONS[session_id] = updated
    result["session_id"] = session_id
    result["history"] = updated
    result["history_turns"] = len(updated) // 2
    _record_learning_trajectory(
        student_id=student_id,
        student_name=student_name,
        class_name=class_name,
        project_id=str(payload.project_id or "").strip(),
        project_name=str((record or {}).get("artifact_info", {}).get("project_name", "")).strip(),
        version=int(((record or {}).get("artifact_info", {}) or {}).get("version", 0) or 0),
        source_agent="learning",
        workflow_mode=workflow_mode,
        workflow_label=payload.workflow_label,
        node_label=_workflow_label(workflow_mode, payload.workflow_label, "learning"),
        task_label="学习辅导问答",
        question=question,
        answer=result.get("answer", ""),
        evidence=[
            *[str(item).strip() for item in result.get("knowledge_sources", [])[:4] if str(item).strip()],
            *[str(item).strip() for item in result.get("suggestions", [])[:2] if str(item).strip()],
        ],
        result_status="success",
        metadata={
            "history_turns": len(updated) // 2,
            "llm_used": bool((result.get("llm_status", {}) or {}).get("used", False)),
        },
    )

    log_action("student", "learning_coach_ask", "success", question[:80])
    return ok(result)


def build_project_coach_analysis_context(output: Dict[str, Any]) -> str:
    top_issues = output.get("consistency_issues_top3")
    if not isinstance(top_issues, list) or not top_issues:
        top_issues = output.get("consistency_issues", [])
    if not isinstance(top_issues, list):
        top_issues = []
    top_issues = top_issues[:5]

    score = output.get("initial_score", {}) if isinstance(output, dict) else {}
    dim_scores = score.get("dimension_scores", {}) if isinstance(score, dict) else {}
    weakest_dims = []
    if isinstance(dim_scores, dict):
        weakest_dims = sorted(
            [(str(name).strip(), float(value or 0.0)) for name, value in dim_scores.items() if str(name).strip()],
            key=lambda item: item[1],
        )[:4]
    fix_detail = output.get("fix_suggestions_detail", []) if isinstance(output, dict) else []
    if not isinstance(fix_detail, list):
        fix_detail = []
    next_step_grounding = output.get("next_step_grounding", {}) if isinstance(output, dict) else {}
    if not isinstance(next_step_grounding, dict):
        next_step_grounding = {}
    next_step = str(output.get("next_step_advice", "")).strip()
    if len(next_step) > 420:
        next_step = next_step[:420] + "\n...[截断]"
    ig_form = output.get("information_gain_form", {}) if isinstance(output.get("information_gain_form", {}), dict) else {}
    payload = {
        "top_issues": [
            {
                "rule_id": str(item.get("rule_id", "")).strip(),
                "name": str(item.get("name", "")).strip(),
                "severity": str(item.get("severity", "")).strip(),
                "reason": str(item.get("reason", "") or item.get("description", "")).strip()[:180],
            }
            for item in top_issues[:3]
            if isinstance(item, dict)
        ],
        "weakest_dimensions": [{"name": name, "score": round(value, 2)} for name, value in weakest_dims],
        "fix_suggestions_detail": [
            {
                "rule_id": str(item.get("rule_id", "")).strip(),
                "fix_direction": str(item.get("fix_direction", "")).strip()[:160],
                "actions_24h": [str(v).strip()[:80] for v in item.get("actions_24h", [])[:2]],
                "actions_72h": [str(v).strip()[:80] for v in item.get("actions_72h", [])[:2]],
            }
            for item in fix_detail[:3]
            if isinstance(item, dict)
        ],
        "next_step_grounding": {
            "weakest_dimensions": [
                {
                    "name": str(item.get("name", "")).strip(),
                    "estimated_score_5": float(item.get("estimated_score_5", 0.0) or 0.0),
                    "target_score_5": float(item.get("target_score_5", 0.0) or 0.0),
                    "missing_evidence": [str(v).strip()[:80] for v in item.get("missing_evidence", [])[:2]],
                    "fix_24h": str(item.get("fix_24h", "")).strip()[:120],
                    "project_quotes": [str(v).strip()[:120] for v in item.get("project_quotes", [])[:1]],
                }
                for item in next_step_grounding.get("weakest_dimensions", [])[:3]
                if isinstance(item, dict)
            ],
            "top_issues": [
                {
                    "rule_id": str(item.get("rule_id", "")).strip(),
                    "name": str(item.get("name", "")).strip(),
                    "severity": str(item.get("severity", "")).strip(),
                    "fix_direction": str(item.get("fix_direction", "")).strip()[:120],
                    "project_quote": str(item.get("project_quote", "")).strip()[:120],
                }
                for item in next_step_grounding.get("top_issues", [])[:3]
                if isinstance(item, dict)
            ],
            "kg_hits": [
                {
                    "type": str(item.get("type", "")).strip(),
                    "name": str(item.get("name", "")).strip(),
                    "summary": str(item.get("summary", "")).strip()[:120],
                }
                for item in next_step_grounding.get("kg_hits", [])[:4]
                if isinstance(item, dict)
            ],
        },
        "information_gain_form": {
            "completion_rate": float(ig_form.get("completion_rate", 0.0) or 0.0),
            "priority_missing_fields": [
                {
                    "key": str(item.get("key", "")).strip(),
                    "label": str(item.get("label", "")).strip(),
                    "issue": str(item.get("issue", "")).strip()[:120],
                }
                for item in ig_form.get("priority_missing_fields", [])[:3]
                if isinstance(item, dict)
            ],
            "minimum_evidence_pack": [
                str(item).strip()[:120]
                for item in ig_form.get("minimum_evidence_pack", [])[:4]
                if str(item).strip()
            ],
        },
        "next_step_advice": next_step,
    }
    return json.dumps(payload, ensure_ascii=False)


def build_competition_judge_context(output: Dict[str, Any]) -> str:
    top_issues = output.get("consistency_issues_top3")
    if not isinstance(top_issues, list) or not top_issues:
        top_issues = output.get("consistency_issues", [])
    if not isinstance(top_issues, list):
        top_issues = []
    score = output.get("initial_score", {}) if isinstance(output, dict) else {}
    dim_scores = score.get("dimension_scores", {}) if isinstance(score, dict) else {}
    dim_details = score.get("dimension_details", []) if isinstance(score, dict) else {}
    next_step = str(output.get("next_step_advice", "")).strip()
    weakest_dims = []
    if isinstance(dim_scores, dict):
        weakest_dims = sorted(
            [(str(name).strip(), float(value or 0.0)) for name, value in dim_scores.items() if str(name).strip()],
            key=lambda item: item[1],
        )[:4]
    payload = {
        "competition_template": score.get("competition_template", ""),
        "competition_name": score.get("competition_name", ""),
        "top_issues": [
            {
                "rule_id": str(item.get("rule_id", "")).strip(),
                "name": str(item.get("name", "")).strip(),
                "severity": str(item.get("severity", "")).strip(),
                "reason": str(item.get("reason", "") or item.get("description", "")).strip()[:180],
            }
            for item in top_issues[:4]
            if isinstance(item, dict)
        ],
        "weakest_dimensions": [{"name": name, "score": round(value, 2)} for name, value in weakest_dims],
        "dimension_details": [
            {
                "name": str(item.get("name", "")).strip(),
                "score": float(item.get("score", 0.0) or 0.0),
                "missing_evidence": [str(v).strip()[:80] for v in item.get("missing_evidence", [])[:2]],
            }
            for item in (dim_details[:6] if isinstance(dim_details, list) else [])
            if isinstance(item, dict)
        ],
        "next_step_advice": next_step[:600],
    }
    return json.dumps(payload, ensure_ascii=False)


def _rubric_dimension_weight_map(competition_template: str = "") -> Dict[str, float]:
    rows, _template, template_weights = scorer._resolve_dimensions_and_weights(normalize_competition_template(competition_template))
    weight_map: Dict[str, float] = {}
    for row in rows:
        name = str(row.get("name", "")).strip()
        if not name:
            continue
        weight_map[name] = max(0.0, float(template_weights.get(name, row.get("weight", 0.0)) or 0.0))
    total = sum(weight_map.values())
    if total <= 0:
        return {k: round(1.0 / max(1, len(weight_map)), 4) for k in weight_map.keys()}
    return {k: round(v / total, 6) for k, v in weight_map.items()}


def _clamp_score_10(value: Any, fallback: float = 0.0) -> float:
    try:
        number = float(value)
    except Exception:
        number = float(fallback)
    return round(max(0.0, min(10.0, number)), 2)


def _normalize_teacher_dimension_scores(
    payload_scores: Dict[str, float],
    current_scores: Dict[str, Any],
    competition_template: str = "",
) -> Dict[str, float]:
    weight_map = _rubric_dimension_weight_map(competition_template)
    normalized: Dict[str, float] = {}
    for dim_name in weight_map.keys():
        current_value = _clamp_score_10(current_scores.get(dim_name, 0.0), 0.0)
        if dim_name in payload_scores:
            normalized[dim_name] = _clamp_score_10(payload_scores.get(dim_name, current_value), current_value)
        else:
            normalized[dim_name] = current_value
    return normalized


def _calc_weighted_total_100(dimension_scores: Dict[str, float], competition_template: str = "") -> float:
    weight_map = _rubric_dimension_weight_map(competition_template)
    value = 0.0
    for dim_name, weight in weight_map.items():
        value += _clamp_score_10(dimension_scores.get(dim_name, 0.0), 0.0) * weight
    return round(value * 10.0, 2)


def _apply_teacher_feedback_to_record(record: Dict[str, Any], payload: FeedbackRequest) -> Dict[str, Any]:
    output = record.setdefault("system_output", {})
    score = output.setdefault("initial_score", {})
    current_dim_scores = score.get("dimension_scores", {})
    competition_template = normalize_competition_template(record.get("artifact_info", {}).get("competition_template", score.get("competition_template", "")))
    if not isinstance(current_dim_scores, dict):
        current_dim_scores = {}

    teacher_dim_scores = _normalize_teacher_dimension_scores(payload.dimension_scores or {}, current_dim_scores, competition_template)
    auto_total_100 = _calc_weighted_total_100({k: _clamp_score_10(v, 0.0) for k, v in current_dim_scores.items()}, competition_template)
    teacher_total_100 = _calc_weighted_total_100(teacher_dim_scores, competition_template)

    design_score = _clamp_score_10(payload.design_score, 0.0)
    design_weight = round(max(0.0, min(0.3, float(payload.design_weight or 0.0))), 3)
    design_bonus_100 = round(design_score * 10.0 * design_weight, 2)
    adjusted_total_100 = round(min(100.0, teacher_total_100 + design_bonus_100), 2)

    if payload.final_score is not None:
        explicit = float(payload.final_score)
        if explicit <= 10.0:
            explicit = explicit * 10.0
        adjusted_total_100 = round(max(0.0, min(100.0, explicit)), 2)

    score["dimension_scores"] = teacher_dim_scores
    score["weighted_total_100"] = adjusted_total_100
    score["weighted_total"] = round(adjusted_total_100 / 10.0, 2)
    details = score.get("dimension_details", [])
    if isinstance(details, list):
        for detail in details:
            if not isinstance(detail, dict):
                continue
            name = str(detail.get("name", "")).strip()
            if name in teacher_dim_scores:
                detail["score"] = teacher_dim_scores[name]

    feedback_time = now_iso()
    record["teacher_feedback"] = {
        "feedback_content": payload.feedback_content.strip(),
        "final_score": adjusted_total_100,
        "design_score": design_score,
        "design_weight": design_weight,
        "design_bonus_100": design_bonus_100,
        "dimension_scores": teacher_dim_scores,
        "auto_total_100": auto_total_100,
        "teacher_total_100": teacher_total_100,
        "adjusted_total_100": adjusted_total_100,
        "design_comment": payload.design_comment.strip(),
        "feedback_time": feedback_time,
    }
    output["teacher_adjusted_score"] = {
        "dimension_scores": teacher_dim_scores,
        "auto_total_100": auto_total_100,
        "teacher_total_100": teacher_total_100,
        "design_bonus_100": design_bonus_100,
        "adjusted_total_100": adjusted_total_100,
        "updated_at": feedback_time,
    }
    return {
        "dimension_scores": teacher_dim_scores,
        "auto_total_100": auto_total_100,
        "teacher_total_100": teacher_total_100,
        "design_bonus_100": design_bonus_100,
        "adjusted_total_100": adjusted_total_100,
    }


def _normalize_teacher_agent_name(raw: str) -> str:
    value = str(raw or "").strip().lower()
    if value in {"teacher_helper", "helper", "teacher", "教师助手", "学情分析官", "analyst"}:
        return "teacher_helper"
    if value in {"evaluator", "score", "scorer", "评分助手", "评价专员", "评价助手"}:
        return "evaluator"
    return "evaluator"


def _build_teacher_agent_context(record: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    if not isinstance(record, dict):
        return {}
    artifact = record.get("artifact_info", {})
    student = record.get("student_info", {})
    output = record.get("system_output", {})
    score = output.get("initial_score", {})
    issues = output.get("consistency_issues_top3", output.get("consistency_issues", []))
    if not isinstance(issues, list):
        issues = []
    return {
        "project_id": str(record.get("project_id", "")),
        "version": int(artifact.get("version", 0) or 0),
        "project_name": str(artifact.get("project_name", "")),
        "competition_template": str(artifact.get("competition_template", "")),
        "competition_name": str(artifact.get("competition_name", "")),
        "student_name": str(student.get("name", "")),
        "student_id": str(student.get("student_id", "")),
        "class_name": str(student.get("class", "")),
        "submit_time": str(artifact.get("submit_time", "")),
        "score_total_100": float(score.get("weighted_total_100", 0) or 0),
        "dimension_scores": score.get("dimension_scores", {}),
        "dimension_details": score.get("dimension_details", []),
        "top_issues": issues[:5],
        "next_step": str(output.get("next_step_advice", "")).strip()[:1500],
        "runtime_status": _build_record_analysis_runtime(record),
    }


ABILITY_MODE_INTERNAL_KEY = "商业推演力"
ABILITY_DIMENSIONS = ["问题洞察力", "证据论证力", ABILITY_MODE_INTERNAL_KEY, "执行迭代力", "答辩表达力"]
_ABILITY_REASON_CACHE: Dict[str, List[str]] = {}
_ABILITY_NARRATIVE_CACHE: Dict[str, Dict[str, Any]] = {}
ABILITY_SOURCE_DIMENSIONS = ["痛点发现", "证据强度", "商业逻辑", "单位经济", "团队与执行"]
ABILITY_MODE_DISPLAY_LABELS = {
    "commercial": "商业闭环力",
    "public_welfare": "公益闭环力",
    "mixed": "模式构建力",
    "unknown": "模式构建力",
}
ABILITY_PUBLIC_MODE_DIMENSION_ALIASES = {
    "商业逻辑": "服务机制",
    "证据强度": "资源与证据支撑",
    "团队与执行": "团队与执行",
}
ABILITY_ROUND_CONFIG = [
    {
        "key": "round_1_diagnosis",
        "title": "第一轮（核心价值探测）",
        "keywords": ["痛点", "用户", "客户", "需求", "场景", "价值", "人群", "谁", "为什么", "目标用户"],
        "positive_tokens": ["具体", "访谈", "用户", "场景", "频率", "痛点", "需求", "细分", "目标"],
        "negative_tokens": ["所有", "全国", "全部", "都需要", "应该会", "感觉", "大概", "差不多", "没想过"],
    },
    {
        "key": "round_2_diagnosis",
        "title": "第二轮（逻辑压力测试）",
        "keywords": ["竞争", "替代", "壁垒", "护城河", "盈利", "收入", "成本", "财务", "CAC", "LTV", "问卷", "访谈", "证据", "市场"],
        "positive_tokens": ["数据", "样本", "竞品", "成本", "收入", "转化", "留存", "CAC", "LTV", "问卷", "访谈", "替代"],
        "negative_tokens": ["没有对手", "肯定赚钱", "获客成本为0", "先不考虑", "暂时没算", "以后再说", "应该能", "估计"],
    },
    {
        "key": "round_3_diagnosis",
        "title": "第三轮（落地可行性）",
        "keywords": ["MVP", "里程碑", "团队", "资源", "执行", "试点", "上线", "合作", "计划", "第1个月", "三个月", "落地"],
        "positive_tokens": ["负责人", "时间", "里程碑", "试点", "排期", "MVP", "资源", "合作", "交付", "验收"],
        "negative_tokens": ["一步到位", "全国铺开", "马上覆盖", "先做大", "没资源", "还没想", "以后补", "暂时没有"],
    },
]
ABILITY_EVIDENCE_TOKENS = ["问卷", "访谈", "样本", "数据", "留存", "转化", "收入", "成本", "毛利", "CAC", "LTV", "TAM", "SAM", "SOM"]
ABILITY_EXECUTION_TOKENS = ["MVP", "里程碑", "负责人", "排期", "试点", "合作", "资源", "团队", "上线", "阶段", "验收"]
ABILITY_VAGUE_TOKENS = ["所有", "全部", "全国", "一定", "肯定", "感觉", "应该", "大概", "差不多", "以后再说", "暂时没想"]


def _clamp_0_10(value: float) -> float:
    return max(0.0, min(10.0, float(value)))


def _ability_mode_display_label(project_type_mix: Dict[str, Any]) -> str:
    mix = project_type_mix if isinstance(project_type_mix, dict) else {}
    dominant = str(mix.get("dominant_type", "")).strip() or "unknown"
    return ABILITY_MODE_DISPLAY_LABELS.get(dominant, ABILITY_MODE_DISPLAY_LABELS["unknown"])


def _ability_mode_focus_dimensions(project_type: str) -> List[Tuple[str, str]]:
    normalized = _normalize_project_type(project_type)
    if normalized == "public_welfare":
        return [
            (ABILITY_PUBLIC_MODE_DIMENSION_ALIASES["商业逻辑"], "商业逻辑"),
            (ABILITY_PUBLIC_MODE_DIMENSION_ALIASES["证据强度"], "证据强度"),
            (ABILITY_PUBLIC_MODE_DIMENSION_ALIASES["团队与执行"], "团队与执行"),
        ]
    return [
        ("商业逻辑", "商业逻辑"),
        ("单位经济", "单位经济"),
        ("证据强度", "证据强度"),
    ]


def _ability_mode_dimension_text(project_type: str, dim_avg: Dict[str, float]) -> str:
    rows = []
    for display_name, source_name in _ability_mode_focus_dimensions(project_type):
        rows.append(f"{display_name}均分 {float(dim_avg.get(source_name, 0.0) or 0.0):.2f}/10")
    return "，".join(rows)


def _ability_mode_basis_formula(project_type: str) -> str:
    normalized = _normalize_project_type(project_type)
    if normalized == "public_welfare":
        return "0.42*服务机制 + 0.28*资源与证据支撑 + 0.18*团队与执行 + 0.12*一致性健康度"
    return "0.62*商业逻辑 + 0.38*单位经济"


def _display_ability_labels(project_type_mix: Dict[str, Any]) -> List[str]:
    mode_label = _ability_mode_display_label(project_type_mix)
    return [mode_label if name == ABILITY_MODE_INTERNAL_KEY else name for name in ABILITY_DIMENSIONS]


def _replace_ability_mode_label(value: Any, project_type_mix: Dict[str, Any]) -> str:
    raw = str(value or "").strip()
    if not raw:
        return ""
    display_label = _ability_mode_display_label(project_type_mix)
    if display_label == ABILITY_MODE_INTERNAL_KEY:
        return raw
    return raw.replace(ABILITY_MODE_INTERNAL_KEY, display_label)


def _average_dimension_scores(rows: List[Dict[str, Any]], dimension_names: List[str]) -> Tuple[Dict[str, float], int]:
    dim_avg = {name: 0.0 for name in dimension_names}
    valid_count = 0
    for row in rows if isinstance(rows, list) else []:
        dim_map = row.get("system_output", {}).get("initial_score", {}).get("dimension_scores", {})
        if not isinstance(dim_map, dict):
            continue
        for name in dimension_names:
            dim_avg[name] += float(dim_map.get(name, 0) or 0)
        valid_count += 1
    if valid_count > 0:
        for name in dimension_names:
            dim_avg[name] = round(dim_avg[name] / valid_count, 2)
    return dim_avg, valid_count


def _extract_weighted_total_scores(rows: List[Dict[str, Any]]) -> List[float]:
    return [
        float(row.get("system_output", {}).get("initial_score", {}).get("weighted_total_100", 0) or 0)
        for row in rows if isinstance(row, dict)
    ]


def _compute_consistency_health(rows: List[Dict[str, Any]]) -> float:
    issue_high = 0
    issue_mid_high = 0
    issue_total = 0
    versions = rows if isinstance(rows, list) else []
    for row in versions:
        issues = row.get("system_output", {}).get("consistency_issues", [])
        if not isinstance(issues, list):
            issues = []
        issue_total += len(issues)
        issue_high += sum(1 for item in issues if str(item.get("severity", "")).strip() == "高")
        issue_mid_high += sum(1 for item in issues if str(item.get("severity", "")).strip() == "中高")
    issue_mid = max(0, issue_total - issue_high - issue_mid_high)
    issue_penalty = (issue_high * 0.48) + (issue_mid_high * 0.28) + (issue_mid * 0.12)
    return _clamp_0_10(10.0 - (issue_penalty / max(1, len(versions))))


def _compute_project_type_mode_score(project_type: str, dim_avg: Dict[str, float], consistency_health: float) -> float:
    commercial_score = _clamp_0_10((float(dim_avg.get("商业逻辑", 0.0) or 0.0) * 0.62) + (float(dim_avg.get("单位经济", 0.0) or 0.0) * 0.38))
    public_score = _clamp_0_10(
        (float(dim_avg.get("商业逻辑", 0.0) or 0.0) * 0.42)
        + (float(dim_avg.get("证据强度", 0.0) or 0.0) * 0.28)
        + (float(dim_avg.get("团队与执行", 0.0) or 0.0) * 0.18)
        + (float(consistency_health or 0.0) * 0.12)
    )
    normalized = _normalize_project_type(project_type)
    if normalized == "commercial":
        return round(commercial_score, 2)
    if normalized == "public_welfare":
        return round(public_score, 2)
    return round(_clamp_0_10((commercial_score * 0.58) + (public_score * 0.42)), 2)


def _ability_mode_focus_phrase(project_type: str) -> str:
    normalized = _normalize_project_type(project_type)
    if normalized == "public_welfare":
        return "公益服务与资源闭环"
    if normalized == "commercial":
        return "商业闭环"
    return "项目模式闭环"


def _build_project_type_breakdown(rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    versions = rows if isinstance(rows, list) else []
    breakdown: List[Dict[str, Any]] = []
    for bucket in ("commercial", "public_welfare"):
        version_rows = [
            row for row in versions
            if _normalize_project_type((row.get("artifact_info", {}) or {}).get("project_type", "")) == bucket
        ]
        if not version_rows:
            continue
        latest_rows = _latest_project_rows(version_rows)
        dim_avg, _valid_count = _average_dimension_scores(version_rows, ABILITY_SOURCE_DIMENSIONS)
        consistency_health = _compute_consistency_health(version_rows)
        mode_score = _compute_project_type_mode_score(bucket, dim_avg, consistency_health)
        latest_scores = _extract_weighted_total_scores(latest_rows)
        version_scores = _extract_weighted_total_scores(version_rows)
        focus_dims = _ability_mode_focus_dimensions(bucket)
        weakest_dimensions = [
            {"dimension": display_name, "avg_score_10": round(float(dim_avg.get(source_name, 0.0) or 0.0), 2)}
            for display_name, source_name, _score in sorted(
                [(display_name, source_name, float(dim_avg.get(source_name, 0.0) or 0.0)) for display_name, source_name in focus_dims],
                key=lambda item: (item[2], item[0]),
            )[:2]
        ]
        sample_projects = [
            f"{str((row.get('artifact_info', {}) or {}).get('project_name', '')).strip() or str(row.get('project_id', '')).strip() or '未命名项目'} {float(row.get('system_output', {}).get('initial_score', {}).get('weighted_total_100', 0) or 0):.2f}/100"
            for row in latest_rows[:3]
            if isinstance(row, dict)
        ]
        focus_text = "、".join([str(item.get("dimension", "")).strip() for item in weakest_dimensions if str(item.get("dimension", "")).strip()]) or "关键闭环"
        label = _project_type_label(bucket) or ("商业性项目" if bucket == "commercial" else "公益性项目")
        summary = (
            f"{label}当前纳入 {len(latest_rows)} 个项目、{len(version_rows)} 个版本，"
            f"这一组的{ABILITY_MODE_DISPLAY_LABELS.get(bucket, ABILITY_MODE_INTERNAL_KEY)}均分为 {mode_score:.2f}/10；"
            f"当前更应优先盯住 {focus_text}。"
        )
        breakdown.append(
            {
                "project_type": bucket,
                "label": label,
                "project_count": len(latest_rows),
                "version_count": len(version_rows),
                "avg_total_score_100": round(sum(latest_scores) / max(1, len(latest_scores)), 2) if latest_scores else 0.0,
                "avg_version_score_100": round(sum(version_scores) / max(1, len(version_scores)), 2) if version_scores else 0.0,
                "mode_dimension_label": ABILITY_MODE_DISPLAY_LABELS.get(bucket, ABILITY_MODE_INTERNAL_KEY),
                "mode_dimension_score_10": mode_score,
                "consistency_health_10": round(consistency_health, 2),
                "weakest_dimensions": weakest_dimensions,
                "dimension_scores": {display_name: round(float(dim_avg.get(source_name, 0.0) or 0.0), 2) for display_name, source_name in focus_dims},
                "focus_phrase": _ability_mode_focus_phrase(bucket),
                "sample_projects": sample_projects,
                "summary": summary,
            }
        )
    return breakdown


def _merge_project_type_breakdown(project_type_mix: Dict[str, Any], breakdown: List[Dict[str, Any]]) -> Dict[str, Any]:
    mix = project_type_mix if isinstance(project_type_mix, dict) else {}
    result = {
        **mix,
        "segments": [],
    }
    breakdown_map = {
        str(item.get("project_type", "")).strip(): item
        for item in (breakdown if isinstance(breakdown, list) else [])
        if isinstance(item, dict) and str(item.get("project_type", "")).strip()
    }
    used = set()
    for item in mix.get("segments", []) if isinstance(mix.get("segments", []), list) else []:
        if not isinstance(item, dict):
            continue
        project_type = str(item.get("project_type", "")).strip()
        merged = dict(item)
        if project_type in breakdown_map:
            extra = breakdown_map[project_type]
            merged.update(
                {
                    "mode_dimension_label": extra.get("mode_dimension_label", ""),
                    "mode_dimension_score_10": extra.get("mode_dimension_score_10", 0.0),
                    "weakest_dimensions": extra.get("weakest_dimensions", []),
                    "summary": extra.get("summary", ""),
                    "dimension_scores": extra.get("dimension_scores", {}),
                    "focus_phrase": extra.get("focus_phrase", ""),
                    "sample_projects": extra.get("sample_projects", []),
                }
            )
            used.add(project_type)
        result["segments"].append(merged)
    for project_type, extra in breakdown_map.items():
        if project_type in used:
            continue
        result["segments"].append(dict(extra))
    return result


def _weighted_mode_score_from_breakdown(breakdown: List[Dict[str, Any]], fallback_score: float) -> float:
    total_weight = 0
    weighted_sum = 0.0
    for item in breakdown if isinstance(breakdown, list) else []:
        if not isinstance(item, dict):
            continue
        weight = int(item.get("version_count", 0) or 0) or int(item.get("project_count", 0) or 0)
        if weight <= 0:
            continue
        weighted_sum += float(item.get("mode_dimension_score_10", 0.0) or 0.0) * weight
        total_weight += weight
    if total_weight <= 0:
        return round(float(fallback_score or 0.0), 2)
    return round(weighted_sum / total_weight, 2)


def _mode_dimension_basis_text(project_type_mix: Dict[str, Any], has_conversation: bool) -> str:
    dominant = str((project_type_mix or {}).get("dominant_type", "")).strip() or "unknown"
    prefix = "综合口径：45%项目版本表现 + 55%三轮对话表现；" if has_conversation else "综合口径：当前仅基于项目版本表现；"
    if dominant == "commercial":
        return prefix + f"项目侧按 {_ability_mode_basis_formula('commercial')} 计算。"
    if dominant == "public_welfare":
        return prefix + f"项目侧按 {_ability_mode_basis_formula('public_welfare')} 计算。"
    if dominant == "mixed":
        return prefix + "项目侧先分别按商业/公益项目口径评分，再按版本占比加权聚合。"
    return prefix + "项目类型未完全标注时，系统会对商业闭环与公益闭环做保守混合估计。"


def _normalize_conversation_role(value: Any) -> str:
    role = str(value or "").strip().lower()
    if role in {"assistant", "ai", "system", "coach", "advisor", "judge"}:
        return "assistant"
    return "user"


def _conversation_messages_from_rows(rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    versions = rows if isinstance(rows, list) else []
    ordered = sorted(
        versions,
        key=lambda item: (
            str(item.get("artifact_info", {}).get("submit_time", "")),
            int(item.get("artifact_info", {}).get("version", 0) or 0),
        ),
    )
    messages: List[Dict[str, Any]] = []
    seen_pairs = set()
    for row in ordered:
        version = int(row.get("artifact_info", {}).get("version", 0) or 0)
        submit_time = str(row.get("artifact_info", {}).get("submit_time", ""))
        history = row.get("conversation_history", [])
        if not isinstance(history, list):
            continue
        for idx, item in enumerate(history, start=1):
            if not isinstance(item, dict):
                continue
            content = str(item.get("content", "")).strip()
            if not content:
                continue
            normalized_role = _normalize_conversation_role(item.get("role", ""))
            pair_key = (normalized_role, content)
            if pair_key in seen_pairs:
                continue
            seen_pairs.add(pair_key)
            messages.append(
                {
                    "version": version,
                    "submit_time": submit_time,
                    "turn_index": idx,
                    "role": normalized_role,
                    "content": content,
                }
            )
    return messages


def _token_hit_count(text: str, tokens: List[str]) -> int:
    raw = str(text or "")
    lower = raw.lower()
    return sum(1 for token in tokens if token and (token in raw or token.lower() in lower))


def _quote_text(text: str, limit: int = 80) -> str:
    raw = re.sub(r"\s+", " ", str(text or "").strip())
    if len(raw) <= limit:
        return raw
    return raw[: limit - 1].rstrip() + "…"


def _message_specificity_score(text: str, positive_tokens: List[str], negative_tokens: List[str]) -> float:
    raw = str(text or "").strip()
    if not raw:
        return 0.0
    numeric_hits = len(re.findall(r"\d+(?:\.\d+)?", raw))
    positive_hits = _token_hit_count(raw, positive_tokens)
    evidence_hits = _token_hit_count(raw, ABILITY_EVIDENCE_TOKENS)
    negative_hits = _token_hit_count(raw, negative_tokens + ABILITY_VAGUE_TOKENS)
    length_bonus = 0.8 if len(raw) >= 40 else 0.35 if len(raw) >= 20 else 0.0
    score = 4.2 + min(positive_hits, 4) * 0.75 + min(evidence_hits, 3) * 0.3 + min(numeric_hits, 3) * 0.35 + length_bonus - min(negative_hits, 3) * 0.9
    return _clamp_0_10(score)


def _find_following_assistant_message(messages: List[Dict[str, Any]], start_idx: int) -> str:
    for item in messages[start_idx + 1 :]:
        if item.get("role") == "assistant":
            return str(item.get("content", "")).strip()
        if item.get("role") == "user":
            break
    return ""


def _select_conversation_rounds(messages: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    student_messages = [item for item in messages if item.get("role") == "user" and str(item.get("content", "")).strip()]
    rounds: List[Dict[str, Any]] = []
    if not student_messages:
        return rounds

    used_indexes: set = set()
    for config in ABILITY_ROUND_CONFIG:
        best_idx = -1
        best_score = -1
        for idx, item in enumerate(student_messages):
            if idx in used_indexes:
                continue
            current_score = _token_hit_count(str(item.get("content", "")), config["keywords"])
            if current_score > best_score:
                best_idx = idx
                best_score = current_score
        if best_idx < 0 or best_score <= 0:
            for idx, _item in enumerate(student_messages):
                if idx not in used_indexes:
                    best_idx = idx
                    break
        if best_idx < 0:
            rounds.append(
                {
                    "key": config["key"],
                    "title": config["title"],
                    "quote": "",
                    "assistant_prompt": "",
                    "score_0_10": 0.0,
                    "version": 0,
                    "turn_index": 0,
                    "submit_time": "",
                    "diagnosis": f"{config['title']}：当前缺少对应的学生原话，无法完成该轮行为诊断。",
                }
            )
            continue
        used_indexes.add(best_idx)
        selected = student_messages[best_idx]
        source_idx = 0
        for idx, candidate in enumerate(messages):
            if candidate is selected:
                source_idx = idx
                break
        quote = str(selected.get("content", "")).strip()
        round_score = round(
            _message_specificity_score(
                quote,
                positive_tokens=config["positive_tokens"],
                negative_tokens=config["negative_tokens"],
            ),
            2,
        )
        if round_score >= 7.5:
            diagnosis = f"{config['title']}：学生能给出较具体的对象、证据或约束条件，说明该轮表达较扎实。原话：\"{_quote_text(quote)}\""
        elif round_score >= 5.8:
            diagnosis = f"{config['title']}：学生已开始回应关键问题，但仍偏概括，尚需继续补齐可验证细节。原话：\"{_quote_text(quote)}\""
        else:
            diagnosis = f"{config['title']}：学生在该轮回答较空泛或跳步，尚未形成可直接复核的论证。原话：\"{_quote_text(quote)}\""
        rounds.append(
            {
                "key": config["key"],
                "title": config["title"],
                "quote": quote,
                "assistant_prompt": _find_following_assistant_message(messages, source_idx),
                "score_0_10": round_score,
                "version": int(selected.get("version", 0) or 0),
                "turn_index": int(selected.get("turn_index", 0) or 0),
                "submit_time": str(selected.get("submit_time", "")),
                "diagnosis": diagnosis,
            }
        )
    return rounds


def _expression_score_from_messages(messages: List[Dict[str, Any]]) -> float:
    student_texts = [str(item.get("content", "")).strip() for item in messages if item.get("role") == "user" and str(item.get("content", "")).strip()]
    if not student_texts:
        return 0.0
    specificity_scores = [
        _message_specificity_score(text, positive_tokens=["因为", "所以", "数据", "用户", "计划", "验证"], negative_tokens=["不知道", "随便", "都行"])
        for text in student_texts[-6:]
    ]
    return round(sum(specificity_scores) / max(1, len(specificity_scores)), 2)


def _build_conversation_ability_map(rounds: List[Dict[str, Any]], messages: List[Dict[str, Any]]) -> Dict[str, float]:
    round_score_map = {item.get("key"): float(item.get("score_0_10", 0.0) or 0.0) for item in rounds}
    round_1 = round_score_map.get("round_1_diagnosis", 0.0)
    round_2 = round_score_map.get("round_2_diagnosis", 0.0)
    round_3 = round_score_map.get("round_3_diagnosis", 0.0)
    evidence_density = 0.0
    execution_density = 0.0
    student_texts = [str(item.get("content", "")).strip() for item in messages if item.get("role") == "user" and str(item.get("content", "")).strip()]
    if student_texts:
        evidence_density = round(
            min(10.0, sum(_token_hit_count(text, ABILITY_EVIDENCE_TOKENS) for text in student_texts[-6:]) * 1.1 + 4.0),
            2,
        )
        execution_density = round(
            min(10.0, sum(_token_hit_count(text, ABILITY_EXECUTION_TOKENS) for text in student_texts[-6:]) * 1.0 + 4.0),
            2,
        )
    expression_score = _expression_score_from_messages(messages)
    return {
        "问题洞察力": round(_clamp_0_10(round_1), 2),
        "证据论证力": round(_clamp_0_10((round_2 * 0.72) + (evidence_density * 0.28)), 2),
        "商业推演力": round(_clamp_0_10((round_2 * 0.74) + (round_1 * 0.12) + (round_3 * 0.14)), 2),
        "执行迭代力": round(_clamp_0_10((round_3 * 0.72) + (execution_density * 0.28)), 2),
        "答辩表达力": round(_clamp_0_10((expression_score * 0.7) + (((round_1 + round_2 + round_3) / 3.0) * 0.3)), 2),
    }


def _fallback_ability_reasons(values: Dict[str, float]) -> Dict[str, str]:
    reasons: Dict[str, str] = {}
    for name in ABILITY_DIMENSIONS:
        score = float(values.get(name, 0.0) or 0.0)
        if score >= 8:
            reasons[name] = "该能力较稳定，可继续保持并强化高阶表达。"
        elif score >= 6.5:
            reasons[name] = "该能力处于中上水平，建议持续做结构化训练。"
        elif score >= 5:
            reasons[name] = "该能力有基础，但稳定性不足，需针对性补练。"
        else:
            reasons[name] = "该能力偏弱，建议优先补基础并加强反馈复盘。"
    return reasons


def _fallback_ability_narrative(
    *,
    student_name: str,
    version_count: int,
    conversation_turns: int,
    avg_total_100: float,
    latest_total_100: float,
    ability_map: Dict[str, float],
) -> Dict[str, Any]:
    ordered_high = sorted(
        [(name, float(ability_map.get(name, 0.0) or 0.0)) for name in ABILITY_DIMENSIONS],
        key=lambda item: item[1],
        reverse=True,
    )
    ordered_low = sorted(
        [(name, float(ability_map.get(name, 0.0) or 0.0)) for name in ABILITY_DIMENSIONS],
        key=lambda item: item[1],
    )
    top_dims = ordered_high[:2]
    low_dims = ordered_low[:2]
    avg_ability = round(sum(float(ability_map.get(name, 0.0) or 0.0) for name in ABILITY_DIMENSIONS) / max(1, len(ABILITY_DIMENSIONS)), 2)
    if avg_ability >= 7.8:
        level = "整体能力较强"
    elif avg_ability >= 6.2:
        level = "整体能力处于中上区间"
    elif avg_ability >= 5.0:
        level = "整体能力处于中段"
    else:
        level = "当前整体能力偏弱"
    student_label = student_name or "该生"
    improvement = round(latest_total_100 - avg_total_100, 2)
    trend_text = "最近一次表现高于历史均值，说明近期状态在改善" if improvement >= 3 else "最近一次表现与历史均值接近，说明当前能力较稳定" if improvement >= -3 else "最近一次表现低于历史均值，说明稳定性仍需加强"
    dialogue_text = "对话样本较充分，可结合交流表现判断其思路展开能力" if conversation_turns >= 6 else "对话样本较少，当前判断仍以项目版本表现为主"
    overall = (
        f"{student_label}{level}，共累计 {version_count} 个版本，历史平均总分 {avg_total_100:.2f}，最近一次总分 {latest_total_100:.2f}。"
        f"优势更集中在{top_dims[0][0]}、{top_dims[1][0]}，短板主要落在{low_dims[0][0]}、{low_dims[1][0]}。"
        f"{trend_text}，{dialogue_text}。"
    )
    strengths = [
        f"{name}得分 {score:.2f}/10，在当前五维中处于较高水平，说明相关能力已经形成较稳定的输出。"
        for name, score in top_dims
    ]
    risks = [
        f"{name}得分 {score:.2f}/10，当前是限制整体表现的主要短板，需要优先补足。"
        for name, score in low_dims
    ]
    next_actions = [
        f"围绕{low_dims[0][0]}安排更细的结构化训练，并要求每次回答都补齐依据、数据或约束条件。",
        f"在后续对话或作业复盘中持续检查{low_dims[1][0]}，避免只给结论、不展开推理链路。",
    ]
    return {
        "overall": overall,
        "strengths": strengths,
        "risks": risks,
        "next_actions": next_actions,
    }


def _build_llm_ability_narrative(
    *,
    student_name: str,
    student_id: str,
    version_count: int,
    conversation_turns: int,
    avg_total_100: float,
    latest_total_100: float,
    ability_map: Dict[str, float],
    dim_avg: Dict[str, float],
) -> Tuple[Dict[str, Any], str]:
    payload = {
        "student_name": student_name,
        "student_id": student_id,
        "version_count": version_count,
        "conversation_turns": conversation_turns,
        "avg_total_100": round(avg_total_100, 2),
        "latest_total_100": round(latest_total_100, 2),
        "ability_scores_0_10": {name: round(float(ability_map.get(name, 0.0)), 2) for name in ABILITY_DIMENSIONS},
        "dimension_avg_0_10": dim_avg,
    }
    cache_key = json.dumps(payload, ensure_ascii=False, sort_keys=True)
    cached = _ABILITY_NARRATIVE_CACHE.get(cache_key)
    if isinstance(cached, dict) and cached:
        return cached, ""

    prompt = render_prompt(
        "student_ability_narrative_prompt.txt",
        payload_json=json.dumps(payload, ensure_ascii=False),
    )
    timeout = _env_int("STUDENT_ABILITY_REASON_TIMEOUT", 45, 10, 120)
    parsed, err = deepseek_generate_json(prompt=prompt, timeout=timeout)
    if parsed is None:
        return _fallback_ability_narrative(
            student_name=student_name,
            version_count=version_count,
            conversation_turns=conversation_turns,
            avg_total_100=avg_total_100,
            latest_total_100=latest_total_100,
            ability_map=ability_map,
        ), str(err or "LLM未返回有效JSON")

    def _normalize_lines(value: Any, fallback: List[str]) -> List[str]:
        rows = value if isinstance(value, list) else []
        cleaned = [str(item).strip() for item in rows if str(item).strip()]
        return cleaned[:2] if cleaned else fallback[:2]

    fallback = _fallback_ability_narrative(
        student_name=student_name,
        version_count=version_count,
        conversation_turns=conversation_turns,
        avg_total_100=avg_total_100,
        latest_total_100=latest_total_100,
        ability_map=ability_map,
    )
    narrative = {
        "overall": str(parsed.get("overall", "")).strip() or str(fallback.get("overall", "")).strip(),
        "strengths": _normalize_lines(parsed.get("strengths", []), fallback.get("strengths", [])),
        "risks": _normalize_lines(parsed.get("risks", []), fallback.get("risks", [])),
        "next_actions": _normalize_lines(parsed.get("next_actions", []), fallback.get("next_actions", [])),
    }
    _ABILITY_NARRATIVE_CACHE[cache_key] = narrative
    return narrative, ""


def _build_llm_ability_reasons(
    *,
    student_name: str,
    student_id: str,
    version_count: int,
    avg_total_100: float,
    ability_map: Dict[str, float],
    dim_avg: Dict[str, float],
) -> Tuple[Dict[str, str], str]:
    payload = {
        "student_name": student_name,
        "student_id": student_id,
        "version_count": version_count,
        "avg_total_100": round(avg_total_100, 2),
        "ability_scores_0_10": {name: round(float(ability_map.get(name, 0.0)), 2) for name in ABILITY_DIMENSIONS},
        "dimension_avg_0_10": dim_avg,
    }
    cache_key = json.dumps(payload, ensure_ascii=False, sort_keys=True)
    cached_reasons = _ABILITY_REASON_CACHE.get(cache_key)
    if isinstance(cached_reasons, list) and len(cached_reasons) == len(ABILITY_DIMENSIONS):
        return {name: str(cached_reasons[idx]) for idx, name in enumerate(ABILITY_DIMENSIONS)}, ""

    prompt = render_prompt(
        "student_ability_reasons_prompt.txt",
        payload_json=json.dumps(payload, ensure_ascii=False),
    )
    timeout = _env_int("STUDENT_ABILITY_REASON_TIMEOUT", 45, 10, 120)
    parsed, err = deepseek_generate_json(prompt=prompt, timeout=timeout)
    if parsed is None:
        return _fallback_ability_reasons(ability_map), str(err or "LLM未返回有效JSON")

    reasons: Dict[str, str] = {}
    for name in ABILITY_DIMENSIONS:
        value = str(parsed.get(name, "")).strip()
        if not value:
            value = _fallback_ability_reasons(ability_map).get(name, "")
        reasons[name] = value
    _ABILITY_REASON_CACHE[cache_key] = [reasons[name] for name in ABILITY_DIMENSIONS]
    return reasons, ""


def _compute_student_ability_profile(rows: List[Dict[str, Any]]) -> Dict[str, Any]:
    versions = rows if isinstance(rows, list) else []
    if not versions:
        return {}
    versions = sorted(
        versions,
        key=lambda item: (
            str(item.get("artifact_info", {}).get("submit_time", "")),
            int(item.get("artifact_info", {}).get("version", 0) or 0),
        ),
    )
    latest = versions[-1]
    student = latest.get("student_info", {}) if isinstance(latest.get("student_info", {}), dict) else {}
    dim_avg, _valid_count = _average_dimension_scores(versions, ABILITY_SOURCE_DIMENSIONS)
    totals = _extract_weighted_total_scores(versions)
    feedback_count = 0
    for row in versions:
        feedback = row.get("teacher_feedback", {})
        if isinstance(feedback, dict) and str(feedback.get("feedback_content", "")).strip():
            feedback_count += 1

    project_type_breakdown = _build_project_type_breakdown(versions)
    project_type_mix = _merge_project_type_breakdown(_summarize_project_type_mix(versions), project_type_breakdown)
    mode_display_label = _ability_mode_display_label(project_type_mix)
    display_labels = _display_ability_labels(project_type_mix)
    avg_total_100 = round(sum(totals) / max(1, len(totals)), 2)
    latest_total_100 = round(float(latest.get("system_output", {}).get("initial_score", {}).get("weighted_total_100", 0) or 0), 2)
    consistency_health = _compute_consistency_health(versions)
    iteration_power = _clamp_0_10(5.6 + (math.log2(len(versions) + 1) * 1.35))
    feedback_adoption = _clamp_0_10((feedback_count / max(1, len(versions))) * 10.0)
    mode_score = _weighted_mode_score_from_breakdown(
        project_type_breakdown,
        _compute_project_type_mode_score("", dim_avg, consistency_health),
    )
    score_ability_map = {
        "问题洞察力": round(_clamp_0_10((dim_avg["痛点发现"] * 0.74) + (consistency_health * 0.26)), 2),
        "证据论证力": round(_clamp_0_10((dim_avg["证据强度"] * 0.8) + (consistency_health * 0.2)), 2),
        ABILITY_MODE_INTERNAL_KEY: mode_score,
        "执行迭代力": round(_clamp_0_10((dim_avg["团队与执行"] * 0.68) + (iteration_power * 0.22) + (feedback_adoption * 0.1)), 2),
        "答辩表达力": round(_clamp_0_10(((avg_total_100 / 10.0) * 0.56) + (dim_avg["团队与执行"] * 0.22) + (dim_avg["证据强度"] * 0.22)), 2),
    }
    conversation_messages = _conversation_messages_from_rows(versions)
    conversation_rounds = _select_conversation_rounds(conversation_messages)
    conversation_ability_map = _build_conversation_ability_map(conversation_rounds, conversation_messages)
    has_conversation = any(float(item.get("score_0_10", 0.0) or 0.0) > 0 for item in conversation_rounds)
    if has_conversation:
        ability_map = {
            name: round(
                _clamp_0_10((score_ability_map[name] * 0.45) + (conversation_ability_map[name] * 0.55)),
                2,
            )
            for name in ABILITY_DIMENSIONS
        }
    else:
        ability_map = score_ability_map
    reasons_map, llm_error = _build_llm_ability_reasons(
        student_name=str(student.get("name", "")).strip(),
        student_id=str(student.get("student_id", "")).strip(),
        version_count=len(versions),
        avg_total_100=avg_total_100,
        ability_map=ability_map,
        dim_avg=dim_avg,
    )
    values = [ability_map[name] for name in ABILITY_DIMENSIONS]
    basis = [
        "综合口径：45%项目版本表现 + 55%三轮对话表现" if has_conversation else "综合口径：当前仅基于项目版本表现，暂无足够对话历史",
        "综合口径：45%项目版本表现 + 55%三轮对话表现" if has_conversation else "综合口径：当前仅基于项目版本表现，暂无足够对话历史",
        _mode_dimension_basis_text(project_type_mix, has_conversation),
        "综合口径：45%项目版本表现 + 55%三轮对话表现" if has_conversation else "综合口径：当前仅基于项目版本表现，暂无足够对话历史",
        "综合口径：45%项目版本表现 + 55%三轮对话表现" if has_conversation else "综合口径：当前仅基于项目版本表现，暂无足够对话历史",
    ]
    round_map = {item.get("key"): item for item in conversation_rounds}
    quoted_evidence = [
        {
            "round": item.get("title", ""),
            "quote": str(item.get("quote", "")).strip(),
            "turn_index": int(item.get("turn_index", 0) or 0),
            "version": int(item.get("version", 0) or 0),
            "submit_time": str(item.get("submit_time", "")),
        }
        for item in conversation_rounds
        if str(item.get("quote", "")).strip()
    ]
    project_ids = _ordered_unique_text([item.get("project_id", "") for item in versions if isinstance(item, dict)])
    trajectory_rows = _query_learning_trajectory(
        student_id=str(student.get("student_id", "")).strip(),
        project_ids=project_ids,
        limit=12,
    )
    conversation_turns = sum(1 for item in conversation_messages if item.get("role") == "user")
    narrative, narrative_llm_error = _build_llm_ability_narrative(
        student_name=str(student.get("name", "")).strip(),
        student_id=str(student.get("student_id", "")).strip(),
        version_count=len(versions),
        conversation_turns=conversation_turns,
        avg_total_100=avg_total_100,
        latest_total_100=latest_total_100,
        ability_map=ability_map,
        dim_avg=dim_avg,
    )
    narrative = {
        "overall": _replace_ability_mode_label(narrative.get("overall", ""), project_type_mix),
        "strengths": [_replace_ability_mode_label(item, project_type_mix) for item in narrative.get("strengths", []) if str(item).strip()],
        "risks": [_replace_ability_mode_label(item, project_type_mix) for item in narrative.get("risks", []) if str(item).strip()],
        "next_actions": [_replace_ability_mode_label(item, project_type_mix) for item in narrative.get("next_actions", []) if str(item).strip()],
    }

    def _ability_level_text(score: float) -> str:
        value = float(score or 0.0)
        if value >= 8.0:
            return "表现较稳定"
        if value >= 6.2:
            return "已有一定基础"
        if value >= 4.8:
            return "还不够稳定"
        return "当前偏弱"

    def _append_evidence(bucket: List[Dict[str, str]], title: str, detail: str, source: str) -> None:
        clean_title = str(title or "").strip()
        clean_detail = str(detail or "").strip()
        if not clean_title or not clean_detail:
            return
        if any(str(item.get("detail", "")).strip() == clean_detail for item in bucket if isinstance(item, dict)):
            return
        bucket.append({"title": clean_title, "detail": clean_detail, "source": source})

    round_1 = round_map.get("round_1_diagnosis", {}) if isinstance(round_map.get("round_1_diagnosis", {}), dict) else {}
    round_2 = round_map.get("round_2_diagnosis", {}) if isinstance(round_map.get("round_2_diagnosis", {}), dict) else {}
    round_3 = round_map.get("round_3_diagnosis", {}) if isinstance(round_map.get("round_3_diagnosis", {}), dict) else {}
    trajectory_count = len(trajectory_rows)
    recent_trajectory = trajectory_rows[:3] if isinstance(trajectory_rows, list) else []
    dimension_evidence_map: Dict[str, List[Dict[str, str]]] = {}
    for name in ABILITY_DIMENSIONS:
        evidence_rows: List[Dict[str, str]] = []
        score_based = float(score_ability_map.get(name, 0.0) or 0.0)
        conversation_based = float(conversation_ability_map.get(name, 0.0) or 0.0)
        final_score = float(ability_map.get(name, 0.0) or 0.0)
        if name == "问题洞察力":
            _append_evidence(
                evidence_rows,
                "项目版本表现",
                f"痛点发现均分 {dim_avg['痛点发现']:.2f}/10，结合一致性健康度 {consistency_health:.2f}/10，说明其对问题识别 {_ability_level_text(final_score)}。",
                "project",
            )
            if float(round_1.get("score_0_10", 0.0) or 0.0) > 0:
                _append_evidence(
                    evidence_rows,
                    "对话轮次表现",
                    f"最近“核心价值探测”轮得分 {float(round_1.get('score_0_10', 0.0) or 0.0):.2f}/10，说明其在界定问题对象与场景上的表达 {_ability_level_text(float(round_1.get('score_0_10', 0.0) or 0.0))}。",
                    "dialogue",
                )
        elif name == "证据论证力":
            _append_evidence(
                evidence_rows,
                "项目版本表现",
                f"证据强度均分 {dim_avg['证据强度']:.2f}/10，项目侧证据组织 {_ability_level_text(score_based)}。",
                "project",
            )
            if float(round_2.get("score_0_10", 0.0) or 0.0) > 0:
                _append_evidence(
                    evidence_rows,
                    "对话轮次表现",
                    f"最近“逻辑压力测试”轮得分 {float(round_2.get('score_0_10', 0.0) or 0.0):.2f}/10，说明其在补数据、口径和验证动作时 {_ability_level_text(conversation_based)}。",
                    "dialogue",
                )
        elif name == ABILITY_MODE_INTERNAL_KEY:
            if str(project_type_mix.get("dominant_type", "")).strip() == "public_welfare":
                _append_evidence(
                    evidence_rows,
                    "项目版本表现",
                    f"公益项目口径下，{_ability_mode_dimension_text('public_welfare', dim_avg)}，说明其在公益服务、资源筹措与可持续机制闭环上 {_ability_level_text(score_based)}。",
                    "project",
                )
            elif str(project_type_mix.get("dominant_type", "")).strip() == "commercial":
                _append_evidence(
                    evidence_rows,
                    "项目版本表现",
                    f"商业项目口径下，商业逻辑均分 {dim_avg['商业逻辑']:.2f}/10，单位经济均分 {dim_avg['单位经济']:.2f}/10，说明其在收入成本与成交路径闭环上 {_ability_level_text(score_based)}。",
                    "project",
                )
            else:
                segment_summaries = [str(item.get("summary", "")).strip() for item in project_type_breakdown[:2] if isinstance(item, dict) and str(item.get("summary", "")).strip()]
                _append_evidence(
                    evidence_rows,
                    "项目版本表现",
                    "当前同时存在商业与公益项目，系统先按各自口径完成分轨判断，再聚合成整体的模式构建能力。"
                    + (f" 其中：{'；'.join(segment_summaries)}" if segment_summaries else ""),
                    "project",
                )
            if float(round_2.get("score_0_10", 0.0) or 0.0) > 0 or float(round_3.get("score_0_10", 0.0) or 0.0) > 0:
                _append_evidence(
                    evidence_rows,
                    "对话轮次表现",
                    f"最近逻辑与落地两轮综合得分 {(float(round_2.get('score_0_10', 0.0) or 0.0) + float(round_3.get('score_0_10', 0.0) or 0.0)) / max(1, sum(1 for item in [round_2, round_3] if float(item.get('score_0_10', 0.0) or 0.0) > 0)):.2f}/10，说明其在{_ability_mode_focus_phrase(str(project_type_mix.get('dominant_type', '')).strip())}推演上 {_ability_level_text(conversation_based)}。",
                    "dialogue",
                )
        elif name == "执行迭代力":
            _append_evidence(
                evidence_rows,
                "项目版本表现",
                f"团队与执行均分 {dim_avg['团队与执行']:.2f}/10，版本迭代数 {len(versions)}，反馈采纳次数 {feedback_count}，说明其执行与修正能力 {_ability_level_text(score_based)}。",
                "project",
            )
            if trajectory_count:
                _append_evidence(
                    evidence_rows,
                    "学习轨迹",
                    f"已记录 {trajectory_count} 条学习轨迹，最近涉及 {', '.join([str(item.get('source_agent', '')).strip() or 'agent' for item in recent_trajectory[:2]]) or 'agent'} 的持续互动，说明其迭代动作在逐步积累。",
                    "trajectory",
                )
        elif name == "答辩表达力":
            _append_evidence(
                evidence_rows,
                "项目版本表现",
                f"平均总分 {avg_total_100:.2f}/100，最近总分 {latest_total_100:.2f}/100，整体表达与组织水平 {_ability_level_text(score_based)}。",
                "project",
            )
            if conversation_turns:
                _append_evidence(
                    evidence_rows,
                    "对话轮次表现",
                    f"已记录有效提问/回答轮次 {conversation_turns}，对话侧表达得分 {conversation_based:.2f}/10，说明其口头解释和应答稳定度 {_ability_level_text(conversation_based)}。",
                    "dialogue",
                )
        if not evidence_rows:
            _append_evidence(
                evidence_rows,
                "综合判断",
                f"当前综合得分 {final_score:.2f}/10，项目侧 {score_based:.2f}/10，对话侧 {conversation_based:.2f}/10。",
                "summary",
            )
        dimension_evidence_map[name] = evidence_rows[:3]

    reasons = [_replace_ability_mode_label(reasons_map.get(name, ""), project_type_mix) for name in ABILITY_DIMENSIONS]
    display_explain_map: Dict[str, Any] = {}
    display_dimension_evidence_map: Dict[str, List[Dict[str, str]]] = {}
    display_score_based_ability_map: Dict[str, float] = {}
    display_conversation_based_ability_map: Dict[str, float] = {}
    for idx, name in enumerate(ABILITY_DIMENSIONS):
        display_name = display_labels[idx]
        evidence_rows = [
            {
                **item,
                "title": _replace_ability_mode_label(item.get("title", ""), project_type_mix),
                "detail": _replace_ability_mode_label(item.get("detail", ""), project_type_mix),
            }
            for item in dimension_evidence_map.get(name, [])
            if isinstance(item, dict)
        ]
        display_dimension_evidence_map[display_name] = evidence_rows
        display_score_based_ability_map[display_name] = float(score_ability_map.get(name, 0.0) or 0.0)
        display_conversation_based_ability_map[display_name] = float(conversation_ability_map.get(name, 0.0) or 0.0)
        display_explain_map[display_name] = {
            "score": ability_map[name],
            "reason": reasons[idx],
            "basis": _replace_ability_mode_label(basis[idx], project_type_mix),
            "score_based_score": float(score_ability_map.get(name, 0.0) or 0.0),
            "conversation_based_score": float(conversation_ability_map.get(name, 0.0) or 0.0),
            "evidence": evidence_rows,
            "evidence_summary": "；".join(
                [str(item.get("detail", "")).strip() for item in evidence_rows[:2] if isinstance(item, dict)]
            ),
        }

    return {
        "labels": display_labels,
        "values": values,
        "reasons": reasons,
        "basis": [_replace_ability_mode_label(item, project_type_mix) for item in basis],
        "mode_dimension_label": mode_display_label,
        "type_specific_breakdown": project_type_breakdown,
        "project_type_mix": project_type_mix,
        "explain_map": display_explain_map,
        "avg_ability_10": round(sum(values) / max(1, len(values)), 2),
        "avg_total_100": avg_total_100,
        "latest_total_100": latest_total_100,
        "dimension_avg": dim_avg,
        "conversation_rounds": conversation_rounds,
        "round_1_diagnosis": str(round_map.get("round_1_diagnosis", {}).get("diagnosis", "第一轮（核心价值探测）：当前缺少足够对话历史。")),
        "round_2_diagnosis": str(round_map.get("round_2_diagnosis", {}).get("diagnosis", "第二轮（逻辑压力测试）：当前缺少足够对话历史。")),
        "round_3_diagnosis": str(round_map.get("round_3_diagnosis", {}).get("diagnosis", "第三轮（落地可行性）：当前缺少足够对话历史。")),
        "quoted_evidence": quoted_evidence,
        "dimension_evidence_map": display_dimension_evidence_map,
        "learning_trajectory": trajectory_rows,
        "trajectory_count": len(trajectory_rows),
        "conversation_turns": conversation_turns,
        "ability_method": "dialogue_blended" if has_conversation else "score_only",
        "score_based_ability_map": display_score_based_ability_map,
        "conversation_based_ability_map": display_conversation_based_ability_map,
        "reason_source": "llm" if not llm_error else "fallback",
        "llm_error": llm_error,
        "narrative": narrative,
        "narrative_source": "llm" if not narrative_llm_error else "fallback",
        "narrative_llm_error": narrative_llm_error,
    }


def _build_teacher_global_context(submissions: List[Dict[str, Any]]) -> Dict[str, Any]:
    rows = submissions if isinstance(submissions, list) else []
    if not rows:
        return {
            "overview": {"records": 0, "projects": 0, "students": 0, "avg_score_100": 0.0},
            "highest_risk_project": {},
            "student_profiles": [],
            "project_risk_top5": [],
        }

    project_map: Dict[str, Dict[str, Any]] = {}
    student_versions: Dict[str, List[Dict[str, Any]]] = {}
    total_scores: List[float] = []
    for row in rows:
        project_id = str(row.get("project_id", "")).strip()
        student = row.get("student_info", {})
        student_id = str(student.get("student_id", "")).strip()
        student_name = str(student.get("name", "")).strip()
        output = row.get("system_output", {})
        score_data = output.get("initial_score", {})
        total_100 = float(score_data.get("weighted_total_100", 0) or 0)
        total_scores.append(total_100)
        issues = output.get("consistency_issues", [])
        if not isinstance(issues, list):
            issues = []
        high = sum(1 for item in issues if str(item.get("severity", "")).strip() == "高")
        mid_high = sum(1 for item in issues if str(item.get("severity", "")).strip() == "中高")
        risk_index = round((high * 2.2) + (mid_high * 1.2) + max(0.0, (80.0 - total_100) / 16.0), 2)

        if project_id:
            current = project_map.get(project_id)
            version = int(row.get("artifact_info", {}).get("version", 0) or 0)
            submit_time = str(row.get("artifact_info", {}).get("submit_time", ""))
            node = {
                "project_id": project_id,
                "project_name": str(row.get("artifact_info", {}).get("project_name", "")),
                "student_name": student_name,
                "student_id": student_id,
                "version": version,
                "submit_time": submit_time,
                "score_total_100": round(total_100, 2),
                "risk_index": risk_index,
                "high_issue_count": high,
                "issue_count": len(issues),
            }
            if current is None or version > int(current.get("version", 0)) or (
                version == int(current.get("version", 0)) and submit_time > str(current.get("submit_time", ""))
            ):
                project_map[project_id] = node

        student_key = student_id or student_name
        if student_key:
            student_versions.setdefault(student_key, []).append(row)

    student_profiles: List[Dict[str, Any]] = []
    for key, versions in student_versions.items():
        if not versions:
            continue
        versions = sorted(
            versions,
            key=lambda item: (str(item.get("artifact_info", {}).get("submit_time", "")), int(item.get("artifact_info", {}).get("version", 0) or 0)),
        )
        latest = versions[-1]
        profile = _compute_student_ability_profile(versions)
        student_profiles.append(
            {
                "student_id": str(latest.get("student_info", {}).get("student_id", "")),
                "student_name": str(latest.get("student_info", {}).get("name", "")),
                "teacher_name": str(latest.get("student_info", {}).get("class", "")),
                "version_count": len(versions),
                "avg_total_100": float(profile.get("avg_total_100", 0.0) or 0.0),
                "latest_total_100": float(profile.get("latest_total_100", 0.0) or 0.0),
                "dimension_avg": profile.get("dimension_avg", {}),
                "ability_profile": profile,
                "project_type_mix": profile.get("project_type_mix", {}) if isinstance(profile, dict) else {},
            }
        )
    student_profiles.sort(key=lambda item: item.get("avg_total_100", 0), reverse=True)

    project_rows = sorted(project_map.values(), key=lambda item: (item.get("risk_index", 0), -item.get("score_total_100", 0)), reverse=True)
    highest_risk = project_rows[0] if project_rows else {}
    return {
        "overview": {
            "records": len(rows),
            "projects": len(project_map),
            "students": len(student_versions),
            "avg_score_100": round(sum(total_scores) / max(1, len(total_scores)), 2),
        },
        "highest_risk_project": highest_risk,
        "student_profiles": student_profiles[:20],
        "project_risk_top5": project_rows[:5],
    }


def _latest_project_rows(rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    latest: Dict[str, Dict[str, Any]] = {}
    for row in rows if isinstance(rows, list) else []:
        project_id = str(row.get("project_id", "")).strip()
        if not project_id:
            continue
        version = int(row.get("artifact_info", {}).get("version", 0) or 0)
        submit_time = str(row.get("artifact_info", {}).get("submit_time", ""))
        current = latest.get(project_id)
        if current is None:
            latest[project_id] = row
            continue
        current_version = int(current.get("artifact_info", {}).get("version", 0) or 0)
        current_time = str(current.get("artifact_info", {}).get("submit_time", ""))
        if version > current_version or (version == current_version and submit_time > current_time):
            latest[project_id] = row
    return list(latest.values())


def _summarize_project_type_mix(rows: List[Dict[str, Any]]) -> Dict[str, Any]:
    versions = rows if isinstance(rows, list) else []
    latest_rows = _latest_project_rows(versions)
    project_counts = {"commercial": 0, "public_welfare": 0, "unknown": 0}
    version_counts = {"commercial": 0, "public_welfare": 0, "unknown": 0}
    project_score_sum = {"commercial": 0.0, "public_welfare": 0.0, "unknown": 0.0}
    version_score_sum = {"commercial": 0.0, "public_welfare": 0.0, "unknown": 0.0}

    for row in latest_rows:
        project_type = _normalize_project_type((row.get("artifact_info", {}) or {}).get("project_type", ""))
        bucket = project_type if project_type in {"commercial", "public_welfare"} else "unknown"
        project_counts[bucket] += 1
        project_score_sum[bucket] += float(row.get("system_output", {}).get("initial_score", {}).get("weighted_total_100", 0) or 0)

    for row in versions:
        project_type = _normalize_project_type((row.get("artifact_info", {}) or {}).get("project_type", ""))
        bucket = project_type if project_type in {"commercial", "public_welfare"} else "unknown"
        version_counts[bucket] += 1
        version_score_sum[bucket] += float(row.get("system_output", {}).get("initial_score", {}).get("weighted_total_100", 0) or 0)

    segments = []
    for bucket, label in [("commercial", "商业性项目"), ("public_welfare", "公益性项目"), ("unknown", "未标注类型")]:
        project_count = int(project_counts.get(bucket, 0) or 0)
        version_count = int(version_counts.get(bucket, 0) or 0)
        if project_count <= 0 and version_count <= 0:
            continue
        segments.append(
            {
                "project_type": bucket,
                "label": label,
                "project_count": project_count,
                "version_count": version_count,
                "avg_total_score_100": round(project_score_sum[bucket] / max(1, project_count), 2) if project_count else 0.0,
                "avg_version_score_100": round(version_score_sum[bucket] / max(1, version_count), 2) if version_count else 0.0,
            }
        )

    mixed = project_counts["commercial"] > 0 and project_counts["public_welfare"] > 0
    if mixed:
        summary = (
            f"当前总览包含 {len(latest_rows)} 个项目，其中商业性项目 {project_counts['commercial']} 个、公益性项目 {project_counts['public_welfare']} 个；"
            "系统会先按每个项目自身类型完成评分与诊断，再做全局聚合，不会用商业口径直接覆盖公益项目。"
        )
        dominant = "mixed"
    elif project_counts["public_welfare"] > 0 and project_counts["commercial"] == 0:
        summary = f"当前纳入的 {len(latest_rows)} 个项目均为公益性项目，聚合画像会优先围绕服务对象、资源筹措、社会价值与可持续机制理解表现。"
        dominant = "public_welfare"
    elif project_counts["commercial"] > 0 and project_counts["public_welfare"] == 0:
        summary = f"当前纳入的 {len(latest_rows)} 个项目均为商业性项目，聚合画像会优先围绕商业逻辑、单位经济和增长闭环理解表现。"
        dominant = "commercial"
    else:
        summary = "当前项目类型标注不足，画像仍会基于已有项目表现聚合，但建议后续补齐类型字段。"
        dominant = "unknown"

    return {
        "dominant_type": dominant,
        "is_mixed": mixed,
        "project_counts": project_counts,
        "version_counts": version_counts,
        "segments": segments,
        "summary": summary,
    }


def _rule_display_name(rule_id: str) -> str:
    meta = RULE_META.get(str(rule_id or "").strip(), {})
    return str(meta.get("name", rule_id)).strip() or str(rule_id or "").strip()


def _build_teaching_interventions(top_mistakes: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    interventions: List[Dict[str, Any]] = []
    if not top_mistakes:
        return [
            {
                "week": "下周",
                "theme": "基础复盘",
                "theory_class": "回看评分维度与证据链要求，统一提交规范。",
                "practice_class": "每组补交1页证据索引表，并完成自检。",
                "expected_output": "《证据链索引表》+《版本自检单》",
            }
        ]
    for idx, item in enumerate(top_mistakes[:3], start=1):
        rule_id = str(item.get("rule_id", "")).strip()
        fix_task = str(item.get("fix_task", "")).strip() or "补齐证据并重新验证"
        interventions.append(
            {
                "week": f"下周第{idx}次课",
                "theme": f"{_rule_display_name(rule_id)}专项干预",
                "theory_class": f"讲解 {_rule_display_name(rule_id)} 的典型误区、判定逻辑和评审扣分点。",
                "practice_class": f"要求所有团队围绕 {rule_id} 完成一次现场修复演练：{fix_task}",
                "expected_output": "1份修复说明 + 1份可复核证据附件包",
            }
        )
    return interventions


def _build_class_insight_report(rows: List[Dict[str, Any]], class_name: str = "") -> Dict[str, Any]:
    latest_rows = _latest_project_rows(rows)
    type_specific_breakdown = _build_project_type_breakdown(rows)
    project_type_mix = _merge_project_type_breakdown(_summarize_project_type_mix(rows), type_specific_breakdown)
    dimension_names = scorer.get_dimension_names()
    coverage_summary: List[Dict[str, Any]] = []
    for name in dimension_names:
        sample_projects: List[str] = []
        scores = []
        for row in latest_rows:
            score_map = row.get("system_output", {}).get("initial_score", {}).get("dimension_scores", {})
            if not isinstance(score_map, dict):
                continue
            current_score = float(score_map.get(name, 0) or 0)
            scores.append(current_score)
            project_name = str(row.get("artifact_info", {}).get("project_name", "")).strip() or str(row.get("project_id", "")).strip() or "未命名项目"
            sample_projects.append(f"{project_name} {current_score:.1f}/10")
        if not scores:
            coverage_summary.append(
                {
                    "dimension": name,
                    "mastery_rate": 0.0,
                    "avg_score_10": 0.0,
                    "evidence_summary": "当前班级范围内还没有足够项目可支撑该维度判断。",
                    "evidence": [],
                }
            )
            continue
        mastery_rate = round((sum(1 for value in scores if value >= 6.0) / max(1, len(scores))) * 100, 2)
        coverage_summary.append(
            {
                "dimension": name,
                "mastery_rate": mastery_rate,
                "avg_score_10": round(sum(scores) / len(scores), 2),
                "evidence_summary": f"{sum(1 for value in scores if value >= 6.0)}/{len(scores)} 个项目在该维度达到 6 分以上，班级均分 {round(sum(scores) / len(scores), 2):.2f}/10。",
                "evidence": sample_projects[:3],
            }
        )

    rule_counter: Dict[str, Dict[str, Any]] = {}
    high_risk_projects: List[Dict[str, Any]] = []
    average_rubric_scores: List[float] = []
    average_total_scores: List[float] = []
    for row in latest_rows:
        artifact = row.get("artifact_info", {}) if isinstance(row.get("artifact_info", {}), dict) else {}
        student = row.get("student_info", {}) if isinstance(row.get("student_info", {}), dict) else {}
        output = row.get("system_output", {}) if isinstance(row.get("system_output", {}), dict) else {}
        score_data = output.get("initial_score", {}) if isinstance(output.get("initial_score", {}), dict) else {}
        issues = output.get("consistency_issues", [])
        if not isinstance(issues, list):
            issues = []
        detail_rows = score_data.get("dimension_details", [])
        if isinstance(detail_rows, list):
            detail_scores = [float(item.get("estimated_score_5", item.get("estimated_score", 0)) or 0) for item in detail_rows if isinstance(item, dict)]
            if detail_scores:
                average_rubric_scores.append(round(sum(detail_scores) / len(detail_scores), 2))
        for issue in issues:
            if not isinstance(issue, dict):
                continue
            rule_id = str(issue.get("rule_id", "")).strip()
            if not rule_id:
                continue
            bucket = rule_counter.setdefault(
                rule_id,
                {
                    "rule_id": rule_id,
                    "mistake_name": _rule_display_name(rule_id),
                    "count": 0,
                    "impact": str(issue.get("impact", "")).strip(),
                    "fix_task": str(issue.get("fix_task", "")).strip(),
                    "evidence": [],
                },
            )
            bucket["count"] += 1
            project_name = str(artifact.get("project_name", "")).strip() or str(row.get("project_id", "")).strip() or "未命名项目"
            issue_reason = str(issue.get("reason", "") or issue.get("description", "") or issue.get("llm_reason", "")).strip()
            evidence_text = f"{project_name}：{_short_text(issue_reason, 72) if issue_reason else '出现该规则命中。'}"
            if evidence_text not in bucket["evidence"]:
                bucket["evidence"].append(evidence_text)
        total_score = float(score_data.get("weighted_total_100", 0) or 0)
        average_total_scores.append(total_score)
        high_count = sum(1 for item in issues if str(item.get("severity", "")).strip() == "高")
        medium_high_count = sum(1 for item in issues if str(item.get("severity", "")).strip() == "中高")
        risk_index = round((high_count * 2.4) + (medium_high_count * 1.3) + max(0.0, (80.0 - total_score) / 15.0), 2)
        risk_reasons = [
            f"{str(item.get('rule_id', '')).strip()} {str(item.get('name', '')).strip()}".strip()
            for item in issues[:3]
            if isinstance(item, dict)
        ]
        high_risk_projects.append(
            {
                "project_id": str(row.get("project_id", "")).strip(),
                "project_name": str(artifact.get("project_name", "")).strip(),
                "student_name": str(student.get("name", "")).strip(),
                "student_id": str(student.get("student_id", "")).strip(),
                "score_total_100": round(total_score, 2),
                "risk_index": risk_index,
                "reasons": risk_reasons,
                "evidence_summary": f"总分 {round(total_score, 2):.2f}/100，高风险问题 {high_count} 条，中高风险问题 {medium_high_count} 条，当前风险指数 {risk_index:.2f}。",
                "evidence": risk_reasons[:3],
            }
        )

    top_mistakes = sorted(rule_counter.values(), key=lambda item: (-int(item.get("count", 0)), str(item.get("rule_id", ""))))[:5]
    for item in top_mistakes:
        item["evidence_summary"] = f"该规则在当前班级命中 {int(item.get('count', 0) or 0)} 次，主要影响是“{str(item.get('impact', '')).strip() or '需补结构与证据'}”。"
        item["evidence"] = [str(row).strip() for row in item.get("evidence", [])[:3] if str(row).strip()]
    high_risk_projects = sorted(high_risk_projects, key=lambda item: (-float(item.get("risk_index", 0) or 0), float(item.get("score_total_100", 0) or 0)))[:5]
    teaching_interventions = _build_teaching_interventions(top_mistakes)
    for idx, item in enumerate(teaching_interventions):
        linked = top_mistakes[idx] if idx < len(top_mistakes) else {}
        if not isinstance(item, dict):
            continue
        item["evidence_summary"] = str(linked.get("evidence_summary", "")).strip() or "当前干预建议基于班级高频共性问题生成。"
        item["evidence"] = [str(row).strip() for row in linked.get("evidence", [])[:3] if str(row).strip()]
    total_projects = len(latest_rows)
    average_rubric_score = round(sum(average_rubric_scores) / max(1, len(average_rubric_scores)), 2) if average_rubric_scores else 0.0
    average_total_score_100 = round(sum(average_total_scores) / max(1, len(average_total_scores)), 2) if average_total_scores else 0.0
    rule_trigger_frequency = {str(item.get("rule_id", "")).strip(): int(item.get("count", 0) or 0) for item in top_mistakes}
    return {
        "class_name": class_name or "全部班级",
        "project_type_mix": project_type_mix,
        "type_specific_breakdown": type_specific_breakdown,
        "coverage_summary": coverage_summary,
        "top_5_common_mistakes": top_mistakes,
        "high_risk_projects": high_risk_projects,
        "teaching_interventions": teaching_interventions,
        "statistics": {
            "total_projects": total_projects,
            "average_rubric_score": average_rubric_score,
            "average_total_score_100": average_total_score_100,
            "rule_trigger_frequency": rule_trigger_frequency,
            "evidence_summary": f"统计基于当前班级最近 {total_projects} 个项目版本汇总得出，Rubric 平均分 {average_rubric_score:.2f}，总分均值 {average_total_score_100:.2f}/100。",
            "project_type_mix_summary": str(project_type_mix.get("summary", "")).strip(),
        },
    }


def _build_admin_dashboard(submissions: List[Dict[str, Any]]) -> Dict[str, Any]:
    latest_rows = _latest_project_rows(submissions)
    users = _list_user_directory()
    role_counts = {"student": 0, "teacher": 0, "admin": 0}
    for item in users:
        role = str(item.get("role", "")).strip().lower()
        if role in role_counts:
            role_counts[role] += 1
    issue_counter: Dict[str, int] = {}
    scores: List[float] = []
    project_index: List[Dict[str, Any]] = []
    class_stats: Dict[str, Dict[str, Any]] = {}
    for row in latest_rows:
        output = row.get("system_output", {}) if isinstance(row.get("system_output", {}), dict) else {}
        score = float(output.get("initial_score", {}).get("weighted_total_100", 0) or 0)
        scores.append(score)
        issues = output.get("consistency_issues", [])
        if not isinstance(issues, list):
            issues = []
        artifact = row.get("artifact_info", {}) if isinstance(row.get("artifact_info", {}), dict) else {}
        student = row.get("student_info", {}) if isinstance(row.get("student_info", {}), dict) else {}
        class_name = str(student.get("class", "")).strip() or "未分班"
        student_id = str(student.get("student_id", "")).strip()
        high_issue_count = sum(1 for item in issues if str(item.get("severity", "")).strip() == "高")
        medium_high_count = sum(1 for item in issues if str(item.get("severity", "")).strip() == "中高")
        risk_index = round((high_issue_count * 2.3) + (medium_high_count * 1.2) + max(0.0, (80.0 - score) / 15.0), 2)
        project_index.append(
            {
                "project_id": str(row.get("project_id", "")).strip(),
                "project_name": str(artifact.get("project_name", "")).strip(),
                "project_type": _normalize_project_type(artifact.get("project_type", "")),
                "project_type_label": _project_type_label(artifact.get("project_type", "")),
                "student_name": str(student.get("name", "")).strip(),
                "student_id": student_id,
                "class_name": class_name,
                "version": int(artifact.get("version", 0) or 0),
                "submit_time": str(artifact.get("submit_time", "")).strip(),
                "score_total_100": round(score, 2),
                "issue_count": len(issues),
                "high_issue_count": high_issue_count,
                "risk_index": risk_index,
            }
        )
        bucket = class_stats.setdefault(
            class_name,
            {
                "class_name": class_name,
                "project_count": 0,
                "score_sum": 0.0,
                "student_ids": set(),
            },
        )
        bucket["project_count"] += 1
        bucket["score_sum"] += score
        if student_id:
            bucket["student_ids"].add(student_id)
        for item in issues:
            rule_id = str(item.get("rule_id", "")).strip()
            if not rule_id:
                continue
            issue_counter[rule_id] = issue_counter.get(rule_id, 0) + 1
    top_3_rules = sorted(issue_counter.items(), key=lambda item: (-item[1], item[0]))[:3]
    project_index.sort(
        key=lambda item: (
            float(item.get("risk_index", 0) or 0),
            str(item.get("submit_time", "")),
            float(item.get("score_total_100", 0) or 0),
        ),
        reverse=True,
    )
    class_index = [
        {
            "class_name": name,
            "project_count": int(bucket.get("project_count", 0) or 0),
            "student_count": len(bucket.get("student_ids", set()) or set()),
            "avg_score_100": round(float(bucket.get("score_sum", 0.0) or 0.0) / max(1, int(bucket.get("project_count", 0) or 0)), 2),
        }
        for name, bucket in class_stats.items()
    ]
    class_index.sort(key=lambda item: (item.get("project_count", 0), item.get("avg_score_100", 0)), reverse=True)
    return {
        "overview": {
            "total_projects": len(latest_rows),
            "total_records": len(submissions),
            "average_score_100": round(sum(scores) / max(1, len(scores)), 2) if scores else 0.0,
            "overall_health_score": round(max(0.0, 100.0 - (sum(issue_counter.values()) / max(1, len(latest_rows))) * 6.0), 2) if latest_rows else 0.0,
        },
        "user_role_summary": role_counts,
        "top_3_business_risks": [
            {
                "rule_id": rule_id,
                "name": _rule_display_name(rule_id),
                "count": count,
            }
            for rule_id, count in top_3_rules
        ],
        "project_snapshot": project_index[:10],
        "project_index": project_index,
        "class_index": class_index[:12],
    }


def _build_admin_kg_overview(limit: int = 72, project_id: str = "", scope_type: str = "", scope_value: str = "", subgraph: str = "") -> Dict[str, Any]:
    query_client.ensure_local_cache(max_age_seconds=4.0)
    requested_project_id = str(project_id or "").strip()
    requested_scope_type = str(scope_type or "").strip().lower()
    requested_scope_value = str(scope_value or "").strip()
    requested_subgraph = str(subgraph or "").strip().lower()
    if requested_subgraph in {"creative", "idea_discovery", "idea_evaluation"}:
        requested_subgraph = "idea"
    elif requested_subgraph in {"business", "model", "business-model", "business_model_canvas"}:
        requested_subgraph = "business_model"
    elif requested_subgraph in {"pitch", "roadshow", "stress", "pitch-stress", "pitch_stress_test"}:
        requested_subgraph = "pitch_stress"
    if requested_subgraph not in _ADMIN_KG_SUBGRAPH_DEFINITIONS:
        requested_subgraph = ""
    subgraph_def = _ADMIN_KG_SUBGRAPH_DEFINITIONS.get(requested_subgraph, {})
    if requested_scope_type not in {"project", "case"}:
        requested_scope_type = "project" if requested_project_id else ""
    if not requested_scope_value and requested_scope_type == "project":
        requested_scope_value = requested_project_id
    scope_mode = requested_scope_type or "global"
    scope_found = not bool(requested_scope_type and requested_scope_value)
    scope_project_name = ""
    scope_case_name = ""
    scope_display_name = ""
    scope_source_file = ""
    node_lookup: Dict[str, Dict[str, Any]] = {}
    edges_raw: List[Dict[str, Any]] = []
    matched_node_keys = set()
    direct_scope_edge_keys = set()
    unique_edge_keys = set()
    project_scope_catalog: List[Dict[str, Any]] = []
    case_scope_catalog: List[Dict[str, Any]] = []

    def _normalize_name(value: Any) -> str:
        return re.sub(r"[^0-9A-Za-z\u4e00-\u9fff]+", "", str(value or "")).lower()

    def _source_tokens(value: Any) -> List[str]:
        normalized = _normalize_mapping_source_file(value)
        if not normalized:
            return []
        base_name = os.path.basename(normalized).strip()
        stem_name = os.path.splitext(base_name)[0].strip()
        return [item for item in [normalized.lower(), base_name.lower(), stem_name.lower()] if item]

    def _source_exact(value: Any) -> str:
        return _normalize_mapping_source_file(value).lower()

    def _split_tags(value: Any) -> List[str]:
        rows: List[str] = []
        if isinstance(value, list):
            candidates = value
        else:
            candidates = re.split(r"[、,，;/；|]+", str(value or ""))
        seen = set()
        for item in candidates:
            text_value = str(item or "").strip()
            normalized = _normalize_name(text_value)
            if not text_value or not normalized or normalized in seen:
                continue
            seen.add(normalized)
            rows.append(text_value)
        return rows

    def _case_catalog_category(value: Any) -> str:
        normalized = _normalize_mapping_source_file(value)
        head = normalized.split("/", 1)[0].strip() if normalized else ""
        for label in ("世纪杯", "互联网+", "创新创业", "挑战杯"):
            if head == label.lower() or label.lower() in head:
                return label
        return "其他案例"

    def _theme_from_text(value: Any) -> str:
        raw = str(value or "").strip()
        if not raw:
            return "案例总览"
        if any(token in raw for token in ("客户细分", "用户画像", "价值主张", "痛点", "场景")):
            return "用户与场景"
        if any(token in raw for token in ("市场", "渠道", "增长", "竞品", "支付意愿")):
            return "市场与增长"
        if any(token in raw for token in ("收入", "成本", "盈利", "现金流", "定价")):
            return "商业与财务"
        if any(token in raw for token in ("调研", "数据", "样本", "验证", "结论", "证据")):
            return "验证与证据"
        if any(token in raw for token in ("里程碑", "资源", "团队", "供应链", "服务")):
            return "执行与交付"
        if any(token in raw for token in ("创新", "方案")):
            return "创新方案"
        if any(token in raw for token in ("合规", "伦理", "授权", "隐私", "版权")):
            return "合规边界"
        if any(token in raw for token in ("规则", "风险", "闭环")):
            return "风险与闭环"
        return "案例总览"

    def _node_case_cluster(item: Dict[str, Any], node_type: str) -> str:
        existing = str(item.get("case_cluster") or "").strip()
        if existing:
            return existing
        node_key = str(node_type or "").strip().lower()
        material_label = str(item.get("material_label") or "").strip()
        material_type = str(item.get("material_type") or "").strip()
        if node_key == "case":
            return "案例锚点"
        if node_key == "projectsection":
            return material_label or ({"business_plan": "商业计划书", "pitch_ppt": "路演PPT", "research_report": "调研报告"}.get(material_type, "案例章节"))
        if node_key == "projectchunk":
            return material_label or ({"business_plan": "商业计划书证据", "pitch_ppt": "路演PPT证据", "research_report": "调研报告证据"}.get(material_type, "案例证据块"))
        if node_key == "hypernode":
            return "超图节点"
        if node_key == "hyperedge":
            return "闭环判断"
        if node_key == "rule":
            return "风险规则"
        if node_key == "rubricdimension":
            return "评分维度"
        if node_key == "concept":
            return "核心概念"
        return node_type or "其他节点"

    def _node_theme_cluster(item: Dict[str, Any], node_type: str) -> str:
        existing = str(item.get("theme_cluster") or item.get("cluster_theme") or "").strip()
        if existing:
            return existing
        node_key = str(node_type or "").strip().lower()
        if node_key == "case":
            return "案例总览"
        if node_key == "rule":
            return "风险与闭环"
        if node_key == "rubricdimension":
            return "评审维度"
        raw = " ".join(
            [
                str(item.get("semantic_label") or "").strip(),
                str(item.get("edge_type") or "").strip(),
                str(item.get("section_label") or "").strip(),
                str(item.get("material_label") or "").strip(),
                str(item.get("name") or "").strip(),
                str(item.get("summary") or "").strip(),
            ]
        )
        return _theme_from_text(raw)

    def _node_quality_tier(item: Dict[str, Any], node_type: str) -> str:
        node_key = str(node_type or "").strip().lower()
        if node_key == "hypernode":
            return "missing" if str(item.get("presence", "")).strip() == "missing" else "present"
        if node_key == "hyperedge":
            return "broken" if str(item.get("status", "")).strip() == "broken" else "closed"
        if len(str(item.get("summary", "")).strip()) >= 40:
            return "rich"
        return "standard"

    def _node_summary(item: Dict[str, Any]) -> str:
        for key in ("summary", "description", "definition", "content", "rule_desc", "reason", "node_value", "criteria", "keywords"):
            value = str(item.get(key, "")).strip()
            if value:
                return _short_text(value, 120)
        semantic_label = str(item.get("semantic_label", "")).strip()
        edge_type = str(item.get("edge_type", "")).strip()
        material_label = str(item.get("material_label", "")).strip()
        section_label = str(item.get("section_label", "")).strip()
        evidence_anchor = str(item.get("evidence_anchor", "")).strip()
        fragments = []
        if semantic_label:
            fragments.append(f"语义节点：{semantic_label}")
        if edge_type:
            fragments.append(f"闭环类型：{edge_type}")
        if material_label:
            fragments.append(f"材料：{material_label}")
        if section_label:
            fragments.append(f"章节：{section_label}")
        if evidence_anchor:
            fragments.append(f"依据：{evidence_anchor}")
        if fragments:
            return _short_text("；".join(fragments), 120)
        return ""

    def _node_original_excerpt(item: Dict[str, Any], node_type: str) -> str:
        node_key = str(node_type or "").strip().lower()
        for key in ("content", "evidence_anchor", "evidence", "node_value", "summary"):
            value = str(item.get(key, "")).strip()
            if not value:
                continue
            limit = 520 if node_key in _ADMIN_KG_CONTENT_NODE_TYPES else 220
            return _short_text(value, limit)
        return ""

    def _subgraph_text(item: Dict[str, Any]) -> str:
        if not isinstance(item, dict):
            return ""
        parts: List[str] = []
        for key in (
            "name",
            "type",
            "summary",
            "content",
            "description",
            "definition",
            "semantic_label",
            "edge_type",
            "section_label",
            "material_label",
            "evidence_anchor",
            "reason",
            "project_name",
            "source_file",
            "case_cluster",
            "theme_cluster",
        ):
            value = str(item.get(key, "")).strip()
            if value:
                parts.append(value)
        for key in ("theme_tags", "project_names", "source_files"):
            value = item.get(key, [])
            if isinstance(value, list):
                parts.extend([str(v).strip() for v in value if str(v).strip()])
        return " ".join(parts)

    def _matches_requested_subgraph_node(item: Dict[str, Any]) -> bool:
        if not requested_subgraph:
            return True
        if not isinstance(item, dict):
            return False
        node_type = str(item.get("type", "")).strip().lower()
        allowed_types = subgraph_def.get("node_types", set())
        if allowed_types and node_type not in allowed_types:
            return False
        haystack = _subgraph_text(item)
        keywords = [str(v).strip() for v in subgraph_def.get("keywords", []) if str(v).strip()]
        return any(keyword.lower() in haystack.lower() for keyword in keywords)

    def _append_unique(values: List[str], value: Any) -> None:
        text_value = str(value or "").strip()
        if not text_value or text_value in values:
            return
        values.append(text_value)

    local_signature = str(query_client.get_local_signature() or "").strip() or "admin_kg:no-signature"
    normalized_limit = max(1, int(limit or 72))
    cache_key = (local_signature, normalized_limit, requested_scope_type, requested_scope_value, requested_subgraph)
    cached_snapshot = None
    with _ADMIN_KG_OVERVIEW_LOCK:
        cached_signature = str(_ADMIN_KG_OVERVIEW_CACHE.get("signature") or "").strip()
        if cached_signature != local_signature:
            _ADMIN_KG_OVERVIEW_CACHE["signature"] = local_signature
            _ADMIN_KG_OVERVIEW_CACHE["snapshot"] = None
            _ADMIN_KG_OVERVIEW_CACHE["views"] = {}
        cached_view = (_ADMIN_KG_OVERVIEW_CACHE.get("views") or {}).get(cache_key)
        if isinstance(cached_view, dict):
            return cached_view
        cached_snapshot = _ADMIN_KG_OVERVIEW_CACHE.get("snapshot")

    if isinstance(cached_snapshot, dict):
        project_scope_catalog = list(cached_snapshot.get("project_scope_catalog", []))
        case_scope_catalog = list(cached_snapshot.get("case_scope_catalog", []))
        node_lookup = cached_snapshot.get("node_lookup", {}) if isinstance(cached_snapshot.get("node_lookup", {}), dict) else {}
        edges_raw = list(cached_snapshot.get("edges_raw", []))
    else:
        seen_project_scopes = set()
        for item in query_client.local_nodes.get("projectprofile", []) if isinstance(query_client.local_nodes.get("projectprofile", []), list) else []:
            if not isinstance(item, dict):
                continue
            current_project_id = str(item.get("project_id", "")).strip()
            if not current_project_id or current_project_id in seen_project_scopes:
                continue
            seen_project_scopes.add(current_project_id)
            project_scope_catalog.append(
                {
                    "scope_type": "project",
                    "scope_value": current_project_id,
                    "name": str(item.get("project_name") or item.get("name") or current_project_id).strip() or current_project_id,
                    "track": str(item.get("track", "")).strip(),
                    "source_file": str(item.get("source_file", "")).strip(),
                }
            )

        seen_case_scopes = set()
        for item in query_client.local_nodes.get("case", []) if isinstance(query_client.local_nodes.get("case", []), list) else []:
            if not isinstance(item, dict):
                continue
            current_source_file = str(item.get("source_file", "")).strip()
            current_name = str(item.get("name", "")).strip()
            current_scope_value = current_source_file or current_name
            if not current_scope_value or current_scope_value in seen_case_scopes:
                continue
            seen_case_scopes.add(current_scope_value)
            case_scope_catalog.append(
                {
                    "scope_type": "case",
                    "scope_value": current_scope_value,
                    "name": current_name or current_scope_value,
                    "track": str(item.get("track", "")).strip(),
                    "source_file": current_source_file,
                    "award_level": str(item.get("award_level", "")).strip(),
                    "category": _case_catalog_category(current_source_file or current_name),
                }
            )

        project_scope_catalog.sort(key=lambda item: (str(item.get("name", "")), str(item.get("scope_value", ""))))
        case_order = {"世纪杯": 0, "互联网+": 1, "创新创业": 2, "挑战杯": 3, "其他案例": 9}
        case_scope_catalog.sort(key=lambda item: (case_order.get(str(item.get("category", "")), 9), str(item.get("name", "")), str(item.get("scope_value", ""))))

        for node_type, rows in query_client.local_nodes.items():
            for item in rows if isinstance(rows, list) else []:
                if not isinstance(item, dict):
                    continue
                name = str(item.get("name", "")).strip()
                if not name:
                    continue
                key = _normalize_name(name)
                if not key:
                    continue
                existing = node_lookup.get(key)
                node_type = str(node_type or "").strip() or "unknown"
                item_category = str(item.get("category", "")).strip() or _case_catalog_category(item.get("source_file", ""))
                item_case_cluster = _node_case_cluster(item, node_type)
                item_theme_cluster = _node_theme_cluster(item, node_type)
                item_theme_tags = _split_tags(item.get("theme_tags", []))
                if existing is None:
                    existing = {
                        "id": name,
                        "name": name,
                        "type": node_type,
                        "track": str(item.get("track", "")).strip(),
                        "summary": _node_summary(item),
                        "project_id": str(item.get("project_id", "")).strip(),
                        "project_name": str(item.get("project_name", "")).strip(),
                        "source_file": str(item.get("source_file", "")).strip(),
                        "semantic_label": str(item.get("semantic_label", "")).strip(),
                        "edge_type": str(item.get("edge_type", "")).strip(),
                        "section_label": str(item.get("section_label", "")).strip(),
                        "material_type": str(item.get("material_type", "")).strip(),
                        "material_label": str(item.get("material_label", "")).strip(),
                        "evidence_anchor": str(item.get("evidence_anchor", "")).strip(),
                        "content": _node_original_excerpt(item, node_type),
                        "source_excerpt": _node_original_excerpt(item, node_type),
                        "presence": str(item.get("presence", "")).strip(),
                        "status": str(item.get("status", "")).strip(),
                        "competition": str(item.get("competition", "")).strip(),
                        "category": item_category,
                        "case_cluster": item_case_cluster,
                        "theme_cluster": item_theme_cluster,
                        "quality_tier": _node_quality_tier(item, node_type),
                        "theme_tags": item_theme_tags,
                        "project_ids": [],
                        "project_names": [],
                        "source_files": [],
                    }
                    node_lookup[key] = existing
                elif not str(existing.get("summary", "")).strip():
                    existing["summary"] = _node_summary(item)
                if not str(existing.get("track", "")).strip():
                    existing["track"] = str(item.get("track", "")).strip()
                if not str(existing.get("project_id", "")).strip():
                    existing["project_id"] = str(item.get("project_id", "")).strip()
                if not str(existing.get("project_name", "")).strip():
                    existing["project_name"] = str(item.get("project_name", "")).strip()
                if not str(existing.get("source_file", "")).strip():
                    existing["source_file"] = str(item.get("source_file", "")).strip()
                if not str(existing.get("semantic_label", "")).strip():
                    existing["semantic_label"] = str(item.get("semantic_label", "")).strip()
                if not str(existing.get("edge_type", "")).strip():
                    existing["edge_type"] = str(item.get("edge_type", "")).strip()
                if not str(existing.get("section_label", "")).strip():
                    existing["section_label"] = str(item.get("section_label", "")).strip()
                if not str(existing.get("material_type", "")).strip():
                    existing["material_type"] = str(item.get("material_type", "")).strip()
                if not str(existing.get("material_label", "")).strip():
                    existing["material_label"] = str(item.get("material_label", "")).strip()
                if not str(existing.get("evidence_anchor", "")).strip():
                    existing["evidence_anchor"] = str(item.get("evidence_anchor", "")).strip()
                if not str(existing.get("content", "")).strip():
                    existing["content"] = _node_original_excerpt(item, node_type)
                if not str(existing.get("source_excerpt", "")).strip():
                    existing["source_excerpt"] = _node_original_excerpt(item, node_type)
                if str(existing.get("type", "")).strip().lower() in _ADMIN_KG_CONTENT_NODE_TYPES and not str(existing.get("evidence_anchor", "")).strip():
                    existing["evidence_anchor"] = _node_original_excerpt(item, node_type)
                if not str(existing.get("presence", "")).strip():
                    existing["presence"] = str(item.get("presence", "")).strip()
                if not str(existing.get("status", "")).strip():
                    existing["status"] = str(item.get("status", "")).strip()
                if not str(existing.get("competition", "")).strip():
                    existing["competition"] = str(item.get("competition", "")).strip()
                if not str(existing.get("category", "")).strip():
                    existing["category"] = item_category
                if not str(existing.get("case_cluster", "")).strip():
                    existing["case_cluster"] = item_case_cluster
                if not str(existing.get("theme_cluster", "")).strip():
                    existing["theme_cluster"] = item_theme_cluster
                if not str(existing.get("quality_tier", "")).strip():
                    existing["quality_tier"] = _node_quality_tier(item, node_type)
                existing.setdefault("theme_tags", [])
                for tag in item_theme_tags:
                    _append_unique(existing["theme_tags"], tag)
                _append_unique(existing["project_ids"], item.get("project_id", ""))
                _append_unique(existing["project_names"], item.get("project_name", ""))
                _append_unique(existing["source_files"], item.get("source_file", ""))

        for relation_bucket, rows in query_client.local_relations.items():
            for item in rows if isinstance(rows, list) else []:
                if not isinstance(item, dict):
                    continue
                source = str(item.get("source", "")).strip()
                target = str(item.get("target", "")).strip()
                relation_type = str(item.get("relation_type", "")).strip() or str(relation_bucket or "").strip() or "RELATED_TO"
                if not source or not target:
                    continue
                source_key = _normalize_name(source)
                target_key = _normalize_name(target)
                if not source_key or not target_key or source_key == target_key:
                    continue
                unique_key = (source_key, target_key, relation_type)
                if unique_key in unique_edge_keys:
                    continue
                unique_edge_keys.add(unique_key)
                if source_key not in node_lookup:
                    node_lookup[source_key] = {
                        "id": source,
                        "name": source,
                        "type": str(item.get("source_type", "")).strip().lower() or "unknown",
                        "track": "",
                        "summary": "",
                        "project_id": "",
                        "project_name": "",
                        "source_file": "",
                        "semantic_label": "",
                        "edge_type": "",
                        "section_label": "",
                        "material_type": "",
                        "material_label": "",
                        "evidence_anchor": "",
                        "content": "",
                        "source_excerpt": "",
                        "presence": "",
                        "status": "",
                        "competition": "",
                        "category": _case_catalog_category(item.get("source_file", "")),
                        "case_cluster": "",
                        "theme_cluster": "",
                        "quality_tier": "",
                        "theme_tags": [],
                        "project_ids": [],
                        "project_names": [],
                        "source_files": [],
                    }
                if target_key not in node_lookup:
                    node_lookup[target_key] = {
                        "id": target,
                        "name": target,
                        "type": str(item.get("target_type", "")).strip().lower() or "unknown",
                        "track": "",
                        "summary": "",
                        "project_id": "",
                        "project_name": "",
                        "source_file": "",
                        "semantic_label": "",
                        "edge_type": "",
                        "section_label": "",
                        "material_type": "",
                        "material_label": "",
                        "evidence_anchor": "",
                        "content": "",
                        "source_excerpt": "",
                        "presence": "",
                        "status": "",
                        "competition": "",
                        "category": _case_catalog_category(item.get("source_file", "")),
                        "case_cluster": "",
                        "theme_cluster": "",
                        "quality_tier": "",
                        "theme_tags": [],
                        "project_ids": [],
                        "project_names": [],
                        "source_files": [],
                    }
                edges_raw.append(
                    {
                        "source_key": source_key,
                        "target_key": target_key,
                        "source": source,
                        "target": target,
                        "relation_type": relation_type,
                        "project_id": str(item.get("project_id", "")).strip(),
                        "project_name": str(item.get("project_name", "")).strip(),
                        "source_file": str(item.get("source_file", "")).strip(),
                        "source_type": str(item.get("source_type", "")).strip(),
                        "target_type": str(item.get("target_type", "")).strip(),
                        "evidence": str(item.get("evidence", "")).strip(),
                        "matched_term": str(item.get("matched_term", "") or item.get("matched_terms", "")).strip(),
                        "mapping_origin": str(item.get("mapping_origin", "")).strip(),
                    }
                )

        snapshot_payload = {
            "project_scope_catalog": project_scope_catalog,
            "case_scope_catalog": case_scope_catalog,
            "node_lookup": node_lookup,
            "edges_raw": edges_raw,
        }
        with _ADMIN_KG_OVERVIEW_LOCK:
            if str(_ADMIN_KG_OVERVIEW_CACHE.get("signature") or "").strip() == local_signature:
                _ADMIN_KG_OVERVIEW_CACHE["snapshot"] = snapshot_payload

    scope_source_tokens = set()
    scope_source_exact = ""
    scope_name_norm = ""
    if requested_scope_type == "project" and requested_scope_value:
        scope_mode = "project"
        for item in query_client.local_nodes.get("projectprofile", []) if isinstance(query_client.local_nodes.get("projectprofile", []), list) else []:
            if not isinstance(item, dict):
                continue
            if str(item.get("project_id", "")).strip() != requested_scope_value:
                continue
            scope_project_name = str(item.get("project_name") or item.get("name") or "").strip()
            scope_source_file = str(item.get("source_file", "")).strip()
            scope_display_name = scope_project_name or requested_scope_value
            scope_found = True
            break
        if not scope_found:
            latest_row = None
            for row in load_submissions():
                if str(row.get("project_id", "")).strip() != requested_scope_value:
                    continue
                current_version = int(row.get("artifact_info", {}).get("version", 0) or 0)
                current_submit_time = str(row.get("artifact_info", {}).get("submit_time", "")).strip()
                if latest_row is None:
                    latest_row = row
                    continue
                latest_version = int(latest_row.get("artifact_info", {}).get("version", 0) or 0)
                latest_submit_time = str(latest_row.get("artifact_info", {}).get("submit_time", "")).strip()
                if current_version > latest_version or (current_version == latest_version and current_submit_time > latest_submit_time):
                    latest_row = row
            if latest_row:
                artifact = latest_row.get("artifact_info", {}) if isinstance(latest_row.get("artifact_info", {}), dict) else {}
                scope_project_name = str(artifact.get("project_name", "")).strip()
                scope_source_file = str(artifact.get("uploaded_file_name") or artifact.get("file_name") or "").strip()
                scope_display_name = scope_project_name or requested_scope_value
                scope_found = True
        scope_source_tokens = set(_source_tokens(scope_source_file))
        scope_source_exact = _source_exact(scope_source_file)
        scope_name_norm = _normalize_name(scope_project_name or requested_scope_value)
    elif requested_scope_type == "case" and requested_scope_value:
        scope_mode = "case"
        for item in query_client.local_nodes.get("case", []) if isinstance(query_client.local_nodes.get("case", []), list) else []:
            if not isinstance(item, dict):
                continue
            item_source_file = str(item.get("source_file", "")).strip()
            item_name = str(item.get("name", "")).strip()
            if requested_scope_value not in {item_source_file, item_name}:
                continue
            scope_case_name = item_name or requested_scope_value
            scope_source_file = item_source_file
            scope_display_name = scope_case_name or requested_scope_value
            scope_found = True
            break
        if not scope_display_name:
            scope_display_name = requested_scope_value
        scope_source_exact = _source_exact(scope_source_file or requested_scope_value)
        scope_name_norm = _normalize_name(scope_case_name or requested_scope_value)

    def _matches_scope(item: Dict[str, Any]) -> bool:
        if not requested_scope_type or not requested_scope_value or not isinstance(item, dict):
            return False
        item_name = str(item.get("name", "")).strip()
        item_project_id = str(item.get("project_id", "")).strip()
        item_project_name = str(item.get("project_name", "")).strip()
        item_project_ids = [str(value).strip() for value in item.get("project_ids", []) if str(value).strip()] if isinstance(item.get("project_ids", []), list) else []
        item_project_names = [str(value).strip() for value in item.get("project_names", []) if str(value).strip()] if isinstance(item.get("project_names", []), list) else []
        item_source_files = [str(value).strip() for value in item.get("source_files", []) if str(value).strip()] if isinstance(item.get("source_files", []), list) else []
        if requested_scope_type == "project":
            if item_project_id and item_project_id == requested_scope_value:
                return True
            if requested_scope_value in item_project_ids:
                return True
            if scope_project_name and (item_project_name == scope_project_name or scope_project_name in item_project_names):
                return True
        elif requested_scope_type == "case":
            if scope_source_exact and (
                _source_exact(item.get("source_file", "")) == scope_source_exact
                or scope_source_exact in {_source_exact(value) for value in item_source_files}
            ):
                return True
            if scope_name_norm and (
                _normalize_name(item_name) == scope_name_norm
                or _normalize_name(item_project_name) == scope_name_norm
                or scope_name_norm in {_normalize_name(value) for value in item_project_names}
                or _normalize_name(item.get("source", "")) == scope_name_norm
                or _normalize_name(item.get("target", "")) == scope_name_norm
            ):
                return True
        if requested_scope_type == "project" and scope_source_tokens:
            item_tokens = set(_source_tokens(item.get("source_file", "")))
            for value in item_source_files:
                item_tokens.update(_source_tokens(value))
            if item_tokens.intersection(scope_source_tokens):
                return True
        return False

    for key, node in node_lookup.items():
        if _matches_scope(node):
            matched_node_keys.add(key)

    for edge in edges_raw:
        unique_key = (edge["source_key"], edge["target_key"], edge["relation_type"])
        if _matches_scope(edge):
            direct_scope_edge_keys.add(unique_key)

    initial_scope_keys = set()
    primary_scope_keys = set()
    domain_node_keys = set(node_lookup.keys())
    domain_edges = list(edges_raw)
    if requested_scope_type and requested_scope_value:
        primary_scope_keys.update(matched_node_keys)
        initial_scope_keys.update(matched_node_keys)
        scoped_edges: List[Dict[str, Any]] = []
        for edge in edges_raw:
            unique_key = (edge["source_key"], edge["target_key"], edge["relation_type"])
            if unique_key not in direct_scope_edge_keys:
                continue
            scoped_edges.append(edge)
            initial_scope_keys.add(edge["source_key"])
            initial_scope_keys.add(edge["target_key"])
        if not primary_scope_keys:
            primary_scope_keys.update(initial_scope_keys)
        domain_node_keys = set(initial_scope_keys)
        domain_edges = scoped_edges

    if requested_subgraph:
        keyword_rows = [str(value).strip() for value in subgraph_def.get("keywords", []) if str(value).strip()]
        explicit_match_keys = {
            key
            for key in domain_node_keys
            if _matches_requested_subgraph_node(node_lookup.get(key, {}) if isinstance(node_lookup.get(key, {}), dict) else {})
        }
        relation_match_edges = []
        relation_match_edge_keys = set()
        for edge in domain_edges:
            edge_key = (edge["source_key"], edge["target_key"], edge["relation_type"])
            relation_text = " ".join(
                [
                    str(edge.get("relation_type", "")).strip(),
                    str(edge.get("source", "")).strip(),
                    str(edge.get("target", "")).strip(),
                    str(edge.get("source_file", "")).strip(),
                    _subgraph_text(node_lookup.get(edge.get("source_key", ""), {})),
                    _subgraph_text(node_lookup.get(edge.get("target_key", ""), {})),
                ]
            )
            if any(keyword.lower() in relation_text.lower() for keyword in keyword_rows):
                relation_match_edges.append(edge)
                relation_match_edge_keys.add(edge_key)
                explicit_match_keys.add(edge["source_key"])
                explicit_match_keys.add(edge["target_key"])
        expanded_keys = set(explicit_match_keys)
        for edge in domain_edges:
            if edge["source_key"] in explicit_match_keys or edge["target_key"] in explicit_match_keys:
                edge_key = (edge["source_key"], edge["target_key"], edge["relation_type"])
                source_node = node_lookup.get(edge["source_key"], {}) if isinstance(node_lookup.get(edge["source_key"], {}), dict) else {}
                target_node = node_lookup.get(edge["target_key"], {}) if isinstance(node_lookup.get(edge["target_key"], {}), dict) else {}
                source_type = str(source_node.get("type", "")).strip().lower()
                target_type = str(target_node.get("type", "")).strip().lower()
                source_is_broad = edge["source_key"] in explicit_match_keys and source_type in {"case", "projectprofile"}
                target_is_broad = edge["target_key"] in explicit_match_keys and target_type in {"case", "projectprofile"}
                if edge_key not in relation_match_edge_keys and (source_is_broad or target_is_broad):
                    continue
                if source_type in _ADMIN_KG_HIGH_VALUE_NODE_TYPES:
                    expanded_keys.add(edge["source_key"])
                if target_type in _ADMIN_KG_HIGH_VALUE_NODE_TYPES:
                    expanded_keys.add(edge["target_key"])
                if source_type in _ADMIN_KG_CONTENT_NODE_TYPES or target_type in _ADMIN_KG_CONTENT_NODE_TYPES:
                    expanded_keys.add(edge["source_key"])
                    expanded_keys.add(edge["target_key"])
        domain_node_keys = {key for key in expanded_keys if key in node_lookup}
        domain_edges = [
            edge for edge in domain_edges
            if edge["source_key"] in domain_node_keys and edge["target_key"] in domain_node_keys
        ]

    domain_node_keys = {
        key for key in domain_node_keys
        if str((node_lookup.get(key, {}) if isinstance(node_lookup.get(key, {}), dict) else {}).get("type", "")).strip().lower()
        in _ADMIN_KG_HIGH_VALUE_NODE_TYPES
    }
    domain_edges = [
        edge for edge in domain_edges
        if edge["source_key"] in domain_node_keys and edge["target_key"] in domain_node_keys
    ]

    degree_map: Dict[str, int] = {}
    relation_type_counts: Dict[str, int] = {}
    adjacency_map: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for edge in domain_edges:
        relation_type = str(edge.get("relation_type", "")).strip() or "RELATED_TO"
        relation_type_counts[relation_type] = relation_type_counts.get(relation_type, 0) + 1
        degree_map[edge["source_key"]] = degree_map.get(edge["source_key"], 0) + 1
        degree_map[edge["target_key"]] = degree_map.get(edge["target_key"], 0) + 1
        adjacency_map[edge["source_key"]].append(edge)
        adjacency_map[edge["target_key"]].append(edge)

    connected_node_keys = {key for key in domain_node_keys if int(degree_map.get(key, 0) or 0) > 0}
    if connected_node_keys:
        domain_node_keys = connected_node_keys
    domain_edges = [
        edge for edge in domain_edges
        if edge["source_key"] in domain_node_keys and edge["target_key"] in domain_node_keys
    ]

    node_type_counts: Dict[str, int] = {}
    for key in domain_node_keys:
        node_type = str(node_lookup.get(key, {}).get("type", "")).strip() or "unknown"
        node_type_counts[node_type] = node_type_counts.get(node_type, 0) + 1

    def _admin_node_type_rank(node_type: str) -> int:
        node_key = str(node_type or "").strip().lower()
        if node_key in {"case", "projectprofile"}:
            return 0
        if node_key in {"hyperedge", "hypernode"}:
            return 1
        if node_key in {"rule", "rubricdimension", "concept", "method", "playbook", "task"}:
            return 2
        if node_key == "projectsection":
            return 3
        if node_key == "projectchunk":
            return 4
        return 5

    def _admin_subgraph_rank(item_key: str) -> int:
        if not requested_subgraph:
            return 0
        node = node_lookup.get(item_key, {}) if isinstance(node_lookup.get(item_key, {}), dict) else {}
        themes = {str(value).strip() for value in subgraph_def.get("themes", set()) if str(value).strip()}
        theme = str(node.get("theme_cluster") or node.get("cluster_theme") or "").strip()
        if theme and theme in themes:
            return 0
        if _matches_requested_subgraph_node(node):
            return 1
        return 2

    if requested_scope_type and requested_scope_value:
        def _scope_node_rank(item_key: str) -> Tuple[int, int, int, int, int, int, str, str]:
            node = node_lookup.get(item_key, {}) if isinstance(node_lookup.get(item_key, {}), dict) else {}
            quality = str(node.get("quality_tier", "")).strip()
            quality_rank = 0
            if quality in {"present", "closed", "rich"}:
                quality_rank = 2
            elif quality in {"standard"}:
                quality_rank = 1
            node_type = str(node.get("type", "")).strip().lower()
            content_rank = 2 if node_type in _ADMIN_KG_CONTENT_NODE_TYPES else (1 if str(node.get("source_excerpt", "")).strip() else 0)
            return (
                0 if item_key in primary_scope_keys else 1,
                _admin_subgraph_rank(item_key),
                _admin_node_type_rank(node_type),
                -quality_rank,
                -content_rank,
                -int(degree_map.get(item_key, 0) or 0),
                str(node.get("type", "")),
                str(node.get("name", "")),
            )
        ranked_keys = sorted(
            domain_node_keys,
            key=_scope_node_rank,
        )
        selected_target = min(len(ranked_keys), max(48, int(limit or 72)))
    else:
        ranked_keys = sorted(
            domain_node_keys,
            key=lambda item: (
                _admin_subgraph_rank(item),
                _admin_node_type_rank(str(node_lookup.get(item, {}).get("type", "")).strip().lower()),
                -int(degree_map.get(item, 0) or 0),
                str(node_lookup.get(item, {}).get("type", "")),
                str(node_lookup.get(item, {}).get("name", "")),
            ),
        )
        selected_target = min(len(ranked_keys), max(24, int(limit or 72)))
    selected_keys = ranked_keys[:selected_target]
    selected_set = set(selected_keys)

    def _content_leaf_neighbors(seed_keys: List[str], cap: int) -> List[str]:
        rows: List[str] = []
        seen_leaf = set()
        for seed in seed_keys:
            for edge in adjacency_map.get(seed, [])[:80]:
                other_key = edge["target_key"] if edge["source_key"] == seed else edge["source_key"]
                if other_key in selected_set or other_key in seen_leaf:
                    continue
                other_node = node_lookup.get(other_key, {}) if isinstance(node_lookup.get(other_key, {}), dict) else {}
                other_type = str(other_node.get("type", "")).strip().lower()
                if other_type not in _ADMIN_KG_CONTENT_NODE_TYPES:
                    continue
                if not str(other_node.get("source_excerpt") or other_node.get("content") or other_node.get("summary") or "").strip():
                    continue
                seen_leaf.add(other_key)
                rows.append(other_key)
                if len(rows) >= cap:
                    return rows
        return rows

    leaf_budget = 96 if requested_scope_type and requested_scope_value else (72 if requested_subgraph else 36)
    for key in _content_leaf_neighbors(selected_keys, leaf_budget):
        selected_keys.append(key)
        selected_set.add(key)

    visible_degree_map: Dict[str, int] = {}
    for edge in domain_edges:
        if edge["source_key"] not in selected_set or edge["target_key"] not in selected_set:
            continue
        visible_degree_map[edge["source_key"]] = visible_degree_map.get(edge["source_key"], 0) + 1
        visible_degree_map[edge["target_key"]] = visible_degree_map.get(edge["target_key"], 0) + 1
    if visible_degree_map:
        selected_keys = [
            key for key in selected_keys
            if int(visible_degree_map.get(key, 0) or 0) > 0 or key in primary_scope_keys
        ]
        selected_set = set(selected_keys)

    graph_nodes: List[Dict[str, Any]] = []
    for key in selected_keys:
        node = dict(node_lookup.get(key, {}))
        if not node:
            continue
        node["degree"] = int(visible_degree_map.get(key, degree_map.get(key, 0)) or 0)
        node["is_original_leaf"] = str(node.get("type", "")).strip().lower() in _ADMIN_KG_CONTENT_NODE_TYPES
        graph_nodes.append(node)

    graph_edges: List[Dict[str, Any]] = []
    edge_cap = len(domain_edges) if selected_target >= len(ranked_keys) else max(80, min(max(limit, 24) * 4, 2400 if (requested_scope_type and requested_scope_value) else 900))
    for edge in sorted(domain_edges, key=lambda item: (degree_map.get(item["source_key"], 0) + degree_map.get(item["target_key"], 0)), reverse=True):
        if edge["source_key"] not in selected_set or edge["target_key"] not in selected_set:
            continue
        graph_edges.append(
            {
                "source": node_lookup.get(edge["source_key"], {}).get("id", edge["source"]),
                "target": node_lookup.get(edge["target_key"], {}).get("id", edge["target"]),
                "relation_type": edge["relation_type"],
                "project_id": edge.get("project_id", ""),
                "project_name": edge.get("project_name", ""),
                "source_file": edge.get("source_file", ""),
                "source_type": edge.get("source_type", ""),
                "target_type": edge.get("target_type", ""),
                "evidence": edge.get("evidence", ""),
            }
        )
        if len(graph_edges) >= edge_cap:
            break

    node_type_summary = [
        {"type": node_type, "count": count}
        for node_type, count in sorted(node_type_counts.items(), key=lambda item: (-item[1], item[0]))
    ]
    case_cluster_counts: Dict[str, int] = {}
    theme_cluster_counts: Dict[str, int] = {}
    for key in domain_node_keys:
        node = node_lookup.get(key, {}) if isinstance(node_lookup.get(key, {}), dict) else {}
        case_cluster = str(node.get("case_cluster", "")).strip()
        theme_cluster = str(node.get("theme_cluster", "")).strip()
        if case_cluster:
            case_cluster_counts[case_cluster] = case_cluster_counts.get(case_cluster, 0) + 1
        if theme_cluster:
            theme_cluster_counts[theme_cluster] = theme_cluster_counts.get(theme_cluster, 0) + 1
    case_cluster_summary = [
        {"type": cluster_type, "count": count}
        for cluster_type, count in sorted(case_cluster_counts.items(), key=lambda item: (-item[1], item[0]))
    ]
    theme_cluster_summary = [
        {"type": cluster_type, "count": count}
        for cluster_type, count in sorted(theme_cluster_counts.items(), key=lambda item: (-item[1], item[0]))
    ]
    relation_type_summary = [
        {"type": rel_type, "count": count}
        for rel_type, count in sorted(relation_type_counts.items(), key=lambda item: (-item[1], item[0]))
    ]
    response = {
        "scope": {
            "mode": scope_mode,
            "scope_type": requested_scope_type,
            "scope_value": requested_scope_value,
            "display_name": scope_display_name or scope_project_name or scope_case_name or requested_scope_value,
            "project_id": requested_scope_value if requested_scope_type == "project" else "",
            "project_name": scope_project_name,
            "case_name": scope_case_name,
            "source_file": scope_source_file,
            "category": _case_catalog_category(scope_source_file or requested_scope_value) if requested_scope_type == "case" else "",
            "found": scope_found,
        },
        "subgraph": {
            "id": requested_subgraph,
            "label": str(subgraph_def.get("label", "全局精简图谱")).strip() or "全局精简图谱",
            "description": str(subgraph_def.get("description", "过滤无边孤点，优先展示可回链到项目原文的高价值节点。")).strip()
            or "过滤无边孤点，优先展示可回链到项目原文的高价值节点。",
            "keywords": [str(value).strip() for value in subgraph_def.get("keywords", []) if str(value).strip()][:12],
        },
        "scope_catalog": {
            "projects": project_scope_catalog,
            "cases": case_scope_catalog,
        },
        "overview": {
            "total_node_types": len(node_type_summary),
            "total_relation_types": len(relation_type_summary),
            "total_nodes": len(domain_node_keys),
            "total_relations": len(domain_edges),
            "raw_total_nodes": len(domain_node_keys),
            "raw_total_relations": len(domain_edges),
            "graph_nodes": len(graph_nodes),
            "graph_edges": len(graph_edges),
        },
        "node_type_summary": node_type_summary,
        "case_cluster_summary": case_cluster_summary,
        "theme_cluster_summary": theme_cluster_summary,
        "relation_type_summary": relation_type_summary,
        "graph": {
            "nodes": graph_nodes,
            "edges": graph_edges,
        },
    }
    with _ADMIN_KG_OVERVIEW_LOCK:
        if str(_ADMIN_KG_OVERVIEW_CACHE.get("signature") or "").strip() == local_signature:
            views = _ADMIN_KG_OVERVIEW_CACHE.setdefault("views", {})
            views[cache_key] = response
            while len(views) > 96:
                try:
                    views.pop(next(iter(views)))
                except StopIteration:
                    break
    return response


def _teacher_agent_fallback(agent: str, context: Dict[str, Any]) -> str:
    total = float(context.get("score_total_100", 0) or 0)
    project_name = str(context.get("project_name", "当前项目"))
    student_name = str(context.get("student_name", "该学生"))
    highest_risk = context.get("highest_risk_project", {}) if isinstance(context.get("highest_risk_project", {}), dict) else {}
    dim_scores = context.get("dimension_scores", {}) if isinstance(context.get("dimension_scores", {}), dict) else {}
    dim_details = context.get("dimension_details", []) if isinstance(context.get("dimension_details", []), list) else []
    top_issues = context.get("top_issues", []) if isinstance(context.get("top_issues", []), list) else []
    next_step = str(context.get("next_step", "")).strip()
    weakest_dims = sorted(
        [(str(name).strip(), float(value or 0.0)) for name, value in dim_scores.items() if str(name).strip()],
        key=lambda item: item[1],
    )[:3]
    detail_map = {
        str(item.get("name", "")).strip(): item
        for item in dim_details
        if isinstance(item, dict) and str(item.get("name", "")).strip()
    }
    weakest_text = "、".join([f"{name}({value:.2f}/10)" for name, value in weakest_dims]) if weakest_dims else "暂无维度数据"
    top_issue = top_issues[0] if top_issues else {}
    top_issue_text = ""
    if isinstance(top_issue, dict):
        top_issue_text = f"{str(top_issue.get('rule_id', '')).strip()} {str(top_issue.get('name', '')).strip()}：{str(top_issue.get('reason', '') or top_issue.get('description', '')).strip()}"

    if agent == "evaluator":
        suggested_low = round(max(0.0, min(100.0, total - 2.0)), 1)
        suggested_high = round(max(0.0, min(100.0, total + 2.0)), 1)
        weakest_lines = []
        for idx, (name, value) in enumerate(weakest_dims, start=1):
            detail = detail_map.get(name, {})
            rationale = str(detail.get("display_rationale", "") or detail.get("llm_reason", "")).strip()
            missing = [str(v).strip() for v in (detail.get("missing_evidence", []) or detail.get("display_missing_evidence", []))[:2] if str(v).strip()]
            fix_24h = str(detail.get("fix_24h", "") or detail.get("minimal_fix_24h", "")).strip()
            quote = str(detail.get("evidence_anchor_quote", "")).strip()
            line = f"- {idx}. {name}：当前 {value:.2f}/10"
            if missing:
                line += f"；缺失证据：{'、'.join(missing)}"
            else:
                line += "；证据支撑不足"
            if quote:
                line += f"；原文锚点：「{quote[:50]}」"
            if rationale:
                line += f"；评分理由：{rationale[:80]}"
            if fix_24h:
                line += f"；24h修复：{fix_24h[:60]}"
            weakest_lines.append(line)
        if not weakest_lines:
            weakest_lines.append("- 当前缺少逐维评分细项，请先回到项目看板核对评分明细。")

        issue_lines = []
        for idx, issue in enumerate(top_issues[:3], start=1):
            if not isinstance(issue, dict):
                continue
            rule_id = str(issue.get("rule_id", "")).strip()
            issue_name = str(issue.get("name", "")).strip()
            severity = str(issue.get("severity", "")).strip()
            reason = str(issue.get("reason", "") or issue.get("description", "")).strip()
            anchor = str(issue.get("problem_anchor", "") or issue.get("llm_evidence_quote", "")).strip()
            fix_dir = str(issue.get("fix_direction", "")).strip()
            line = f"- {idx}. 规则 `{rule_id}`（{severity}）{issue_name}：{reason[:80]}"
            if anchor:
                line += f"；定位：「{anchor[:50]}」"
            if fix_dir:
                line += f"；修复方向：{fix_dir[:60]}"
            issue_lines.append(line)

        action_lines = []
        if weakest_dims:
            first_dim = weakest_dims[0][0].strip()
            first_detail = detail_map.get(first_dim, {})
            first_missing = [str(v).strip() for v in (first_detail.get("missing_evidence", []) or [])[:2] if str(v).strip()]
            if first_missing:
                action_lines.append(f"- 优先检查维度「{first_dim}」，让学生补充{('、'.join(first_missing))}后再决定是否上调该维度分数。")
            else:
                action_lines.append(f"- 优先检查维度「{first_dim}」（{weakest_dims[0][1]:.2f}/10），核对其中每条结论是否有对应的数据来源和页码。")
        if top_issue_text:
            action_lines.append(f"- 核实问题 `{str(top_issue.get('rule_id', '')).strip()}` 是否已修复，如未修复则暂不上调总分。")
        if len(weakest_dims) >= 2:
            second_dim = weakest_dims[1][0].strip()
            action_lines.append(f"- 维度「{second_dim}」（{weakest_dims[1][1]:.2f}/10）如果学生能补齐原始附件和页码索引，可考虑上调至 {(weakest_dims[1][1] + 1.0):.1f}/10。")
        if not action_lines:
            action_lines.append("- 请先回到项目看板核对评分明细，再决定具体评分调整方向。")

        return (
            "### 评价专员建议\n"
            f"- 当前项目：{project_name}，学生：{student_name}，当前总分：{total:.2f}/100\n"
            f"- 建议评分区间：{suggested_low}-{suggested_high}/100\n"
            f"- 当前最低分维度：{weakest_text}\n\n"
            "### 逐维度扣分依据\n"
            + "\n".join(weakest_lines)
            + "\n\n### 规则命中与风险点\n"
            + ("\n".join(issue_lines) if issue_lines else "- 当前未返回稳定规则命中。")
            + "\n\n### 评分动作建议\n"
            + "\n".join(action_lines)
        )

    plan_lines = []
    for idx, (name, _value) in enumerate(weakest_dims[:2], start=1):
        detail = detail_map.get(name, {})
        fix_24h = str(detail.get("fix_24h", "") or detail.get("minimal_fix_24h", "")).strip()
        missing = [str(v).strip() for v in (detail.get("missing_evidence", []) or [])[:2] if str(v).strip()]
        rationale = str(detail.get("display_rationale", "") or detail.get("llm_reason", "")).strip()
        if fix_24h:
            plan_lines.append(f"- P{idx}：{name} — {fix_24h}")
        elif missing:
            plan_lines.append(f"- P{idx}：{name} — 要求学生补充{('、'.join(missing))}，标注来源和页码")
        else:
            plan_lines.append(f"- P{idx}：{name} — 要求学生将该维度的定性结论改写为带数据来源的定量表述")
        if rationale:
            plan_lines.append(f"  ↳ 当前评分理由：{rationale[:80]}")
    if not plan_lines:
        plan_lines.append("- P1：先锁定当前班级最高风险项目，再按最低分维度布置修复动作。")

    risk_line = ""
    if highest_risk:
        risk_project = str(highest_risk.get("project_name", "") or highest_risk.get("project_id", "-")).strip()
        risk_index = str(highest_risk.get("risk_index", "-")).strip()
        risk_reasons = highest_risk.get("reasons", [])
        risk_line = f"- 当前风险最高项目：{risk_project}（风险指数 {risk_index}）"
        if isinstance(risk_reasons, list) and risk_reasons:
            risk_line += f"；原因：{'、'.join([str(v).strip() for v in risk_reasons[:2] if str(v).strip()])}"
    else:
        risk_line = "- 当前暂无高风险项目标记。"

    issue_summary_lines = []
    for issue in top_issues[:3]:
        if not isinstance(issue, dict):
            continue
        rule_id = str(issue.get("rule_id", "")).strip()
        issue_name = str(issue.get("name", "")).strip()
        reason = str(issue.get("reason", "") or issue.get("description", "")).strip()
        issue_summary_lines.append(f"- `{rule_id}`（{issue_name}）：{reason[:80]}")

    next_step_section = ""
    if next_step:
        next_step_section = f"\n\n### 下一步建议摘要\n{next_step[:300]}"

    return (
        f"### 教师助手速览\n"
        f"- 当前项目：{project_name}，学生：{student_name}，当前总分：{total:.2f}/100\n"
        f"- 当前最低分维度：{weakest_text}\n"
        f"{risk_line}\n\n"
        "### 本项目问题清单\n"
        + ("\n".join(issue_summary_lines) if issue_summary_lines else "- 请先回看看板中的 Top 问题。")
        + "\n\n### 本周教学动作\n"
        + "\n".join(plan_lines)
        + "\n\n### 验收口径\n"
        + "- 学生必须补到「结论-数据-来源-页码」四列闭环。\n"
        + "- 本轮先看最低分维度是否真正抬升，再决定是否进入下一轮答辩训练。"
        + next_step_section
    )


def _run_teacher_agent(
    agent: str,
    question: str,
    context: Dict[str, Any],
    history: List[Dict[str, str]],
) -> Dict[str, Any]:
    role_name = "教师助手" if agent == "teacher_helper" else "评价专员"
    fallback = _teacher_agent_fallback(agent, context)
    if agent == "teacher_helper" and is_student_ability_question(question):
        profile = context.get("student_ability_profile", {})
        if isinstance(profile, dict) and profile:
            return {
                "answer": format_student_ability_summary(
                    profile=profile,
                    student_name=str(context.get("student_name", "")).strip(),
                    student_id=str(context.get("student_id", "")).strip(),
                ),
                "llm_status": {
                    "configured": False,
                    "attempted": False,
                    "used": False,
                    "source": "ability_profile_local",
                    "model": "",
                    "error": "",
                },
            }
    prompt = (
        build_teacher_helper_prompt(context=context, history=history, question=question)
        if agent == "teacher_helper"
        else build_evaluator_prompt(context=context, history=history, question=question)
    )
    timeout = _env_int("TEACHER_AGENT_TIMEOUT", 180, 30, 300)
    content, llm_error = deepseek_generate(
        prompt=prompt,
        timeout=timeout,
        max_tokens=1400,
        temperature=0.15 if role_name == "评价专员" else 0.2,
    )
    if content is None:
        return {
            "answer": fallback,
            "llm_status": {
                "configured": _llm_runtime_status(probe=False).get("configured", False),
                "attempted": True,
                "used": False,
                "source": "fallback_exception",
                "model": _llm_runtime_status(probe=False).get("model", ""),
                "error": str(llm_error or "LLM调用失败")[:240],
            },
        }
    output = str(content).strip()
    if len(output) < 20:
        return {
            "answer": fallback,
            "llm_status": {
                "configured": _llm_runtime_status(probe=False).get("configured", False),
                "attempted": True,
                "used": False,
                "source": "fallback_invalid_output",
                "model": _llm_runtime_status(probe=False).get("model", ""),
                "error": "LLM输出过短",
            },
        }
    return {
        "answer": output,
        "llm_status": {
            "configured": _llm_runtime_status(probe=False).get("configured", False),
            "attempted": True,
            "used": True,
            "source": "llm",
            "model": _llm_runtime_status(probe=False).get("model", ""),
            "error": "",
        },
    }


def extract_focus_text_from_record(record: Dict[str, Any], pages: List[int]) -> str:
    artifact = record.get("artifact_info", {})
    project_id = str((record or {}).get("project_id", "")).strip()
    version = int((artifact.get("version", 0) or 0))
    file_path = _resolve_uploaded_artifact_path(artifact, project_id=project_id, version=version)
    file_name = str(artifact.get("uploaded_file_name", "")).strip() or str(artifact.get("file_name", "")).strip()
    if not file_path:
        return ""
    lower = file_name.lower()
    if lower.endswith(".pdf"):
        return extract_pdf_pages_text_by_path(file_path, pages)
    return ""


def collect_recent_focus_pages(history: List[Dict[str, Any]], limit: int = 5) -> List[int]:
    pages: List[int] = []
    rows = history[-24:] if isinstance(history, list) else []
    for row in reversed(rows):
        if str(row.get("role", "")).strip() != "user":
            continue
        current = parse_focus_pages(str(row.get("content", "")))
        if current:
            pages = current
            break
    return pages[:max(1, min(limit, 12))]


def _is_rewrite_request(question: str) -> bool:
    text = str(question or "").strip()
    if not text:
        return False
    rewrite_tokens = ["重写", "改写", "润色", "改稿", "重构表达", "重写示例", "帮我重写"]
    return any(token in text for token in rewrite_tokens)


def _extract_targeted_sections(text: str) -> Optional[str]:
    raw = str(text or "").strip()
    if not raw:
        return None
    answer_match = re.search(r"###\s*用户当前问题答复\s*([\s\S]*?)(?=###\s*修复任务规划|$)", raw)
    plan_match = re.search(r"###\s*修复任务规划\s*([\s\S]*?)(?=^\s*###\s+|\Z)", raw, flags=re.M)
    if not answer_match or not plan_match:
        return None
    answer_body = answer_match.group(1).strip()
    plan_body = plan_match.group(1).strip()
    if not answer_body or not plan_body:
        return None
    return f"### 用户当前问题答复\n{answer_body}\n\n### 修复任务规划\n{plan_body}"


_PROJECT_COACH_SIMPLE_WORKFLOW_MODES = {"market_analysis", "finance_analysis", "copy_polish"}


def _project_coach_question_has_any(question: str, keywords: List[str]) -> bool:
    value = _normalize_guardrail_text(question)
    if not value:
        return False
    return any(_normalize_guardrail_text(keyword) in value for keyword in keywords if str(keyword or "").strip())


def _project_coach_keyword_hit_count(question: str, keywords: List[str]) -> int:
    value = _normalize_guardrail_text(question)
    if not value:
        return 0
    seen = set()
    count = 0
    for keyword in keywords:
        normalized = _normalize_guardrail_text(keyword)
        if not normalized or normalized in seen:
            continue
        seen.add(normalized)
        if normalized in value:
            count += 1
    return count


def _project_coach_has_request_intent(question: str) -> bool:
    return _project_coach_question_has_any(
        question,
        [
            "请帮我",
            "帮我",
            "请你",
            "麻烦你",
            "给我",
            "想让你",
            "请直接",
            "只看",
            "只从",
            "重点看",
            "专门看",
            "分析一下",
            "判断一下",
            "润色一下",
            "改一下",
            "改写一下",
            "重写一下",
        ],
    )


def _project_coach_mode_score(question: str, strong_keywords: List[str], support_keywords: List[str]) -> int:
    strong_hits = _project_coach_keyword_hit_count(question, strong_keywords)
    support_hits = _project_coach_keyword_hit_count(question, support_keywords)
    score = strong_hits * 2 + min(2, support_hits)
    if strong_hits > 0:
        score += 1
    if _project_coach_has_request_intent(question):
        score += 1
    return score


def _is_market_analysis_request(question: str) -> bool:
    score = _project_coach_mode_score(
        question,
        [
            "市场分析",
            "市场判断",
            "只看市场",
            "只从市场角度",
            "目标用户分析",
            "竞品分析",
            "市场规模分析",
            "渠道分析",
        ],
        [
            "目标用户",
            "用户画像",
            "用户需求",
            "市场规模",
            "竞品",
            "替代方案",
            "渠道",
            "场景",
            "切口",
        ],
    )
    return score >= 3


def _is_finance_analysis_request(question: str) -> bool:
    score = _project_coach_mode_score(
        question,
        [
            "财务分析",
            "财务判断",
            "收入成本",
            "单位经济",
            "回本周期",
            "财务测算",
            "现金流测算",
            "只从财务角度",
            "只看财务",
        ],
        [
            "收入",
            "成本",
            "毛利",
            "回本",
            "现金流",
            "单价",
            "定价",
            "盈利",
            "付费方",
            "ltv",
            "cac",
        ],
    )
    return score >= 3


def _is_copy_polish_request(question: str) -> bool:
    score = _project_coach_mode_score(
        question,
        [
            "文字润色",
            "文案润色",
            "帮我润色",
            "润色这一段",
            "润色这段",
            "改写这一段",
            "改写这段",
            "重写这一段",
            "重写这段",
            "表达优化",
            "表述优化",
            "改稿",
            "重构表达",
        ],
        [
            "润色",
            "改写",
            "重写",
            "表达",
            "表述",
            "改稿",
            "精简",
            "展开",
        ],
    )
    return score >= 2


def _is_multi_axis_compare_request(question: str) -> bool:
    return _project_coach_question_has_any(question, ["还是", "先修", "优先", "取舍", "比较", "哪一个更重要"])


def _prepend_specialized_direct_answer(answer: str, opening: str) -> str:
    body = str(answer or "").strip()
    first = str(opening or "").strip()
    if not body or not first:
        return body
    if body.startswith(first):
        return body
    return f"{first}\n\n{body}"


def _specialized_direct_answer(mode: str, question: str, top_reason: str, weakest: str) -> str:
    q = str(question or "").strip()
    reason = str(top_reason or "").strip()
    weakest_dim = str(weakest or "").strip()
    if mode == "market_analysis":
        if any(token in q for token in ["市场规模", "规模"]):
            return "先说结论：当前更该先收窄谁最先成交、在哪个场景先成交，而不是继续把市场规模讲大。"
        if any(token in q for token in ["竞品", "替代"]):
            return "先说结论：当前不是竞品列得不够多，而是你还没有证明用户为什么现在会放弃替代方案。"
        return f"先说结论：当前市场问题更像是切口和场景没有收窄，核心卡点是“{reason or weakest_dim or '市场证据不足'}”。"
    if mode == "finance_analysis":
        if any(token in q for token in ["回本", "回本周期"]):
            return "先说结论：当前最危险的是回本链路还不能稳定复算，评委会继续追问单价、毛利和获客成本。"
        if any(token in q for token in ["定价", "单价", "毛利"]):
            return "先说结论：当前不是数字写得少，而是单价、成本和毛利之间还没形成一条别人能复算的链路。"
        return f"先说结论：当前财务问题主要卡在单位经济和付费闭环，最值得先修的是“{reason or weakest_dim or '收入成本链路'}”。"
    if mode == "copy_polish":
        if any(token in q for token in ["这一页", "这页", "这段", "这一段"]):
            return "先说结论：当前最影响评委理解的不是文风，而是这一段的结论、数字和证据没有写在同一条链路里。"
        return f"先说结论：当前表达问题不是“写得不专业”，而是“{reason or weakest_dim or '结论和证据没有绑定'}”。"
    return ""


def _resolve_project_coach_workflow_mode(requested_mode: str, question: str) -> str:
    requested = str(requested_mode or "").strip() or "default"
    if requested in _PROJECT_COACH_SIMPLE_WORKFLOW_MODES:
        return requested
    if requested and requested not in {"default", "strategy_council"}:
        return requested
    market_hit = _is_market_analysis_request(question)
    finance_hit = _is_finance_analysis_request(question)
    copy_hit = _is_copy_polish_request(question)
    if copy_hit:
        return "copy_polish"
    if market_hit and finance_hit and _is_multi_axis_compare_request(question):
        return "default"
    if finance_hit:
        return "finance_analysis"
    if market_hit:
        return "market_analysis"
    return "default"


def _project_coach_dimension_scores(output: Dict[str, Any]) -> Dict[str, float]:
    raw = (output.get("initial_score", {}) if isinstance(output.get("initial_score", {}), dict) else {}).get("dimension_scores", {})
    if not isinstance(raw, dict):
        return {}
    result: Dict[str, float] = {}
    for key, value in raw.items():
        name = str(key or "").strip()
        if not name:
            continue
        try:
            result[name] = float(value or 0.0)
        except Exception:
            continue
    return result


def _project_coach_top_issue_reason(output: Dict[str, Any], fallback: str) -> str:
    rows = output.get("consistency_issues_top3", output.get("consistency_issues", []))
    if not isinstance(rows, list):
        rows = []
    first = rows[0] if rows and isinstance(rows[0], dict) else {}
    reason = str(first.get("reason", "") or first.get("description", "") or first.get("name", "")).strip()
    return reason or fallback


def _project_coach_weakest_dimension(output: Dict[str, Any], candidates: List[str], fallback: str) -> str:
    scores = _project_coach_dimension_scores(output)
    rows = [(name, scores.get(name, 10.0)) for name in candidates if name in scores]
    if not rows:
        return fallback
    rows.sort(key=lambda item: item[1])
    return f"{rows[0][0]} ({rows[0][1]:.2f}/10)"


def _project_coach_quote_line(artifact_text: str, question: str, extra_keywords: Optional[List[str]] = None) -> str:
    try:
        hits = search_project_semantic(str(artifact_text or ""), str(question or ""), extra_keywords=extra_keywords or [], top_k=1)
    except Exception:
        hits = []
    if not hits:
        return ""
    first = hits[0] if isinstance(hits[0], dict) else {}
    label = str(first.get("label", "")).strip()
    snippet = _short_text(first.get("text", ""), 100)
    if label and snippet:
        return f"{label}：{snippet}"
    return snippet or label


def _has_required_markdown_sections(answer: str, titles: List[str]) -> bool:
    body = str(answer or "").strip()
    if not body:
        return False
    return all(f"### {title}" in body for title in titles)


def generate_market_analysis_reply(
    question: str,
    output: Dict[str, Any],
    artifact_text: str,
) -> Dict[str, Any]:
    titles = ["市场判断", "用户与场景", "当前证据缺口", "下一步动作"]
    weakest = _project_coach_weakest_dimension(output, ["痛点发现", "商业逻辑", "证据强度"], "痛点发现 / 证据强度")
    top_reason = _project_coach_top_issue_reason(output, "当前版本还没有把最先购买或最先使用的一类人讲清楚。")
    quote_line = _project_coach_quote_line(artifact_text, question, extra_keywords=["市场", "用户", "场景", "竞品"])
    opening = _specialized_direct_answer("market_analysis", question, top_reason, weakest)
    fallback_rows = [
        "### 市场判断",
        "- 当前先不要继续放大市场规模，先把谁最先会买单、为什么现在就会买单讲清楚。",
        f"- 这一轮最需要回到的真实问题是：{top_reason}",
        "",
        "### 用户与场景",
        "- 先把目标用户、触发场景和替代方案收窄到一个最小切口，不要同时讲太多人群。",
        f"- 当前最该优先补强的维度是：{weakest}",
        *( [f"- 建议优先回看这条原文线索：{quote_line}"] if quote_line else [] ),
        "",
        "### 当前证据缺口",
        "- 先补真实样本、访谈原话、竞品替代路径和可触达渠道证据，不要只写宏观判断。",
        "- 如果还拿不出“谁在什么场景下反复遇到问题”，市场结论先不要写得太满。",
        "",
        "### 下一步动作",
        "- D1：写出最先验证的一类用户，以及他遇到问题的具体场景。",
        "- D2：补 3 条真实样本或访谈原话，证明问题高频存在。",
        "- D3：补 2 个替代方案和 1 条可触达渠道，验证为什么现在值得切入。",
    ]
    fallback = "\n".join(fallback_rows).strip()
    prompt = render_prompt(
        "market_analysis_prompt.txt",
        question=question,
        top_issues_json=json.dumps(
            (output.get("consistency_issues_top3", output.get("consistency_issues", [])) if isinstance(output, dict) else [])[:3],
            ensure_ascii=False,
        ),
        dimension_scores_json=json.dumps(_project_coach_dimension_scores(output), ensure_ascii=False),
        quote_line=quote_line,
        artifact_excerpt=_short_text(artifact_text, 2400),
    )
    runtime = _llm_runtime_status(probe=False)
    configured = bool(runtime.get("configured"))
    model = str(runtime.get("model", "")).strip()
    timeout = _env_int("PROJECT_COACH_TIMEOUT", 180, 20, 300)
    content, llm_error = deepseek_generate(
        prompt=prompt,
        timeout=timeout,
        max_tokens=1400,
        temperature=0.2,
    )
    if content is None:
        return {
            "answer": _prepend_specialized_direct_answer(fallback, opening),
            "llm_status": {
                "configured": configured,
                "attempted": configured,
                "used": False,
                "source": "market_analysis_fallback",
                "model": model,
                "error": str(llm_error or ("DEEPSEEK_API_KEY未配置" if not configured else "market_analysis_generation_failed"))[:240],
            },
        }
    text = str(content).strip()
    if not _has_required_markdown_sections(text, titles):
        return {
            "answer": _prepend_specialized_direct_answer(fallback, opening),
            "llm_status": {
                "configured": configured,
                "attempted": True,
                "used": False,
                "source": "market_analysis_invalid_output",
                "model": model,
                "error": "market_analysis_invalid_output",
            },
        }
    return {
        "answer": _prepend_specialized_direct_answer(text, opening),
        "llm_status": {
            "configured": configured,
            "attempted": True,
            "used": True,
            "source": "market_analysis_llm",
            "model": model,
            "error": "",
        },
    }


def generate_finance_analysis_reply(
    question: str,
    output: Dict[str, Any],
    artifact_text: str,
    project_type: str = "",
) -> Dict[str, Any]:
    normalized_project_type = _normalize_project_type(project_type)
    is_public_welfare = normalized_project_type == "public_welfare"
    titles = ["财务判断", "商业模式与市场自洽性", "市场规模推导验证", "成本结构诊断", "财务健康三检", "下一步动作"]
    weakest = _project_coach_weakest_dimension(
        output,
        ["商业逻辑", "证据强度", "团队与执行"] if is_public_welfare else ["商业逻辑", "单位经济", "证据强度"],
        "服务机制 / 资源持续性" if is_public_welfare else "商业逻辑 / 单位经济",
    )
    top_reason = _project_coach_top_issue_reason(
        output,
        "当前版本还没有把服务对象、资源来源、关键成本和可持续机制拉成最小闭环。"
        if is_public_welfare else
        "当前版本还没有把付费方、单价、成本和回本路径拉成最小闭环。"
    )
    quote_line = _project_coach_quote_line(
        artifact_text,
        question,
        extra_keywords=["财务", "收入", "成本", "付费", "回本", "资源", "筹措", "社会价值", "服务对象"],
    )
    opening = _specialized_direct_answer("finance_analysis", question, top_reason, weakest)
    fallback_rows = [
        "### 财务判断",
        "- 先不要追求完整财务报表，先把一次最小交付如何发生、关键资源从哪里来、成本落在哪几项讲清楚。"
        if is_public_welfare else
        "- 先不要追求完整财务报表，先把一次成交如何发生、谁付费、单价多少、成本落在哪几项讲清楚。",
        f"- 当前最值得先修的财务问题是：{top_reason}",
        "",
        "### 商业模式与市场自洽性",
        "- 先写清服务对象、执行方、资源提供方是否分别明确，再判断当前服务机制是否真的闭环。"
        if is_public_welfare else
        "- 先写清使用方、决策方、付费方是否是同一类人，再判断当前商业模式是否真的闭环。",
        "- 如果受益方、执行方、资源方分离，就必须补清合作触发条件、交付责任和持续支持机制。"
        if is_public_welfare else
        "- 如果用户、受益方、付费方分离，就必须补清成交触发条件和持续复购机制。",
        *( [f"- 当前最能支撑这条判断的正文线索是：{quote_line}"] if quote_line else [] ),
        "",
        "### 市场规模推导验证",
        "- 需要把 TAM / SAM / SOM 分开写，至少说明总服务空间、当前可服务对象和短期可覆盖范围分别怎么收敛。"
        if is_public_welfare else
        "- 需要把 TAM / SAM / SOM 分开写，至少说明总市场、当前可服务市场和短期可获取市场分别怎么收敛。",
        "- 第一年的资源需求或预算安排，也必须从首年可服务规模出发，不要直接拿大市场容量替代真实执行能力。"
        if is_public_welfare else
        "- 第一年的收入预测必须从 SOM 出发，再乘以客单价或续费金额，不要直接拿大市场容量替代真实成交。",
        *( [f"- 建议先对照这条原文线索复算：{quote_line}"] if quote_line else [] ),
        "",
        "### 成本结构诊断",
        f"- 当前最弱的财务相关维度是：{weakest}。",
        "- 至少拆出启动投入、单次服务成本、协同执行成本和固定运营成本，避免只写一个总预算。"
        if is_public_welfare else
        "- 至少拆出获客成本、交付成本、履约成本和固定投入，避免只写一个总成本。",
        "",
        "### 财务健康三检",
        "- 至少同时检查资源持续性、单次服务成本控制和阶段性预算缺口三项，不要只给一句“有人支持/可以申报”。"
        if is_public_welfare else
        "- 至少同时检查 LTV/CAC、毛利率和回本周期三项，不要只给单一营收数字。",
        "- 如果还不能把资源来源、关键成本和阶段缺口写成别人能复算的链路，扩点和放大叙事先不要写满。"
        if is_public_welfare else
        "- 如果还不能把单价、毛利、回本周期写成别人能复算的链路，融资和扩张叙事先不要写满。",
        "",
        "### 下一步动作",
        "- D1：把服务对象、交付频次、资源提供方、执行单位写进同一张最小运行表。"
        if is_public_welfare else
        "- D1：把付费方、购买触发条件、客单价、交付单位写进同一张最小交易表。",
        "- D2：按 TAM / SAM / SOM 或服务覆盖范围重算首年可服务人数、活动次数或项目批次，不再直接拿大口径替代。"
        if is_public_welfare else
        "- D2：按 TAM / SAM / SOM 重算第一年可获取用户数与对应收入，不再直接拿大市场口径代替。",
        "- D3：补 1 张最小测算表，只保留资源来源、单次服务成本、固定运营成本、预算缺口和持续机制 5 个核心数字。"
        if is_public_welfare else
        "- D3：补 1 张最小测算表，只保留单价、获客成本、交付成本、毛利率和回本周期 5 个核心数字。",
        "- D4：把每个数字标注为“已知事实”或“待验证假设”，并写清来源。",
        "",
        "请团队在下一步工作中，填充以下最小测算表。所有带[ ]的项必须通过小范围调研、询价或测试获得具体数据，替换掉示例假设。",
        "",
        "| 指标 | 当前已知事实 | 待验证假设 | 下一步获取方式 |",
        "| --- | --- | --- | --- |",
        "| 服务对象与单次服务量 | [写 1 类明确服务对象] | [示例：每月服务 80 人次] | 用试点或访谈确认真实需求与频次 |"
        if is_public_welfare else
        "| 付费方与客单价 | [写 1 个明确付费对象] | [示例：199 元 / 单] | 访谈目标用户并收集报价反馈 |",
        "| 首年可服务规模 | [写 1 个当前可落地渠道/合作点] | [示例：首年覆盖 3 所学校 / 12 场活动] | 按组织能力、合作容量和执行上限重算 |"
        if is_public_welfare else
        "| 首年 SOM 与订单量 | [写 1 个当前可触达渠道] | [示例：首年 120 单] | 按渠道容量、转化率和交付上限重算 |",
        "| 单次服务成本 | [写已知成本项] | [示例：每次活动成本 480 元] | 向供应商询价或用试运行记录校准 |"
        if is_public_welfare else
        "| 单笔交付成本 | [写已知成本项] | [示例：68 元 / 单] | 向供应商询价或用试运行记录校准 |",
        "| 资源来源 / 阶段缺口 | [写当前资源方或预算来源] | [示例：校内支持 + 社会捐助，仍缺 1.2 万] | 拆分资金、物资、人力支持与补位方案 |"
        if is_public_welfare else
        "| 回本周期 / LTV-CAC | [写当前转化链路] | [示例：6 个月回本 / 2.6x] | 拆分获客成本、复购周期和留存假设 |",
    ]
    fallback = "\n".join(fallback_rows).strip()
    type_instruction = (
        "如果当前项目类型是公益性项目，你仍需使用这六个标题，但内容重点必须改为：服务对象、服务机制、资源筹措、预算安排、社会价值指标和可持续机制；不要把盈利闭环当成唯一目标。"
        if is_public_welfare else
        "如果当前项目类型是商业性项目，重点继续放在付费方、成交路径、收入成本闭环和单位经济。"
    )
    prompt = render_prompt(
        "finance_analysis_prompt.txt",
        question=question,
        project_type_label=_project_type_label(normalized_project_type) or "待确认",
        top_issues_json=json.dumps(
            (output.get("consistency_issues_top3", output.get("consistency_issues", [])) if isinstance(output, dict) else [])[:3],
            ensure_ascii=False,
        ),
        dimension_scores_json=json.dumps(_project_coach_dimension_scores(output), ensure_ascii=False),
        quote_line=quote_line,
        artifact_excerpt=_short_text(artifact_text, 2400),
        type_instruction=type_instruction,
    )
    runtime = _llm_runtime_status(probe=False)
    configured = bool(runtime.get("configured"))
    model = str(runtime.get("model", "")).strip()
    timeout = _env_int("PROJECT_COACH_TIMEOUT", 180, 20, 300)
    content, llm_error = deepseek_generate(
        prompt=prompt,
        timeout=timeout,
        max_tokens=1400,
        temperature=0.2,
    )
    if content is None:
        return {
            "answer": _prepend_specialized_direct_answer(fallback, opening),
            "llm_status": {
                "configured": configured,
                "attempted": configured,
                "used": False,
                "source": "finance_analysis_fallback",
                "model": model,
                "error": str(llm_error or ("DEEPSEEK_API_KEY未配置" if not configured else "finance_analysis_generation_failed"))[:240],
            },
        }
    text = str(content).strip()
    if not _has_required_markdown_sections(text, titles):
        return {
            "answer": _prepend_specialized_direct_answer(fallback, opening),
            "llm_status": {
                "configured": configured,
                "attempted": True,
                "used": False,
                "source": "finance_analysis_invalid_output",
                "model": model,
                "error": "finance_analysis_invalid_output",
            },
        }
    return {
        "answer": _prepend_specialized_direct_answer(text, opening),
        "llm_status": {
            "configured": configured,
            "attempted": True,
            "used": True,
            "source": "finance_analysis_llm",
            "model": model,
            "error": "",
        },
    }


def _extract_markdown_section(text: str, header: str) -> str:
    pattern = re.compile(rf"###\s*{re.escape(str(header or '').strip())}\s*\n(.*?)(?=\n###|\Z)", re.DOTALL)
    match = pattern.search(str(text or ""))
    return match.group(1).strip() if match else ""


def _clean_finance_markdown(text: str) -> str:
    raw = str(text or "").strip()
    if not raw:
        return ""
    raw = re.sub(r"(?mi)^\s*[-*]?\s*(?:评级|状态|风险等级|关注度)\s*[:：]\s*(健康|关注|风险|待定)\s*$", "", raw)
    raw = re.sub(r"\n{3,}", "\n\n", raw)
    return raw.strip()


def _detect_finance_status(text: str) -> str:
    content = str(text or "").strip().lower()
    if not content:
        return "unknown"
    risk_kw = ["矛盾", "夸大", "不可行", "可疑", "风险", "严重", "缺失", "不足", "未提供", "无法", "不成立", "不闭环"]
    warn_kw = ["需补充", "建议", "注意", "不完整", "不清晰", "合理但", "可优化", "待验证", "待补", "偏弱"]
    risk_count = sum(1 for kw in risk_kw if kw in content)
    warn_count = sum(1 for kw in warn_kw if kw in content)
    if risk_count >= 2:
        return "risk"
    if risk_count >= 1 or warn_count >= 2:
        return "warning"
    return "healthy"


def _extract_finance_metrics_from_answer(answer: str) -> Dict[str, str]:
    text = str(answer or "")

    def _extract(pattern: str) -> str:
        match = re.search(pattern, text, re.IGNORECASE)
        return str(match.group(1)).strip() if match else "-"

    return {
        "cac": _extract(r"(?:获客成本|CAC)[^\d]{0,12}([\d.]+(?:\s*[万千元%])?)"),
        "ltv": _extract(r"(?:生命周期价值|LTV)[^\d]{0,12}([\d.]+(?:\s*[万千元%])?)"),
        "ltv_cac_ratio": _extract(r"(?:LTV\s*/\s*CAC|LTV/CAC)[^\d]{0,12}([\d.]+)"),
        "gross_margin": _extract(r"(?:毛利率)[^\d]{0,12}([\d.]+%?)"),
        "monthly_revenue": _extract(r"(?:月收入|月营收)[^\d]{0,12}([\d.]+(?:\s*[万千元])?)"),
        "payback_period": _extract(r"(?:回本周期|回收期)[^\d]{0,12}([\d.]+\s*[个月年]?)"),
    }


def _finance_dimension_fallback(name: str, project_type: str = "") -> str:
    if _normalize_project_type(project_type) == "public_welfare":
        fallbacks = {
            "商业模式与市场自洽性": "- 需要先把服务对象、协作方、资源提供方和执行路径写成一条可持续运行链路。",
            "市场规模推导验证": "- 需要把服务覆盖空间、当前可服务范围和短期可落地规模分开测算。",
            "成本结构诊断": "- 需要拆出启动投入、单次服务成本、协同执行成本和固定运营成本。",
            "财务健康三检": "- 需要同时复核资源持续性、预算缺口和社会价值指标的可持续性。",
        }
        return fallbacks.get(str(name or "").strip(), "- 当前还缺少可稳定复核的资源筹措与执行判断。")
    fallbacks = {
        "商业模式与市场自洽性": "- 需要先把使用方、决策方、付费方和交付方式写成一条闭环链路。",
        "市场规模推导验证": "- 需要把 TAM / SAM / SOM 分开测算，并从 SOM 推导收入。",
        "成本结构诊断": "- 需要拆出获客成本、交付成本、固定投入和边际成本。",
        "财务健康三检": "- 需要同时复核 LTV/CAC、毛利率和回本周期三项健康指标。",
    }
    return fallbacks.get(str(name or "").strip(), "- 当前还缺少可稳定复核的财务判断。")


def _extract_bullet_lines(text: str) -> List[str]:
    rows = []
    for raw in str(text or "").splitlines():
        line = str(raw or "").strip()
        if not line:
            continue
        if line.startswith("|") and "|" in line[1:]:
            continue
        if re.fullmatch(r"\|?\s*:?-{3,}:?(?:\s*\|\s*:?-{3,}:?)*\s*\|?", line):
            continue
        line = re.sub(r"^\s*[-*]\s*", "", line).strip()
        if line:
            rows.append(line)
    return rows


def _build_finance_minimal_measure_table_markdown(project_type: str = "") -> str:
    if _normalize_project_type(project_type) == "public_welfare":
        return "\n".join(
            [
                "| 指标 | 当前已知事实 | 待验证假设 | 下一步获取方式 |",
                "| --- | --- | --- | --- |",
                "| 服务对象与单次服务量 | [先写 1 类明确服务对象] | [示例：每月服务 80 人次] | 用试点、访谈或报名数据校准 |",
                "| 首年可服务规模 | [先写 1 个可落地合作场景] | [示例：首年覆盖 3 所学校 / 12 场活动] | 按合作容量和执行上限重算 |",
                "| 单次服务成本 | [先写已知成本项] | [示例：每场活动成本 480 元] | 向供应商询价或用试运行记录校准 |",
                "| 资源来源 / 阶段缺口 | [先写当前资源支持] | [示例：校内支持 + 社会捐助，仍缺 1.2 万] | 拆分资金、物资、人力支持来源 |",
            ]
        )
    return "\n".join(
        [
            "| 指标 | 当前已知事实 | 待验证假设 | 下一步获取方式 |",
            "| --- | --- | --- | --- |",
            "| 付费方与客单价 | [先写 1 个明确付费对象] | [示例：每单/每年愿付 199 元] | 访谈 5 位目标用户或收集 3 条报价反馈 |",
            "| 首年 SOM 与订单量 | [先写 1 个可触达渠道] | [示例：首年获取 120 单] | 按渠道容量、转化率和服务上限重算 |",
            "| 单笔交付成本 | [先写固定成本项] | [示例：每单交付成本 68 元] | 向供应商询价或用试运行记录校准 |",
            "| 回本周期 / LTV-CAC | [先写已知转化链路] | [示例：6 个月回本 / LTV-CAC 2.6x] | 拆分获客成本、复购周期和留存假设 |",
        ]
    )


def _finance_plain_sentence(text: Any, limit: int = 72) -> str:
    rows: List[str] = []
    for raw in str(text or "").splitlines():
        line = str(raw or "").strip()
        if not line:
            continue
        if line.startswith("|") and "|" in line[1:]:
            continue
        if re.fullmatch(r"\|?\s*:?-{3,}:?(?:\s*\|\s*:?-{3,}:?)*\s*\|?", line):
            continue
        line = re.sub(r"^\s*#{1,6}\s*", "", line)
        line = re.sub(r"^\s*[-*]\s*", "", line)
        line = re.sub(r"[`*_>#]+", "", line).strip()
        if line:
            rows.append(line)
    merged = re.sub(r"\s+", " ", " ".join(rows)).strip()
    if not merged:
        return ""
    first = re.split(r"[。！？\n]", merged, maxsplit=1)[0].strip() or merged
    return _short_text(first, limit)


def _strip_finance_tables(text: str) -> str:
    rows: List[str] = []
    in_table = False
    for raw in str(text or "").splitlines():
        line = str(raw or "").rstrip()
        stripped = line.strip()
        if not stripped:
            if rows and rows[-1] != "":
                rows.append("")
            in_table = False
            continue
        is_table = (
            (stripped.startswith("|") and "|" in stripped[1:])
            or bool(re.fullmatch(r"\|?\s*:?-{3,}:?(?:\s*\|\s*:?-{3,}:?)*\s*\|?", stripped))
        )
        if is_table:
            in_table = True
            continue
        if in_table and rows and rows[-1] != "":
            rows.append("")
        in_table = False
        rows.append(line)
    cleaned = "\n".join(rows).strip()
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
    return cleaned.strip()


def _build_finance_gap_markdown(payload: Dict[str, Any]) -> str:
    source = payload if isinstance(payload, dict) else {}
    raw_answer = str(source.get("raw_answer", "")).strip()
    gap_text = _strip_finance_tables(
        _clean_finance_markdown(_extract_markdown_section(raw_answer, "当前测算缺口"))
    )
    if gap_text:
        return gap_text
    dimensions = source.get("dimensions", []) if isinstance(source.get("dimensions", []), list) else []
    rows: List[str] = []
    for item in dimensions:
        if not isinstance(item, dict):
            continue
        status = str(item.get("status", "")).strip()
        if status not in {"risk", "warning"}:
            continue
        name = str(item.get("name", "")).strip() or "当前财务维度"
        body = _finance_plain_sentence(item.get("analysis", "") or item.get("description", ""), 110)
        if body:
            rows.append(f"- {name}：{body}")
        if len(rows) >= 3:
            break
    return "\n".join(rows).strip()


def _normalize_finance_answer_markdown(answer: str, project_type: str = "") -> str:
    normalized = str(answer or "").strip()
    if not normalized:
        return ""
    normalized = re.sub(r"\n{3,}", "\n\n", normalized)
    if re.search(r"填充以下[\s\S]{0,24}?最小(?:财务)?测算表", normalized):
        lines = [str(line or "").strip() for line in normalized.splitlines()]
        body_lines = [
            line for line in lines
            if line.startswith("|")
            and "|" in line[1:]
            and not re.fullmatch(r"\|?\s*:?-{3,}:?(?:\s*\|\s*:?-{3,}:?)*\s*\|?", line)
        ]
        if len(body_lines) < 5:
            cleaned_lines = [
                line for line in lines
                if line
                and not (line.startswith("|") and "|" in line[1:])
                and not re.fullmatch(r"\|?\s*:?-{3,}:?(?:\s*\|\s*:?-{3,}:?)*\s*\|?", line)
            ]
            normalized = "\n".join(cleaned_lines).strip()
            normalized = f"{normalized}\n\n{_build_finance_minimal_measure_table_markdown(project_type)}".strip()
    return normalized


def _build_finance_coach_answer(payload: Dict[str, Any]) -> str:
    source = payload if isinstance(payload, dict) else {}
    project_type = _normalize_project_type(source.get("project_type", ""))
    overall = _finance_plain_sentence(source.get("overall_summary", ""), 88) or (
        "当前最该先修的是服务机制、资源来源和执行成本。"
        if project_type == "public_welfare" else
        "当前最该先修的是付费闭环和单位经济。"
    )
    raw_answer = str(source.get("raw_answer", "")).strip()
    dimensions = source.get("dimensions", []) if isinstance(source.get("dimensions", []), list) else []
    focus = None
    for status in ["risk", "warning", "healthy"]:
        focus = next(
            (
                item for item in dimensions
                if isinstance(item, dict) and str(item.get("status", "")).strip() == status
            ),
            None,
        )
        if focus:
            break
    focus_name = str((focus or {}).get("name", "")).strip() or (
        "当前资源与可持续性判断" if project_type == "public_welfare" else "当前财务判断"
    )
    focus_text = _finance_plain_sentence((focus or {}).get("analysis", "") or (focus or {}).get("description", ""), 88)
    judgement_text = _strip_finance_tables(
        _clean_finance_markdown(_extract_markdown_section(raw_answer, "财务判断"))
    )
    loop_text = _strip_finance_tables(
        _clean_finance_markdown(_extract_markdown_section(raw_answer, "收入成本闭环"))
    )
    gap_text = _build_finance_gap_markdown(source)
    next_steps = [
        "优先补 4 个核心数字：服务对象与服务量、首年可服务规模、单次服务成本、资源来源 / 阶段缺口。"
        if project_type == "public_welfare" else
        "优先补 4 个核心数字：付费方与客单价、首年 SOM 与订单量、单笔交付成本、回本周期 / LTV-CAC。"
    ]
    suggestions = source.get("suggestions", []) if isinstance(source.get("suggestions", []), list) else []
    for item in suggestions:
        line = _finance_plain_sentence(item, 88)
        if not line:
            continue
        if re.search(r"(最小(?:财务)?测算表|最小预算表)", line):
            continue
        next_steps.append(line)
        if len(next_steps) >= 3:
            break
    rows = [
        f"先说结论：{overall}",
        "",
        "### 资源与可持续性判断" if project_type == "public_welfare" else "### 财务判断",
        judgement_text or f"- {focus_name}：{focus_text or ('先把这一维里的关键假设收成可复核口径。' if project_type == 'public_welfare' else '先把这一维里的关键假设收成可复算数字。')}",
        "",
    ]
    if loop_text:
        rows.extend(
            [
                "### 服务与资源闭环" if project_type == "public_welfare" else "### 收入成本闭环",
                loop_text,
                "",
            ]
        )
    if gap_text:
        rows.extend(
            [
                "### 当前资源缺口" if project_type == "public_welfare" else "### 当前测算缺口",
                gap_text,
                "",
            ]
        )
    rows.extend(
        [
            "### 这轮优先动作",
            *[f"- {line}" for line in next_steps[:3]],
            "",
            "### 已同步到右侧",
            (
                "- 完整的专项资源与可持续性判断和“最小预算表”已同步到右侧「资源与可持续性」面板。"
                if project_type == "public_welfare"
                else "- 完整的专项财务判断和“最小财务测算表”已同步到右侧「财务分析」面板。"
            ),
            "- 左侧我继续负责解释每一格为什么要补、先补哪一行、补完怎么验收。",
        ]
    )
    return "\n".join(rows).strip()


def _build_finance_action_suggestions(
    *,
    action_markdown: str,
    metrics: Dict[str, str],
    project_quotes: List[Dict[str, Any]],
    project_name: str,
    project_type: str = "",
) -> List[str]:
    rows = [
        line for line in _extract_bullet_lines(action_markdown)
        if not re.search(r"填充以下[\s\S]{0,24}?最小(?:财务)?测算表", line)
        and not re.search(r"最小(?:财务)?测算表", line)
    ]
    if rows:
        return rows[:6]
    anchor = str(((project_quotes or [{}])[0] or {}).get("quote", "")).strip()
    if _normalize_project_type(project_type) == "public_welfare":
        suggestions = [
            f"D1：围绕《{project_name or '当前项目'}》补 1 张最小运行表，至少写清服务对象、单次服务量、执行单位和资源提供方。",
            "D2：把 TAM / SAM / SOM 或服务覆盖范围分三层重算，明确首年真实可服务规模，不再直接拿大口径替代。",
            "D3：补 1 张最小预算表，保留启动投入、单次服务成本、固定运营成本、资源来源和阶段缺口 5 个数字。",
        ]
    else:
        suggestions = [
            f"D1：围绕《{project_name or '当前项目'}》补 1 张最小交易表，至少写清付费方、客单价、交付单位和成交触发条件。",
            "D2：把 TAM / SAM / SOM 分三层重算，明确第一年可获取用户数与对应收入，不再直接拿大市场替代。",
            "D3：补 1 张最小测算表，保留获客成本、交付成本、毛利率、回本周期和现金流拐点 5 个数字。",
        ]
    if _normalize_project_type(project_type) == "public_welfare":
        suggestions.append("D4：补资源持续性的计算口径，至少说明资金、物资、人力支持分别来自哪里以及能维持多久。")
    elif str(metrics.get("ltv_cac_ratio", "-")).strip() in {"-", ""}:
        suggestions.append("D4：补 LTV/CAC 的计算口径，至少说明复购周期、客单价和留存假设来自哪里。")
    else:
        suggestions.append(f"D4：当前 LTV/CAC 口径为 {metrics.get('ltv_cac_ratio')}，请把分子分母的计算过程单独列出来。")
    if anchor:
        suggestions.append(f"D5：把这条原文改写成可复算口径并挂到测算表旁边：{_short_text(anchor, 56)}")
    else:
        suggestions.append("D5：给每个核心数字标注“已知事实 / 待验证假设 / 数据来源”，避免前后口径打架。")
    return suggestions[:6]


def _build_finance_analysis_payload(
    *,
    question: str,
    output: Dict[str, Any],
    artifact_text: str,
    project_name: str,
    project_type: str = "",
) -> Dict[str, Any]:
    normalized_project_type = _normalize_project_type(project_type)
    result = generate_finance_analysis_reply(
        question=question,
        output=output,
        artifact_text=artifact_text,
        project_type=normalized_project_type,
    )
    answer = _normalize_finance_answer_markdown(str(result.get("answer") or "").strip(), normalized_project_type)
    judgement_text = _clean_finance_markdown(_extract_markdown_section(answer, "财务判断"))
    dim_specs = [
        ("business_model_market_fit", "商业模式与市场自洽性"),
        ("market_sizing", "市场规模推导验证"),
        ("cost_structure", "成本结构诊断"),
        ("finance_health", "财务健康三检"),
    ]
    metrics = _extract_finance_metrics_from_answer(answer)
    dimensions: List[Dict[str, Any]] = []
    for dim_id, dim_name in dim_specs:
        dim_text = _clean_finance_markdown(_extract_markdown_section(answer, dim_name)) or _finance_dimension_fallback(dim_name, normalized_project_type)
        status = _detect_finance_status(dim_text)
        dimensions.append(
            {
                "id": dim_id,
                "name": dim_name,
                "status": status,
                "description": dim_text,
                "analysis": dim_text,
            }
        )

    statuses = [str(item.get("status", "")).strip() for item in dimensions]
    if "risk" in statuses:
        overall_status = "risk"
    elif "warning" in statuses:
        overall_status = "warning"
    elif statuses and all(item == "healthy" for item in statuses):
        overall_status = "healthy"
    else:
        overall_status = "unknown"

    summary_sentence = ""
    judgement_lines = _extract_bullet_lines(judgement_text)
    if judgement_lines:
        summary_sentence = judgement_lines[0]
    elif judgement_text:
        summary_sentence = re.split(r"[。\n]", judgement_text, maxsplit=1)[0].strip()
    project_quotes = _project_coach_quote_rows(
        artifact_text,
        question,
        extra_keywords=["财务", "收入", "成本", "付费", "回本", "盈利", "定价", "现金流", "TAM", "SAM", "SOM", "资源", "筹措", "社会价值", "服务对象"],
        top_k=3,
    )
    action_markdown = _clean_finance_markdown(_extract_markdown_section(answer, "下一步动作"))
    suggestions = _build_finance_action_suggestions(
        action_markdown=action_markdown,
        metrics=metrics,
        project_quotes=project_quotes,
        project_name=project_name,
        project_type=normalized_project_type,
    )
    return {
        "source": "shared",
        "project_name": project_name,
        "project_type": normalized_project_type,
        "project_type_label": _project_type_label(normalized_project_type),
        "overall_status": overall_status,
        "overall_summary": summary_sentence,
        "metrics": metrics,
        "dimensions": dimensions,
        "suggestions": suggestions,
        "project_quotes": project_quotes,
        "raw_answer": answer,
        "llm_status": result.get("llm_status") or {},
    }


def _is_finance_payload_ready(payload: Any) -> bool:
    if not isinstance(payload, dict):
        return False
    if str(payload.get("raw_answer", "")).strip():
        return True
    return bool(payload.get("dimensions")) and bool(payload.get("metrics"))


def _extract_profit_plan_sections(answer: Any) -> Dict[str, str]:
    raw = str(answer or "").strip()
    titles = {
        "收入来源": "revenue_sources",
        "成本控制": "cost_control",
        "盈利模式": "profit_model",
        "实施步骤": "implementation_steps",
    }
    sections: Dict[str, str] = {value: "" for value in titles.values()}
    if not raw:
        return sections
    for title, key in titles.items():
        sections[key] = str(_extract_markdown_section(raw, title) or "").strip()
    return sections


def _normalize_profit_plan_payload(payload: Any) -> Dict[str, Any]:
    source = payload if isinstance(payload, dict) else {}
    raw_answer = str(source.get("raw_answer", "") or "").strip()
    extracted = _extract_profit_plan_sections(raw_answer)
    llm_status = source.get("llm_status") if isinstance(source.get("llm_status"), dict) else {}
    return {
        "revenue_sources": str(source.get("revenue_sources", "") or extracted.get("revenue_sources", "")).strip(),
        "cost_control": str(source.get("cost_control", "") or extracted.get("cost_control", "")).strip(),
        "profit_model": str(source.get("profit_model", "") or extracted.get("profit_model", "")).strip(),
        "implementation_steps": str(source.get("implementation_steps", "") or extracted.get("implementation_steps", "")).strip(),
        "raw_answer": raw_answer,
        "llm_status": llm_status,
        "generated_at": str(source.get("generated_at", "") or "").strip(),
    }


def _profit_plan_text_looks_truncated(value: Any) -> bool:
    raw = str(value or "").strip()
    if not raw:
        return True
    if re.search(r"(?:^|\n)\d+\.?\s*$", raw):
        return True
    if re.search(r"(?:^|\n)[-*]\s*(?:动作|验收指标|说明|阶段|主路径|备选路径)?\s*[:：]?\s*$", raw):
        return True
    if re.search(r"(?:^|\n)\*\*[^*\n]*$", raw):
        return True
    if raw.count("**") % 2 == 1:
        return True
    return False


def _is_profit_plan_markdown_complete(value: Any) -> bool:
    raw = str(value or "").strip()
    titles = ["收入来源", "成本控制", "盈利模式", "实施步骤"]
    if not raw or not _has_required_markdown_sections(raw, titles):
        return False
    if _profit_plan_text_looks_truncated(raw):
        return False
    for title in titles:
        body = str(_extract_markdown_section(raw, title) or "").strip()
        if not body or _profit_plan_text_looks_truncated(body):
            return False
    return True


def _is_profit_plan_payload_ready(payload: Any) -> bool:
    normalized = _normalize_profit_plan_payload(payload)
    raw_answer = str(normalized.get("raw_answer", "") or "").strip()
    if raw_answer:
        return _is_profit_plan_markdown_complete(raw_answer)
    keys = ["revenue_sources", "cost_control", "profit_model", "implementation_steps"]
    if not all(str(normalized.get(key, "") or "").strip() for key in keys):
        return False
    return not any(_profit_plan_text_looks_truncated(normalized.get(key, "")) for key in keys)


def _profit_plan_fact_brief(value: Any, limit: int = 42) -> str:
    text_value = _finance_plain_sentence(value, limit).strip()
    return text_value.rstrip("，。；;、 ")


def _profit_plan_pick_fact(
    artifact_text: str,
    query: str,
    extra_keywords: Optional[List[str]] = None,
    limit: int = 42,
) -> str:
    rows = _project_coach_quote_rows(
        artifact_text,
        query,
        extra_keywords=extra_keywords or [],
        top_k=2,
    )
    for item in rows:
        if not isinstance(item, dict):
            continue
        brief = _profit_plan_fact_brief(item.get("quote", ""), limit)
        if brief:
            return brief
    return ""


def _profit_plan_collect_facts(
    artifact_text: str,
    query: str,
    extra_keywords: Optional[List[str]] = None,
    limit: int = 42,
    max_items: int = 2,
) -> List[str]:
    rows = _project_coach_quote_rows(
        artifact_text,
        query,
        extra_keywords=extra_keywords or [],
        top_k=max(max_items, 2) + 1,
    )
    facts: List[str] = []
    seen: set[str] = set()
    for item in rows:
        if not isinstance(item, dict):
            continue
        brief = _profit_plan_fact_brief(item.get("quote", ""), limit)
        token = re.sub(r"\s+", "", brief)
        if len(token) < 4 or token in seen:
            continue
        seen.add(token)
        facts.append(brief)
        if len(facts) >= max_items:
            break
    return facts


def _profit_plan_join_facts(values: List[str]) -> str:
    rows = [str(item or "").strip() for item in values if str(item or "").strip()]
    return "；".join(rows[:2]).strip("； ")


def _build_profit_plan_grounding(
    *,
    artifact_text: str,
    finance_analysis: str,
    output: Dict[str, Any],
    project_name: str,
    project_type: str = "",
) -> Dict[str, str]:
    normalized_project_type = _normalize_project_type(project_type)
    top_reason = _project_coach_top_issue_reason(
        output,
        "当前版本还没有把服务对象、资源来源、关键成本和可持续机制拉成最小闭环。"
        if normalized_project_type == "public_welfare" else
        "当前版本还没有把付费方、单价、成本和回本路径拉成最小闭环。"
    )
    weakest = _project_coach_weakest_dimension(
        output,
        ["商业逻辑", "证据强度", "团队与执行"] if normalized_project_type == "public_welfare" else ["商业逻辑", "单位经济", "证据强度"],
        "服务机制 / 资源持续性" if normalized_project_type == "public_welfare" else "商业逻辑 / 单位经济",
    )
    scene_facts = _profit_plan_collect_facts(
        artifact_text,
        "目标用户与场景",
        extra_keywords=["用户", "场景", "痛点", "需求", "服务对象", "学校", "社区", "企业", "农户", "学生"],
    )
    solution_facts = _profit_plan_collect_facts(
        artifact_text,
        "解决方案与交付方式",
        extra_keywords=["方案", "产品", "服务", "系统", "平台", "功能", "交付", "执行", "配送", "流程"],
    )
    revenue_facts = _profit_plan_collect_facts(
        artifact_text,
        "付费与收入线索",
        extra_keywords=["付费", "收费", "单价", "定价", "收入", "盈利", "客单价", "订阅", "服务费", "佣金", "资助", "捐助", "补贴", "赞助", "政府购买"],
    )
    cost_facts = _profit_plan_collect_facts(
        artifact_text,
        "成本与资源线索",
        extra_keywords=["成本", "采购", "设备", "人力", "维护", "运营", "算力", "履约", "资源", "预算"],
    )
    growth_facts = _profit_plan_collect_facts(
        artifact_text,
        "渠道与增长线索",
        extra_keywords=["渠道", "获客", "推广", "试点", "社团", "学校", "社区", "合作", "转介绍", "抖音", "小红书"],
    )
    scene = scene_facts[0] if scene_facts else ""
    solution = solution_facts[0] if solution_facts else ""
    revenue = revenue_facts[0] if revenue_facts else ""
    cost = cost_facts[0] if cost_facts else ""
    growth = growth_facts[0] if growth_facts else ""
    finance_focus = _profit_plan_fact_brief(
        _clean_finance_markdown(_extract_markdown_section(finance_analysis, "财务判断")),
        88,
    ) or top_reason
    market_focus = _profit_plan_fact_brief(
        _clean_finance_markdown(_extract_markdown_section(finance_analysis, "市场规模推导验证")),
        72,
    )
    facts = {
        "project_name": str(project_name or "当前项目").strip() or "当前项目",
        "project_type": normalized_project_type,
        "scene": scene,
        "scene_details": _profit_plan_join_facts(scene_facts),
        "solution": solution,
        "solution_details": _profit_plan_join_facts(solution_facts),
        "revenue": revenue,
        "revenue_details": _profit_plan_join_facts(revenue_facts),
        "cost": cost,
        "cost_details": _profit_plan_join_facts(cost_facts),
        "growth": growth,
        "growth_details": _profit_plan_join_facts(growth_facts),
        "finance_focus": finance_focus,
        "market_focus": market_focus,
        "top_reason": top_reason,
        "weakest": weakest,
    }
    facts["prompt_card"] = "\n".join(
        [
            f"- 用户与场景：{facts.get('scene_details') or scene or '待补'}",
            f"- 方案与交付：{facts.get('solution_details') or solution or '待补'}",
            f"- 付费与收入线索：{facts.get('revenue_details') or revenue or '待补'}",
            f"- 成本与资源线索：{facts.get('cost_details') or cost or '待补'}",
            f"- 渠道与增长线索：{facts.get('growth_details') or growth or '待补'}",
            f"- 当前财务卡点：{finance_focus or top_reason}",
        ]
    )
    return facts


def _build_profit_plan_section_intro(title: str, grounding: Dict[str, str]) -> str:
    project_name = str(grounding.get("project_name", "") or "当前项目").strip() or "当前项目"
    scene = str(grounding.get("scene", "") or "").strip()
    solution = str(grounding.get("solution", "") or "").strip()
    revenue = str(grounding.get("revenue", "") or "").strip()
    cost = str(grounding.get("cost", "") or "").strip()
    growth = str(grounding.get("growth", "") or "").strip()
    finance_focus = str(grounding.get("finance_focus", "") or grounding.get("top_reason", "") or "").strip()
    market_focus = str(grounding.get("market_focus", "") or "").strip()

    if title == "收入来源":
        if scene and revenue:
            return f"- {project_name} 当前起步场景已经落在 {scene}，并出现了 {revenue} 这条收入线索，因此首笔收入应先沿这条已出现的服务/成交场景去设计。"
        if scene and solution:
            return f"- {project_name} 当前更像是在做 {scene} 这类场景里的 {solution}，收入设计应先围绕这条真实交付路径展开，而不是先铺泛行业大盘。"
        if market_focus:
            return f"- 当前市场口径最需要先回到 {market_focus} 这条判断上，从可获取市场反推收入，而不是跳过 SOM 直接讲大市场。"
        return ""
    if title == "成本控制":
        if solution and cost:
            return f"- 从当前交付方式看，{solution} 会直接带出 {cost} 这些真实成本项，所以成本控制必须围绕这些动作拆项，而不是只写“优化成本”。"
        if solution:
            return f"- 只要项目继续沿着 {solution} 这条交付路径推进，就一定会产生对应的人力、设备、履约或维护成本，成本控制要先把这些项拆清。"
        if cost:
            return f"- 当前材料已经暴露出 {cost} 这些资源/成本线索，下一步应把它们拆成固定投入与单笔成本两层，而不是继续并成总成本。"
        return ""
    if title == "盈利模式":
        if revenue and growth:
            return f"- 如果项目继续沿着 {growth} 这条触达路径推进，盈利模式就不能脱离 {revenue} 这条现有收费/变现线索来写，必须直接解释成交、复购和放大逻辑。"
        if scene and revenue:
            return f"- 当前最自然的盈利模式，不是重新发明一个平台闭环，而是把 {scene} 这个场景里的 {revenue} 讲成可持续发生的交易关系。"
        if finance_focus:
            return f"- 盈利模式必须先回应当前财务卡点：{finance_focus}，否则模式写得再完整也会继续显得悬空。"
        return ""
    if title == "实施步骤":
        if growth and revenue:
            return f"- 执行上不要再泛泛铺开，而应先围绕 {growth} 这条路径做最小试点，再把 {revenue} 补成可复算数字。"
        if scene and finance_focus:
            return f"- 下一阶段最值得先做的，不是继续扩写材料，而是围绕 {scene} 跑一轮最小验证，并把 {finance_focus} 里的关键数字补齐。"
        if scene:
            return f"- 接下来的动作应优先围绕 {scene} 这条真实场景推进，先拿到第一轮成交、反馈或调研结果。"
        return ""
    return ""


def _profit_plan_body_mentions_grounding(body: str, candidates: List[str]) -> bool:
    compact = re.sub(r"\s+", "", str(body or ""))
    for item in candidates:
        fact = _profit_plan_fact_brief(item, 20)
        token = re.sub(r"\s+", "", fact)
        if len(token) >= 4 and token in compact:
            return True
    return False


def _personalize_profit_plan_markdown(answer: str, grounding: Dict[str, str]) -> str:
    titles = ["收入来源", "成本控制", "盈利模式", "实施步骤"]
    if not _has_required_markdown_sections(answer, titles):
        return str(answer or "").strip()
    relevant_map = {
        "收入来源": [grounding.get("scene", ""), grounding.get("scene_details", ""), grounding.get("revenue", ""), grounding.get("revenue_details", ""), grounding.get("growth", ""), grounding.get("growth_details", ""), grounding.get("market_focus", "")],
        "成本控制": [grounding.get("solution", ""), grounding.get("solution_details", ""), grounding.get("cost", ""), grounding.get("cost_details", ""), grounding.get("finance_focus", "")],
        "盈利模式": [grounding.get("revenue", ""), grounding.get("revenue_details", ""), grounding.get("growth", ""), grounding.get("growth_details", ""), grounding.get("scene", ""), grounding.get("scene_details", ""), grounding.get("finance_focus", "")],
        "实施步骤": [grounding.get("growth", ""), grounding.get("growth_details", ""), grounding.get("scene", ""), grounding.get("scene_details", ""), grounding.get("revenue", ""), grounding.get("revenue_details", ""), grounding.get("finance_focus", "")],
    }
    rows: List[str] = []
    for title in titles:
        body = str(_extract_markdown_section(answer, title) or "").strip()
        intro = _build_profit_plan_section_intro(title, grounding)
        if intro and not _profit_plan_body_mentions_grounding(body, relevant_map.get(title, [])):
            body = f"{intro}\n{body}".strip()
        rows.append(f"### {title}\n{body}".strip())
    return "\n\n".join(rows).strip()


def generate_profit_plan_reply(
    question: str,
    finance_analysis: str,
    output: Dict[str, Any],
    artifact_text: str,
    project_name: str,
    previous_answer: str = "",
    project_type: str = "",
) -> Dict[str, Any]:
    titles = ["收入来源", "成本控制", "盈利模式", "实施步骤"]
    grounding = _build_profit_plan_grounding(
        artifact_text=artifact_text,
        finance_analysis=finance_analysis,
        output=output if isinstance(output, dict) else {},
        project_name=project_name,
        project_type=project_type,
    )
    normalized_project_type = _normalize_project_type(project_type)
    is_public_welfare = normalized_project_type == "public_welfare"
    weakest = str(grounding.get("weakest", "") or "商业逻辑 / 单位经济").strip() or "商业逻辑 / 单位经济"
    top_reason = str(
        grounding.get("top_reason", "")
        or (
            "当前版本还没有把服务对象、资源来源、关键成本和可持续机制拉成最小闭环。"
            if is_public_welfare else
            "当前版本还没有把付费方、单价、成本和回本路径拉成最小闭环。"
        )
    ).strip()
    opening = _specialized_direct_answer("profit_plan", question, top_reason, weakest)
    scene = str(grounding.get("scene", "") or "").strip() or "当前最先发生交易/服务的场景"
    solution = str(grounding.get("solution", "") or "").strip() or "当前最小可交付方案"
    revenue = str(grounding.get("revenue", "") or "").strip() or "当前还没写清的付费/收费线索"
    cost = str(grounding.get("cost", "") or "").strip() or "当前还没拆清的成本项"
    growth = str(grounding.get("growth", "") or "").strip() or "当前还没验证的渠道与增长路径"
    finance_focus = str(grounding.get("finance_focus", "") or top_reason).strip() or top_reason
    market_focus = str(grounding.get("market_focus", "") or "").strip()
    fallback_rows = (
        [
            "### 收入来源",
            f"{project_name} 当前更适合先围绕 {scene} 这条真实服务场景，把 {revenue} 这条资源线索先做成第一条可复算的筹措路径，而不是一开始就把项目写成依赖长期热情自转。",
            "",
            "| 路径 | 付费方 | 收费方式 | 收入口径 | 当前优先级 |",
            "| --- | --- | --- | --- | --- |",
            f"| 主路径 | 先锁定 {scene} 里的首批资源支持方 / 合作方 | 沿着 {revenue} 先跑通政府购买、基金支持、校内配套或合作共建中的 1 条 | 先按 SOM 口径反推：可服务对象数 × 服务频次 × 单次服务资源消耗，再测算阶段预算缺口 | 立即验证 |",
            f"| 备选路径 | 围绕 {growth} 能触达的社区、学校、公益组织或企业 CSR | 在主路径明确后，再增加捐助、赞助、志愿服务置换或联合项目制资源 | 只作为第二资源线，不替代当前第一条可持续支持路径 | 后置推进 |",
            f"- TAM / SAM / SOM 要先收敛到 {market_focus or growth or scene} 这条当前可落地服务范围上，再从 SOM 反推资源需求和阶段预算，不要拿大盘子直接替代真实执行边界。",
            f"- 当前最该先补清的资源问题是：{revenue}。",
            "",
            "### 成本控制",
            f"成本控制要围绕 {solution} 这条当前交付路径来拆，尤其是 {cost} 这些已经暴露出来的真实资源项，不能继续只写“有支持就能做”。",
            "",
            "| 成本项 | 当前触发动作 | 控制动作 | 待补数据 |",
            "| --- | --- | --- | --- |",
            f"| 固定投入 | 为了让 {solution} 可落地而发生的一次性投入 | 先按最小试点规模配置设备、物资和组织资源，不要提前铺满 | 设备 / 场地 / 启动材料询价单 |",
            f"| 单次服务成本 | 围绕 {scene} 每次交付都会发生的成本 | 拆清人力、物资、交通、协调、维护和折旧，先测单次服务成本 | 每次服务耗时、物料消耗、协作成本记录 |",
            f"| 组织协同成本 | 沿着 {growth} 串联合作方、志愿者或校内外机构 | 先验证最小协作链路，避免在协同关系没稳定前过度扩点 | 协作频次、责任人、组织成本、转介效率 |",
            f"| 风险缓冲 / 预备金 | 当前卡点 {finance_focus} 暴露出的不确定性 | 预留试错预算和异常损耗，不把持续运行押在单一资源方上 | 最低预算储备、资源中断场景与补位方案 |",
            "",
            "### 盈利模式",
            f"如果按公益项目理解，这一节更应该看 {revenue} 这条资源路径能否形成持续机制，必须解释谁持续支持、为什么愿意支持、支持多久，以及为什么当前优先主路径而不是同时摊开多条筹资叙事。",
            "",
            "| 指标 | 当前建议口径 | 为什么这样设 | 待验证 |",
            "| --- | --- | --- | --- |",
            f"| 主路径 | 先沿 {scene} 跑出第一条稳定资源支持链路 | 这是当前最接近真实落地的服务场景，最适合验证合作意愿与持续支持可能性 | 实际支持率、续支持意愿、阶段服务完成度 |",
            f"| 备选路径 | 围绕 {growth} 延伸第二条联合项目或社会资源协同路径 | 只有主路径跑通后，第二条资源线才不会变成空转想象 | 第二类支持方是否愿意长期参与 |",
            "| 单次服务效率 | 先写成可复算假设，不要冒充已验证事实 | 单次服务成本与触达效率决定项目能否扩大覆盖 | 单次成本、单次服务人次、执行人力投入 |",
            "| 持续机制与阶段回收 | 先按小范围试点估算，再用真实数据修正 | 当前最弱项是资源持续性，必须先证明项目不是靠一次性支持勉强运转 | 续支持周期、稳定合作数、预算缺口收敛周期 |",
            f"- 当前最弱的可持续相关维度是：{weakest}，所以持续机制一定要先写成别人能复核的链路，而不是一句“后续再争取支持”。",
            "",
            "### 实施步骤",
            "把执行计划压缩成 30 / 60 / 90 天的验证表，先做能拿到真实合作、真实资源与真实服务成效信号的动作，不再继续写多级编号长清单。",
            "",
            "| 阶段 | 关键动作 | 验收指标 |",
            "| --- | --- | --- |",
            f"| 30 天 | 围绕 {scene} 跑 1 轮最小服务闭环；补齐 {revenue} 对应的资源支持方、预算假设和执行责任 | 至少拿到 1 轮真实服务反馈，并形成 1 版修订后的最小预算表 |",
            f"| 60 天 | 把 {cost} 拆成固定投入、单次服务成本、组织协同成本和风险缓冲；记录真实执行数据 | 能复算单次服务成本、阶段资源消耗和首轮持续性判断 |",
            f"| 90 天 | 沿着 {growth} 这条路径重算 TAM / SAM / SOM 与服务覆盖范围，并判断是否具备复制扩点条件 | 输出下一阶段扩点条件、资源投入和停止条件 |",
        ]
        if is_public_welfare else
        [
            "### 收入来源",
            f"{project_name} 当前更适合先围绕 {scene} 这条真实场景做最小成交闭环，把 {revenue} 这条收入线索先做成第一笔可复算收入，而不是先铺一套抽象平台化叙事。",
            "",
            "| 路径 | 付费方 | 收费方式 | 收入口径 | 当前优先级 |",
            "| --- | --- | --- | --- | --- |",
            f"| 主路径 | 先锁定 {scene} 里的首批明确付费对象 | 沿着 {revenue} 先收服务费 / 订单费 / 项目费，先验证支付意愿 | 先按 SOM 口径反推：可触达对象数 × 转化率 × 客单价 × 复购频次，只按小范围试点测算月收入 | 立即验证 |",
            f"| 备选路径 | 围绕 {growth} 能触达的合作方、渠道方或增值使用方 | 在主路径跑通后，再增加打包收费、订阅或增值服务 | 只作为第二收入线，不替代当前第一条收费闭环 | 后置推进 |",
            f"- TAM / SAM / SOM 要先收敛到 {market_focus or growth or scene} 这条当前可获取口径上，再从 SOM 反推收入，不要跳过可获取市场直接拿大市场说服评委。",
            f"- 当前最该先补清的收入问题是：{revenue}。",
            "",
            "### 成本控制",
            f"成本控制要围绕 {solution} 这条当前交付路径来拆，尤其是 {cost} 这些已经暴露出来的真实资源项，不能继续只写一个总成本。",
            "",
            "| 成本项 | 当前触发动作 | 控制动作 | 待补数据 |",
            "| --- | --- | --- | --- |",
            f"| 固定投入 | 为了让 {solution} 可落地而发生的一次性投入 | 先按最小试点规模采购，不要提前扩大配置 | 设备 / 场地 / 启动工具的询价单 |",
            f"| 单笔履约成本 | 围绕 {scene} 每次交付都会发生的成本 | 拆清人力、材料、物流、维护、折旧，先测单笔毛利 | 每单耗时、材料消耗、履约成本记录 |",
            f"| 获客成本 | 沿着 {growth} 触达首批用户和合作方 | 先用低成本验证渠道，避免在无转化证据前扩大投放 | 线索成本、转化率、成交周期 |",
            f"| 风险缓冲 / 预备金 | 当前财务卡点 {finance_focus} 暴露出的不确定性 | 预留试错预算和异常损耗，不把全部现金流压在单一路径上 | 最低现金储备、风险事件发生频次 |",
            "",
            "### 盈利模式",
            f"盈利模式不能脱离 {revenue} 这条当前收费线索来写，必须解释谁付费、为什么成交、为什么可能复购，以及为什么当前优先主路径而不是直接铺第二条收入线。",
            "",
            "| 指标 | 当前建议口径 | 为什么这样设 | 待验证 |",
            "| --- | --- | --- | --- |",
            f"| 主路径 | 先沿 {scene} 跑出第一条稳定收费链路 | 这是当前最接近真实成交的场景，最适合验证支付意愿与复购 | 真实成交率、复购频次、退款 / 流失情况 |",
            f"| 备选路径 | 围绕 {growth} 延伸第二条增值或渠道收费路径 | 只有主路径跑通后，第二条收入线才不会变成空转想象 | 第二类客户是否愿意为附加价值付费 |",
            "| 客单价 / 毛利率 | 先写成可复算假设，不要冒充已验证事实 | 单价和毛利率决定这条路径是否值得继续放大 | 目标客单价、单笔成本、毛利率区间 |",
            "| LTV / CAC 与回本周期 | 先按小范围试点估算，再用真实数据修正 | 当前最弱项是单位经济，必须先证明获客和回本不是悬空的 | CAC、留存周期、复购次数、回本月份 |",
            f"- 当前最弱的盈利相关维度是：{weakest}，所以单位经济一定要先写成别人能复算的链路，而不是一句“后期可以盈利”。",
            "",
            "### 实施步骤",
            "把执行计划压缩成 30 / 60 / 90 天的验证表，先做能拿到真实支付、真实成本和真实复购信号的动作，不再继续写多级编号长清单。",
            "",
            "| 阶段 | 关键动作 | 验收指标 |",
            "| --- | --- | --- |",
            f"| 30 天 | 围绕 {scene} 跑 1 轮最小成交 / 服务闭环；补齐 {revenue} 的付费对象与单价假设 | 至少拿到 1 轮真实反馈，并形成 1 版修订后的最小测算表 |",
            f"| 60 天 | 把 {cost} 拆成固定投入、单笔履约成本、获客成本和风险缓冲；记录真实履约数据 | 能复算单笔毛利率、阶段现金消耗和首轮回本判断 |",
            f"| 90 天 | 沿着 {growth} 这条路径重算 TAM / SAM / SOM，并判断是否具备复制或扩张条件 | 输出下一阶段放大条件、资源投入和停止条件 |",
        ]
    )
    fallback = "\n".join(fallback_rows).strip()
    previous_answer = str(previous_answer or "").strip()
    rewrite_instruction = ""
    if previous_answer:
        rewrite_instruction = (
            "\n"
            "21) 这是一次重新生成。你必须保留同一项目事实和判断方向，但不要沿用上一次版本的开头、段落顺序或总结句式。\n"
            "22) 新版本要补充上一次没有展开的细节，尤其是收费链路、成本拆项、单位经济与阶段性验证动作。\n"
            "23) 下面这份旧版本只用于帮助你避免措辞与结构重复，不能照抄、不能轻微改写后复用：\n"
            f"{_short_text(previous_answer, 1600)}\n"
        )
    prompt = render_prompt(
        "profit_plan_prompt.txt",
        question=question,
        project_type_label=_project_type_label(normalized_project_type) or "待确认",
        finance_analysis=finance_analysis,
        top_issues_json=json.dumps(
            (output.get("consistency_issues_top3", output.get("consistency_issues", [])) if isinstance(output, dict) else [])[:3],
            ensure_ascii=False,
        ),
        dimension_scores_json=json.dumps(_project_coach_dimension_scores(output), ensure_ascii=False),
        prompt_card=grounding.get("prompt_card", ""),
        artifact_excerpt=_short_text(artifact_text, 2400),
        rewrite_instruction=rewrite_instruction.strip() or "无",
    )
    runtime = _llm_runtime_status(probe=False)
    configured = bool(runtime.get("configured"))
    model = str(runtime.get("model", "")).strip()
    
    # 如果LLM未配置，直接返回fallback响应
    if not configured:
        return {
            "answer": _prepend_specialized_direct_answer(fallback, opening),
            "llm_status": {
                "configured": False,
                "attempted": False,
                "used": False,
                "source": "profit_plan_fallback",
                "model": model,
                "error": "DEEPSEEK_API_KEY未配置",
            },
        }
    
    timeout = _env_int("PROJECT_COACH_TIMEOUT", 180, 20, 300)
    content, llm_error = deepseek_generate(
        prompt=prompt,
        timeout=timeout,
        max_tokens=2400,
        temperature=0.38 if previous_answer else 0.28,
    )
    if content is None:
        return {
            "answer": _prepend_specialized_direct_answer(fallback, opening),
            "llm_status": {
                "configured": configured,
                "attempted": configured,
                "used": False,
                "source": "profit_plan_fallback",
                "model": model,
                "error": str(llm_error or "profit_plan_generation_failed")[:240],
            },
        }
    text = _personalize_profit_plan_markdown(str(content).strip(), grounding)
    if not _has_required_markdown_sections(text, titles) or not _is_profit_plan_markdown_complete(text):
        return {
            "answer": _prepend_specialized_direct_answer(fallback, opening),
            "llm_status": {
                "configured": configured,
                "attempted": True,
                "used": False,
                "source": "profit_plan_invalid_output",
                "model": model,
                "error": "profit_plan_invalid_output",
            },
        }
    return {
        "answer": _prepend_specialized_direct_answer(text, opening),
        "llm_status": {
            "configured": configured,
            "attempted": True,
            "used": True,
            "source": "profit_plan_llm",
            "model": model,
            "error": "",
        },
    }


def generate_targeted_recheck_reply(
    question: str,
    focus_pages: List[int],
    focus_text: str,
    output: Dict[str, Any],
    focus_error: str = "",
) -> str:
    top_issues = output.get("consistency_issues_top3", output.get("consistency_issues", []))
    if not isinstance(top_issues, list):
        top_issues = []
    score = output.get("initial_score", {}) if isinstance(output, dict) else {}
    dim_scores = score.get("dimension_scores", {}) if isinstance(score, dict) else {}
    fix_detail = output.get("fix_suggestions_detail", []) if isinstance(output, dict) else []
    if not isinstance(fix_detail, list):
        fix_detail = []

    page_text = "、".join([f"{p}" for p in focus_pages]) if focus_pages else "当前版本全文"
    fallback_issue = top_issues[0] if top_issues else {}
    fallback_rule = str(fallback_issue.get("rule_id", "H15")).strip() or "H15"
    fallback_reason = str(fallback_issue.get("llm_reason", "")).strip() or str(fallback_issue.get("reason", "")).strip() or "当前版本存在证据链不足问题。"
    fallback_plan_rows = []
    if fix_detail:
        top_fix = fix_detail[0]
        for idx, item in enumerate(top_fix.get("actions_72h", [])[:3], start=1):
            fallback_plan_rows.append(f"- D{idx}：{str(item).strip()}")
    if not fallback_plan_rows:
        fallback_plan_rows = [
            "- D1：补齐对应页的团队分工证据（职责-产出-指标）。",
            "- D2：把分工和里程碑、资源、时间计划建立一一映射。",
            "- D3：提交复核版并逐条对照规则ID完成自检。",
        ]

    if focus_error.strip():
        answer_line = f"{focus_error}。基于当前已解析文本，暂给出纠偏结论：{fallback_reason}"
    elif not focus_pages:
        answer_line = f"已基于当前版本全文重新复核。结论：{fallback_reason}"
    else:
        answer_line = f"已复核第{page_text}页内容。结论：{fallback_reason}"
    fallback = (
        "### 用户当前问题答复\n"
        f"{answer_line}\n"
        f"当前重点规则：{fallback_rule}。\n\n"
        "### 修复任务规划\n"
        + "\n".join(fallback_plan_rows)
        + "\n- 验收：每条分工都能对应“负责人-任务-量化结果-证据链接”。"
    )

    prompt = render_prompt(
        "targeted_recheck_prompt.txt",
        question=question,
        focus_pages_json=json.dumps(focus_pages, ensure_ascii=False),
        focus_error=focus_error,
        focus_text_excerpt=focus_text[:3000],
        top_issues_json=json.dumps(top_issues[:3], ensure_ascii=False),
        dimension_scores_json=json.dumps(dim_scores, ensure_ascii=False),
        fix_detail_json=json.dumps(fix_detail[:3], ensure_ascii=False),
    )
    timeout = _env_int("PROJECT_COACH_TIMEOUT", 180, 20, 300)
    content, llm_error = deepseek_generate(
        prompt=prompt,
        timeout=timeout,
        max_tokens=1200,
        temperature=0.15,
    )
    if content is None:
        return fallback
    text = str(content).strip()
    strict_text = _extract_targeted_sections(text)
    if strict_text is None:
        return fallback
    return strict_text


def generate_rewrite_reply(
    question: str,
    focus_pages: List[int],
    focus_text: str,
    output: Dict[str, Any],
    artifact_text: str,
) -> Dict[str, Any]:
    titles = ["表达问题", "润色建议", "参考改写", "下一步动作"]
    top_issues = output.get("consistency_issues_top3", output.get("consistency_issues", []))
    if not isinstance(top_issues, list):
        top_issues = []
    score = output.get("initial_score", {}) if isinstance(output, dict) else {}
    dim_scores = score.get("dimension_scores", {}) if isinstance(score, dict) else {}
    page_label = "、".join([f"{p}" for p in focus_pages]) if focus_pages else "未指定页码"
    text_source = focus_text.strip() or artifact_text[:2200]
    top_reason = _project_coach_top_issue_reason(output, "当前表达里存在结论先行、证据没跟上或大词堆叠的问题。")
    weakest = _project_coach_weakest_dimension(output, ["证据强度", "商业逻辑", "团队与执行"], "证据强度 / 商业逻辑")
    opening = _specialized_direct_answer("copy_polish", question, top_reason, weakest)

    fallback = (
        "### 表达问题\n"
        f"- 目标范围：{page_label}\n"
        f"- 当前最需要先处理的表达问题是：{top_reason}\n"
        f"- 当前最弱的支撑维度是：{weakest}\n\n"
        "### 润色建议\n"
        "- 先把每段的结论压缩成一句，再紧跟数字、证据来源和限定条件，不要只留观点。\n"
        "- 避免“领先、显著、全面、强大”这类空泛形容词，改成可验证的结果或样本。\n"
        "- 如果写团队或执行，请补齐“负责人-任务-时间-结果”四要素。\n\n"
        "### 参考改写\n"
        "- 原句（示意）：团队能力较强，能够完成项目。\n"
        "- 改写：团队共 5 人，负责人已完成 2 轮试点推进，当前拿到 36 份有效访谈和 12.4% 转化率；"
        "CTO 负责平台稳定性与交付，运营负责人负责渠道转化，相关证据见《试点数据看板V2》和《用户访谈纪要-2026Q1》。\n\n"
        "### 下一步动作\n"
        "- 先圈出 1 段最关键原文，把其中每个判断后面补上数字或来源。\n"
        "- 再删除 2-3 个没有证据支撑的大词，只保留能被评委复核的表述。 "
    )
    prompt = render_prompt(
        "rewrite_reply_prompt.txt",
        question=question,
        focus_pages_json=json.dumps(focus_pages, ensure_ascii=False),
        top_issues_json=json.dumps(top_issues[:3], ensure_ascii=False),
        dimension_scores_json=json.dumps(dim_scores, ensure_ascii=False),
        text_source_excerpt=text_source[:3200],
    )
    timeout = _env_int("PROJECT_COACH_TIMEOUT", 180, 20, 300)
    runtime = _llm_runtime_status(probe=False)
    configured = bool(runtime.get("configured"))
    model = str(runtime.get("model", "")).strip()
    content, llm_error = deepseek_generate(
        prompt=prompt,
        timeout=timeout,
        max_tokens=1400,
        temperature=0.2,
    )
    if content is None:
        return {
            "answer": _prepend_specialized_direct_answer(fallback, opening),
            "llm_status": {
                "configured": configured,
                "attempted": configured,
                "used": False,
                "source": "copy_polish_fallback",
                "model": model,
                "error": str(llm_error or ("DEEPSEEK_API_KEY未配置" if not configured else "copy_polish_generation_failed"))[:240],
            },
        }
    text = str(content).strip()
    if not _has_required_markdown_sections(text, titles):
        return {
            "answer": _prepend_specialized_direct_answer(fallback, opening),
            "llm_status": {
                "configured": configured,
                "attempted": True,
                "used": False,
                "source": "copy_polish_invalid_output",
                "model": model,
                "error": "copy_polish_invalid_output",
            },
        }
    return {
        "answer": _prepend_specialized_direct_answer(text, opening),
        "llm_status": {
            "configured": configured,
            "attempted": True,
            "used": True,
            "source": "copy_polish_llm",
            "model": model,
            "error": "",
        },
    }


@app.post("/project_coach/ask", summary="项目教练Agent问答")
def project_coach_ask(payload: ProjectCoachRequest = Body(...)):
    project_id = payload.project_id.strip()
    if not project_id:
        return err(400, "项目ID不能为空")

    submissions = load_submissions()
    record = get_target_record(submissions, project_id, payload.version)
    if record is None:
        return err(400, "项目 ID 不存在，请检查")
    matched_rules = _match_intervention_rules(
        question=payload.question,
        record=record,
        student_id=str(record.get("student_info", {}).get("student_id", "")).strip(),
        project_id=project_id,
        source_agent="coach",
    )

    session_id = (payload.session_id or "").strip() or str(uuid1())
    client_history = [{"role": row.role, "content": row.content} for row in payload.history]
    session_history = _PROJECT_COACH_SESSIONS.get(session_id, [])
    history = client_history if client_history else session_history
    artifact = record.get("artifact_info", {})
    output = record.get("system_output", {})
    base_history = record.get("conversation_history", [])

    question = payload.question.strip()
    workflow_mode = _resolve_project_coach_workflow_mode(payload.workflow_mode, question)
    boundary = _classify_boundary_input(question)
    if boundary.get("response_mode") == "boundary_guardrail":
        result = _build_boundary_response(
            question=question,
            session_id=session_id,
            history=history,
            max_turns=PROJECT_COACH_HISTORY_MAX_TURNS,
            boundary_type=str(boundary.get("boundary_type", "")).strip(),
            extra={
                "project_id": project_id,
                "version": int(artifact.get("version", 0) or 0),
                "analysis_refreshed": False,
                "focus_pages": [],
                "focus_error": "",
                "focus_preview": "",
                "intervention_rules": [],
            },
        )
        _PROJECT_COACH_SESSIONS[session_id] = result["history"]
        record["conversation_history"] = (list(base_history) + ([{"role": "user", "content": question}] if question else []) + [{"role": "assistant", "content": result.get("answer", "")}])[-80:]
        ensure_metadata(record)
        save_submissions(submissions)
        log_action("student", "project_coach_boundary_guardrail", "success", f"{project_id}:{result.get('boundary_type', '')}:{question[:80]}")
        return ok(result)
    if is_direct_generation_request(question) and workflow_mode not in _PROJECT_COACH_SIMPLE_WORKFLOW_MODES:
        suggestion = build_project_coach_guardrail_reply(question, record)
        suggestion = _prepend_intervention_to_answer(suggestion, matched_rules)
        updated = list(history)
        if question:
            updated.append({"role": "user", "content": question})
        updated.append({"role": "assistant", "content": suggestion})
        updated = updated[-PROJECT_COACH_HISTORY_MAX_TURNS:]
        _PROJECT_COACH_SESSIONS[session_id] = updated
        record["conversation_history"] = (list(base_history) + ([{"role": "user", "content": question}] if question else []) + [{"role": "assistant", "content": suggestion}])[-80:]
        ensure_metadata(record)
        save_submissions(submissions)
        log_action("student", "project_coach_guardrail", "success", f"{project_id}:{question[:80]}")
        return ok(
            {
                "project_id": project_id,
                "version": int(artifact.get("version", 0) or 0),
                "answer": suggestion,
                "response_mode": "boundary_guardrail",
                "boundary_type": "ghostwriting_blocked",
                "session_id": session_id,
                "history": updated,
                "history_turns": len(updated) // 2,
                "analysis_refreshed": False,
                "focus_pages": [],
                "focus_error": "",
                "focus_preview": "",
            }
        )
    working_history = list(history)
    if question:
        working_history.append({"role": "user", "content": question})

    agent_history = (list(base_history) + working_history)[-60:]
    analysis_refreshed = False
    focus_pages = parse_focus_pages(question)
    wants_refresh = (
        ("刷新" in question and "分析结果" in question)
        or ("重新刷新" in question)
        or ("重新分析结果" in question)
    )
    wants_reanalysis = wants_refresh or any(token in question for token in ["重新分析", "重新评估", "重新诊断", "重算", "复核后重评"])
    focus_preview = ""
    focus_error = ""
    targeted_mode = bool(focus_pages) or wants_refresh
    council_roles = [str(item).strip() for item in (payload.council_roles or []) if str(item).strip()]
    council_depth = "quick" if str(payload.council_depth or "").strip() == "quick" else "deep"
    strategy_council_saved = False
    trace_payload: Dict[str, Any] = {}

    if not focus_pages and wants_refresh:
        fallback_pages = collect_recent_focus_pages(base_history)
        if fallback_pages:
            focus_pages = fallback_pages

    if focus_pages:
        focus_text = extract_focus_text_from_record(record, focus_pages)
        if focus_text.strip():
            focus_preview = focus_text[:600]
            base_text = str(artifact.get("file_content", "")).strip()
            analysis_override = (base_text + "\n\n[用户指定页复核内容]\n" + focus_text).strip()
            recompute_record_analysis(record, analysis_override_text=analysis_override, focus_pages=focus_pages)
            output = record.get("system_output", {})
            analysis_refreshed = True
        else:
            focus_error = "未读取到指定页文本（当前仅支持PDF按页复核，且需上传原始文件）"
            if wants_reanalysis:
                recompute_record_analysis(record, analysis_override_text=str(artifact.get("file_content", "")).strip(), focus_pages=[])
                output = record.get("system_output", {})
                analysis_refreshed = True
    elif wants_reanalysis:
        recompute_record_analysis(record, analysis_override_text=str(artifact.get("file_content", "")).strip(), focus_pages=[])
        output = record.get("system_output", {})
        analysis_refreshed = True

    artifact_for_coach = str(artifact.get("file_content", "")).strip()
    if focus_preview:
        artifact_for_coach = f"{artifact_for_coach}\n\n[指定页复核摘录]\n{focus_preview}"
    analysis_context = build_project_coach_analysis_context(output)
    simple_workflow_mode = workflow_mode in _PROJECT_COACH_SIMPLE_WORKFLOW_MODES

    try:
        if targeted_mode and not simple_workflow_mode:
            suggestion = generate_targeted_recheck_reply(
                question=question,
                focus_pages=focus_pages,
                focus_text=focus_preview,
                output=output,
                focus_error=focus_error,
            )
            llm_status = {
                "configured": False,
                "attempted": False,
                "used": False,
                "source": "local_targeted_recheck",
                "model": "",
                "error": "",
            }
        elif workflow_mode == "market_analysis":
            coach_result = generate_market_analysis_reply(
                question=question,
                output=output if isinstance(output, dict) else {},
                artifact_text=artifact_for_coach,
            )
            suggestion = str(coach_result.get("answer", "")).strip()
            llm_status = coach_result.get("llm_status", {}) if isinstance(coach_result, dict) else {}
        elif workflow_mode == "finance_analysis":
            coach_result = _build_finance_analysis_payload(
                question=question,
                output=output if isinstance(output, dict) else {},
                artifact_text=artifact_for_coach,
                project_name=str(artifact.get("project_name", "")).strip() or "当前项目",
                project_type=str(artifact.get("project_type", "")).strip(),
            )
            suggestion = _build_finance_coach_answer(coach_result)
            llm_status = coach_result.get("llm_status", {}) if isinstance(coach_result, dict) else {}
            if isinstance(output, dict):
                output["finance_analysis"] = coach_result
            if not isinstance(record.get("system_output", {}), dict):
                record["system_output"] = {}
            if isinstance(record.get("system_output", {}), dict):
                record["system_output"]["finance_analysis"] = coach_result
        elif workflow_mode == "copy_polish":
            coach_result = generate_rewrite_reply(
                question=question,
                focus_pages=focus_pages,
                focus_text=focus_preview,
                output=output if isinstance(output, dict) else {},
                artifact_text=artifact_for_coach,
            )
            suggestion = str(coach_result.get("answer", "")).strip()
            llm_status = coach_result.get("llm_status", {}) if isinstance(coach_result, dict) else {}
        elif workflow_mode != "default":
            coach_result = run_project_coach_workflow_with_meta(
                artifact_content=artifact_for_coach,
                consistency_issues=output.get("consistency_issues_top3", output.get("consistency_issues", [])),
                initial_score=output.get("initial_score", {}),
                conversation_history=agent_history,
                project_id=project_id,
                workflow_mode=workflow_mode,
                track=artifact.get("track", payload.track or "所有赛道"),
                analysis_context=analysis_context,
                user_question=question,
                council_roles=council_roles,
                council_depth=council_depth,
            )
            suggestion = str(coach_result.get("response", "")).strip()
            llm_status = coach_result.get("llm_status", {}) if isinstance(coach_result, dict) else {}
            trace_payload = coach_result.get("trace_payload", {}) if isinstance(coach_result, dict) else {}
            if workflow_mode == "strategy_council":
                suggestion, llm_status = _repair_strategy_council_response(
                    question=question,
                    output=output if isinstance(output, dict) else {},
                    artifact_text=artifact_for_coach,
                    roles=council_roles,
                    depth=council_depth,
                    current_answer=suggestion,
                    current_llm_status=llm_status if isinstance(llm_status, dict) else {},
                )
        else:
            coach_result = run_project_coach_with_meta(
                artifact_content=artifact_for_coach,
                consistency_issues=output.get("consistency_issues_top3", output.get("consistency_issues", [])),
                initial_score=output.get("initial_score", {}),
                conversation_history=agent_history,
                project_id=project_id,
                track=artifact.get("track", payload.track or "所有赛道"),
                analysis_context=analysis_context,
                user_question=question,
            )
            suggestion = str(coach_result.get("response", "")).strip()
            llm_status = coach_result.get("llm_status", {}) if isinstance(coach_result, dict) else {}
            trace_payload = coach_result.get("trace_payload", {}) if isinstance(coach_result, dict) else {}
    except Exception as e:
        return err(500, f"生成建议失败: {str(e)}")

    if analysis_refreshed and (not targeted_mode):
        if focus_pages:
            page_label = "、".join([f"{p}" for p in focus_pages])
            suggestion = f"已按你指定页重新复核并更新当前版本分析（第{page_label}页）。\n\n{suggestion}"
        else:
            suggestion = f"已重新刷新当前版本分析结果。\n\n{suggestion}"
    if workflow_mode != "finance_analysis":
        suggestion = _ensure_project_local_reference_hint(suggestion, trace_payload)
    suggestion = _prepend_intervention_to_answer(suggestion, matched_rules)
    suggestion = append_ai_disclaimer(suggestion)

    updated = list(history)
    if question:
        updated.append({"role": "user", "content": question})
    updated.append({"role": "assistant", "content": suggestion})
    updated = updated[-PROJECT_COACH_HISTORY_MAX_TURNS:]
    _PROJECT_COACH_SESSIONS[session_id] = updated

    record["conversation_history"] = (list(base_history) + ([{"role": "user", "content": question}] if question else []) + [{"role": "assistant", "content": suggestion}])[-80:]
    ensure_metadata(record)
    save_submissions(submissions)
    evidence_rows = [
        *[
            f"{str(item.get('rule_id', '')).strip()} {str(item.get('name', '')).strip()}".strip()
            for item in (output.get("consistency_issues_top3", output.get("consistency_issues", [])) if isinstance(output.get("consistency_issues_top3", output.get("consistency_issues", [])), list) else [])[:3]
            if isinstance(item, dict)
        ],
        *[f"复核页码：第{page}页" for page in focus_pages[:3]],
    ]
    try:
        _record_learning_trajectory(
            student_id=str(record.get("student_info", {}).get("student_id", "")).strip(),
            student_name=str(record.get("student_info", {}).get("name", "")).strip(),
            class_name=str(record.get("student_info", {}).get("class", "")).strip(),
            project_id=project_id,
            project_name=str(artifact.get("project_name", "")).strip(),
            version=int(artifact.get("version", 0) or 0),
            source_agent="coach",
            workflow_mode=workflow_mode,
            workflow_label=payload.workflow_label,
            node_label=_workflow_label(workflow_mode, payload.workflow_label, "coach"),
            task_label="项目教练问答",
            question=question,
            answer=suggestion,
            evidence=evidence_rows,
            result_status="success",
            metadata={
                "analysis_refreshed": analysis_refreshed,
                "strategy_council_saved": strategy_council_saved,
                "llm_used": bool((llm_status or {}).get("used", False)),
                "council_roles": council_roles,
                "council_depth": council_depth,
            },
        )
    except Exception:
        pass

    log_action("student", "project_coach_ask", "success", f"{project_id}:{question[:80]}")
    return ok(
        {
            "project_id": project_id,
            "version": int(artifact.get("version", 0) or 0),
            "answer": suggestion,
            "response_mode": "normal",
            "boundary_type": "",
            "intervention_rules": matched_rules,
            "session_id": session_id,
            "history": updated,
            "history_turns": len(updated) // 2,
            "analysis_refreshed": analysis_refreshed,
            "focus_pages": focus_pages,
            "focus_error": focus_error,
            "focus_preview": focus_preview,
            "llm_status": llm_status,
            "finance_analysis_payload": coach_result if workflow_mode == "finance_analysis" and isinstance(coach_result, dict) else {},
            "trace_payload": trace_payload if isinstance(trace_payload, dict) else {},
            "strategy_council_saved": strategy_council_saved,
            "council_roles": council_roles,
            "council_depth": council_depth,
        }
    )


class FinanceAnalysisRequest(BaseModel):
    project_id: str
    version: Optional[int] = None


class ProfitPlanRequest(BaseModel):
    project_id: str
    version: Optional[int] = None
    force_regenerate: bool = False


class BPCopilotRequest(BaseModel):
    question: str = ""
    student_id: str = ""
    student_name: str = ""
    class_name: str = ""
    session_id: Optional[str] = None
    history: List[ConversationMessage] = Field(default_factory=list)
    draft_state: Dict[str, Any] = Field(default_factory=dict)


class BPCopilotExportRequest(BaseModel):
    draft_state: Dict[str, Any] = Field(default_factory=dict)


def _resolve_artifact_text_for_finance(record: Dict[str, Any]) -> str:
    artifact_info = record.get("artifact_info") if isinstance(record, dict) else {}
    if not isinstance(artifact_info, dict):
        return ""
    for key in ("manual_text", "extracted_text", "file_content"):
        value = str(artifact_info.get(key) or "").strip()
        if value:
            return value
    return ""


def _project_coach_quote_rows(
    artifact_text: str,
    question: str,
    extra_keywords: Optional[List[str]] = None,
    top_k: int = 3,
) -> List[Dict[str, str]]:
    try:
        hits = search_project_semantic(
            str(artifact_text or ""),
            str(question or ""),
            extra_keywords=extra_keywords or [],
            top_k=max(1, min(int(top_k or 1), 5)),
        )
    except Exception:
        hits = []
    rows: List[Dict[str, str]] = []
    seen: set[str] = set()
    for item in hits if isinstance(hits, list) else []:
        if not isinstance(item, dict):
            continue
        label = str(item.get("label", "") or "").strip() or f"原文片段 {len(rows) + 1}"
        quote = _short_text(item.get("text", ""), 130)
        key = re.sub(r"\s+", "", f"{label}::{quote}")
        if not quote or key in seen:
            continue
        seen.add(key)
        rows.append({"label": label, "quote": quote})
    return rows


_BP_COPILOT_STAGES = ["项目类型确认", "灵感捕捉", "问题定义", "方案细化", "路径设计", "章节成稿", "待提交"]
_BP_COPILOT_STAGE_INDEX = {label: idx for idx, label in enumerate(_BP_COPILOT_STAGES)}


def _normalize_bp_copilot_project_type(value: Any) -> str:
    return _normalize_project_type(value)


def _bp_copilot_project_type_label(project_type: Any) -> str:
    return _project_type_label(project_type)


def _normalize_bp_copilot_stage(value: Any, project_type: Any = "") -> str:
    normalized_type = _normalize_bp_copilot_project_type(project_type)
    if not normalized_type:
        return "项目类型确认"
    raw = str(value or "").strip()
    if raw in _BP_COPILOT_STAGES:
        return raw
    mapping = {
        "项目类型": "项目类型确认",
        "idea": "灵感捕捉",
        "discovery": "灵感捕捉",
        "灵感": "灵感捕捉",
        "项目定义": "问题定义",
        "define": "问题定义",
        "定义": "问题定义",
        "问题": "问题定义",
        "方案": "方案细化",
        "细化": "方案细化",
        "business": "路径设计",
        "商业闭环": "路径设计",
        "公益路径": "路径设计",
        "路径": "路径设计",
        "章节": "章节成稿",
        "draft": "章节成稿",
        "成稿": "章节成稿",
        "submit": "待提交",
        "提交": "待提交",
    }
    compact = raw.lower()
    for key, label in mapping.items():
        if key in raw or key in compact:
            return label
    return "灵感捕捉"


def _normalize_bp_copilot_actions(value: Any, limit: int = 5) -> List[str]:
    rows = value if isinstance(value, list) else []
    normalized: List[str] = []
    for item in rows:
        text_item = str(item or "").strip()
        if not text_item or text_item in normalized:
            continue
        normalized.append(text_item)
        if len(normalized) >= limit:
            break
    return normalized


def _bp_copilot_pending(value: Any) -> bool:
    return bool(re.search(r"待验证|待补|待确认|需验证|需补", str(value or "").strip()))


def _bp_copilot_ready(value: Any) -> bool:
    text_value = str(value or "").strip()
    return bool(text_value and not _bp_copilot_pending(text_value))


def _bp_copilot_stage_focus(stage: str, project_type: Any) -> str:
    normalized_type = _normalize_bp_copilot_project_type(project_type)
    type_label = _bp_copilot_project_type_label(normalized_type)
    if not normalized_type:
        return "先明确这是商业性项目还是公益性项目，后续的关注点和草稿结构才会稳定下来。"
    if stage == "灵感捕捉":
        if normalized_type == "public_welfare":
            return f"{type_label}先抓真实服务场景、受益对象和问题触发点，不急着把方案写满。"
        return f"{type_label}先抓最痛场景、最先使用者和最早付费/决策者，不急着直接写大市场。"
    if stage == "问题定义":
        if normalized_type == "public_welfare":
            return "这阶段先把服务对象、场景损失和为什么值得被帮助讲清楚。"
        return "这阶段先把谁最痛、为什么现在解决、为什么愿意尝试讲清楚。"
    if stage == "方案细化":
        if normalized_type == "public_welfare":
            return "这阶段重点细化服务机制、协同角色和执行动作，不急着跳到完整成稿。"
        return "这阶段重点细化产品/服务结构、用户路径和核心差异点，不急着一次写完整方案。"
    if stage == "路径设计":
        if normalized_type == "public_welfare":
            return "这阶段重点连接资源来源、合作机制、预算安排和社会价值指标。"
        return "这阶段重点连接付费方、成交路径、收入成本关系和回本逻辑。"
    if stage == "章节成稿":
        return "这阶段会把前面确认过的内容收成更完整的章节，但仍会保留待验证项和配图建议。"
    if stage == "待提交":
        return "这阶段主要补最后的证据短板和版面细节，准备转入正式提交。"
    return f"{type_label}先确认项目边界和最初切口。"


def _bp_copilot_safe_cell(value: Any, fallback: str, limit: int = 30) -> str:
    raw = re.sub(r"\s+", " ", str(value or "")).strip() or fallback
    safe = raw.replace("|", " / ").strip()
    if len(safe) <= limit:
        return safe
    return safe[: max(0, limit - 1)].rstrip() + "…"


def _build_bp_copilot_default_actions(state: Dict[str, Any]) -> List[str]:
    project_type = _normalize_bp_copilot_project_type(state.get("project_type", ""))
    stage = _normalize_bp_copilot_stage(state.get("current_stage", ""), project_type)
    if not project_type:
        return [
            "先明确这是商业性项目还是公益性项目，后续关注点会完全不同。",
            "再用一句话说明谁在什么场景下最痛，先别急着扩成完整方案。",
            "最后补一个你已经观察到的现象、经历、用户原话或案例触发点。",
        ]
    if project_type == "public_welfare":
        if stage in {"灵感捕捉", "问题定义"}:
            return [
                "先把最先受益的人群、最先合作的支持方和最真实的服务场景说清楚。",
                "再把服务对象当前遇到的问题讲具体，说明为什么值得被帮助。",
                "最后补一条可执行的服务动作，不要一开始写成大而全平台。",
            ]
        if stage == "方案细化":
            return [
                "把服务流程拆成 3-4 个关键环节，说明每一步由谁完成。",
                "补清合作方、志愿者或执行团队分别扮演什么角色。",
                "把一条最小试点路径写清楚，先不要扩写成长期战略。",
            ]
        if stage == "路径设计":
            return [
                "补清资源来源、预算安排和关键成本，不要只写“争取支持”。",
                "补 1-2 个可衡量的社会价值指标，说明如何记录和复盘。",
                "把服务对象、合作方和执行资源之间的闭环关系写成一张表。",
            ]
        return [
            "把已经确认的信息收成更完整章节，但仍保留待验证项。",
            "在合适位置补一张服务流程图或价值指标图的配图说明。",
            "最后核对还有哪些地方会被问到“资源如何持续”。",
        ]
    if stage in {"灵感捕捉", "问题定义"}:
        return [
            "先把谁最痛、谁使用、谁决策、谁付费放在同一条线上。",
            "再用一个真实场景说明问题为什么会高频发生。",
            "最后只保留一条最小付费闭环，不要一开始铺大市场。",
        ]
    if stage == "方案细化":
        return [
            "把产品/服务路径拆开，说明用户从进入到完成核心动作会经历什么。",
            "补清差异化点，解释为什么用户会从现有替代方案切过来。",
            "收一版最小交付方案，不急着把所有功能一次写满。",
        ]
    if stage == "路径设计":
        return [
            "补清第一次成交怎么发生、为什么会复购，以及谁负责成交。",
            "补单价、成本、毛利和回本周期四个关键数字。",
            "把渠道、成交和财务关系写成一张最小闭环表。",
        ]
    return [
        "把已经确认的信息收成更完整章节，但仍保留待验证项。",
        "在合适位置补一张用户旅程图或财务测算图的配图说明。",
        "最后核对还有哪些地方会被追问到“这条闭环真的能跑通吗”。",
    ]


def _build_bp_copilot_markdown(state: Dict[str, Any]) -> str:
    project_type = _normalize_bp_copilot_project_type(state.get("project_type", ""))
    type_label = _bp_copilot_project_type_label(project_type) or "待确认"
    current_stage = _normalize_bp_copilot_stage(state.get("current_stage", ""), project_type)
    project_name = str(state.get("project_name", "") or "").strip() or "待命名项目"
    idea_seed = re.sub(r"\s+", " ", str(state.get("idea_seed", "") or "")).strip()
    elevator_pitch = str(state.get("elevator_pitch", "") or "").strip() or "待验证：请先用一句话定义项目，讲清楚为谁在什么场景下解决什么问题。"
    target_users = str(state.get("target_users", "") or "").strip() or "待验证：请拆清最先受益的人、最先决策的人，以及最先愿意支持或付费的人。"
    core_pain = str(state.get("core_pain", "") or "").strip() or "待验证：请补一个高频发生的真实场景，并说明它为什么值得现在解决。"
    solution = str(state.get("solution", "") or "").strip() or "待验证：请先说明最小可交付产品/服务，不要一开始就写成大而全平台。"
    business_model = str(state.get("business_model", "") or "").strip() or (
        "待验证：请先说明服务如何交付、谁参与协同、资源如何持续流入。"
        if project_type == "public_welfare"
        else "待验证：请先说明谁付费、如何成交、为什么会持续购买。"
    )
    competition = str(state.get("competition", "") or "").strip() or "待验证：请补现有替代方案、合作方或既有服务路径，以及你的差异点。"
    financial_plan = str(state.get("financial_plan", "") or "").strip() or (
        "待验证：请至少补资源来源、预算安排、关键成本和社会价值指标。"
        if project_type == "public_welfare"
        else "待验证：请至少补单价、成本、毛利和回本周期四个关键数字。"
    )
    milestones = str(state.get("milestones", "") or "").strip() or "待验证：请补本周、30 天、90 天三个节点。"
    risks = str(state.get("risks", "") or "").strip() or "待验证：请补最容易被追问穿的风险、假设和证据缺口。"
    next_actions = _normalize_bp_copilot_actions(state.get("next_actions", []), limit=3) or _build_bp_copilot_default_actions(state)
    if project_type == "public_welfare":
        finance_table = "\n".join(
            [
                "| 资源来源 | 关键支持方 | 核心假设 | 当前状态 |",
                "| --- | --- | --- | --- |",
                f"| {_bp_copilot_safe_cell(financial_plan, '资源与预算待补', 22)} | {_bp_copilot_safe_cell(target_users, '学校/公益机构/合作方待补', 20)} | {_bp_copilot_safe_cell(business_model, '服务机制待验证', 22)} | {'待验证' if _bp_copilot_pending(financial_plan) else '已形成初步闭环'} |",
            ]
        )
    else:
        finance_table = "\n".join(
            [
                "| 收入来源 | 目标付费方 | 核心假设 | 当前状态 |",
                "| --- | --- | --- | --- |",
                f"| {_bp_copilot_safe_cell(financial_plan, '收入与定价待补', 22)} | {_bp_copilot_safe_cell(target_users, '付费方待补', 20)} | {_bp_copilot_safe_cell(business_model, '成交路径待验证', 22)} | {'待验证' if _bp_copilot_pending(financial_plan) else '已形成初步闭环'} |",
            ]
        )
    milestone_table = "\n".join(
        [
            "| 时间节点 | 关键动作 | 当前判断 |",
            "| --- | --- | --- |",
            f"| 本周 | {_bp_copilot_safe_cell(state.get('idea_seed', '') or state.get('solution', ''), '补场景与最小方案', 28)} | {'待确认切口' if _bp_copilot_pending(state.get('idea_seed', '')) else '已明确起点'} |",
            f"| 30 天 | {_bp_copilot_safe_cell(milestones, '完成小范围验证', 28)} | {'待补计划' if _bp_copilot_pending(milestones) else '已有推进安排'} |",
            f"| 90 天 | {_bp_copilot_safe_cell(state.get('business_model', '') or state.get('financial_plan', ''), '形成闭环方案', 28)} | {'待补闭环' if (_bp_copilot_pending(state.get('business_model', '')) or _bp_copilot_pending(state.get('financial_plan', ''))) else '可进入成稿'} |",
        ]
    )
    business_title = "公益路径与服务机制" if project_type == "public_welfare" else "商业模式"
    finance_title = "资源筹措与社会价值闭环" if project_type == "public_welfare" else "财务思路"
    return (
        f"# {project_name}\n\n"
        f"> 当前阶段：{current_stage} · 项目类型：{type_label}\n"
        f"> {'灵感起点引用：' + idea_seed if idea_seed else '待补：请先写一句你最想解决的真实场景、问题或观察。'}\n\n"
        f"## 项目摘要\n{elevator_pitch}\n\n"
        f"## 问题与机会\n{core_pain}\n\n"
        f"## 目标用户与关键场景\n{target_users}\n\n"
        f"## 解决方案\n{solution}\n"
        f"> 配图建议：这里适合放 1 张用户旅程图、服务流程图或产品界面草图，说明用户从进入到完成核心动作的路径。\n\n"
        f"## {business_title}\n{business_model}\n\n"
        f"## 竞争与协同\n{competition}\n\n"
        f"## {finance_title}\n{financial_plan}\n\n"
        f"{finance_table}\n"
        f"> 配图建议：这里适合放 1 张测算表、资源流转图或社会价值指标看板，帮助评委快速看到闭环关系。\n\n"
        f"## 实施计划\n{milestones}\n\n"
        f"{milestone_table}\n\n"
        f"## 风险与待验证问题\n{risks}\n\n"
        f"## 当前待补清单\n" + "\n".join([f"{idx}. {item}" for idx, item in enumerate(next_actions, start=1)])
    ).strip()


def _bp_copilot_markdown_needs_refresh(value: Any) -> bool:
    text_value = str(value or "").strip()
    if not text_value:
        return True
    has_mermaid = "```mermaid" in text_value.lower()
    if len(text_value) < 260 and not has_mermaid:
        return True
    if "配图建议" not in text_value and not has_mermaid:
        return True
    return "| --- |" not in text_value and not has_mermaid


def _bp_copilot_wants_mermaid(question: Any) -> bool:
    value = str(question or "").strip().lower()
    if not value:
        return False
    return any(token in value for token in [
        "mermaid", "流程图", "结构图", "甘特图", "时序图", "状态图", "graph td", "flowchart", "journey", "gantt",
    ])


def _bp_copilot_mermaid_safe_label(value: Any, fallback: str) -> str:
    text_value = re.sub(r"[`\"'#\[\]\(\)\{\}\|<>]", " ", str(value or "")).strip()
    text_value = re.sub(r"\s+", " ", text_value).strip()
    return _short_text(text_value, 18) or fallback


def _bp_copilot_build_mermaid_block(state: Dict[str, Any], question: Any) -> str:
    project_type = _normalize_bp_copilot_project_type(state.get("project_type", ""))
    project_name = _bp_copilot_mermaid_safe_label(state.get("project_name", ""), "待命名项目")
    target_users = _bp_copilot_mermaid_safe_label(state.get("target_users", ""), "目标对象")
    solution = _bp_copilot_mermaid_safe_label(state.get("solution", ""), "最小方案")
    business_model = _bp_copilot_mermaid_safe_label(state.get("business_model", ""), "闭环机制")
    financial_plan = _bp_copilot_mermaid_safe_label(state.get("financial_plan", ""), "资源/收入安排")
    milestones = _bp_copilot_mermaid_safe_label(state.get("milestones", ""), "试点推进")
    question_text = str(question or "").strip().lower()
    wants_gantt = any(token in question_text for token in ["甘特", "gantt", "时间", "排期", "里程碑", "实施计划"])

    if wants_gantt:
        return (
            "### Mermaid 图示\n"
            "```mermaid\n"
            "gantt\n"
            f"    title {project_name} 实施计划\n"
            "    dateFormat  YYYY-MM-DD\n"
            "    axisFormat  %m/%d\n"
            "    section 当前阶段\n"
            "    场景与对象确认 :a1, 2026-04-24, 7d\n"
            "    section 试点推进\n"
            f"    MVP/服务试点（{milestones}） :a2, after a1, 21d\n"
            "    section 闭环验证\n"
            f"    机制/测算校准（{financial_plan}） :a3, after a2, 21d\n"
            "```\n"
        ).strip()

    if project_type == "public_welfare":
        return (
            "### Mermaid 图示\n"
            "```mermaid\n"
            "graph TD\n"
            f"    A[{target_users}] --> B[需求识别]\n"
            f"    B --> C[{solution}]\n"
            f"    C --> D[{business_model}]\n"
            f"    D --> E[{financial_plan}]\n"
            "    E --> F[效果回访]\n"
            "    F --> G[持续服务机制]\n"
            "```\n"
        ).strip()

    return (
        "### Mermaid 图示\n"
        "```mermaid\n"
        "graph TD\n"
        f"    A[{target_users}] --> B[渠道触达]\n"
        f"    B --> C[{solution}]\n"
        f"    C --> D[{business_model}]\n"
        f"    D --> E[{financial_plan}]\n"
        "    E --> F[复购/转介绍]\n"
        "    F --> G[收入闭环]\n"
        "```\n"
    ).strip()


def _bp_copilot_merge_mermaid_into_markdown(markdown: Any, state: Dict[str, Any], question: Any) -> str:
    text_value = str(markdown or "").strip()
    if not text_value or not _bp_copilot_wants_mermaid(question):
        return text_value
    if "```mermaid" in text_value.lower():
        if "配图建议" not in text_value:
            return (
                f"{text_value}\n\n"
                "> 配图建议：除上面的 Mermaid 图外，这一节仍建议补 1 张真实界面、测算表或服务流程配图，方便评委快速理解。"
            ).strip()
        return text_value

    mermaid_block = _bp_copilot_build_mermaid_block(state, question)
    question_text = str(question or "").strip().lower()
    if any(token in question_text for token in ["甘特", "gantt", "时间", "排期", "里程碑", "实施计划"]):
        marker = "## 风险与待验证问题"
        if marker in text_value:
            merged = text_value.replace(marker, f"{mermaid_block}\n\n{marker}", 1)
        else:
            merged = f"{text_value}\n\n{mermaid_block}".strip()
    else:
        marker = "## 竞争与协同"
        if marker in text_value:
            merged = text_value.replace(marker, f"{mermaid_block}\n\n{marker}", 1)
        else:
            merged = f"{text_value}\n\n{mermaid_block}".strip()
    if "配图建议" not in merged:
        merged = (
            f"{merged}\n\n"
            "> 配图建议：除上面的 Mermaid 图外，这一节仍建议补 1 张真实界面、测算表或服务流程配图，方便评委快速理解。"
        ).strip()
    return merged


def _bp_copilot_finalize_markdown(state: Dict[str, Any], draft_markdown: Any, question: Any) -> str:
    markdown = str(draft_markdown or "").strip()
    if _bp_copilot_markdown_needs_refresh(markdown):
        markdown = _build_bp_copilot_markdown(state)
    markdown = _bp_copilot_merge_mermaid_into_markdown(markdown, state, question)
    return markdown.strip()


def _bp_copilot_ready_section_count(state: Dict[str, Any]) -> int:
    fields = [
        state.get("elevator_pitch", ""),
        state.get("core_pain", ""),
        state.get("solution", ""),
        state.get("target_users", ""),
        state.get("business_model", ""),
        state.get("competition", ""),
        state.get("financial_plan", ""),
        state.get("milestones", ""),
    ]
    return sum(1 for item in fields if _bp_copilot_ready(item))


def _bp_copilot_pending_count(state: Dict[str, Any]) -> int:
    rows = [
        state.get("elevator_pitch", ""),
        state.get("target_users", ""),
        state.get("core_pain", ""),
        state.get("solution", ""),
        state.get("business_model", ""),
        state.get("competition", ""),
        state.get("financial_plan", ""),
        state.get("milestones", ""),
        state.get("risks", ""),
        *(_normalize_bp_copilot_actions(state.get("next_actions", []), limit=5)),
    ]
    return sum(1 for item in rows if _bp_copilot_pending(item))


def _infer_bp_copilot_stage_from_state(state: Dict[str, Any]) -> str:
    project_type = _normalize_bp_copilot_project_type(state.get("project_type", ""))
    if not project_type:
        return "项目类型确认"
    ready_core = sum(
        1
        for item in [
            state.get("elevator_pitch", ""),
            state.get("target_users", ""),
            state.get("core_pain", ""),
        ]
        if _bp_copilot_ready(item)
    )
    if not str(state.get("idea_seed", "") or "").strip() and ready_core == 0:
        return "灵感捕捉"
    if ready_core < 3 or not _bp_copilot_ready(state.get("solution", "")):
        return "问题定义"
    if sum(1 for item in [state.get("solution", ""), state.get("business_model", ""), state.get("competition", "")] if _bp_copilot_ready(item)) < 3:
        return "方案细化"
    if sum(1 for item in [state.get("business_model", ""), state.get("financial_plan", ""), state.get("milestones", "")] if _bp_copilot_ready(item)) < 3:
        return "路径设计"
    ready_sections = _bp_copilot_ready_section_count(state)
    pending_count = _bp_copilot_pending_count(state)
    if ready_sections >= 7 and pending_count <= 1:
        return "待提交"
    return "章节成稿"


def _stabilize_bp_copilot_stage(previous_state: Dict[str, Any], next_state: Dict[str, Any], requested_stage: Any) -> tuple[str, int, str]:
    project_type = _normalize_bp_copilot_project_type(next_state.get("project_type", ""))
    if not project_type:
        return "项目类型确认", 0, "请先确认项目类型，后续才会进入灵感捕捉与细化阶段。"
    previous_stage = _normalize_bp_copilot_stage(previous_state.get("current_stage", ""), project_type)
    if previous_stage == "项目类型确认":
        previous_stage = "灵感捕捉"
    requested = _normalize_bp_copilot_stage(requested_stage, project_type)
    inferred = _infer_bp_copilot_stage_from_state(next_state)
    previous_idx = _BP_COPILOT_STAGE_INDEX.get(previous_stage, 1)
    requested_idx = _BP_COPILOT_STAGE_INDEX.get(requested, previous_idx)
    inferred_idx = _BP_COPILOT_STAGE_INDEX.get(inferred, previous_idx)
    requested_idx = min(requested_idx, inferred_idx)
    turns_in_stage = max(0, int(previous_state.get("stage_turns_in_stage", 0) or 0))
    if requested_idx > previous_idx:
        if turns_in_stage < 2:
            return (
                previous_stage,
                turns_in_stage + 1,
                f"当前阶段已累计 {turns_in_stage + 1} 轮。为了避免推进过快，先继续停留在「{previous_stage}」，把关键问题说透。",
            )
        final_idx = min(previous_idx + 1, requested_idx)
        final_stage = _BP_COPILOT_STAGES[final_idx]
        return (
            final_stage,
            0,
            f"当前阶段信息量已经足够，这轮允许从「{previous_stage}」推进到「{final_stage}」，但只前进一步。",
        )
    final_stage = _BP_COPILOT_STAGES[requested_idx]
    next_turns = turns_in_stage + 1 if final_stage == previous_stage else 0
    return final_stage, next_turns, f"当前继续围绕「{final_stage}」补信息，同一阶段通常会连续 2-3 轮。"


def _align_bp_copilot_answer_stage(answer: str, final_stage: str) -> str:
    body = str(answer or "").strip()
    if not body:
        return body
    replacements = [
        (r"这让我们从[“\"']?[^”\"'\n]{1,12}[”\"']?阶段进入[了到]?[“\"']?[^”\"'\n]{1,12}[”\"']?阶段", f"这轮我们先继续围绕“{final_stage}”阶段推进，把当前问题说透。"),
        (r"这意味着我们从[“\"']?[^”\"'\n]{1,12}[”\"']?阶段进入[了到]?[“\"']?[^”\"'\n]{1,12}[”\"']?阶段", f"这轮我们先继续围绕“{final_stage}”阶段推进，把当前问题说透。"),
        (r"现在已经进入[了到]?[“\"']?[^”\"'\n]{1,12}[”\"']?阶段", f"现在先按“{final_stage}”阶段继续推进"),
        (r"下一步进入[“\"']?[^”\"'\n]{1,12}[”\"']?阶段", f"下一步仍先围绕“{final_stage}”阶段补关键信息"),
    ]
    for pattern, replacement in replacements:
        body = re.sub(pattern, replacement, body)
    return body


def _build_bp_copilot_trace_payload(question: str, state: Dict[str, Any], stage_gate: str = "") -> Dict[str, Any]:
    payload_state = state if isinstance(state, dict) else {}
    project_type = _normalize_bp_copilot_project_type(payload_state.get("project_type", ""))
    current_stage = _normalize_bp_copilot_stage(payload_state.get("current_stage", ""), project_type)
    composed_query = " ".join(
        [
            str(question or "").strip(),
            str(payload_state.get("project_name", "") or "").strip(),
            str(payload_state.get("idea_seed", "") or "").strip(),
            str(payload_state.get("elevator_pitch", "") or "").strip(),
            str(payload_state.get("core_pain", "") or "").strip(),
            str(payload_state.get("solution", "") or "").strip(),
        ]
    ).strip()
    try:
        kg_hits_raw = search_kg_semantic(
            composed_query or str(question or "").strip() or str(payload_state.get("idea_seed", "") or "").strip(),
            track="所有赛道",
            top_k=6,
            allowed_types=["case", "method", "concept"],
        )
    except Exception:
        kg_hits_raw = []
    kg_hits: List[Dict[str, Any]] = []
    similar_cases: List[Dict[str, Any]] = []
    query_terms: List[str] = []
    for item in kg_hits_raw if isinstance(kg_hits_raw, list) else []:
        if not isinstance(item, dict):
            continue
        matched_terms = [str(term).strip() for term in item.get("matched_terms", []) if str(term).strip()][:4]
        for term in matched_terms:
            if term and term not in query_terms:
                query_terms.append(term)
        relation_paths = item.get("relation_paths", []) if isinstance(item.get("relation_paths", []), list) else []
        kg_hits.append(
            {
                "name": str(item.get("name", "")).strip(),
                "type": str(item.get("type", "")).strip(),
                "summary": _short_text(str(item.get("summary", "") or "").strip(), 180),
                "matched_terms": matched_terms,
                "mapping_origin": str(item.get("mapping_origin", "")).strip(),
                "source_file": str(item.get("source_file", "")).strip(),
                "relation_paths": [
                    {
                        "summary": str(path.get("summary", "")).strip(),
                        "relation_type": str(path.get("relation_type", "")).strip(),
                        "target": str(path.get("target", "")).strip(),
                    }
                    for path in relation_paths[:2]
                    if isinstance(path, dict)
                ],
            }
        )
        if str(item.get("type", "")).strip().lower() != "case" or len(similar_cases) >= 3:
            continue
        title = _extract_learning_case_title_from_hit(item)
        summary = _clean_learning_local_case_summary(question, str(item.get("summary", "")).strip())
        relation_summary = "；".join(
            [
                str(path.get("summary", "") or path.get("relation_type", "")).strip()
                for path in relation_paths[:2]
                if isinstance(path, dict) and str(path.get("summary", "") or path.get("relation_type", "")).strip()
            ]
        )
        if not title:
            continue
        similar_cases.append(
            {
                "title": title,
                "summary": summary,
                "relation_summary": relation_summary,
                "matched_terms": matched_terms,
                "material_label": "商业计划书" if str(item.get("source_file", "")).replace("\\", "/").lower().endswith("business_plan.txt") else "",
            }
        )
    return {
        "current_stage": current_stage,
        "project_type": project_type,
        "project_type_label": _bp_copilot_project_type_label(project_type),
        "stage_focus": _bp_copilot_stage_focus(current_stage, project_type),
        "stage_gate": stage_gate,
        "similar_cases": similar_cases,
        "kg_hits": kg_hits[:4],
        "query_terms": query_terms[:6],
    }


def _normalize_bp_copilot_state(raw: Dict[str, Any]) -> Dict[str, Any]:
    state = raw if isinstance(raw, dict) else {}
    normalized = {
        "project_type": _normalize_bp_copilot_project_type(state.get("project_type", "")),
        "project_name": str(state.get("project_name", "") or "").strip(),
        "idea_seed": str(state.get("idea_seed", "") or "").strip(),
        "elevator_pitch": str(state.get("elevator_pitch", "") or "").strip(),
        "target_users": str(state.get("target_users", "") or "").strip(),
        "core_pain": str(state.get("core_pain", "") or "").strip(),
        "solution": str(state.get("solution", "") or "").strip(),
        "business_model": str(state.get("business_model", "") or "").strip(),
        "competition": str(state.get("competition", "") or "").strip(),
        "financial_plan": str(state.get("financial_plan", "") or "").strip(),
        "milestones": str(state.get("milestones", "") or "").strip(),
        "risks": str(state.get("risks", "") or "").strip(),
        "current_stage": _normalize_bp_copilot_stage(state.get("current_stage", ""), state.get("project_type", "")),
        "stage_turns_in_stage": max(0, int(state.get("stage_turns_in_stage", 0) or 0)),
        "next_actions": _normalize_bp_copilot_actions(state.get("next_actions", [])),
        "draft_markdown": str(state.get("draft_markdown", "") or "").strip(),
    }
    if not str(state.get("current_stage", "") or "").strip():
        normalized["current_stage"] = _infer_bp_copilot_stage_from_state(normalized)
    if not normalized["next_actions"]:
        normalized["next_actions"] = _build_bp_copilot_default_actions(normalized)
    if _bp_copilot_markdown_needs_refresh(normalized["draft_markdown"]):
        normalized["draft_markdown"] = _build_bp_copilot_markdown(normalized)
    return normalized


def _build_bp_copilot_fallback(question: str, current_state: Dict[str, Any]) -> Dict[str, Any]:
    state = _normalize_bp_copilot_state(current_state)
    if not state.get("idea_seed"):
        state["idea_seed"] = str(question or "").strip()
    if not state.get("project_name"):
        seed = str(state.get("idea_seed", "") or "").strip()
        state["project_name"] = _short_text(seed.replace("我想做", "").replace("请帮我", "").strip(), 16) or "待命名项目"
    project_type = _normalize_bp_copilot_project_type(state.get("project_type", ""))
    if not state.get("elevator_pitch"):
        state["elevator_pitch"] = "待验证：请先把项目收成一句话，格式为“为谁，在什么场景下，解决什么问题”。"
    if not state.get("target_users"):
        state["target_users"] = "待验证：最先受益者、最先决策者、最先付费者/支持者是否是同一类人。"
    if not state.get("core_pain"):
        state["core_pain"] = "待验证：请补 1 个高频场景、1 类典型用户/服务对象、1 条真实痛点。"
    if not state.get("solution"):
        state["solution"] = "待验证：当前先别写大而全方案，先说明最小可交付产品或服务。"
    if not state.get("business_model"):
        state["business_model"] = (
            "待验证：先写清服务如何交付、谁参与协同、资源为什么会持续流入。"
            if project_type == "public_welfare"
            else "待验证：先写清谁付费、按次收费还是订阅收费、第一次成交怎么发生。"
        )
    if not state.get("competition"):
        state["competition"] = "待验证：至少补 2 个替代方案或既有路径，说明你为什么不是简单替代品。"
    if not state.get("financial_plan"):
        state["financial_plan"] = (
            "待验证：至少补资源来源、预算安排、关键成本和社会价值指标。"
            if project_type == "public_welfare"
            else "待验证：至少补单价、成本、毛利、回本周期 4 个数字。"
        )
    if not state.get("milestones"):
        state["milestones"] = "待验证：先列出本周、30 天、90 天三个节点。"
    if not state.get("risks"):
        state["risks"] = "当前最大风险通常在于需求真实性、闭环路径和证据不足。"
    state["current_stage"] = _infer_bp_copilot_stage_from_state(state)
    state["next_actions"] = _build_bp_copilot_default_actions(state)
    state["stage_turns_in_stage"] = max(0, int(state.get("stage_turns_in_stage", 0) or 0))
    state["draft_markdown"] = _bp_copilot_finalize_markdown(state, state.get("draft_markdown", ""), question)
    trace_payload = _build_bp_copilot_trace_payload(
        question,
        state,
        stage_gate="当前连接不稳定，阶段先按已有草稿保留；你重发上一句后我会继续沿当前阶段接着写。",
    )
    retry_answer = (
        "当前连接有点不稳定，但右侧草稿骨架已经保留。"
        "\n\n请再发送一遍你刚才的回答，我会沿着当前阶段继续写。"
    )
    if _bp_copilot_wants_mermaid(question):
        retry_answer = (
            "当前连接有点不稳定，但右侧草稿骨架已经保留，并已按你的要求补进一版 Mermaid 图。"
            "\n\n请再发送一遍你刚才的回答，我会沿着当前阶段继续写。"
        )
    if not project_type:
        retry_answer = "请先在右侧选择“商业性项目”或“公益性项目”，再发一句你的想法起点，我会继续共创。"
    return {
        "answer": retry_answer,
        "state": state,
        "trace_payload": trace_payload,
        "llm_status": {
            "configured": False,
            "attempted": False,
            "used": False,
            "source": "bp_copilot_fallback",
            "model": "",
            "reason": "not_configured",
            "error": "DEEPSEEK_API_KEY未配置或未返回有效JSON",
        },
    }


def _classify_bp_copilot_llm_error(error: Any) -> str:
    value = str(error or "").strip().lower()
    if not value:
        return ""
    if "timeout=" in value or "timed out" in value or "read timed out" in value:
        return "timeout"
    if "json" in value:
        return "invalid_json"
    return "upstream_error"


def _bp_markdown_split_table_cells(line: str) -> List[str]:
    raw = str(line or "").strip()
    if raw.startswith("|"):
        raw = raw[1:]
    if raw.endswith("|"):
        raw = raw[:-1]
    return [cell.strip() for cell in raw.split("|")]


def _bp_markdown_is_table_separator(line: str) -> bool:
    cells = _bp_markdown_split_table_cells(line)
    return bool(cells) and all(re.fullmatch(r":?-{3,}:?", cell or "") for cell in cells)


def _bp_markdown_is_table_row(line: str) -> bool:
    raw = str(line or "").strip()
    if "|" not in raw:
        return False
    cells = _bp_markdown_split_table_cells(raw)
    return len(cells) >= 2 and any(cell for cell in cells)


def _bp_markdown_inline_text(value: Any) -> str:
    text_value = str(value or "")
    text_value = re.sub(r"`([^`]+)`", r"\1", text_value)
    text_value = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r"\1", text_value)
    text_value = re.sub(r"!\[([^\]]*)\]\(([^)]+)\)", r"\1", text_value)
    text_value = re.sub(r"[*_~#]+", "", text_value)
    text_value = re.sub(r"\s+", " ", text_value)
    return text_value.strip()


def _append_bp_markdown_to_doc(document: Document, markdown_text: str) -> None:
    lines = str(markdown_text or "").replace("\r\n", "\n").replace("\r", "\n").split("\n")
    paragraph_buffer: List[str] = []

    def _flush_paragraph() -> None:
        if not paragraph_buffer:
            return
        text_value = " ".join(item for item in paragraph_buffer if item).strip()
        paragraph_buffer.clear()
        if text_value:
            document.add_paragraph(text_value)

    index = 0
    while index < len(lines):
        raw_line = lines[index].rstrip()
        trimmed = raw_line.strip()
        if not trimmed:
            _flush_paragraph()
            index += 1
            continue
        if trimmed.startswith("```"):
            _flush_paragraph()
            code_lines: List[str] = []
            index += 1
            while index < len(lines):
                next_line = lines[index]
                if next_line.strip().startswith("```"):
                    break
                code_lines.append(next_line.rstrip())
                index += 1
            document.add_paragraph("\n".join(code_lines).strip() or "代码块")
            index += 1
            continue
        if _bp_markdown_is_table_row(trimmed) and index + 1 < len(lines) and _bp_markdown_is_table_separator(lines[index + 1]):
            _flush_paragraph()
            header = _bp_markdown_split_table_cells(trimmed)
            body_rows: List[List[str]] = []
            index += 2
            while index < len(lines):
                next_line = str(lines[index] or "").strip()
                if not next_line or not _bp_markdown_is_table_row(next_line) or _bp_markdown_is_table_separator(next_line):
                    break
                body_rows.append(_bp_markdown_split_table_cells(next_line))
                index += 1
            if body_rows:
                table = document.add_table(rows=1, cols=len(header))
                table.style = "Table Grid"
                for col, cell in enumerate(header):
                    table.rows[0].cells[col].text = _bp_markdown_inline_text(cell)
                for row in body_rows:
                    cells = table.add_row().cells
                    for col in range(len(header)):
                        cells[col].text = _bp_markdown_inline_text(row[col] if col < len(row) else "")
            continue
        heading_match = re.match(r"^(#{1,6})\s+(.+)$", trimmed)
        if heading_match:
            _flush_paragraph()
            level = min(len(heading_match.group(1)), 4)
            document.add_heading(_bp_markdown_inline_text(heading_match.group(2)), level=level)
            index += 1
            continue
        if re.match(r"^\d+\.\s+", trimmed):
            _flush_paragraph()
            document.add_paragraph(_bp_markdown_inline_text(re.sub(r"^\d+\.\s+", "", trimmed)), style="List Number")
            index += 1
            continue
        if re.match(r"^[-*]\s+", trimmed):
            _flush_paragraph()
            document.add_paragraph(_bp_markdown_inline_text(re.sub(r"^[-*]\s+", "", trimmed)), style="List Bullet")
            index += 1
            continue
        if re.match(r"^>\s+", trimmed):
            _flush_paragraph()
            quote_text = _bp_markdown_inline_text(re.sub(r"^>\s+", "", trimmed))
            paragraph = document.add_paragraph()
            paragraph.add_run(quote_text)
            index += 1
            continue
        paragraph_buffer.append(_bp_markdown_inline_text(trimmed))
        index += 1
    _flush_paragraph()


def _build_bp_copilot_docx_bytes(state: Dict[str, Any]) -> Tuple[bytes, Dict[str, Any]]:
    normalized = _normalize_bp_copilot_state(state)
    markdown = str(normalized.get("draft_markdown", "") or "").strip() or _build_bp_copilot_markdown(normalized)
    project_name = str(normalized.get("project_name", "") or "").strip() or "BP初稿"
    project_type_label = _bp_copilot_project_type_label(normalized.get("project_type", "")) or "待确认"
    stage_label = _normalize_bp_copilot_stage(normalized.get("current_stage", ""), normalized.get("project_type", ""))

    document = Document()
    document.core_properties.title = f"{project_name} BP初稿"
    document.add_heading(f"{project_name} BP初稿", level=0)
    document.add_paragraph(
        f"项目类型：{project_type_label} | 当前阶段：{stage_label} | 导出时间：{datetime.now(CN_TZ).strftime('%Y-%m-%d %H:%M')}"
    )
    _append_bp_markdown_to_doc(document, markdown)

    buffer = BytesIO()
    document.save(buffer)
    return buffer.getvalue(), normalized


@app.post("/finance_analysis", summary="财务关系分析")
def finance_analysis(payload: FinanceAnalysisRequest = Body(...)):
    project_id = payload.project_id.strip()
    if not project_id:
        return err(400, "项目ID不能为空")
    submissions = load_submissions()
    record = get_target_record(submissions, project_id, payload.version)
    if record is None:
        return err(400, "项目 ID 不存在，请检查")
    output = record.get("system_output") or {}
    artifact_info = record.get("artifact_info") or {}
    artifact_text = _resolve_artifact_text_for_finance(record)
    project_name = str(artifact_info.get("project_name") or "当前项目").strip() or "当前项目"
    cached = output.get("finance_analysis") if isinstance(output, dict) else {}
    if _is_finance_payload_ready(cached):
        return ok(
            {
                "project_id": project_id,
                "version": int(artifact_info.get("version", 0) or 0),
                **dict(cached),
            }
        )

    question = f"请对《{project_name}》当前BP进行全面的财务关系分析，从商业模式与市场自洽性、市场规模推导验证、成本结构诊断、财务健康三检四个维度给出诊断结果。"
    result = _build_finance_analysis_payload(
        question=question,
        output=output if isinstance(output, dict) else {},
        artifact_text=artifact_text,
        project_name=project_name,
        project_type=str(artifact_info.get("project_type", "")).strip(),
    )
    if not isinstance(record.get("system_output", {}), dict):
        record["system_output"] = {}
    record["system_output"]["finance_analysis"] = result
    save_submissions(submissions)
    return ok(
        {
            "project_id": project_id,
            "version": int(artifact_info.get("version", 0) or 0),
            **result,
        }
    )


@app.post("/generate_profit_plan", summary="生成盈利方案")
def generate_profit_plan(payload: ProfitPlanRequest = Body(...)):
    project_id = payload.project_id.strip()
    if not project_id:
        return err(400, "项目ID不能为空")
    submissions = load_submissions()
    record = get_target_record(submissions, project_id, payload.version)
    if record is None:
        return err(400, "项目 ID 不存在，请检查")
    if not isinstance(record.get("system_output"), dict):
        record["system_output"] = {}
    output = record["system_output"]
    artifact_info = record.get("artifact_info") or {}
    artifact_text = _resolve_artifact_text_for_finance(record)
    project_name = str(artifact_info.get("project_name") or "当前项目").strip() or "当前项目"
    version = int(artifact_info.get("version", 0) or 0)
    cached = _normalize_profit_plan_payload(output.get("profit_plan"))
    if _is_profit_plan_payload_ready(cached):
        if output.get("profit_plan") != cached:
            output["profit_plan"] = cached
            save_submissions(submissions)
        if not payload.force_regenerate:
            return ok(
                {
                    "project_id": project_id,
                    "version": version,
                    "cached": True,
                    "profit_plan": {
                        "revenue_sources": cached.get("revenue_sources", ""),
                        "cost_control": cached.get("cost_control", ""),
                        "profit_model": cached.get("profit_model", ""),
                        "implementation_steps": cached.get("implementation_steps", ""),
                    },
                    "raw_answer": cached.get("raw_answer", ""),
                    "llm_status": cached.get("llm_status") or {},
                    "generated_at": cached.get("generated_at", ""),
                }
            )

    finance_payload = output.get("finance_analysis") if isinstance(output, dict) else {}
    if not _is_finance_payload_ready(finance_payload):
        finance_payload = _build_finance_analysis_payload(
            question=f"请对《{project_name}》当前BP进行全面的财务关系分析，从商业模式与市场自洽性、市场规模推导验证、成本结构诊断、财务健康三检四个维度给出诊断结果。",
            output=output if isinstance(output, dict) else {},
            artifact_text=artifact_text,
            project_name=project_name,
            project_type=str(artifact_info.get("project_type", "")).strip(),
        )
        output["finance_analysis"] = finance_payload
        save_submissions(submissions)
    finance_answer = str((finance_payload or {}).get("raw_answer") or "").strip()

    question = f"基于《{project_name}》上述财务分析，请为该项目生成具体的盈利方案，包括收入来源、成本控制、盈利模式和实施步骤。"
    result = generate_profit_plan_reply(
        question,
        finance_answer,
        output,
        artifact_text,
        project_name,
        previous_answer=str(cached.get("raw_answer", "") or "").strip() if payload.force_regenerate else "",
        project_type=str(artifact_info.get("project_type", "")).strip(),
    )
    answer = str(result.get("answer") or "").strip()
    normalized_plan = _normalize_profit_plan_payload(
        {
            "raw_answer": answer,
            "llm_status": result.get("llm_status") or {},
            "generated_at": datetime.now(CN_TZ).strftime("%Y-%m-%d %H:%M:%S"),
        }
    )
    output["profit_plan"] = normalized_plan
    save_submissions(submissions)

    return ok(
        {
            "project_id": project_id,
            "version": version,
            "cached": False,
            "profit_plan": {
                "revenue_sources": normalized_plan.get("revenue_sources", ""),
                "cost_control": normalized_plan.get("cost_control", ""),
                "profit_model": normalized_plan.get("profit_model", ""),
                "implementation_steps": normalized_plan.get("implementation_steps", ""),
            },
            "raw_answer": normalized_plan.get("raw_answer", ""),
            "llm_status": normalized_plan.get("llm_status") or {},
            "generated_at": normalized_plan.get("generated_at", ""),
        }
    )


@app.post("/bp_copilot/export_word", summary="导出 BP 初稿 Word")
def export_bp_copilot_word(payload: BPCopilotExportRequest = Body(...)):
    draft_state = payload.draft_state if isinstance(payload.draft_state, dict) else {}
    normalized = _normalize_bp_copilot_state(draft_state)
    if not any(
        str(normalized.get(field, "") or "").strip()
        for field in [
            "project_name",
            "idea_seed",
            "elevator_pitch",
            "target_users",
            "core_pain",
            "solution",
            "business_model",
            "competition",
            "financial_plan",
            "milestones",
            "risks",
            "draft_markdown",
        ]
    ):
        return err(400, "当前还没有可导出的 BP 草稿")
    content, final_state = _build_bp_copilot_docx_bytes(normalized)
    project_name = str(final_state.get("project_name", "") or "").strip() or "BP初稿"
    filename = sanitize_filename(f"{project_name}_BP初稿.docx")
    return Response(
        content=content,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        headers={
            "Content-Disposition": f"attachment; filename*=UTF-8''{quote(filename)}",
            "Cache-Control": "no-store",
        },
    )


@app.post("/bp_copilot/ask", summary="AI共创BP")
def bp_copilot_ask(payload: BPCopilotRequest = Body(...)):
    question = str(payload.question or "").strip()
    if not question:
        return err(400, "问题不能为空")

    session_id = (payload.session_id or "").strip() or str(uuid1())
    client_history = [{"role": row.role, "content": row.content} for row in payload.history]
    current_state = _normalize_bp_copilot_state(payload.draft_state if isinstance(payload.draft_state, dict) else {})
    runtime = _llm_runtime_status(probe=False)
    configured = bool(runtime.get("configured"))
    model = str(runtime.get("model", "")).strip()
    history_preview = client_history[-8:] if isinstance(client_history, list) else []
    fallback = _build_bp_copilot_fallback(question, current_state)
    current_project_type_label = _bp_copilot_project_type_label(current_state.get("project_type", "")) or "待确认"
    current_stage_focus = _bp_copilot_stage_focus(str(current_state.get("current_stage", "") or "").strip(), current_state.get("project_type", ""))

    prompt = render_prompt(
        "bp_copilot_prompt.txt",
        current_project_type_label=current_project_type_label,
        current_stage_focus=current_stage_focus,
        stage_turns_in_stage=int(current_state.get("stage_turns_in_stage", 0) or 0),
        current_state_json=json.dumps(current_state, ensure_ascii=False),
        history_preview_json=json.dumps(history_preview, ensure_ascii=False),
        question=question,
    )

    parsed: Optional[Dict[str, Any]] = None
    llm_error = ""
    if configured:
        project_timeout = _env_int("PROJECT_COACH_TIMEOUT", 180, 20, 300)
        timeout = _env_int("BP_COPILOT_TIMEOUT", max(300, project_timeout), 30, 600)
        parsed, llm_error = deepseek_generate_json(prompt=prompt, timeout=timeout)

    if not isinstance(parsed, dict):
        answer = str((fallback.get("answer") or "")).strip()
        state = _normalize_bp_copilot_state((fallback.get("state") or {}) if isinstance(fallback.get("state"), dict) else {})
        trace_payload = dict((fallback.get("trace_payload") or {})) if isinstance(fallback.get("trace_payload"), dict) else {}
        llm_status = dict((fallback.get("llm_status") or {})) if isinstance(fallback.get("llm_status"), dict) else {}
        if configured:
            llm_status.update({
                "configured": configured,
                "attempted": True,
                "used": False,
                "source": "bp_copilot_fallback",
                "model": model,
                "reason": _classify_bp_copilot_llm_error(llm_error),
                "error": str(llm_error or "bp_copilot_generation_failed")[:240],
            })
    else:
        raw_state = dict(current_state)
        raw_state.update({
            "project_type": parsed.get("project_type", "") or current_state.get("project_type", ""),
            "current_stage": parsed.get("current_stage", ""),
            "project_name": parsed.get("project_name", ""),
            "idea_seed": parsed.get("idea_seed", "") or current_state.get("idea_seed", "") or question,
            "elevator_pitch": parsed.get("elevator_pitch", ""),
            "target_users": parsed.get("target_users", ""),
            "core_pain": parsed.get("core_pain", ""),
            "solution": parsed.get("solution", ""),
            "business_model": parsed.get("business_model", ""),
            "competition": parsed.get("competition", ""),
            "financial_plan": parsed.get("financial_plan", ""),
            "milestones": parsed.get("milestones", ""),
            "risks": parsed.get("risks", ""),
            "next_actions": parsed.get("next_actions", []),
            "draft_markdown": parsed.get("draft_markdown", ""),
            "stage_turns_in_stage": current_state.get("stage_turns_in_stage", 0),
        })
        normalized_state = _normalize_bp_copilot_state(raw_state)
        stabilized_stage, next_turns, stage_gate = _stabilize_bp_copilot_stage(current_state, normalized_state, parsed.get("current_stage", ""))
        normalized_state["current_stage"] = stabilized_stage
        normalized_state["stage_turns_in_stage"] = next_turns
        normalized_state["next_actions"] = _normalize_bp_copilot_actions(normalized_state.get("next_actions", [])) or _build_bp_copilot_default_actions(normalized_state)
        normalized_state["draft_markdown"] = _bp_copilot_finalize_markdown(normalized_state, normalized_state.get("draft_markdown", ""), question)
        state = _normalize_bp_copilot_state(normalized_state)
        state["current_stage"] = stabilized_stage
        state["stage_turns_in_stage"] = next_turns
        state["next_actions"] = _normalize_bp_copilot_actions(state.get("next_actions", [])) or _build_bp_copilot_default_actions(state)
        state["draft_markdown"] = _bp_copilot_finalize_markdown(state, state.get("draft_markdown", ""), question)
        answer = str(parsed.get("answer") or "").strip() or str((fallback.get("answer") or "")).strip()
        answer = _align_bp_copilot_answer_stage(answer, str(state.get("current_stage", "") or "").strip())
        trace_payload = _build_bp_copilot_trace_payload(question, state, stage_gate=stage_gate)
        llm_status = {
            "configured": configured,
            "attempted": True,
            "used": True,
            "source": "bp_copilot_llm",
            "model": model,
            "reason": "",
            "error": "",
        }

    updated_history = list(history_preview if history_preview else client_history)
    updated_history.extend([
        {"role": "user", "content": question},
        {"role": "assistant", "content": answer},
    ])
    updated_history = updated_history[-20:]

    student_id = str(payload.student_id or "").strip()
    if student_id:
        _record_learning_trajectory(
            student_id=student_id,
            student_name=str(payload.student_name or "").strip(),
            class_name=str(payload.class_name or "").strip(),
            project_id="",
            project_name=str(state.get("project_name", "") or "").strip(),
            version=0,
            source_agent="coach",
            workflow_mode="bp_copilot",
            workflow_label="撰写BP",
            node_label="AI 共创 BP",
            task_label="撰写BP",
            question=question,
            answer=answer,
            evidence=[*list(state.get("next_actions", [])[:3])],
            result_status="success",
            metadata={
                "stage": str(state.get("current_stage", "") or "").strip(),
                "project_type": _bp_copilot_project_type_label(state.get("project_type", "")),
            },
        )

    return ok({
        "session_id": session_id,
        "answer": answer,
        "history": updated_history,
        "draft_state": state,
        "trace_payload": trace_payload,
        "llm_status": llm_status,
    })


@app.post("/judge_agent/ask", summary="竞赛评委Agent问答")
def judge_agent_ask(payload: JudgeAgentRequest = Body(...)):
    project_id = payload.project_id.strip()
    if not project_id:
        return err(400, "项目ID不能为空")

    submissions = load_submissions()
    record = get_target_record(submissions, project_id, payload.version)
    if record is None:
        return err(400, "项目 ID 不存在，请检查")
    matched_rules = _match_intervention_rules(
        question=payload.question,
        record=record,
        student_id=str(record.get("student_info", {}).get("student_id", "")).strip(),
        project_id=project_id,
        source_agent="judge",
    )

    session_id = (payload.session_id or "").strip() or str(uuid1())
    client_history = [{"role": row.role, "content": row.content} for row in payload.history]
    session_history = _JUDGE_SESSIONS.get(session_id, [])
    history = client_history if client_history else session_history

    question = payload.question.strip()
    workflow_mode = str(payload.workflow_mode or "default").strip() or "default"
    artifact = record.get("artifact_info", {})
    boundary = _classify_boundary_input(question)
    if boundary.get("response_mode") == "boundary_guardrail":
        result = _build_boundary_response(
            question=question,
            session_id=session_id,
            history=history,
            max_turns=JUDGE_HISTORY_MAX_TURNS,
            boundary_type=str(boundary.get("boundary_type", "")).strip(),
            extra={
                "project_id": project_id,
                "version": int(artifact.get("version", 0) or 0),
                "intervention_rules": [],
            },
        )
        _JUDGE_SESSIONS[session_id] = result["history"]
        log_action("student", "judge_agent_boundary_guardrail", "success", f"{project_id}:{result.get('boundary_type', '')}:{question[:80]}")
        return ok(result)
    working_history = list(history)
    if question:
        working_history.append({"role": "user", "content": question})

    output = record.get("system_output", {})
    analysis_context = build_competition_judge_context(output)

    try:
        if workflow_mode != "default":
            judge_result = run_competition_judge_workflow_with_meta(
                artifact_content=str(artifact.get("file_content", "")).strip(),
                analysis_context=analysis_context,
                conversation_history=working_history[-24:],
                project_id=f"judge::{project_id}",
                user_question=question,
                workflow_mode=workflow_mode,
                track=str(artifact.get("track", payload.track or "所有赛道")).strip() or "所有赛道",
            )
        else:
            judge_result = run_competition_judge_with_meta(
                artifact_content=str(artifact.get("file_content", "")).strip(),
                analysis_context=analysis_context,
                conversation_history=working_history[-24:],
                project_id=f"judge::{project_id}",
                user_question=question,
                track=str(artifact.get("track", payload.track or "所有赛道")).strip() or "所有赛道",
            )
        answer = str(judge_result.get("answer", "")).strip()
        llm_status = judge_result.get("llm_status", {}) if isinstance(judge_result, dict) else {}
        trace_payload = judge_result.get("trace_payload", {}) if isinstance(judge_result, dict) else {}
    except Exception as exc:
        return err(500, f"生成评委提问失败: {str(exc)}")
    answer = _prepend_intervention_to_answer(answer, matched_rules)
    answer = append_ai_disclaimer(answer)

    updated = list(history)
    if question:
        updated.append({"role": "user", "content": question})
    updated.append({"role": "assistant", "content": answer})
    updated = updated[-JUDGE_HISTORY_MAX_TURNS:]
    _JUDGE_SESSIONS[session_id] = updated
    _record_learning_trajectory(
        student_id=str(record.get("student_info", {}).get("student_id", "")).strip(),
        student_name=str(record.get("student_info", {}).get("name", "")).strip(),
        class_name=str(record.get("student_info", {}).get("class", "")).strip(),
        project_id=project_id,
        project_name=str(artifact.get("project_name", "")).strip(),
        version=int(artifact.get("version", 0) or 0),
        source_agent="judge",
        workflow_mode=workflow_mode,
        workflow_label=payload.workflow_label,
        node_label=_workflow_label(workflow_mode, payload.workflow_label, "judge"),
        task_label="竞赛评委模拟",
        question=question,
        answer=answer,
        evidence=[
            *[
                f"{str(item.get('rule_id', '')).strip()} {str(item.get('name', '')).strip()}".strip()
                for item in (output.get("consistency_issues_top3", output.get("consistency_issues", [])) if isinstance(output.get("consistency_issues_top3", output.get("consistency_issues", [])), list) else [])[:2]
                if isinstance(item, dict)
            ],
            *[
                f"{str(item.get('name', '')).strip()} {float(item.get('score', 0.0) or 0.0):.2f}/10".strip()
                for item in (output.get("initial_score", {}).get("dimension_details", []) if isinstance(output.get("initial_score", {}).get("dimension_details", []), list) else [])[:2]
                if isinstance(item, dict)
            ],
        ],
        result_status="success",
        metadata={
            "history_turns": len(updated) // 2,
            "llm_used": bool((llm_status or {}).get("used", False)),
        },
    )

    log_action("student", "judge_agent_ask", "success", f"{project_id}:{question[:80]}")
    return ok(
        {
            "project_id": project_id,
            "version": int(artifact.get("version", 0) or 0),
            "answer": answer,
            "response_mode": "normal",
            "boundary_type": "",
            "intervention_rules": matched_rules,
            "session_id": session_id,
            "history": updated,
            "history_turns": len(updated) // 2,
            "llm_status": llm_status,
            "trace_payload": trace_payload if isinstance(trace_payload, dict) else {},
        }
    )


@app.post("/teacher_agent/ask", summary="教师端智能体问答")
def teacher_agent_ask(payload: TeacherAgentRequest = Body(...)):
    question = payload.question.strip()
    agent = _normalize_teacher_agent_name(payload.agent if payload.agent else "evaluator")
    base_forbidden = _check_role_or_forbidden(
        actor_role=payload.actor_role,
        allowed_roles=["teacher", "admin"],
        action="teacher.agent.ask",
    )
    if base_forbidden:
        return base_forbidden

    session_id = (payload.session_id or "").strip() or str(uuid1())
    client_history = [{"role": row.role, "content": row.content} for row in payload.history]
    session_history = _TEACHER_AGENT_SESSIONS.get(session_id, [])
    history = client_history if client_history else session_history
    boundary = _classify_boundary_input(question)
    if boundary.get("response_mode") == "boundary_guardrail":
        result = _build_boundary_response(
            question=question,
            session_id=session_id,
            history=history,
            max_turns=TEACHER_AGENT_HISTORY_MAX_TURNS,
            boundary_type=str(boundary.get("boundary_type", "")).strip(),
            extra={
                "agent": agent,
                "agent_title": "教师助手" if agent == "teacher_helper" else "评价专员",
                "project_id": "",
                "version": 0,
                "context": {},
            },
        )
        _TEACHER_AGENT_SESSIONS[session_id] = result["history"]
        log_action("teacher", "teacher_agent_boundary_guardrail", "success", f"{agent}:{result.get('boundary_type', '')}:{question[:80]}")
        return ok(result)

    all_submissions = load_submissions()
    scoped_submissions, forbidden, managed_classes = _filter_rows_by_actor_scope(
        all_submissions,
        actor_role=payload.actor_role,
        actor_user_id=payload.actor_user_id,
        action="teacher.agent.ask",
    )
    if forbidden:
        return forbidden
    submissions = scoped_submissions or []
    global_context = _build_teacher_global_context(submissions)
    context: Dict[str, Any] = {}
    project_id = ""
    version = 0
    if (payload.project_id or "").strip():
        project_id = payload.project_id.strip()
        record = get_target_record(submissions, project_id, payload.version)
        if record is None:
            return err(400, "项目 ID 不存在，或不在当前教师的班级权限范围内")
        artifact = record.get("artifact_info", {})
        context = _build_teacher_agent_context(record)
        version = int(artifact.get("version", 0) or 0)
    context = {**global_context, **context}
    context["managed_classes"] = managed_classes
    context["teacher_user_id"] = str(payload.actor_user_id or "").strip()
    if isinstance(payload.student_ability_profile, dict) and payload.student_ability_profile:
        context["student_ability_profile"] = payload.student_ability_profile

    try:
        teacher_result = _run_teacher_agent(
            agent=agent,
            question=question,
            context=context,
            history=history,
        )
        answer = str(teacher_result.get("answer", "")).strip()
        llm_status = teacher_result.get("llm_status", {}) if isinstance(teacher_result, dict) else {}
    except Exception as exc:
        return err(500, f"教师智能体生成失败: {str(exc)}")
    answer = append_ai_disclaimer(answer)

    updated = list(history)
    updated.append({"role": "user", "content": question})
    updated.append({"role": "assistant", "content": answer})
    updated = updated[-TEACHER_AGENT_HISTORY_MAX_TURNS:]
    _TEACHER_AGENT_SESSIONS[session_id] = updated
    log_action("teacher", "teacher_agent_ask", "success", f"{agent}:{project_id}:{question[:80]}")
    return ok(
        {
            "agent": agent,
            "agent_title": "教师助手" if agent == "teacher_helper" else "评价专员",
            "project_id": project_id,
            "version": version,
            "answer": answer,
            "response_mode": "normal",
            "boundary_type": "",
            "session_id": session_id,
            "history": updated,
            "history_turns": len(updated) // 2,
            "context": context,
            "llm_status": llm_status,
        }
    )


@app.get("/system/llm_status", summary="查看当前 LLM 配置与探测状态")
def system_llm_status(probe: bool = Query(default=False)):
    return ok(_llm_runtime_status(probe=probe))


@app.post("/maintenance/upgrade_submissions", summary="执行旧项目评分数据升级")
def maintenance_upgrade_submissions():
    submissions = load_submissions()
    before = _submission_upgrade_stats(submissions)
    changed = _ensure_rows_current_scoring(submissions)
    if changed:
        save_submissions(submissions)
    after = _submission_upgrade_stats(submissions)
    log_action("system", "upgrade_submissions", "success", json.dumps({"changed": changed, "after": after}, ensure_ascii=False))
    return ok({"changed": changed, "before": before, "after": after})


@app.post("/semantic_retrieval/preview", summary="预览 KG + 向量检索命中结果")
def semantic_retrieval_preview(payload: SemanticPreviewRequest = Body(...)):
    project_id = str(payload.project_id or "").strip()
    if not project_id:
        return err(400, "project_id不能为空")
    submissions = load_submissions()
    record = get_target_record(submissions, project_id, payload.version)
    if record is None:
        return err(400, "项目 ID 不存在，请检查")
    artifact = record.get("artifact_info", {})
    output = record.get("system_output", {})
    track = str(payload.track or artifact.get("track", "所有赛道")).strip() or "所有赛道"
    top_issues = output.get("consistency_issues_top3", output.get("consistency_issues", []))
    issue_rows = top_issues if isinstance(top_issues, list) else []
    dim_scores = output.get("initial_score", {}).get("dimension_scores", {}) if isinstance(output.get("initial_score", {}), dict) else {}
    weakest_dims = []
    if isinstance(dim_scores, dict):
        weakest_dims = [str(name).strip() for name, _value in sorted(dim_scores.items(), key=lambda item: float(item[1] or 0.0))[:3] if str(name).strip()]
    extra_terms: List[str] = []
    for item in issue_rows[:3]:
        if not isinstance(item, dict):
            continue
        for key in ("rule_id", "name", "description", "reason"):
            value = str(item.get(key, "")).strip()
            if value:
                extra_terms.append(value)
    extra_terms.extend(weakest_dims)
    composed_query = " ".join([payload.question] + extra_terms[:8]).strip()
    kg_hits = search_kg_semantic(
        composed_query,
        track=track,
        top_k=payload.top_k,
        allowed_types=["concept", "method", "case", "task", "rule"],
    )
    project_hits = search_project_semantic(
        str(artifact.get("file_content", "")).strip(),
        payload.question,
        extra_keywords=extra_terms,
        top_k=payload.top_k,
    )
    return ok(
        {
            "project_id": project_id,
            "version": int(artifact.get("version", 0) or 0),
            "track": track,
            "kg_hits": kg_hits,
            "project_hits": project_hits,
            "weakest_dimensions": weakest_dims,
            "top_issue_ids": [str(item.get("rule_id", "")).strip() for item in issue_rows[:3] if isinstance(item, dict)],
        }
    )


@app.get("/student_ability_profile", summary="查询学生能力五维画像")
def student_ability_profile(
    student_id: Optional[str] = Query(default=None),
    student_name: Optional[str] = Query(default=None),
):
    sid = str(student_id or "").strip()
    sname = str(student_name or "").strip()
    if not sid and not sname:
        return err(400, "请至少提供 student_id 或 student_name")
    submissions = load_submissions()
    matched: List[Dict[str, Any]] = []
    for row in submissions:
        student = row.get("student_info", {})
        current_id = str(student.get("student_id", "")).strip()
        current_name = str(student.get("name", "")).strip()
        if sid and current_id and current_id == sid:
            matched.append(row)
            continue
        if (not sid) and sname and current_name and (current_name == sname or sname in current_name):
            matched.append(row)
    if not matched:
        return err(404, "未找到对应学生记录")
    matched = sorted(
        matched,
        key=lambda item: (
            str(item.get("artifact_info", {}).get("submit_time", "")),
            int(item.get("artifact_info", {}).get("version", 0) or 0),
        ),
    )
    latest = matched[-1]
    profile = _compute_student_ability_profile(matched)
    project_type_mix = (
        profile.get("project_type_mix", {})
        if isinstance(profile, dict) and isinstance(profile.get("project_type_mix", {}), dict)
        else _merge_project_type_breakdown(_summarize_project_type_mix(matched), _build_project_type_breakdown(matched))
    )
    if isinstance(profile, dict):
        profile["project_type_mix"] = project_type_mix
    return ok(
        {
            "student_id": str(latest.get("student_info", {}).get("student_id", "")),
            "student_name": str(latest.get("student_info", {}).get("name", "")),
            "version_count": len(matched),
            "profile": profile,
            "project_type_mix": project_type_mix,
        }
    )


@app.get("/teacher/profile", summary="教师账号画像与班级范围")
def teacher_profile(
    actor_role: str = Query(default="teacher"),
    actor_user_id: str = Query(default="teacher01"),
):
    resolved_role, resolved_user_id, forbidden = _resolve_request_actor_identity(
        actor_role=actor_role,
        actor_user_id=actor_user_id,
        action="teacher.profile",
        allowed_roles=["teacher", "admin"],
    )
    if forbidden:
        return forbidden
    if not resolved_user_id:
        return err(400, "未识别教师工号")
    entry = _get_user_directory_entry(resolved_user_id)
    if not entry:
        return err(404, "未找到教师账号，请先在管理员端配置")
    scope_overview = _build_teacher_scope_overview(resolved_user_id)
    return ok(
        {
            "user_id": str(entry.get("user_id", "")).strip(),
            "user_name": str(entry.get("user_name", "")).strip(),
            "role": resolved_role or str(entry.get("role", "")).strip(),
            "managed_classes": _normalize_managed_classes(entry.get("managed_classes", [])),
            "scope_overview": scope_overview,
        }
    )


@app.get("/teacher/accounts", summary="教师账号列表")
def teacher_accounts():
    rows = _list_user_directory()
    teachers: List[Dict[str, Any]] = []
    for row in rows:
        if str(row.get("role", "")).strip() != "teacher":
            continue
        teachers.append(
            {
                "user_id": str(row.get("user_id", "")).strip(),
                "user_name": str(row.get("user_name", "")).strip(),
                "managed_classes": _normalize_managed_classes(row.get("managed_classes", [])),
            }
        )
    teachers.sort(key=lambda item: item.get("user_id", ""))
    return ok({"teachers": teachers, "count": len(teachers)})


@app.post("/web/session/login", summary="创建 Web 登录会话")
def web_session_login(response: Response, payload: Dict[str, Any] = Body(...)):
    role = str(payload.get("role", "")).strip().lower()
    user_id = str(payload.get("user_id", "")).strip()
    user_name = str(payload.get("user_name", "")).strip()
    if role not in {"student", "teacher", "admin"}:
        return err(400, "role 只能是 student / teacher / admin")
    result = _validate_web_login_identity(role, user_id, user_name)
    if result.get("code") != 200:
        return result
    user = result.get("data", {}).get("user", {}) if isinstance(result.get("data", {}), dict) else {}
    session = _create_web_session(user if isinstance(user, dict) else {})
    if response is not None:
        _set_web_session_cookie(response, str(session.get("session_id", "")).strip())
    return ok({"user": session.get("user", {})}, "登录成功")


@app.get("/web/session/me", summary="获取当前 Web 登录会话")
def web_session_me(request: Request):
    session = _resolve_request_web_session(request, touch=True)
    if not session:
        return err(401, "未登录或会话已过期")
    return ok({"user": session.get("user", {})})


@app.post("/web/session/logout", summary="退出当前 Web 登录会话")
def web_session_logout(request: Request, response: Response):
    session = _resolve_request_web_session(request, touch=False)
    if session:
        _delete_web_session(str(session.get("session_id", "")).strip())
    _clear_web_session_cookie(response)
    return ok({}, "已退出登录")


@app.post("/public/register_user", summary="公开入口注册用户（学生/教师）")
def public_register_user(payload: Dict[str, Any] = Body(...)):
    role = str(payload.get("role", "")).strip().lower()
    user_id = str(payload.get("user_id", "")).strip()
    user_name = str(payload.get("user_name", "")).strip()
    class_name = str(payload.get("class_name", "")).strip()
    if role not in {"student", "teacher"}:
        return err(400, "role 只能是 student / teacher")
    if not user_id:
        return err(400, "学号/工号不能为空")
    if not user_name:
        return err(400, "姓名不能为空")
    if role == "student" and not class_name:
        return err(400, "学生注册时班级不能为空")
    try:
        entry, created = _upsert_user_directory_entry(
            user_id=user_id,
            user_name=user_name,
            role=role,
            class_name=class_name,
            source="self_register",
        )
    except ValueError as exc:
        return err(400, str(exc))
    log_action(
        role,
        "public_register_user",
        "success",
        f"{user_id}:{role}:{'created' if created else 'updated'}"
    )
    return ok(
        {
            "user": entry,
            "created": created,
        },
        "注册成功" if created else "账号已存在，已同步最新信息"
    )


@app.post("/public/validate_user", summary="公开入口校验用户身份（学生/教师）")
def public_validate_user(payload: Dict[str, Any] = Body(...)):
    role = str(payload.get("role", "")).strip().lower()
    user_id = str(payload.get("user_id", "")).strip()
    user_name = str(payload.get("user_name", "")).strip()
    if role not in {"student", "teacher"}:
        return err(400, "role 只能是 student / teacher")
    if not user_id:
        return err(400, "学号/工号不能为空")
    if not user_name:
        return err(400, "姓名不能为空")

    normalized_name = user_name.lower()
    entry = _get_user_directory_entry(user_id)

    if role == "student":
        matched_submission = None
        submissions = load_submissions()
        for row in submissions:
            student = row.get("student_info", {}) if isinstance(row.get("student_info", {}), dict) else {}
            current_id = str(student.get("student_id", "")).strip()
            current_name = str(student.get("name", "")).strip()
            if not current_id or not current_name:
                continue
            if current_id == user_id and current_name.lower() == normalized_name:
                matched_submission = student
                break
        if matched_submission and (not entry or str(entry.get("role", "")).strip().lower() != "student"):
            try:
                entry, _created = _upsert_user_directory_entry(
                    user_id=user_id,
                    user_name=str(matched_submission.get("name", "")).strip(),
                    role="student",
                    class_name=str(matched_submission.get("class", "")).strip(),
                    source="submission_sync",
                )
            except ValueError:
                entry = _get_user_directory_entry(user_id)

    if not entry:
        # 学生未在任何地方注册过，自动为其创建账号并允许进入
        if role == "student":
            try:
                entry, _created = _upsert_user_directory_entry(
                    user_id=user_id,
                    user_name=user_name,
                    role="student",
                    class_name="",
                    source="auto_register",
                )
            except ValueError:
                entry = _get_user_directory_entry(user_id)
        else:
            return err(404, "不存在该用户，请先注册或联系管理员核对")

    entry_role = str(entry.get("role", "")).strip().lower()
    entry_name = str(entry.get("user_name", "")).strip()
    normalized_entry_name = entry_name.lower()
    if entry_role != role:
        return err(400, "身份类型与账号不匹配")
    if entry_name and user_name and normalized_entry_name != normalized_name:
        return err(400, "姓名与学号/工号不匹配")

    return ok({"user": entry}, "校验通过")


@app.get("/teacher/projects", summary="教师可见项目列表")
def teacher_projects(
    actor_role: str = Query(default="teacher"),
    actor_user_id: str = Query(default="teacher01"),
):
    submissions = load_submissions()
    filtered, forbidden, managed_classes = _filter_rows_by_actor_scope(
        submissions,
        actor_role=actor_role,
        actor_user_id=actor_user_id,
        action="teacher.projects",
    )
    if forbidden:
        return forbidden
    latest: Dict[str, Dict[str, Any]] = {}
    for row in filtered or []:
        project_id = str(row.get("project_id", "")).strip()
        if not project_id:
            continue
        artifact = row.get("artifact_info", {})
        student = row.get("student_info", {})
        output = row.get("system_output", {})
        version = int(artifact.get("version", 0) or 0)
        submit_time = str(artifact.get("submit_time", ""))
        current = latest.get(project_id)
        if current is None or version > int(current.get("version", 0)) or (version == int(current.get("version", 0)) and submit_time > str(current.get("submit_time", ""))):
            latest[project_id] = {
                "project_id": project_id,
                "project_name": str(artifact.get("project_name", "")),
                "project_type": _normalize_project_type(artifact.get("project_type", "")),
                "project_type_label": _project_type_label(artifact.get("project_type", "")),
                "version": version,
                "submit_time": submit_time,
                "student_name": str(student.get("name", "")),
                "student_id": str(student.get("student_id", "")),
                "class_name": str(student.get("class", "")),
                "weighted_total_100": float(output.get("initial_score", {}).get("weighted_total_100", 0) or 0),
            }
    rows = sorted(latest.values(), key=lambda item: (item.get("submit_time", ""), item.get("project_id", "")), reverse=True)
    return ok(
        {
            "projects": rows,
            "count": len(rows),
            "managed_classes": managed_classes,
            "scope_overview": _build_teacher_scope_overview(actor_user_id),
        }
    )


@app.get("/teacher/project_history/{project_id}", summary="教师查看项目历史版本")
def teacher_project_history(
    project_id: str,
    actor_role: str = Query(default="teacher"),
    actor_user_id: str = Query(default="teacher01"),
):
    submissions = load_submissions()
    filtered, forbidden, managed_classes = _filter_rows_by_actor_scope(
        submissions,
        actor_role=actor_role,
        actor_user_id=actor_user_id,
        action="teacher.project_history",
    )
    if forbidden:
        return forbidden
    rows = [item for item in filtered or [] if str(item.get("project_id", "")).strip() == str(project_id or "").strip()]
    if not rows:
        return err(400, "项目 ID 不存在，或不在当前教师的班级权限范围内")
    rows.sort(key=lambda item: item["artifact_info"]["version"])
    for row in rows:
        _attach_record_runtime_status(row)
    return ok({"rows": rows, "managed_classes": managed_classes})


@app.get("/teacher/submissions", summary="教师可见提交记录")
def teacher_submissions(
    actor_role: str = Query(default="teacher"),
    actor_user_id: str = Query(default="teacher01"),
    class_name: Optional[str] = Query(default=None),
):
    submissions = load_submissions()
    changed = _ensure_rows_current_scoring(submissions)
    if changed:
        save_submissions(submissions)
    filtered, forbidden, managed_classes = _filter_rows_by_actor_scope(
        submissions,
        actor_role=actor_role,
        actor_user_id=actor_user_id,
        class_name=str(class_name or "").strip(),
        action="teacher.submissions",
    )
    if forbidden:
        return forbidden
    ordered = sorted(
        filtered or [],
        key=lambda row: str(row.get("artifact_info", {}).get("submit_time", "")),
        reverse=True,
    )
    return ok({"records": ordered, "count": len(ordered), "managed_classes": managed_classes})


@app.get("/teacher/class_insights", summary="教师端班级洞察（A6-2）")
def teacher_class_insights(
    actor_role: str = Query(default="teacher"),
    actor_user_id: str = Query(default="teacher01"),
    class_name: Optional[str] = Query(default=None),
):
    submissions = load_submissions()
    changed = _ensure_rows_current_scoring(submissions)
    if changed:
        save_submissions(submissions)
    class_text = str(class_name or "").strip()
    filtered, forbidden, managed_classes = _filter_rows_by_actor_scope(
        submissions,
        actor_role=actor_role,
        actor_user_id=actor_user_id,
        class_name=class_text,
        action="teacher.class_insights",
    )
    if forbidden:
        return forbidden
    report = _build_class_insight_report(
        filtered or [],
        class_name=class_text or ("、".join(managed_classes) if managed_classes else "未配置班级"),
    )
    report["managed_classes"] = managed_classes
    return ok(report)


@app.get("/teacher/intervention_rules", summary="教师端干预策略列表（A6-3配置）")
def teacher_intervention_rules(actor_role: str = Query(default="teacher")):
    forbidden = _check_role_or_forbidden(actor_role=actor_role, allowed_roles=["teacher", "admin"], action="teacher.intervention_rules.list")
    if forbidden:
        return forbidden
    with _INTERVENTION_RULES_LOCK:
        _load_intervention_rules()
        rows = sorted(
            [
                {
                    **item,
                    "target_agents": _normalize_intervention_target_agents(item.get("target_agents", [])),
                }
                for item in _INTERVENTION_RULES
                if isinstance(item, dict)
            ],
            key=lambda item: str(item.get("updated_at", "")),
            reverse=True,
        )
    return ok({"rules": rows, "count": len(rows)})


@app.get("/intervention/strategies", summary="获取所有干预策略")
def get_intervention_strategies(
    teacher_id: Optional[str] = Query(default=None),
    actor_role: str = Query(default="teacher")
):
    """获取所有干预策略（包括预设和自定义）"""
    forbidden = _check_role_or_forbidden(
        actor_role=actor_role,
        allowed_roles=["teacher", "admin"],
        action="intervention.strategies.list"
    )
    if forbidden:
        return forbidden
    
    strategies = intervention_management.get_all_intervention_strategies(teacher_id)
    return ok({"strategies": strategies, "count": len(strategies)})


@app.get("/intervention/preset_strategies", summary="获取预设策略库")
def get_preset_strategies(actor_role: str = Query(default="teacher")):
    """获取预设策略库"""
    forbidden = _check_role_or_forbidden(
        actor_role=actor_role,
        allowed_roles=["teacher", "admin"],
        action="intervention.preset_strategies.list"
    )
    if forbidden:
        return forbidden
    
    strategies = intervention_management.get_preset_strategies()
    return ok({"strategies": strategies, "count": len(strategies)})


@app.post("/intervention/strategies", summary="创建干预策略")
def create_intervention_strategy(
    payload: Dict[str, Any] = Body(...),
    actor_role: str = Query(default="teacher"),
    actor_user_id: str = Query(default="teacher01")
):
    """创建新的干预策略"""
    forbidden = _check_role_or_forbidden(
        actor_role=actor_role,
        allowed_roles=["teacher", "admin"],
        action="intervention.strategies.create"
    )
    if forbidden:
        return forbidden
    
    strategy = intervention_management.create_intervention_strategy(
        name=payload.get("name", ""),
        description=payload.get("description", ""),
        trigger_conditions=payload.get("trigger_conditions", {}),
        strategy_parameters=payload.get("strategy_parameters", {}),
        category=payload.get("category", ""),
        difficulty=payload.get("difficulty", "medium"),
        expected_outcome=payload.get("expected_outcome", ""),
        teacher_id=actor_user_id
    )
    return ok(strategy, "策略创建成功")


@app.put("/intervention/strategies/{strategy_id}", summary="更新干预策略")
def update_intervention_strategy(
    strategy_id: str,
    payload: Dict[str, Any] = Body(...),
    actor_role: str = Query(default="teacher")
):
    """更新干预策略"""
    forbidden = _check_role_or_forbidden(
        actor_role=actor_role,
        allowed_roles=["teacher", "admin"],
        action="intervention.strategies.update"
    )
    if forbidden:
        return forbidden
    
    strategy = intervention_management.update_intervention_strategy(
        strategy_id=strategy_id,
        name=payload.get("name"),
        description=payload.get("description"),
        trigger_conditions=payload.get("trigger_conditions"),
        strategy_parameters=payload.get("strategy_parameters"),
        category=payload.get("category"),
        difficulty=payload.get("difficulty"),
        expected_outcome=payload.get("expected_outcome"),
        is_active=payload.get("is_active")
    )
    
    if strategy is None:
        return err(404, "策略不存在")
    
    return ok(strategy, "策略更新成功")


@app.delete("/intervention/strategies/{strategy_id}", summary="删除干预策略")
def delete_intervention_strategy(
    strategy_id: str,
    actor_role: str = Query(default="teacher")
):
    """删除干预策略"""
    forbidden = _check_role_or_forbidden(
        actor_role=actor_role,
        allowed_roles=["teacher", "admin"],
        action="intervention.strategies.delete"
    )
    if forbidden:
        return forbidden
    
    success = intervention_management.delete_intervention_strategy(strategy_id)
    
    if not success:
        return err(404, "策略不存在")
    
    return ok({"strategy_id": strategy_id}, "策略删除成功")


@app.post("/intervention/apply", summary="应用干预策略到学生")
def apply_intervention_to_student(
    payload: Dict[str, Any] = Body(...),
    actor_role: str = Query(default="teacher"),
    actor_user_id: str = Query(default="teacher01")
):
    """应用干预策略到学生"""
    forbidden = _check_role_or_forbidden(
        actor_role=actor_role,
        allowed_roles=["teacher", "admin"],
        action="intervention.apply"
    )
    if forbidden:
        return forbidden
    
    intervention = intervention_management.apply_intervention_to_student(
        student_id=payload.get("student_id", ""),
        project_id=payload.get("project_id", ""),
        version=int(payload.get("version", 1)),
        strategy_id=payload.get("strategy_id", ""),
        strategy_name=payload.get("strategy_name", ""),
        strategy_parameters=payload.get("strategy_parameters", {}),
        applied_by=actor_user_id,
        notes=payload.get("notes", "")
    )
    
    return ok(intervention, "干预应用成功")


@app.get("/intervention/student/{student_id}/history", summary="获取学生干预历史")
def get_student_intervention_history(
    student_id: str,
    project_id: Optional[str] = Query(default=None),
    limit: int = Query(default=50, ge=1, le=100),
    actor_role: str = Query(default="teacher")
):
    """获取学生干预历史"""
    forbidden = _check_role_or_forbidden(
        actor_role=actor_role,
        allowed_roles=["teacher", "admin"],
        action="intervention.student.history"
    )
    if forbidden:
        return forbidden
    
    interventions = intervention_management.get_student_intervention_history(
        student_id=student_id,
        project_id=project_id,
        limit=limit
    )
    
    return ok({"student_id": student_id, "interventions": interventions, "count": len(interventions)})


@app.get("/intervention/student/{student_id}/summary", summary="生成学生干预摘要")
def get_student_intervention_summary(
    student_id: str,
    actor_role: str = Query(default="teacher")
):
    """生成学生干预摘要"""
    forbidden = _check_role_or_forbidden(
        actor_role=actor_role,
        allowed_roles=["teacher", "admin"],
        action="intervention.student.summary"
    )
    if forbidden:
        return forbidden
    
    summary = intervention_management.generate_student_intervention_summary(student_id)
    
    return ok(summary)


@app.get("/intervention/teacher/{teacher_id}/profile", summary="生成教师能力画像")
def get_teacher_capability_profile(
    teacher_id: str,
    teacher_name: str = Query(default=""),
    actor_role: str = Query(default="admin")
):
    """生成教师能力画像"""
    forbidden = _check_role_or_forbidden(
        actor_role=actor_role,
        allowed_roles=["admin"],
        action="intervention.teacher.profile"
    )
    if forbidden:
        return forbidden
    
    if not teacher_name:
        entry = _get_user_directory_entry(teacher_id)
        teacher_name = entry.get("user_name", teacher_id)
    
    profile = intervention_management.generate_teacher_capability_profile(
        teacher_id=teacher_id,
        teacher_name=teacher_name
    )
    
    return ok(profile)


@app.put("/intervention/student/{student_id}/outcome", summary="更新干预结果")
def update_intervention_outcome(
    student_id: str,
    intervention_id: str,
    payload: Dict[str, Any] = Body(...),
    actor_role: str = Query(default="teacher")
):
    """更新干预结果"""
    forbidden = _check_role_or_forbidden(
        actor_role=actor_role,
        allowed_roles=["teacher", "admin"],
        action="intervention.update_outcome"
    )
    if forbidden:
        return forbidden
    
    # Load interventions
    interventions = intervention_management._STUDENT_INTERVENTIONS.copy()
    
    # Find the intervention
    found = None
    for intervention in interventions:
        if intervention["intervention_id"] == intervention_id and intervention["student_id"] == student_id:
            intervention["outcome"] = payload.get("outcome", "")
            intervention["status"] = payload.get("status", "completed")
            found = intervention
            break
    
    if not found:
        return err(404, "干预记录不存在")
    
    # Save updated intervention
    with intervention_management._STUDENT_INTERVENTIONS_LOCK:
        intervention_management._STUDENT_INTERVENTIONS = interventions
        intervention_management._save_student_interventions()
    
    return ok(found, "干预结果更新成功")


@app.get("/intervention/dashboard", summary="干预管理仪表盘")
def get_intervention_dashboard(
    teacher_id: Optional[str] = Query(default=None),
    class_name: Optional[str] = Query(default=None),
    actor_role: str = Query(default="teacher")
):
    """获取干预管理仪表盘数据"""
    forbidden = _check_role_or_forbidden(
        actor_role=actor_role,
        allowed_roles=["teacher", "admin"],
        action="intervention.dashboard"
    )
    if forbidden:
        return forbidden
    
    # Get all strategies
    all_strategies = intervention_management.get_all_intervention_strategies(teacher_id)
    
    # Get student interventions
    interventions = intervention_management._STUDENT_INTERVENTIONS.copy()
    
    # Filter by scope
    if teacher_id:
        interventions = [i for i in interventions if i.get("applied_by") == teacher_id]
    
    # Calculate statistics
    stats = {
        "total_strategies": len(all_strategies),
        "active_strategies": len([s for s in all_strategies if s.get("is_active", True)]),
        "total_interventions": len(interventions),
        "completed_interventions": len([i for i in interventions if i.get("status") == "completed"]),
        "pending_interventions": len([i for i in interventions if i.get("status") == "pending"]),
        "category_distribution": {},
        "recent_interventions": sorted(interventions, key=lambda x: x.get("applied_at", ""), reverse=True)[:10]
    }
    
    # Category distribution
    for intervention in interventions:
        category = intervention.get("strategy_parameters", {}).get("focus_area", "unknown")
        stats["category_distribution"][category] = stats["category_distribution"].get(category, 0) + 1
    
    return ok(stats)



@app.post("/teacher/intervention_rules", summary="教师端新增/更新干预策略（A6-3配置）")
def teacher_upsert_intervention_rule(payload: Dict[str, Any] = Body(...)):
    actor_role = str(payload.get("actor_role", "teacher")).strip()
    actor_user_id = str(payload.get("actor_user_id", "")).strip()
    forbidden = _check_role_or_forbidden(actor_role=actor_role, allowed_roles=["teacher", "admin"], action="teacher.intervention_rules.upsert")
    if forbidden:
        return forbidden
    rule_id = str(payload.get("rule_id", "")).strip() or str(uuid1())
    trigger_rule_id = str(payload.get("trigger_rule_id", "")).strip()
    title = str(payload.get("title", "")).strip()
    instruction = str(payload.get("instruction", "")).strip()
    if not title or not instruction:
        return err(400, "title 和 instruction 不能为空")
    with _INTERVENTION_RULES_LOCK:
        _load_intervention_rules()
        existing = next((item for item in _INTERVENTION_RULES if str(item.get("rule_id", "")).strip() == rule_id), None)
        row = {
            "rule_id": rule_id,
            "title": title,
            "trigger_rule_id": trigger_rule_id,
            "target_agents": _normalize_intervention_target_agents(payload.get("target_agents", [])),
            "target_scope": str(payload.get("target_scope", "global")).strip() or "global",
            "question_keywords": _normalize_managed_classes(payload.get("question_keywords", [])),
            "instruction": instruction,
            "case_hint": str(payload.get("case_hint", "")).strip(),
            "style_hint": str(payload.get("style_hint", "")).strip(),
            "created_by": str((existing or {}).get("created_by", "")).strip() or actor_user_id,
            "updated_by": actor_user_id,
            "updated_at": now_iso(),
        }
        if existing is None:
            row["created_at"] = now_iso()
            _INTERVENTION_RULES.append(row)
        else:
            row["created_at"] = str(existing.get("created_at", now_iso())).strip() or now_iso()
            existing.clear()
            existing.update(row)
        _save_intervention_rules()
    log_action(actor_user_id or actor_role, "teacher_upsert_intervention_rule", "success", f"{rule_id}:{title}")
    return ok({"rule_id": rule_id}, "保存成功")


@app.delete("/teacher/intervention_rules/{rule_id}", summary="教师端删除干预策略（A6-3配置）")
def teacher_delete_intervention_rule(
    rule_id: str,
    actor_role: str = Query(default="teacher"),
    actor_user_id: str = Query(default=""),
):
    forbidden = _check_role_or_forbidden(
        actor_role=actor_role,
        allowed_roles=["teacher", "admin"],
        action="teacher.intervention_rules.delete",
    )
    if forbidden:
        return forbidden
    target_rule_id = str(rule_id or "").strip()
    if not target_rule_id:
        return err(400, "rule_id 不能为空")
    with _INTERVENTION_RULES_LOCK:
        _load_intervention_rules()
        index = next(
            (
                idx
                for idx, item in enumerate(_INTERVENTION_RULES)
                if isinstance(item, dict) and str(item.get("rule_id", "")).strip() == target_rule_id
            ),
            -1,
        )
        if index < 0:
            return err(404, "干预策略不存在")
        removed = _INTERVENTION_RULES.pop(index)
        _save_intervention_rules()
    log_action(
        actor_user_id or actor_role,
        "teacher_delete_intervention_rule",
        "success",
        f"{target_rule_id}:{str((removed or {}).get('title', '')).strip()}",
    )
    return ok({"rule_id": target_rule_id}, "删除成功")


@app.get("/admin/dashboard", summary="管理员全局大盘（A6-5）")
def admin_dashboard(actor_role: str = Query(default="admin")):
    forbidden = _check_role_or_forbidden(actor_role=actor_role, allowed_roles=["admin"], action="admin.dashboard")
    if forbidden:
        return forbidden
    submissions = load_submissions()
    report = _build_admin_dashboard(submissions)
    return ok(report)


@app.get("/admin/kg_overview", summary="管理员查看知识图谱全局面貌")
def admin_kg_overview(
    actor_role: str = Query(default="admin"),
    limit: int = Query(default=72, ge=24, le=5000),
    project_id: str = Query(default=""),
    scope_type: str = Query(default=""),
    scope_value: str = Query(default=""),
    subgraph: str = Query(default=""),
):
    forbidden = _check_role_or_forbidden(actor_role=actor_role, allowed_roles=["admin"], action="admin.kg_overview")
    if forbidden:
        return forbidden
    return ok(_build_admin_kg_overview(limit=limit, project_id=project_id, scope_type=scope_type, scope_value=scope_value, subgraph=subgraph))


@app.get("/admin", summary="管理员登录页")
def admin_selector_root():
    path = os.path.abspath(os.path.join("app", "web", "admin_selector.html"))
    if not os.path.exists(path):
        return err(404, "管理员登录页不存在")
    return FileResponse(
        path,
        media_type="text/html; charset=utf-8",
        headers={
            "Cache-Control": "no-store, no-cache, must-revalidate, max-age=0",
            "Pragma": "no-cache",
            "Expires": "0",
        },
    )


@app.get("/admin/login", summary="管理员登录页别名")
def admin_selector_login():
    return admin_selector_root()


@app.get("/admin/selector", summary="管理员登录页别名")
def admin_selector_alias():
    return admin_selector_root()


@app.get("/admin/portal", summary="管理员端页面")
def admin_portal():
    path = os.path.abspath(os.path.join("app", "web", "admin_dashboard.html"))
    if not os.path.exists(path):
        return err(404, "管理员页面不存在")
    return FileResponse(
        path,
        media_type="text/html; charset=utf-8",
        headers={
            "Cache-Control": "no-store, no-cache, must-revalidate, max-age=0",
            "Pragma": "no-cache",
            "Expires": "0",
        },
    )


@app.get("/admin/portal/app", summary="管理员端页面别名")
def admin_portal_alias():
    return admin_portal()


@app.get("/admin/users", summary="管理员用户列表（A6-5）")
def admin_users(actor_role: str = Query(default="admin")):
    forbidden = _check_role_or_forbidden(actor_role=actor_role, allowed_roles=["admin"], action="admin.users.list")
    if forbidden:
        return forbidden
    rows = _list_user_directory()
    return ok({"users": rows, "count": len(rows)})


@app.post("/admin/users/create", summary="管理员新增用户")
def admin_create_user(payload: Dict[str, Any] = Body(...)):
    actor_role = str(payload.get("actor_role", "admin")).strip()
    forbidden = _check_role_or_forbidden(actor_role=actor_role, allowed_roles=["admin"], action="admin.users.create")
    if forbidden:
        return forbidden
    user_id = str(payload.get("user_id", "")).strip()
    user_name = str(payload.get("user_name", "")).strip()
    role = str(payload.get("role", "student")).strip().lower()
    if not user_id:
        return err(400, "user_id 不能为空")
    if user_id in _USER_DIRECTORY:
        return err(400, "用户已存在")
    
    with _USER_DIRECTORY_LOCK:
        _load_user_directory()
        _USER_DIRECTORY[user_id] = {
            "user_id": user_id,
            "user_name": user_name or user_id,
            "role": role,
            "source": "manual",
            "managed_classes": [],
            "created_at": now_iso(),
            "updated_at": now_iso(),
        }
        _save_user_directory()
    return ok({"user_id": user_id}, "用户创建成功")

@app.post("/admin/users/delete", summary="管理员删除用户")
def admin_delete_user(payload: Dict[str, Any] = Body(...)):
    actor_role = str(payload.get("actor_role", "admin")).strip()
    forbidden = _check_role_or_forbidden(actor_role=actor_role, allowed_roles=["admin"], action="admin.users.delete")
    if forbidden:
        return forbidden
    user_id = str(payload.get("user_id", "")).strip()
    if not user_id:
        return err(400, "user_id 不能为空")
    
    # 彻底清除该用户的所有关联数据
    submissions = load_submissions()
    kept_submissions = []
    for row in submissions:
        student = row.get("student_info", {})
        if str(student.get("student_id", "")).strip() != user_id:
            kept_submissions.append(row)
        else:
            # 清理关联文件
            _cleanup_record_files(row)
    save_submissions(kept_submissions)
    
    with _USER_DIRECTORY_LOCK:
        _USER_DIRECTORY_LOADED = False # 强制下次重载
        _load_user_directory()
        if user_id in _USER_DIRECTORY:
            del _USER_DIRECTORY[user_id]
            _save_user_directory()
    # 强制重新加载用户目录，避免缓存问题
    _list_user_directory(force_reload=True)
    return ok({"user_id": user_id}, "用户删除成功及关联数据清理完成")

@app.post("/admin/users/update_role", summary="管理员修改用户角色（A6-5）")
def admin_update_user_role(payload: Dict[str, Any] = Body(...)):
    actor_role = str(payload.get("actor_role", "admin")).strip()
    forbidden = _check_role_or_forbidden(actor_role=actor_role, allowed_roles=["admin"], action="admin.users.update_role")
    if forbidden:
        return forbidden
    user_id = str(payload.get("user_id", "")).strip()
    role = str(payload.get("role", "")).strip().lower()
    user_name = str(payload.get("user_name", "")).strip()
    has_managed_classes = "managed_classes" in payload
    managed_classes = _normalize_managed_classes(payload.get("managed_classes", []))
    if not user_id:
        return err(400, "user_id 不能为空")
    if role not in {"student", "teacher", "admin"}:
        return err(400, "role 只能是 student / teacher / admin")
    with _USER_DIRECTORY_LOCK:
        _load_user_directory()
        existing = _USER_DIRECTORY.get(user_id, {})
        existing_managed_classes = _normalize_managed_classes(existing.get("managed_classes", []))
        _USER_DIRECTORY[user_id] = {
            "user_id": user_id,
            "user_name": user_name or str(existing.get("user_name", "")).strip() or user_id,
            "role": role,
            "source": str(existing.get("source", "manual")).strip() or "manual",
            "student_id": str(existing.get("student_id", "")).strip(),
            "class_name": str(existing.get("class_name", "")).strip(),
            "managed_classes": (
                managed_classes if (role == "teacher" and has_managed_classes)
                else existing_managed_classes if role == "teacher"
                else []
            ),
            "created_at": str(existing.get("created_at", now_iso())).strip() or now_iso(),
            "updated_at": now_iso(),
        }
        _save_user_directory()
    log_action(actor_role, "admin_update_user_role", "success", f"{user_id}:{role}")
    return ok({"user_id": user_id, "role": role, "managed_classes": _normalize_managed_classes(_USER_DIRECTORY[user_id].get("managed_classes", []))}, "角色更新成功")


@app.get("/admin/users/import_template", summary="管理员批量导入模板")
def admin_users_import_template(actor_role: str = Query(default="admin")):
    forbidden = _check_role_or_forbidden(actor_role=actor_role, allowed_roles=["admin"], action="admin.users.import_template")
    if forbidden:
        return forbidden
    os.makedirs(REPORT_DIR, exist_ok=True)
    path = os.path.abspath(os.path.join(REPORT_DIR, "admin_user_import_template.csv"))
    template_rows = [
        {"user_id": "20260001", "user_name": "张三", "role": "student", "class_name": "创业1班", "managed_classes": ""},
        {"user_id": "teacher01", "user_name": "李老师", "role": "teacher", "class_name": "", "managed_classes": "创业1班, 创业2班"},
        {"user_id": "admin02", "user_name": "王管理员", "role": "admin", "class_name": "", "managed_classes": ""},
    ]
    pd.DataFrame(template_rows).to_csv(path, index=False, encoding="utf-8-sig")
    return FileResponse(path, media_type="text/csv; charset=utf-8", filename="admin_user_import_template.csv")


@app.post("/admin/users/import_preview", summary="管理员批量导入预检")
async def admin_users_import_preview(
    actor_role: str = Form(default="admin"),
    file: UploadFile = File(...),
):
    forbidden = _check_role_or_forbidden(actor_role=actor_role, allowed_roles=["admin"], action="admin.users.import_preview")
    if forbidden:
        return forbidden
    file_name = str(file.filename or "").strip()
    if not file_name:
        return err(400, "请上传 CSV 或 Excel 文件")
    try:
        raw_bytes = await _read_upload_bytes_with_limit(file)
    except ValueError as exc:
        return err(400, str(exc))
    if not raw_bytes:
        return err(400, "上传文件为空")
    try:
        frame = _read_bulk_import_frame(file_name, raw_bytes)
    except Exception as exc:
        return err(400, f"文件解析失败：{str(exc)}")
    rows, errors = _normalize_bulk_import_rows(frame)
    existing_map = {str(item.get("user_id", "")).strip(): item for item in _list_user_directory()}
    preview_rows: List[Dict[str, Any]] = []
    role_counter: Dict[str, int] = {"student": 0, "teacher": 0, "admin": 0}
    for row in rows:
        user_id = str(row.get("user_id", "")).strip()
        existing = existing_map.get(user_id, {})
        role = str(row.get("role", "")).strip()
        if role in role_counter:
            role_counter[role] += 1
        preview_rows.append(
            {
                **row,
                "operation": "update" if existing else "create",
                "existing_role": str(existing.get("role", "")).strip(),
                "existing_name": str(existing.get("user_name", "")).strip(),
            }
        )
    preview_id = f"import-{uuid1()}"
    with _ADMIN_IMPORT_PREVIEW_LOCK:
        _cleanup_admin_import_previews()
        _ADMIN_IMPORT_PREVIEWS[preview_id] = {
            "created_at_ts": time.time(),
            "created_at": now_iso(),
            "rows": preview_rows,
            "errors": errors,
            "file_name": file_name,
        }
    return ok(
        {
            "preview_id": preview_id,
            "file_name": file_name,
            "rows": preview_rows[:200],
            "summary": {
                "valid_rows": len(preview_rows),
                "error_rows": len(errors),
                "create_count": sum(1 for item in preview_rows if str(item.get("operation", "")) == "create"),
                "update_count": sum(1 for item in preview_rows if str(item.get("operation", "")) == "update"),
                "role_counter": role_counter,
            },
            "errors": errors[:50],
        }
    )


@app.post("/admin/users/import_apply", summary="管理员批量导入应用")
def admin_users_import_apply(payload: Dict[str, Any] = Body(...)):
    actor_role = str(payload.get("actor_role", "admin")).strip()
    forbidden = _check_role_or_forbidden(actor_role=actor_role, allowed_roles=["admin"], action="admin.users.import_apply")
    if forbidden:
        return forbidden
    preview_id = str(payload.get("preview_id", "")).strip()
    if not preview_id:
        return err(400, "preview_id 不能为空")
    with _ADMIN_IMPORT_PREVIEW_LOCK:
        _cleanup_admin_import_previews()
        preview = dict(_ADMIN_IMPORT_PREVIEWS.get(preview_id, {}))
    if not preview:
        return err(400, "预检记录不存在或已过期，请重新上传")
    rows = preview.get("rows", [])
    if not isinstance(rows, list) or not rows:
        return err(400, "预检结果中没有可导入数据")
    applied = 0
    created = 0
    updated = 0
    for row in rows:
        if not isinstance(row, dict):
            continue
        role = str(row.get("role", "")).strip().lower()
        user_id = str(row.get("user_id", "")).strip()
        user_name = str(row.get("user_name", "")).strip()
        try:
            entry, is_created = _upsert_user_directory_entry(
                user_id=user_id,
                user_name=user_name,
                role=role,
                class_name=str(row.get("class_name", "")).strip(),
                source="bulk_import",
            )
        except ValueError:
            with _USER_DIRECTORY_LOCK:
                _load_user_directory()
                existing = dict(_USER_DIRECTORY.get(user_id, {}))
                is_created = not bool(existing)
                entry = {
                    "user_id": user_id,
                    "user_name": user_name or str(existing.get("user_name", "")).strip() or user_id,
                    "role": role,
                    "source": "bulk_import",
                    "student_id": user_id if role == "student" else "",
                    "class_name": str(row.get("class_name", "")).strip() if role == "student" else "",
                    "managed_classes": _normalize_managed_classes(row.get("managed_classes", [])) if role == "teacher" else [],
                    "created_at": str(existing.get("created_at", now_iso())).strip() or now_iso(),
                    "updated_at": now_iso(),
                }
                _USER_DIRECTORY[user_id] = entry
                _save_user_directory()
        if role == "teacher":
            managed_classes = _normalize_managed_classes(row.get("managed_classes", []))
            with _USER_DIRECTORY_LOCK:
                _load_user_directory()
                existing = dict(_USER_DIRECTORY.get(str(entry.get("user_id", "")).strip(), {}))
                existing["managed_classes"] = managed_classes
                existing["updated_at"] = now_iso()
                _USER_DIRECTORY[str(entry.get("user_id", "")).strip()] = existing
                _save_user_directory()
        applied += 1
        if is_created:
            created += 1
        else:
            updated += 1
    with _ADMIN_IMPORT_PREVIEW_LOCK:
        _ADMIN_IMPORT_PREVIEWS.pop(preview_id, None)
    log_action(actor_role, "admin_users_import_apply", "success", f"applied={applied}")
    return ok({"applied": applied, "created": created, "updated": updated}, "批量导入完成")


@app.post("/generate_intervention", summary="生成智能干预建议")
def generate_intervention(payload: Dict[str, Any] = Body(...)):
    project_id = payload.get("project_id")
    version = payload.get("version")
    submissions = load_submissions()
    record = get_target_record(submissions, project_id, version)
    if record is None:
        return err(400, "项目 ID 不存在，请检查")
    
    text = record["artifact_info"]["file_content"]
    analysis_text, text_digest = get_analysis_text(text)
    issues = record["system_output"]["consistency_issues"]
    score = record["system_output"]["initial_score"]
    fix_detail = build_fix_suggestions_detail(issues)
    next_step = generate_next_step_advice(
        artifact_content=text,
        issues=issues,
        initial_score=score,
        fix_suggestions_detail=fix_detail,
        text_digest=text_digest,
    )
    suggestion = str(next_step.get("content", "")).strip()
    if not suggestion:
        return err(500, "生成建议失败")
    return ok({
        "suggestion": suggestion,
        "llm_error": str(next_step.get("llm_error", "")).strip(),
        "grounding": next_step.get("grounding", {}) if isinstance(next_step.get("grounding", {}), dict) else {},
        "analysis_text_chars": len(analysis_text),
    })


@app.get("/intervention/strategies", summary="获取所有干预策略")
def get_intervention_strategies(
    teacher_id: Optional[str] = Query(default=None),
    actor_role: str = Query(default="teacher")
):
    """获取所有干预策略（包括预设和自定义）"""
    forbidden = _check_role_or_forbidden(
        actor_role=actor_role,
        allowed_roles=["teacher", "admin"],
        action="intervention.strategies.list"
    )
    if forbidden:
        return forbidden
    
    strategies = intervention_management.get_all_intervention_strategies(teacher_id)
    return ok({"strategies": strategies, "count": len(strategies)})


@app.get("/intervention/preset_strategies", summary="获取预设策略库")
def get_preset_strategies(actor_role: str = Query(default="teacher")):
    """获取预设策略库"""
    forbidden = _check_role_or_forbidden(
        actor_role=actor_role,
        allowed_roles=["teacher", "admin"],
        action="intervention.preset_strategies.list"
    )
    if forbidden:
        return forbidden
    
    strategies = intervention_management.get_preset_strategies()
    return ok({"strategies": strategies, "count": len(strategies)})


@app.post("/intervention/strategies", summary="创建干预策略")
def create_intervention_strategy(
    payload: Dict[str, Any] = Body(...),
    actor_role: str = Query(default="teacher"),
    actor_user_id: str = Query(default="teacher01")
):
    """创建新的干预策略"""
    forbidden = _check_role_or_forbidden(
        actor_role=actor_role,
        allowed_roles=["teacher", "admin"],
        action="intervention.strategies.create"
    )
    if forbidden:
        return forbidden
    
    strategy = intervention_management.create_intervention_strategy(
        name=payload.get("name", ""),
        description=payload.get("description", ""),
        trigger_conditions=payload.get("trigger_conditions", {}),
        strategy_parameters=payload.get("strategy_parameters", {}),
        category=payload.get("category", ""),
        difficulty=payload.get("difficulty", "medium"),
        expected_outcome=payload.get("expected_outcome", ""),
        teacher_id=actor_user_id
    )
    return ok(strategy, "策略创建成功")


@app.put("/intervention/strategies/{strategy_id}", summary="更新干预策略")
def update_intervention_strategy(
    strategy_id: str,
    payload: Dict[str, Any] = Body(...),
    actor_role: str = Query(default="teacher")
):
    """更新干预策略"""
    forbidden = _check_role_or_forbidden(
        actor_role=actor_role,
        allowed_roles=["teacher", "admin"],
        action="intervention.strategies.update"
    )
    if forbidden:
        return forbidden
    
    strategy = intervention_management.update_intervention_strategy(
        strategy_id=strategy_id,
        name=payload.get("name"),
        description=payload.get("description"),
        trigger_conditions=payload.get("trigger_conditions"),
        strategy_parameters=payload.get("strategy_parameters"),
        category=payload.get("category"),
        difficulty=payload.get("difficulty"),
        expected_outcome=payload.get("expected_outcome"),
        is_active=payload.get("is_active")
    )
    
    if strategy is None:
        return err(404, "策略不存在")
    
    return ok(strategy, "策略更新成功")


@app.delete("/intervention/strategies/{strategy_id}", summary="删除干预策略")
def delete_intervention_strategy(
    strategy_id: str,
    actor_role: str = Query(default="teacher")
):
    """删除干预策略"""
    forbidden = _check_role_or_forbidden(
        actor_role=actor_role,
        allowed_roles=["teacher", "admin"],
        action="intervention.strategies.delete"
    )
    if forbidden:
        return forbidden
    
    success = intervention_management.delete_intervention_strategy(strategy_id)
    
    if not success:
        return err(404, "策略不存在")
    
    return ok({"strategy_id": strategy_id}, "策略删除成功")


@app.post("/intervention/apply", summary="应用干预策略到学生")
def apply_intervention_to_student(
    payload: Dict[str, Any] = Body(...),
    actor_role: str = Query(default="teacher"),
    actor_user_id: str = Query(default="teacher01")
):
    """应用干预策略到学生"""
    forbidden = _check_role_or_forbidden(
        actor_role=actor_role,
        allowed_roles=["teacher", "admin"],
        action="intervention.apply"
    )
    if forbidden:
        return forbidden
    
    intervention = intervention_management.apply_intervention_to_student(
        student_id=payload.get("student_id", ""),
        project_id=payload.get("project_id", ""),
        version=int(payload.get("version", 1)),
        strategy_id=payload.get("strategy_id", ""),
        strategy_name=payload.get("strategy_name", ""),
        strategy_parameters=payload.get("strategy_parameters", {}),
        applied_by=actor_user_id,
        notes=payload.get("notes", "")
    )
    
    return ok(intervention, "干预应用成功")


@app.get("/intervention/student/{student_id}/history", summary="获取学生干预历史")
def get_student_intervention_history(
    student_id: str,
    project_id: Optional[str] = Query(default=None),
    limit: int = Query(default=50, ge=1, le=100),
    actor_role: str = Query(default="teacher")
):
    """获取学生干预历史"""
    forbidden = _check_role_or_forbidden(
        actor_role=actor_role,
        allowed_roles=["teacher", "admin"],
        action="intervention.student.history"
    )
    if forbidden:
        return forbidden
    
    interventions = intervention_management.get_student_intervention_history(
        student_id=student_id,
        project_id=project_id,
        limit=limit
    )
    
    return ok({"student_id": student_id, "interventions": interventions, "count": len(interventions)})


@app.get("/intervention/student/{student_id}/summary", summary="生成学生干预摘要")
def get_student_intervention_summary(
    student_id: str,
    actor_role: str = Query(default="teacher")
):
    """生成学生干预摘要"""
    forbidden = _check_role_or_forbidden(
        actor_role=actor_role,
        allowed_roles=["teacher", "admin"],
        action="intervention.student.summary"
    )
    if forbidden:
        return forbidden
    
    summary = intervention_management.generate_student_intervention_summary(student_id)
    
    return ok(summary)


@app.get("/intervention/teacher/{teacher_id}/profile", summary="生成教师能力画像")
def get_teacher_capability_profile(
    teacher_id: str,
    teacher_name: str = Query(default=""),
    actor_role: str = Query(default="admin")
):
    """生成教师能力画像"""
    forbidden = _check_role_or_forbidden(
        actor_role=actor_role,
        allowed_roles=["admin"],
        action="intervention.teacher.profile"
    )
    if forbidden:
        return forbidden
    
    if not teacher_name:
        entry = _get_user_directory_entry(teacher_id)
        teacher_name = entry.get("user_name", teacher_id)
    
    profile = intervention_management.generate_teacher_capability_profile(
        teacher_id=teacher_id,
        teacher_name=teacher_name
    )
    
    return ok(profile)


@app.put("/intervention/student/{student_id}/outcome", summary="更新干预结果")
def update_intervention_outcome(
    student_id: str,
    intervention_id: str,
    payload: Dict[str, Any] = Body(...),
    actor_role: str = Query(default="teacher")
):
    """更新干预结果"""
    forbidden = _check_role_or_forbidden(
        actor_role=actor_role,
        allowed_roles=["teacher", "admin"],
        action="intervention.update_outcome"
    )
    if forbidden:
        return forbidden
    
    # Load interventions
    interventions = intervention_management._STUDENT_INTERVENTIONS.copy()
    
    # Find the intervention
    found = None
    for intervention in interventions:
        if intervention["intervention_id"] == intervention_id and intervention["student_id"] == student_id:
            intervention["outcome"] = payload.get("outcome", "")
            intervention["status"] = payload.get("status", "completed")
            found = intervention
            break
    
    if not found:
        return err(404, "干预记录不存在")
    
    # Save updated intervention
    with intervention_management._STUDENT_INTERVENTIONS_LOCK:
        intervention_management._STUDENT_INTERVENTIONS = interventions
        intervention_management._save_student_interventions()
    
    return ok(found, "干预结果更新成功")


@app.get("/intervention/dashboard", summary="干预管理仪表盘")
def get_intervention_dashboard(
    teacher_id: Optional[str] = Query(default=None),
    class_name: Optional[str] = Query(default=None),
    actor_role: str = Query(default="teacher")
):
    """获取干预管理仪表盘数据"""
    forbidden = _check_role_or_forbidden(
        actor_role=actor_role,
        allowed_roles=["teacher", "admin"],
        action="intervention.dashboard"
    )
    if forbidden:
        return forbidden
    
    # Get all strategies
    all_strategies = intervention_management.get_all_intervention_strategies(teacher_id)
    
    # Get student interventions
    interventions = intervention_management._STUDENT_INTERVENTIONS.copy()
    
    # Filter by scope
    if teacher_id:
        interventions = [i for i in interventions if i.get("applied_by") == teacher_id]
    
    # Calculate statistics
    stats = {
        "total_strategies": len(all_strategies),
        "active_strategies": len([s for s in all_strategies if s.get("is_active", True)]),
        "total_interventions": len(interventions),
        "completed_interventions": len([i for i in interventions if i.get("status") == "completed"]),
        "pending_interventions": len([i for i in interventions if i.get("status") == "pending"]),
        "category_distribution": {},
        "recent_interventions": sorted(interventions, key=lambda x: x.get("applied_at", ""), reverse=True)[:10]
    }
    
    # Category distribution
    for intervention in interventions:
        category = intervention.get("strategy_parameters", {}).get("focus_area", "unknown")
        stats["category_distribution"][category] = stats["category_distribution"].get(category, 0) + 1
    
    return ok(stats)

    project_id = payload.get("project_id")
    version = payload.get("version")
    submissions = load_submissions()
    record = get_target_record(submissions, project_id, version)
    if record is None:
        return err(400, "项目 ID 不存在，请检查")
    
    text = record["artifact_info"]["file_content"]
    analysis_text, text_digest = get_analysis_text(text)
    issues = record["system_output"]["consistency_issues"]
    score = record["system_output"]["initial_score"]
    fix_detail = build_fix_suggestions_detail(issues)
    next_step = generate_next_step_advice(
        artifact_content=text,
        issues=issues,
        initial_score=score,
        fix_suggestions_detail=fix_detail,
        text_digest=text_digest,
    )
    suggestion = str(next_step.get("content", "")).strip()
    if not suggestion:
        return err(500, "生成建议失败")
    return ok({
        "suggestion": suggestion,
        "llm_error": str(next_step.get("llm_error", "")).strip(),
        "grounding": next_step.get("grounding", {}) if isinstance(next_step.get("grounding", {}), dict) else {},
        "analysis_text_chars": len(analysis_text),
    })


@app.post("/feedback", summary="教师反馈与最终评分")
def feedback(payload: FeedbackRequest = Body(...)):
    submissions = load_submissions()
    record = get_target_record(submissions, payload.project_id, payload.version)
    if record is None:
        return err(400, "项目 ID 不存在，请检查")
    access_error = _ensure_teacher_record_access(
        record,
        actor_role=payload.actor_role,
        actor_user_id=payload.actor_user_id,
        action="teacher.feedback",
    )
    if access_error:
        return access_error
    score_summary = _apply_teacher_feedback_to_record(record, payload)
    ensure_metadata(record)
    save_submissions(submissions)
    artifact = record.get("artifact_info", {}) if isinstance(record.get("artifact_info", {}), dict) else {}
    student = record.get("student_info", {}) if isinstance(record.get("student_info", {}), dict) else {}
    _record_learning_trajectory(
        student_id=str(student.get("student_id", "")).strip(),
        student_name=str(student.get("name", "")).strip(),
        class_name=str(student.get("class", "")).strip(),
        project_id=payload.project_id,
        project_name=str(artifact.get("project_name", "")).strip(),
        version=int(artifact.get("version", 0) or 0),
        source_agent="teacher",
        workflow_mode="feedback",
        workflow_label="教师反馈",
        node_label="教师反馈",
        task_label="接收教师反馈",
        question="教师评分与反馈已写回",
        answer=str(payload.feedback_content or "").strip(),
        evidence=[
            *[f"{name} {float(value or 0.0):.2f}/10" for name, value in list(payload.dimension_scores.items())[:3] if str(name).strip()],
            f"最终总分 {float(payload.final_score or 0.0):.2f}",
        ],
        result_status="success",
        metadata=score_summary,
    )
    final_score = float(record.get("teacher_feedback", {}).get("final_score", 0) or 0)
    version = int(artifact.get("version", 0) or 0)
    project_name = str(artifact.get("project_name", "")).strip()
    student_id = str(student.get("student_id", "")).strip()
    _append_notification(
        audience="student",
        message=f"《{project_name}》V{version} 已收到教师反馈，评分已更新为 {final_score:.2f} 分。",
        event_type="teacher_feedback_updated",
        project_id=payload.project_id,
        version=version,
        student_id=student_id,
        project_name=project_name,
        metadata={
            "final_score": final_score,
            "feedback_time": str(record.get("teacher_feedback", {}).get("feedback_time", "")).strip(),
        },
    )
    for team_id in _find_team_ids_by_project(payload.project_id):
        _add_team_activity(
            team_id,
            "教师反馈更新",
            "teacher",
            f"《{project_name}》V{version} 已更新教师反馈，调整后总分 {final_score:.2f}",
            project_id=payload.project_id,
        )
    log_action("teacher", "feedback", "success", payload.project_id)
    return ok(
        {
            "project_id": payload.project_id,
            "version": int(record.get("artifact_info", {}).get("version", 0) or 0),
            "teacher_feedback": record.get("teacher_feedback", {}),
            "initial_score": record.get("system_output", {}).get("initial_score", {}),
            "score_summary": score_summary,
        },
        "反馈保存成功"
    )


@app.get("/submissions", summary="查询提交记录")
def get_submissions(
    class_name: Optional[str] = Query(default=None),
    score_min: float = Query(default=0.0),
    score_max: float = Query(default=100.0),
    has_high_risk: Optional[bool] = Query(default=None),
    has_feedback: Optional[bool] = Query(default=None),
    evidence_status: Optional[str] = Query(default=None)
):
    submissions = load_submissions()
    severity_rank = {"高": 0, "中高": 1, "中": 2, "低": 3}
    ordered = sorted(
        submissions,
        key=lambda row: (
            row["artifact_info"]["submit_time"],
            min([severity_rank.get(item.get("severity", "中"), 9) for item in row["system_output"].get("consistency_issues", [])] + [9])
        ),
        reverse=True
    )

    filtered = []
    for row in ordered:
        if class_name and row["student_info"]["class"] != class_name:
            continue
        score_data = row["system_output"]["initial_score"]
        total = score_data.get("weighted_total_100", score_data.get("weighted_total", 0) * 10)
        if total < score_min or total > score_max:
            continue
        high_risk = any(item.get("severity") == "高" for item in row["system_output"].get("consistency_issues", []))
        if has_high_risk is not None and high_risk != has_high_risk:
            continue
        feedback_ready = bool(row.get("teacher_feedback", {}).get("feedback_content"))
        if has_feedback is not None and feedback_ready != has_feedback:
            continue
        if evidence_status:
            statuses = [item.get("verify_status") for item in row.get("evidence_relation", [])]
            if evidence_status == "零证据" and statuses:
                continue
            if evidence_status in {"有效", "无效", "待补充"} and evidence_status not in statuses:
                continue
        filtered.append(row)

    summary = []
    for row in filtered:
        score_data = row["system_output"]["initial_score"]
        total = score_data.get("weighted_total_100", score_data.get("weighted_total", 0) * 10)
        high_risk_rules = [item.get("rule_id") for item in row["system_output"].get("consistency_issues", []) if item.get("severity") == "高"]
        tags = []
        if high_risk_rules:
            tags.append(f"{high_risk_rules[0]}异常")
        if not row.get("evidence_relation"):
            tags.append("零证据")
        if row.get("teacher_feedback", {}).get("final_score", 0) == 0:
            tags.append("待教师评分")
        summary.append(
            {
                "project_id": row["project_id"],
                "version": row["artifact_info"]["version"],
                "project_name": row["artifact_info"]["project_name"],
                "track": row["artifact_info"].get("track", ""),
                "student_name": row["student_info"]["name"],
                "class": row["student_info"]["class"],
                "submit_time": row["artifact_info"]["submit_time"],
                "initial_total": round(total, 2),
                "has_feedback": bool(row.get("teacher_feedback", {}).get("feedback_content")),
                "tags": ",".join(tags)
            }
        )
    return ok({"records": filtered, "summary": summary})


@app.get("/projects/list", summary="项目列表（按项目聚合）")
def list_projects(student_id: str = Query(default="")):
    submissions = load_submissions()
    scoped_project_ids = _student_accessible_project_ids(student_id)
    latest: Dict[str, Dict[str, Any]] = {}
    for row in submissions:
        project_id = str(row.get("project_id", "")).strip()
        if not project_id:
            continue
        row_student_id = str(row.get("student_info", {}).get("student_id", "")).strip()
        if student_id and row_student_id != str(student_id).strip() and project_id not in scoped_project_ids:
            continue
        artifact = row.get("artifact_info", {})
        student = row.get("student_info", {})
        output = row.get("system_output", {})
        try:
            version = int(artifact.get("version", 0) or 0)
        except Exception:
            version = 0
        submit_time = str(artifact.get("submit_time", ""))
        current = latest.get(project_id)
        if current is None or version > int(current.get("version", 0)) or (
            version == int(current.get("version", 0)) and submit_time > str(current.get("submit_time", ""))
        ):
            latest[project_id] = {
                "project_id": project_id,
                "project_name": str(artifact.get("project_name", "")),
                "project_type": _normalize_project_type(artifact.get("project_type", "")),
                "project_type_label": _project_type_label(artifact.get("project_type", "")),
                "version": version,
                "submit_time": submit_time,
                "student_name": str(student.get("name", "")),
                "student_id": str(student.get("student_id", "")),
                "class_name": str(student.get("class", "")),
                "weighted_total_100": float(output.get("initial_score", {}).get("weighted_total_100", 0) or 0),
            }
    rows = sorted(latest.values(), key=lambda item: (item.get("submit_time", ""), item.get("project_id", "")), reverse=True)
    return ok({"projects": rows, "count": len(rows)})


@app.get("/project_history/{project_id}", summary="查看项目历史版本")
def project_history(project_id: str, student_id: str = Query(default="")):
    submissions = load_submissions()
    rows = get_project_records(submissions, project_id)
    if not rows:
        return err(400, "项目 ID 不存在，请检查")
    if student_id:
        sid = str(student_id).strip()
        scoped_project_ids = _student_accessible_project_ids(sid)
        owner_ids = {
            str(item.get("student_info", {}).get("student_id", "")).strip()
            for item in rows
            if isinstance(item, dict)
        }
        if sid not in owner_ids and project_id not in scoped_project_ids:
            return err(403, "你没有查看该项目的权限")
    rows.sort(key=lambda item: item["artifact_info"]["version"])
    for row in rows:
        _attach_record_runtime_status(row)
    return ok(rows)


@app.post("/project/delete_version", summary="删除某项目某版本")
def delete_project_version(payload: DeleteProjectVersionRequest = Body(...)):
    project_id = payload.project_id.strip()
    if not project_id:
        return err(400, "项目ID不能为空")

    submissions = load_submissions()
    kept: List[Dict[str, Any]] = []
    deleted_count = 0
    for row in submissions:
        same_project = str(row.get("project_id", "")).strip() == project_id
        same_version = int(row.get("artifact_info", {}).get("version", 0) or 0) == payload.version
        if same_project and same_version:
            _cleanup_record_files(row)
            deleted_count += 1
            continue
        kept.append(row)

    if deleted_count == 0:
        return err(400, "指定项目版本不存在")

    save_submissions(kept)
    _cleanup_report_files(project_id, payload.version)
    if not any(str(item.get("project_id", "")).strip() == project_id for item in kept):
        shutil.rmtree(os.path.join(EVIDENCE_DIR, project_id), ignore_errors=True)
        shutil.rmtree(os.path.join(ARTIFACT_DIR, project_id), ignore_errors=True)
        _cleanup_report_files(project_id, None)
    log_action("teacher", "delete_project_version", "success", f"{project_id}:v{payload.version}")
    return ok({"project_id": project_id, "version": payload.version, "deleted_count": deleted_count}, "删除成功")


@app.post("/project/delete", summary="删除整个项目")
def delete_project(payload: DeleteProjectRequest = Body(...)):
    project_id = payload.project_id.strip()
    if not project_id:
        return err(400, "项目ID不能为空")
    submissions = load_submissions()
    rows = [item for item in submissions if str(item.get("project_id", "")).strip() == project_id]
    if not rows:
        return err(400, "项目ID不存在")

    for row in rows:
        _cleanup_record_files(row)
    kept = [item for item in submissions if str(item.get("project_id", "")).strip() != project_id]
    save_submissions(kept)

    shutil.rmtree(os.path.join(EVIDENCE_DIR, project_id), ignore_errors=True)
    shutil.rmtree(os.path.join(ARTIFACT_DIR, project_id), ignore_errors=True)
    _cleanup_report_files(project_id, None)

    log_action("teacher", "delete_project", "success", f"{project_id}:versions={len(rows)}")
    return ok({"project_id": project_id, "deleted_versions": len(rows)}, "删除成功")


@app.post("/student/delete_projects", summary="删除某学生的全部项目")
def delete_student_projects(payload: DeleteStudentProjectsRequest = Body(...)):
    student_id = payload.student_id.strip()
    student_name = payload.student_name.strip()
    if not student_id and not student_name:
        return err(400, "请至少提供student_id或student_name")

    submissions = load_submissions()
    kept: List[Dict[str, Any]] = []
    deleted_rows: List[Dict[str, Any]] = []
    for row in submissions:
        student = row.get("student_info", {})
        sid = str(student.get("student_id", "")).strip()
        sname = str(student.get("name", "")).strip()
        sid_match = bool(student_id) and sid == student_id
        sname_match = bool(student_name) and sname == student_name
        if sid_match or sname_match:
            deleted_rows.append(row)
            _cleanup_record_files(row)
            continue
        kept.append(row)

    if not deleted_rows:
        return err(400, "未找到匹配学生的项目数据")

    deleted_project_ids = sorted({str(row.get("project_id", "")).strip() for row in deleted_rows if str(row.get("project_id", "")).strip()})
    save_submissions(kept)
    for pid in deleted_project_ids:
        if any(str(item.get("project_id", "")).strip() == pid for item in kept):
            continue
        shutil.rmtree(os.path.join(EVIDENCE_DIR, pid), ignore_errors=True)
        shutil.rmtree(os.path.join(ARTIFACT_DIR, pid), ignore_errors=True)
        _cleanup_report_files(pid, None)

    log_action("teacher", "delete_student_projects", "success", f"student_id={student_id},student_name={student_name},projects={len(deleted_project_ids)}")
    return ok(
        {
            "student_id": student_id,
            "student_name": student_name,
            "deleted_records": len(deleted_rows),
            "deleted_projects": deleted_project_ids,
        },
        "删除成功"
    )


@app.post("/projects/clear_all", summary="一键删除全部项目数据")
def clear_all_projects(payload: ClearAllProjectsRequest = Body(...)):
    if payload.confirm.strip() != "DELETE_ALL":
        return err(400, "确认口令错误，请传入 DELETE_ALL")

    submissions = load_submissions()
    for row in submissions:
        _cleanup_record_files(row)
    save_submissions([])

    shutil.rmtree(EVIDENCE_DIR, ignore_errors=True)
    shutil.rmtree(ARTIFACT_DIR, ignore_errors=True)
    os.makedirs(EVIDENCE_DIR, exist_ok=True)
    os.makedirs(ARTIFACT_DIR, exist_ok=True)

    if os.path.isdir(REPORT_DIR):
        for name in os.listdir(REPORT_DIR):
            full = os.path.join(REPORT_DIR, name)
            if (
                name.startswith("project_export_")
                or name.startswith("trace_")
                or re.match(r"^[^/\\]+_v\d+$", name)
            ):
                try:
                    if os.path.isdir(full):
                        shutil.rmtree(full, ignore_errors=True)
                    elif os.path.isfile(full):
                        os.remove(full)
                except Exception:
                    pass

    _LEARNING_SESSIONS.clear()
    _PROJECT_COACH_SESSIONS.clear()
    _JUDGE_SESSIONS.clear()
    _TEACHER_AGENT_SESSIONS.clear()
    log_action("teacher", "clear_all_projects", "success", "all projects removed")
    return ok({"deleted_projects": True}, "已清空全部项目数据")


@app.post("/generate_template", summary="生成模板")
def generate_template(payload: GenerateTemplateRequest = Body(...)):
    template_pool = {
        "用户调研模板": {
            "访谈提纲": "### 用户访谈提纲\n1. 目标用户场景\n2. 当前替代方案\n3. 痛点强度与频率\n4. 支付意愿",
            "问卷结构": "### 问卷结构\n- 用户画像\n- 场景路径\n- 痛点强度\n- 支付意愿"
        },
        "商业计划书框架模板": {
            "标准BP结构": "### BP结构\n1. 问题\n2. 方案\n3. 市场\n4. 商业模式\n5. 财务\n6. 团队",
            "路演提纲": "### 路演提纲\n- 痛点\n- 方案\n- 验证\n- 增长\n- 财务"
        },
        "证据收集模板": {
            "证据链清单": "### 证据链清单\n- 访谈原始记录\n- 核心指标看板\n- 竞品对比矩阵\n- MVP验证结果",
            "验证实验模板": "### 验证实验模板\n- 假设\n- 实验设计\n- 样本量\n- 结果\n- 结论"
        }
    }
    template = template_pool.get(payload.template_category, {}).get(payload.template_name)
    if not template:
        return err(404, "未找到对应模板")
    return ok({"template_category": payload.template_category, "template_name": payload.template_name, "template": template})


@app.post("/backup", summary="手动备份")
def backup():
    files = backup_all(force=True)
    log_action("teacher", "manual_backup", "success", str(files))
    return ok(files, "备份完成")


@app.get("/system/data_health", summary="数据层健康检查")
def system_data_health():
    return ok(audit_data_health())


@app.get("/rubric/config", summary="读取评分维度与赛事模板配置")
def rubric_config():
    return ok(
        {
            "dimensions": scorer.rubric.get("dimensions", []),
            "competition_templates": get_competition_template_options(),
            "default_competition_template": normalize_competition_template(""),
        }
    )


@app.post("/kg_query/init", summary="初始化并导入图谱")
def kg_init():
    report = import_data_to_neo4j()
    return ok(report)


@app.post("/kg_query/import_award_materials", summary="导入手工Excel映射并注入知识库")
def kg_import_award_materials(payload: AwardImportRequest = Body(...)):
    report = import_award_materials(
        mapping_excel_path=payload.mapping_excel_path.strip()
    )
    try:
        sources = report.get("mapping_active_sources", [])
        if payload.auto_sync_neo4j and neo4j_config.is_connected() and isinstance(sources, list) and sources:
            neo4j_config.run_write("MATCH ()-[r]-() WHERE r.mapping_origin='award_mapping' DELETE r")
            neo4j_config.run_write("MATCH (n) WHERE n.mapping_origin='award_mapping' DETACH DELETE n")
            neo4j_config.run_write("MATCH ()-[r]-() WHERE r.mapping_origin='manual_excel' DELETE r")
            neo4j_config.run_write("MATCH (n) WHERE n.mapping_origin='manual_excel' DETACH DELETE n")
            neo4j_config.run_write("MATCH ()-[r]-() WHERE r.source_file IN $sources DELETE r", {"sources": sources})
            neo4j_config.run_write("MATCH (n) WHERE n.source_file IN $sources DETACH DELETE n", {"sources": sources})
            neo4j_config.run_write("MATCH (n) WHERE exists(n.name) AND n.name =~ '^[A-Za-z]+_[0-9]{3}$' DETACH DELETE n")
            report["neo4j_sync"] = import_data_to_neo4j()
            if isinstance(report.get("neo4j_sync"), dict):
                report["neo4j_sync"]["cleared_sources"] = sources
        else:
            report["neo4j_sync"] = {"connected": neo4j_config.is_connected(), "skipped": True, "reason": "auto_sync_neo4j=false或无活跃source"}
    except Exception as exc:
        report["neo4j_sync"] = {"connected": False, "error": str(exc)}
    try:
        query_client.refresh_local_cache()
    except Exception:
        pass
    try:
        refresh_learning_kb()
    except Exception:
        pass
    log_action(
        "system",
        "import_award_materials",
        "success",
        f"processed={report.get('processed_count', 0)},accepted={report.get('accepted_count', 0)},rejected={report.get('rejected_count', 0)}"
    )
    return ok(report, "导入完成")


@app.post("/kg_query/import_award_corpus", summary="直接从本地案例语料重建并注入知识库")
def kg_import_award_corpus(payload: AwardCorpusImportRequest = Body(...)):
    report = import_award_local_corpus(index_path=payload.index_path.strip())
    try:
        sources = report.get("active_sources", [])
        if payload.auto_sync_neo4j and neo4j_config.is_connected() and isinstance(sources, list) and sources:
            neo4j_config.run_write("MATCH ()-[r]-() WHERE r.mapping_origin='organized_local_text' DELETE r")
            neo4j_config.run_write("MATCH (n) WHERE n.mapping_origin='organized_local_text' DETACH DELETE n")
            neo4j_config.run_write("MATCH ()-[r]-() WHERE r.source_file IN $sources DELETE r", {"sources": sources})
            neo4j_config.run_write("MATCH (n) WHERE n.source_file IN $sources DETACH DELETE n", {"sources": sources})
            report["neo4j_sync"] = import_data_to_neo4j()
            if isinstance(report.get("neo4j_sync"), dict):
                report["neo4j_sync"]["cleared_sources"] = sources
        else:
            report["neo4j_sync"] = {"connected": neo4j_config.is_connected(), "skipped": True, "reason": "auto_sync_neo4j=false或无活跃source"}
    except Exception as exc:
        report["neo4j_sync"] = {"connected": False, "error": str(exc)}
    try:
        query_client.refresh_local_cache()
    except Exception:
        pass
    try:
        refresh_learning_kb()
    except Exception:
        pass
    log_action(
        "system",
        "import_award_corpus",
        "success",
        f"projects={report.get('project_count', 0)},materials={report.get('material_count', 0)}"
    )
    return ok(report, "本地案例库导入完成")


@app.post("/kg_query/manual_mapping_template", summary="生成手工映射Excel模板")
def kg_manual_mapping_template(payload: ManualTemplateRequest = Body(...)):
    path = create_manual_mapping_template(payload.output_path.strip())
    if not path:
        return err(500, "模板生成失败，请检查pandas/openpyxl依赖")
    return ok({"template_path": path}, "模板生成完成")


@app.post("/kg_query/validate_award_mapping_excel", summary="校验手工映射Excel结构")
def kg_validate_award_mapping_excel(payload: AwardMappingValidateRequest = Body(...)):
    report = _build_award_mapping_validation_report(payload.mapping_excel_path.strip())
    if not report.get("ok", False):
        return {"code": 400, "msg": "Excel结构校验未通过", "data": report}
    return ok(report, "Excel结构校验通过")


@app.get("/kg_query/unified_report", summary="读取统一知识图谱构建报告")
def kg_unified_report(force: bool = Query(default=False)):
    return ok(ensure_unified_graph_assets(force=force))


@app.get("/kg_query/node", summary="节点查询")
def kg_query_node(node_type: str, name: str, track: Optional[str] = None):
    return ok(cached(f"kg_node::{node_type}::{name}::{track}", 180, lambda: query_client.query_node(node_type, name, track)))


@app.get("/kg_query/relation", summary="关系查询")
def kg_query_relation(name: str, relation_type: Optional[str] = None, track: Optional[str] = None):
    return ok(cached(f"kg_rel::{name}::{relation_type}::{track}", 180, lambda: query_client.query_relation(name, relation_type, track)))


@app.get("/kg_query/multi", summary="多关系联合查询")
def kg_query_multi(name: str, track: Optional[str] = None):
    return ok(cached(f"kg_multi::{name}::{track}", 180, lambda: query_client.query_multi_relation(name, track)))


@app.get("/kg_query/rubric", summary="评分项查询")
def kg_query_rubric(name: str, track: Optional[str] = None):
    return ok(cached(f"kg_rubric::{name}::{track}", 180, lambda: query_client.query_rubric(name, track)))


@app.get("/kg_query/case", summary="案例查询")
def kg_query_case(name: str, track: Optional[str] = None):
    return ok(cached(f"kg_case::{name}::{track}", 180, lambda: query_client.query_case(name, track)))


@app.get("/kg_query/evidence", summary="证据查询")
def kg_query_evidence(name: str, track: Optional[str] = None):
    return ok(cached(f"kg_evidence::{name}::{track}", 180, lambda: query_client.query_evidence(name, track)))


@app.get("/kg_query/task", summary="任务查询")
def kg_query_task(mistake_name: str, track: Optional[str] = None):
    return ok(cached(f"kg_task::{mistake_name}::{track}", 180, lambda: query_client.query_tasks_for_mistake(mistake_name, track)))


def _export_single_project(project_id: str, version: Optional[int] = None) -> Dict[str, Any]:
    submissions = load_submissions()
    record = get_target_record(submissions, project_id, version)
    if record is None:
        return {"code": 400, "msg": "项目 ID 不存在，请检查", "zip_path": ""}

    export_base = os.path.join(REPORT_DIR, f"{project_id}_v{record['artifact_info']['version']}")
    os.makedirs(export_base, exist_ok=True)
    with open(os.path.join(export_base, "project_record.json"), "w", encoding="utf-8") as file:
        json.dump(record, file, ensure_ascii=False, indent=2)

    render_hypergraph_png(
        project_id=f"{project_id}_v{record['artifact_info']['version']}",
        text=record["artifact_info"]["file_content"],
        issues=record["system_output"]["consistency_issues"],
        target_path=os.path.join(export_base, "hypergraph.png")
    )
    for dimension in record["system_output"]["initial_score"].get("dimension_scores", {}).keys():
        trace = build_evidence_trace(record, dimension)
        export_trace_excel(trace, os.path.join(export_base, f"trace_{dimension}.xlsx"))
        export_trace_pdf(trace, os.path.join(export_base, f"trace_{dimension}.pdf"))

    zip_path = os.path.join(REPORT_DIR, f"project_export_{project_id}_v{record['artifact_info']['version']}.zip")
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zip_file:
        for root, _dirs, files in os.walk(export_base):
            for name in files:
                full = os.path.join(root, name)
                zip_file.write(full, arcname=os.path.relpath(full, export_base))
    return {"code": 200, "msg": "ok", "zip_path": zip_path}


@app.post("/export_project/{project_id}", summary="导出单项目数据包")
def export_project(project_id: str, version: Optional[int] = Body(default=None, embed=True)):
    result = _export_single_project(project_id, version)
    if result["code"] != 200:
        return err(result["code"], result["msg"])
    return ok({"zip_path": result["zip_path"]})


@app.post("/export_projects_batch", summary="批量导出项目数据")
def export_projects_batch(payload: ExportBatchRequest = Body(...)):
    items = []
    for project_id in payload.project_ids:
        result = _export_single_project(project_id, None)
        items.append({"project_id": project_id, "code": result["code"], "zip_path": result.get("zip_path", "")})
    return ok({"items": items})

@app.get("/statistics", summary="获取基础统计分析")
def get_statistics():
    submissions = load_submissions()
    return ok(calculate_statistics(submissions))

@app.post("/generate_report", summary="生成自定义报告")
def generate_report(project_id: str, format: str = "json"):
    submissions = load_submissions()
    record = get_target_record(submissions, project_id, None)
    if not record:
        return err(404, "项目不存在")
    
    data = {
        "project_name": record["artifact_info"]["project_name"],
        "score": record["system_output"]["initial_score"]["weighted_total_100"]
    }
    
    if format == "json":
        return ok(ReportGenerator.generate_json(data))
    elif format == "excel":
        path = os.path.join(REPORT_DIR, f"{project_id}_report.xlsx")
        ReportGenerator.generate_excel([data], path)
        return FileResponse(path, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    elif format == "pdf":
        path = os.path.join(REPORT_DIR, f"{project_id}_report.pdf")
        ReportGenerator.generate_pdf(data, path)
        return FileResponse(path, media_type="application/pdf")
    return err(400, "不支持的格式")


@app.post("/mark_high_risk_batch", summary="批量标记高风险项目")
def mark_high_risk_batch(payload: MarkHighRiskBatchRequest = Body(...)):
    submissions = load_submissions()
    marked = []
    for project_id in payload.project_ids:
        rows = get_project_records(submissions, project_id)
        if not rows:
            continue
        latest = max(rows, key=lambda item: item["artifact_info"]["version"])
        latest["risk_tag"] = payload.mark
        ensure_metadata(latest)
        marked.append({"project_id": project_id, "version": latest["artifact_info"]["version"]})
    save_submissions(submissions)
    return ok({"marked": marked})


if __name__ == "__main__":
    ensure_storage()
    uvicorn.run(
        "app.api_enhanced:app",
        host=os.getenv("API_HOST", "0.0.0.0"),
        port=get_api_port(strict=True),
        reload=False,
        timeout_keep_alive=600,
    )
