from typing import Any, Dict, List, TypedDict


class AgentState(TypedDict):
    artifact_content: str
    consistency_issues: List[Dict[str, Any]]
    initial_score: Dict[str, Any]
    conversation_history: List[Dict[str, str]]
    short_content_warning: str
    track: str
    analysis_context: str
    user_question: str
    response: str
    trace_payload: Dict[str, Any]
    llm_status: Dict[str, Any]
