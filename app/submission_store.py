import json
import os
import sqlite3
import threading
import time
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

DATA_DIR = "./data"
SUBMISSIONS_SNAPSHOT_PATH = os.path.join(DATA_DIR, "submissions.json")
SUBMISSION_DB_PATH = os.path.join(DATA_DIR, "venture_agent.db")

_LOCK = threading.Lock()


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(SUBMISSION_DB_PATH, timeout=30, check_same_thread=False)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")
    return conn


def _write_snapshot(submissions: List[Dict[str, Any]]) -> None:
    os.makedirs(DATA_DIR, exist_ok=True)
    with open(SUBMISSIONS_SNAPSHOT_PATH, "w", encoding="utf-8") as file:
        json.dump(submissions, file, ensure_ascii=False, indent=2)


def _read_snapshot() -> List[Dict[str, Any]]:
    if not os.path.exists(SUBMISSIONS_SNAPSHOT_PATH):
        return []
    try:
        with open(SUBMISSIONS_SNAPSHOT_PATH, "r", encoding="utf-8") as file:
            data = json.load(file)
        return data if isinstance(data, list) else []
    except Exception:
        return []


def _normalize_version(item: Dict[str, Any]) -> int:
    try:
        return int(item.get("artifact_info", {}).get("version", 0) or 0)
    except Exception:
        return 0


def _json_dumps(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, default=str)


def _json_loads(value: Any, fallback: Any) -> Any:
    raw = str(value or "").strip()
    if not raw:
        return fallback
    try:
        return json.loads(raw)
    except Exception:
        return fallback


def _rebuild_table_from_list(conn: sqlite3.Connection, submissions: List[Dict[str, Any]]) -> None:
    cursor = conn.cursor()
    cursor.execute("DELETE FROM submissions")
    rows = []
    for item in submissions:
        project_id = str(item.get("project_id", "")).strip()
        version = _normalize_version(item)
        if not project_id or version <= 0:
            continue
        submit_time = str(item.get("artifact_info", {}).get("submit_time", "")).strip()
        payload = json.dumps(item, ensure_ascii=False)
        rows.append((project_id, version, submit_time, payload, _now_iso()))
    if rows:
        cursor.executemany(
            """
            INSERT INTO submissions(project_id, version, submit_time, payload, updated_at)
            VALUES(?,?,?,?,?)
            """,
            rows,
        )
    conn.commit()


def _load_from_conn(conn: sqlite3.Connection) -> List[Dict[str, Any]]:
    rows = conn.execute(
        """
        SELECT payload FROM submissions
        ORDER BY submit_time ASC, project_id ASC, version ASC
        """
    ).fetchall()
    result: List[Dict[str, Any]] = []
    for row in rows:
        try:
            parsed = json.loads(row[0])
        except Exception:
            continue
        if isinstance(parsed, dict):
            result.append(parsed)
    return result


def _upsert_submit_task(conn: sqlite3.Connection, task_data: Dict[str, Any]) -> None:
    payload = task_data.get("payload")
    result = task_data.get("result")
    conn.execute(
        """
        INSERT INTO submit_tasks(
            task_id,
            status,
            progress,
            created_at,
            started_at,
            finished_at,
            created_at_ts,
            finished_at_ts,
            payload,
            result,
            error,
            updated_at
        )
        VALUES(?,?,?,?,?,?,?,?,?,?,?,?)
        ON CONFLICT(task_id) DO UPDATE SET
            status=excluded.status,
            progress=excluded.progress,
            created_at=excluded.created_at,
            started_at=excluded.started_at,
            finished_at=excluded.finished_at,
            created_at_ts=excluded.created_at_ts,
            finished_at_ts=excluded.finished_at_ts,
            payload=excluded.payload,
            result=excluded.result,
            error=excluded.error,
            updated_at=excluded.updated_at
        """,
        (
            str(task_data.get("task_id", "")).strip(),
            str(task_data.get("status", "queued")).strip() or "queued",
            str(task_data.get("progress", "")).strip(),
            str(task_data.get("created_at", "")).strip(),
            str(task_data.get("started_at", "")).strip(),
            str(task_data.get("finished_at", "")).strip(),
            float(task_data.get("created_at_ts", 0.0) or 0.0),
            float(task_data.get("finished_at_ts", 0.0) or 0.0),
            _json_dumps(payload) if payload is not None else "",
            _json_dumps(result) if result is not None else "",
            str(task_data.get("error", "")).strip(),
            _now_iso(),
        ),
    )


def _row_to_submit_task(row: sqlite3.Row) -> Dict[str, Any]:
    payload = _json_loads(row["payload"], None)
    if payload is not None and not isinstance(payload, dict):
        payload = None
    result = _json_loads(row["result"], None)
    if result is not None and not isinstance(result, dict):
        result = None
    return {
        "task_id": str(row["task_id"] or "").strip(),
        "status": str(row["status"] or "").strip() or "queued",
        "progress": str(row["progress"] or "").strip(),
        "created_at": str(row["created_at"] or "").strip(),
        "started_at": str(row["started_at"] or "").strip(),
        "finished_at": str(row["finished_at"] or "").strip(),
        "created_at_ts": float(row["created_at_ts"] or 0.0),
        "finished_at_ts": float(row["finished_at_ts"] or 0.0),
        "payload": payload,
        "result": result,
        "error": str(row["error"] or "").strip(),
    }


def _extract_submit_task_file_paths(payload: Any) -> List[str]:
    if not isinstance(payload, dict):
        return []
    result: List[str] = []
    file_path = str(payload.get("uploaded_file_path", "")).strip()
    if file_path:
        result.append(file_path)
    return result


