"""
干预策略管理API路由
"""
import json
import os
import threading
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional
from uuid import uuid1

from fastapi import Body, HTTPException, Query
from pydantic import BaseModel, Field

from app.shared import now_iso, ok, err

DATA_DIR = "./data"
INTERVENTION_STRATEGIES_PATH = os.path.join(DATA_DIR, "intervention_strategies.json")
STUDENT_INTERVENTIONS_PATH = os.path.join(DATA_DIR, "student_interventions.json")

# 线程锁
_INTERVENTION_STRATEGIES_LOCK = threading.Lock()
_STUDENT_INTERVENTIONS_LOCK = threading.Lock()

# 缓存
_INTERVENTION_STRATEGIES: Dict[str, Any] = {"strategies": [], "preset_strategies": []}
_INTERVENTION_STRATEGIES_LOADED = False
_STUDENT_INTERVENTIONS: List[Dict[str, Any]] = []
_STUDENT_INTERVENTIONS_LOADED = False

CN_TZ = timezone(timedelta(hours=8))


# ==================== 数据模型 ====================

class InterventionStrategy(BaseModel):
    """干预策略模型"""
    strategy_id: str = Field(default_factory=lambda: str(uuid1()))
    name: str = Field(..., description="策略名称")
    description: str = Field(..., description="策略描述")
    trigger_conditions: Dict[str, Any] = Field(..., description="触发条件")
    strategy_parameters: Dict[str, Any] = Field(..., description="策略参数")
    category: str = Field(..., description="策略分类")
    difficulty: str = Field(..., description="难度级别: low/medium/high")
    expected_outcome: str = Field(..., description="预期成果")
    teacher_id: str = Field(..., description="创建教师ID")
    is_preset: bool = Field(default=False, description="是否为预设策略")
    is_active: bool = Field(default=True, description="是否激活")
    created_at: str = Field(default_factory=now_iso)
    updated_at: str = Field(default_factory=now_iso)


class InterventionRecord(BaseModel):
    """学生干预记录模型"""
    intervention_id: str = Field(default_factory=lambda: str(uuid1()))
    student_id: str = Field(..., description="学生ID")
    project_id: str = Field(..., description="项目ID")
    version: int = Field(..., description="项目版本")
    strategy_id: str = Field(..., description="策略ID")
    strategy_name: str = Field(..., description="策略名称")
    strategy_parameters: Dict[str, Any] = Field(..., description="策略参数")
    applied_at: str = Field(default_factory=now_iso)
    applied_by: str = Field(..., description="应用教师ID")
    outcome: str = Field(default="", description="干预结果")
    status: str = Field(default="pending", description="状态: pending/in_progress/completed")
    notes: str = Field(default="", description="备注")


class TeacherCapabilityProfile(BaseModel):
    """教师能力画像模型"""
    teacher_id: str = Field(..., description="教师ID")
    teacher_name: str = Field(..., description="教师姓名")
    generated_at: str = Field(default_factory=now_iso)
    
    # 5维度能力
    dimension_scores: Dict[str, float] = Field(default_factory=lambda: {
        "instructional_design": 0.0,  # 教学设计能力
        "diagnostic_assessment": 0.0,  # 诊断评估能力
        "intervention_execution": 0.0,  # 干预执行能力
        "feedback_quality": 0.0,  # 反馈质量
        "adaptive_learning": 0.0  # 自适应学习引导
    })
    
    # 行为诊断
    behavior_diagnosis: Dict[str, Any] = Field(default_factory=lambda: {
        "total_interventions": 0,
        "intervention_success_rate": 0.0,
        "avg_response_time": 0.0,
        "most_used_categories": [],
        "least_used_categories": []
    })
    
    # 证据缺口汇总
    evidence_gaps: List[Dict[str, Any]] = Field(default_factory=list)
    
    # 教学建议
    teaching_recommendations: List[str] = Field(default_factory=list)


# ==================== 数据加载与保存 ====================

def _load_intervention_strategies() -> None:
    """加载干预策略数据"""
    global _INTERVENTION_STRATEGIES, _INTERVENTION_STRATEGIES_LOADED
    if _INTERVENTION_STRATEGIES_LOADED:
        return
    
    if os.path.exists(INTERVENTION_STRATEGIES_PATH):
        try:
            with open(INTERVENTION_STRATEGIES_PATH, "r", encoding="utf-8") as f:
                data = json.load(f)
                _INTERVENTION_STRATEGIES = data if isinstance(data, dict) else {
                    "strategies": [], "preset_strategies": []
                }
        except Exception:
            _INTERVENTION_STRATEGIES = {"strategies": [], "preset_strategies": []}
    else:
        _INTERVENTION_STRATEGIES = {"strategies": [], "preset_strategies": []}
    
    _INTERVENTION_STRATEGIES_LOADED = True


