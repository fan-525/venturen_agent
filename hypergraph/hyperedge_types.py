from dataclasses import dataclass
from typing import Dict, List, Any, Union  # 新增：导入Union

# 超边节点：role-node键值对
HyperEdgeNode = Dict[str, str]
# 超边约束：字符串/可执行函数（适配Python 3.9的写法）
HyperEdgeConstraint = Union[str, callable]  # 关键修改：用Union替代|

@dataclass
class HyperEdge:
    """超边数据类：严格遵循文档定义"""
    hyperedge_id: str
    type: str  # 超边类型：BusinessModelConsistency等
    nodes: HyperEdgeNode  # {role: node_name}
    constraints: HyperEdgeConstraint  # 一致性约束
    severity: str  # high/medium/low
    trigger_message: str  # 触发提示
    impact: str  # 问题影响
    fix_task: str  # 修复任务

# 6类核心超边类型（文档指定）
HYPEREDGE_TYPES = [
    "BusinessModelConsistency",
    "HypothesisEvidenceConclusion",
    "MarketSizingChair",
    "FinancialSelfConsistency",
    "CompetitionScoreMapping",
    "LearningPathUnit"
]

def create_hyperedge(hyperedge_id: str, type: str, nodes: HyperEdgeNode, constraints: HyperEdgeConstraint,
                     severity: str, trigger_message: str, impact: str, fix_task: str) -> HyperEdge:
    """创建超边实例：校验类型"""
    if type not in HYPEREDGE_TYPES:
        raise ValueError(f"超边类型{type}不在核心类型中，可选：{HYPEREDGE_TYPES}")
    return HyperEdge(
        hyperedge_id=hyperedge_id,
        type=type,
        nodes=nodes,
        constraints=constraints,
        severity=severity,
        trigger_message=trigger_message,
        impact=impact,
        fix_task=fix_task
    )