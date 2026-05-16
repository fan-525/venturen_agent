import json
import os
from typing import Any, Dict, List

from dotenv import load_dotenv

from agents.local_knowledge import append_local_knowledge_section, build_local_knowledge_context, build_structured_retrieval_trace
from common.deepseek_client import deepseek_generate
from common.prompt_loader import render_prompt

load_dotenv()


def _clean_env_value(value: str) -> str:
    text = (value or "").strip()
    if len(text) >= 2 and text[0] == text[-1] and text[0] in {"'", '"'}:
        text = text[1:-1].strip()
    return text


def _resolve_api_key() -> str:
    key = _clean_env_value(os.getenv("DEEPSEEK_API_KEY", ""))
    if not key:
        key = _clean_env_value(os.getenv("OPENAI_API_KEY", ""))
    return key


def _resolve_model() -> str:
    value = _clean_env_value(os.getenv("DEEPSEEK_MODEL", "deepseek-chat"))
    return value or "deepseek-chat"


def _resolve_timeout() -> int:
    raw = _clean_env_value(os.getenv("JUDGE_TIMEOUT", os.getenv("DEEPSEEK_TIMEOUT", "180")))
    try:
        timeout = int(raw)
    except Exception:
        timeout = 180
    return max(20, min(timeout, 300))


def _format_history(history: List[Dict[str, str]]) -> str:
    if not history:
        return "无历史对话"
    return "\n".join([f"- {row.get('role', 'user')}: {row.get('content', '')}" for row in history[-24:]])


def _parse_analysis_context(analysis_context: str) -> Dict[str, Any]:
    try:
        payload = json.loads(str(analysis_context or "{}"))
    except Exception:
        payload = {}
    return payload if isinstance(payload, dict) else {}


def _first_issue(analysis_context: str) -> Dict[str, Any]:
    payload = _parse_analysis_context(analysis_context)
    rows = payload.get("top_issues", [])
    if isinstance(rows, list) and rows:
        first = rows[0]
        if isinstance(first, dict):
            return first
    return {}


def _is_start_signal(text: str) -> bool:
    value = str(text or "").strip()
    return any(token in value for token in ["现在开始提问", "再次开始提问", "开始提问"])


def _detect_round_stage(user_question: str, conversation_history: List[Dict[str, str]]) -> str:
    question = str(user_question or "").strip()
    if _is_start_signal(question):
        return "ask"

    rows = conversation_history if isinstance(conversation_history, list) else []
    last_start = -1
    for idx, row in enumerate(rows):
        if str(row.get("role", "")).strip() != "user":
            continue
        if _is_start_signal(str(row.get("content", ""))):
            last_start = idx
    if last_start < 0:
        return "ask"

    answer_count = 0
    for row in rows[last_start + 1:]:
        if str(row.get("role", "")).strip() != "user":
            continue
        content = str(row.get("content", "")).strip()
        if not content or _is_start_signal(content):
            continue
        answer_count += 1
    if answer_count <= 1:
        return "followup"
    return "model_answer"


def _last_user_answer(conversation_history: List[Dict[str, str]]) -> str:
    for row in reversed(conversation_history or []):
        if str(row.get("role", "")).strip() == "user":
            content = str(row.get("content", "")).strip()
            if content and (not _is_start_signal(content)):
                return content
    return ""


def _valid_output(stage: str, text: str) -> bool:
    output = str(text or "").strip()
    if len(output) < 80:
        return False
    required_map = {
        "ask": ["### 评委提问", "### 作答要求"],
        "followup": ["### 继续追问", "### 薄弱点", "### 回答要求"],
        "model_answer": ["### 评委参考答案", "### 本轮结论", "### 下一步"],
    }
    required = required_map.get(stage, [])
    return all(mark in output for mark in required)


