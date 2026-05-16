import json
import re
import shutil
from pathlib import Path
from typing import Dict, List, Optional, Tuple


INDEX_PATH = Path("data/corpus/award_materials_index.json")
TEXT_ROOT = Path("data/corpus/award_materials_text")
COMPETITION_DIRS = ("互联网+", "挑战杯", "创新创业", "世纪杯")
STANDARD_MATERIALS = ("business_plan", "pitch_ppt", "research_report")
MATERIAL_ALIASES = {
    "businessplan": "business_plan",
    "business_plan": "business_plan",
    "bp": "business_plan",
    "pitchppt": "pitch_ppt",
    "pitch_ppt": "pitch_ppt",
    "ppt": "pitch_ppt",
    "researchreport": "research_report",
    "research_report": "research_report",
    "research": "research_report",
    "report": "research_report",
}


def clean_text(value: str) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip()


def normalize_name(value: str) -> str:
    text = clean_text(value)
    text = re.sub(r"[\\/:*?\"<>|]", "_", text)
    return text or "未命名项目"


def canonical_material_name(value: str) -> str:
    text = clean_text(value).lower()
    normalized = re.sub(r"[^a-z_]", "", text)
    return MATERIAL_ALIASES.get(normalized, text)


def parse_project_name_from_content(content: str) -> str:
    match = re.search(r"\[项目名称\]\s*(.+?)(?:\n|$)", str(content or ""), flags=re.S)
    return clean_text(match.group(1)) if match else ""


def infer_competition_from_row(row: Dict) -> str:
    source_file = clean_text(row.get("source_file", ""))
    for competition in COMPETITION_DIRS:
        if source_file.startswith(f"{competition}/") or competition in source_file:
            return competition
    return "创新创业"


def infer_track(summary: str, concepts: List[str], project_name: str) -> str:
    text = " ".join([clean_text(summary), clean_text(project_name)] + [clean_text(item) for item in concepts])
    if any(token in text for token in ["校园", "宿舍", "大学", "高校"]):
        return "校园服务"
    if any(token in text for token in ["文旅", "文博", "非遗", "演出", "表演"]):
        return "文化文旅"
    if any(token in text for token in ["会展", "交互", "数字空间"]):
        return "数字文创"
    if any(token in text for token in ["医疗", "陪诊", "健康"]):
        return "医疗健康"
    if any(token in text for token in ["物流", "快递", "配送"]):
        return "智慧物流"
    return "未分类"


def infer_tags(summary: str, concepts: List[str]) -> Tuple[List[str], List[str], List[str], List[str]]:
    cleaned = clean_text(summary)
    keywords: List[str] = []
    for item in concepts[:8]:
        text = clean_text(item)
        if text and text not in keywords:
            keywords.append(text)
    chapter_tags = ["用户画像", "问题场景", "市场规模", "收入模型", "成本结构", "调研证据", "路演表达"]
    scene_tags: List[str] = []
    for key, label in {
        "校园": "校园场景",
        "乡村": "乡村场景",
        "文旅": "文旅场景",
        "文博": "文博场景",
        "会展": "会展场景",
        "表演": "数字表演场景",
        "医疗": "医疗场景",
        "快递": "物流场景",
    }.items():
        if key in cleaned and label not in scene_tags:
            scene_tags.append(label)
    evidence_tags = ["访谈原话", "市场规模", "收入模型", "成本结构"]
    return keywords[:12], chapter_tags, scene_tags[:5], evidence_tags


def infer_sections(summary: str, concepts: List[str]) -> Dict[str, str]:
    concept_line = "、".join([clean_text(item) for item in concepts if clean_text(item)][:8]) or "待补充"
    cleaned = clean_text(summary)
    risk_hint = cleaned or "当前材料仍需补齐更扎实的证据、资源和商业链路。"
    return {
        "项目概述": cleaned or "待补充项目简介。",
        "关键词": concept_line,
        "问题场景": cleaned or "待补充问题场景。",
        "核心方案": "请结合原始 BP/PPT 补充：产品或服务如何解决目标用户问题，核心功能是什么。",
        "证据与进展": "请补充：用户访谈、落地案例、合作意向、测试数据、订单或样本量。",
        "商业模式": "请补充：客户是谁、谁付费、收入来源、成本结构、回款周期。",
        "风险与短板": risk_hint,
        "可参考位置": "建议后续补充：用户画像、市场规模、收入模型、成本结构、调研证据、路演表达。",
    }


