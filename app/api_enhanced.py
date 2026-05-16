"""
增强版API入口。
基于基础版完整业务路由，覆盖重复端点并追加缓存、监控和LLM管理能力。
"""
import asyncio
import json
import os
from pathlib import Path
from typing import Optional

import uvicorn
from dotenv import load_dotenv
from fastapi import Body, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, RedirectResponse
from fastapi.routing import APIRoute

from app import api as base_api
from app.port_config import get_api_port
from app.shared import ensure_storage, now_iso, ok, err
from common.cache import memory_cache, clear_cache
from common.llm_client import llm_manager
from common.monitoring import logger
from kg.kg_search import search_kg_nodes, get_node_types
from kg.vector_retrieval import search_kg_semantic
from kg.quality_audit import (
    generate_quality_report,
    diagnose_coverage,
    diagnose_orphan_nodes,
    diagnose_relation_density,
    diagnose_track_balance,
    get_kg_overview,
    suggest_improvements
)
from hypergraph.quality_audit import (
    generate_hypergraph_quality_report,
    get_hypergraph_overview,
    diagnose_closure_status,
    diagnose_rule_hits,
    diagnose_coverage as hg_diagnose_coverage,
    suggest_improvements as hg_suggest_improvements,
    calculate_hypergraph_quality_score,
)
from typing import Optional
from fastapi import Query

load_dotenv()

app = base_api.app
app.title = "创新创业智能体API (增强覆盖版)"
app.version = "4.0"
app.description = "DeepSeek统一LLM + 增强缓存与监控 + 覆盖基础版重复接口"
WEB_DIR = Path(__file__).resolve().parent / "web"


def _has_cors_middleware() -> bool:
    for item in app.user_middleware:
        if getattr(item, "cls", None) is CORSMiddleware:
            return True
    return False


def _drop_route(path: str, method: str) -> None:
    method = method.upper()
    kept = []
    for route in app.router.routes:
        if isinstance(route, APIRoute) and route.path == path and method in (route.methods or set()):
            continue
        kept.append(route)
    app.router.routes = kept


def _html_response(html_path: Path):
    if not html_path.exists():
        return err(404, f"页面不存在: {html_path}")
    return FileResponse(
        str(html_path),
        media_type="text/html; charset=utf-8",
        headers={
            "Cache-Control": "no-store, no-cache, must-revalidate, max-age=0",
            "Pragma": "no-cache",
            "Expires": "0",
        },
    )


def _session_user(request: Request):
    session = base_api._resolve_request_web_session(request, touch=True)
    if not session:
        return {}
    user = session.get("user", {})
    return user if isinstance(user, dict) else {}


if not _has_cors_middleware():
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )


if not getattr(app.state, "venture_request_logging_middleware_added", False):
    @app.middleware("http")
    async def log_request_metrics(request: Request, call_next):
        started_at = asyncio.get_running_loop().time()
        status_code = 500
        try:
            response = await call_next(request)
            status_code = getattr(response, "status_code", 500)
            return response
        finally:
            duration = asyncio.get_running_loop().time() - started_at
            client_ip = request.client.host if request.client else ""
            logger.log_api_request(
                endpoint=request.url.path,
                method=request.method,
                status_code=status_code,
                duration=duration,
                client_ip=client_ip,
            )

    app.state.venture_request_logging_middleware_added = True


# 覆盖基础版重复接口：由增强版统一接管
_drop_route("/submit_artifact", "POST")
_drop_route("/diagnose", "POST")
_drop_route("/learning_coach/ask", "POST")
_drop_route("/admin/portal", "GET")


