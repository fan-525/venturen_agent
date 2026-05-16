import json
import os
import re
from dataclasses import dataclass
from typing import Any, Dict, List, Set

from dotenv import load_dotenv

from common.deepseek_client import deepseek_generate_json

load_dotenv()

try:
    import hypernetx as hnx
except Exception:  # pragma: no cover
    hnx = None

LLM_MODEL = os.getenv("DEEPSEEK_MODEL", "deepseek-chat")
HYPERGRAPH_USE_LLM_EXTRACT = os.getenv("HYPERGRAPH_USE_LLM_EXTRACT", "true").lower() == "true"


@dataclass
class HyperEdgeSchema:
    edge_type: str
    nodes: List[str]
    rules: List[str]
    applies_to: str = "all"


def normalize_project_type(project_type: Any) -> str:
    raw = str(project_type or "").strip().lower()
    if raw in {"commercial", "business", "商业性项目", "商业项目", "商业"}:
        return "commercial"
    if raw in {"public_welfare", "public-welfare", "公益性项目", "公益项目", "公益"}:
        return "public_welfare"
    return ""


def normalize_rule_applies_to(value: Any) -> str:
    raw = str(value or "").strip().lower()
    if raw in {"commercial", "public_welfare", "all"}:
        return raw
    return "all"


HYPEREDGE_SCHEMAS = [
    HyperEdgeSchema("客户-价值匹配超边", ["客户细分", "用户画像", "价值主张"], ["H1", "H18"]),
    HyperEdgeSchema("渠道触达超边", ["客户细分", "渠道", "增长路径"], ["H2", "H23"]),
    HyperEdgeSchema("定价支付意愿超边", ["定价策略", "支付意愿", "收入"], ["H3", "H20"], applies_to="commercial"),
    HyperEdgeSchema("TAM-SAM-SOM超边", ["市场规模", "客户细分", "渠道"], ["H4"]),
    HyperEdgeSchema("需求证据闭环超边", ["核心假设", "调研数据", "数据指标", "结论"], ["H5", "H15"]),
    HyperEdgeSchema("竞品可比超边", ["竞品对比", "客户细分", "价值主张"], ["H6", "H19"]),
    HyperEdgeSchema("创新验证超边", ["创新点", "验证方法", "数据指标"], ["H7", "H13"]),
    HyperEdgeSchema("单位经济闭环超边", ["收入", "成本", "盈利模型"], ["H8", "H17", "H21"], applies_to="commercial"),
    HyperEdgeSchema("增长漏斗超边", ["渠道", "增长路径", "数据指标"], ["H9", "H23", "H24"]),
    HyperEdgeSchema("里程碑交付超边", ["里程碑", "关键资源", "团队分工"], ["H10", "H16"]),
    HyperEdgeSchema("合规伦理超边", ["合规伦理", "授权边界", "服务机制"], ["H11", "H25"]),
    HyperEdgeSchema("技术资源匹配超边", ["关键资源", "团队分工", "创新点"], ["H12", "H16"]),
    HyperEdgeSchema("实验设计超边", ["验证方法", "数据指标", "样本设计"], ["H13"]),
    HyperEdgeSchema("路演叙事超边", ["痛点陈述", "价值主张", "盈利模型"], ["H14"]),
    HyperEdgeSchema("评分证据覆盖超边", ["调研数据", "数据指标", "证据附件"], ["H15"]),
    HyperEdgeSchema("财务健康超边", ["收入", "成本", "现金流"], ["H17", "H21"], applies_to="commercial"),
    HyperEdgeSchema("供应链依赖超边", ["供应链", "关键资源", "备选方案"], ["H22"]),
    HyperEdgeSchema("客户服务超边", ["客户细分", "服务机制", "渠道"], ["H25"]),
    HyperEdgeSchema("支付转化超边", ["支付意愿", "定价策略", "渠道"], ["H3", "H23"], applies_to="commercial"),
    HyperEdgeSchema("落地验证超边", ["里程碑", "调研数据", "验证方法"], ["H10", "H24"]),
    HyperEdgeSchema("服务对象匹配超边", ["服务对象", "需求场景", "社会价值"], ["H26", "H29"], applies_to="public_welfare"),
    HyperEdgeSchema("公益服务闭环超边", ["服务对象", "服务机制", "合作方", "关键资源"], ["H27", "H30"], applies_to="public_welfare"),
    HyperEdgeSchema("资源筹措超边", ["资源来源", "预算安排", "关键资源", "合作方"], ["H28", "H30"], applies_to="public_welfare"),
    HyperEdgeSchema("社会价值评估超边", ["社会价值", "数据指标", "验证方法"], ["H29", "H13"], applies_to="public_welfare"),
    HyperEdgeSchema("商业模式闭环超边", ["客户细分", "价值主张", "渠道", "收入", "成本", "关键资源"], ["H1", "H2", "H3", "H8", "H12"], applies_to="commercial"),
    HyperEdgeSchema("项目落地闭环超边", ["市场规模", "盈利模型", "增长路径", "里程碑", "合规伦理", "竞品对比"], ["H4", "H6", "H9", "H10", "H11", "H14", "H15"], applies_to="commercial"),
    HyperEdgeSchema("公益路径闭环超边", ["服务对象", "需求场景", "服务机制", "资源来源", "合作方", "社会价值"], ["H26", "H27", "H28", "H29", "H30"], applies_to="public_welfare"),
    HyperEdgeSchema("公益项目落地闭环超边", ["需求场景", "服务机制", "里程碑", "合规伦理", "合作方", "社会价值"], ["H10", "H11", "H15", "H16", "H27", "H29", "H30"], applies_to="public_welfare"),
]