def _fallback_output(stage: str, user_question: str, analysis_context: str, conversation_history: List[Dict[str, str]]) -> str:
    issue = _first_issue(analysis_context)
    rule_id = str(issue.get("rule_id", "H15")).strip() or "H15"
    issue_name = str(issue.get("name", "证据链问题")).strip() or "证据链问题"
    reason = str(issue.get("llm_reason", "")).strip() or str(issue.get("reason", "")).strip() or "当前版本仍存在可复核证据不足。"
    answer = _last_user_answer(conversation_history)

    if stage == "ask":
        return (
            "### 评委提问\n"
            f"你如何证明“{issue_name}”不是口号？请用“负责人-任务-结果-证据页码”回答，并至少给出2条可复核证据。\n\n"
            "### 作答要求\n"
            "- 每条回答必须包含具体数字或结果。\n"
            "- 每条结论都要给文件名或页码。\n"
            "- 不接受“我们会继续优化”这类空泛表述。"
        )
    if stage == "followup":
        return (
            "### 继续追问\n"
            f"你的回答仍未闭合 {rule_id}。请补充“数据来源-口径-计算过程-页码映射”，并说明为什么你的结果可复核。\n\n"
            "### 薄弱点\n"
            f"- 当前最薄弱点：{reason}\n"
            "- 你给了结论，但缺少“可核验证据链”。\n\n"
            "### 回答要求\n"
            "- 用三行回答：结论 / 证据 / 页码。\n"
            "- 每行至少包含一个数字或阈值。"
        )
    return (
        "### 评委参考答案\n"
        "示例答法：\n"
        "1) 负责人-任务-结果：CEO负责校企合作，近30天签约2所高校；CTO负责平台稳定性，故障率从2.4%降到0.6%。\n"
        "2) 证据页码：第42页团队分工、第46页里程碑、第50页指标看板。\n"
        "3) 可复核性：提供《合作协议清单》《运维日报》《指标看板导出》作为附件。\n\n"
        "### 本轮结论\n"
        f"- 你的回答已覆盖主问题，但仍需补齐“口径解释”与“原始附件索引”。\n"
        f"- 触发规则：{rule_id}，当前关注：{reason}\n\n"
        "### 下一步\n"
        "- 若要下一轮，请发送：再次开始提问\n"
        f"- 你刚才回答摘要：{answer[:140] if answer else '未提供有效回答'}"
    )


def _llm_prompt_by_stage(
    stage: str,
    artifact_content: str,
    analysis_context: str,
    local_knowledge_context: str,
    track: str,
    user_question: str,
    conversation_history: List[Dict[str, str]],
) -> str:
    last_answer = _last_user_answer(conversation_history)
    base_kwargs = {
        "track": track,
        "analysis_context": analysis_context[:6000],
        "local_knowledge_context": local_knowledge_context[:1800],
        "artifact_excerpt": artifact_content[:18000],
        "conversation_history": _format_history(conversation_history),
        "user_question": user_question,
        "last_answer": last_answer[:1600],
    }
    if stage == "ask":
        return render_prompt("competition_judge_ask_prompt.txt", **base_kwargs)
    if stage == "followup":
        return render_prompt("competition_judge_followup_prompt.txt", **base_kwargs)
    return render_prompt("competition_judge_model_answer_prompt.txt", **base_kwargs)