@app.get("/health", summary="增强版健康检查")
async def health_check():
    checks = {
        "api": "healthy",
        "storage": "healthy",
        "cache": "healthy",
        "llm": "testing"
    }
    try:
        ensure_storage()
    except Exception as exc:
        checks["storage"] = f"error: {exc}"

    try:
        checks["cache"] = {"status": "healthy", "stats": memory_cache.stats()}
    except Exception as exc:
        checks["cache"] = f"error: {exc}"

    try:
        response = await llm_manager.generate(
            prompt="ping",
            provider="default",
            system_prompt="Return one short word."
        )
        if response.error:
            checks["llm"] = f"error: {response.error}"
        else:
            checks["llm"] = {
                "status": "healthy",
                "provider": response.provider.value,
                "model": response.model,
                "latency": round(response.latency, 3)
            }
    except Exception as exc:
        checks["llm"] = f"error: {exc}"
    return ok(checks)


@app.get("/metrics", summary="增强版指标")
async def get_metrics():
    return ok(
        {
            "timestamp": now_iso(),
            "cache": memory_cache.stats(),
            "llm_providers": list(llm_manager._clients.keys()),
            "monitoring": logger.metrics.get_metrics(),
            "system": {
                "python_version": os.sys.version,
                "platform": os.sys.platform
            }
        }
    )


@app.get("/system/schema_precheck", summary="测试文档资产规模预检")
async def schema_precheck():
    def _load_json(path: Path):
        if not path.exists():
            return None
        try:
            with path.open("r", encoding="utf-8") as file:
                return json.load(file)
        except Exception:
            return None

    def _load_first_json(*paths: Path):
        for path in paths:
            data = _load_json(path)
            if data is not None:
                return data
        return None

    root = Path(".")
    rubric_data = _load_json(root / "data" / "rubric" / "rubric.json") or {}
    competition_template_data = _load_json(root / "data" / "rubric" / "competition_templates.json") or {}
    concept_data = _load_json(root / "data" / "kg_data" / "concept.json") or []
    method_data = _load_json(root / "data" / "kg_data" / "method.json") or []
    case_data = _load_json(root / "data" / "kg_data" / "case.json") or []
    rule_data = _load_first_json(
        root / "data" / "hypergraph_data" / "rules.json",
        root / "data" / "hypergraph" / "rules.json",
    ) or []

    try:
        from hypergraph.hypergraph_schema import HYPEREDGE_SCHEMAS
        hyperedge_count = len(HYPEREDGE_SCHEMAS)
    except Exception:
        hyperedge_count = 0

    competition_templates = competition_template_data.get("templates", []) if isinstance(competition_template_data, dict) else []
    competition_templates_count = len(competition_templates) if isinstance(competition_templates, list) else 0
    strategy_pool_count = 0
    if isinstance(competition_templates, list):
        for item in competition_templates:
            if not isinstance(item, dict):
                continue
            strategy_pool_count += len(item.get("interrogation_strategies", []) or [])

    rubric_count = len(rubric_data.get("dimensions", []) or []) if isinstance(rubric_data, dict) else 0
    kg_entity_count = len(concept_data) + len(method_data)
    case_count = len(case_data) if isinstance(case_data, list) else 0
    rule_count = len(rule_data) if isinstance(rule_data, list) else 0

    thresholds = {
        "rubric_count": 10,
        "competition_templates_count": 4,
        "kg_entity_count": 100,
        "case_count": 50,
        "hyperedge_count": 20,
        "rule_count": 20,
        "strategy_pool_count": 15,
    }
    actual = {
        "rubric_count": rubric_count,
        "competition_templates_count": competition_templates_count,
        "kg_entity_count": kg_entity_count,
        "case_count": case_count,
        "hyperedge_count": hyperedge_count,
        "rule_count": rule_count,
        "strategy_pool_count": strategy_pool_count,
    }
    results = {}
    for key, expected in thresholds.items():
        results[key] = {
            "actual": actual[key],
            "expected_min": expected,
            "passed": actual[key] >= expected,
        }
    return ok(
        {
            "summary_passed": all(item["passed"] for item in results.values()),
            "results": results,
        }
    )


@app.get("/cache/stats")
async def cache_stats():
    return ok(memory_cache.stats())


@app.post("/cache/clear")
async def cache_clear(pattern: Optional[str] = Body(default=None, embed=True)):
    cleared = clear_cache(pattern)
    return ok({"cleared_count": cleared}, "缓存已清空")


