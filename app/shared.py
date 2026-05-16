"""
共享工具函数和全局变量
"""
import json
import os
import re
import shutil
import time
import zipfile
from datetime import datetime, timedelta, timezone
from io import BytesIO
from typing import Any, Dict, List, Optional

import pandas as pd
from docx import Document
from dotenv import load_dotenv
from pptx import Presentation
from app.submission_store import (
    SUBMISSION_DB_PATH,
    SUBMISSIONS_SNAPSHOT_PATH,
    ensure_submission_store,
    load_submissions as db_load_submissions,
    save_submissions as db_save_submissions,
)

try:
    import fitz
except Exception:  # pragma: no cover
    fitz = None

load_dotenv()

CN_TZ = timezone(timedelta(hours=8))
DATA_DIR = "./data"
SUBMISSIONS_PATH = SUBMISSIONS_SNAPSHOT_PATH
EVIDENCE_DIR = os.path.join(DATA_DIR, "evidence")
KG_DATA_DIR = os.path.join(DATA_DIR, "kg_data")
ARTIFACT_DIR = os.path.join(DATA_DIR, "artifacts")
LOG_DIR = os.path.join(DATA_DIR, "log")
REPORT_DIR = os.path.join(DATA_DIR, "report")
BACKUP_DIR = os.path.join(DATA_DIR, "backup")
SYSTEM_LOG_PATH = os.path.join(LOG_DIR, "system_log.log")
SCHEMA_VERSION = "2.0"
MAX_UPLOAD_SIZE = 100 * 1024 * 1024
SEVERITY_RANK = {"高": 0, "中高": 1, "中": 2, "低": 3}

_CACHE: Dict[str, Dict[str, Any]] = {}
_LEARNING_SESSIONS: Dict[str, List[Dict[str, str]]] = {}
LEARNING_HISTORY_MAX_TURNS = 40


def now_iso() -> str:
    return datetime.now(CN_TZ).isoformat()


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
    ensure_submission_store()
    if not os.path.exists(SYSTEM_LOG_PATH):
        with open(SYSTEM_LOG_PATH, "w", encoding="utf-8") as file:
            file.write("")


def log_action(actor: str, action: str, result: str, detail: str = "") -> None:
    ensure_storage()
    line = f"{now_iso()} | actor={actor} | action={action} | result={result} | detail={detail}\n"
    with open(SYSTEM_LOG_PATH, "a", encoding="utf-8") as file:
        file.write(line)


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
    return db_load_submissions()


def save_submissions(submissions: List[Dict[str, Any]]) -> None:
    ensure_storage()
    db_save_submissions(submissions)


def build_signature(student_id: str, project_name: str) -> str:
    return f"{student_id.strip().lower()}::{project_name.strip().lower()}"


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


def backup_all(force: bool = False) -> Dict[str, str]:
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


def extract_file_text(filename: str, content: bytes) -> str:
    suffix = filename.split(".")[-1].lower()
    if suffix in {"txt", "md", "json", "csv"}:
        return content.decode("utf-8", errors="ignore")
    if suffix == "pdf" and fitz is not None:
        doc = fitz.open(stream=content, filetype="pdf")
        return "\n".join(page.get_text() for page in doc)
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