def _save_intervention_strategies() -> None:
    """保存干预策略数据"""
    os.makedirs(DATA_DIR, exist_ok=True)
    with open(INTERVENTION_STRATEGIES_PATH, "w", encoding="utf-8") as f:
        json.dump(_INTERVENTION_STRATEGIES, f, ensure_ascii=False, indent=2)


def _load_student_interventions() -> None:
    """加载学生干预记录数据"""
    global _STUDENT_INTERVENTIONS, _STUDENT_INTERVENTIONS_LOADED
    if _STUDENT_INTERVENTIONS_LOADED:
        return
    
    if os.path.exists(STUDENT_INTERVENTIONS_PATH):
        try:
            with open(STUDENT_INTERVENTIONS_PATH, "r", encoding="utf-8") as f:
                data = json.load(f)
                _STUDENT_INTERVENTIONS = data.get("interventions", []) if isinstance(data, dict) else []
                if isinstance(data, list):
                    _STUDENT_INTERVENTIONS = data
        except Exception:
            _STUDENT_INTERVENTIONS = []
    else:
        _STUDENT_INTERVENTIONS = []
    
    _STUDENT_INTERVENTIONS_LOADED = True


def _save_student_interventions() -> None:
    """保存学生干预记录数据"""
    os.makedirs(DATA_DIR, exist_ok=True)
    with open(STUDENT_INTERVENTIONS_PATH, "w", encoding="utf-8") as f:
        json.dump({"interventions": _STUDENT_INTERVENTIONS}, f, ensure_ascii=False, indent=2)


# ==================== 干预策略管理 ====================

def create_intervention_strategy(
    name: str,
    description: str,
    trigger_conditions: Dict[str, Any],
    strategy_parameters: Dict[str, Any],
    category: str,
    difficulty: str,
    expected_outcome: str,
    teacher_id: str
) -> Dict[str, Any]:
    """创建干预策略"""
    with _INTERVENTION_STRATEGIES_LOCK:
        _load_intervention_strategies()
        
        strategy_id = str(uuid1())
        strategy = {
            "strategy_id": strategy_id,
            "name": name,
            "description": description,
            "trigger_conditions": trigger_conditions,
            "strategy_parameters": strategy_parameters,
            "category": category,
            "difficulty": difficulty,
            "expected_outcome": expected_outcome,
            "teacher_id": teacher_id,
            "is_preset": False,
            "is_active": True,
            "created_at": now_iso(),
            "updated_at": now_iso()
        }
        
        _INTERVENTION_STRATEGIES["strategies"].append(strategy)
        _save_intervention_strategies()
        
        return strategy


def update_intervention_strategy(
    strategy_id: str,
    name: Optional[str] = None,
    description: Optional[str] = None,
    trigger_conditions: Optional[Dict[str, Any]] = None,
    strategy_parameters: Optional[Dict[str, Any]] = None,
    category: Optional[str] = None,
    difficulty: Optional[str] = None,
    expected_outcome: Optional[str] = None,
    is_active: Optional[bool] = None
) -> Optional[Dict[str, Any]]:
    """更新干预策略"""
    with _INTERVENTION_STRATEGIES_LOCK:
        _load_intervention_strategies()
        
        # 查找策略
        strategy = None
        for s in _INTERVENTION_STRATEGIES["strategies"]:
            if s["strategy_id"] == strategy_id:
                strategy = s
                break
        
        if not strategy:
            return None
        
        # 更新字段
        if name is not None:
            strategy["name"] = name
        if description is not None:
            strategy["description"] = description
        if trigger_conditions is not None:
            strategy["trigger_conditions"] = trigger_conditions
        if strategy_parameters is not None:
            strategy["strategy_parameters"] = strategy_parameters
        if category is not None:
            strategy["category"] = category
        if difficulty is not None:
            strategy["difficulty"] = difficulty
        if expected_outcome is not None:
            strategy["expected_outcome"] = expected_outcome
        if is_active is not None:
            strategy["is_active"] = is_active
        
        strategy["updated_at"] = now_iso()
        _save_intervention_strategies()
        
        return strategy