@app.get("/llm/providers")
async def list_llm_providers():
    rows = []
    for name in llm_manager._clients.keys():
        client = llm_manager.get_client(name)
        if not client:
            continue
        rows.append(
            {
                "name": name,
                "provider": client.config.provider.value,
                "model": client.config.model_name,
                "timeout": client.config.timeout
            }
        )
    return ok({"providers": rows})


@app.post("/llm/generate")
async def llm_generate_endpoint(
    prompt: str = Body(...),
    provider: str = Body(default="default"),
    system_prompt: str = Body(default=""),
    temperature: float = Body(default=0.2),
):
    response = await llm_manager.generate(
        prompt=prompt,
        provider=provider,
        system_prompt=system_prompt,
        temperature=temperature
    )
    if response.error:
        return err(500, f"LLM生成失败: {response.error}")
    return ok(
        {
            "content": response.content,
            "model": response.model,
            "provider": response.provider.value,
            "latency": response.latency,
            "usage": response.usage
        }
    )


@app.post("/llm/batch")
async def llm_batch_generate(payload: dict = Body(...)):
    prompts = payload.get("prompts", [])
    provider = payload.get("provider", "default")
    system_prompt = payload.get("system_prompt", "")
    temperature = float(payload.get("temperature", 0.2))
    if not isinstance(prompts, list) or not prompts:
        return err(400, "prompts不能为空")

    rows = []
    for prompt in prompts:
        result = await llm_manager.generate(
            prompt=str(prompt),
            provider=provider,
            system_prompt=system_prompt,
            temperature=temperature
        )
        rows.append(
            {
                "prompt": str(prompt),
                "content": result.content,
                "error": result.error,
                "latency": result.latency
            }
        )
    return ok({"results": rows})


@app.post("/submit_artifact", summary="提交BP并执行超图校验+Agent+评分（增强覆盖）")
async def submit_artifact_enhanced(payload: base_api.SubmitArtifactRequest = Body(...)):
    # 使用基础版完整业务逻辑，增强版负责覆盖入口与缓存
    return await asyncio.to_thread(base_api.submit_artifact, payload)


@app.post("/submit_artifact_enhanced", summary="兼容别名：增强提交")
async def submit_artifact_enhanced_alias(payload: base_api.SubmitArtifactRequest = Body(...)):
    return await asyncio.to_thread(base_api.submit_artifact, payload)


@app.post("/diagnose", summary="项目诊断（增强覆盖）")
async def diagnose_enhanced(payload: base_api.DiagnoseRequest = Body(...)):
    return await asyncio.to_thread(base_api.diagnose, payload)


@app.post("/diagnose_enhanced", summary="兼容别名：增强诊断")
async def diagnose_enhanced_alias(payload: base_api.DiagnoseRequest = Body(...)):
    return await asyncio.to_thread(base_api.diagnose, payload)


@app.post("/learning_coach/ask", summary="学习辅导问答（增强覆盖）")
async def learning_coach_ask_enhanced(payload: base_api.LearningCoachRequest = Body(...)):
    return await asyncio.to_thread(base_api.learning_coach_ask, payload)


@app.post("/learning_coach/ask_enhanced", summary="兼容别名：增强学习辅导")
async def learning_coach_ask_enhanced_alias(payload: base_api.LearningCoachRequest = Body(...)):
    return await asyncio.to_thread(base_api.learning_coach_ask, payload)


@app.get("/", summary="平台统一首页（Web）")
async def root():
    html_path = WEB_DIR / "home_portal.html"
    if not html_path.exists():
        return err(404, f"页面不存在: {html_path}")
    return FileResponse(
        str(html_path),
        media_type="text/html; charset=utf-8",
        headers={
            "Cache-Control": "no-store, no-cache, must-revalidate, max-age=0",
            "Pragma": "no-cache",
            "Expires": "0",
        },
    )


