import json
from typing import Dict, Set, Tuple

from common.deepseek_client import deepseek_generate_json


class RuleOptimizer:
    def __init__(self):
        self._rule_ids = ["H5", "H6", "H7"]

    def baseline_h567(self, text: str) -> Set[str]:
        # 兼容旧评估脚本：保留最小关键词基线
        lowered = text.lower()
        triggered: Set[str] = set()
        if ("需求" in text or "痛点" in text) and not any(k in text for k in ["问卷", "访谈", "行为数据", "样本"]):
            triggered.add("H5")
        if ("竞品" in text or "竞争对手" in text) and any(k in lowered for k in ["跨行业", "不同赛道"]):
            triggered.add("H6")
        if any(k in text for k in ["创新", "领先", "差异化"]) and not any(k in text for k in ["指标", "实验", "测试", "对照组"]):
            triggered.add("H7")
        return triggered

    def _judge_with_llm(self, text: str, nodes: Dict[str, str], track: str) -> Dict[str, str]:
        prompt = (
            "你是双创一致性优化规则判定器。请仅判断H5/H6/H7是否触发，并返回JSON对象。\n"
            "输出格式:"
            "{\"hits\":[{\"rule_id\":\"H5\",\"hit\":true,\"reason\":\"...\"},{\"rule_id\":\"H6\",\"hit\":false,\"reason\":\"...\"},{\"rule_id\":\"H7\",\"hit\":true,\"reason\":\"...\"}]}\n"
            "要求: rule_id只能是H5/H6/H7; reason要具体、可复核。\n"
            f"项目赛道: {track}\n"
            f"超图节点: {json.dumps(nodes, ensure_ascii=False)}\n"
            f"文本:\n{text[:5000]}"
        )
        parsed, err = deepseek_generate_json(prompt=prompt, timeout=30)
        if parsed is None:
            return {}

        rows = parsed.get("hits", [])
        if not isinstance(rows, list):
            return {}

        result: Dict[str, str] = {}
        for row in rows:
            if not isinstance(row, dict):
                continue
            rid = str(row.get("rule_id", "")).strip().upper()
            if rid not in self._rule_ids:
                continue
            if bool(row.get("hit", False)):
                reason = str(row.get("reason", "")).strip() or "LLM判定触发优化规则"
                result[rid] = reason
        return result

    def optimize_h5(self, text: str, track: str = "default") -> Tuple[bool, str]:
        rows = self._judge_with_llm(text=text, nodes={}, track=track)
        return ("H5" in rows, rows.get("H5", ""))

    def optimize_h6(self, text: str, nodes: Dict[str, str], track: str = "default") -> Tuple[bool, str]:
        rows = self._judge_with_llm(text=text, nodes=nodes, track=track)
        return ("H6" in rows, rows.get("H6", ""))

    def optimize_h7(self, text: str, track: str = "default") -> Tuple[bool, str]:
        rows = self._judge_with_llm(text=text, nodes={}, track=track)
        return ("H7" in rows, rows.get("H7", ""))

    def optimize_h567(self, text: str, nodes: Dict[str, str], track: str = "default") -> Dict[str, str]:
        result = self._judge_with_llm(text=text, nodes=nodes, track=track)
        if result:
            return result

        # LLM失败时回退到极简基线，保证系统可用
        fallback_hits = self.baseline_h567(text)
        fallback_reason = {
            "H5": "需求主张缺少可核验调研证据。",
            "H6": "竞品对比边界不一致，可比性不足。",
            "H7": "创新叙述缺少可量化验证指标。"
        }
        return {rid: fallback_reason[rid] for rid in fallback_hits}