def ensure_submission_store() -> None:
    os.makedirs(DATA_DIR, exist_ok=True)
    with _LOCK:
        with _connect() as conn:
            conn.row_factory = sqlite3.Row
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS submissions(
                    project_id TEXT NOT NULL,
                    version INTEGER NOT NULL,
                    submit_time TEXT NOT NULL DEFAULT '',
                    payload TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY(project_id, version)
                )
                """
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_submissions_submit_time ON submissions(submit_time)"
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS submit_tasks(
                    task_id TEXT NOT NULL PRIMARY KEY,
                    status TEXT NOT NULL,
                    progress TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL DEFAULT '',
                    started_at TEXT NOT NULL DEFAULT '',
                    finished_at TEXT NOT NULL DEFAULT '',
                    created_at_ts REAL NOT NULL DEFAULT 0,
                    finished_at_ts REAL NOT NULL DEFAULT 0,
                    payload TEXT NOT NULL DEFAULT '',
                    result TEXT NOT NULL DEFAULT '',
                    error TEXT NOT NULL DEFAULT '',
                    updated_at TEXT NOT NULL
                )
                """
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_submit_tasks_finished_at_ts ON submit_tasks(finished_at_ts)"
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_submit_tasks_status ON submit_tasks(status)"
            )
            conn.commit()

            count = conn.execute("SELECT COUNT(1) FROM submissions").fetchone()[0]
            if count == 0:
                snapshot = _read_snapshot()
                if snapshot:
                    _rebuild_table_from_list(conn, snapshot)
                else:
                    _write_snapshot([])
            elif not os.path.exists(SUBMISSIONS_SNAPSHOT_PATH):
                current = _load_from_conn(conn)
                _write_snapshot(current)


def load_submissions() -> List[Dict[str, Any]]:
    ensure_submission_store()
    with _LOCK:
        with _connect() as conn:
            return _load_from_conn(conn)


def save_submissions(submissions: List[Dict[str, Any]]) -> None:
    ensure_submission_store()
    with _LOCK:
        with _connect() as conn:
            _rebuild_table_from_list(conn, submissions if isinstance(submissions, list) else [])
    _write_snapshot(submissions if isinstance(submissions, list) else [])


def create_submit_task(task_data: Dict[str, Any]) -> None:
    ensure_submission_store()
    with _LOCK:
        with _connect() as conn:
            _upsert_submit_task(conn, task_data if isinstance(task_data, dict) else {})
            conn.commit()


def get_submit_task(task_id: str) -> Optional[Dict[str, Any]]:
    current_id = str(task_id or "").strip()
    if not current_id:
        return None
    ensure_submission_store()
    with _LOCK:
        with _connect() as conn:
            conn.row_factory = sqlite3.Row
            row = conn.execute(
                """
                SELECT
                    task_id,
                    status,
                    progress,
                    created_at,
                    started_at,
                    finished_at,
                    created_at_ts,
                    finished_at_ts,
                    payload,
                    result,
                    error
                FROM submit_tasks
                WHERE task_id = ?
                """,
                (current_id,),
            ).fetchone()
    return _row_to_submit_task(row) if row else None


def update_submit_task(task_id: str, **updates: Any) -> Optional[Dict[str, Any]]:
    current_id = str(task_id or "").strip()
    if not current_id:
        return None
    ensure_submission_store()
    with _LOCK:
        with _connect() as conn:
            conn.row_factory = sqlite3.Row
            row = conn.execute(
                """
                SELECT
                    task_id,
                    status,
                    progress,
                    created_at,
                    started_at,
                    finished_at,
                    created_at_ts,
                    finished_at_ts,
                    payload,
                    result,
                    error
                FROM submit_tasks
                WHERE task_id = ?
                """,
                (current_id,),
            ).fetchone()
            if row is None:
                return None
            task = _row_to_submit_task(row)
            task.update(updates)
            _upsert_submit_task(conn, task)
            conn.commit()
    return task


def cleanup_submit_tasks(ttl_seconds: int) -> List[str]:
    ensure_submission_store()
    current_ts = time.time()
    max_age = max(0, int(ttl_seconds or 0))
    file_paths: List[str] = []
    with _LOCK:
        with _connect() as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute(
                """
                SELECT task_id, payload
                FROM submit_tasks
                WHERE finished_at_ts > 0 AND finished_at_ts <= ?
                """,
                (current_ts - max_age,),
            ).fetchall()
            for row in rows:
                payload = _json_loads(row["payload"], None)
                file_paths.extend(_extract_submit_task_file_paths(payload))
            conn.executemany(
                "DELETE FROM submit_tasks WHERE task_id = ?",
                [(str(row["task_id"] or "").strip(),) for row in rows if str(row["task_id"] or "").strip()],
            )
            conn.commit()
    return file_paths


def mark_incomplete_submit_tasks_failed(reason: str) -> int:
    ensure_submission_store()
    finished_at = _now_iso()
    finished_at_ts = time.time()
    with _LOCK:
        with _connect() as conn:
            cursor = conn.execute(
                """
                UPDATE submit_tasks
                SET
                    status = 'failed',
                    progress = ?,
                    error = ?,
                    finished_at = ?,
                    finished_at_ts = ?,
                    updated_at = ?
                WHERE status IN ('queued', 'running')
                """,
                (
                    "任务因服务重启中断",
                    str(reason or "服务重启导致任务中断").strip(),
                    finished_at,
                    finished_at_ts,
                    _now_iso(),
                ),
            )
            conn.commit()
            return int(cursor.rowcount or 0)