def render_business_plan(row: Dict) -> str:
    project_name = clean_text(row.get("project_name", ""))
    award_level = clean_text(row.get("award_level", "")) or "未知"
    summary = clean_text(row.get("summary", ""))
    concepts = row.get("concepts", []) if isinstance(row.get("concepts", []), list) else []
    sections = infer_sections(summary, concepts)
    lines = [
        "[项目名称]",
        project_name or "未命名项目",
        "",
        "[材料类型]",
        "business_plan",
        "",
        "[获奖情况]",
        award_level,
        "",
    ]
    for title, body in sections.items():
        lines.extend(["[章节]", title, body, ""])
    return "\n".join(lines).strip() + "\n"


def render_pitch_ppt(row: Dict) -> str:
    project_name = clean_text(row.get("project_name", ""))
    summary = clean_text(row.get("summary", ""))
    lines = [
        "[项目名称]",
        project_name or "未命名项目",
        "",
        "[材料类型]",
        "pitch_ppt",
        "",
        "[页面]",
        "一句话价值主张",
        f"围绕“{project_name or '当前项目'}”这类问题，核心价值是把问题场景、解决方式和落地收益压缩成一句话讲清楚。",
        "",
        "[页面]",
        "痛点与场景",
        summary or "请补充路演页里最能打动评委的痛点场景。",
        "",
        "[页面]",
        "用户与市场",
        "建议补充：核心用户是谁、可服务市场有多大、初期能拿下哪一层。",
        "",
        "[页面]",
        "核心方案",
        "建议补充：你的关键产品能力、服务流程和差异化优势。",
        "",
        "[页面]",
        "竞争优势",
        "建议补充 3 条：为什么你的方案比现有替代方式更快、更稳或更低成本。",
        "",
        "[页面]",
        "商业模式",
        "建议补充：谁付费、如何收费、为什么愿意持续买单。",
        "",
        "[页面]",
        "关键数据",
        "建议补充：样本量、市场口径、试点反馈、收入与成本等可直接答辩引用的数据。",
        "",
        "[页面]",
        "阶段成果",
        "建议补充：已完成的验证、合作、测试、订单、原型或路演成果。",
        "",
        "[页面]",
        "团队与分工",
        "建议补充：团队角色、核心能力和目前分工。",
        "",
        "[页面]",
        "下一步计划",
        "建议补充：未来 30-90 天准备推进的 3-5 条关键动作。",
        "",
    ]
    return "\n".join(lines).strip() + "\n"


def render_research_report(row: Dict) -> str:
    project_name = clean_text(row.get("project_name", ""))
    summary = clean_text(row.get("summary", ""))
    lines = [
        "[项目名称]",
        project_name or "未命名项目",
        "",
        "[材料类型]",
        "research_report",
        "",
        "[章节]",
        "调研目标",
        f"围绕“{project_name or '当前项目'}”，本轮最该验证的是：问题是否真实存在、结论是否被样本支撑、方案是否真正有可行性。",
        "",
        "[章节]",
        "调研方法",
        "建议补充：访谈、问卷、观察、二手资料至少 2 种方法，并写清样本来源。",
        "",
        "[章节]",
        "样本结构",
        "建议补充：样本量、样本类型、年级/行业/地区/岗位分布等。",
        "",
        "[章节]",
        "关键发现",
        summary or "请补充本轮真正能站住的 3-5 条结论。",
        "",
        "[章节]",
        "代表性原话",
        "建议补充：至少 3-4 条访谈原话，不要只写概括性判断。",
        "",
        "[章节]",
        "暂时不能下结论的地方",
        "建议补充：哪些地方证据不足、样本偏窄、还不能直接下判断。",
        "",
        "[章节]",
        "下一轮最小补证任务",
        "建议补充：接下来 1 周最小可执行的补样本、补数据、补验证动作。",
        "",
        "[章节]",
        "研究结论的边界",
        "建议补充：这些结论只适用于哪些人群、哪些场景，不应过度外推。",
        "",
    ]
    return "\n".join(lines).strip() + "\n"


def load_index_rows() -> List[Dict]:
    if not INDEX_PATH.exists():
        return []
    payload = json.loads(INDEX_PATH.read_text(encoding="utf-8"))
    return payload if isinstance(payload, list) else []