@app.get("/api-info", summary="增强版根信息")
async def api_info():
    return {
        "name": "创新创业智能体API (增强覆盖版)",
        "version": "4.0",
        "description": "DeepSeek统一LLM + 增强缓存与监控 + 覆盖基础版重复接口",
        "entrypoints": {
            "health": "/health",
            "metrics": "/metrics",
            "submit": "/submit_artifact",
            "diagnose": "/diagnose",
            "learning_coach": "/learning_coach/ask",
            "project_coach": "/project_coach/ask",
            "judge_agent": "/judge_agent/ask",
            "teacher_agent": "/teacher_agent/ask",
            "student_workbench": "/student-workbench",
            "student_console": "/student-workbench/app",
            "teacher_workbench": "/teacher-workbench",
            "teacher_console": "/teacher-workbench/app",
            "admin_portal": "/admin/portal",
            "admin_console": "/admin/portal/app",
        }
    }


@app.get("/student-workbench", summary="学生端工作台（Web）")
async def student_workbench(request: Request):
    user = _session_user(request)
    if str(user.get("role", "")).strip() == "student":
        return RedirectResponse(url="/student-workbench/app", status_code=303)
    return _html_response(WEB_DIR / "student_selector.html")


@app.get("/student-workbench/app", summary="学生端工作台主页面（Web）")
async def student_workbench_app(request: Request):
    user = _session_user(request)
    if str(user.get("role", "")).strip() != "student":
        if str(request.query_params.get("student_name", "")).strip() and str(request.query_params.get("student_id", "")).strip():
            return _html_response(WEB_DIR / "student_workbench.html")
        return RedirectResponse(url="/student-workbench", status_code=303)
    return _html_response(WEB_DIR / "student_workbench.html")


@app.get("/student-workbench/", include_in_schema=False)
async def student_workbench_slash():
    return await student_workbench()


@app.get("/student-workbench/app/", include_in_schema=False)
async def student_workbench_app_slash():
    return await student_workbench_app()


@app.get("/teacher-workbench", summary="老师端工作台（Web）")
async def teacher_workbench(request: Request):
    user = _session_user(request)
    if str(user.get("role", "")).strip() == "teacher":
        return RedirectResponse(url="/teacher-workbench/app", status_code=303)
    return _html_response(WEB_DIR / "teacher_selector.html")


@app.get("/teacher-workbench/app", summary="老师端工作台主页面（Web）")
async def teacher_workbench_app(request: Request):
    user = _session_user(request)
    if str(user.get("role", "")).strip() != "teacher":
        return RedirectResponse(url="/teacher-workbench", status_code=303)
    return _html_response(WEB_DIR / "teacher_workbench.html")


@app.get("/teacher-workbench/", include_in_schema=False)
async def teacher_workbench_slash():
    return await teacher_workbench()


@app.get("/teacher-workbench/app/", include_in_schema=False)
async def teacher_workbench_app_slash():
    return await teacher_workbench_app()


@app.get("/admin/portal", summary="管理员端入口页面（Web）")
async def admin_portal_entry(request: Request):
    user = _session_user(request)
    if str(user.get("role", "")).strip() == "admin":
        return RedirectResponse(url="/admin/portal/app", status_code=303)
    return _html_response(WEB_DIR / "admin_selector.html")


@app.get("/admin/portal/app", summary="管理员端主页面（Web）")
async def admin_portal_app(request: Request):
    user = _session_user(request)
    if str(user.get("role", "")).strip() != "admin":
        return RedirectResponse(url="/admin/portal", status_code=303)
    return _html_response(WEB_DIR / "admin_dashboard.html")


@app.get("/admin/portal/", include_in_schema=False)
async def admin_portal_entry_slash():
    return await admin_portal_entry()


@app.get("/admin/portal/app/", include_in_schema=False)
async def admin_portal_app_slash():
    return await admin_portal_app()


# ============== 知识图谱搜索增强 API ==============

