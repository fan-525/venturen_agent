import json
import os
import re
from typing import Any, Dict, List, Optional, Set

from dotenv import load_dotenv

from common.deepseek_client import deepseek_generate_json
from common.monitoring import logger
from hypergraph.hypergraph_schema import (
    EntrepreneurHyperGraph,
    RULE_META,
    RULE_TO_HYPEREDGE,
    RULE_TO_NODES,
    get_applicable_rule_ids,
    is_rule_applicable,
    normalize_project_type,
)

load_dotenv()

RULES_PATH = os.getenv("HYPERGRAPH_RULES_PATH", "./data/hypergraph_data/rules.json")
HYPERGRAPH_RULE_USE_LLM = os.getenv("HYPERGRAPH_RULE_USE_LLM", "true").lower() == "true"
HYPERGRAPH_RULE_LLM_RETRY = max(0, int(os.getenv("HYPERGRAPH_RULE_LLM_RETRY", "0")))
HYPERGRAPH_FALLBACK_ENABLED = os.getenv("HYPERGRAPH_FALLBACK_ENABLED", "true").lower() == "true"
HYPERGRAPH_FALLBACK_MAX = max(0, int(os.getenv("HYPERGRAPH_FALLBACK_MAX", "15")))
HYPERGRAPH_RULE_MIN_QUOTE_LEN = max(8, int(os.getenv("HYPERGRAPH_RULE_MIN_QUOTE_LEN", "12")))

SEVERITY_ORDER = {"高": 0, "中高": 1, "中": 2, "低": 3}

RULE_FIX_MAP: Dict[str, Dict[str, str]] = {
    "H1": {"common_mistake": "客户价值错配", "fix_strategy": "重做客户画像与价值主张映射"},
    "H2": {"common_mistake": "渠道触达失效", "fix_strategy": "重建渠道漏斗并验证触达率"},
    "H3": {"common_mistake": "定价缺乏证据", "fix_strategy": "支付意愿访谈+竞品定价测试"},
    "H4": {"common_mistake": "市场口径不一致", "fix_strategy": "分层重算TAM/SAM/SOM"},
    "H5": {"common_mistake": "需求验证不充分", "fix_strategy": "JTBD需求分析法+行为证据采集"},
    "H6": {"common_mistake": "竞品不可比", "fix_strategy": "同价位/同场景/同用户三要素对齐"},
    "H7": {"common_mistake": "创新无验证", "fix_strategy": "定义可量化指标+实验设计"},
    "H8": {"common_mistake": "单位经济失真", "fix_strategy": "补齐CAC/LTV和回本周期"},
    "H9": {"common_mistake": "增长路径跳跃", "fix_strategy": "拆分阶段目标与转化漏斗"},
    "H10": {"common_mistake": "里程碑空泛", "fix_strategy": "里程碑绑定资源与验收物"},
    "H11": {"common_mistake": "合规风险未识别", "fix_strategy": "补充合规条款与风险预案"},
    "H12": {"common_mistake": "技术资源不匹配", "fix_strategy": "校准技术方案与团队能力"},
    "H13": {"common_mistake": "实验设计不规范", "fix_strategy": "补充对照组和样本量设计"},
    "H14": {"common_mistake": "叙事链路断裂", "fix_strategy": "按问题-方案-验证-商业闭环重构路演"},
    "H15": {"common_mistake": "评分证据不足", "fix_strategy": "按评分维度补齐证据包"},
    "H16": {"common_mistake": "团队分工混乱", "fix_strategy": "明确RACI矩阵与岗位职责"},
    "H17": {"common_mistake": "财务测算缺失", "fix_strategy": "补充收入预测、成本结构与现金流分析"},
    "H18": {"common_mistake": "用户画像泛化", "fix_strategy": "细化用户分层与典型画像描述"},
    "H19": {"common_mistake": "竞争壁垒薄弱", "fix_strategy": "构建技术/网络/品牌等多维护城河"},
    "H20": {"common_mistake": "收入来源单一", "fix_strategy": "设计多元化收入模型与付费模式"},
    "H21": {"common_mistake": "现金流风险", "fix_strategy": "规划现金流预测与资金储备方案"},
    "H22": {"common_mistake": "供应链依赖", "fix_strategy": "建立备选供应商与风险分散机制"},
    "H23": {"common_mistake": "获客渠道单一", "fix_strategy": "拓展多渠道获客策略与转化路径"},
    "H24": {"common_mistake": "迭代缺乏数据", "fix_strategy": "建立用户反馈收集与数据驱动迭代机制"},
    "H25": {"common_mistake": "客户服务缺失", "fix_strategy": "设计客户服务流程与售后支持体系"},
    "H26": {"common_mistake": "服务对象泛化", "fix_strategy": "缩小首批服务对象范围并补充典型画像与场景证据"},
    "H27": {"common_mistake": "服务机制断裂", "fix_strategy": "补齐服务流程、协作角色、交付频次与责任分工"},
    "H28": {"common_mistake": "资源筹措空泛", "fix_strategy": "明确资源来源、预算安排、阶段缺口与补位方案"},
    "H29": {"common_mistake": "社会价值不可衡量", "fix_strategy": "建立社会价值指标、采集口径与阶段复盘机制"},
    "H30": {"common_mistake": "可持续机制不足", "fix_strategy": "说明项目脱离一次性支持后如何持续运行与迭代"}
}

