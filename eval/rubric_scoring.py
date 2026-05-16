import json
import os
from typing import Any, Dict, List, Optional, Tuple

from dotenv import load_dotenv

from common.deepseek_client import deepseek_generate_json
from hypergraph.hypergraph_schema import is_rule_applicable, normalize_project_type

load_dotenv()

RUBRIC_PATH = "./data/rubric/rubric.json"
COMPETITION_TEMPLATE_PATH = "./data/rubric/competition_templates.json"
LLM_MODEL = os.getenv("DEEPSEEK_MODEL", "deepseek-chat")
EVIDENCE_VERIFY_WITH_LLM = os.getenv("EVIDENCE_VERIFY_WITH_LLM", "true").lower() == "true"
RUBRIC_BASE_WITH_LLM = os.getenv("RUBRIC_BASE_WITH_LLM", "true").lower() == "true"
RUBRIC_BATCH_WITH_LLM = os.getenv("RUBRIC_BATCH_WITH_LLM", "true").lower() == "true"

RULE_DIMENSION_MAP = {
    "H1": ["价值主张", "商业模式", "用户画像"],
    "H2": ["用户画像", "商业模式", "团队与执行"],
    "H3": ["商业模式", "单位经济"],
    "H4": ["市场规模"],
    "H5": ["痛点发现", "用户画像", "证据强度"],
    "H6": ["竞争与替代", "价值主张"],
    "H7": ["价值主张", "证据强度"],
    "H8": ["单位经济", "商业模式"],
    "H9": ["商业模式", "团队与执行"],
    "H10": ["团队与执行"],
    "H11": ["合规与风险"],
    "H12": ["团队与执行", "价值主张"],
    "H13": ["证据强度"],
    "H14": ["价值主张", "商业模式"],
    "H15": ["证据强度"],
    "H16": ["团队与执行"],
    "H17": ["单位经济", "商业模式"],
    "H18": ["用户画像"],
    "H19": ["竞争与替代", "价值主张"],
    "H20": ["商业模式", "单位经济"],
    "H21": ["单位经济", "合规与风险"],
    "H22": ["团队与执行", "合规与风险"],
    "H23": ["商业模式", "用户画像"],
    "H24": ["证据强度", "团队与执行"],
    "H25": ["商业模式", "团队与执行"],
    "H26": ["用户画像", "痛点发现", "价值主张"],
    "H27": ["商业模式", "团队与执行"],
    "H28": ["单位经济", "团队与执行", "合规与风险"],
    "H29": ["证据强度", "价值主张"],
    "H30": ["商业模式", "单位经济", "团队与执行"],
}
SEVERITY_PENALTY = {"高": 0.24, "中高": 0.14, "中": 0.06, "低": 0.02}
DEFAULT_TEMPLATE_ID = "innovation_entrepreneurship"
TEMPLATE_ID_ALIASES = {
    "math_modeling": "century_cup",
}
PUBLIC_WELFARE_WEIGHT_MULTIPLIERS = {
    "痛点发现": 1.08,
    "用户画像": 1.06,
    "市场规模": 0.94,
    "竞争与替代": 0.9,
    "价值主张": 1.08,
    "商业模式": 1.08,
    "单位经济": 0.72,
    "证据强度": 1.18,
    "团队与执行": 1.12,
    "合规与风险": 1.14,
}
PUBLIC_WELFARE_DIMENSION_PATCH: Dict[str, Dict[str, Any]] = {
    "用户画像": {
        "evidence_keywords": ["服务对象", "受益对象", "受益人群", "重点人群", "首批服务对象", "目标受益者"],
        "risk_keywords": ["所有人", "全部人群", "社会大众", "人人受益"],
    },
    "价值主张": {
        "evidence_keywords": ["社会价值", "公益价值", "服务成效", "问题改善", "覆盖人数", "满意度"],
        "risk_keywords": ["弘扬精神", "赋能社会", "全面改善", "显著提升幸福感"],
    },
    "商业模式": {
        "evidence_keywords": ["服务机制", "合作方", "联动机制", "资源来源", "持续运营", "服务流程", "协同机制"],
        "risk_keywords": ["先免费后面再说", "后续再找资源", "争取支持", "先做起来", "靠热情"],
    },
    "单位经济": {
        "evidence_keywords": ["预算安排", "资源来源", "单次服务成本", "人均成本", "经费", "资助", "捐赠", "阶段缺口"],
        "risk_keywords": ["暂不考虑预算", "先靠志愿者", "一次性支持", "以后再想办法", "资金后续再说"],
    },
    "证据强度": {
        "evidence_keywords": ["服务人次", "覆盖人数", "满意度", "前后测", "量表", "复访", "社会价值指标"],
        "risk_keywords": ["预计会有帮助", "应该能改善", "社会反响很好"],
    },
    "团队与执行": {
        "evidence_keywords": ["合作方", "执行流程", "服务频次", "责任人", "资源协调", "转介", "回访"],
        "risk_keywords": ["大家一起做", "志愿者负责", "到时候再协调", "暂未分工"],
    },
    "合规与风险": {
        "evidence_keywords": ["未成年人", "隐私", "授权", "保险", "合作协议", "场地安全", "志愿者管理"],
        "risk_keywords": ["默认允许", "应该没风险", "不需要授权", "先开展再补手续"],
    },
}