@app.get("/kg_search/nodes", summary="知识图谱节点搜索")
async def kg_search_nodes(
    q: str = Query(default="", description="搜索关键词"),
    types: str = Query(default="", description="节点类型筛选，逗号分隔，如 case,concept,method"),
    track: str = Query(default="所有赛道", description="赛道筛选"),
    top_k: int = Query(default=10, ge=1, le=50, description="返回结果数量"),
    project_name: str = Query(default="", description="项目名称筛选，用于限定搜索范围"),
):
    """
    统一的知识图谱节点搜索接口
    支持：
    - 语义检索 + 词法检索 混合搜索
    - 按节点类型筛选（案例/概念/方法/规则等）
    - 按项目名称筛选（限定搜索范围）
    - 返回关联关系
    """
    import re
    node_types = []
    if types:
        # 解析逗号分隔的类型列表
        raw_types = re.split(r"[,，;；]", types)
        for t in raw_types:
            t = t.strip().lower()
            if t:
                node_types.append(t)
    
    try:
        result = search_kg_nodes(
            query=q,
            node_types=node_types if node_types else None,
            track=track or "所有赛道",
            top_k=top_k,
            include_relations=True,
            project_name=project_name if project_name else None
        )
        return ok(result)
    except Exception as e:
        return err(500, f"搜索失败: {str(e)}")


@app.get("/kg_search/types", summary="获取所有节点类型统计")
async def kg_search_types():
    """获取当前图谱中所有节点类型的统计信息"""
    try:
        types = get_node_types()
        return ok({"types": types})
    except Exception as e:
        return err(500, f"获取类型失败: {str(e)}")


@app.get("/kg_search/semantic", summary="纯语义搜索")
async def kg_search_semantic(
    q: str = Query(..., description="搜索查询"),
    track: str = Query(default="所有赛道", description="赛道筛选"),
    top_k: int = Query(default=8, ge=1, le=30, description="返回结果数量"),
):
    """使用语义向量进行纯语义搜索"""
    try:
        results = search_kg_semantic(
            query=q,
            track=track or "所有赛道",
            top_k=top_k
        )
        return ok({"results": results, "query": q})
    except Exception as e:
        return err(500, f"语义搜索失败: {str(e)}")


@app.get("/kg_search/related", summary="获取节点关联信息")
async def kg_search_related(
    node_name: str = Query(..., description="节点名称"),
    node_type: str = Query(default="", description="节点类型"),
    track: str = Query(default="所有赛道", description="赛道筛选"),
    limit: int = Query(default=10, ge=1, le=30, description="关联数量限制"),
):
    """获取指定节点的关联关系"""
    from kg.kg_query import query_client
    try:
        relations = query_client.query_relation(
            node_name=node_name,
            relation_type=None,
            track=track or "所有赛道"
        )
        # 过滤掉自引用
        filtered = [r for r in relations if r.get("target") != node_name]
        return ok({
            "node_name": node_name,
            "node_type": node_type,
            "relations": filtered[:limit]
        })
    except Exception as e:
        return err(500, f"获取关联失败: {str(e)}")


# ============== 知识图谱诊断报告 API ==============

@app.get("/kg_quality/report", summary="生成图谱质量诊断报告")
async def kg_quality_report():
    """生成完整的知识图谱质量诊断报告"""
    try:
        report = generate_quality_report()
        return ok(report)
    except Exception as e:
        return err(500, f"生成诊断报告失败: {str(e)}")


@app.get("/kg_quality/coverage", summary="诊断节点覆盖率")
async def kg_quality_coverage():
    """诊断各类型节点的覆盖率"""
    try:
        result = diagnose_coverage()
        return ok(result)
    except Exception as e:
        return err(500, f"覆盖率诊断失败: {str(e)}")


@app.get("/kg_quality/orphans", summary="检测孤立节点")
async def kg_quality_orphans():
    """检测图谱中的孤立节点"""
    try:
        result = diagnose_orphan_nodes()
        return ok(result)
    except Exception as e:
        return err(500, f"孤立节点检测失败: {str(e)}")


@app.get("/kg_quality/relations", summary="诊断关系密度")
async def kg_quality_relations():
    """诊断图谱关系密度"""
    try:
        result = diagnose_relation_density()
        return ok(result)
    except Exception as e:
        return err(500, f"关系密度诊断失败: {str(e)}")