RULE_TO_HYPEREDGE: Dict[str, str] = {}
RULE_TO_NODES: Dict[str, List[str]] = {}
for schema in HYPEREDGE_SCHEMAS:
    for rule_id in schema.rules:
        RULE_TO_HYPEREDGE.setdefault(rule_id, schema.edge_type)
        RULE_TO_NODES.setdefault(rule_id, [])
        for node in schema.nodes:
            if node not in RULE_TO_NODES[rule_id]:
                RULE_TO_NODES[rule_id].append(node)


RULE_META: Dict[str, Dict[str, str]] = {
    "H1": {"name": "客户-价值错位", "severity": "高", "applies_to": "all"},
    "H2": {"name": "渠道不可达", "severity": "高", "applies_to": "all"},
    "H3": {"name": "定价无证据", "severity": "中高", "applies_to": "commercial"},
    "H4": {"name": "TAM口径混乱", "severity": "中高", "applies_to": "all"},
    "H5": {"name": "需求证据不足", "severity": "中高", "applies_to": "all"},
    "H6": {"name": "竞品对比不可比", "severity": "中", "applies_to": "all"},
    "H7": {"name": "创新点不可验证", "severity": "中", "applies_to": "all"},
    "H8": {"name": "单位经济不成立", "severity": "高", "applies_to": "commercial"},
    "H9": {"name": "增长逻辑跳跃", "severity": "中", "applies_to": "all"},
    "H10": {"name": "里程碑不可交付", "severity": "中高", "applies_to": "all"},
    "H11": {"name": "合规缺口", "severity": "中", "applies_to": "all"},
    "H12": {"name": "技术-资源不匹配", "severity": "中高", "applies_to": "all"},
    "H13": {"name": "实验设计不合格", "severity": "中高", "applies_to": "all"},
    "H14": {"name": "路演叙事断裂", "severity": "中", "applies_to": "all"},
    "H15": {"name": "评分项证据不足", "severity": "中高", "applies_to": "all"},
    "H16": {"name": "团队分工不清晰", "severity": "中", "applies_to": "all"},
    "H17": {"name": "财务测算缺失", "severity": "中高", "applies_to": "commercial"},
    "H18": {"name": "用户画像模糊", "severity": "中", "applies_to": "all"},
    "H19": {"name": "竞争壁垒缺失", "severity": "中高", "applies_to": "all"},
    "H20": {"name": "收入模型单一", "severity": "中", "applies_to": "commercial"},
    "H21": {"name": "现金流断裂风险", "severity": "高", "applies_to": "commercial"},
    "H22": {"name": "供应链依赖风险", "severity": "中高", "applies_to": "all"},
    "H23": {"name": "用户获取渠道单一", "severity": "中", "applies_to": "all"},
    "H24": {"name": "产品迭代无数据支撑", "severity": "中高", "applies_to": "all"},
    "H25": {"name": "客户服务缺失", "severity": "中", "applies_to": "all"},
    "H26": {"name": "服务对象界定模糊", "severity": "中高", "applies_to": "public_welfare"},
    "H27": {"name": "服务机制不闭环", "severity": "高", "applies_to": "public_welfare"},
    "H28": {"name": "资源筹措无着落", "severity": "中高", "applies_to": "public_welfare"},
    "H29": {"name": "社会价值指标缺失", "severity": "中", "applies_to": "public_welfare"},
    "H30": {"name": "可持续机制不足", "severity": "高", "applies_to": "public_welfare"},
}


NODE_FIELD_ALIASES: Dict[str, List[str]] = {
    "客户细分": ["客户细分", "目标用户", "目标客户", "目标客群", "核心用户", "核心客群", "收费对象", "付费对象"],
    "用户画像": ["用户画像", "典型用户", "persona", "人群画像", "用户特征"],
    "价值主张": ["价值主张", "核心价值", "解决方案", "产品价值", "服务价值"],
    "渠道": ["渠道", "获客渠道", "推广渠道", "触达渠道", "宣传渠道"],
    "收入": ["收入", "收入来源", "收入模型", "收费方式", "收费路径", "收入口径"],
    "成本": ["成本", "成本结构", "关键成本", "履约成本", "成本控制"],
    "关键资源": ["关键资源", "核心资源", "团队资源", "资源支撑"],
    "核心假设": ["核心假设", "关键假设", "业务假设"],
    "验证方法": ["验证方法", "验证动作", "测试方法", "试点方式", "回访方式"],
    "数据指标": ["数据指标", "关键指标", "评价指标", "核心指标", "KPI", "目标值"],
    "调研数据": ["调研数据", "问卷数据", "访谈数据", "前期调研", "调研情况"],
    "结论": ["结论", "验证结论", "阶段结论"],
    "市场规模": ["市场规模", "TAM", "SAM", "SOM"],
    "盈利模型": ["盈利模型", "盈利模式", "变现模式", "商业模式"],
    "增长路径": ["增长路径", "增长策略", "推广路径", "扩张路径"],
    "里程碑": ["里程碑", "计划节点", "实施计划", "推进步骤"],
    "合规伦理": ["合规伦理", "合规", "伦理", "资质", "隐私保护"],
    "竞品对比": ["竞品对比", "竞争对手", "替代方案", "替代品"],
    "创新点": ["创新点", "技术创新", "模式创新", "差异化"],
    "团队分工": ["团队分工", "岗位分工", "职责分工", "团队配置"],
    "供应链": ["供应链", "供应商", "上游资源"],
    "服务机制": ["服务机制", "运行机制", "交付方式", "服务流程", "售后机制"],
    "现金流": ["现金流", "回款周期", "资金周转"],
    "支付意愿": ["支付意愿", "愿付价格", "付费意愿"],
    "定价策略": ["定价策略", "定价方式", "收费标准", "客单价"],
    "样本设计": ["样本设计", "样本量设计", "对照组"],
    "授权边界": ["授权边界", "授权范围", "授权", "版权授权"],
    "备选方案": ["备选方案", "应急预案", "备用供应商"],
    "证据附件": ["证据附件", "附件索引", "附件说明", "证明材料"],
    "痛点陈述": ["痛点陈述", "痛点", "核心问题", "需求痛点"],
    "服务对象": ["服务对象", "受益对象", "受益人群", "目标受益者", "帮扶对象"],
    "需求场景": ["需求场景", "服务场景", "应用场景", "使用场景", "痛点场景"],
    "合作方": ["合作方", "合作单位", "合作机构", "协同方", "联动单位", "共建单位"],
    "资源来源": ["资源来源", "资金来源", "经费来源", "资助来源", "捐助来源", "赞助来源", "支持来源"],
    "预算安排": ["预算安排", "项目预算", "经费预算", "成本预算", "预算计划"],
    "社会价值": ["社会价值", "社会效益", "公益价值", "服务成效", "社会影响"],
    "可持续机制": ["可持续机制", "持续运营机制", "持续机制", "长期机制", "自我造血机制"],
}

