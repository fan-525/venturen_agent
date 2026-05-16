import json
import pandas as pd
from io import BytesIO
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas
from typing import List, Dict, Any

class ReportGenerator:
    @staticmethod
    def generate_json(data: Dict[str, Any]) -> str:
        return json.dumps(data, ensure_ascii=False, indent=2)

    @staticmethod
    def generate_excel(data: List[Dict[str, Any]], output_path: str):
        df = pd.DataFrame(data)
        df.to_excel(output_path, index=False)

    @staticmethod
    def generate_pdf(data: Dict[str, Any], output_path: str):
        c = canvas.Canvas(output_path, pagesize=letter)
        c.drawString(100, 750, f"Project Report: {data.get('project_name', 'N/A')}")
        c.drawString(100, 730, f"Score: {data.get('score', 'N/A')}")
        c.save()

def calculate_statistics(submissions: List[Dict[str, Any]]) -> Dict[str, Any]:
    scores = [item.get("system_output", {}).get("initial_score", {}).get("weighted_total_100", 0) for item in submissions]
    if not scores:
        return {"average_score": 0, "trend": []}
    
    avg_score = sum(scores) / len(scores)
    # 假设按提交时间排序
    trend = [{"time": item.get("artifact_info", {}).get("submit_time"), "score": item.get("system_output", {}).get("initial_score", {}).get("weighted_total_100", 0)} for item in submissions]
    
    return {
        "average_score": round(avg_score, 2),
        "trend": trend
    }