@app.get("/kg_quality/tracks", summary="诊断赛道均衡性")
async def kg_quality_tracks():
    """诊断各赛道节点分布均衡性"""
    try:
        result = diagnose_track_balance()
        return ok(result)
    except Exception as e:
        return err(500, f"赛道均衡性诊断失败: {str(e)}")


@app.get("/kg_quality/overview", summary="获取图谱概览统计")
async def kg_quality_overview():
    """获取图谱节点和关系的概览统计"""
    try:
        result = get_kg_overview()
        return ok(result)
    except Exception as e:
        return err(500, f"获取概览失败: {str(e)}")


@app.get("/kg_quality/suggestions", summary="获取改进建议")
async def kg_quality_suggestions():
    """获取基于诊断结果的改进建议"""
    try:
        suggestions = suggest_improvements()
        return ok({"suggestions": suggestions})
    except Exception as e:
        return err(500, f"获取建议失败: {str(e)}")


# ============== 管理员端知识图谱增强 API ==============

@app.get("/admin/kg_search/nodes", summary="管理员端-知识图谱节点搜索")
async def admin_kg_search_nodes(
    keyword: str = Query(default="", description="搜索关键词"),
    node_type: str = Query(default="", description="节点类型筛选"),
    track: str = Query(default="所有赛道", description="赛道筛选"),
    top_k: int = Query(default=10, ge=1, le=50, description="返回结果数量"),
):
    """管理员端知识图谱节点搜索"""
    import re
    node_types = []
    if node_type:
        raw_types = re.split(r"[,，;；]", node_type)
        for t in raw_types:
            t = t.strip().lower()
            if t:
                node_types.append(t)
    
    try:
        result = search_kg_nodes(
            query=keyword,
            node_types=node_types if node_types else None,
            track=track or "所有赛道",
            top_k=top_k,
            include_relations=True
        )
        return ok({"nodes": result.get("results", []), "total": result.get("total", 0)})
    except Exception as e:
        return err(500, f"搜索失败: {str(e)}")


@app.get("/admin/kg_quality/report", summary="管理员端-图谱质量诊断报告")
async def admin_kg_quality_report(
    actor_role: str = Query(default="admin", description="操作者角色"),
):
    """管理员端生成完整的知识图谱质量诊断报告"""
    try:
        report = generate_quality_report()
        # 格式化报告以适配前端显示
        summary = report.get("summary", {})
        coverage = report.get("coverage", {})
        orphans = report.get("orphans", {})
        relation_density = report.get("relation_density", {})
        
        formatted_report = {
            "quality_score": summary.get("overall_score", 0),
            "summary": summary.get("recommendation", "图谱整体运行正常"),
            "total_nodes": report.get("overview", {}).get("total_nodes", 0),
            "total_relations": report.get("overview", {}).get("total_relations", 0),
            "total_node_types": len(report.get("overview", {}).get("node_counts", {})),
            "relation_stats": {
                "avg_degree": relation_density.get("avg_relations_per_node", 0),
                "relation_types": len(relation_density.get("distribution", {})),
            },
            "coverage": coverage.get("issues", []),
            "coverage_issues": len([i for i in coverage.get("issues", []) if i.get("status") == "critical"]),
            "orphan_nodes": orphans.get("nodes", [])[:20],
            "suggestions": report.get("priority_actions", []),
        }
        return ok(formatted_report)
    except Exception as e:
        return err(500, f"生成诊断报告失败: {str(e)}")


@app.get("/admin/kg_quality/overview", summary="管理员端-图谱概览统计")
async def admin_kg_quality_overview(
    actor_role: str = Query(default="admin", description="操作者角色"),
):
    """获取管理员视角的图谱概览统计"""
    try:
        overview = get_kg_overview()
        return ok(overview)
    except Exception as e:
        return err(500, f"获取概览失败: {str(e)}")


# ============== 超图质量评估 API ==============