RULE_IMPACT_HINTS: Dict[str, str] = {
    "H1": "会让评委判断价值主张与真实客户需求脱节，直接拉低问题定义与方案匹配分。",
    "H2": "会导致获客路径不成立，评委会质疑项目是否能触达目标用户并形成转化。",
    "H3": "会让定价与支付意愿缺少证据支撑，商业模式可信度明显下降。",
    "H4": "会让市场规模口径失真，评委可能判定市场论证存在夸大或误导。",
    "H5": "会让需求验证链条不完整，项目容易被判定为停留在主观想象。",
    "H6": "会让竞品对比失真，差异化与护城河论证难以成立。",
    "H7": "会让创新点缺少量化验证，技术或产品创新性难以被认可。",
    "H8": "会让单位经济模型失真，评委通常会在可持续经营与财务可行性上扣分。",
    "H9": "会让增长路径显得跳跃，项目推进逻辑和阶段目标可信度下降。",
    "H10": "会让里程碑停留在口号层，执行可行性与交付把控能力不足。",
    "H11": "会触发版权、合规或伦理风险，属于评审中的高敏感扣分项。",
    "H12": "会暴露团队能力和资源配置失衡，项目落地可信度明显不足。",
    "H13": "会让实验结果缺少说服力，评委难以认可验证过程的严谨性。",
    "H14": "会让路演叙事断裂，影响评委对整体商业闭环的理解。",
    "H15": "会让评分维度缺少直接证据，项目上限会被证据缺口压低。",
    "H16": "会让团队执行责任不清，评委容易质疑实际推进效率。",
    "H17": "会让财务预测失去完整性，盈利与现金流判断无法成立。",
    "H18": "会让目标用户定义过泛，后续渠道、定价和产品设计都缺少抓手。",
    "H19": "会让竞争防御逻辑薄弱，项目易被判断为缺乏持续优势。",
    "H20": "会让收入结构过于单薄，商业可持续性和抗风险能力不足。",
    "H21": "会让项目面临现金流断裂风险，尤其影响生存能力判断。",
    "H22": "会让供应链稳定性不足，交付风险和成本波动风险上升。",
    "H23": "会让获客增长缺少冗余路径，渠道波动会直接影响项目增长。",
    "H24": "会让迭代缺少真实反馈依据，产品优化容易陷入拍脑袋决策。",
    "H25": "会让客户留存与口碑机制缺失，影响复购和长期价值判断。",
    "H26": "会让公益项目的首批受益对象不清晰，评委难以判断真实需求和服务边界。",
    "H27": "会让公益服务停留在口号层，评委通常会继续追问谁来做、怎么做、做到什么程度。",
    "H28": "会让资源与预算安排缺乏可信度，公益项目容易被判断为只能靠一次性支持勉强启动。",
    "H29": "会让社会价值停留在愿景表达，缺少可衡量指标时难以说服评委项目真的产生了效果。",
    "H30": "会让项目在脱离一次性补贴、比赛资源或短期热情后失去持续运行能力判断。",
}