def run_competition_judge_with_meta(
    artifact_content: str,
    analysis_context: str,
    conversation_history: List[Dict[str, str]],
    project_id: str,
    user_question: str,
    track: str = "所有赛道",
) -> Dict[str, Any]:
    parsed_context = _parse_analysis_context(analysis_context)
    issues = parsed_context.get("top_issues", [])
    if not isinstance(issues, list):
        issues = []
    local_knowledge = build_local_knowledge_context(
        question=user_question,
        track=track,
        consistency_issues=issues,
        top_k=6,
    )
    trace_payload = build_structured_retrieval_trace(
        question=user_question,
        track=track,
        consistency_issues=issues,
        artifact_content=artifact_content,
        local_knowledge=local_knowledge,
    )
    stage = _detect_round_stage(user_question=user_question, conversation_history=conversation_history)
    fallback = append_local_knowledge_section(
        _fallback_output(
            stage=stage,
            user_question=user_question,
            analysis_context=analysis_context,
            conversation_history=conversation_history,
        ),
        local_knowledge,
    )
    if not _resolve_api_key():
        return {
            "answer": fallback,
            "trace_payload": trace_payload,
            "llm_status": {
                "configured": False,
                "attempted": False,
                "used": False,
                "source": "fallback_no_api_key",
                "model": _resolve_model(),
                "error": "DEEPSEEK_API_KEY未配置",
            },
        }

    prompt = _llm_prompt_by_stage(
        stage=stage,
        artifact_content=artifact_content,
        analysis_context=analysis_context,
        local_knowledge_context=(
            str(trace_payload.get("prompt_context", "")).strip()
            or str(local_knowledge.get("prompt_context", "")).strip()
        ),
        track=track,
        user_question=user_question,
        conversation_history=conversation_history,
    )
    content, llm_error = deepseek_generate(
        prompt=prompt,
        model=_resolve_model(),
        timeout=_resolve_timeout(),
        max_tokens=1400,
        temperature=0.2,
    )
    if content is None:
        return {
            "answer": fallback,
            "trace_payload": trace_payload,
            "llm_status": {
                "configured": True,
                "attempted": True,
                "used": False,
                "source": "fallback_exception",
                "model": _resolve_model(),
                "error": str(llm_error or "LLM调用失败")[:240],
            },
        }
    text = str(content).strip()
    if not _valid_output(stage, text):
        return {
            "answer": fallback,
            "trace_payload": trace_payload,
            "llm_status": {
                "configured": True,
                "attempted": True,
                "used": False,
                "source": "fallback_invalid_output",
                "model": _resolve_model(),
                "error": "LLM输出结构不符合要求",
            },
        }
    if stage == "model_answer" and "再次开始提问" not in text:
        text = text.rstrip() + "\n- 若要下一轮，请发送：再次开始提问"
    return {
        "answer": append_local_knowledge_section(text, local_knowledge),
        "trace_payload": trace_payload,
        "llm_status": {
            "configured": True,
            "attempted": True,
            "used": True,
            "source": "llm",
            "model": _resolve_model(),
            "error": "",
        },
    }


def run_competition_judge(
    artifact_content: str,
    analysis_context: str,
    conversation_history: List[Dict[str, str]],
    project_id: str,
    user_question: str,
    track: str = "所有赛道",
) -> str:
    result = run_competition_judge_with_meta(
        artifact_content=artifact_content,
        analysis_context=analysis_context,
        conversation_history=conversation_history,
        project_id=project_id,
        user_question=user_question,
        track=track,
    )
    return str(result.get("answer", "")).strip()


JUDGE_WORKFLOW_PERSONAS: Dict[str, Dict[str, Any]] = {
    "judge_vc": {
        "name": "激进型VC评委",
        "focus": "市场空间、增长速度、融资价值、团队壁垒",
    },
    "judge_tech": {
        "name": "技术专家评委",
        "focus": "实现路径、技术壁垒、数据来源、可靠性",
    },
    "judge_banker": {
        "name": "保守型银行家评委",
        "focus": "现金流、回本周期、风险控制、稳定性",
    },
    "judge_compliance": {
        "name": "合规风控专家评委",
        "focus": "资质要求、数据合规、伦理边界、监管风险",
    },
    "pitch_feedback": {
        "name": "路演复盘评委",
        "focus": "逻辑性、感染力、数据支撑度",
    },
}


