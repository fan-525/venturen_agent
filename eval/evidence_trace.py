import json
import os
from datetime import datetime
from typing import Any, Dict, List, Optional

import pandas as pd

try:
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas
except Exception:  # pragma: no cover
    canvas = None
    A4 = None


def build_evidence_trace(record: Dict[str, Any], dimension: str) -> Dict[str, Any]:
    initial_score = record.get("system_output", {}).get("initial_score", {})
    trace_detail = initial_score.get("trace", {}).get(dimension, {})
    evidence_relations = record.get("evidence_relation", [])
    related_evidence = [item for item in evidence_relations if item.get("related_rubric") == dimension]
    issues = record.get("system_output", {}).get("consistency_issues", [])
    related_issues = [issue for issue in issues if dimension in issue.get("description", "") or dimension in issue.get("name", "")]

    trace = {
        "dimension": dimension,
        "project_id": record.get("project_id"),
        "score_trace": {
            "dimension_score": initial_score.get("dimension_scores", {}).get(dimension, 0.0),
            "detail": trace_detail
        },
        "kg_trace": {
            "rubric_item": trace_detail.get("kg_rubric", ""),
            "verify_standard": trace_detail.get("verify_standard", "")
        },
        "evidence_trace": related_evidence,
        "hypergraph_trace": related_issues,
        "artifact_trace": {
            "project_name": record.get("artifact_info", {}).get("project_name", ""),
            "version": record.get("artifact_info", {}).get("version", 1),
            "submit_time": record.get("artifact_info", {}).get("submit_time", "")
        }
    }
    return trace


def export_trace_excel(trace: Dict[str, Any], output_path: str) -> str:
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    rows = []
    for evidence in trace.get("evidence_trace", []):
        rows.append(
            {
                "project_id": trace.get("project_id"),
                "dimension": trace.get("dimension"),
                "evidence_id": evidence.get("evidence_id"),
                "evidence_type": evidence.get("evidence_type"),
                "verify_status": evidence.get("verify_status"),
                "verify_result": evidence.get("verify_result")
            }
        )
    if not rows:
        rows.append(
            {
                "project_id": trace.get("project_id"),
                "dimension": trace.get("dimension"),
                "evidence_id": "",
                "evidence_type": "",
                "verify_status": "无",
                "verify_result": "该维度暂无证据"
            }
        )
    pd.DataFrame(rows).to_excel(output_path, index=False)
    return output_path


def export_trace_pdf(trace: Dict[str, Any], output_path: str) -> str:
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    if canvas is None or A4 is None:
        with open(output_path, "w", encoding="utf-8") as file:
            file.write(json.dumps(trace, ensure_ascii=False, indent=2))
        return output_path

    pdf = canvas.Canvas(output_path, pagesize=A4)
    width, height = A4
    y = height - 40
    lines = [
        f"Evidence Trace Report - {datetime.now().isoformat()}",
        f"Project: {trace.get('project_id')}",
        f"Dimension: {trace.get('dimension')}",
        f"Score: {trace.get('score_trace', {}).get('dimension_score', 0)}",
        f"KG Rubric: {trace.get('kg_trace', {}).get('rubric_item', '')}",
        f"Verify Standard: {trace.get('kg_trace', {}).get('verify_standard', '')}",
        "Evidence Items:"
    ]
    for item in trace.get("evidence_trace", []):
        lines.append(
            f"- {item.get('evidence_id')} | {item.get('evidence_type')} | {item.get('verify_status')} | {item.get('verify_result', '')}"
        )
    if len(trace.get("evidence_trace", [])) == 0:
        lines.append("- no evidence")

    for line in lines:
        pdf.drawString(30, y, line[:100])
        y -= 16
        if y < 50:
            pdf.showPage()
            y = height - 40
    pdf.save()
    return output_path