def ensure_competition_roots() -> None:
    TEXT_ROOT.mkdir(parents=True, exist_ok=True)
    for folder in COMPETITION_DIRS:
        (TEXT_ROOT / folder).mkdir(parents=True, exist_ok=True)


def move_unclassified_project_dirs() -> None:
    for item in list(TEXT_ROOT.iterdir()):
        if not item.is_dir() or item.name in COMPETITION_DIRS:
            continue
        target_dir = TEXT_ROOT / "创新创业" / normalize_name(item.name)
        target_dir.parent.mkdir(parents=True, exist_ok=True)
        if target_dir.exists():
            for child in list(item.iterdir()):
                destination = target_dir / child.name
                if destination.exists():
                    destination.unlink()
                shutil.move(str(child), str(destination))
            item.rmdir()
        else:
            shutil.move(str(item), str(target_dir))


def row_folder_name(row: Dict) -> str:
    source_file = clean_text(row.get("source_file", ""))
    if "/" in source_file:
        parts = source_file.split("/")
        if len(parts) >= 3:
            return normalize_name(parts[1])
        stem = Path(parts[-1]).stem
        if stem:
            return normalize_name(stem)
    return normalize_name(clean_text(row.get("project_name", "")))


def row_material_type(row: Dict) -> str:
    material_type = clean_text(row.get("material_type", ""))
    if material_type:
        return canonical_material_name(material_type)
    source_file = clean_text(row.get("source_file", ""))
    stem = Path(source_file).stem
    return canonical_material_name(stem)


def normalize_project_material_files(project_dir: Path) -> None:
    for file_path in sorted(project_dir.glob("*.txt")):
        canonical = canonical_material_name(file_path.stem)
        if canonical not in STANDARD_MATERIALS:
            continue
        target_path = project_dir / f"{canonical}.txt"
        if file_path == target_path:
            continue
        if target_path.exists():
            continue
        file_path.rename(target_path)


def build_old_row_maps(old_rows: List[Dict]) -> Tuple[Dict[str, Dict], Dict[Tuple[str, str, str], Dict]]:
    by_source_file: Dict[str, Dict] = {}
    by_key: Dict[Tuple[str, str, str], Dict] = {}
    for row in old_rows:
        if not isinstance(row, dict):
            continue
        source_file = clean_text(row.get("source_file", ""))
        if source_file:
            by_source_file[source_file] = row
        competition = infer_competition_from_row(row)
        folder_name = row_folder_name(row)
        material_type = row_material_type(row)
        if folder_name and material_type:
            by_key[(competition, folder_name, material_type)] = row
    return by_source_file, by_key


def ensure_challenge_materials(old_rows: List[Dict]) -> None:
    challenge_rows = [
        row for row in old_rows
        if isinstance(row, dict) and infer_competition_from_row(row) == "挑战杯"
    ]
    grouped: Dict[str, Dict] = {}
    for row in challenge_rows:
        grouped[row_folder_name(row)] = row

    for folder_name, row in grouped.items():
        project_dir = TEXT_ROOT / "挑战杯" / folder_name
        project_dir.mkdir(parents=True, exist_ok=True)
        material_targets = {
            "business_plan": project_dir / "business_plan.txt",
            "pitch_ppt": project_dir / "pitch_ppt.txt",
            "research_report": project_dir / "research_report.txt",
        }
        if not material_targets["business_plan"].exists():
            material_targets["business_plan"].write_text(render_business_plan(row), encoding="utf-8")
        if not material_targets["pitch_ppt"].exists():
            material_targets["pitch_ppt"].write_text(render_pitch_ppt(row), encoding="utf-8")
        if not material_targets["research_report"].exists():
            material_targets["research_report"].write_text(render_research_report(row), encoding="utf-8")

    challenge_root = TEXT_ROOT / "挑战杯"
    for item in list(challenge_root.iterdir()):
        if item.is_file() and item.suffix.lower() == ".txt":
            item.unlink()


def summarize_content(content: str) -> str:
    return clean_text(content[:300])


def choose_metadata(
    by_source_file: Dict[str, Dict],
    by_key: Dict[Tuple[str, str, str], Dict],
    competition: str,
    folder_name: str,
    material_type: str,
    source_file: str,
) -> Optional[Dict]:
    return (
        by_source_file.get(source_file)
        or by_key.get((competition, folder_name, material_type))
    )