INLINE_VALUE_CONNECTOR_PATTERN = (
    r"(?:[:：]|是|为|包括|包含|主要是|主要为|主要来自|主要依靠|来自|采用|依托|通过|"
    r"聚焦于|聚焦|面向|针对|覆盖|体现为|表现为|服务于|用于|分为|拆分为)"
)
LEADING_VALUE_NOISE_PATTERN = (
    r"^(?:主要|重点|核心)?(?:是|为|来自|包括|包含|采用|依托|通过|面向|针对|服务于|覆盖|"
    r"聚焦于|聚焦|体现为|表现为|方面|层面|上)\s*"
)


def get_rule_applies_to(rule_id: str) -> str:
    meta = RULE_META.get(str(rule_id or "").strip(), {})
    return normalize_rule_applies_to(meta.get("applies_to", "all"))


def is_rule_applicable(rule_id: str, project_type: Any = "") -> bool:
    applies_to = get_rule_applies_to(rule_id)
    normalized_type = normalize_project_type(project_type)
    if applies_to == "all":
        return True
    if not normalized_type:
        return False
    return applies_to == normalized_type


def get_applicable_rule_ids(project_type: Any = "") -> List[str]:
    return [rule_id for rule_id in RULE_META.keys() if is_rule_applicable(rule_id, project_type)]


def get_applicable_hyperedge_schemas(project_type: Any = "") -> List[HyperEdgeSchema]:
    normalized_type = normalize_project_type(project_type)
    rows: List[HyperEdgeSchema] = []
    for schema in HYPEREDGE_SCHEMAS:
        schema_applies_to = normalize_rule_applies_to(getattr(schema, "applies_to", "all"))
        if schema_applies_to == "all":
            if any(is_rule_applicable(rule_id, normalized_type) for rule_id in schema.rules):
                rows.append(schema)
            continue
        if normalized_type and schema_applies_to == normalized_type:
            rows.append(schema)
    return rows