def delete_intervention_strategy(strategy_id: str) -> bool:
    """删除干预策略"""
    with _INTERVENTION_STRATEGIES_LOCK:
        _load_intervention_strategies()
        
        original_length = len(_INTERVENTION_STRATEGIES["strategies"])
        _INTERVENTION_STRATEGIES["strategies"] = [
            s for s in _INTERVENTION_STRATEGIES["strategies"]
            if s["strategy_id"] != strategy_id
        ]
        
        if len(_INTERVENTION_STRATEGIES["strategies"]) == original_length:
            return False
        
        _save_intervention_strategies()
        return True


def get_all_intervention_strategies(teacher_id: Optional[str] = None) -> List[Dict[str, Any]]:
    """获取所有干预策略"""
    with _INTERVENTION_STRATEGIES_LOCK:
        _load_intervention_strategies()
        
        strategies = []
        
        # 添加自定义策略
        for strategy in _INTERVENTION_STRATEGIES["strategies"]:
            if teacher_id is None or strategy["teacher_id"] == teacher_id:
                strategies.append(strategy.copy())
        
        # 添加预设策略
        for strategy in _INTERVENTION_STRATEGIES["preset_strategies"]:
            strategies.append(strategy.copy())
        
        # 按更新时间排序
        strategies.sort(key=lambda x: x.get("updated_at", ""), reverse=True)
        
        return strategies


def get_preset_strategies() -> List[Dict[str, Any]]:
    """获取预设策略库"""
    with _INTERVENTION_STRATEGIES_LOCK:
        _load_intervention_strategies()
        return [s.copy() for s in _INTERVENTION_STRATEGIES["preset_strategies"]]


# ==================== 学生干预记录 ====================

def apply_intervention_to_student(
    student_id: str,
    project_id: str,
    version: int,
    strategy_id: str,
    strategy_name: str,
    strategy_parameters: Dict[str, Any],
    applied_by: str,
    notes: str = ""
) -> Dict[str, Any]:
    """应用干预策略到学生"""
    with _STUDENT_INTERVENTIONS_LOCK:
        _load_student_interventions()
        
        intervention_id = str(uuid1())
        intervention = {
            "intervention_id": intervention_id,
            "student_id": student_id,
            "project_id": project_id,
            "version": version,
            "strategy_id": strategy_id,
            "strategy_name": strategy_name,
            "strategy_parameters": strategy_parameters,
            "applied_at": now_iso(),
            "applied_by": applied_by,
            "outcome": "",
            "status": "pending",
            "notes": notes
        }
        
        _STUDENT_INTERVENTIONS.append(intervention)
        _save_student_interventions()
        
        return intervention


def get_student_intervention_history(
    student_id: str,
    project_id: Optional[str] = None,
    limit: int = 50
) -> List[Dict[str, Any]]:
    """获取学生干预历史"""
    with _STUDENT_INTERVENTIONS_LOCK:
        _load_student_interventions()
        
        interventions = [
            i.copy() for i in _STUDENT_INTERVENTIONS
            if i["student_id"] == student_id
        ]
        
        if project_id:
            interventions = [i for i in interventions if i["project_id"] == project_id]
        
        # 按应用时间倒序
        interventions.sort(key=lambda x: x.get("applied_at", ""), reverse=True)
        
        return interventions[:limit]


def generate_student_intervention_summary(student_id: str) -> Dict[str, Any]:
    """生成学生干预摘要"""
    with _STUDENT_INTERVENTIONS_LOCK:
        _load_student_interventions()
        
        interventions = [
            i for i in _STUDENT_INTERVENTIONS
            if i["student_id"] == student_id
        ]
        
        if not interventions:
            return {
                "student_id": student_id,
                "total_interventions": 0,
                "summary": "暂无干预记录",
                "category_distribution": {},
                "status_distribution": {},
                "recent_interventions": []
            }
        
        # 统计分析
        total_interventions = len(interventions)
        category_distribution: Dict[str, int] = {}
        status_distribution: Dict[str, int] = {}
        
        for intervention in interventions:
            category = intervention.get("strategy_parameters", {}).get("focus_area", "unknown")
            category_distribution[category] = category_distribution.get(category, 0) + 1
            
            status = intervention.get("status", "unknown")
            status_distribution[status] = status_distribution.get(status, 0) + 1
        
        # 最近干预
        recent_interventions = sorted(
            interventions,
            key=lambda x: x.get("applied_at", ""),
            reverse=True
        )[:5]
        
        return {
            "student_id": student_id,
            "total_interventions": total_interventions,
            "summary": f"该学生共接受{total_interventions}次干预，覆盖{len(category_distribution)}个类别",
            "category_distribution": category_distribution,
            "status_distribution": status_distribution,
            "recent_interventions": recent_interventions
        }