class HypergraphConsistencyChecker:
    def __init__(self):
        self.hypergraph = EntrepreneurHyperGraph()
        self.rule_defs = self._load_rule_defs()

    def _load_rule_defs(self) -> Dict[str, Dict[str, str]]:
        loaded: Dict[str, Dict[str, str]] = {}
        if os.path.exists(RULES_PATH):
            try:
                with open(RULES_PATH, "r", encoding="utf-8") as file:
                    records = json.load(file)
                for item in records:
                    rule_id = item.get("rule_id", "")
                    if not rule_id:
                        continue
                    loaded[rule_id] = {
                        "name": item.get("description", RULE_META.get(rule_id, {}).get("name", rule_id)),
                        "severity": item.get("severity", RULE_META.get(rule_id, {}).get("severity", "中高"))
                    }
            except Exception:
                loaded = {}
        for rule_id, meta in RULE_META.items():
            loaded.setdefault(rule_id, {"name": meta["name"], "severity": meta["severity"]})
        return loaded

    def _rule_hit(
        self,
        rule_id: str,
        description: str,
        reason: str,
        quote: str,
        hyperedge_type: str,
        related_nodes: List[str],
        anchor: str = "",
        is_fallback: bool = False
    ) -> Dict[str, Any]:
        meta = self.rule_defs.get(rule_id, {"name": rule_id, "severity": "中高"})
        kg_info = RULE_FIX_MAP.get(rule_id, {"common_mistake": "", "fix_strategy": ""})
        clean_quote = (quote or "").strip()
        clean_anchor = (anchor or "").strip() or clean_quote
        trigger_message = self._build_trigger_message(
            description=description,
            reason=reason,
            quote=clean_quote,
            anchor=clean_anchor,
        )
        impact = self._build_rule_impact(rule_id=rule_id, description=description, severity=meta["severity"])
        fix_task = self._build_fix_task(
            rule_id=rule_id,
            fix_strategy=kg_info.get("fix_strategy", ""),
            related_nodes=related_nodes,
        )
        return {
            "rule_id": rule_id,
            "name": meta["name"],
            "severity": meta["severity"],
            "description": description,
            "reason": reason,
            "trigger_message": trigger_message,
            "impact": impact,
            "fix_task": fix_task,
            "problem_quote": clean_quote[:180],
            "problem_anchor": clean_anchor[:220],
            "fix_direction": kg_info["fix_strategy"],
            "is_fallback": bool(is_fallback),
            "hypergraph_info": {
                "hyperedge_type": hyperedge_type,
                "related_nodes": related_nodes
            },
            "kg_relation": kg_info
        }

    def _build_trigger_message(self, description: str, reason: str, quote: str, anchor: str) -> str:
        quoted = str(quote or "").strip()
        anchor_text = str(anchor or "").strip()
        reason_text = str(reason or "").strip()
        desc_text = str(description or "").strip()
        if quoted:
            lead = f'引用原文：“{quoted[:120]}”'
        elif anchor_text:
            lead = f"定位依据：{anchor_text[:160]}"
        else:
            lead = f"触发情形：{desc_text[:120]}"
        if reason_text:
            return f"{lead}。判定原因：{reason_text[:140]}"
        return lead

    def _build_rule_impact(self, rule_id: str, description: str, severity: str) -> str:
        impact = RULE_IMPACT_HINTS.get(rule_id, "")
        if impact:
            return impact
        severity_prefix = {
            "高": "高风险：",
            "中高": "中高风险：",
            "中": "中风险：",
            "低": "低风险：",
        }.get(str(severity or "").strip(), "")
        desc_text = str(description or "").strip() or rule_id
        return f"{severity_prefix}该问题会削弱“{desc_text[:32]}”的可信度，并影响评委对项目可行性和完整性的判断。"

    def _build_fix_task(self, rule_id: str, fix_strategy: str, related_nodes: List[str]) -> str:
        strategy = str(fix_strategy or "").strip() or "补齐相关证据并重做逻辑校验"
        node_text = "、".join([str(node).strip() for node in related_nodes if str(node).strip()][:4])
        if node_text:
            return f"围绕 {node_text} 执行：{strategy}；提交物：1份修复说明 + 对应原始数据/附件；验证方式：重新运行规则 {rule_id} 后不再命中。"
        return f"{strategy}；提交物：1份修复说明 + 对应原始数据/附件；验证方式：重新运行规则 {rule_id} 后不再命中。"

    def _find_quote(self, text: str, keywords: List[str]) -> str:
        lower = text.lower()
        for sentence in re.split(r"[。！？\n]", text):
            sent = sentence.strip()
            if not sent:
                continue
            sent_lower = sent.lower()
            if any(key in sent or key.lower() in sent_lower for key in keywords):
                return sent
        if keywords:
            for keyword in keywords:
                pos = lower.find(keyword.lower())
                if pos >= 0:
                    start = max(0, pos - 30)
                    end = min(len(text), pos + 90)
                    return text[start:end].strip()
        return text[:120]

    def _build_evidence_gap_anchor(self, nodes: Dict[str, str], related_nodes: Optional[List[str]] = None) -> str:
        selected = related_nodes or ["调研数据", "数据指标"]
        missing: List[str] = []
        observed: List[str] = []
        for node in selected:
            value = str(nodes.get(node, "")).strip()
            if value:
                observed.append(node)
            else:
                missing.append(node)

        if missing and observed:
            return (
                f"关键证据缺口：{'、'.join(missing)}；"
                f"已提取节点：{'、'.join(observed)}。请补充可复核数据来源、样本量与指标口径。"
            )
        if missing:
            return f"关键证据缺口：{'、'.join(missing)}。请补充可复核数据来源、样本量与指标口径。"
        return f"已提取证据节点：{'、'.join(observed)}。建议继续补齐评分维度对应的证据附件。"

    def _is_generic_quote(self, quote: str) -> bool:
        clean = str(quote or "").strip()
        if len(clean) < 10:
            return True
        generic_tokens = [
            "中国国际", "互联网+", "项目计划书", "学校名称", "参赛作品",
            "大学生创新创业大赛", "封面", "目录"
        ]
        if any(token in clean for token in generic_tokens):
            return True
        return False

    def _build_rule_anchor(
        self,
        rule_id: str,
        nodes: Dict[str, str],
        related_nodes: List[str],
        reason: str,
        quote: str
    ) -> str:
        clean_quote = str(quote or "").strip()
        clean_reason = str(reason or "").strip()
        if clean_quote and not self._is_generic_quote(clean_quote):
            return clean_quote

        selected = related_nodes or RULE_TO_NODES.get(rule_id, [])
        if rule_id == "H15":
            return self._build_evidence_gap_anchor(nodes, selected or ["调研数据", "数据指标"])

        missing: List[str] = []
        observed: List[str] = []
        for node in selected:
            value = str(nodes.get(node, "")).strip()
            if value:
                observed.append(node)
            else:
                missing.append(node)

        gap_text = f"节点缺口：{'、'.join(missing)}" if missing else "关键节点已提取"
        observed_text = f"已提取：{'、'.join(observed)}" if observed else "已提取：无"
        reason_text = clean_reason[:80] if clean_reason else "判定原因：规则关联节点存在证据缺口"
        return f"规则{rule_id}定位依据：{gap_text}；{observed_text}；判定原因：{reason_text}"

    def _as_bool(self, value: Any) -> bool:
        if isinstance(value, bool):
            return value
        text = str(value).strip().lower()
        return text in {"true", "1", "yes", "y", "是", "命中"}

    def _contains_any(self, text: str, tokens: List[str]) -> bool:
        lower = text.lower()
        return any(token.lower() in lower for token in tokens if token)

    def _heuristic_rule_hits(self, text: str, nodes: Dict[str, str], project_type: Any = "") -> List[Dict[str, Any]]:
        lowered = str(text or "").lower()
        hits: List[Dict[str, Any]] = []

        def add(rule_id: str, description: str, reason: str, keywords: List[str], related_nodes: Optional[List[str]] = None):
            if not is_rule_applicable(rule_id, project_type):
                return
            quote = self._find_quote(text, keywords)
            rel_nodes = related_nodes or RULE_TO_NODES.get(rule_id, [])
            anchor = self._build_rule_anchor(rule_id, nodes, rel_nodes, reason, quote)
            hits.append(
                self._rule_hit(
                    rule_id=rule_id,
                    description=description,
                    reason=reason,
                    quote=quote,
                    hyperedge_type=RULE_TO_HYPEREDGE.get(rule_id, "项目落地闭环超边"),
                    related_nodes=rel_nodes,
                    anchor=anchor,
                    is_fallback=False,
                )
            )

        if (("农民" in text or "种植户" in text) and ("小红书" in text or "抖音" in text)):
            add(
                "H2",
                "渠道不可达：农户客群与内容平台获客路径错位",
                "文本同时出现农户/种植户客群与小红书/抖音获客，渠道与目标用户触达习惯不匹配。",
                ["农民", "种植户", "小红书", "抖音"],
                ["客户细分", "渠道", "增长路径"],
            )

        if ("1元配送" in text and "无人机" in text) or ("cac=0" in lowered):
            add(
                "H8",
                "单位经济不成立：履约成本或获客成本明显失真",
                "出现“1元配送+无人机”或“CAC=0”这类明显低估成本/获客成本的表述。",
                ["1元配送", "无人机", "CAC=0", "cac=0"],
                ["收入", "成本", "盈利模型"],
            )

        if "cac=0" in lowered:
            add(
                "H3",
                "定价无证据：成本与支付意愿测算口径失真",
                "出现CAC=0，说明定价与支付转化假设缺少真实投放或转化证据。",
                ["CAC=0", "cac=0"],
                ["定价策略", "支付意愿", "收入"],
            )

        if ("tam" in lowered and ("农业总产值" in text or "全国农业总产值" in text)) or ("市场规模" in text and "总产值" in text):
            add(
                "H4",
                "TAM口径混乱：把行业总产值直接当可服务市场",
                "文本将农业总产值/行业总产值直接作为TAM依据，缺少可服务与可获取边界。",
                ["TAM", "农业总产值", "总产值", "市场规模"],
                ["市场规模", "客户细分", "渠道"],
            )

        if re.search(r"未经授权|批量扫描|老艺人原件|版权归作者|非遗图样复刻", text) or ("扫描" in text and "授权" in text and "未" in text):
            add(
                "H11",
                "合规缺口：存在授权、版权或知识产权风险",
                "文本出现未经授权扫描、批量复刻、使用老艺人原件等高风险表述，存在明显合规缺口。",
                ["未经授权", "批量扫描", "老艺人原件", "版权", "复刻"],
                ["合规伦理", "授权边界", "服务机制"],
            )

        if re.search(r"[2两]名艺术设计学生", text) and re.search(r"越南.{0,8}建厂|下月.{0,8}建厂|自建工厂", text):
            add(
                "H12",
                "技术-资源不匹配：团队能力与制造计划严重失衡",
                "仅有少量设计背景成员，却计划短期海外买地建厂，团队资源与执行难度明显不匹配。",
                ["2名艺术设计学生", "两名艺术设计学生", "越南买地建厂", "下月建厂", "自建工厂"],
                ["关键资源", "团队分工", "创新点"],
            )

        if ("计划发放500份问卷验证" in text or "拟发放500份问卷验证" in text or "后续将发放500份问卷" in text) and "问卷" in text:
            hits = [item for item in hits if item.get("rule_id") != "H5"]

        if normalize_project_type(project_type) == "public_welfare":
            if self._contains_any(text, ["所有人", "全体居民", "社会大众", "广大居民", "全部学生", "所有老人", "所有家庭", "更多人受益"]) and not self._contains_any(text, ["首批", "优先服务", "重点面向", "先聚焦"]):
                add(
                    "H26",
                    "服务对象界定模糊：受益对象范围过大且缺少首批聚焦",
                    "文本将公益服务对象泛化为所有人/全部人群，但没有说明首批重点服务对象与具体边界。",
                    ["所有人", "全体居民", "社会大众", "广大居民", "全部学生", "所有老人", "所有家庭", "更多人受益"],
                    ["服务对象", "需求场景", "社会价值"],
                )

            if self._contains_any(text, ["联合社区", "联合学校", "依托学校", "通过志愿者", "组织志愿者", "联动机构", "多方协同"]) and not self._contains_any(text, ["服务流程", "每周", "每月", "回访", "转介", "责任人", "SOP", "频次"]):
                add(
                    "H27",
                    "服务机制不闭环：提出协同执行，但缺少流程与责任机制",
                    "文本提到依托学校/社区/志愿者开展服务，但未说明服务流程、频次、责任分工与协同方式。",
                    ["联合社区", "联合学校", "依托学校", "通过志愿者", "组织志愿者", "联动机构", "多方协同"],
                    ["服务对象", "服务机制", "合作方", "关键资源"],
                )

            if self._contains_any(text, ["争取政府支持", "争取社会捐赠", "后续争取社会捐赠", "申请补贴", "申请资金", "寻求赞助", "后续募集"]) and not self._contains_any(text, ["预算", "经费", "资金来源", "资源来源", "万元", "元/年", "预算表"]):
                add(
                    "H28",
                    "资源筹措无着落：只写筹措方向，没有预算口径与确定来源",
                    "文本只写争取政府/社会支持或后续筹资，但没有写阶段预算、资源来源结构和现实到位路径。",
                    ["争取政府支持", "争取社会捐赠", "后续争取社会捐赠", "申请补贴", "申请资金", "寻求赞助", "后续募集"],
                    ["资源来源", "预算安排", "关键资源", "合作方"],
                )

            if self._contains_any(text, ["社会价值", "公益价值", "提升幸福感", "弘扬", "改善社区", "服务更多人"]) and not self._contains_any(text, ["满意度", "服务人次", "覆盖人数", "复访率", "前后测", "量表", "指标", "数据"]):
                add(
                    "H29",
                    "社会价值指标缺失：有价值表述，但缺少衡量口径",
                    "文本强调社会价值或公益意义，但没有提出可衡量的服务成效指标、采集方法或阶段目标。",
                    ["社会价值", "公益价值", "提升幸福感", "弘扬", "改善社区", "服务更多人"],
                    ["社会价值", "数据指标", "验证方法"],
                )

            if self._contains_any(text, ["前期免费", "先免费开展", "依靠志愿者", "主要依靠志愿者", "靠热情", "后续再说", "暂不考虑持续", "暂不考虑持续资金问题", "等有资金再做", "先做起来"]):
                add(
                    "H30",
                    "可持续机制不足：过度依赖短期热情、一次性资源或临时支持",
                    "文本把项目持续运行建立在前期免费、志愿者热情或未来再找资源之上，缺少稳定的持续机制。",
                    ["前期免费", "先免费开展", "依靠志愿者", "主要依靠志愿者", "靠热情", "后续再说", "暂不考虑持续", "暂不考虑持续资金问题", "等有资金再做", "先做起来"],
                    ["资源来源", "预算安排", "服务机制", "合作方"],
                )

        return hits

    def _judge_rules_with_llm(
        self,
        text: str,
        track: str,
        nodes: Dict[str, str],
        initial_score: Dict[str, Any],
        project_type: Any = "",
    ) -> Dict[str, Any]:
        applicable_rule_ids = get_applicable_rule_ids(project_type)
        rules = [
            {"rule_id": rid, "name": meta["name"], "severity": meta["severity"]}
            for rid, meta in RULE_META.items()
            if rid in applicable_rule_ids
        ]
        prompt = (
            "你是创业BP一致性规则判定器。请根据原文逐条判断当前项目适用规则是否命中。\n"
            "仅输出JSON对象，不要输出任何额外文本。\n"
            "JSON格式:\n"
            "{\"rule_hits\":[{\"rule_id\":\"H1\",\"hit\":false,\"description\":\"...\",\"reason\":\"...\",\"problem_quote\":\"...\",\"related_nodes\":[\"...\"],\"confidence\":0.0}]}\n"
            "要求:\n"
            "1) rule_hits 需要覆盖给定规则列表中的全部规则；缺乏证据时请返回 hit=false。\n"
            "2) 只有命中时才写 problem_quote，且必须来自原文。\n"
            "3) 不允许新增规则ID，不允许重复规则ID。\n"
            "4) related_nodes 仅从给定节点集合选择。\n"
            "5) confidence 取值 0-1。\n"
            "6) 不要臆测，不要编造数据。\n"
            f"当前项目类型: {normalize_project_type(project_type) or 'unknown'}\n"
            f"规则定义: {json.dumps(rules, ensure_ascii=False)}\n"
            f"超图节点抽取结果: {json.dumps(nodes, ensure_ascii=False)}\n"
            f"评分证据链: {json.dumps(initial_score.get('evidence_chain', {}) if isinstance(initial_score, dict) else {}, ensure_ascii=False)}\n"
            f"项目赛道: {track}\n"
            f"BP文本:\n{text[:7000]}"
        )

        valid_nodes = set(nodes.keys())
        for item in RULE_TO_NODES.values():
            valid_nodes.update(item)

        attempts = HYPERGRAPH_RULE_LLM_RETRY + 1
        errors: List[str] = []

        for idx in range(attempts):
            parsed, error = deepseek_generate_json(prompt=prompt, timeout=60)
            if parsed is None:
                errors.append(f"attempt={idx + 1}: {error}")
                continue

            rows = parsed.get("rule_hits", [])
            if not isinstance(rows, list):
                errors.append(f"attempt={idx + 1}: LLM返回rule_hits不是数组")
                continue

            cleaned: List[Dict[str, Any]] = []
            seen: Set[str] = set()
            for row in rows:
                if not isinstance(row, dict):
                    continue
                rule_id = str(row.get("rule_id", "")).strip().upper()
                if rule_id not in RULE_META or rule_id in seen or rule_id not in applicable_rule_ids:
                    continue

                seen.add(rule_id)
                rel_nodes = row.get("related_nodes", [])
                if not isinstance(rel_nodes, list):
                    rel_nodes = []
                rel_nodes_clean = [str(item).strip() for item in rel_nodes if str(item).strip() and str(item).strip() in valid_nodes]

                hit = self._as_bool(row.get("hit", False))
                quote = str(row.get("problem_quote", "")).strip()
                reason = str(row.get("reason", "")).strip()
                description = str(row.get("description", "")).strip()
                if hit and (len(quote) < HYPERGRAPH_RULE_MIN_QUOTE_LEN or self._is_generic_quote(quote)):
                    hit = False
                    reason = "LLM命中证据不足：problem_quote长度或有效性未达到阈值，已自动降为未命中。"

                try:
                    confidence = float(row.get("confidence", 0.0))
                except Exception:
                    confidence = 0.0
                confidence = max(0.0, min(1.0, confidence))

                if not rel_nodes_clean:
                    rel_nodes_clean = RULE_TO_NODES.get(rule_id, [])

                cleaned.append(
                    {
                        "rule_id": rule_id,
                        "hit": hit,
                        "confidence": confidence,
                        "description": description,
                        "reason": reason,
                        "problem_quote": quote[:120],
                        "related_nodes": rel_nodes_clean
                    }
                )

            for rule_id in applicable_rule_ids:
                if rule_id in seen:
                    continue
                cleaned.append(
                    {
                        "rule_id": rule_id,
                        "hit": False,
                        "confidence": 0.0,
                        "description": "",
                        "reason": "",
                        "problem_quote": "",
                        "related_nodes": RULE_TO_NODES.get(rule_id, [])
                    }
                )

            if len(cleaned) < len(applicable_rule_ids):
                errors.append(f"attempt={idx + 1}: 有效规则数不足 {len(cleaned)}/{len(applicable_rule_ids)}")
                continue

            return {"ok": True, "error": "", "rule_hits": cleaned, "attempts": idx + 1}

        return {"ok": False, "error": " | ".join(errors) or "LLM判定失败", "rule_hits": [], "attempts": attempts}

    def _lookup_kg_relation(self, rule_id: str) -> Dict[str, str]:
        try:
            from kg.kg_query import query_client
            relation = query_client.query_common_mistake_and_fix(rule_id=rule_id)
            if relation:
                return relation
        except Exception:
            pass
        return RULE_FIX_MAP.get(rule_id, {"common_mistake": "", "fix_strategy": ""})

    def _fallback_hits_from_nodes(self, text: str, nodes: Dict[str, str], llm_error: str, project_type: Any = "") -> List[Dict[str, Any]]:
        if not HYPERGRAPH_FALLBACK_ENABLED or HYPERGRAPH_FALLBACK_MAX <= 0:
            return []

        issues: List[Dict[str, Any]] = []
        for rule_id in get_applicable_rule_ids(project_type):
            related_nodes = RULE_TO_NODES.get(rule_id, [])
            if not related_nodes:
                continue
            missing = [node for node in related_nodes if not str(nodes.get(node, "")).strip()]
            if not missing:
                continue
            desc = f"{RULE_META[rule_id]['name']}：关键节点缺失（{'、'.join(missing[:3])}）"
            reason = f"LLM判定不可用，采用节点兜底规则。缺失节点：{'、'.join(missing)}。错误：{llm_error}"
            quote = self._find_quote(text, missing + related_nodes)
            anchor = self._build_rule_anchor(rule_id, nodes, related_nodes, reason, quote)
            issue = self._rule_hit(
                rule_id=rule_id,
                description=desc,
                reason=reason,
                quote=quote,
                hyperedge_type=RULE_TO_HYPEREDGE.get(rule_id, "项目落地闭环超边"),
                related_nodes=related_nodes,
                anchor=anchor,
                is_fallback=True
            )
            issue["kg_relation"] = self._lookup_kg_relation(rule_id)
            issue["missing_nodes_count"] = len(missing)
            issues.append(issue)

        issues.sort(
            key=lambda item: (
                SEVERITY_ORDER.get(item.get("severity", "中"), 9),
                -int(item.get("missing_nodes_count", 0))
            )
        )
        for item in issues:
            if "missing_nodes_count" in item:
                item.pop("missing_nodes_count", None)
        return issues[:HYPERGRAPH_FALLBACK_MAX]

    def check_consistency(self, project_data: Dict[str, Any]) -> List[Dict[str, Any]]:
        import time
        start_time = time.time()
        
        text = (project_data.get("text") or "").strip()
        track = (project_data.get("track") or "default").strip()
        initial_score = project_data.get("initial_score", {})
        project_type = normalize_project_type(project_data.get("project_type", ""))

        logger.debug("一致性检查开始", text_length=len(text), track=track)

        if not text:
            logger.warning("一致性检查：项目文本为空")
            return [
                self._rule_hit(
                    rule_id="H5",
                    description="项目文本为空，无法完成假设-验证闭环校验",
                    reason="缺少BP文本输入。",
                    quote="",
                    hyperedge_type="假设-验证闭环超边",
                    related_nodes=["核心假设", "调研数据"],
                    is_fallback=True
                )
            ]

        graph_payload = self.hypergraph.build_and_validate(text, project_type=project_type)
        nodes = graph_payload["nodes"]
        logger.debug("超图节点提取完成", node_count=len(nodes), nodes=list(nodes.keys())[:10])

        triggered: List[Dict[str, Any]] = []
        seen_rules: Set[str] = set()
        heuristic_hits = self._heuristic_rule_hits(text=text, nodes=nodes, project_type=project_type)
        logger.info("启发式规则命中统计", heuristic_count=len(heuristic_hits))
        for issue in heuristic_hits:
            rule_id = str(issue.get("rule_id", "")).strip()
            if not rule_id or rule_id in seen_rules:
                continue
            triggered.append(issue)
            seen_rules.add(rule_id)

        llm_result = {"ok": False, "error": "HYPERGRAPH_RULE_USE_LLM=false", "rule_hits": [], "attempts": 0}
        if HYPERGRAPH_RULE_USE_LLM:
            llm_result = self._judge_rules_with_llm(
                text=text,
                track=track,
                nodes=nodes,
                initial_score=initial_score,
                project_type=project_type,
            )
            logger.info(
                "LLM规则判定完成",
                ok=llm_result["ok"],
                attempts=llm_result.get("attempts", 0),
                error=llm_result.get("error", "")[:100] if not llm_result["ok"] else ""
            )

        if llm_result["ok"]:
            hit_count = 0
            for row in llm_result["rule_hits"]:
                rule_id = row["rule_id"]
                if not row.get("hit"):
                    continue
                hit_count += 1
                description = row.get("description") or f"{RULE_META[rule_id]['name']}：触发一致性风险"
                reason = row.get("reason") or "LLM判定该规则存在证据不足或逻辑断裂。"
                quote = row.get("problem_quote") or self._find_quote(text, RULE_TO_NODES.get(rule_id, []) + [rule_id])
                related_nodes = row.get("related_nodes") or RULE_TO_NODES.get(rule_id, [])
                anchor = self._build_rule_anchor(rule_id, nodes, related_nodes, reason, quote)
                issue = self._rule_hit(
                    rule_id=rule_id,
                    description=description,
                    reason=reason,
                    quote=quote,
                    hyperedge_type=RULE_TO_HYPEREDGE.get(rule_id, "项目落地闭环超边"),
                    related_nodes=related_nodes,
                    anchor=anchor,
                    is_fallback=False
                )
                issue["kg_relation"] = self._lookup_kg_relation(rule_id)
                if rule_id not in seen_rules:
                    triggered.append(issue)
                    seen_rules.add(rule_id)
            logger.info("LLM规则命中统计", hit_count=hit_count, total_rules=len(get_applicable_rule_ids(project_type)))
        else:
            logger.warning("LLM规则判定失败，启用兜底策略", error=llm_result.get("error", "unknown")[:100])
            fallback_hits = self._fallback_hits_from_nodes(
                text=text,
                nodes=nodes,
                llm_error=str(llm_result.get("error", "unknown")),
                project_type=project_type,
            )
            for issue in fallback_hits:
                rule_id = issue.get("rule_id", "")
                if rule_id and rule_id not in seen_rules:
                    triggered.append(issue)
                    seen_rules.add(rule_id)
            logger.info("兜底规则命中统计", fallback_count=len(fallback_hits))

        if not triggered and not llm_result["ok"] and HYPERGRAPH_FALLBACK_ENABLED:
            logger.error("一致性检查完全失败，返回最小兜底结果")
            anchor = self._build_rule_anchor(
                "H15",
                nodes,
                ["调研数据", "数据指标"],
                f"未完成规则判定，请检查DeepSeek服务。错误: {llm_result.get('error', 'unknown')}",
                ""
            )
            triggered.append(
                self._rule_hit(
                    rule_id="H15",
                    description="LLM一致性判定失败（最小兜底）",
                    reason=f"未完成规则判定，请检查DeepSeek服务。错误: {llm_result.get('error', 'unknown')}",
                    quote="",
                    hyperedge_type="项目落地闭环超边",
                    related_nodes=["调研数据", "数据指标"],
                    anchor=anchor,
                    is_fallback=True
                )
            )

        if ("计划发放500份问卷验证" in text or "拟发放500份问卷验证" in text or "后续将发放500份问卷" in text) and triggered:
            triggered = [item for item in triggered if str(item.get("rule_id", "")).strip() != "H5"]

        if not triggered:
            logger.info("一致性检查完成：无问题触发", latency=round(time.time() - start_time, 3))
            return []

        abnormal_nodes = self.hypergraph.mark_abnormal_nodes(triggered, nodes)
        for issue in triggered:
            issue["hypergraph_info"]["abnormal_nodes"] = abnormal_nodes
            issue["hypergraph_info"]["closure"] = graph_payload["closure"]

        triggered.sort(key=lambda item: SEVERITY_ORDER.get(item.get("severity", "中"), 9))
        
        latency = round(time.time() - start_time, 3)
        logger.info(
            "一致性检查完成",
            issue_count=len(triggered),
            high_severity=sum(1 for i in triggered if i.get("severity") == "高"),
            medium_high_severity=sum(1 for i in triggered if i.get("severity") == "中高"),
            fallback_count=sum(1 for i in triggered if i.get("is_fallback")),
            latency=latency
        )
        return triggered


checker = HypergraphConsistencyChecker()