class EntrepreneurHyperGraph:
    def __init__(self):
        self.schemas = HYPEREDGE_SCHEMAS

    def active_schemas(self, project_type: Any = "") -> List[HyperEdgeSchema]:
        return get_applicable_hyperedge_schemas(project_type)

    def _compact_text(self, value: Any, limit: int = 140) -> str:
        text = re.sub(r"\s+", " ", str(value or "").replace("\u3000", " ")).strip(" \t\r\n:：;；,，")
        if len(text) <= limit:
            return text
        return text[: max(0, limit - 1)].rstrip() + "…"

    def _clean_block_line(self, value: Any) -> str:
        text = str(value or "").strip()
        if not text:
            return ""
        text = re.sub(r"^#{1,6}\s*", "", text)
        text = re.sub(r"^\s*(?:[-*•●▪◦]+|\d+[.、）)]|[一二三四五六七八九十百零]+[、.．）)])\s*", "", text)
        text = re.sub(r"[`*_>#]+", "", text).strip()
        return self._compact_text(text, 120)

    def _normalize_label_key(self, value: Any) -> str:
        return re.sub(r"[\s:：()（）【】\[\]<>《》/|·、,，。；;]+", "", str(value or "").strip()).lower()

    def _match_alias_to_node(self, label: Any) -> str:
        key = self._normalize_label_key(label)
        if not key:
            return ""
        for node_name, aliases in NODE_FIELD_ALIASES.items():
            candidates = [node_name] + list(aliases or [])
            if any(self._normalize_label_key(item) == key for item in candidates):
                return node_name
        return ""

    def _detect_heading(self, value: Any) -> str:
        stripped = str(value or "").strip()
        if not stripped:
            return ""
        heading = re.match(r"^#{1,6}\s*(.+?)\s*$", stripped)
        if heading:
            return self._compact_text(heading.group(1), 60)
        bold = re.match(r"^\*\*(.+?)\*\*$", stripped)
        if bold:
            title = self._clean_block_line(bold.group(1))
            if title and len(title) <= 36 and not re.search(r"[。；！？!?，,|]", title):
                return title
        numbered = re.match(
            r"^(?:第[一二三四五六七八九十百零0-9]+[章节部分]|[一二三四五六七八九十百零0-9]+[、.．)]|[(（][一二三四五六七八九十百零0-9]+[)）])\s*(.+)$",
            stripped,
        )
        if numbered:
            title = self._clean_block_line(numbered.group(1))
            if title and len(title) <= 36 and not re.search(r"[。；！？!?，,|]", title):
                return title
        bare = stripped.strip("：: ")
        if self._match_alias_to_node(bare) and len(bare) <= 20 and not re.search(r"[。；！？!?，,|]", bare):
            return self._compact_text(bare, 60)
        return ""

    def _looks_like_field_label(self, value: Any) -> bool:
        stripped = str(value or "").strip()
        if not stripped or stripped.startswith("|"):
            return False
        if self._detect_heading(stripped):
            return True
        alias_candidates = sorted(
            {item for aliases in NODE_FIELD_ALIASES.values() for item in aliases if str(item).strip()},
            key=len,
            reverse=True,
        )
        alias_pattern = "|".join(re.escape(item) for item in alias_candidates)
        if not alias_pattern:
            return False
        candidate = re.sub(r"^\s*(?:[-*•●▪◦]+|\d+[.、）)]|[一二三四五六七八九十百零]+[、.．）)])\s*", "", stripped)
        candidate = re.sub(r"[`*_>#]+", "", candidate).strip()
        return bool(
            re.match(
                rf"^(?:我们的|本项目的|该项目的|项目的|我们|本项目|该项目)?\s*(?:{alias_pattern})(?:\s*(?:方面|层面|上))?(?:\s*{INLINE_VALUE_CONNECTOR_PATTERN})?.*$",
                candidate,
                flags=re.IGNORECASE,
            )
        )

    def _split_markdown_sections(self, text: str) -> List[Dict[str, str]]:
        rows: List[Dict[str, str]] = []
        current_title = "全文"
        current_lines: List[str] = []

        def flush():
            body = "\n".join(current_lines).strip()
            if body:
                rows.append({"title": current_title, "body": body})

        for raw in str(text or "").replace("\r\n", "\n").replace("\r", "\n").split("\n"):
            stripped = raw.strip()
            heading = self._detect_heading(stripped)
            if heading:
                flush()
                current_title = heading or "未命名章节"
                current_lines = []
                continue
            current_lines.append(raw)
        flush()
        return rows

    def _summarize_block(self, block: Any, max_items: int = 4, limit: int = 160) -> str:
        lines = str(block or "").replace("\r\n", "\n").replace("\r", "\n").split("\n")
        rows: List[str] = []
        seen: Set[str] = set()
        for index, raw in enumerate(lines):
            stripped = str(raw or "").strip()
            if not stripped:
                continue
            if re.fullmatch(r"\|?\s*:?-{3,}:?(?:\s*\|\s*:?-{3,}:?)*\s*\|?", stripped):
                continue
            if re.match(r"^#{1,6}\s*", stripped):
                continue
            candidate = ""
            if stripped.startswith("|") and "|" in stripped[1:]:
                next_line = str(lines[index + 1] if index + 1 < len(lines) else "").strip()
                if re.fullmatch(r"\|?\s*:?-{3,}:?(?:\s*\|\s*:?-{3,}:?)*\s*\|?", next_line):
                    continue
                cells = [self._clean_block_line(cell) for cell in stripped.strip("|").split("|")]
                cells = [cell for cell in cells if cell]
                if len(cells) >= 2:
                    candidate = " / ".join(cells[:3])
            else:
                candidate = self._clean_block_line(stripped)
                if re.fullmatch(r"(?:合作方|资源来源|预算安排|服务内容|服务流程|阶段性目标|风险与应对|前期调研情况)\s*[:：]?", candidate):
                    continue
                if "：" in candidate:
                    left, right = candidate.split("：", 1)
                    if right.strip():
                        candidate = f"{left.strip()}：{right.strip()}"
            if not candidate:
                continue
            key = re.sub(r"\s+", "", candidate)
            if key in seen:
                continue
            seen.add(key)
            rows.append(candidate)
            if len(rows) >= max_items:
                break
        return self._compact_text("；".join(rows), limit) if rows else ""

    def _extract_table_pairs(self, text: str, limit: int = 160) -> Dict[str, str]:
        rows: Dict[str, str] = {}
        for raw in str(text or "").replace("\r\n", "\n").replace("\r", "\n").split("\n"):
            stripped = str(raw or "").strip()
            if not stripped.startswith("|") or "|" not in stripped[1:]:
                continue
            if re.fullmatch(r"\|?\s*:?-{3,}:?(?:\s*\|\s*:?-{3,}:?)*\s*\|?", stripped):
                continue
            cells = [self._clean_block_line(cell) for cell in stripped.strip("|").split("|")]
            cells = [cell for cell in cells if cell]
            if len(cells) < 2:
                continue
            node_name = self._match_alias_to_node(cells[0])
            if not node_name or rows.get(node_name):
                continue
            value = self._compact_text("；".join(cells[1:3]), limit)
            if value:
                rows[node_name] = value
        return rows

    def _extract_inline_field(self, text: str, aliases: List[str], limit: int = 160) -> str:
        valid_aliases = [str(item).strip() for item in aliases if str(item).strip()]
        if not valid_aliases:
            return ""
        alias_pattern = "|".join(re.escape(item) for item in sorted(valid_aliases, key=len, reverse=True))
        alias_keys = {self._normalize_label_key(item) for item in valid_aliases}
        for raw in str(text or "").replace("\r\n", "\n").replace("\r", "\n").split("\n"):
            stripped = str(raw or "").strip()
            if not stripped or stripped.startswith("|"):
                continue
            if re.fullmatch(r"\|?\s*:?-{3,}:?(?:\s*\|\s*:?-{3,}:?)*\s*\|?", stripped):
                continue
            candidate = re.sub(r"^\s*(?:[-*•●▪◦]+|\d+[.、）)]|[一二三四五六七八九十百零]+[、.．）)])\s*", "", stripped)
            candidate = re.sub(r"[`*_>#]+", "", candidate).strip()
            for segment in [part.strip() for part in re.split(r"[；;。！？!?，,]\s*", candidate) if part.strip()]:
                match = re.match(
                    rf"^(?:我们的|本项目的|该项目的|项目的|我们|本项目|该项目)?\s*(?:{alias_pattern})(?:\s*(?:方面|层面|上))?(?:\s*{INLINE_VALUE_CONNECTOR_PATTERN})?\s*(.+)$",
                    segment,
                    flags=re.IGNORECASE,
                )
                if not match:
                    continue
                value = re.sub(LEADING_VALUE_NOISE_PATTERN, "", match.group(1).strip("：: "))
                value = self._clean_block_line(value)
                if not value or self._normalize_label_key(value) in alias_keys:
                    continue
                return self._compact_text(value, limit)
        return ""

    def _extract_labeled_block(self, text: str, patterns: List[str], max_items: int = 4, limit: int = 160) -> str:
        lines = str(text or "").replace("\r\n", "\n").replace("\r", "\n").split("\n")
        for index, raw in enumerate(lines):
            stripped = str(raw or "").strip()
            if not stripped:
                continue
            if not any(re.search(pattern, stripped, flags=re.IGNORECASE) for pattern in patterns):
                continue
            collected: List[str] = []
            inline = stripped
            for pattern in patterns:
                inline = re.sub(pattern, "", inline, count=1, flags=re.IGNORECASE)
            inline = self._clean_block_line(inline.strip("：: "))
            if inline:
                return self._compact_text(inline, limit)
            for next_raw in lines[index + 1:]:
                next_stripped = str(next_raw or "").strip()
                if not next_stripped:
                    if collected:
                        break
                    continue
                if self._detect_heading(next_stripped):
                    break
                if re.match(r"^(?:[A-Za-z一二三四五六七八九十0-9]{1,12}|第[一二三四五六七八九十0-9]{1,4}[章节部分项])\s*[:：]$", next_stripped):
                    break
                if self._looks_like_field_label(next_stripped) and not re.match(r"^(?:[-*•●▪◦]+|\d+[.、）)]|\|)", next_stripped):
                    break
                candidate = self._clean_block_line(next_stripped)
                if candidate:
                    collected.append(candidate)
                if len(collected) >= max_items:
                    break
            if collected:
                deduped: List[str] = []
                seen = set()
                for item in collected:
                    key = re.sub(r"\s+", "", item)
                    if not item or key in seen:
                        continue
                    seen.add(key)
                    deduped.append(item)
                if deduped:
                    return self._compact_text("；".join(deduped), limit)
        return ""

    def _extract_section_summary(self, sections: List[Dict[str, str]], title_patterns: List[str], limit: int = 160) -> str:
        rows: List[str] = []
        seen = set()
        for section in sections:
            title = str(section.get("title", "")).strip()
            if not title or not any(re.search(pattern, title, flags=re.IGNORECASE) for pattern in title_patterns):
                continue
            summary = self._summarize_block(section.get("body", ""), max_items=4, limit=limit)
            key = re.sub(r"\s+", "", summary)
            if summary and key not in seen:
                seen.add(key)
                rows.append(summary)
            if len(rows) >= 2:
                break
        return self._compact_text("；".join(rows), limit) if rows else ""

    def _keyword_extract(self, text: str) -> Dict[str, str]:
        lower = text.lower()
        node_map: Dict[str, str] = {}
        sections = self._split_markdown_sections(text)
        table_pairs = self._extract_table_pairs(text)

        def pick(patterns: List[str], name: str):
            for pattern in patterns:
                match = re.search(pattern, text, flags=re.IGNORECASE)
                if match:
                    node_map[name] = match.group(1).strip()
                    return

        def fill(name: str, labels: List[str], titles: List[str], limit: int = 160):
            if node_map.get(name):
                return
            value = table_pairs.get(name, "")
            if not value:
                aliases = NODE_FIELD_ALIASES.get(name, [])
                value = self._extract_inline_field(text, aliases, limit=limit) if aliases else ""
            if not value and labels:
                value = self._extract_labeled_block(text, labels, limit=limit)
            if not value and titles:
                value = self._extract_section_summary(sections, titles, limit=limit)
            if value:
                node_map[name] = value

        pick([r"(?:客户细分|目标用户|目标客户)[:：是为]\s*([^\n，。；]{2,50})"], "客户细分")
        pick([r"(?:用户画像|典型用户|persona)[:：是为]\s*([^\n，。；]{2,60})"], "用户画像")
        pick([r"(?:价值主张|核心价值|解决方案)[:：是为]\s*([^\n，。；]{2,80})"], "价值主张")
        pick([r"(?:渠道|获客渠道)[:：是为]\s*([^\n，。；]{2,80})"], "渠道")
        pick([r"(?:收入|收入模型|盈利方式)[:：是为]\s*([^\n，。；]{2,80})"], "收入")
        pick([r"(?:成本|成本结构)[:：是为]\s*([^\n，。；]{2,80})"], "成本")
        pick([r"(?:关键资源|核心资源|团队资源)[:：是为]\s*([^\n，。；]{2,80})"], "关键资源")
        pick([r"(?:假设|核心假设)[:：是为]\s*([^\n，。；]{2,80})"], "核心假设")
        pick([r"(?:验证方法|验证动作|测试方法)[:：是为]\s*([^\n，。；]{2,80})"], "验证方法")
        pick([r"(?:数据指标|关键指标)[:：是为]\s*([^\n，。；]{2,80})"], "数据指标")
        pick([r"(?:调研数据|问卷数据|访谈数据)[:：是为]\s*([^\n，。；]{2,80})"], "调研数据")
        pick([r"(?:结论|验证结论)[:：是为]\s*([^\n，。；]{2,80})"], "结论")
        pick([r"(?:市场规模|TAM|SAM|SOM)[:：是为]\s*([^\n，。；]{2,120})"], "市场规模")
        pick([r"(?:盈利模型|盈利周期|回本路径)[:：是为]\s*([^\n，。；]{2,120})"], "盈利模型")
        pick([r"(?:增长路径|增长策略)[:：是为]\s*([^\n，。；]{2,120})"], "增长路径")
        pick([r"(?:里程碑|计划节点)[:：是为]\s*([^\n，。；]{2,120})"], "里程碑")
        pick([r"(?:合规|伦理|资质)[:：是为]\s*([^\n，。；]{2,120})"], "合规伦理")
        pick([r"(?:竞品|竞争对手|替代品)[:：是为]\s*([^\n，。；]{2,120})"], "竞品对比")
        pick([r"(?:创新点|技术创新|模式创新)[:：是为]\s*([^\n，。；]{2,120})"], "创新点")
        pick([r"(?:团队分工|岗位分工|职责分工)[:：是为]\s*([^\n，。；]{2,120})"], "团队分工")
        pick([r"(?:供应链|供应商)[:：是为]\s*([^\n，。；]{2,120})"], "供应链")
        pick([r"(?:服务机制|售后|客户服务)[:：是为]\s*([^\n，。；]{2,120})"], "服务机制")
        pick([r"(?:现金流|回款周期)[:：是为]\s*([^\n，。；]{2,120})"], "现金流")
        pick([r"(?:支付意愿|愿付价格)[:：是为]\s*([^\n，。；]{2,120})"], "支付意愿")
        pick([r"(?:定价策略|定价方式)[:：是为]\s*([^\n，。；]{2,120})"], "定价策略")
        pick([r"(?:样本设计|样本量设计|对照组)[:：是为]\s*([^\n，。；]{2,120})"], "样本设计")
        pick([r"(?:授权边界|授权范围|授权)[:：是为]\s*([^\n，。；]{2,120})"], "授权边界")
        pick([r"(?:备选方案|应急预案|备用供应商)[:：是为]\s*([^\n，。；]{2,120})"], "备选方案")
        pick([r"(?:证据附件|附件索引|附件说明)[:：是为]\s*([^\n，。；]{2,120})"], "证据附件")
        pick([r"(?:痛点|核心问题)[:：是为]\s*([^\n，。；]{2,120})"], "痛点陈述")
        pick([r"(?:服务对象|受益对象|受益人群|目标受益者|帮扶对象)[:：是为]\s*([^\n，。；]{2,120})"], "服务对象")
        pick([r"(?:需求场景|服务场景|应用场景|使用场景|痛点场景)[:：是为]\s*([^\n，。；]{2,120})"], "需求场景")
        pick([r"(?:合作方|合作单位|合作机构|协同方|联动单位)[:：是为]\s*([^\n，。；]{2,120})"], "合作方")
        pick([r"(?:资源来源|资金来源|经费来源|资助来源|捐助来源|赞助来源|支持来源)[:：是为]\s*([^\n，。；]{2,120})"], "资源来源")
        pick([r"(?:预算安排|项目预算|经费预算|成本预算)[:：是为]\s*([^\n，。；]{2,120})"], "预算安排")
        pick([r"(?:社会价值|社会效益|公益价值|服务成效|社会影响)[:：是为]\s*([^\n，。；]{2,120})"], "社会价值")
        pick([r"(?:可持续机制|持续运营机制|持续机制|长期机制|自我造血机制)[:：是为]\s*([^\n，。；]{2,120})"], "可持续机制")

        fill("服务对象", [r"^(?:服务对象|受益对象|受益人群|目标受益者|帮扶对象)\s*[:：]?\s*"], [r"服务对象", r"受益对象", r"受益人群", r"用户画像"])
        fill("客户细分", [r"^(?:客户细分|目标用户|目标客户|典型用户)\s*[:：]?\s*"], [r"目标用户", r"用户画像", r"客户细分", r"服务对象"])
        fill("用户画像", [r"^(?:用户画像|典型用户|persona)\s*[:：]?\s*"], [r"用户画像", r"目标用户", r"服务对象"])
        fill("痛点陈述", [r"^(?:痛点|核心问题|需求痛点)\s*[:：]?\s*"], [r"项目背景", r"痛点", r"问题"])
        fill("需求场景", [r"^(?:需求场景|服务场景|应用场景|使用场景|痛点场景)\s*[:：]?\s*"], [r"需求场景", r"服务场景", r"项目背景", r"痛点"])
        fill("价值主张", [r"^(?:价值主张|核心价值|解决方案)\s*[:：]?\s*"], [r"价值主张", r"解决方案", r"项目目标", r"服务方案"])
        fill("服务机制", [r"^(?:服务机制|运行机制|交付方式|服务流程)\s*[:：]?\s*"], [r"服务机制", r"服务方案", r"服务流程", r"实施方案"])
        fill("合作方", [r"^(?:合作方|合作单位|合作机构|协同方|联动单位)\s*[:：]?\s*"], [r"合作方", r"协同", r"联动", r"共建"])
        fill("资源来源", [r"^(?:资源来源|资金来源|经费来源|资助来源|捐助来源|赞助来源|支持来源)\s*[:：]?\s*"], [r"资源来源", r"资金来源", r"经费来源", r"支持"])
        fill("预算安排", [r"^(?:预算安排|项目预算|经费预算|成本预算)\s*[:：]?\s*"], [r"预算", r"经费", r"成本结构"])
        fill("社会价值", [r"^(?:社会价值|社会效益|公益价值|服务成效|社会影响)\s*[:：]?\s*"], [r"社会价值", r"预期成果", r"服务成效", r"成效指标"])
        fill("可持续机制", [r"^(?:可持续机制|持续运营机制|持续机制|长期机制|自我造血机制)\s*[:：]?\s*"], [r"可持续", r"持续机制", r"长期机制"])
        fill("调研数据", [r"^(?:调研情况|前期调研|调研数据|问卷数据|访谈数据)\s*[:：]?\s*"], [r"调研", r"问卷", r"访谈"])
        fill("验证方法", [r"^(?:验证方法|验证动作|测试方法|试点方式|回访方式)\s*[:：]?\s*"], [r"验证", r"试点", r"回访", r"实验"])
        fill("数据指标", [r"^(?:数据指标|关键指标|评价指标|社会价值指标)\s*[:：]?\s*"], [r"指标", r"KPI", r"目标值"])
        fill("里程碑", [r"^(?:里程碑|计划节点|实施计划|推进步骤)\s*[:：]?\s*"], [r"里程碑", r"实施计划", r"推进步骤", r"阶段"])
        fill("关键资源", [r"^(?:关键资源|核心资源|团队资源)\s*[:：]?\s*"], [r"关键资源", r"资源来源", r"合作方"])
        fill("收入", [r"^(?:收入来源|收入口径|收费方式|收费路径|收入模型)\s*[:：]?\s*"], [r"收入来源", r"盈利模式", r"商业模式"])
        fill("成本", [r"^(?:成本控制|成本结构|关键成本|单次服务成本|履约成本)\s*[:：]?\s*"], [r"成本控制", r"成本结构", r"预算"])
        fill("盈利模型", [r"^(?:盈利模式|盈利模型|变现模式|商业模式)\s*[:：]?\s*"], [r"盈利模式", r"商业模式"])
        fill("增长路径", [r"^(?:增长路径|增长策略|获客渠道|推广路径)\s*[:：]?\s*"], [r"增长", r"渠道", r"推广"])
        fill("渠道", [r"^(?:渠道|获客渠道|推广渠道)\s*[:：]?\s*"], [r"渠道", r"推广", r"增长"])
        fill("支付意愿", [r"^(?:支付意愿|愿付价格|付费意愿)\s*[:：]?\s*"], [r"支付", r"定价", r"收入"])
        fill("定价策略", [r"^(?:定价策略|定价方式|收费标准|客单价)\s*[:：]?\s*"], [r"定价", r"收费"])
        fill("合规伦理", [r"^(?:合规|伦理|资质|隐私保护|风险与应对)\s*[:：]?\s*"], [r"合规", r"伦理", r"风险"])
        fill("竞品对比", [r"^(?:竞品对比|竞争对手|替代方案)\s*[:：]?\s*"], [r"竞品", r"替代"])
        fill("团队分工", [r"^(?:团队分工|岗位分工|职责分工)\s*[:：]?\s*"], [r"团队分工", r"团队"])
        fill("创新点", [r"^(?:创新点|技术创新|模式创新)\s*[:：]?\s*"], [r"创新"])
        fill("现金流", [r"^(?:现金流|回款周期|资金周转)\s*[:：]?\s*"], [r"现金流", r"财务"])
        fill("证据附件", [r"^(?:证据附件|附件索引|附件说明)\s*[:：]?\s*"], [r"附件", r"材料"])
        fill("供应链", [r"^(?:供应链|供应商)\s*[:：]?\s*"], [r"供应链", r"供应商"])
        fill("授权边界", [r"^(?:授权边界|授权范围|授权)\s*[:：]?\s*"], [r"授权", r"隐私", r"版权"])
        fill("备选方案", [r"^(?:备选方案|应急预案|备用供应商)\s*[:：]?\s*"], [r"备选方案", r"应急"])

        if "大学生" in text or "校园" in text:
            node_map.setdefault("客户细分", "校园大学生")
        if "农民" in text or "种植户" in text:
            node_map.setdefault("客户细分", "农户/种植户")
        if "老年" in text:
            node_map.setdefault("客户细分", "银发用户")
        if "tiktok" in lower or "抖音" in text or "小红书" in text:
            node_map.setdefault("渠道", "内容平台/短视频平台")
        if "访谈" in text or "问卷" in text:
            node_map.setdefault("调研数据", "包含问卷与访谈")
        if "a/b" in lower or "实验" in text or "对照组" in text:
            node_map.setdefault("验证方法", "实验验证")
        if "授权" in text or "版权" in text or "隐私" in text:
            node_map.setdefault("授权边界", "涉及授权/隐私/版权")
        if "售后" in text or "客服" in text:
            node_map.setdefault("服务机制", "售后/客服机制")
        if node_map.get("服务对象") and not node_map.get("客户细分"):
            node_map["客户细分"] = node_map.get("服务对象", "")
        if node_map.get("客户细分") and not node_map.get("用户画像"):
            node_map["用户画像"] = node_map.get("客户细分", "")
        if ("公益" in text or "志愿" in text or "社区" in text or "学校" in text) and node_map.get("客户细分"):
            node_map.setdefault("服务对象", node_map.get("客户细分", ""))
        if node_map.get("服务对象") and not node_map.get("用户画像"):
            node_map["用户画像"] = node_map.get("服务对象", "")
        if ("公益" in text or "志愿" in text or "服务" in text) and node_map.get("痛点陈述"):
            node_map.setdefault("需求场景", node_map.get("痛点陈述", ""))
        if node_map.get("资源来源") and not node_map.get("关键资源"):
            node_map["关键资源"] = node_map.get("资源来源", "")
        if node_map.get("预算安排") and not node_map.get("成本"):
            node_map["成本"] = node_map.get("预算安排", "")
        if node_map.get("收入") and not node_map.get("盈利模型"):
            node_map["盈利模型"] = node_map.get("收入", "")
        if node_map.get("验证方法"):
            validation_text = node_map.get("验证方法", "")
            if any(token in validation_text for token in ["访谈", "问卷", "回访", "试点", "样本"]):
                if not node_map.get("调研数据") or node_map.get("调研数据") in {"包含问卷与访谈", "实验验证"}:
                    node_map["调研数据"] = validation_text
        if node_map.get("社会价值") and not node_map.get("数据指标"):
            node_map["数据指标"] = node_map.get("社会价值", "")
        if not node_map.get("价值主张") and any(token in text for token in ["公益", "志愿", "受益", "帮扶"]):
            if node_map.get("服务机制"):
                node_map["价值主张"] = node_map.get("服务机制", "")
            elif node_map.get("社会价值"):
                node_map["价值主张"] = node_map.get("社会价值", "")
        if any(token in text for token in ["合作", "联动", "协同", "共建"]):
            node_map.setdefault("合作方", "学校/社区/公益机构/合作伙伴")
        if any(token in text for token in ["资助", "捐赠", "赞助", "财政", "基金会", "社会支持"]):
            node_map.setdefault("资源来源", "资金/物资/人力支持")
        if "预算" in text or "经费" in text:
            node_map.setdefault("预算安排", "已提及预算安排")
        if any(token in text for token in ["社会价值", "社会效益", "服务成效", "满意度", "覆盖人数", "服务人次"]):
            node_map.setdefault("社会价值", "已提及社会价值目标")
        if any(token in text for token in ["可持续", "长期机制", "持续运营", "持续支持"]):
            node_map.setdefault("可持续机制", "已提及持续运营机制")
        return node_map

    def _llm_extract(self, text: str) -> Dict[str, str]:
        if not HYPERGRAPH_USE_LLM_EXTRACT or len(text.strip()) < 80:
            return {}
        keys = sorted({node for schema in self.schemas for node in schema.nodes})
        prompt = (
            "你是创业BP信息抽取器。请从文本中提取以下节点，输出严格JSON对象，缺失填空字符串。"
            f"节点: {keys}。只返回JSON。\n文本:\n{text[:2200]}"
        )
        parsed, _err = deepseek_generate_json(prompt=prompt, model=LLM_MODEL, timeout=20)
        if parsed is None:
            return {}
        cleaned = {}
        for key in keys:
            value = parsed.get(key, "")
            if isinstance(value, str) and value.strip():
                cleaned[key] = value.strip()
        return cleaned

    def extract_nodes(self, text: str) -> Dict[str, str]:
        return {**self._keyword_extract(text), **self._llm_extract(text)}

    def build_hypergraph(self, node_values: Dict[str, str], project_type: Any = "") -> Dict[str, Any]:
        edge_map: Dict[str, Set[str]] = {}
        for schema in self.active_schemas(project_type):
            edge_nodes: Set[str] = set()
            for node_name in schema.nodes:
                value = node_values.get(node_name, "").strip()
                if value:
                    edge_nodes.add(f"{node_name}:{value}")
            edge_map[schema.edge_type] = edge_nodes

        if hnx is None:
            graph_obj = {"type": "fallback", "edges": {k: sorted(v) for k, v in edge_map.items()}}
        else:
            graph_obj = hnx.Hypergraph(edge_map)

        return {"graph": graph_obj, "edge_map": edge_map}

    def check_closure(self, node_values: Dict[str, str], project_type: Any = "") -> List[Dict[str, Any]]:
        results: List[Dict[str, Any]] = []
        for schema in self.active_schemas(project_type):
            missing_nodes = [node for node in schema.nodes if not node_values.get(node, "").strip()]
            results.append(
                {
                    "hyperedge_type": schema.edge_type,
                    "status": "closed" if not missing_nodes else "broken",
                    "missing_nodes": missing_nodes,
                    "rules": schema.rules,
                }
            )
        return results

    def mark_abnormal_nodes(self, issues: List[Dict[str, Any]], node_values: Dict[str, str]) -> List[str]:
        abnormal_nodes: Set[str] = set()
        for issue in issues:
            for node in RULE_TO_NODES.get(issue.get("rule_id", ""), []):
                if node_values.get(node):
                    abnormal_nodes.add(node)
        return sorted(abnormal_nodes)

    def build_and_validate(self, text: str, project_type: Any = "") -> Dict[str, Any]:
        nodes = self.extract_nodes(text)
        hypergraph_payload = self.build_hypergraph(nodes, project_type=project_type)
        closure = self.check_closure(nodes, project_type=project_type)
        return {
            "nodes": nodes,
            "hypergraph": hypergraph_payload["graph"],
            "edge_map": hypergraph_payload["edge_map"],
            "closure": closure,
        }