def build_row_from_file(
    file_path: Path,
    competition: str,
    folder_name: str,
    by_source_file: Dict[str, Dict],
    by_key: Dict[Tuple[str, str, str], Dict],
) -> Dict:
    material_type = canonical_material_name(file_path.stem)
    source_file = f"{competition}/{folder_name}/{file_path.name}"
    content = file_path.read_text(encoding="utf-8", errors="ignore")
    old_row = choose_metadata(by_source_file, by_key, competition, folder_name, material_type, source_file) or {}
    project_name = (
        clean_text(old_row.get("project_name", ""))
        or parse_project_name_from_content(content)
        or folder_name
    )
    concepts = old_row.get("concepts", []) if isinstance(old_row.get("concepts", []), list) else [project_name]
    if not concepts:
        concepts = [project_name]
    summary = clean_text(old_row.get("summary", "")) or summarize_content(content)
    keywords = old_row.get("keywords", []) if isinstance(old_row.get("keywords", []), list) else []
    chapter_tags = old_row.get("chapter_tags", []) if isinstance(old_row.get("chapter_tags", []), list) else []
    scene_tags = old_row.get("scene_tags", []) if isinstance(old_row.get("scene_tags", []), list) else []
    evidence_tags = old_row.get("evidence_tags", []) if isinstance(old_row.get("evidence_tags", []), list) else []
    inferred_keywords, inferred_chapters, inferred_scenes, inferred_evidence = infer_tags(summary, concepts)

    return {
        "case_name": clean_text(old_row.get("case_name", "")) or f"AwardCase::{competition}__{folder_name}__{material_type}",
        "project_name": project_name,
        "material_type": material_type,
        "award_level": clean_text(old_row.get("award_level", "")) or "本地材料",
        "source_file": source_file,
        "source_text_path": file_path.as_posix(),
        "summary": summary,
        "concepts": concepts,
        "keywords": keywords or inferred_keywords,
        "chapter_tags": chapter_tags or inferred_chapters,
        "scene_tags": scene_tags or inferred_scenes,
        "evidence_tags": evidence_tags or inferred_evidence,
        "text_length": len(content),
        "extract_method": clean_text(old_row.get("extract_method", "")) or "organized_local_text",
        "quality_score": int(old_row.get("quality_score", 88) or 88),
        "quality_reasons": old_row.get("quality_reasons", ["organized_local_text"]) if isinstance(old_row.get("quality_reasons", []), list) else ["organized_local_text"],
        "is_useful": bool(old_row.get("is_useful", True)),
        "track": clean_text(old_row.get("track", "")) or infer_track(summary, concepts, project_name),
    }


def build_rows_from_tree(old_rows: List[Dict]) -> List[Dict]:
    by_source_file, by_key = build_old_row_maps(old_rows)
    rows: List[Dict] = []
    for competition in COMPETITION_DIRS:
        competition_dir = TEXT_ROOT / competition
        for project_dir in sorted([item for item in competition_dir.iterdir() if item.is_dir()], key=lambda path: path.name):
            normalize_project_material_files(project_dir)
            folder_name = normalize_name(project_dir.name)
            for file_path in sorted(project_dir.glob("*.txt")):
                rows.append(build_row_from_file(file_path, competition, folder_name, by_source_file, by_key))
    rows.sort(key=lambda item: (clean_text(item.get("source_file", "")), clean_text(item.get("project_name", ""))))
    return rows


def write_catalog(competition: str, rows: List[Dict]) -> None:
    catalog_path = TEXT_ROOT / competition / "_catalog.json"
    payload = {
        "competition": competition,
        "projects": [row for row in rows if clean_text(row.get("source_file", "")).startswith(f"{competition}/")],
    }
    catalog_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def main() -> None:
    ensure_competition_roots()
    old_rows = load_index_rows()
    move_unclassified_project_dirs()
    ensure_challenge_materials(old_rows)
    final_rows = build_rows_from_tree(old_rows)
    INDEX_PATH.write_text(json.dumps(final_rows, ensure_ascii=False, indent=2), encoding="utf-8")
    for competition in COMPETITION_DIRS:
        write_catalog(competition, final_rows)
    print(f"restructured local knowledge: {len(final_rows)} rows")
    for competition in COMPETITION_DIRS:
        count = sum(1 for row in final_rows if clean_text(row.get('source_file', '')).startswith(f'{competition}/'))
        print(f"{competition}: {count}")


if __name__ == "__main__":
    main()