def run_competition_judge_workflow_with_meta(
    artifact_content: str,
    analysis_context: str,
    conversation_history: List[Dict[str, str]],
    project_id: str,
    user_question: str,
    workflow_mode: str,
    track: str = "所有赛道",
) -> Dict[str, Any]:
    mode = str(workflow_mode or "").strip()
    if mode not in JUDGE_WORKFLOW_PERSONAS:
        return run_competition_judge_with_meta(
            artifact_content=artifact_content,
            analysis_context=analysis_context,
            conversation_history=conversation_history,
            project_id=project_id,
            user_question=user_question,
            track=track,
        )
    persona = JUDGE_WORKFLOW_PERSONAS[mode]
    local_knowledge = build_local_knowledge_context(
        question=user_question,
        track=track,
        consistency_issues=_parse_analysis_context(analysis_context).get("top_issues", []),
        top_k=6,
    )
    trace_payload = build_structured_retrieval_trace(
        question=user_question,
        track=track,
        consistency_issues=_parse_analysis_context(analysis_context).get("top_issues", []),
        artifact_content=artifact_content,
        local_knowledge=local_knowledge,
    )
    if mode == "pitch_feedback":
        fallback = (
            "### 逻辑性\n- 当前回答已经有主张，但论证链条还不够完整。\n\n"
            "### 感染力\n- 需要一个更具体的用户场景或结果，避免只讲抽象判断。\n\n"
            "### 数据支撑度\n- 至少补 1 个关键数字和对应证据位置。\n\n"
            "### 最弱回答片段\n- 最容易被追问的地方通常是只给结论、不给样本或页码。\n\n"
            "### 下一轮建议\n- 下一次回答时，尽量按“结论-数字-页码”一次说完整。"
        )
        prompt = render_prompt(
            "competition_judge_pitch_feedback_prompt.txt",
            persona_name=persona["name"],
            persona_focus=persona["focus"],
            trace_prompt_context=str(trace_payload.get("prompt_context", "")).strip()[:2200],
            analysis_context=analysis_context[:5000],
            artifact_excerpt=artifact_content[:12000],
            conversation_history=_format_history(conversation_history),
            user_question=user_question,
        )
    else:
        fallback = (
            f"### {persona['name']}提问\n"
            f"请你直接回答与“{persona['focus']}”最相关的一条主问题，并用数字、页码或附件证明。\n\n"
            "### 作答要求\n- 不要空话。\n- 至少给 1 个数字和 1 个证据位置。\n- 如果没有数据，就明确说明现在缺什么。"
        )
        prompt = render_prompt(
            "competition_judge_workflow_persona_prompt.txt",
            persona_name=persona["name"],
            persona_focus=persona["focus"],
            trace_prompt_context=str(trace_payload.get("prompt_context", "")).strip()[:2200],
            analysis_context=analysis_context[:5000],
            artifact_excerpt=artifact_content[:12000],
            conversation_history=_format_history(conversation_history),
            user_question=user_question,
        )
    if not _resolve_api_key():
        return {
            "answer": append_local_knowledge_section(fallback, local_knowledge),
            "trace_payload": trace_payload,
            "llm_status": {
                "configured": False,
                "attempted": False,
                "used": False,
                "source": f"workflow_{mode}_fallback",
                "model": _resolve_model(),
                "error": "DEEPSEEK_API_KEY未配置",
            },
        }
    content, llm_error = deepseek_generate(
        prompt=prompt,
        model=_resolve_model(),
        timeout=_resolve_timeout(),
        max_tokens=1400,
        temperature=0.2,
    )
    text = str(content or "").strip()
    if not text:
        text = fallback
        used = False
        source = f"workflow_{mode}_fallback"
    else:
        used = True
        source = f"workflow_{mode}"
    return {
        "answer": append_local_knowledge_section(text, local_knowledge),
        "trace_payload": trace_payload,
        "llm_status": {
            "configured": True,
            "attempted": True,
            "used": used,
            "source": source,
            "model": _resolve_model(),
            "error": "" if used else str(llm_error or "workflow_generation_failed")[:160],
        },
    }