@app.get("/hypergraph_quality/report", summary="生成超图质量诊断报告")
async def hypergraph_quality_report():
    """生成完整的超图质量诊断报告"""
    try:
        report = generate_hypergraph_quality_report()
        return ok(report)
    except Exception as e:
        return err(500, f"生成超图诊断报告失败: {str(e)}")


@app.get("/hypergraph_quality/overview", summary="获取超图概览统计")
async def hypergraph_quality_overview():
    """获取超图节点和超边的概览统计"""
    try:
        result = get_hypergraph_overview()
        return ok(result)
    except Exception as e:
        return err(500, f"获取超图概览失败: {str(e)}")


@app.get("/hypergraph_quality/closure", summary="诊断超边闭环状态")
async def hypergraph_quality_closure():
    """诊断各类型超边的闭环状态"""
    try:
        result = diagnose_closure_status()
        return ok(result)
    except Exception as e:
        return err(500, f"闭环状态诊断失败: {str(e)}")


@app.get("/hypergraph_quality/rules", summary="诊断规则命中情况")
async def hypergraph_quality_rules():
    """诊断规则命中情况和分布"""
    try:
        result = diagnose_rule_hits()
        return ok(result)
    except Exception as e:
        return err(500, f"规则命中诊断失败: {str(e)}")


@app.get("/hypergraph_quality/suggestions", summary="获取超图改进建议")
async def hypergraph_quality_suggestions():
    """获取基于超图诊断结果的改进建议"""
    try:
        suggestions = hg_suggest_improvements()
        return ok({"suggestions": suggestions})
    except Exception as e:
        return err(500, f"获取建议失败: {str(e)}")


# ============== 管理员端超图质量评估 API ==============

@app.get("/admin/hypergraph_quality/report", summary="管理员端-超图质量诊断报告")
async def admin_hypergraph_quality_report(
    actor_role: str = Query(default="admin", description="操作者角色"),
    project_id: Optional[str] = Query(default=None, description="项目ID，用于项目特定评估"),
):
    """管理员端生成完整的超图质量诊断报告"""
    try:
        if project_id:
            report = get_hypergraph_quality_for_project(project_id)
        else:
            report = generate_hypergraph_quality_report()
        # 格式化报告以适配前端显示
        summary = report.get("summary", {})
        closure = report.get("closure", {})
        rules = report.get("rules", {})
        
        formatted_report = {
            "quality_score": summary.get("overall_score", 0),
            "quality_level": summary.get("quality_level", "未知"),
            "summary": summary.get("recommendation", "超图整体运行正常"),
            "total_hyperedges": summary.get("total_hyperedges", 0),
            "total_nodes": summary.get("total_nodes", 0),
            "closure_rate": summary.get("closure_rate", 0),
            "node_recognition_rate": summary.get("node_recognition_rate", 0),
            "hyperedge_stats": {
                "closed": closure.get("closed_count", 0),
                "broken": closure.get("broken_count", 0),
                "total": closure.get("total", 0),
            },
            "rule_stats": {
                "total_rules": rules.get("total_rules", 0),
                "rules_with_hits": rules.get("rules_with_hits", 0),
                "total_hits": rules.get("total_hits", 0),
                "hit_rate": rules.get("hit_rate", 0),
            },
            "closure_details": closure.get("closed", [])[:10] + closure.get("broken", [])[:10],
            "high_severity_rules": rules.get("high_severity", [])[:10],
            "suggestions": report.get("priority_actions", []),
        }
        return ok(formatted_report)
    except Exception as e:
        return err(500, f"生成超图诊断报告失败: {str(e)}")