class RubricScorer:
    def __init__(self):
        self.rubric = self._load_json(RUBRIC_PATH, {"dimensions": []})
        template_payload = self._load_json(COMPETITION_TEMPLATE_PATH, {"templates": []})
        self.template_list = template_payload.get("templates", []) if isinstance(template_payload, dict) else []
        self.template_map = {
            str(item.get("id", "")).strip(): item
            for item in self.template_list
            if isinstance(item, dict) and str(item.get("id", "")).strip()
        }
        self.last_result: Dict[str, Any] = {}
        self.base_weight = self._env_float("RUBRIC_BASE_WEIGHT", 0.95, 0.5, 0.98)
        evidence_weight_default = round(1.0 - self.base_weight, 2)
        self.evidence_weight = self._env_float("RUBRIC_EVIDENCE_WEIGHT", evidence_weight_default, 0.02, 0.5)
        total_weight = self.base_weight + self.evidence_weight
        if total_weight <= 0.01:
            self.base_weight = 0.75
            self.evidence_weight = 0.25
        else:
            self.base_weight = round(self.base_weight / total_weight, 4)
            self.evidence_weight = round(self.evidence_weight / total_weight, 4)
        self.missing_required_penalty = self._env_float("RUBRIC_MISSING_REQUIRED_PENALTY", 0.08, 0.0, 2.0)
        self.text_evidence_floor = self._env_float("RUBRIC_TEXT_EVIDENCE_FLOOR", 7.2, 2.0, 8.8)
        self.base_llm_weight = self._env_float("RUBRIC_BASE_LLM_WEIGHT", 0.6, 0.0, 1.0)
        self.base_floor = self._env_float("RUBRIC_BASE_SCORE_FLOOR", 6.2, 0.0, 8.8)

    def _load_json(self, path: str, fallback: Any) -> Any:
        try:
            with open(path, "r", encoding="utf-8") as file:
                return json.load(file)
        except Exception:
            return fallback

    def _env_float(self, name: str, default: float, lower: float, upper: float) -> float:
        raw = str(os.getenv(name, str(default))).strip()
        try:
            value = float(raw)
        except Exception:
            value = default
        return max(lower, min(value, upper))

    def _contains(self, text: str, keyword: str) -> bool:
        lower_text = text.lower()
        lower_keyword = keyword.lower()
        return keyword in text or lower_keyword in lower_text

    def _clamp(self, value: float, lower: float = 0.0, upper: float = 10.0) -> float:
        return max(lower, min(upper, value))

    def _safe_float(self, value: Any, fallback: float = 0.0) -> float:
        try:
            return float(value)
        except Exception:
            return fallback

    def _normalize_weight_map(self, raw: Dict[str, Any], dimensions: List[Dict[str, Any]]) -> Dict[str, float]:
        values: Dict[str, float] = {}
        for dimension in dimensions:
            name = str(dimension.get("name", "")).strip()
            if not name:
                continue
            values[name] = max(0.0, self._safe_float(raw.get(name, dimension.get("weight", 0.0)), 0.0))
        total = sum(values.values())
        if total <= 0:
            size = max(1, len(values))
            return {name: round(1.0 / size, 6) for name in values.keys()}
        return {name: round(weight / total, 6) for name, weight in values.items()}

    def get_competition_templates(self) -> List[Dict[str, Any]]:
        return [dict(item) for item in self.template_list]

    def get_dimension_names(self) -> List[str]:
        rows = self.rubric.get("dimensions", []) if isinstance(self.rubric, dict) else []
        return [str(item.get("name", "")).strip() for item in rows if isinstance(item, dict) and str(item.get("name", "")).strip()]

    def resolve_template(self, competition_template_id: Optional[str]) -> Dict[str, Any]:
        template_id = str(competition_template_id or "").strip()
        template_id = TEMPLATE_ID_ALIASES.get(template_id, template_id)
        if template_id and template_id in self.template_map:
            return self.template_map[template_id]
        if DEFAULT_TEMPLATE_ID in self.template_map:
            return self.template_map[DEFAULT_TEMPLATE_ID]
        if self.template_list:
            return self.template_list[0]
        return {
            "id": DEFAULT_TEMPLATE_ID,
            "name": "创新创业类通用赛事",
            "description": "",
            "dimension_weights": {},
            "focus_points": [],
            "expected_evidence": [],
            "interrogation_strategies": [],
        }

    def _resolve_dimensions_and_weights(self, competition_template_id: Optional[str]) -> Tuple[List[Dict[str, Any]], Dict[str, Any], Dict[str, float]]:
        dimensions = self.rubric.get("dimensions", []) if isinstance(self.rubric, dict) else []
        template = self.resolve_template(competition_template_id)
        template_weights = template.get("dimension_weights", {}) if isinstance(template, dict) else {}
        weight_map = self._normalize_weight_map(template_weights if isinstance(template_weights, dict) else {}, dimensions)
        resolved_dimensions: List[Dict[str, Any]] = []
        for dimension in dimensions:
            if not isinstance(dimension, dict):
                continue
            row = dict(dimension)
            name = str(row.get("name", "")).strip()
            row["weight"] = weight_map.get(name, self._safe_float(row.get("weight", 0.0), 0.0))
            resolved_dimensions.append(row)
        return resolved_dimensions, template, weight_map

    def _adjust_weight_map_for_project_type(self, weight_map: Dict[str, float], project_type: str = "") -> Dict[str, float]:
        if normalize_project_type(project_type) != "public_welfare":
            return dict(weight_map)
        adjusted = {
            name: max(0.0001, float(weight_map.get(name, 0.0) or 0.0) * float(PUBLIC_WELFARE_WEIGHT_MULTIPLIERS.get(name, 1.0) or 1.0))
            for name in weight_map.keys()
        }
        total = sum(adjusted.values())
        if total <= 0.0:
            return dict(weight_map)
        return {name: round(value / total, 6) for name, value in adjusted.items()}

    def _adapt_dimensions_for_project_type(self, dimensions: List[Dict[str, Any]], project_type: str = "") -> List[Dict[str, Any]]:
        normalized_project_type = normalize_project_type(project_type)
        if normalized_project_type != "public_welfare":
            return [dict(item) for item in dimensions if isinstance(item, dict)]
        rows: List[Dict[str, Any]] = []
        for item in dimensions:
            if not isinstance(item, dict):
                continue
            row = dict(item)
            name = str(row.get("name", "")).strip()
            patch = PUBLIC_WELFARE_DIMENSION_PATCH.get(name, {})
            for key, value in patch.items():
                if isinstance(value, list):
                    existing = row.get(key, [])
                    if not isinstance(existing, list):
                        existing = []
                    merged: List[str] = []
                    for token in list(existing) + list(value):
                        cleaned = str(token).strip()
                        if cleaned and cleaned not in merged:
                            merged.append(cleaned)
                    row[key] = merged
                else:
                    row[key] = value
            rows.append(row)
        return rows

    def _base_score_fallback(
        self,
        text: str,
        dimension: Dict[str, Any],
        issues: List[Dict[str, Any]],
        project_type: str = "",
    ) -> Dict[str, Any]:
        evidence_keywords = dimension.get("evidence_keywords", [])
        risk_keywords = dimension.get("risk_keywords", [])
        matched_keywords = [kw for kw in evidence_keywords if self._contains(text, kw)]
        matched_risks = [kw for kw in risk_keywords if self._contains(text, kw)]

        if not matched_keywords:
            base_score = 2.8
        else:
            coverage = len(matched_keywords) / max(1, len(evidence_keywords))
            if coverage >= 0.5:
                base_score = 9.0
            elif coverage >= 0.25:
                base_score = 7.0
            else:
                base_score = 5.8

        penalty = 0.0
        for issue in issues:
            rule_id = issue.get("rule_id", "")
            if not is_rule_applicable(rule_id, project_type):
                continue
            if dimension["name"] not in RULE_DIMENSION_MAP.get(rule_id, []):
                continue
            severity = issue.get("severity", "中")
            penalty += SEVERITY_PENALTY.get(severity, 0.1)
        penalty = min(penalty, 0.6)
        adjusted_base = base_score * (1 - penalty)

        if matched_risks:
            adjusted_base -= min(1.0, len(matched_risks) * 0.28)

        adjusted_base = round(self._clamp(adjusted_base), 2)
        return {
            "base_score": adjusted_base,
            "matched_keywords": matched_keywords,
            "risk_hits": matched_risks,
            "issue_penalty_ratio": round(penalty, 2),
        }

    def _base_score_llm(
        self,
        text: str,
        dimension: Dict[str, Any],
        issues: List[Dict[str, Any]],
        project_type: str = "",
    ) -> Optional[Dict[str, Any]]:
        prompt = (
            "你是双创项目评分器。请针对一个评分维度输出基础分(base_score)及依据，只返回JSON对象，不要输出其他文字。"
            '{"base_score":0-10数字,"matched_keywords":["..."],"risk_hits":["..."],"issue_penalty_ratio":0-0.8数字}\n'
            f"评分维度: {dimension.get('name', '')}\n"
            f"评分标准: {json.dumps(dimension.get('scoring_criteria', {}), ensure_ascii=False)}\n"
            f"证据关键词: {json.dumps(dimension.get('evidence_keywords', []), ensure_ascii=False)}\n"
            f"风险关键词: {json.dumps(dimension.get('risk_keywords', []), ensure_ascii=False)}\n"
            f"项目类型: {normalize_project_type(project_type) or 'unknown'}\n"
            f"已触发规则问题: {json.dumps(issues, ensure_ascii=False)}\n"
            f"项目文本:\n{text[:5000]}"
        )
        parsed, _err = deepseek_generate_json(prompt=prompt, model=LLM_MODEL, timeout=30)
        if parsed is None:
            return None

        base_score = round(self._clamp(self._safe_float(parsed.get("base_score", 0.0), 0.0)), 2)
        matched_keywords = parsed.get("matched_keywords", [])
        if not isinstance(matched_keywords, list):
            matched_keywords = []
        matched_keywords = [str(item).strip() for item in matched_keywords if str(item).strip()]

        risk_hits = parsed.get("risk_hits", [])
        if not isinstance(risk_hits, list):
            risk_hits = []
        risk_hits = [str(item).strip() for item in risk_hits if str(item).strip()]

        penalty = round(max(0.0, min(0.8, self._safe_float(parsed.get("issue_penalty_ratio", 0.0), 0.0))), 2)
        return {
            "base_score": base_score,
            "matched_keywords": matched_keywords,
            "risk_hits": risk_hits,
            "issue_penalty_ratio": penalty,
        }

    def _prepare_llm_context_text(self, text: str, max_chars: int = 12000) -> str:
        content = str(text or "")
        if len(content) <= max_chars:
            return content
        lines = [line.strip() for line in content.splitlines() if line.strip()]
        key_lines: List[str] = []
        keys = ["样本", "访谈", "问卷", "转化", "收入", "成本", "毛利", "留存", "复购", "竞品", "里程碑", "验证", "实验", "现金流", "TAM", "SAM", "SOM", "CAC", "LTV"]
        for line in lines:
            if any(token.lower() in line.lower() for token in keys) or any(ch.isdigit() for ch in line):
                key_lines.append(line[:140])
            if len(key_lines) >= 80:
                break
        head = content[: max_chars // 3]
        mid_start = max(0, len(content) // 2 - (max_chars // 6))
        middle = content[mid_start: mid_start + (max_chars // 3)]
        tail = content[-(max_chars // 3):]
        packed = "\n".join(key_lines[:80])
        return "\n\n".join([head, "[...关键语句...]", packed, "[...中段...]", middle, "[...尾段...]", tail])[:max_chars]

    def _base_score_llm_batch(
        self,
        text: str,
        dimensions: List[Dict[str, Any]],
        issues: List[Dict[str, Any]],
        project_type: str = "",
    ) -> Dict[str, Dict[str, Any]]:
        llm_timeout_raw = os.getenv("RUBRIC_LLM_TIMEOUT", "150").strip()
        try:
            llm_timeout = int(llm_timeout_raw)
        except Exception:
            llm_timeout = 90
        llm_timeout = max(20, min(llm_timeout, 240))
        context_text = self._prepare_llm_context_text(text)
        dim_payload = []
        for dim in dimensions:
            dim_payload.append(
                {
                    "name": dim.get("name", ""),
                    "scoring_criteria": dim.get("scoring_criteria", {}),
                    "evidence_keywords": dim.get("evidence_keywords", []),
                    "risk_keywords": dim.get("risk_keywords", []),
                }
            )
        prompt = (
            "你是双创项目评分器。请对多个维度一次性输出基础分，只返回JSON对象，不要额外文字。\n"
            "输出结构严格为："
            "{\"dimensions\":[{\"name\":\"维度名\",\"base_score\":0-10数字,\"matched_keywords\":[\"...\"],\"risk_hits\":[\"...\"],\"issue_penalty_ratio\":0-0.8数字}]}\n"
            f"维度配置: {json.dumps(dim_payload, ensure_ascii=False)}\n"
            f"项目类型: {normalize_project_type(project_type) or 'unknown'}\n"
            f"已触发规则问题: {json.dumps(issues, ensure_ascii=False)}\n"
            f"项目文本上下文:\n{context_text}"
        )
        parsed, _err = deepseek_generate_json(prompt=prompt, model=LLM_MODEL, timeout=llm_timeout)
        if parsed is None:
            return {}
        rows = parsed.get("dimensions", [])
        if not isinstance(rows, list):
            return {}
        output: Dict[str, Dict[str, Any]] = {}
        for row in rows:
            if not isinstance(row, dict):
                continue
            name = str(row.get("name", "")).strip()
            if not name:
                continue
            base_score = round(self._clamp(self._safe_float(row.get("base_score", 0.0), 0.0)), 2)
            matched_keywords = row.get("matched_keywords", [])
            if not isinstance(matched_keywords, list):
                matched_keywords = []
            matched_keywords = [str(item).strip() for item in matched_keywords if str(item).strip()]
            risk_hits = row.get("risk_hits", [])
            if not isinstance(risk_hits, list):
                risk_hits = []
            risk_hits = [str(item).strip() for item in risk_hits if str(item).strip()]
            penalty = round(max(0.0, min(0.8, self._safe_float(row.get("issue_penalty_ratio", 0.0), 0.0))), 2)
            output[name] = {
                "base_score": base_score,
                "matched_keywords": matched_keywords,
                "risk_hits": risk_hits,
                "issue_penalty_ratio": penalty,
            }
        return output

    def _base_score(self, text: str, dimension: Dict[str, Any], issues: List[Dict[str, Any]]) -> Dict[str, Any]:
        fallback = self._base_score_fallback(text=text, dimension=dimension, issues=issues)
        if RUBRIC_BASE_WITH_LLM:
            llm_result = self._base_score_llm(text=text, dimension=dimension, issues=issues)
            if llm_result is not None:
                return self._merge_base_info(llm_result, fallback)
        return fallback

    def _merge_base_info(self, llm_info: Dict[str, Any], fallback_info: Dict[str, Any]) -> Dict[str, Any]:
        llm_base = self._safe_float(llm_info.get("base_score", 0.0), 0.0)
        fallback_base = self._safe_float(fallback_info.get("base_score", 0.0), 0.0)
        blended_base = (llm_base * self.base_llm_weight) + (fallback_base * (1.0 - self.base_llm_weight))

        llm_penalty = self._safe_float(llm_info.get("issue_penalty_ratio", 0.0), 0.0)
        fallback_penalty = self._safe_float(fallback_info.get("issue_penalty_ratio", 0.0), 0.0)
        blended_penalty = (llm_penalty * self.base_llm_weight) + (fallback_penalty * (1.0 - self.base_llm_weight))

        merged_keywords: List[str] = []
        for key in list(llm_info.get("matched_keywords", [])) + list(fallback_info.get("matched_keywords", [])):
            token = str(key).strip()
            if token and token not in merged_keywords:
                merged_keywords.append(token)

        merged_risks: List[str] = []
        for key in list(llm_info.get("risk_hits", [])) + list(fallback_info.get("risk_hits", [])):
            token = str(key).strip()
            if token and token not in merged_risks:
                merged_risks.append(token)

        return {
            "base_score": round(self._clamp(blended_base), 2),
            "matched_keywords": merged_keywords,
            "risk_hits": merged_risks,
            "issue_penalty_ratio": round(max(0.0, min(0.8, blended_penalty)), 2),
        }

    def _stabilize_base_score(self, text: str, raw_score: float, matched_keywords: List[str], risk_hits: List[str]) -> float:
        content = str(text or "")
        if len(content) < 500:
            return round(self._clamp(raw_score), 2)

        keyword_hits = len([str(item).strip() for item in matched_keywords if str(item).strip()])
        floor = self.base_floor
        if keyword_hits >= 5:
            floor = max(floor, 7.2)
        elif keyword_hits >= 3:
            floor = max(floor, 6.6)
        elif keyword_hits >= 1:
            floor = max(floor, 5.8)

        stabilized = max(float(raw_score or 0.0), floor)
        stabilized -= min(0.9, 0.16 * len([str(item).strip() for item in risk_hits if str(item).strip()]))
        return round(self._clamp(stabilized), 2)

    def verify_evidence(self, evidence_text: str, verify_standard: str, evidence_type: str) -> Dict[str, str]:
        stripped = (evidence_text or "").strip()
        if not stripped:
            return {"status": "无效", "reason": "证据内容为空", "suggestion": "请补充可解析文本或数据内容。"}

        if EVIDENCE_VERIFY_WITH_LLM and len(stripped) > 30:
            prompt = (
                "你是双创证据校验器。请根据校验标准判断证据是否有效。只返回JSON："
                '{"status":"有效|无效|待补充","reason":"...","suggestion":"..."}\n'
                f"证据类型:{evidence_type}\n校验标准:{verify_standard}\n证据内容:{stripped[:1200]}"
            )
            parsed, _err = deepseek_generate_json(prompt=prompt, model=LLM_MODEL, timeout=20)
            if parsed is not None:
                status = parsed.get("status", "待补充")
                reason = parsed.get("reason", "模型未给出原因")
                suggestion = parsed.get("suggestion", "请补充与标准对应的数据证据")
                if status not in {"有效", "无效", "待补充"}:
                    status = "待补充"
                return {"status": status, "reason": reason, "suggestion": suggestion}

        positive_hits = sum(1 for key in ["用户画像", "样本量", "行为数据", "频次", "指标", "来源", "对照组", "计算公式"] if key in stripped)
        if positive_hits >= 3:
            return {"status": "有效", "reason": "证据包含多项结构化信息", "suggestion": "继续补充原始样本可提升可信度。"}
        if positive_hits >= 1:
            return {"status": "待补充", "reason": "证据信息部分有效，但关键字段不足", "suggestion": "请补充样本量、数据来源和验证方法。"}
        return {"status": "无效", "reason": "证据缺少可核验关键字段", "suggestion": "请提供可追溯数据和验证过程。"}

    def _evidence_score(
        self,
        dimension: Dict[str, Any],
        evidence_relations: List[Dict[str, Any]],
        teacher_override: Optional[Dict[str, str]] = None,
    ) -> Dict[str, Any]:
        dim_name = dimension["name"]
        required_types = dimension.get("evidence_requirement", [])
        verify_standard = dimension.get("evidence_verify_standard", "")
        related = [item for item in evidence_relations if item.get("related_rubric") == dim_name]

        valid_count = 0
        evidence_details = []
        for item in related:
            status = item.get("verify_status", "待校验")
            if teacher_override and teacher_override.get(item.get("evidence_id", "")):
                status = teacher_override[item.get("evidence_id", "")]
            if status == "待校验":
                verified = self.verify_evidence(
                    evidence_text=item.get("content_preview", ""),
                    verify_standard=verify_standard,
                    evidence_type=item.get("evidence_type", ""),
                )
                status = verified["status"]
                item["verify_result"] = verified["reason"]
                item["verify_suggestion"] = verified["suggestion"]
                item["verify_status"] = status
            if status == "有效":
                valid_count += 1
            evidence_details.append(
                {
                    "evidence_id": item.get("evidence_id"),
                    "evidence_type": item.get("evidence_type"),
                    "status": status,
                    "verify_result": item.get("verify_result", ""),
                }
            )

        evidence_type_set = {item.get("evidence_type") for item in related}
        required_hit = sum(1 for req in required_types if req in evidence_type_set)
        missing_required_types = [req for req in required_types if req not in evidence_type_set]
        completeness = required_hit / max(1, len(required_types))
        validity = valid_count / max(1, len(related)) if related else 0.0

        if not related:
            score = 0.0
        else:
            score = round(self._clamp((completeness * 5.0) + (validity * 5.0)), 2)

        return {
            "evidence_score": score,
            "required_types": required_types,
            "evidence_details": evidence_details,
            "has_required_evidence": required_hit > 0,
            "required_hit": required_hit,
            "required_total": len(required_types),
            "missing_required_types": missing_required_types,
        }

    def _text_evidence_proxy(self, text: str, dimension: Dict[str, Any], base_info: Dict[str, Any], project_type: str = "") -> float:
        dim_name = str(dimension.get("name", ""))
        matched_keywords = [str(item).strip() for item in base_info.get("matched_keywords", []) if str(item).strip()]
        risk_hits = [str(item).strip() for item in base_info.get("risk_hits", []) if str(item).strip()]
        base_score = self._safe_float(base_info.get("base_score", 0.0), 0.0)
        normalized_project_type = normalize_project_type(project_type)

        rows = [row.strip() for row in str(text or "").splitlines() if row.strip()]
        keyword_rows = 0
        numeric_rows = 0
        for row in rows[:500]:
            if any(token in row for token in matched_keywords[:6]):
                keyword_rows += 1
            if any(ch.isdigit() for ch in row):
                numeric_rows += 1

        ratio = min(1.0, keyword_rows / 20.0)
        numeric_ratio = min(1.0, numeric_rows / 30.0)
        proxy = (base_score * 0.78) + (ratio * 2.6) + (numeric_ratio * 1.4) + 1.6
        proxy -= min(1.2, len(risk_hits) * 0.35)

        if dim_name == "证据强度":
            proxy += 0.35 * min(3, len(matched_keywords))
        if dim_name == "团队与执行" and ("团队分工" in text or "负责人" in text):
            proxy += 0.8
        if dim_name == "单位经济" and any(token in text.upper() for token in ["CAC", "LTV", "毛利", "回本"]):
            proxy += 0.8
        if normalized_project_type == "public_welfare":
            if dim_name == "商业模式" and any(token in text for token in ["服务机制", "合作方", "资源来源", "可持续", "联动"]):
                proxy += 0.8
            if dim_name == "单位经济" and any(token in text for token in ["预算", "经费", "资助", "捐赠", "单次服务成本", "阶段缺口"]):
                proxy += 0.8
            if dim_name == "证据强度" and any(token in text for token in ["服务人次", "覆盖人数", "满意度", "前后测", "社会价值指标"]):
                proxy += 0.7

        proxy = max(self.text_evidence_floor, proxy)
        return round(self._clamp(proxy), 2)

    def _apply_evidence_caps(
        self,
        *,
        evidence_score: float,
        has_external_evidence: bool,
        evidence_info: Dict[str, Any],
        base_info: Dict[str, Any],
        related_issues: List[Dict[str, Any]],
    ) -> float:
        score = float(evidence_score or 0.0)
        missing_required = len(evidence_info.get("missing_required_types", []))
        matched_keywords = len([str(item).strip() for item in base_info.get("matched_keywords", []) if str(item).strip()])
        risk_hits = len([str(item).strip() for item in base_info.get("risk_hits", []) if str(item).strip()])
        high_or_mid_high = len(
            [
                item for item in related_issues
                if str(item.get("severity", "")).strip() in {"高", "中高"}
            ]
        )
        if not has_external_evidence:
            cap = 6.6
            if missing_required >= 1:
                cap -= 0.8
            if missing_required >= 2:
                cap -= 0.5
            if matched_keywords <= 1:
                cap -= 0.6
            if risk_hits >= 1:
                cap -= 0.5
            if high_or_mid_high >= 1:
                cap -= 0.5
            score = min(score, max(3.8, cap))
        elif missing_required >= 1:
            score = min(score, 8.2)
        return round(self._clamp(score), 2)

    def _collect_dimension_issues(self, dimension_name: str, issues: List[Dict[str, Any]], project_type: str = "") -> List[Dict[str, Any]]:
        return [
            issue for issue in issues
            if is_rule_applicable(str(issue.get("rule_id", "")).strip(), project_type)
            and dimension_name in RULE_DIMENSION_MAP.get(str(issue.get("rule_id", "")).strip(), [])
        ]

    def _build_missing_evidence(
        self,
        dimension: Dict[str, Any],
        base_info: Dict[str, Any],
        evidence_info: Dict[str, Any],
        related_issues: List[Dict[str, Any]],
    ) -> List[str]:
        missing: List[str] = []
        for item in evidence_info.get("missing_required_types", []):
            token = f"缺少{item}"
            if token not in missing:
                missing.append(token)
        if len(base_info.get("matched_keywords", [])) < max(2, min(4, len(dimension.get("evidence_keywords", [])) // 3)):
            missing.append("正文中缺少足够的维度关键词、数字或结构化论证")
        if base_info.get("risk_hits"):
            missing.append(f"存在高风险表述：{'、'.join(base_info.get('risk_hits', [])[:3])}")
        for issue in related_issues[:2]:
            name = str(issue.get("name", "")).strip() or str(issue.get("rule_id", "")).strip()
            if name:
                missing.append(f"相关风险未闭环：{name}")
        if not missing:
            missing.append("当前维度暂无明显证据缺口，但仍建议补原始附件与页码定位")
        deduped: List[str] = []
        for item in missing:
            token = str(item).strip()
            if token and token not in deduped:
                deduped.append(token)
        return deduped[:4]

    def _build_fix_windows(
        self,
        dimension: Dict[str, Any],
        template: Dict[str, Any],
        missing_evidence: List[str],
        related_issues: List[Dict[str, Any]],
        project_type: str = "",
    ) -> Tuple[str, str]:
        focus_points = template.get("focus_points", []) if isinstance(template, dict) else []
        dim_name = str(dimension.get("name", "")).strip()
        issue_name = ""
        if related_issues:
            issue_name = str(related_issues[0].get("name", "")).strip() or str(related_issues[0].get("rule_id", "")).strip()
        missing_text = "；".join(missing_evidence[:2])
        focus_hint = f"赛事重点：{focus_points[0]}" if focus_points else ""

        fix_24h = f"补1页{dim_name}证据摘要，至少含1个数字、1个样本来源、1条结论。"
        if issue_name:
            fix_24h = f"围绕“{issue_name}”先补最小闭环：{missing_text or (dim_name + '核心证据')}。"

        fix_72h = f"补齐{dim_name}的完整附件、原始记录和页码索引，并做一次复评。"
        if focus_hint:
            fix_72h = f"{fix_72h} {focus_hint}。"
        if normalize_project_type(project_type) == "public_welfare":
            if dim_name == "商业模式":
                fix_24h = f"围绕“{issue_name or dim_name}”补一张“服务对象-服务机制-合作方-资源来源”闭环表。"
                fix_72h = "补齐服务流程、合作职责、资源来源和持续运营说明，并做一次公益路径复评。"
            elif dim_name == "单位经济":
                fix_24h = f"围绕“{issue_name or dim_name}”补一页资源来源、预算安排、单次服务成本和阶段缺口测算。"
                fix_72h = "补齐预算表、资源到位计划和阶段缺口补位方案，并用真实询价/试点记录校准。"
        return fix_24h, fix_72h

    def _build_evidence_trace(
        self,
        dimension: Dict[str, Any],
        base_info: Dict[str, Any],
        evidence_info: Dict[str, Any],
        related_issues: List[Dict[str, Any]],
        evidence_source: str,
    ) -> List[str]:
        lines: List[str] = []
        matched_keywords = [str(item).strip() for item in base_info.get("matched_keywords", []) if str(item).strip()]
        risk_hits = [str(item).strip() for item in base_info.get("risk_hits", []) if str(item).strip()]
        evidence_rows = evidence_info.get("evidence_details", [])
        if matched_keywords:
            lines.append(f"文本命中：{'、'.join(matched_keywords[:4])}")
        if isinstance(evidence_rows, list) and evidence_rows:
            formatted = []
            for row in evidence_rows[:3]:
                if not isinstance(row, dict):
                    continue
                evidence_type = str(row.get("evidence_type", "")).strip() or "未分类证据"
                status = str(row.get("status", "")).strip() or "待校验"
                formatted.append(f"{evidence_type}({status})")
            if formatted:
                lines.append(f"附件校验：{'；'.join(formatted)}")
        elif evidence_source == "text_proxy":
            lines.append("附件校验：当前主要基于正文自证，尚缺该维度外部证据附件")
        if related_issues:
            lines.append(
                "关联规则："
                + "；".join(
                    [
                        f"{str(item.get('rule_id', '')).strip()} {str(item.get('name', '')).strip() or str(item.get('description', '')).strip()[:18]}"
                        for item in related_issues[:2]
                    ]
                )
            )
        if risk_hits:
            lines.append(f"高风险表述：{'、'.join(risk_hits[:3])}")
        if not lines:
            lines.append(f"当前维度“{str(dimension.get('name', '')).strip()}”尚未沉淀出稳定证据链。")
        deduped: List[str] = []
        for item in lines:
            token = str(item).strip()
            if token and token not in deduped:
                deduped.append(token)
        return deduped[:4]

    def _project_structure_profile(self, text: str, issues: List[Dict[str, Any]]) -> Dict[str, Any]:
        content = str(text or "").strip()
        total = len(issues or [])
        high = sum(1 for item in issues if str(item.get("severity", "")).strip() == "高")
        mid_high = sum(1 for item in issues if str(item.get("severity", "")).strip() == "中高")
        candidate = len(content) >= 1200 and high == 0 and mid_high == 0 and total <= 2
        near_candidate = len(content) >= 900 and high == 0 and mid_high <= 1 and total <= 3
        return {
            "text_length": len(content),
            "issue_count": total,
            "high_count": high,
            "mid_high_count": mid_high,
            "is_structurally_complete_candidate": candidate,
            "is_near_complete_candidate": near_candidate,
        }

    def _structural_completeness_bonus(
        self,
        *,
        project_profile: Dict[str, Any],
        base_info: Dict[str, Any],
        evidence_info: Dict[str, Any],
        evidence_score: float,
        related_issues: List[Dict[str, Any]],
    ) -> float:
        matched_keywords = len([str(item).strip() for item in base_info.get("matched_keywords", []) if str(item).strip()])
        has_external_evidence = bool(evidence_info.get("evidence_details"))
        has_required = bool(evidence_info.get("has_required_evidence", False))
        if any(str(item.get("severity", "")).strip() in {"高", "中高"} for item in related_issues):
            return 0.0
        if len(related_issues) >= 2:
            return 0.0
        if project_profile.get("is_structurally_complete_candidate"):
            if has_external_evidence or has_required or evidence_score >= 6.2 or matched_keywords >= 2:
                bonus = 0.55
                if evidence_score >= 6.8 and matched_keywords >= 2:
                    bonus = 0.82
                elif evidence_score >= 6.4 or matched_keywords >= 3:
                    bonus = 0.70
                if (not has_required) and (not has_external_evidence):
                    bonus -= 0.08
                return round(max(0.0, min(0.85, bonus)), 2)
            return 0.0
        if project_profile.get("is_near_complete_candidate") and not related_issues:
            if has_external_evidence or evidence_score >= 6.0 or matched_keywords >= 2:
                bonus = 0.30
                if evidence_score >= 6.6 or matched_keywords >= 3:
                    bonus = 0.42
                return round(max(0.0, min(0.50, bonus)), 2)
        return 0.0

    def score(
        self,
        text: str,
        issues: Optional[List[Dict[str, Any]]] = None,
        evidence_relations: Optional[List[Dict[str, Any]]] = None,
        teacher_override: Optional[Dict[str, str]] = None,
        competition_template_id: Optional[str] = None,
        project_type: str = "",
    ) -> Dict[str, Any]:
        issues = issues or []
        evidence_relations = evidence_relations or []
        project_type = normalize_project_type(project_type)
        dimensions, template, weight_map = self._resolve_dimensions_and_weights(competition_template_id)
        weight_map = self._adjust_weight_map_for_project_type(weight_map, project_type)
        dimensions = self._adapt_dimensions_for_project_type(dimensions, project_type)
        for dimension in dimensions:
            if not isinstance(dimension, dict):
                continue
            dim_name = str(dimension.get("name", "")).strip()
            if dim_name:
                dimension["weight"] = weight_map.get(dim_name, self._safe_float(dimension.get("weight", 0.0), 0.0))

        details = []
        dimension_scores: Dict[str, float] = {}
        evidence_chain: Dict[str, List[str]] = {}
        trace: Dict[str, Any] = {}
        batch_base_map: Dict[str, Dict[str, Any]] = {}
        use_rule_fallback_only = False
        project_profile = self._project_structure_profile(text=text, issues=issues)
        if RUBRIC_BASE_WITH_LLM and RUBRIC_BATCH_WITH_LLM:
            batch_base_map = self._base_score_llm_batch(
                text=text,
                dimensions=dimensions,
                issues=issues,
                project_type=project_type,
            )
            if not batch_base_map:
                use_rule_fallback_only = True

        for dimension in dimensions:
            dim_name = str(dimension.get("name", "")).strip()
            if not dim_name:
                continue
            fallback_info = self._base_score_fallback(
                text=text,
                dimension=dimension,
                issues=issues,
                project_type=project_type,
            )
            if dim_name in batch_base_map:
                base_info = self._merge_base_info(batch_base_map[dim_name], fallback_info)
            elif use_rule_fallback_only:
                base_info = dict(fallback_info)
            else:
                if RUBRIC_BASE_WITH_LLM:
                    llm_result = self._base_score_llm(
                        text=text,
                        dimension=dimension,
                        issues=issues,
                        project_type=project_type,
                    )
                    base_info = self._merge_base_info(llm_result, fallback_info) if llm_result is not None else dict(fallback_info)
                else:
                    base_info = dict(fallback_info)

            evidence_info = self._evidence_score(dimension, evidence_relations, teacher_override)
            related_issues = self._collect_dimension_issues(dim_name, issues, project_type=project_type)

            fallback_base_score = self._stabilize_base_score(
                text=text,
                raw_score=self._safe_float(fallback_info.get("base_score", 0.0), 0.0),
                matched_keywords=fallback_info.get("matched_keywords", []),
                risk_hits=fallback_info.get("risk_hits", []),
            )
            base_score = self._stabilize_base_score(
                text=text,
                raw_score=self._safe_float(base_info.get("base_score", 0.0), 0.0),
                matched_keywords=base_info.get("matched_keywords", []),
                risk_hits=base_info.get("risk_hits", []),
            )
            fallback_info["base_score"] = fallback_base_score
            base_info["base_score"] = base_score
            has_external_evidence = bool(evidence_info.get("evidence_details"))
            if has_external_evidence:
                evidence_score = evidence_info["evidence_score"]
                evidence_source = "external"
            else:
                evidence_score = self._text_evidence_proxy(text=text, dimension=dimension, base_info=base_info, project_type=project_type)
                evidence_source = "text_proxy"
            evidence_score = self._apply_evidence_caps(
                evidence_score=evidence_score,
                has_external_evidence=has_external_evidence,
                evidence_info=evidence_info,
                base_info=base_info,
                related_issues=related_issues,
            )

            weighted_rule_component = fallback_base_score * self.base_weight
            weighted_base_component = base_score * self.base_weight
            weighted_evidence_component = evidence_score * self.evidence_weight
            score_floor = weighted_rule_component + weighted_evidence_component
            final_score = weighted_base_component + weighted_evidence_component
            missing_required_penalty = 0.0
            if not evidence_info.get("has_required_evidence", False):
                if has_external_evidence:
                    missing_required_penalty = self.missing_required_penalty
                else:
                    missing_required_penalty = max(0.45, self.missing_required_penalty * 1.8)
                final_score -= missing_required_penalty
                score_floor -= missing_required_penalty
            issue_penalty = 0.0
            if len(related_issues) >= 1:
                issue_penalty = min(0.55, 0.16 * len(related_issues))
                final_score -= issue_penalty
                score_floor -= issue_penalty
            structural_bonus = self._structural_completeness_bonus(
                project_profile=project_profile,
                base_info=base_info,
                evidence_info=evidence_info,
                evidence_score=evidence_score,
                related_issues=related_issues,
            )
            if structural_bonus > 0:
                final_score += structural_bonus
                score_floor += structural_bonus
            score_floor = round(self._clamp(score_floor), 2)
            final_score = round(self._clamp(final_score), 2)
            score_delta = round(final_score - score_floor, 2)

            missing_evidence = self._build_missing_evidence(dimension, base_info, evidence_info, related_issues)
            fix_24h, fix_72h = self._build_fix_windows(dimension, template, missing_evidence, related_issues, project_type=project_type)
            estimated_score_5 = round(final_score / 2.0, 2)
            evidence_trace = self._build_evidence_trace(
                dimension=dimension,
                base_info=base_info,
                evidence_info=evidence_info,
                related_issues=related_issues,
                evidence_source=evidence_source,
            )
            revision_suggestions = [fix_24h, fix_72h]
            if estimated_score_5 <= 2.0:
                if not missing_evidence:
                    missing_evidence = ["当前维度缺少可复核的客观支撑材料"]
                fix_24h = fix_24h or f"先补1个可复核的{dim_name}最小证据样本。"
                fix_72h = fix_72h or f"补齐{dim_name}的完整证据链、页码和原始附件。"
                revision_suggestions = [fix_24h, fix_72h]

            dimension_scores[dim_name] = final_score
            evidence_chain[dim_name] = base_info["matched_keywords"]
            detail = {
                "name": dim_name,
                "weight": weight_map.get(dim_name, self._safe_float(dimension.get("weight", 0.0), 0.0)),
                "weight_percent": round(weight_map.get(dim_name, self._safe_float(dimension.get("weight", 0.0), 0.0)) * 100.0, 2),
                "score_floor": score_floor,
                "score_delta": score_delta,
                "base_score": base_score,
                "evidence_score": evidence_score,
                "score": final_score,
                "estimated_score_5": estimated_score_5,
                "estimated_score": estimated_score_5,
                "issue_penalty_ratio": base_info["issue_penalty_ratio"],
                "matched_keywords": base_info["matched_keywords"],
                "risk_hits": base_info["risk_hits"],
                "evidence_details": evidence_info["evidence_details"],
                "required_evidence": evidence_info["required_types"],
                "evidence_source": evidence_source,
                "required_hit": evidence_info.get("required_hit", 0),
                "required_total": evidence_info.get("required_total", len(evidence_info.get("required_types", []))),
                "missing_required_types": evidence_info.get("missing_required_types", []),
                "missing_evidence": missing_evidence,
                "missing_evidence_text": "；".join(missing_evidence),
                "fix_24h": fix_24h,
                "fix_72h": fix_72h,
                "minimal_fix_24h": fix_24h,
                "minimal_fix_72h": fix_72h,
                "minimal_fix": {
                    "24h": fix_24h,
                    "72h": fix_72h,
                },
                "evidence_trace": evidence_trace,
                "evidence_trace_text": "；".join(evidence_trace),
                "revision_suggestions": revision_suggestions,
                "criteria": dimension.get("scoring_criteria", {}),
                "common_mistakes": dimension.get("common_mistakes", []),
                "score_breakdown": {
                    "score_floor": score_floor,
                    "score_delta": score_delta,
                    "rule_based_base_score": round(fallback_base_score, 2),
                    "llm_blended_base_score": round(base_score, 2),
                    "evidence_score": round(evidence_score, 2),
                    "weighted_rule_component": round(weighted_rule_component, 2),
                    "weighted_base_component": round(weighted_base_component, 2),
                    "weighted_evidence_component": round(weighted_evidence_component, 2),
                    "missing_required_penalty": round(missing_required_penalty, 2),
                    "issue_penalty": round(issue_penalty, 2),
                    "structural_completeness_bonus": round(structural_bonus, 2),
                    "final_score": final_score,
                    "final_score_5": estimated_score_5,
                    "llm_adjustment_used": abs(round(base_score - fallback_base_score, 4)) > 0.01,
                },
            }
            details.append(detail)
            trace[dim_name] = {
                "kg_rubric": dimension.get("related_kg_rubric", ""),
                "verify_standard": dimension.get("evidence_verify_standard", ""),
                "detail": detail,
            }

        weighted_total_100 = round(sum(item["score"] * item["weight"] for item in details) * 10, 2)
        weighted_total_10 = round(sum(item["score"] * item["weight"] for item in details), 2)

        template_id = str(template.get("id", DEFAULT_TEMPLATE_ID)).strip() or DEFAULT_TEMPLATE_ID
        template_name = str(template.get("name", "创新创业类通用赛事")).strip() or "创新创业类通用赛事"
        self.last_result = {
            "competition_template": template_id,
            "competition_template_id": template_id,
            "competition_name": template_name,
            "competition_template_name": template_name,
            "competition_focus_points": template.get("focus_points", []),
            "competition_expected_evidence": template.get("expected_evidence", []),
            "dimension_scores": dimension_scores,
            "weighted_total": weighted_total_10,
            "weighted_total_100": weighted_total_100,
            "evidence_chain": evidence_chain,
            "dimension_details": details,
            "trace": trace,
            "total_score_breakdown": {
                "rule_based_total_100": round(sum(float(item.get("score_floor", 0.0) or 0.0) * float(item.get("weight", 0.0) or 0.0) for item in details) * 10, 2),
                "final_total_100": weighted_total_100,
                "llm_delta_total_100": round(weighted_total_100 - (sum(float(item.get("score_floor", 0.0) or 0.0) * float(item.get("weight", 0.0) or 0.0) for item in details) * 10), 2),
                "structure_profile": project_profile,
            },
            "scoring_profile": {
                "base_weight": self.base_weight,
                "evidence_weight": self.evidence_weight,
                "missing_required_penalty": self.missing_required_penalty,
                "text_evidence_floor": self.text_evidence_floor,
                "base_llm_weight": self.base_llm_weight,
                "base_score_floor": self.base_floor,
                "dimension_weights": weight_map,
                "competition_template": template_id,
            },
        }
        return self.last_result

    def get_evidence(self) -> Dict[str, List[str]]:
        return self.last_result.get("evidence_chain", {})