# ==================== 教师能力画像生成 ====================

def generate_teacher_capability_profile(
    teacher_id: str,
    teacher_name: str
) -> Dict[str, Any]:
    """生成教师能力画像"""
    with _STUDENT_INTERVENTIONS_LOCK:
        with _INTERVENTION_STRATEGIES_LOCK:
            _load_student_interventions()
            _load_intervention_strategies()
            
            # 获取该教师的干预记录
            interventions = [
                i for i in _STUDENT_INTERVENTIONS
                if i.get("applied_by") == teacher_id
            ]
            
            # 初始化维度分数
            dimension_scores = {
                "instructional_design": 0.0,  # 教学设计能力
                "diagnostic_assessment": 0.0,  # 诊断评估能力
                "intervention_execution": 0.0,  # 干预执行能力
                "feedback_quality": 0.0,  # 反馈质量
                "adaptive_learning": 0.0  # 自适应学习引导
            }
            
            # 行为诊断
            behavior_diagnosis = {
                "total_interventions": len(interventions),
                "intervention_success_rate": 0.0,
                "avg_response_time": 0.0,
                "most_used_categories": [],
                "least_used_categories": []
            }
            
            # 证据缺口汇总
            evidence_gaps: List[Dict[str, Any]] = []
            
            # 教学建议
            teaching_recommendations: List[str] = []
            
            if interventions:
                # 统计类别使用情况
                category_usage: Dict[str, int] = {}
                for intervention in interventions:
                    focus_area = intervention.get("strategy_parameters", {}).get("focus_area", "unknown")
                    category_usage[focus_area] = category_usage.get(focus_area, 0) + 1
                
                # 排序
                sorted_categories = sorted(
                    category_usage.items(),
                    key=lambda x: x[1],
                    reverse=True
                )
                
                behavior_diagnosis["most_used_categories"] = [
                    {"category": cat, "count": count}
                    for cat, count in sorted_categories[:3]
                ]
                
                behavior_diagnosis["least_used_categories"] = [
                    {"category": cat, "count": count}
                    for cat, count in sorted_categories[-3:]
                ]
                
                # 计算成功率
                completed = sum(1 for i in interventions if i.get("status") == "completed")
                behavior_diagnosis["intervention_success_rate"] = (
                    completed / len(interventions) * 100 if interventions else 0
                )
                
                # 计算维度分数
                if len(interventions) >= 10:
                    # 有足够数据时进行详细评估
                    dimension_scores["instructional_design"] = min(100.0, len(interventions) * 5)
                    dimension_scores["diagnostic_assessment"] = min(100.0, len(category_usage) * 15)
                    dimension_scores["intervention_execution"] = behavior_diagnosis["intervention_success_rate"]
                    dimension_scores["feedback_quality"] = min(100.0, len([i for i in interventions if i.get("notes")]) * 10)
                    dimension_scores["adaptive_learning"] = min(100.0, len(sorted_categories) * 20)
                else:
                    # 数据不足时给予基础分
                    base_score = 50.0
                    for key in dimension_scores:
                        dimension_scores[key] = base_score
                
                # 生成教学建议
                if dimension_scores["intervention_execution"] < 60:
                    teaching_recommendations.append("建议加强干预策略的执行和跟进，提高干预完成率")
                
                if len(sorted_categories) < 3:
                    teaching_recommendations.append("建议拓展干预策略的类别覆盖范围，提供更全面的指导")
                
                if dimension_scores["feedback_quality"] < 60:
                    teaching_recommendations.append("建议在干预过程中提供更详细的反馈和指导说明")
                
            else:
                teaching_recommendations.append("建议积极使用干预策略，积累教学经验")
                # 新教师给予基础分
                for key in dimension_scores:
                    dimension_scores[key] = 40.0
            
            return {
                "teacher_id": teacher_id,
                "teacher_name": teacher_name,
                "generated_at": now_iso(),
                "dimension_scores": dimension_scores,
                "behavior_diagnosis": behavior_diagnosis,
                "evidence_gaps": evidence_gaps,
                "teaching_recommendations": teaching_recommendations
            }