@app.get("/admin/hypergraph_quality/overview", summary="管理员端-超图概览统计")
async def admin_hypergraph_quality_overview(
    actor_role: str = Query(default="admin", description="操作者角色"),
    project_id: Optional[str] = Query(default=None, description="项目ID，用于项目特定评估"),
):
    """获取管理员视角的超图概览统计（完整数据用于前端展示）"""
    try:
        overview = get_hypergraph_overview()
        closure = diagnose_closure_status()
        rules = diagnose_rule_hits()
        suggestions = hg_suggest_improvements()
        
        # 构建完整的超边类型分布数组
        hyperedge_stats = []
        for edge_type, count in overview.get("hyperedge_distribution", {}).items():
            # 查找该类型的闭环状态
            closed_edge = next((e for e in closure.get("closed", []) if e.get("hyperedge_type") == edge_type), None)
            broken_edge = next((e for e in closure.get("broken", []) if e.get("hyperedge_type") == edge_type), None)
            
            hyperedge_stats.append({
                "edge_type": edge_type,
                "count": count,
                "closed": 1 if closed_edge else 0,
                "broken": 1 if broken_edge else 0
            })
        
        # 如果没有分布数据，基于schema生成默认数据
        if not hyperedge_stats:
            from hypergraph.hypergraph_schema import HYPEREDGE_SCHEMAS
            for schema in HYPEREDGE_SCHEMAS:
                edge_type = schema.edge_type
                # 检查是否在closure中
                is_closed = any(e.get("hyperedge_type") == edge_type for e in closure.get("closed", []))
                is_broken = any(e.get("hyperedge_type") == edge_type for e in closure.get("broken", []))
                
                hyperedge_stats.append({
                    "edge_type": edge_type,
                    "count": 1 if (is_closed or is_broken) else 0,
                    "closed": 1 if is_closed else 0,
                    "broken": 1 if is_broken else 0
                })
        
        # 构建规则命中数组
        rule_hits = []
        for severity_list, severity_key in [(rules.get("high_severity", []), "high"), 
                                           (rules.get("medium_severity", []), "medium"), 
                                           (rules.get("low_severity", []), "low")]:
            for rule in severity_list:
                rule_hits.append({
                    "rule_id": rule.get("rule_id", ""),
                    "description": rule.get("name", ""),
                    "severity": severity_key,
                    "hit_count": rule.get("hit_count", 0)
                })
        
        # 构建建议数组
        formatted_suggestions = []
        for suggestion in suggestions[:5]:
            formatted_suggestions.append({
                "priority": suggestion.get("priority", "中"),
                "suggestion": suggestion.get("detail", suggestion.get("title", ""))
            })
        
        # 计算综合质量评分
        quality_score = calculate_hypergraph_quality_score(overview)
        
        result = {
            "total_hyperedges": overview.get("total_hyperedges", 0) or len(hyperedge_stats),
            "total_nodes": overview.get("total_nodes", 0),
            "closure_rate": overview.get("closure_rate", 0) or closure.get("closure_rate", 0),
            "quality_score": quality_score,
            "hyperedge_stats": hyperedge_stats,
            "rule_hits": rule_hits,
            "suggestions": formatted_suggestions,
            "summary": f"当前系统共有 {len(hyperedge_stats)} 种超边类型，已闭环 {closure.get('closed_count', 0)} 个，断裂 {closure.get('broken_count', 0)} 个。"
        }
        
        return ok(result)
    except Exception as e:
        return err(500, f"获取超图概览失败: {str(e)}")


@app.get("/admin/hypergraph_quality/closure", summary="管理员端-超边闭环状态")
async def admin_hypergraph_quality_closure(
    actor_role: str = Query(default="admin", description="操作者角色"),
):
    """获取管理员视角的超边闭环状态"""
    try:
        closure = diagnose_closure_status()
        return ok(closure)
    except Exception as e:
        return err(500, f"获取闭环状态失败: {str(e)}")


@app.get("/admin/hypergraph_quality/rules", summary="管理员端-规则命中分析")
async def admin_hypergraph_quality_rules(
    actor_role: str = Query(default="admin", description="操作者角色"),
):
    """获取管理员视角的规则命中分析"""
    try:
        rules = diagnose_rule_hits()
        return ok(rules)
    except Exception as e:
        return err(500, f"获取规则命中失败: {str(e)}")


if __name__ == "__main__":
    ensure_storage()
    uvicorn.run(
        "app.api_enhanced:app",
        host=os.getenv("API_HOST", "0.0.0.0"),
        port=get_api_port(strict=True),
        reload=False,
        timeout_keep_alive=600,
    )
